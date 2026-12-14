"""
Supplier module - seller (supplier) reliability on the Olist marketplace.

REAL DATA: "Brazilian E-Commerce Public Dataset by Olist" (Kaggle, CC BY-NC-SA 4.0):
           ~100,000 real, anonymised orders (2016-2018) from about 3,000 sellers.
           Put these files in data/raw/olist/ :
               olist_orders_dataset.csv
               olist_order_items_dataset.csv
               olist_sellers_dataset.csv
               olist_products_dataset.csv      (optional - adds product category)
               olist_customers_dataset.csv     (optional - adds customer state)
               product_category_name_translation.csv (optional - English category names)
           See README.md.

WHY OLIST FOR SUPPLIERS: every order line has a SELLER and a seller deadline
("shipping_limit_date" = the latest time the seller must hand the goods to the carrier).
The orders table records when the carrier actually received them
("order_delivered_carrier_date"). So we can measure exactly what a supplier controls:
did the seller ship on time?

DEFINITION: a seller shipment is LATE when order_delivered_carrier_date > shipping_limit_date.
            One row = one (order, seller) pair. Orders with more than one seller are excluded
            because the carrier date is recorded per order, not per seller.

WHAT THIS SCRIPT DOES
  1. Builds seller shipments (delivered orders only).
  2. Seller scorecard: late rate (shrunk towards the average for small sellers - empirical
     Bayes), how late, how variable the hand-over time is; transparent 0-100 risk score.
  3. Sensitivity of the ranking to the score weights.
  4. A seller-delay model (time-based split) predicting at order time whether the seller
     will ship late, compared with a dummy and a "seller's past late rate" rule.
  5. Patterns by month, seller state, product category and customer state.
  6. Saves outputs/suppliers/ (summary.json, vendor_scores.csv, line_scores_test.csv).

Run:  python python/supplier_olist.py
"""
from __future__ import annotations

import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_RAW, OUTPUTS, write_json  # noqa: E402
from ml_core import Calibrator, calibration_bins, classification_metrics, curves, spearman  # noqa: E402

warnings.filterwarnings("ignore", category=UserWarning)
SRC_DIR = DATA_RAW / "olist"
OUT_DIR = OUTPUTS / "suppliers"
SEED = 42
PRIOR_STRENGTH = 20           # a seller's late rate is blended with ~20 "average" shipments
MIN_ORDERS_RANKED = 20        # sellers with fewer shipments are listed but not ranked
WEIGHTS = dict(late=0.5, severity=0.3, variability=0.2)
CAPS = dict(late=0.25, severity_days=5.0, variability_cv=1.0)
LEVELS = dict(high=60, medium=35)
REQUIRED = {"olist_orders_dataset.csv": ["order_id", "order_purchase_timestamp", "order_delivered_carrier_date", "order_status"],
            "olist_order_items_dataset.csv": ["order_id", "seller_id", "shipping_limit_date", "price"],
            "olist_sellers_dataset.csv": ["seller_id", "seller_state"]}


def available() -> tuple[bool, str]:
    missing = [f for f in REQUIRED if not (SRC_DIR / f).exists()]
    if missing:
        return False, f"Missing in data/raw/olist/: {', '.join(missing)}"
    for f, cols in REQUIRED.items():
        have = set(pd.read_csv(SRC_DIR / f, nrows=0).columns)
        if set(cols) - have:
            return False, f"{f} is missing columns {sorted(set(cols) - have)}"
    return True, "ok"


