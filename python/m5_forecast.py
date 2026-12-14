"""
Inventory module - M5 Walmart demand forecasting + POTENTIAL shortage risk.

REAL DATA: M5 Forecasting (Walmart unit sales, calendar, prices).
          Put the Kaggle files in data/raw/m5/ :
              calendar.csv, sell_prices.csv, sales_train_evaluation.csv
          (sales_train_validation.csv also works). See README.md.

WHAT M5 DOES NOT HAVE: stock-on-hand, deliveries, or recorded stock-outs.
So shortage risk here is ALWAYS "under a stated stock assumption", never a
claim about real Walmart stock-outs. The assumptions are listed in ASSUMPTIONS
below, saved in the output, and shown on the website.

WHAT THIS SCRIPT DOES
  1. Picks one store and its N best-selling items (configurable).
  2. Builds features that are known at the forecast origin (lags of 28+ days,
     rolling means, weekday, events, SNAP days, price).
  3. Time-based backtest - 3 rolling 28-day windows at the end of the data:
       Seasonal naive (repeat last week) | 28-day moving average | Gradient boosting (Poisson)
     Metrics: MAE, RMSE, WAPE, RMSSE (the M5 scale-free error), bias.
  4. For the LAST window: turns each forecast into a shortage-risk estimate under
     the stock assumption, then checks the warnings against what really sold.
  5. Saves outputs/m5/ (summary.json, item_risk.csv, item_forecasts.csv).

Run:  python python/m5_forecast.py
      python python/m5_forecast.py --store TX_2 --items 300
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingRegressor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_RAW, OUTPUTS, write_json  # noqa: E402

M5_DIR = DATA_RAW / "m5"
OUT_DIR = OUTPUTS / "m5"
HORIZON = 28
FOLDS = 3
HISTORY_DAYS = 900          # training days kept before each origin (keeps it fast)
SEED = 42

ASSUMPTIONS = dict(
    stock_cover_days=14,     # assumed stock on hand at the origin = 14 days of recent average sales
    lead_time_days=7,        # days from placing a replenishment order to receiving it
    review_period_days=7,    # how often stock is checked / ordered
    service_level=0.95,      # target chance of NOT running short during lead time
    note=("M5 has no stock-on-hand data. We ASSUME each item starts the forecast window with "
          "14 days of its recent average sales in stock, and that a new order takes 7 days to arrive. "
          "Change these in the What-If tool to see how the picture changes."),
)


# ----------------------------------------------------------------------- loading
def find_sales_file() -> Path | None:
    for name in ("sales_train_evaluation.csv", "sales_train_validation.csv"):
        if (M5_DIR / name).exists():
            return M5_DIR / name
    return None


def available() -> tuple[bool, str]:
    missing = [f for f in ("calendar.csv", "sell_prices.csv") if not (M5_DIR / f).exists()]
    if find_sales_file() is None:
        missing.append("sales_train_evaluation.csv")
    if missing:
        return False, f"Missing in data/raw/m5/: {', '.join(missing)}"
    return True, "ok"


def load(store: str, n_items: int) -> tuple[pd.DataFrame, dict]:
    sales_path = find_sales_file()
    head = pd.read_csv(sales_path, nrows=0).columns.tolist()
    id_cols = ["id", "item_id", "dept_id", "cat_id", "store_id", "state_id"]
    day_cols = [c for c in head if c.startswith("d_")]
    dtypes = {c: "int16" for c in day_cols}
    chunks = []
    for ch in pd.read_csv(sales_path, dtype=dtypes, chunksize=5000):
        chunks.append(ch[ch["store_id"] == store])
    wide = pd.concat(chunks).copy()
    if wide.empty:
        stores = pd.read_csv(sales_path, usecols=["store_id"])["store_id"].unique().tolist()
        raise SystemExit(f"Store {store} not found. Available stores: {stores}")
    last365 = day_cols[-365:]
    wide["recent_units"] = wide[last365].sum(axis=1)
    wide = wide.sort_values("recent_units", ascending=False).head(n_items)
    long = wide.melt(id_vars=id_cols, value_vars=day_cols, var_name="d", value_name="sales")
    cal = pd.read_csv(M5_DIR / "calendar.csv")
    state = wide["state_id"].iloc[0]
    snap_col = f"snap_{state}"
    cal["event"] = cal["event_name_1"].notna().astype(int)
    cal["date"] = pd.to_datetime(cal["date"])
    long = long.merge(cal[["d", "date", "wm_yr_wk", "event", snap_col]].rename(columns={snap_col: "snap"}), on="d", how="left")
    prices = pd.read_csv(M5_DIR / "sell_prices.csv")
    prices = prices[prices["store_id"] == store]
    long = long.merge(prices[["item_id", "wm_yr_wk", "sell_price"]], on=["item_id", "wm_yr_wk"], how="left")
    long["day"] = long["d"].str[2:].astype(int)
    long = long.sort_values(["item_id", "day"]).reset_index(drop=True)
    info = dict(sales_file=sales_path.name, store=store, state=state, items=int(wide.shape[0]),
                days=len(day_cols), first_date=str(long["date"].min().date()), last_date=str(long["date"].max().date()))
    return long, info


# ----------------------------------------------------------------------- features
def add_features(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("item_id")["sales"]
    df["lag_28"] = g.shift(28)
    df["lag_35"] = g.shift(35)
    df["lag_42"] = g.shift(42)
    s28 = g.shift(28)
    df["rmean_7"] = s28.groupby(df["item_id"]).transform(lambda s: s.rolling(7, min_periods=1).mean())
    df["rmean_28"] = s28.groupby(df["item_id"]).transform(lambda s: s.rolling(28, min_periods=1).mean())
    df["rstd_28"] = s28.groupby(df["item_id"]).transform(lambda s: s.rolling(28, min_periods=2).std())
    df["dow"] = df["date"].dt.day_of_week
    df["month"] = df["date"].dt.month
    df["mday"] = df["date"].dt.day
    gp = df.groupby("item_id")["sell_price"]
    df["price_rel"] = df["sell_price"] / gp.transform(lambda s: s.rolling(56, min_periods=1).mean())
    df["item_code"] = df["item_id"].astype("category").cat.codes
    return df


FEATS = ["lag_28", "lag_35", "lag_42", "rmean_7", "rmean_28", "rstd_28", "dow", "month", "mday",
         "event", "snap", "sell_price", "price_rel", "item_code"]


# ----------------------------------------------------------------------- metrics
def errors(y, f, scale) -> dict:
    y = np.asarray(y, float)
    f = np.asarray(f, float)
    e = f - y
    return dict(mae=round(float(np.abs(e).mean()), 4), rmse=round(float(np.sqrt((e ** 2).mean())), 4),
                wape=round(float(np.abs(e).sum() / max(y.sum(), 1e-9)), 4), bias=round(float(e.mean()), 4),
                rmsse=round(float(np.sqrt((e ** 2).mean() / scale)), 4) if scale > 0 else None)


def forecast_window(df: pd.DataFrame, origin_day: int) -> pd.DataFrame:
    """Forecast days origin+1 .. origin+28 using only data up to origin_day."""
    hist = df[(df["day"] <= origin_day) & (df["day"] > origin_day - HISTORY_DAYS)]
    fut = df[(df["day"] > origin_day) & (df["day"] <= origin_day + HORIZON)].copy()
    train = hist.dropna(subset=["lag_42"])
    model = HistGradientBoostingRegressor(loss="poisson", max_iter=300, learning_rate=0.06, max_leaf_nodes=63,
                                          min_samples_leaf=40, categorical_features=[FEATS.index("item_code")],
                                          random_state=SEED)
    model.fit(train[FEATS], train["sales"])
    fut["f_gbm"] = np.clip(model.predict(fut[FEATS]), 0, None)
    last7 = hist[hist["day"] > origin_day - 7].pivot_table(index="item_id", columns="dow", values="sales")
    fut["f_snaive"] = [last7.at[i, d] if (i in last7.index and d in last7.columns) else 0.0
                       for i, d in zip(fut["item_id"], fut["dow"])]
    ma = hist[hist["day"] > origin_day - 28].groupby("item_id")["sales"].mean()
    fut["f_ma28"] = fut["item_id"].map(ma).fillna(0.0)
    return fut


def rmsse_scale(df: pd.DataFrame, origin_day: int) -> pd.Series:
    h = df[df["day"] <= origin_day]
    d = h.groupby("item_id")["sales"].diff()
    return (d ** 2).groupby(h["item_id"]).mean()


# ----------------------------------------------------------------- shortage risk
def shortage_table(fut: pd.DataFrame, hist: pd.DataFrame, residual_sd: pd.Series, a: dict,
                   demand_change_pct: float = 0.0, forecast_col: str = "f_gbm") -> pd.DataFrame:
    """Per item: assumed stock, days of cover, chance of running short before a new order arrives."""
    L, R, z = a["lead_time_days"], a["review_period_days"], norm.ppf(a["service_level"])
    k = 1 + demand_change_pct / 100.0
    recent = hist.groupby("item_id")["sales"].apply(lambda s: s.tail(28).mean())
    rows = []
    for item, g in fut.groupby("item_id"):
        g = g.sort_values("day")
        f = g[forecast_col].to_numpy() * k
        mu_daily = max(float(f.mean()), 1e-6)
        on_hand = float(math.floor(recent.get(item, 0.0) * a["stock_cover_days"]))
        mu_L = float(f[:L].sum()) if L <= len(f) else mu_daily * L
        sd = float(residual_sd.get(item, residual_sd.median() if len(residual_sd) else 1.0)) * math.sqrt(k)
        sd_L = max(sd * math.sqrt(L), 0.5)
        p_short = float(1 - norm.cdf((on_hand + 0.5 - mu_L) / sd_L))
        reorder_point = mu_L + z * sd_L
        order_up_to = mu_daily * (L + R) + z * sd * math.sqrt(L + R)
        days_cover = on_hand / mu_daily
        status = "Critical" if days_cover < L else ("Reorder" if on_hand <= reorder_point else "OK")
        actual = g["sales"].to_numpy() * k
        cum = np.cumsum(actual)
        short_idx = np.argmax(cum > on_hand) if (cum > on_hand).any() else None
        rows.append(dict(
            item_id=item, dept_id=g["dept_id"].iloc[0], cat_id=g["cat_id"].iloc[0],
            recent_daily_sales=round(float(recent.get(item, 0.0)), 2), forecast_daily=round(mu_daily, 2),
            assumed_on_hand=int(on_hand), days_of_cover=round(days_cover, 1), lead_time_demand=round(mu_L, 1),
            lead_time_sd=round(sd_L, 2), shortage_probability=round(p_short, 4), reorder_point=round(reorder_point, 1),
            status=status, suggested_order_qty=int(max(math.ceil(order_up_to - on_hand), 0)) if status != "OK" else 0,
            actual_lead_time_demand=round(float(actual[:L].sum()), 1),
            realised_shortage_in_lead_time=bool(actual[:L].sum() > on_hand),
            first_shortage_day=int(short_idx) + 1 if short_idx is not None else None,
            unit_price=round(float(g["sell_price"].dropna().iloc[-1]), 2) if g["sell_price"].notna().any() else None,
        ))
    return pd.DataFrame(rows)


def warning_quality(tab: pd.DataFrame, flag_col: str = "warn") -> dict:
    y = tab["realised_shortage_in_lead_time"].astype(bool)
    w = tab[flag_col].astype(bool)
    tp, fp, fn = int((w & y).sum()), int((w & ~y).sum()), int((~w & y).sum())
    lead = tab.loc[w & tab["first_shortage_day"].notna(), "first_shortage_day"]
    return dict(warnings=int(w.sum()), realised_shortages=int(y.sum()), true_warnings=tp, false_alarms=fp,
                missed_shortages=fn, precision=round(tp / (tp + fp), 4) if tp + fp else None,
                recall=round(tp / (tp + fn), 4) if tp + fn else None,
                median_days_of_notice=float(lead.median()) if len(lead) else None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="CA_1")
    ap.add_argument("--items", type=int, default=200)
    args = ap.parse_args()
    ok, msg = available()
    if not ok:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        write_json(OUT_DIR / "summary.json", dict(available=False, reason=msg))
        print(f"M5 data not installed - skipped. {msg}")
        return
    t0 = time.time()
    df, info = load(args.store, args.items)
    print(f"Loaded store {info['store']}: {info['items']} items x {info['days']} days ({info['first_date']} -> {info['last_date']})")
    df = add_features(df)
    last_day = int(df["day"].max())
    origins = [last_day - HORIZON * k for k in range(FOLDS, 0, -1)]

    fold_results, fold_frames = [], {}
    for origin in origins:
        fut = forecast_window(df, origin)
        scale = rmsse_scale(df, origin)
        res = {"origin_day": origin, "origin_date": str(df.loc[df["day"] == origin, "date"].iloc[0].date())}
        for col, label in (("f_snaive", "Seasonal naive (last week)"), ("f_ma28", "28-day moving average"),
                           ("f_gbm", "Gradient boosting (Poisson)")):
            per_item = []
            for item, g in fut.groupby("item_id"):
                per_item.append(errors(g["sales"], g[col], float(scale.get(item, 0)))["rmsse"])
            e = errors(fut["sales"], fut[col], 1.0)
            e["rmsse"] = round(float(np.nanmean([v for v in per_item if v is not None])), 4)
            res[label] = e
        fold_results.append(res)
        fold_frames[origin] = fut
        print(f"  origin {res['origin_date']}: WAPE  naive {res['Seasonal naive (last week)']['wape']:.3f}"
              f"  MA28 {res['28-day moving average']['wape']:.3f}  GBM {res['Gradient boosting (Poisson)']['wape']:.3f}")
    models = ["Seasonal naive (last week)", "28-day moving average", "Gradient boosting (Poisson)"]
    mean_scores = {m: {k: round(float(np.mean([f[m][k] for f in fold_results])), 4) for k in ("mae", "rmse", "wape", "rmsse", "bias")}
                   for m in models}

    # residual spread per item from the earlier folds (used for uncertainty in the last fold)
    early = pd.concat([fold_frames[o] for o in origins[:-1]])
    residual_sd = (early["sales"] - early["f_gbm"]).groupby(early["item_id"]).std().fillna(1.0).clip(lower=0.5)
    last_origin = origins[-1]
    fut = fold_frames[last_origin]
    hist = df[df["day"] <= last_origin]
    tab = shortage_table(fut, hist, residual_sd, ASSUMPTIONS)
    # Best-sellers whose sales suddenly stopped: the classic M5 sign of an UNRECORDED stock-out.
    longrun = hist[hist["day"] > last_origin - 365].groupby("item_id")["sales"].mean()
    tab["longrun_daily_sales"] = tab["item_id"].map(longrun).round(2)
    tab["sales_stopped_flag"] = (tab["recent_daily_sales"] < 0.2 * tab["longrun_daily_sales"]) & (tab["longrun_daily_sales"] >= 1)
    tab["warn"] = tab["status"].isin(["Critical", "Reorder"]) | (tab["shortage_probability"] >= 0.5)
    # naive comparison: same rules but the moving-average forecast
    tab_naive = shortage_table(fut, hist, residual_sd, ASSUMPTIONS, forecast_col="f_ma28")
    tab_naive["warn"] = tab_naive["status"].isin(["Critical", "Reorder"]) | (tab_naive["shortage_probability"] >= 0.5)
    quality = dict(model=warning_quality(tab), moving_average=warning_quality(tab_naive),
                   meaning="A 'realised shortage' means real sales during the lead time were larger than the ASSUMED stock. "
                           "It is not a recorded Walmart stock-out.")
    print("Shortage warnings (last window):", quality["model"])

    # sensitivity: how many items look risky under other assumptions?
    sens = []
    for cover in (7, 10, 14, 21, 28):
        for lead in (3, 7, 14):
            a = dict(ASSUMPTIONS, stock_cover_days=cover, lead_time_days=lead)
            t = shortage_table(fut, hist, residual_sd, a)
            sens.append(dict(stock_cover_days=cover, lead_time_days=lead,
                             critical=int((t["status"] == "Critical").sum()), reorder=int((t["status"] == "Reorder").sum()),
                             mean_shortage_probability=round(float(t["shortage_probability"].mean()), 4)))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fut_out = fut[["item_id", "dept_id", "cat_id", "date", "day", "sales", "f_snaive", "f_ma28", "f_gbm", "sell_price"]].copy()
    fut_out["date"] = fut_out["date"].dt.strftime("%Y-%m-%d")
    hist_tail = df[(df["day"] > last_origin - 56) & (df["day"] <= last_origin)][["item_id", "date", "day", "sales"]].copy()
    hist_tail["date"] = hist_tail["date"].dt.strftime("%Y-%m-%d")
    fut_out.round(3).to_csv(OUT_DIR / "item_forecasts.csv", index=False)
    hist_tail.to_csv(OUT_DIR / "item_history.csv", index=False)
    tab.drop(columns=["warn"]).to_csv(OUT_DIR / "item_risk.csv", index=False)
    residual_sd.rename("residual_sd").to_csv(OUT_DIR / "residual_sd.csv")
    summary = dict(available=True, data=info, horizon_days=HORIZON, folds=fold_results, mean_scores=mean_scores,
                   chosen_forecast="Gradient boosting (Poisson)",
                   evaluation="Rolling-origin backtest: 3 consecutive 28-day windows at the end of the data. "
                              "Each window is forecast using only earlier days.",
                   assumptions=ASSUMPTIONS, last_window=dict(origin_day=last_origin,
                                                              origin_date=fold_results[-1]["origin_date"]),
                   status_counts=tab["status"].value_counts().to_dict(), warning_quality=quality,
                   sales_stopped_items=int(tab["sales_stopped_flag"].sum()),
                   sensitivity=sens,
                   limitations=[
                       "No stock-on-hand, deliveries or stock-out labels exist in M5. All shortage figures depend on the stated assumptions.",
                       "Zero-sales days may be real zero demand OR an unrecorded stock-out. We cannot tell them apart. Items whose recent "
                       "sales fell below 20% of their 1-year average are flagged 'sales stopped - possible stock-out already'.",
                       f"Only one store ({info['store']}) and its {info['items']} best-selling items are modelled, to keep it fast.",
                       "Uncertainty uses forecast errors from earlier windows and assumes roughly normal lead-time demand.",
                   ],
                   seconds=round(time.time() - t0, 1))
    write_json(OUT_DIR / "summary.json", summary)
    print(f"Saved outputs/m5/ ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
