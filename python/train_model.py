"""
Step 4 - Shipment-delay model lab (real DataCo data).

GOAL      : for one customer order, estimate the chance that it will arrive LATE,
            explain WHY, and say HOW RELIABLE that estimate is.
DATA      : the `shipments` table in MySQL (10,000 real DataCo orders). If MySQL is
            not reachable, the same rows are read from data/processed/shipments_sample.csv.
WHEN USED : the moment an order is placed - so only facts known THEN are inputs.

TIME-BASED SPLIT (never random):
    oldest 60%  -> TRAIN        every model learns here
    next   10%  -> VALID-A      choose the model (with all of VALID) and fit the calibrator
    next   10%  -> VALID-B      choose the alert threshold and the conformal level
    newest 20%  -> TEST         touched ONCE at the very end, after every choice is fixed

MODELS COMPARED (same split, same inputs):
    Dummy baseline, Shipping-mode business rule, Logistic Regression, Random Forest,
    Gradient Boosting (scikit-learn HistGradientBoosting), XGBoost (if installed).

WHAT IS SAVED
    outputs/late_delivery_model.joblib   model + calibrator + threshold + explainer data
    outputs/model_metrics.json           every number shown on the Model Lab page
    outputs/shap_global.json             global explanations + stability checks
    outputs/shipment_test_scores.csv     calibrated scores for the test-period orders
    MySQL shipment_risk_scores           the same scores (if MySQL is reachable)

Run:  python python/train_model.py            (full run, ~2-4 minutes)
      python python/train_model.py --quick    (skips the slower robustness checks)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sqlalchemy import inspect, text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_PROCESSED, DATA_RAW, OUTPUTS, ROOT, get_engine, write_json  # noqa: E402
from ml_core import (CAT_FEATURES, FEATURE_LABELS, FEATURES, FORBIDDEN, NUM_FEATURES, SEED, TARGET,  # noqa: E402
                     Calibrator, ConformalSets, ExactShap, ShippingModeRule, add_time_features,
                     calibration_bins, choose_calibrator, classification_metrics, curves, describe_contributions,
                     make_pipeline, paired_bootstrap_auc, risk_band, spearman, threshold_table)

warnings.filterwarnings("ignore", category=UserWarning)

# ---- documented business settings (change here, re-run, and the whole site updates) ----
COST_MISSED_DELAY = 3.0    # cost of NOT warning about an order that turns out late
COST_FALSE_ALARM = 1.0     # cost of checking an order that turns out fine
BANDS = dict(medium_min=0.40, high_min=0.70)   # calibrated probability bands
CONFORMAL_ALPHA = 0.10     # 90% target coverage for prediction sets
SHAP_BACKGROUND = 40       # background orders used to "switch off" a feature
SHAP_GLOBAL_ROWS = 300     # test orders explained for the global picture
SHAP_PERMUTATIONS = 16


def try_xgboost():
    try:
        from xgboost import XGBClassifier  # noqa: F401
        import xgboost
        return XGBClassifier, xgboost.__version__
    except Exception as e:  # pragma: no cover - depends on the computer
        return None, str(e)


def model_factories() -> tuple[dict, dict]:
    f = {
        "Logistic Regression": lambda: make_pipeline(LogisticRegression(max_iter=2000, random_state=SEED)),
        "Random Forest": lambda: make_pipeline(RandomForestClassifier(
            n_estimators=300, min_samples_leaf=5, n_jobs=-1, random_state=SEED)),
        "Gradient Boosting": lambda: make_pipeline(HistGradientBoostingClassifier(
            max_iter=200, learning_rate=0.08, max_depth=4, random_state=SEED)),
    }
    xgb_cls, info = try_xgboost()
    status = {"XGBoost": {"available": xgb_cls is not None, "detail": info}}
    if xgb_cls is not None:
        f["XGBoost"] = lambda: make_pipeline(xgb_cls(
            n_estimators=300, max_depth=4, learning_rate=0.08, subsample=0.9, colsample_bytree=0.9,
            eval_metric="logloss", random_state=SEED, n_jobs=2))
    return f, status


def load_shipments(source: str) -> tuple[pd.DataFrame, str]:
    if source in ("auto", "db"):
        try:
            eng = get_engine()
            df = pd.read_sql(text("SELECT * FROM shipments ORDER BY order_date, order_id"), eng)
            if len(df):
                return df, "MySQL table `shipments`"
        except Exception as e:
            if source == "db":
                raise
            print(f"  (MySQL not reachable: {type(e).__name__}. Reading the CSV instead.)")
    path = DATA_PROCESSED / "shipments_sample.csv"
    df = pd.read_csv(path).sort_values(["order_date", "order_id"]).reset_index(drop=True)
    return df, f"CSV {path.relative_to(ROOT)} (identical rows to the MySQL table)"


def file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def full_dataco_orders() -> pd.DataFrame | None:
    """All non-cancelled DataCo orders (no 10k sample) - used only for a robustness check."""
    raw = DATA_RAW / "DataCoSupplyChainDataset.csv"
    if not raw.exists():
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from prepare_shipments import USE_COLS, aggregate_orders  # noqa: E402
    df = pd.read_csv(raw, encoding="latin-1", usecols=list(USE_COLS)).rename(columns=USE_COLS)
    df["order_date"] = pd.to_datetime(df["order_date"], format="%m/%d/%Y %H:%M")
    po = aggregate_orders(df)
    po = po[po["delivery_status"] != "Shipping canceled"].sort_values(["order_date", "order_id"]).reset_index(drop=True)
    return po


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["auto", "db", "csv"], default="auto")
    ap.add_argument("--quick", action="store_true", help="skip full-data robustness + exact SHAP check")
    args = ap.parse_args()
    t0 = time.time()
    rng = np.random.default_rng(SEED)

    raw_df, source_text = load_shipments(args.source)
    df = add_time_features(raw_df)
    print(f"Loaded {len(df):,} orders from {source_text}.")
    assert not (set(FEATURES) & FORBIDDEN), "A forbidden (after-delivery) column is used as input!"
    df = df.sort_values(["order_date", "order_id"]).reset_index(drop=True)

    n = len(df)
    i_va, i_vb, i_te = int(n * 0.60), int(n * 0.70), int(n * 0.80)
    train, val_a, val_b, test = df.iloc[:i_va], df.iloc[i_va:i_vb], df.iloc[i_vb:i_te], df.iloc[i_te:]
    val = df.iloc[i_va:i_te]
    for a, b in ((train, val_a), (val_a, val_b), (val_b, test)):
        assert pd.to_datetime(a["order_date"]).max() <= pd.to_datetime(b["order_date"]).min()
    assert not (set(train["order_id"]) & set(test["order_id"]))
    split_info = {}
    for name, part in (("train", train), ("validation_a", val_a), ("validation_b", val_b), ("test", test)):
        split_info[name] = dict(rows=len(part), start=str(part["order_date"].min()), end=str(part["order_date"].max()),
                                late_rate=round(float(part[TARGET].mean()), 4))
        print(f"  {name:13s} {len(part):5,}  {part['order_date'].min()} -> {part['order_date'].max()}")

    X_tr, y_tr = train[FEATURES], train[TARGET]
    factories, extra_status = model_factories()

    # ---------------- 1) fit every model on TRAIN only ---------------------------------
    fitted, val_scores, raw_val, raw_test = {}, {}, {}, {}
    dummy = DummyClassifier(strategy="prior").fit(X_tr, y_tr)
    rule = ShippingModeRule().fit(X_tr, y_tr)
    baselines = {
        "Dummy baseline": (dummy.predict_proba(val[FEATURES])[:, 1], dummy.predict_proba(test[FEATURES])[:, 1]),
        "Business rule (shipping mode)": (rule.predict_proba_late(val[FEATURES]), rule.predict_proba_late(test[FEATURES])),
    }
    for name, (pv, pt) in baselines.items():
        raw_val[name], raw_test[name] = pv, pt
    fit_seconds = {}
    for name, make in factories.items():
        t = time.time()
        fitted[name] = make().fit(X_tr, y_tr)
        fit_seconds[name] = round(time.time() - t, 2)
        raw_val[name] = fitted[name].predict_proba(val[FEATURES])[:, 1]
        raw_test[name] = fitted[name].predict_proba(test[FEATURES])[:, 1]
    for name, pv in raw_val.items():
        varied = len(np.unique(pv)) > 1
        val_scores[name] = dict(roc_auc=round(float(roc_auc_score(val[TARGET], pv)), 4) if varied else 0.5,
                                pr_auc=round(float(average_precision_score(val[TARGET], pv)), 4),
                                brier=round(float(brier_score_loss(val[TARGET], pv)), 4))
        print(f"  validation  {name:32s} ROC-AUC {val_scores[name]['roc_auc']:.4f}  PR-AUC {val_scores[name]['pr_auc']:.4f}")

    best_name = max(factories, key=lambda k: (val_scores[k]["roc_auc"], val_scores[k]["pr_auc"]))
    best = fitted[best_name]
    print(f"Chosen on validation data (highest ROC-AUC, PR-AUC as tie-break): {best_name}")

    # ---------------- 2) calibration (fit on VALID-A, checked on VALID-B) -----------------
    pa = best.predict_proba(val_a[FEATURES])[:, 1]
    pb = best.predict_proba(val_b[FEATURES])[:, 1]
    calibrator, cal_scores = choose_calibrator(pa, val_a[TARGET], pb, val_b[TARGET])
    print(f"Calibration method chosen: {calibrator.method}  (Brier on VALID-B: {cal_scores})")
    pb_cal = calibrator.transform(pb)

    # ---------------- 3) threshold + conformal on VALID-B ------------------------------
    val_thr = threshold_table(val_b[TARGET], pb_cal, COST_MISSED_DELAY, COST_FALSE_ALARM)
    best_cost = min(val_thr, key=lambda r: (r["cost_per_order"], -r["threshold"]))
    best_f1 = max(val_thr, key=lambda r: r["f1"])
    threshold = best_cost["threshold"]
    conformal = ConformalSets(CONFORMAL_ALPHA).fit(pb_cal, val_b[TARGET])
    print(f"Alert threshold (lowest expected cost, missed delay = {COST_MISSED_DELAY} x false alarm): {threshold}")

    # ---------------- 4) TEST - used once ----------------------------------------------
    y_te = test[TARGET].to_numpy()
    p_raw = raw_test[best_name]
    p_cal = calibrator.transform(p_raw)
    results = {name: classification_metrics(y_te, p) for name, p in raw_test.items()}
    chosen_eval = dict(
        raw_at_0_5=classification_metrics(y_te, p_raw, 0.5),
        calibrated_at_0_5=classification_metrics(y_te, p_cal, 0.5),
        calibrated_at_chosen_threshold=classification_metrics(y_te, p_cal, threshold),
    )
    test_curves = {name: curves(y_te, p) for name, p in raw_test.items()}
    calib = dict(method=calibrator.method, brier_validation_b=cal_scores,
                 raw=calibration_bins(y_te, p_raw), calibrated=calibration_bins(y_te, p_cal),
                 brier_raw=chosen_eval["raw_at_0_5"]["brier"], brier_calibrated=chosen_eval["calibrated_at_0_5"]["brier"],
                 ece_raw=chosen_eval["raw_at_0_5"]["ece"], ece_calibrated=chosen_eval["calibrated_at_0_5"]["ece"])
    print("\nTEST RESULTS (newest 20% of orders, used once; threshold 0.5, raw scores)")
    print(f"{'Model':34s}{'Acc':>7}{'Prec':>7}{'Rec':>7}{'F1':>7}{'AUC':>7}{'PR-AUC':>8}{'Brier':>7}")
    for name, r in results.items():
        tag = "  <- chosen" if name == best_name else ""
        print(f"{name:34s}{r['accuracy']:7.3f}{r['precision']:7.3f}{r['recall']:7.3f}{r['f1']:7.3f}"
              f"{r['roc_auc']:7.3f}{r['pr_auc']:8.3f}{r['brier']:7.3f}{tag}")

    bands_df = pd.DataFrame({"p": p_cal, "late": y_te})
    bands_df["band"] = bands_df["p"].map(lambda v: risk_band(v, BANDS))
    band_summary = {b: dict(orders=int((bands_df["band"] == b).sum()),
                            actual_late_rate=round(float(bands_df.loc[bands_df["band"] == b, "late"].mean()), 4)
                            if (bands_df["band"] == b).any() else None,
                            mean_predicted=round(float(bands_df.loc[bands_df["band"] == b, "p"].mean()), 4)
                            if (bands_df["band"] == b).any() else None)
                    for b in ("Low", "Medium", "High")}
    conformal_eval = conformal.evaluate(p_cal, y_te)
    print("Risk bands on test:", band_summary)
    print("Conformal sets on test:", conformal_eval)

    # early warning: if managers can only check the top k% riskiest orders, how many delays are caught?
    order_idx = np.argsort(-p_cal, kind="stable")
    budget = []
    for share in (0.05, 0.10, 0.20, 0.30, 0.50):
        k = max(int(len(p_cal) * share), 1)
        caught = int(y_te[order_idx[:k]].sum())
        rule_idx = np.argsort(-raw_test["Business rule (shipping mode)"], kind="stable")[:k]
        budget.append(dict(review_share=share, orders_reviewed=k, delays_caught=caught,
                           precision=round(caught / k, 4), share_of_all_delays=round(caught / max(int(y_te.sum()), 1), 4),
                           rule_delays_caught=int(y_te[rule_idx].sum())))
    lead_days = test.loc[p_cal >= threshold, "scheduled_days"]
    early_warning = dict(
        note="A warning is raised when the order is placed, before it ships. 'Days of notice' = scheduled shipping days "
             "for warned orders (time between the warning and the promised delivery).",
        warned_orders=int((p_cal >= threshold).sum()),
        avg_days_of_notice=round(float(lead_days.mean()), 2) if len(lead_days) else None,
        false_alarms=chosen_eval["calibrated_at_chosen_threshold"]["false_alarms"],
        missed_delays=chosen_eval["calibrated_at_chosen_threshold"]["missed_delays"],
        alert_budget=budget)

    # ---------------- 5) does ML add value over the rule? -------------------------------
    boot_rule = paired_bootstrap_auc(y_te, p_raw, raw_test["Business rule (shipping mode)"])
    boot_lr = paired_bootstrap_auc(y_te, p_raw, raw_test["Logistic Regression"]) if best_name != "Logistic Regression" else None
    within_mode = []
    for mode, g in test.assign(p=p_raw).groupby("shipping_mode"):
        varied = g[TARGET].nunique() > 1
        within_mode.append(dict(shipping_mode=mode, orders=len(g), late_rate=round(float(g[TARGET].mean()), 4),
                                roc_auc_within_mode=round(float(roc_auc_score(g[TARGET], g["p"])), 4) if varied else None))
    mode_audit = (df.groupby("shipping_mode").agg(orders=(TARGET, "size"), late_rate=(TARGET, "mean"),
                                                  scheduled_days=("scheduled_days", "mean"),
                                                  min_actual=("actual_days", "min"), max_actual=("actual_days", "max"))
                  .reset_index().round(4).to_dict(orient="records"))
    print(f"AUC gain over the rule: {boot_rule}")

    # ---------------- 5b) model monitoring (replay of the test period, month by month) -----
    monitoring = monitor_by_month(train, test, p_cal)

    # ---------------- 6) robustness and comparison experiments --------------------------
    experiments = {}
    # (a) reproduce the historical protocol (refit on train+valid, rule vs LR vs GB)
    trainval = df.iloc[:i_te]
    hist = {}
    rule_tv = ShippingModeRule().fit(trainval[FEATURES], trainval[TARGET])
    hist["Business rule (shipping mode)"] = round(float(roc_auc_score(y_te, rule_tv.predict_proba_late(test[FEATURES]))), 4)
    for name in ("Logistic Regression", "Gradient Boosting"):
        m = factories[name]().fit(trainval[FEATURES], trainval[TARGET])
        hist[name] = round(float(roc_auc_score(y_te, m.predict_proba(test[FEATURES])[:, 1])), 4)
    experiments["historical_reproduction"] = dict(
        protocol="Earlier project version: refit on train+validation (80%), score the newest 20% once.",
        reported_before={"Business rule (shipping mode)": 0.7465, "Logistic Regression": 0.7523, "Gradient Boosting": 0.7637},
        reproduced_now=hist,
        matches=all(abs(hist[k] - v) <= 0.002 for k, v in
                    {"Business rule (shipping mode)": 0.7465, "Logistic Regression": 0.7523, "Gradient Boosting": 0.7637}.items()))
    print("Historical reproduction:", experiments["historical_reproduction"]["reproduced_now"])

    # (a2) a richer business rule suggested by the SHAP analysis: shipping mode + noon cut-off.
    #      Learned from TRAIN only (late rate per mode x before/after 12:00), scored once on test.
    experiments["rule_with_noon_cutoff"] = noon_rule_experiment(train, test, p_raw)
    print("Rule with noon cut-off:", experiments["rule_with_noon_cutoff"])

    # (b) feature-group ablation with the chosen model family
    groups = {
        "All 13 inputs": FEATURES,
        "Without shipping mode & scheduled days": [f for f in FEATURES if f not in ("shipping_mode", "scheduled_days")],
        "Only shipping mode & scheduled days": ["shipping_mode", "scheduled_days"],
        "Without order time (month, weekday, hour)": [f for f in FEATURES if f not in ("order_month", "order_dayofweek", "order_hour")],
        "Only order time (month, weekday, hour)": ["order_month", "order_dayofweek", "order_hour"],
    }
    model_proto = factories[best_name]().named_steps["model"]
    from sklearn.base import clone
    ablation = []
    for label, feats in groups.items():
        cat = [f for f in feats if f in CAT_FEATURES]
        num = [f for f in feats if f in NUM_FEATURES]
        pipe = make_pipeline(clone(model_proto), cat, num).fit(train[feats], train[TARGET])
        ablation.append(dict(feature_set=label, n_features=len(feats),
                             validation_roc_auc=round(float(roc_auc_score(val[TARGET], pipe.predict_proba(val[feats])[:, 1])), 4),
                             test_roc_auc=round(float(roc_auc_score(y_te, pipe.predict_proba(test[feats])[:, 1])), 4)))
    experiments["feature_ablation"] = dict(model=best_name, rows=ablation)
    print("Ablation:", [(a["feature_set"], a["test_roc_auc"]) for a in ablation])

    # (c) robustness on ALL DataCo orders (not just the 10k sample)
    if not args.quick:
        try:
            full = full_dataco_orders()
            if full is not None:
                full = add_time_features(full)
                fn = len(full)
                ftr, fte = full.iloc[:int(fn * 0.6)], full.iloc[int(fn * 0.8):]
                fr = ShippingModeRule().fit(ftr[FEATURES], ftr[TARGET])
                fm = factories[best_name]().fit(ftr[FEATURES], ftr[TARGET])
                experiments["full_dataset_check"] = dict(
                    orders=fn, train=len(ftr), test=len(fte),
                    rule_test_roc_auc=round(float(roc_auc_score(fte[TARGET], fr.predict_proba_late(fte[FEATURES]))), 4),
                    model_test_roc_auc=round(float(roc_auc_score(fte[TARGET], fm.predict_proba(fte[FEATURES])[:, 1])), 4),
                    note="Same chronological 60/20/20 idea on every non-cancelled order. Checks that the 10k sample is not misleading.")
                print("Full-data check:", experiments["full_dataset_check"])
        except Exception as e:  # pragma: no cover
            experiments["full_dataset_check"] = dict(error=str(e))

    # ---------------- 7) explanations (SHAP) ----------------------------------------------
    print("\nComputing SHAP explanations ...")
    bg_idx = rng.choice(len(train), size=SHAP_BACKGROUND * 2, replace=False)
    bg1, bg2 = train.iloc[bg_idx[:SHAP_BACKGROUND]], train.iloc[bg_idx[SHAP_BACKGROUND:]]
    explainer = ExactShap(best, calibrator, bg1)
    sample = test.sample(n=min(SHAP_GLOBAL_ROWS, len(test)), random_state=SEED)
    phi = explainer.explain_frame(sample, n_perm=SHAP_PERMUTATIONS)
    mean_abs = np.abs(phi).mean(0)
    global_imp = sorted([dict(feature=f, label=FEATURE_LABELS[f], mean_abs_shap=round(float(v), 4))
                         for f, v in zip(FEATURES, mean_abs)], key=lambda r: -r["mean_abs_shap"])
    # beeswarm-style points (value + contribution) for the top 6 features
    points = {}
    for r in global_imp[:6]:
        j = FEATURES.index(r["feature"])
        vals = sample[r["feature"]]
        if r["feature"] in NUM_FEATURES:
            lo, hi = float(vals.min()), float(vals.max())
            norm = ((vals - lo) / (hi - lo if hi > lo else 1)).round(3).tolist()
        else:
            cats = sorted(vals.unique().tolist())
            norm = [round(cats.index(v) / max(len(cats) - 1, 1), 3) for v in vals]
        points[r["feature"]] = [dict(shap=round(float(phi[i, j]), 4), value=(str(v) if not isinstance(v, (int, float, np.number)) else round(float(v), 2)),
                                     norm=nv) for i, (v, nv) in enumerate(zip(vals.tolist(), norm))]
    # stability: a second, disjoint background
    ex2 = ExactShap(best, calibrator, bg2)
    sub = sample.iloc[:120]
    phi_b = ex2.explain_frame(sub, n_perm=SHAP_PERMUTATIONS)
    phi_a = phi[:120]
    cos = []
    for a, b in zip(phi_a, phi_b):
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        if na > 0 and nb > 0:
            cos.append(float(a @ b / (na * nb)))
    top1_same = float(np.mean(np.argmax(np.abs(phi_a), 1) == np.argmax(np.abs(phi_b), 1)))
    perm = permutation_importance(best, sample[FEATURES], sample[TARGET], scoring="roc_auc", n_repeats=5, random_state=SEED)
    perm_imp = sorted([dict(feature=f, label=FEATURE_LABELS[f], auc_drop=round(float(m), 4))
                       for f, m in zip(FEATURES, perm.importances_mean)], key=lambda r: -r["auc_drop"])
    # cross-model view: same explanation for Logistic Regression
    lr_rank = None
    if best_name != "Logistic Regression":
        lr_cal = Calibrator("none")
        ex_lr = ExactShap(fitted["Logistic Regression"], lr_cal, bg1)
        phi_lr = ex_lr.explain_frame(sample.iloc[:120], n_perm=SHAP_PERMUTATIONS)
        lr_rank = dict(spearman_with_chosen=round(spearman(np.abs(phi_lr).mean(0), np.abs(phi_a).mean(0)), 4),
                       top3=[FEATURES[j] for j in np.argsort(-np.abs(phi_lr).mean(0))[:3]])
    exact_check = None
    if not args.quick:
        diffs = []
        for i in range(6):
            e = explainer.explain_row(sample.iloc[[i]])
            p_ = explainer.explain_row_permutation(sample.iloc[[i]], n_perm=SHAP_PERMUTATIONS)
            diffs.append(float(np.abs(e["phi"] - p_["phi"]).max()))
        exact_check = dict(rows=6, max_abs_difference=round(max(diffs), 4), mean_of_max_abs_difference=round(float(np.mean(diffs)), 4),
                           note="Exact SHAP (all 8,192 coalitions) vs the faster permutation method used in the app.")
        print("Exact vs permutation SHAP:", exact_check)
    stability = dict(
        background_swap_rank_spearman=round(spearman(np.abs(phi_a).mean(0), np.abs(phi_b).mean(0)), 4),
        background_swap_local_cosine_mean=round(float(np.mean(cos)), 4) if cos else None,
        background_swap_top_feature_agreement=round(top1_same, 4),
        shap_vs_permutation_importance_spearman=round(spearman(mean_abs, [next(p["auc_drop"] for p in perm_imp if p["feature"] == f) for f in FEATURES]), 4),
        logistic_regression_comparison=lr_rank, exact_vs_permutation=exact_check)
    max_add_err = max(explainer.explain_row_permutation(sample.iloc[[i]], n_perm=4)["additivity_error"] for i in range(5))
    shap_out = dict(model=best_name, explained_output="calibrated probability of late delivery",
                    method=f"interventional SHAP, permutation estimator ({SHAP_PERMUTATIONS} antithetic orders), "
                           f"{SHAP_BACKGROUND} background orders from the training period",
                    base_value=round(explainer.base_value, 4), rows_explained=len(sample),
                    global_importance=global_imp, beeswarm=points, permutation_importance=perm_imp,
                    stability=stability, additivity_max_error=float(max_add_err),
                    caution="SHAP shows how inputs move this model's estimate. It does not prove that an input causes delays.")
    print("Top SHAP features:", [(g["feature"], g["mean_abs_shap"]) for g in global_imp[:4]])
    print("Stability:", {k: v for k, v in stability.items() if k != "logistic_regression_comparison"})

    # ---------------- 8) save bundle, metrics and scores -----------------------------------
    OUTPUTS.mkdir(exist_ok=True)
    trained_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    data_hash = hashlib.sha256(pd.util.hash_pandas_object(raw_df[["order_id", TARGET]], index=False).values.tobytes()).hexdigest()[:10]
    version = f"{best_name} + {calibrator.method} calibration | data {data_hash} | {trained_at}"
    mode_days = df.groupby("shipping_mode")["scheduled_days"].first().to_dict()
    region_market = df.groupby("order_region")["market"].first().to_dict()
    defaults = {c: float(df[c].median()) for c in NUM_FEATURES}
    defaults.update({c: df[c].mode()[0] for c in CAT_FEATURES})
    joblib.dump(dict(pipeline=best, calibrator=calibrator, conformal=conformal, threshold=threshold,
                     model_name=best_name, version=version, features=FEATURES, cat_features=CAT_FEATURES,
                     num_features=NUM_FEATURES, mode_days=mode_days, region_market=region_market, defaults=defaults,
                     bands=dict(BANDS), background=bg1[FEATURES].reset_index(drop=True),
                     base_value=explainer.base_value, shap_permutations=SHAP_PERMUTATIONS),
                OUTPUTS / "late_delivery_model.joblib")

    # alias names used by the earlier version of the dashboard
    legacy = {"Dummy (always the usual late rate)": results["Dummy baseline"],
              "Simple rule (shipping mode only)": results["Business rule (shipping mode)"]}
    report = dict(
        trained_on=f"DataCo shipments sample (real public data), read from {source_text}",
        model_version=version, trained_at=trained_at,
        target="is_late (1 = actual shipping days > scheduled days)",
        rows=dict(train=len(train), validation=len(val), test=len(test)),
        split="chronological 60/10/10/20 (train / validation-A / validation-B / test)",
        split_detail=split_info,
        date_ranges=dict(train=[split_info["train"]["start"], split_info["train"]["end"]],
                         validation=[split_info["validation_a"]["start"], split_info["validation_b"]["end"]],
                         test=[split_info["test"]["start"], split_info["test"]["end"]]),
        features=FEATURES, feature_labels=FEATURE_LABELS, excluded_after_delivery=sorted(FORBIDDEN),
        models_compared=list(raw_test), model_availability=extra_status, fit_seconds=fit_seconds,
        selection_rule="Highest validation ROC-AUC among the ML models (PR-AUC breaks ties). Test data not used.",
        validation_scores=val_scores, validation_roc_auc={k: v["roc_auc"] for k, v in val_scores.items()},
        chosen_model=best_name, threshold=0.5,
        decision=dict(threshold=threshold, cost_missed_delay=COST_MISSED_DELAY, cost_false_alarm=COST_FALSE_ALARM,
                      f1_best_threshold_validation=best_f1["threshold"],
                      rule="Threshold with the lowest expected cost on VALID-B (calibrated probabilities)."),
        late_rate_test=round(float(y_te.mean()), 4),
        test_results={**results, **legacy},
        chosen_model_test=chosen_eval, curves=test_curves, calibration=calib,
        threshold_curve_validation=val_thr, threshold_curve_test=threshold_table(y_te, p_cal, COST_MISSED_DELAY, COST_FALSE_ALARM),
        risk_bands=dict(high_from=BANDS["high_min"], medium_from=BANDS["medium_min"], test_summary=band_summary),
        conformal=conformal_eval, early_warning=early_warning, monitoring=monitoring,
        ml_vs_rule=dict(bootstrap_auc_difference_vs_rule=boot_rule, bootstrap_auc_difference_vs_logistic=boot_lr,
                        within_mode_roc_auc=within_mode, shipping_mode_audit=mode_audit),
        experiments=experiments,
        feature_importance=[dict(feature=p["feature"], auc_drop=p["auc_drop"]) for p in perm_imp],
        caveats=[
            "Shipping mode (which also fixes the scheduled days) carries most of the signal.",
            "In this dataset every First Class order is late, and actual shipping days look evenly spread inside each mode. "
            "These look like dataset-specific patterns and may not hold in real operations.",
            "Scores are computed on historical orders (2015-2018). This is a replay, not live monitoring.",
            "Calibrated probabilities are reliable only while future orders resemble the calibration period.",
            f"The test period contains orders from only these markets: {', '.join(sorted(test['market'].unique()))} "
            f"(training had {train['market'].nunique()} markets). See monitoring / feature drift.",
        ],
    )
    write_json(OUTPUTS / "model_metrics.json", report)
    write_json(OUTPUTS / "shap_global.json", shap_out)

    sets = conformal.sets(p_cal)
    scores = pd.DataFrame({
        "order_id": test["order_id"].to_numpy(),
        "risk_probability": np.round(p_cal, 4),
        "raw_probability": np.round(p_raw, 4),
        "risk_level": [risk_band(p, BANDS) for p in p_cal],
        "prediction_set": sets,
        "model_name": best_name,
    })
    # top factor for the 150 riskiest orders (the rest are explained on demand by the API)
    scores["top_factor"] = None
    for i in np.argsort(-p_cal, kind="stable")[:150]:
        e = explainer.explain_row_permutation(test.iloc[[i]], n_perm=8)
        top = describe_contributions(test.iloc[i], e["phi"], top=1)[0]
        scores.iat[i, scores.columns.get_loc("top_factor")] = f"{top['label']}: {top['value']}"
    scores.to_csv(OUTPUTS / "shipment_test_scores.csv", index=False)
    write_scores_to_db(scores)
    print(f"\nSaved model, metrics, SHAP and {len(scores):,} test-period scores. ({time.time() - t0:.0f}s)")


def noon_rule_experiment(train: pd.DataFrame, test: pd.DataFrame, p_model: np.ndarray) -> dict:
    key = lambda d: d["shipping_mode"] + np.where(pd.to_datetime(d["order_date"]).dt.hour >= 12, " | after 12:00", " | before 12:00")
    rates = train.groupby(key(train))[TARGET].mean()
    p_rule2 = key(test).map(rates).fillna(float(train[TARGET].mean())).to_numpy(dtype=float)
    y = test[TARGET].to_numpy()
    sd_tr = train[train["shipping_mode"] == "Same Day"]
    h = pd.to_datetime(sd_tr["order_date"]).dt.hour >= 12
    return dict(
        description="Business rule using shipping mode AND whether the order was placed before or after 12:00, "
                    "with late rates learned from the training period only. Suggested by the SHAP finding on order hour.",
        same_day_train_late_rate_before_noon=round(float(sd_tr.loc[~h, TARGET].mean()), 4) if (~h).any() else None,
        same_day_train_late_rate_after_noon=round(float(sd_tr.loc[h, TARGET].mean()), 4) if h.any() else None,
        rule_test_roc_auc=round(float(roc_auc_score(y, p_rule2)), 4),
        model_test_roc_auc=round(float(roc_auc_score(y, p_model)), 4),
        bootstrap_model_minus_rule=paired_bootstrap_auc(y, p_model, p_rule2))


def psi(expected: pd.Series, actual: pd.Series, bins: int = 10) -> float:
    """Population Stability Index: how much a feature's distribution moved (0 = same; > 0.2 = big shift)."""
    if not pd.api.types.is_numeric_dtype(expected):
        cats = sorted(set(expected.unique()) | set(actual.unique()))
        e = expected.value_counts(normalize=True).reindex(cats, fill_value=0).to_numpy()
        a = actual.value_counts(normalize=True).reindex(cats, fill_value=0).to_numpy()
    else:
        edges = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))
        if len(edges) < 3:
            return 0.0
        e = np.histogram(expected, bins=edges)[0] / len(expected)
        a = np.histogram(np.clip(actual, edges[0], edges[-1]), bins=edges)[0] / max(len(actual), 1)
    e = np.clip(e, 1e-4, None)
    a = np.clip(a, 1e-4, None)
    return float(np.sum((a - e) * np.log(a / e)))