def load() -> tuple[pd.DataFrame, dict]:
    orders = pd.read_csv(SRC_DIR / "olist_orders_dataset.csv")
    items = pd.read_csv(SRC_DIR / "olist_order_items_dataset.csv")
    sellers = pd.read_csv(SRC_DIR / "olist_sellers_dataset.csv")
    info = dict(orders_in_file=len(orders), items_in_file=len(items), sellers_in_file=len(sellers))
    for c in ("order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
              "order_delivered_customer_date", "order_estimated_delivery_date"):
        if c in orders:
            orders[c] = pd.to_datetime(orders[c], errors="coerce")
    items["shipping_limit_date"] = pd.to_datetime(items["shipping_limit_date"], errors="coerce")
    n_sellers = items.groupby("order_id")["seller_id"].nunique()
    single = n_sellers[n_sellers == 1].index
    info["orders_with_several_sellers_excluded"] = int((n_sellers > 1).sum())
    it = items[items["order_id"].isin(single)]
    agg = dict(seller_id=("seller_id", "first"), shipping_limit_date=("shipping_limit_date", "max"),
               items=("order_item_id", "size") if "order_item_id" in it else ("seller_id", "size"),
               price=("price", "sum"))
    if "freight_value" in it:
        agg["freight"] = ("freight_value", "sum")
    if "product_id" in it:
        agg["product_id"] = ("product_id", "first")
    lines = it.groupby("order_id").agg(**agg).reset_index()
    df = lines.merge(orders, on="order_id", how="inner")
    df = df[df["order_status"] == "delivered"].dropna(subset=["order_delivered_carrier_date", "shipping_limit_date",
                                                              "order_purchase_timestamp"])
    df = df.merge(sellers, on="seller_id", how="left")
    if (SRC_DIR / "olist_products_dataset.csv").exists() and "product_id" in df:
        prod = pd.read_csv(SRC_DIR / "olist_products_dataset.csv")
        keep = [c for c in ("product_id", "product_category_name", "product_weight_g") if c in prod]
        df = df.merge(prod[keep], on="product_id", how="left")
        tr_path = SRC_DIR / "product_category_name_translation.csv"
        if tr_path.exists() and "product_category_name" in df:   # Portuguese -> English category names
            tr = pd.read_csv(tr_path, encoding="utf-8-sig")
            df["product_category_name"] = df["product_category_name"].map(
                dict(zip(tr["product_category_name"], tr["product_category_name_english"]))).fillna(df["product_category_name"])
    if (SRC_DIR / "olist_customers_dataset.csv").exists() and "customer_id" in df:
        cust = pd.read_csv(SRC_DIR / "olist_customers_dataset.csv")
        df = df.merge(cust[["customer_id", "customer_state"]], on="customer_id", how="left")
    df["days_late"] = (df["order_delivered_carrier_date"] - df["shipping_limit_date"]).dt.total_seconds() / 86400
    df["is_late"] = (df["days_late"] > 0).astype(int)
    df["handover_days"] = (df["order_delivered_carrier_date"] - df["order_purchase_timestamp"]).dt.total_seconds() / 86400
    df.loc[df["handover_days"] < 0, "handover_days"] = np.nan
    df["allowed_days"] = (df["shipping_limit_date"] - df["order_purchase_timestamp"]).dt.total_seconds() / 86400
    if "order_delivered_customer_date" in df and "order_estimated_delivery_date" in df:
        df["customer_late"] = (df["order_delivered_customer_date"] > df["order_estimated_delivery_date"]).astype(int)
    short = df["seller_id"].str[:8]
    df["vendor"] = "Seller " + short + " (" + df["seller_city"].fillna("?").str.title() + ", " + df["seller_state"].fillna("?") + ")" \
        if "seller_city" in df else "Seller " + short + " (" + df["seller_state"].fillna("?") + ")"
    df["month"] = df["order_purchase_timestamp"].dt.strftime("%Y-%m")
    df = df.sort_values("order_purchase_timestamp").reset_index(drop=True)
    info.update(rows_used=len(df), first_order=str(df["order_purchase_timestamp"].min().date()),
                last_order=str(df["order_purchase_timestamp"].max().date()),
                overall_late_rate=round(float(df["is_late"].mean()), 4), vendors=int(df["seller_id"].nunique()))
    return df, info


