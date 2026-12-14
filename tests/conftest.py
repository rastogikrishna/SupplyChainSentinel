"""
Test set-up: runs the whole API against a temporary SQLite database, so the tests
work on any computer without MySQL. Real DataCo rows and the real trained model are
copied in. The M5 / Olist modules are exercised with tiny RANDOM files that only copy
the column layout (tests/schema_fixtures.py) - they are never production or benchmark data.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="scs_tests_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TMP / 'test.db').as_posix()}"
os.environ["SCS_OUTPUTS"] = str(TMP / "outputs")
os.environ["SCS_DATA_RAW"] = str(TMP / "raw")
os.environ["SCS_UPLOADS"] = str(TMP / "uploads")
os.environ["LLM_PROVIDER"] = "none"
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tests"))


def _prepare():
    import pandas as pd
    from sqlalchemy import text
    from schema_fixtures import make_m5, make_olist
    from common import get_engine

    out = TMP / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    for f in ("late_delivery_model.joblib", "model_metrics.json", "shap_global.json", "shipment_test_scores.csv"):
        src = ROOT / "outputs" / f
        if not src.exists():
            pytest.exit(f"outputs/{f} missing - run python python/train_model.py first", returncode=2)
        shutil.copy(src, out / f)
    make_m5(TMP / "raw" / "m5")
    make_olist(TMP / "raw" / "olist")
    import m5_forecast
    import supplier_olist
    old = sys.argv
    sys.argv = ["m5_forecast.py", "--items", "15"]
    m5_forecast.main()
    sys.argv = old
    supplier_olist.main()

    eng = get_engine()
    ship = pd.read_csv(ROOT / "data" / "processed" / "shipments_sample.csv")
    scores = pd.read_csv(out / "shipment_test_scores.csv")
    with eng.begin() as conn:
        ship.to_sql("shipments", conn, if_exists="replace", index=False)
        scores.to_sql("shipment_risk_scores", conn, if_exists="replace", index=False)
        sql = (ROOT / "sql" / "02_views.sql").read_text(encoding="utf-8")
        sql = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--") and not l.strip().startswith("USE "))
        for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
            name = stmt.split("`")[1]
            conn.execute(text(f"DROP VIEW IF EXISTS {name}"))
            conn.execute(text(stmt.replace("CREATE OR REPLACE VIEW", "CREATE VIEW").replace("`", "")))


_prepare()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    import main
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(scope="session")
def tmp_root():
    return TMP