def monitor_by_month(train: pd.DataFrame, test: pd.DataFrame, p_cal: np.ndarray) -> dict:
    t = test.assign(p=p_cal, month=pd.to_datetime(test["order_date"]).dt.strftime("%Y-%m"))
    rows = []
    for m, g in t.groupby("month"):
        varied = g[TARGET].nunique() > 1
        rows.append(dict(month=m, orders=len(g), actual_late_rate=round(float(g[TARGET].mean()), 4),
                         mean_predicted=round(float(g["p"].mean()), 4),
                         roc_auc=round(float(roc_auc_score(g[TARGET], g["p"])), 4) if varied and len(g) >= 30 else None,
                         brier=round(float(brier_score_loss(g[TARGET], g["p"])), 4),
                         psi_shipping_mode=round(psi(train["shipping_mode"], g["shipping_mode"]), 4),
                         psi_order_sales=round(psi(train["order_sales"], g["order_sales"]), 4)))
    drift = sorted([dict(feature=f, label=FEATURE_LABELS[f], psi=round(psi(train[f], test[f]), 4)) for f in FEATURES],
                   key=lambda r: -r["psi"])
    return dict(by_month=rows, feature_drift_train_vs_test=drift,
                rule_of_thumb="PSI below 0.1 = stable, 0.1-0.2 = watch, above 0.2 = large shift (retrain / re-check).",
                note="Replay of the historical test period, month by month. Not live monitoring.")


def write_scores_to_db(scores: pd.DataFrame) -> None:
    try:
        engine = get_engine()
        with engine.begin() as conn:
            cols = {c["name"] for c in inspect(conn).get_columns("shipment_risk_scores")}
            for col, typ in (("raw_probability", "DECIMAL(6,4) NULL"), ("prediction_set", "VARCHAR(12) NULL"),
                             ("top_factor", "VARCHAR(80) NULL")):
                if col not in cols:
                    conn.execute(text(f"ALTER TABLE shipment_risk_scores ADD COLUMN {col} {typ}"))
            conn.execute(text("DELETE FROM shipment_risk_scores"))
            scores.to_sql("shipment_risk_scores", conn, if_exists="append", index=False, chunksize=2000)
        print("Scores written to the database table shipment_risk_scores.")
    except Exception as e:
        print(f"  (Database not updated: {type(e).__name__}. Run load_to_mysql.py first, then train again.)")


if __name__ == "__main__":
    main()
