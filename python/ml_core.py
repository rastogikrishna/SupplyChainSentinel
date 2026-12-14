"""
Shared machine-learning building blocks for the shipment-delay module.

Used by python/train_model.py (training + evaluation experiments) and by the
backend (live predictions, explanations, what-if). Keeping them in one file
means the API explains a prediction using the exact same pipeline.

Contents (simple English):
  * FEATURES          - the 13 inputs known at the moment an order is placed.
  * make_pipeline()   - one-hot + scaling + a model, the same for every model.
  * ShippingModeRule  - the simple business-rule baseline.
  * Calibrator        - turns raw model scores into calibrated probabilities
                        (Platt / sigmoid, isotonic, or none).
  * ConformalSets     - split-conformal prediction sets: an honest "how sure
                        are we?" indicator with a coverage guarantee.
  * ExactShap         - exact SHAP values (interventional Shapley values) for
                        any pipeline. Explains the CALIBRATED probability, so the
                        parts add up to exactly the number the dashboard shows.
  * metric helpers    - accuracy, precision, recall, F1, ROC-AUC, PR-AUC, Brier,
                        expected calibration error, curves.
"""
from __future__ import annotations

import math
from itertools import combinations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss,
                             confusion_matrix, f1_score, log_loss, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score, roc_curve)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 42
CAT_FEATURES = ["shipping_mode", "market", "order_region", "customer_segment", "payment_type"]
NUM_FEATURES = ["scheduled_days", "items_in_order", "total_quantity", "order_sales",
                "avg_discount_rate", "order_month", "order_dayofweek", "order_hour"]
FEATURES = CAT_FEATURES + NUM_FEATURES
TARGET = "is_late"
# Only known AFTER delivery - must never be a model input.
FORBIDDEN = {"actual_days", "delivery_status", "is_late"}

FEATURE_LABELS = {
    "shipping_mode": "Shipping mode", "market": "Market", "order_region": "Order region",
    "customer_segment": "Customer segment", "payment_type": "Payment type",
    "scheduled_days": "Scheduled shipping days", "items_in_order": "Items in order",
    "total_quantity": "Total quantity", "order_sales": "Order value", "avg_discount_rate": "Discount rate",
    "order_month": "Order month", "order_dayofweek": "Order weekday", "order_hour": "Order hour",
}


# --------------------------------------------------------------------------- data
def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    d = pd.to_datetime(df["order_date"])
    df = df.copy()
    df["order_month"] = d.dt.month
    df["order_dayofweek"] = d.dt.day_of_week
    df["order_hour"] = d.dt.hour
    for c in ("order_sales", "avg_discount_rate"):
        df[c] = df[c].astype(float)
    return df


