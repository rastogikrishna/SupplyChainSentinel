"""Live shipment predictions: calibrated probability, risk band, prediction set and SHAP explanation."""
from __future__ import annotations

import json
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException

from common import OUTPUTS
from ml_core import FEATURE_LABELS, ExactShap, add_time_features, describe_contributions, plain_sentence, risk_band

MODEL_PATH = OUTPUTS / "late_delivery_model.joblib"
METRICS_PATH = OUTPUTS / "model_metrics.json"
SHAP_PATH = OUTPUTS / "shap_global.json"
SET_TEXT = {"late": "Confident: likely late", "on_time": "Confident: likely on time",
            "uncertain": "Uncertain: both outcomes plausible", "empty": "Unusual order: no outcome fits well"}


@lru_cache(maxsize=1)
def bundle() -> dict:
    if not MODEL_PATH.exists():
        raise HTTPException(503, "Model file not found. Run:  python python/train_model.py")
    b = joblib.load(MODEL_PATH)
    if "calibrator" not in b:
        raise HTTPException(503, "The saved model is from an older version. Run:  python python/train_model.py")
    return b


@lru_cache(maxsize=1)
def explainer() -> ExactShap:
    b = bundle()
    return ExactShap(b["pipeline"], b["calibrator"], b["background"], b["features"])


def reset_cache() -> None:
    bundle.cache_clear()
    explainer.cache_clear()


def metrics() -> dict:
    if not METRICS_PATH.exists():
        raise HTTPException(503, "model_metrics.json not found. Run:  python python/train_model.py")
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def shap_global() -> dict:
    if not SHAP_PATH.exists():
        raise HTTPException(503, "shap_global.json not found. Run:  python python/train_model.py")
    return json.loads(SHAP_PATH.read_text(encoding="utf-8"))


def score_frame(X: pd.DataFrame) -> pd.DataFrame:
    b = bundle()
    raw = b["pipeline"].predict_proba(X[b["features"]])[:, 1]
    cal = b["calibrator"].transform(raw)
    sets = b["conformal"].sets(cal)
    return pd.DataFrame({"raw_probability": raw, "probability": cal, "band": [risk_band(p, b["bands"]) for p in cal],
                         "prediction_set": sets})


def explain(X_row: pd.DataFrame, n_perm: int | None = None) -> dict:
    b = bundle()
    ex = explainer()
    res = ex.explain_row_permutation(X_row, n_perm=n_perm or b.get("shap_permutations", 16))
    contribs = describe_contributions(X_row.iloc[0], res["phi"], b["features"], top=len(b["features"]))
    return dict(base_value=round(res["base_value"], 4), prediction=round(res["prediction"], 4),
                contributions=contribs, top=contribs[:5], method=res["method"],
                sentence=plain_sentence(contribs, res["prediction"]),
                caution="Contributions explain this model's estimate. They are not proven causes of delay.")


def predict_order(row: dict, with_explanation: bool = True) -> dict:
    """row = raw order fields (as stored in the shipments table)."""
    b = bundle()
    X = add_time_features(pd.DataFrame([row]))
    s = score_frame(X).iloc[0]
    out = dict(raw_probability=round(float(s["raw_probability"]), 4), probability=round(float(s["probability"]), 4),
               band=s["band"], prediction_set=s["prediction_set"], prediction_set_text=SET_TEXT[s["prediction_set"]],
               alert=bool(s["probability"] >= b["threshold"]), threshold=b["threshold"], model=b["model_name"],
               model_version=b["version"], bands=b["bands"])
    if with_explanation:
        out["explanation"] = explain(X)
    return out


def features_from_whatif(body: dict, mode: str) -> dict:
    b = bundle()
    d = dict(b["defaults"])
    d.update(shipping_mode=mode, scheduled_days=b["mode_days"][mode], order_region=body["order_region"],
             market=b["region_market"][body["order_region"]], customer_segment=body["customer_segment"],
             payment_type=body["payment_type"], total_quantity=body["total_quantity"])
    d["items_in_order"] = min(d.get("items_in_order", 1), body["total_quantity"])
    # time features are given directly in the what-if (month, hour); build a date that has them
    month = int(body.get("order_month", 6))
    hour = body.get("order_hour")
    hour = int(d.get("order_hour", 12)) if hour is None else int(hour)
    weekday = body.get("order_weekday")
    weekday = int(d.get("order_dayofweek", 2)) if weekday is None else int(weekday)   # 0 = Monday
    day = next(dd for dd in pd.date_range(f"2017-{month:02d}-01", periods=7) if dd.day_of_week == weekday)
    d["order_date"] = f"{day:%Y-%m-%d} {hour:02d}:00:00"
    return d


def label(feature: str) -> str:
    return FEATURE_LABELS.get(feature, feature)


__all__ = ["bundle", "explainer", "metrics", "shap_global", "predict_order", "score_frame", "explain",
           "features_from_whatif", "reset_cache", "np", "label"]