def vendor_scores(df: pd.DataFrame, weights=WEIGHTS) -> pd.DataFrame:
    p0 = float(df["is_late"].mean())
    g = df.groupby(["seller_id", "vendor"])
    t = pd.DataFrame({
        "orders": g.size(),
        "late_orders": g["is_late"].sum(),
        "late_pct": (g["is_late"].mean() * 100).round(1),
        "avg_days_late_when_late": g.apply(lambda x: x.loc[x["is_late"] == 1, "days_late"].mean()).round(1),
        "median_lead_time_days": g["handover_days"].median().round(1),
        "lead_time_cv": (g["handover_days"].std() / g["handover_days"].mean()).round(3),
        "countries": g["customer_state"].nunique() if "customer_state" in df else np.nan,
        "total_value_usd": g["price"].sum().round(0),
        "last_delivery": g["order_delivered_carrier_date"].max().dt.strftime("%Y-%m-%d"),
        "seller_state": g["seller_state"].first(),
    }).reset_index()
    t["smoothed_late_rate"] = ((t["late_orders"] + PRIOR_STRENGTH * p0) / (t["orders"] + PRIOR_STRENGTH)).round(4)
    late_part = (t["smoothed_late_rate"] / CAPS["late"]).clip(upper=1)
    sev_part = (t["avg_days_late_when_late"].fillna(0) * t["smoothed_late_rate"] / max(p0, 1e-6) / CAPS["severity_days"]).clip(upper=1)
    cv_fill = t["lead_time_cv"].median() if t["lead_time_cv"].notna().any() else 0
    var_part = (t["lead_time_cv"].fillna(cv_fill) / CAPS["variability_cv"]).clip(upper=1)
    t["late_part"], t["severity_part"], t["variability_part"] = late_part.round(3), sev_part.round(3), var_part.round(3)
    t["risk_score"] = (100 * (weights["late"] * late_part + weights["severity"] * sev_part + weights["variability"] * var_part)).round(1)
    t["risk_level"] = np.where(t["risk_score"] >= LEVELS["high"], "High", np.where(t["risk_score"] >= LEVELS["medium"], "Medium", "Low"))
    t["ranked"] = t["orders"] >= MIN_ORDERS_RANKED
    return t.sort_values(["ranked", "risk_score"], ascending=[False, False]).reset_index(drop=True)


