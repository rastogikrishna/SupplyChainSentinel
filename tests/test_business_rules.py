"""Model evaluation rules: no leakage, time order, reproducible history, honest explanations."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from ml_core import (FEATURES, FORBIDDEN, Calibrator, ConformalSets, ExactShap, ShippingModeRule, add_time_features,
                     make_pipeline)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def ship():
    df = pd.read_csv(ROOT / "data" / "processed" / "shipments_sample.csv").sort_values(["order_date", "order_id"])
    return add_time_features(df.reset_index(drop=True))


def test_no_after_delivery_inputs():
    assert not set(FEATURES) & FORBIDDEN


def test_split_is_chronological():
    m = json.loads((ROOT / "outputs" / "model_metrics.json").read_text())
    d = m["split_detail"]
    assert d["train"]["end"] <= d["validation_a"]["start"] <= d["validation_b"]["start"] <= d["test"]["start"]


def test_historical_numbers_reproduce(ship):
    n = len(ship)
    tv, te = ship.iloc[:int(n * .8)], ship.iloc[int(n * .8):]
    rule = ShippingModeRule().fit(tv[FEATURES], tv.is_late)
    assert abs(roc_auc_score(te.is_late, rule.predict_proba_late(te[FEATURES])) - 0.7465) < 0.002
    lr = make_pipeline(LogisticRegression(max_iter=1000, random_state=42)).fit(tv[FEATURES], tv.is_late)
    assert abs(roc_auc_score(te.is_late, lr.predict_proba(te[FEATURES])[:, 1]) - 0.7523) < 0.002
    gb = make_pipeline(HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08, max_depth=4, random_state=42)).fit(tv[FEATURES], tv.is_late)
    assert abs(roc_auc_score(te.is_late, gb.predict_proba(te[FEATURES])[:, 1]) - 0.7637) < 0.002


def test_exact_shap_additive_and_matches_permutation(ship):
    tr = ship.iloc[:3000]
    pipe = make_pipeline(HistGradientBoostingClassifier(max_iter=60, random_state=0)).fit(tr[FEATURES], tr.is_late)
    cal = Calibrator("sigmoid").fit(pipe.predict_proba(ship.iloc[3000:4000][FEATURES])[:, 1], ship.iloc[3000:4000].is_late)
    ex = ExactShap(pipe, cal, tr.sample(15, random_state=1))
    row = ship.iloc[[5000]]
    e = ex.explain_row(row)
    p = ex.explain_row_permutation(row, n_perm=16)
    assert e["additivity_error"] < 1e-9 and p["additivity_error"] < 1e-9
    assert np.abs(e["phi"] - p["phi"]).max() < 0.03


def test_conformal_coverage_on_exchangeable_data():
    rng = np.random.default_rng(0)
    p = rng.uniform(0, 1, 6000)
    y = (rng.uniform(0, 1, 6000) < p).astype(int)
    c = ConformalSets(0.1).fit(p[:3000], y[:3000])
    assert c.evaluate(p[3000:], y[3000:])["observed_coverage"] >= 0.88


def test_recommendation_docs_exist():
    from rag import KnowledgeBase
    ids = {c.cite_id for c in KnowledgeBase().chunks}
    refs = set(re.findall(r'"(KB-\d+#[a-z0-9-]+)"', (ROOT / "backend" / "recommend.py").read_text()))
    refs |= set(re.findall(r'"(KB-\d+#[a-z0-9-]+)"', (ROOT / "backend" / "main.py").read_text()))
    assert refs and not (refs - ids)


def test_no_synthetic_files_in_active_data():
    for p in list((ROOT / "data" / "processed").glob("*.csv")):
        head = p.read_text(encoding="utf-8", errors="ignore")[:5000].lower()
        assert "synthetic" not in head, p