def make_pipeline(model, cat=None, num=None) -> Pipeline:
    cat = CAT_FEATURES if cat is None else cat
    num = NUM_FEATURES if num is None else num
    parts = []
    if cat:
        parts.append(("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat))
    if num:
        parts.append(("num", StandardScaler(), num))
    return Pipeline([("prep", ColumnTransformer(parts)), ("model", model)])


class ShippingModeRule:
    """Baseline: probability = share of late orders for that shipping mode in the training data."""

    def fit(self, X, y):
        self.rate_ = y.groupby(X["shipping_mode"]).mean().to_dict()
        self.default_ = float(y.mean())
        return self

    def predict_proba_late(self, X):
        return X["shipping_mode"].map(self.rate_).fillna(self.default_).to_numpy(dtype=float)


# -------------------------------------------------------------------- calibration
class Calibrator:
    """Maps a raw model score (0-1) to a calibrated probability.

    method = "none" | "sigmoid" (Platt scaling) | "isotonic".
    """

    def __init__(self, method: str = "sigmoid"):
        self.method = method

    @staticmethod
    def _logit(p):
        p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def fit(self, p_raw, y):
        y = np.asarray(y)
        if self.method == "sigmoid":
            self.model_ = LogisticRegression(C=1e6, max_iter=1000).fit(self._logit(p_raw), y)
        elif self.method == "isotonic":
            self.model_ = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(np.asarray(p_raw, float), y)
        return self

    def transform(self, p_raw):
        p_raw = np.asarray(p_raw, dtype=float)
        if self.method == "sigmoid":
            return self.model_.predict_proba(self._logit(p_raw))[:, 1]
        if self.method == "isotonic":
            return np.clip(self.model_.predict(p_raw), 0.0, 1.0)
        return p_raw


def choose_calibrator(p_fit, y_fit, p_check, y_check) -> tuple[Calibrator, dict]:
    """Fit each method on one time block and keep the one with the lowest Brier score on the next block."""
    scores = {}
    fitted = {}
    for m in ("none", "sigmoid", "isotonic"):
        c = Calibrator(m).fit(p_fit, y_fit)
        scores[m] = round(float(brier_score_loss(y_check, c.transform(p_check))), 5)
        fitted[m] = c
    best = min(scores, key=scores.get)
    return fitted[best], scores


# ---------------------------------------------------------------------- conformal
class ConformalSets:
    """Split-conformal prediction sets for a binary classifier.

    Non-conformity score = 1 - (probability given to the true class).
    With alpha = 0.10, about 90% of future prediction sets should contain the
    true outcome (if the future looks like the calibration period).
      {late}            -> confident warning
      {on time}         -> confident no-warning
      {late, on time}   -> the model cannot tell at this confidence level
    """

    def __init__(self, alpha: float = 0.10):
        self.alpha = alpha

    def fit(self, p_late, y):
        p_late = np.asarray(p_late, float)
        y = np.asarray(y)
        scores = np.where(y == 1, 1 - p_late, p_late)
        n = len(scores)
        level = min(math.ceil((n + 1) * (1 - self.alpha)) / n, 1.0)
        self.q_ = float(np.quantile(scores, level, method="higher"))
        self.n_ = n
        return self

    def sets(self, p_late):
        p_late = np.asarray(p_late, float)
        late_in = (1 - p_late) <= self.q_
        ontime_in = p_late <= self.q_
        out = np.where(late_in & ontime_in, "uncertain", np.where(late_in, "late", np.where(ontime_in, "on_time", "empty")))
        return out

    def evaluate(self, p_late, y) -> dict:
        s = self.sets(p_late)
        y = np.asarray(y)
        covered = ((s == "uncertain") | ((s == "late") & (y == 1)) | ((s == "on_time") & (y == 0)))
        share = {k: round(float((s == k).mean()), 4) for k in ("late", "on_time", "uncertain", "empty")}
        acc_single = {}
        for k, lab in (("late", 1), ("on_time", 0)):
            m = s == k
            acc_single[k] = round(float((y[m] == lab).mean()), 4) if m.any() else None
        return dict(target_coverage=1 - self.alpha, observed_coverage=round(float(covered.mean()), 4),
                    set_share=share, accuracy_when_confident=acc_single, q=round(self.q_, 4))


# ------------------------------------------------------------------- exact SHAP
class ExactShap:
    """Exact interventional SHAP values (Lundberg & Lee, 2017) for a fitted pipeline.

    * Players = the raw input features (one-hot columns of a feature move together).
    * Value of a coalition S = average model output when the features in S take the
      order's own values and the others take values from a background sample.
    * All 2^M coalitions are evaluated (M = 13 -> 8,192), so the values are exact
      for the chosen background, not a sampling estimate.
    * The explained output is the CALIBRATED probability of being late, so
          base value + sum of contributions = the probability shown on screen.
    Mixing is done after preprocessing (fast); this is equivalent because each
    raw feature maps to its own block of transformed columns.
    """

    def __init__(self, pipeline: Pipeline, calibrator: Calibrator | None, background: pd.DataFrame,
                 features: list[str] | None = None):
        self.pipe = pipeline
        self.cal = calibrator
        self.features = list(features or FEATURES)
        self.background = background[self.features].reset_index(drop=True)
        self.prep = pipeline.named_steps["prep"]
        self.model = pipeline.named_steps["model"]
        self.bg_t = np.asarray(self.prep.transform(self.background), dtype=float)
        self.groups = self._column_groups()
        M = len(self.features)
        self.M = M
        masks = np.arange(2 ** M)
        self.coal = ((masks[:, None] >> np.arange(M)[None, :]) & 1).astype(bool)   # (2^M, M)
        D = self.bg_t.shape[1]
        colmask = np.zeros((2 ** M, D), dtype=bool)
        for j, cols in enumerate(self.groups):
            colmask[:, cols] = self.coal[:, [j]]
        self.colmask = colmask
        sizes = self.coal.sum(1)
        fact = [math.factorial(k) for k in range(M + 1)]
        self.weight = np.array([fact[s] * fact[M - s - 1] / fact[M] if s < M else 0.0 for s in sizes])
        self.base_value = float(self._f_transformed(self.bg_t).mean())

    def _column_groups(self) -> list[np.ndarray]:
        groups = {f: [] for f in self.features}
        for name, trans, cols in self.prep.transformers_:
            if name == "remainder" or trans == "drop":
                continue
            sl = self.prep.output_indices_[name]
            start = sl.start
            if isinstance(trans, OneHotEncoder):
                for col, cats in zip(cols, trans.categories_):
                    groups[col].extend(range(start, start + len(cats)))
                    start += len(cats)
            else:
                for col in cols:
                    groups[col].append(start)
                    start += 1
        return [np.array(groups[f], dtype=int) for f in self.features]

    def _f_transformed(self, Z: np.ndarray) -> np.ndarray:
        p = self.model.predict_proba(Z)[:, 1]
        return self.cal.transform(p) if self.cal is not None else p

    def _values(self, x_t: np.ndarray, coal_masks: np.ndarray) -> np.ndarray:
        """Average model output for each coalition (rows of coal_masks over raw features)."""
        K, D = self.bg_t.shape
        colmask = np.zeros((len(coal_masks), D), dtype=bool)
        for j, cols in enumerate(self.groups):
            colmask[:, cols] = coal_masks[:, [j]]
        out = np.empty(len(coal_masks))
        chunk = max(1, 300_000 // K)
        for s in range(0, len(coal_masks), chunk):
            cm = colmask[s:s + chunk]
            Z = np.where(cm[:, None, :], x_t[None, None, :], self.bg_t[None, :, :]).reshape(-1, D)
            out[s:s + chunk] = self._f_transformed(Z).reshape(len(cm), K).mean(1)
        return out

    def explain_row_permutation(self, x: pd.DataFrame, n_perm: int = 16, seed: int = SEED) -> dict:
        """Permutation SHAP with antithetic (forward + reverse) orders.

        Every permutation telescopes from the base value to the prediction, so the
        contributions still add up EXACTLY to the prediction. Only the split between
        features is estimated. ~50x faster than exact enumeration; agreement with the
        exact method is measured in train_model.py and reported.
        """
        x_t = np.asarray(self.prep.transform(x[self.features]), dtype=float)[0]
        rng = np.random.default_rng(seed)
        perms = []
        for _ in range(max(1, n_perm // 2)):
            p = rng.permutation(self.M)
            perms += [p, p[::-1]]
        masks = []
        for p in perms:
            m = np.zeros(self.M, dtype=bool)
            masks.append(m.copy())
            for j in p:
                m[j] = True
                masks.append(m.copy())
        vals = self._values(x_t, np.array(masks))
        phi = np.zeros(self.M)
        step = self.M + 1
        for k, p in enumerate(perms):
            v = vals[k * step:(k + 1) * step]
            phi[p] += np.diff(v)
        phi /= len(perms)
        pred = float(self._f_transformed(x_t[None, :])[0])
        return dict(base_value=self.base_value, prediction=pred, phi=phi,
                    additivity_error=abs(self.base_value + phi.sum() - pred), method=f"permutation ({len(perms)} orders)")

    def explain_row(self, x: pd.DataFrame) -> dict:
        x_t = np.asarray(self.prep.transform(x[self.features]), dtype=float)[0]
        K, D = self.bg_t.shape
        n_coal = self.colmask.shape[0]
        values = np.empty(n_coal)
        chunk = max(1, 300_000 // K)
        for s in range(0, n_coal, chunk):
            cm = self.colmask[s:s + chunk]
            Z = np.where(cm[:, None, :], x_t[None, None, :], self.bg_t[None, :, :]).reshape(-1, D)
            values[s:s + chunk] = self._f_transformed(Z).reshape(len(cm), K).mean(1)
        phi = np.zeros(self.M)
        idx = np.arange(n_coal)
        for j in range(self.M):
            without = idx[~self.coal[:, j]]
            with_j = without | (1 << j)
            phi[j] = np.sum(self.weight[without] * (values[with_j] - values[without]))
        pred = float(self._f_transformed(x_t[None, :])[0])
        return dict(base_value=self.base_value, prediction=pred, phi=phi,
                    additivity_error=abs(self.base_value + phi.sum() - pred), method="exact (all coalitions)")

    def explain_frame(self, X: pd.DataFrame, exact: bool = False, n_perm: int = 16) -> np.ndarray:
        f = self.explain_row if exact else (lambda r: self.explain_row_permutation(r, n_perm=n_perm))
        return np.vstack([f(X.iloc[[i]])["phi"] for i in range(len(X))])


def describe_contributions(x_row: pd.Series, phi: np.ndarray, features=FEATURES, top: int = 5) -> list[dict]:
    order = np.argsort(-np.abs(phi))
    out = []
    for j in order[:top]:
        f = features[j]
        v = x_row[f]
        if isinstance(v, (float, np.floating)):
            v = round(float(v), 2)
        elif isinstance(v, (np.integer,)):
            v = int(v)
        out.append(dict(feature=f, label=FEATURE_LABELS.get(f, f), value=v,
                        contribution=round(float(phi[j]), 4),
                        direction="raises risk" if phi[j] > 0 else "lowers risk"))
    return out


def plain_sentence(contribs: list[dict], prob: float) -> str:
    ups = [c for c in contribs if c["contribution"] > 0.005][:2]
    downs = [c for c in contribs if c["contribution"] < -0.005][:1]
    parts = []
    if ups:
        parts.append("the strongest factors pushing risk up are " +
                     " and ".join(f"{c['label'].lower()} ({c['value']})" for c in ups))
    if downs:
        parts.append(f"{downs[0]['label'].lower()} ({downs[0]['value']}) pulls it down")
    body = "; ".join(parts) if parts else "no single factor stands out"
    return (f"Estimated delay risk {round(100 * prob)}% (calibrated). In this model, {body}. "
            "These are model contributions, not proven causes of delay.")


# ---------------------------------------------------------------------- metrics
def expected_calibration_error(y, p, bins: int = 10) -> float:
    y = np.asarray(y)
    p = np.asarray(p, float)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    ece = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            ece += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(ece)


def calibration_bins(y, p, bins: int = 10) -> list[dict]:
    y = np.asarray(y)
    p = np.asarray(p, float)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    out = []
    for b in range(bins):
        m = idx == b
        if m.any():
            out.append(dict(bin=f"{edges[b]:.1f}-{edges[b + 1]:.1f}", mean_predicted=round(float(p[m].mean()), 4),
                            observed_rate=round(float(y[m].mean()), 4), count=int(m.sum())))
    return out


def classification_metrics(y_true, proba, threshold: float = 0.5) -> dict:
    y_true = np.asarray(y_true)
    proba = np.asarray(proba, float)
    pred = (proba >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    varied = len(np.unique(proba)) > 1
    top_n = max(int(len(proba) * 0.10), 1)
    top_idx = np.argsort(-proba, kind="stable")[:top_n]
    return dict(
        threshold=round(float(threshold), 4),
        accuracy=round(float(accuracy_score(y_true, pred)), 4),
        precision=round(float(precision_score(y_true, pred, zero_division=0)), 4),
        recall=round(float(recall_score(y_true, pred, zero_division=0)), 4),
        f1=round(float(f1_score(y_true, pred, zero_division=0)), 4),
        roc_auc=round(float(roc_auc_score(y_true, proba)), 4) if varied else 0.5,
        pr_auc=round(float(average_precision_score(y_true, proba)), 4) if varied else round(float(y_true.mean()), 4),
        brier=round(float(brier_score_loss(y_true, np.clip(proba, 0, 1))), 4),
        log_loss=round(float(log_loss(y_true, np.clip(proba, 1e-6, 1 - 1e-6), labels=[0, 1])), 4),
        ece=round(expected_calibration_error(y_true, proba), 4),
        precision_top10pct=round(float(y_true[top_idx].mean()), 4),
        false_alarms=int(fp), missed_delays=int(fn),
        confusion=dict(true_negative=int(tn), false_positive=int(fp), false_negative=int(fn), true_positive=int(tp)),
    )


def _thin(xs, ys, n=80):
    xs = np.asarray(xs)
    ys = np.asarray(ys)
    if len(xs) <= n:
        idx = np.arange(len(xs))
    else:
        idx = np.unique(np.linspace(0, len(xs) - 1, n).round().astype(int))
    return [[round(float(xs[i]), 4), round(float(ys[i]), 4)] for i in idx]


def curves(y, p) -> dict:
    if len(np.unique(p)) < 2:
        return dict(roc=[[0, 0], [1, 1]], pr=[[0, float(np.mean(y))], [1, float(np.mean(y))]])
    fpr, tpr, _ = roc_curve(y, p)
    prec, rec, _ = precision_recall_curve(y, p)
    return dict(roc=_thin(fpr, tpr), pr=_thin(rec[::-1], prec[::-1]))


def threshold_table(y, p, cost_fn: float, cost_fp: float, steps=None) -> list[dict]:
    y = np.asarray(y)
    p = np.asarray(p, float)
    steps = np.round(np.arange(0.05, 0.96, 0.01), 2) if steps is None else steps
    out = []
    for t in steps:
        pred = p >= t
        tp = int((pred & (y == 1)).sum())
        fp = int((pred & (y == 0)).sum())
        fn = int((~pred & (y == 1)).sum())
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        out.append(dict(threshold=float(t), precision=round(prec, 4), recall=round(rec, 4),
                        f1=round(2 * prec * rec / (prec + rec), 4) if prec + rec else 0.0,
                        alerts_share=round(float(pred.mean()), 4), false_alarms=fp, missed_delays=fn,
                        cost_per_order=round((cost_fn * fn + cost_fp * fp) / len(y), 4)))
    return out


def paired_bootstrap_auc(y, p_a, p_b, n_boot: int = 1000, seed: int = SEED) -> dict:
    """95% interval for ROC-AUC(a) - ROC-AUC(b), resampling the same test orders for both."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    p_a = np.asarray(p_a, float)
    p_b = np.asarray(p_b, float)
    diffs = []
    n = len(y)
    for _ in range(n_boot):
        i = rng.integers(0, n, n)
        if len(np.unique(y[i])) < 2:
            continue
        diffs.append(roc_auc_score(y[i], p_a[i]) - roc_auc_score(y[i], p_b[i]))
    diffs = np.array(diffs)
    return dict(mean_difference=round(float(diffs.mean()), 4), ci95=[round(float(np.quantile(diffs, 0.025)), 4),
                round(float(np.quantile(diffs, 0.975)), 4)], share_above_zero=round(float((diffs > 0).mean()), 4),
                resamples=int(len(diffs)))


def spearman(a, b) -> float:
    ra = pd.Series(a).rank().to_numpy()
    rb = pd.Series(b).rank().to_numpy()
    if ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def risk_band(p: float, bands: dict) -> str:
    if p >= bands["high_min"]:
        return "High"
    if p >= bands["medium_min"]:
        return "Medium"
    return "Low"


__all__ = [n for n in dir() if not n.startswith("_")] + ["combinations"]
