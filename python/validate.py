"""
Final step - Check that the numbers are right.

For each important KPI we calculate it a SECOND way (Pandas, straight from the CSV
files) and compare it with the SQL view in MySQL. We also run the API with FastAPI's
test client and check the machine-learning, M5 and Olist rules. M5 / Olist checks are
skipped (not failed) when that dataset has not been downloaded yet.

Run:  python python/validate.py
Every line prints PASS or FAIL. The script exits with an error if anything fails.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import ROOT, get_engine  # noqa: E402

DATA = ROOT / "data" / "processed"
engine = get_engine()
results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def close(a, b, tol=0.051) -> bool:
    return abs(float(a) - float(b)) <= tol


def sql(q: str, **p) -> pd.DataFrame:
    return pd.read_sql(text(q), engine, params=p)


# ------------------------------------------------------------ shipments -------
ship = pd.read_csv(DATA / "shipments_sample.csv")
db_ship = sql("SELECT * FROM shipments")
check("Shipments: CSV rows == MySQL rows", len(ship) == len(db_ship), f"({len(ship):,})")
check("Shipments: is_late == (actual_days > scheduled_days) for every order",
      bool(((ship.actual_days > ship.scheduled_days).astype(int) == ship.is_late).all()))

k = sql("SELECT * FROM vw_shipment_kpis").iloc[0]
check("KPI total orders", int(k.total_orders) == len(ship))
check("KPI late orders", int(k.late_orders) == int(ship.is_late.sum()), f"({int(k.late_orders):,})")
check("KPI late rate %", close(k.late_rate_pct, 100 * ship.is_late.mean()), f"({k.late_rate_pct}%)")
over = (ship.actual_days - ship.scheduled_days)[ship.is_late == 1].mean()
check("KPI avg days over schedule (late orders)", close(k.avg_days_over_when_late, over, 0.011))

for view, col in (("vw_late_by_shipping_mode", "shipping_mode"), ("vw_late_by_market", "market")):
    v = sql(f"SELECT * FROM {view}").set_index(col)
    exp = ship.groupby(col).is_late.mean() * 100
    check(f"{view}: late rate per group", all(close(v.loc[g, "late_rate_pct"], exp[g]) for g in exp.index))
vm = sql("SELECT * FROM vw_late_by_month").set_index("month")
exp = ship.assign(m=ship.order_date.str[:7]).groupby("m").is_late.mean() * 100
check("vw_late_by_month: late rate per month", all(close(vm.loc[m, "late_rate_pct"], exp[m]) for m in exp.index))

# filtered API query must equal Pandas on the same filter
from fastapi.testclient import TestClient  # noqa: E402
from backend.main import app  # noqa: E402
client = TestClient(app)
r = client.get("/api/logistics", params={"market": "Europe", "shipping_mode": "Second Class", "year": 2016}).json()
sub = ship[(ship.market == "Europe") & (ship.shipping_mode == "Second Class") & (ship.order_date.str[:4] == "2016")]
check("API logistics filter (Europe / Second Class / 2016) orders",
      r["kpis"]["total_orders"] == len(sub), f"({len(sub)})")
check("API logistics filter late rate", close(r["kpis"]["late_rate_pct"], 100 * sub.is_late.mean()))
unf = client.get("/api/logistics").json()["kpis"]
check("API logistics with no filter == SQL view", unf["total_orders"] == int(k.total_orders)
      and close(unf["late_rate_pct"], k.late_rate_pct))

# ------------------------------------------------------------------ ML --------
m = json.loads((ROOT / "outputs" / "model_metrics.json").read_text(encoding="utf-8"))
check("ML: no after-delivery column used as input", not (set(m["features"]) & {"actual_days", "delivery_status", "is_late"}))
sd = m["split_detail"]
check("ML: time order train < valid-A < valid-B < test",
      sd["train"]["end"] <= sd["validation_a"]["start"] <= sd["validation_b"]["start"] <= sd["test"]["start"])
check("ML: historical results reproduced (0.7465 / 0.7523 / 0.7637)", m["experiments"]["historical_reproduction"]["matches"])
check("ML: at least 5 approaches compared (XGBoost too if installed)", len(m["models_compared"]) >= 5, str(m["models_compared"]))
scores = sql("SELECT * FROM shipment_risk_scores")
check("ML: scores stored only for test-period orders", len(scores) == m["rows"]["test"])
mm = scores.merge(db_ship[["order_id", "order_date", "is_late"]], on="order_id")
check("ML: every scored order is from the test period", bool((mm.order_date.astype(str) >= sd["test"]["start"]).all()))
check("ML: probabilities are between 0 and 1", bool(scores.risk_probability.astype(float).between(0, 1).all()))
from sklearn.metrics import roc_auc_score  # noqa: E402
auc = roc_auc_score(mm.is_late, mm.raw_probability.astype(float)) if "raw_probability" in mm else \
    roc_auc_score(mm.is_late, mm.risk_probability.astype(float))
check("ML: AUC recomputed from database scores == reported", close(auc, m["test_results"][m["chosen_model"]]["roc_auc"], 0.002), f"({auc:.4f})")
hi, lo = mm[mm.risk_level == "High"], mm[mm.risk_level == "Low"]
check("ML: 'High' band is really late more often than 'Low'", hi.is_late.mean() > lo.is_late.mean(),
      f"({hi.is_late.mean():.2f} vs {lo.is_late.mean():.2f})")
shap = json.loads((ROOT / "outputs" / "shap_global.json").read_text(encoding="utf-8"))
check("SHAP: contributions add up to the prediction", shap["additivity_max_error"] < 1e-9)

p = client.post("/api/whatif/shipment", json={"shipping_mode": "First Class", "order_region": "Western Europe"}).json()
check("API what-if shipment returns probability + 4 modes + explanation",
      0 <= p["probability"] <= 1 and len(p["compare"]) == 4 and len(p["explanation"]["contributions"]) == 13)
check("API rejects unknown shipping mode", client.post("/api/whatif/shipment",
      json={"shipping_mode": "Rocket", "order_region": "Western Europe"}).status_code == 422)
oid = int(hi.order_id.iloc[0])
d = client.get(f"/api/shipments/{oid}").json()
e = d["prediction"]["explanation"]
check("API order explanation adds up", abs(e["base_value"] + sum(c["contribution"] for c in e["contributions"]) - e["prediction"]) < 0.002)

# ----------------------------------------------------------- inventory (M5) ---
inv = client.get("/api/inventory").json()
if not inv.get("is_available"):
    print(f"SKIP  M5 checks - {inv.get('reason')}")
else:
    a = inv["summary"]["assumptions"]
    w = client.post("/api/whatif/inventory", json={"stock_cover_days": a["stock_cover_days"], "lead_time_days": a["lead_time_days"],
                                                   "service_level": a["service_level"], "demand_change_pct": 0}).json()
    check("M5 what-if (default assumptions) == saved status counts", w["after"] == w["before"], str(w["after"]))
    w2 = client.post("/api/whatif/inventory", json={"stock_cover_days": a["stock_cover_days"], "lead_time_days": a["lead_time_days"] + 7,
                                                    "service_level": a["service_level"], "demand_change_pct": 50}).json()
    check("M5 what-if (+50% demand, +7 days lead) never reduces Critical", w2["after"]["Critical"] >= w2["before"]["Critical"])
    items = pd.DataFrame(inv["items"])
    crit = items[items.status == "Critical"]
    check("M5 Critical items have days of cover < lead time", bool((crit.days_of_cover < a["lead_time_days"]).all()))
    check("M5 shortage probabilities between 0 and 1", bool(items.shortage_probability.between(0, 1).all()))

# ------------------------------------------------------- suppliers (Olist) ---
sup = client.get("/api/suppliers").json()
if not sup.get("is_available"):
    print(f"SKIP  Olist checks - {sup.get('reason')}")
else:
    v = pd.DataFrame(sup["vendors"])
    check("Olist risk scores between 0 and 100", bool(v.risk_score.between(0, 100).all()))
    check("Olist late % between 0 and 100", bool(v.late_pct.between(0, 100).all()))
    lvl = lambda x: "High" if x >= 60 else ("Medium" if x >= 35 else "Low")  # noqa: E731
    check("Olist risk level bands", all(r.risk_level == lvl(r.risk_score) for r in v.itertuples()))

# ------------------------------------------------------------ provenance -----
prov = client.get("/api/provenance").json()
check("Provenance: no synthetic file in active data", all(f["kind"] != "SYNTHETIC" for f in prov["files"]))

# -------------------------------------------------------------- other API ----
for ep in ("health", "datasets", "overview", "suppliers", "inventory", "logistics", "model", "model/shap", "alerts",
           "whatif/options", "monitoring", "system/status", "assistant/status", "decisions/summary", "shipments/at-risk"):
    rr = client.get(f"/api/{ep}")
    check(f"API GET /api/{ep}", rr.status_code == 200)
a = client.post("/api/assistant/ask", json={"question": f"Why is order {oid} risky?"}).json()
check("Assistant: answer is grounded (valid citations, numbers from evidence)", a["checks"]["grounded"])

print(f"\n{sum(results)} of {len(results)} checks passed.")
sys.exit(0 if all(results) else 1)