def delay_model(df: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """Predict, when the order is placed, whether the seller will hand it to the carrier late."""
    d = df.copy()
    n = len(d)
    if n < 300 or d["is_late"].nunique() < 2:
        return dict(available=False, reason="Not enough seller shipments."), pd.DataFrame()
    i_val, i_test = int(n * 0.6), int(n * 0.8)
    tr = d.iloc[:i_val]
    top = tr["seller_id"].value_counts().head(40).index
    d["seller_grp"] = np.where(d["seller_id"].isin(top), d["seller_id"].str[:8], "other")
    d["purchase_hour"] = d["order_purchase_timestamp"].dt.hour
    d["purchase_dow"] = d["order_purchase_timestamp"].dt.day_of_week
    d["purchase_month"] = d["order_purchase_timestamp"].dt.month
    d["log_price"] = np.log1p(d["price"].fillna(0))
    if "freight" in d:
        d["log_freight"] = np.log1p(d["freight"].fillna(0))
    if "customer_state" in d:
        d["same_state"] = (d["customer_state"] == d["seller_state"]).astype(int)
    cat = [c for c in ("seller_grp", "seller_state", "customer_state", "product_category_name") if c in d]
    num = [c for c in ("allowed_days", "items", "log_price", "log_freight", "product_weight_g", "same_state",
                       "purchase_hour", "purchase_dow", "purchase_month") if c in d]
    for c in cat:
        d[c] = d[c].fillna("unknown").astype(str)
    for c in num:
        d[c] = d[c].astype(float).fillna(float(d[c].median()) if d[c].notna().any() else 0.0)
    feats = cat + num
    tr, va, te = d.iloc[:i_val], d.iloc[i_val:i_test], d.iloc[i_test:]

    def pipe(m):
        return Pipeline([("prep", ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=20,
                                                                           sparse_output=False), cat),
                                                     ("num", StandardScaler(), num)])), ("model", m)])
    models = {"Logistic Regression": pipe(LogisticRegression(max_iter=3000, C=0.5)),
              "Gradient Boosting": pipe(HistGradientBoostingClassifier(max_iter=250, learning_rate=0.06, max_depth=5, random_state=SEED))}
    p0 = tr["is_late"].mean()
    srate = (tr.groupby("seller_id")["is_late"].sum() + PRIOR_STRENGTH * p0) / (tr.groupby("seller_id").size() + PRIOR_STRENGTH)
    rule_name = "Business rule (seller's past late rate)"
    raw_val = {"Dummy baseline": np.full(len(va), p0), rule_name: va["seller_id"].map(srate).fillna(p0).to_numpy()}
    raw_test = {"Dummy baseline": np.full(len(te), p0), rule_name: te["seller_id"].map(srate).fillna(p0).to_numpy()}
    for name, m in models.items():
        m.fit(tr[feats], tr["is_late"])
        raw_val[name] = m.predict_proba(va[feats])[:, 1]
        raw_test[name] = m.predict_proba(te[feats])[:, 1]
    val_auc = {k: round(float(roc_auc_score(va["is_late"], v)), 4) if len(np.unique(v)) > 1 else 0.5 for k, v in raw_val.items()}
    chosen = max(models, key=lambda k: val_auc[k])
    cal = Calibrator("sigmoid").fit(raw_val[chosen], va["is_late"])
    p_cal = cal.transform(raw_test[chosen])
    results = {k: classification_metrics(te["is_late"], v) for k, v in raw_test.items()}
    out = dict(available=True, rows=dict(train=len(tr), validation=len(va), test=len(te)),
               split="chronological by purchase time: 60% train / 20% validation / 20% test",
               test_period=[str(te["order_purchase_timestamp"].min().date()), str(te["order_purchase_timestamp"].max().date())],
               features=feats, excluded=["order_delivered_carrier_date", "order_delivered_customer_date", "days_late", "review scores"],
               validation_roc_auc=val_auc, chosen_model=chosen, test_results=results,
               chosen_calibrated=classification_metrics(te["is_late"], p_cal),
               calibration=dict(raw=calibration_bins(te["is_late"], raw_test[chosen]), calibrated=calibration_bins(te["is_late"], p_cal)),
               curves={k: curves(te["is_late"].to_numpy(), v) for k, v in raw_test.items()},
               late_rate_test=round(float(te["is_late"].mean()), 4))
    scores = te[["vendor", "order_id", "order_purchase_timestamp", "shipping_limit_date", "is_late", "days_late"]].copy()
    for c in ("customer_state", "product_category_name"):
        if c in te:
            scores[c] = te[c].to_numpy()
    scores["late_probability"] = np.round(p_cal, 4)
    scores["days_late"] = scores["days_late"].round(1)
    scores["po_date"] = scores.pop("order_purchase_timestamp").dt.strftime("%Y-%m-%d")
    scores["scheduled_date"] = scores.pop("shipping_limit_date").dt.strftime("%Y-%m-%d")
    return out, scores


def patterns(df: pd.DataFrame) -> dict:
    def by(col, min_n=100, top=12, sort_by_group=False):
        if col not in df:
            return []
        g = df.groupby(col).agg(lines=("is_late", "size"), late_rate=("is_late", "mean"),
                                avg_days_late=("days_late", lambda s: s[s > 0].mean() if (s > 0).any() else 0)).reset_index()
        g = g[g["lines"] >= min_n]
        g = g.sort_values(col) if sort_by_group else g.sort_values("late_rate", ascending=False).head(top)
        g["late_rate"] = (g["late_rate"] * 100).round(1)
        g["avg_days_late"] = g["avg_days_late"].round(1)
        return g.rename(columns={col: "group"}).to_dict(orient="records")
    return dict(by_month=by("month", 200, sort_by_group=True), by_seller_state=by("seller_state"),
                by_category=by("product_category_name"), by_customer_state=by("customer_state"))


def main() -> None:
    ok, msg = available()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not ok:
        write_json(OUT_DIR / "summary.json", dict(available=False, reason=msg))
        print(f"Olist data not installed - skipped. {msg}")
        return
    t0 = time.time()
    df, info = load()
    print(f"Loaded {info['rows_used']:,} seller shipments from {info['vendors']:,} sellers, late rate {info['overall_late_rate']:.1%}")
    scores = vendor_scores(df)
    ranked = scores[scores["ranked"]]
    sens = []
    for w in ({"late": 1.0, "severity": 0.0, "variability": 0.0}, {"late": 0.34, "severity": 0.33, "variability": 0.33},
              {"late": 0.3, "severity": 0.5, "variability": 0.2}, {"late": 0.6, "severity": 0.2, "variability": 0.2}):
        alt = vendor_scores(df, w).set_index("vendor").loc[ranked["vendor"], "risk_score"]
        top_base = set(ranked.head(10)["vendor"])
        top_alt = set(alt.sort_values(ascending=False).head(10).index)
        sens.append(dict(weights=w, rank_spearman_vs_default=round(spearman(ranked["risk_score"].to_numpy(), alt.to_numpy()), 4),
                         top10_overlap=len(top_base & top_alt)))
    model, line_scores = delay_model(df)
    if model.get("available"):
        ch = model["chosen_model"]
        print(f"Seller-delay model: chosen {ch}, test ROC-AUC {model['test_results'][ch]['roc_auc']} vs seller-history rule "
              f"{model['test_results'][chr(66) + 'usiness rule (seller' + chr(39) + 's past late rate)']['roc_auc']}")
    late = df[df["is_late"] == 1]
    summary = dict(
        available=True, dataset="Olist Brazilian E-Commerce (Kaggle, CC BY-NC-SA 4.0)", data=info,
        definition="A seller shipment is LATE when the carrier received it after the seller's shipping deadline (shipping_limit_date).",
        kpis=dict(lines=len(df), late_rate_pct=round(100 * float(df["is_late"].mean()), 1),
                  vendors_total=int(df["seller_id"].nunique()), vendors_ranked=int(scores["ranked"].sum()),
                  high_risk_vendors=int(((scores["risk_level"] == "High") & scores["ranked"]).sum()),
                  median_days_late_when_late=round(float(late["days_late"].median()), 1) if len(late) else None,
                  customer_late_rate_pct=round(100 * float(df["customer_late"].mean()), 1) if "customer_late" in df else None,
                  customer_late_rate_when_seller_late_pct=round(100 * float(late["customer_late"].mean()), 1) if "customer_late" in df and len(late) else None,
                  customer_late_rate_when_seller_on_time_pct=round(100 * float(df.loc[df["is_late"] == 0, "customer_late"].mean()), 1) if "customer_late" in df else None),
        score_formula=dict(
            text=(f"Risk score = 100 x ({WEIGHTS['late']} x late part + {WEIGHTS['severity']} x severity part + "
                  f"{WEIGHTS['variability']} x hand-over variability part), each part capped at 1. "
                  f"Late part = smoothed late rate / {CAPS['late']:.0%}. Severity part = expected days late per shipment, relative to the "
                  f"average seller, / {CAPS['severity_days']:.0f}. Variability part = coefficient of variation of the days from order to carrier hand-over. "
                  f"High >= {LEVELS['high']}, Medium {LEVELS['medium']}-{LEVELS['high'] - 0.1}, Low < {LEVELS['medium']}. "
                  f"Sellers with fewer than {MIN_ORDERS_RANKED} shipments are listed but not ranked."),
            weights=WEIGHTS, caps=CAPS, prior_strength=PRIOR_STRENGTH),
        weight_sensitivity=sens, delay_model=model, patterns=patterns(df),
        limitations=[
            "One Brazilian online marketplace, 2016-2018. Sellers are small and medium businesses, not industrial suppliers.",
            "Orders with more than one seller are excluded, because the carrier hand-over date is recorded per order.",
            "Seller names are anonymised; sellers are shown by the first 8 characters of their id plus city and state.",
            "Risk scores describe past shipping behaviour only. They are not a judgement on a seller's current status.",
        ],
        seconds=round(time.time() - t0, 1))
    scores.to_csv(OUT_DIR / "vendor_scores.csv", index=False)
    if len(line_scores):
        line_scores.to_csv(OUT_DIR / "line_scores_test.csv", index=False)
    write_json(OUT_DIR / "summary.json", summary)
    print(f"Saved outputs/suppliers/ ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
