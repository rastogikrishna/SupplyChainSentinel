"""
SupplyChain Sentinel - Backend API (FastAPI)
===========================================
Three REAL public datasets, each for its own task (never joined together):
  * DataCo        -> shipment-delay prediction  (MySQL tables + saved ML model)
  * M5 Walmart    -> demand forecast + POTENTIAL shortage risk under stated stock assumptions
  * Olist sellers -> supplier (seller) shipping reliability and seller-delay model
Plus: SHAP explanations, calibrated probabilities, prediction sets, an evidence-grounded
assistant, recommendations and a human decision log (see backend/v3_api.py).

Uploaded CSVs (data/uploads/) work through the dynamic dataset engine across every dashboard tab.
"""
import math
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "backend"))
from common import get_engine  # noqa: E402
from dataset_engine import DatasetEngine  # noqa: E402
import modules_service as mods  # noqa: E402
import recommend  # noqa: E402
import shipment_service as ships  # noqa: E402
import v3_api  # noqa: E402

REAL_LABEL = "REAL DATA - DataCo shipments (10,000-order sample)"
M5_LABEL = "REAL DATA - M5 Walmart sales (stock levels ASSUMED)"
SUP_LABEL = "REAL DATA - Olist marketplace sellers"

app = FastAPI(title="SupplyChain Sentinel API", version="3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                   "http://localhost:4173", "http://127.0.0.1:4173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
engine = get_engine()
v3_api.init(engine)
app.include_router(v3_api.router)


# ----------------------------------------------------------------- helpers ----
def clean(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat()
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def query(sql: str, **params) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()
    return [{k: clean(v) for k, v in r.items()} for r in rows]


def one(sql: str, **params) -> dict:
    rows = query(sql, **params)
    return rows[0] if rows else {}



def load_model() -> dict:
    return ships.bundle()


def load_metrics() -> dict:
    return ships.metrics()

@app.exception_handler(OperationalError)
async def db_down(_: Request, exc: OperationalError):
    return JSONResponse(status_code=503, content={
        "detail": "Cannot reach MySQL. Check that MySQL is running and that the values in your .env file are correct."})


@app.exception_handler(ProgrammingError)
async def db_missing(_: Request, exc: ProgrammingError):
    return JSONResponse(status_code=503, content={
        "detail": "Database tables or views are missing. Run:  python python/load_to_mysql.py"})


def norm(v: Optional[str]) -> Optional[str]:
    return None if v in (None, "", "All") else v




# ------------------------------------------------------------------ basics ----
@app.get("/api/health")
def health():
    ok = True
    try:
        query("SELECT 1 AS ok")
    except Exception:
        ok = False
    return {"status": "ok" if ok else "database_unreachable", "database": ok,
            "model_ready": ships.MODEL_PATH.exists(), "data_kind": "SYSTEM",
            "modules": {"shipments": ships.MODEL_PATH.exists(), "inventory_m5": mods.m5_status()["available"],
                        "suppliers": mods.supplier_status()["available"]}}


@app.get("/api/datasets")
def datasets():
    """Returns the built-in datasets plus any uploaded datasets."""
    manifest = DatasetEngine.get_manifest()
    n_ship = one("SELECT COUNT(*) AS n FROM shipments")["n"]
    inv = mods.inventory_overview()
    sup = mods.suppliers_overview()
    out = [{
        "id": "default",
        "name": "Built-in datasets: DataCo + M5 Walmart + Olist sellers",
        "kind": "REAL",
        "label": "REAL DATA - three separate public datasets",
        "rows": n_ship,
        "unit": "orders",
        "extra_rows": inv["kpis"]["items"] if inv.get("is_available") else 0,
        "extra_unit": "M5 items",
        "supplier_rows": sup["kpis"]["lines"] if sup.get("is_available") else 0,
        "supplier_unit": "Olist seller shipments",
        "source": "DataCo (Mendeley, CC BY 4.0) | M5 (Kaggle) | Olist (Kaggle, CC BY-NC-SA 4.0)",
        "licence": "See data/PROVENANCE.md",
        "note": ("Three real datasets used for three separate tasks. They are never joined. "
                 + ("" if inv.get("is_available") else "M5 not installed yet. ")
                 + ("" if sup.get("is_available") else "Olist not installed yet.")),
        "is_builtin": True,
        "data_kind": "REAL",
        "modules": {"shipments": True, "inventory_m5": bool(inv.get("is_available")), "suppliers": bool(sup.get("is_available"))},
    }]
    for ds_id, meta in manifest.items():
        if ds_id == "default":
            continue
        out.append({
            "id": ds_id,
            "name": meta["name"],
            "kind": "USER_UPLOAD",
            "label": "YOUR UPLOAD",
            "rows": meta.get("rows", 0),
            "unit": meta.get("unit", "records"),
            "source": meta.get("source", "Standalone CSV"),
            "licence": "User uploaded CSV",
            "note": meta.get("description", ""),
            "is_builtin": False,
            "data_kind": "USER_UPLOAD",
        })
    return out


@app.delete("/api/datasets/{dataset_id}")
def delete_dataset(dataset_id: str):
    """Deletes an uploaded dataset CSV, its cache files, and its manifest entry."""
    try:
        DatasetEngine.delete_upload(dataset_id)
        return {"deleted": dataset_id, "ok": True}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))

@app.post("/api/upload")
async def upload_csv(file: UploadFile = File(...)):
    """Uploads, validates and indexes a new supply-chain CSV dataset."""
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Invalid file format. Please upload a .csv file.")
    try:
        contents = await file.read()
        res = DatasetEngine.save_upload(contents, file.filename)
        return res
    except Exception as e:
        raise HTTPException(422, f"Failed to parse and validate CSV: {str(e)}")


@app.get("/api/datasets/{dataset_id}/preview")
def dataset_preview(dataset_id: str):
    """Returns sample rows and column definitions for a dataset."""
    try:
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return {
            "dataset_id": dataset_id,
            "filename": report.get("filename", dataset_id),
            "total_rows": len(df),
            "total_cols": len(df.columns),
            "columns": list(df.columns),
            "preview_rows": df.head(10).to_dict(orient="records"),
            "preview": df.head(10).to_dict(orient="records"),
            "capabilities": report.get("capabilities", {}),
            "missing_capabilities": report.get("missing_capabilities", [])
        }
    except Exception as e:
        raise HTTPException(404, f"Dataset not found or could not be loaded: {str(e)}")



# ---------------------------------------------------------------- overview ----
@app.get("/api/overview")
def overview(dataset_id: str = "default"):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return DatasetEngine.compute_overview(df, report)

    ship = one("SELECT * FROM vw_shipment_kpis")
    modes = query("SELECT * FROM vw_late_by_shipping_mode ORDER BY late_rate_pct DESC")
    monthly = query("SELECT month, orders, late_rate_pct FROM vw_late_by_month ORDER BY month")
    metrics = load_metrics()
    chosen = metrics["chosen_model"]
    test = metrics["test_results"][chosen]
    rule = metrics["test_results"]["Business rule (shipping mode)"]
    boot = metrics["ml_vs_rule"]["bootstrap_auc_difference_vs_rule"]
    inv = mods.inventory_overview()
    sup = mods.suppliers_overview()
    findings = []
    if modes:
        w, b = modes[0], modes[-1]
        findings.append({"type": "Diagnostic", "label": REAL_LABEL, "data_kind": "REAL", "module": "shipments",
                         "text": f"{w['shipping_mode']} has the highest late rate ({w['late_rate_pct']}%). "
                                 f"{b['shipping_mode']} has the lowest ({b['late_rate_pct']}%)."})
    findings.append({"type": "Predictive", "label": REAL_LABEL, "data_kind": "REAL", "module": "shipments",
                     "text": f"The {chosen} model scores ROC-AUC {test['roc_auc']} on unseen newer orders, against "
                             f"{rule['roc_auc']} for a simple shipping-mode rule (gain {boot['mean_difference']}, "
                             f"95% interval {boot['ci95'][0]} to {boot['ci95'][1]})."})
    if inv.get("is_available"):
        k = inv["kpis"]
        gbm = inv["summary"]["mean_scores"].get("Gradient boosting (Poisson)", {})
        ma = inv["summary"]["mean_scores"].get("28-day moving average", {})
        findings.append({"type": "Predictive", "label": M5_LABEL, "data_kind": "REAL", "module": "inventory",
                         "text": f"Demand forecast WAPE {gbm.get('wape')} vs {ma.get('wape')} for a 28-day moving average. "
                                 f"Under the default stock assumption {k['critical']} of {k['items']} items are Critical."})
    if sup.get("is_available"):
        top = next((v for v in sup["vendors"] if v["ranked"]), None)
        if top:
            findings.append({"type": "Descriptive", "label": SUP_LABEL, "data_kind": "REAL", "module": "suppliers",
                             "text": f"{top['vendor']} has the highest supplier risk score ({top['risk_score']} / 100, "
                                     f"{top['late_pct']}% of {top['orders']} shipments handed to the carrier late)."})
    findings.append({"type": "Prescriptive", "label": "RECOMMENDATION", "data_kind": "RULE", "module": "decisions",
                     "text": "Review High-band orders first, check real stock counts before acting on shortage warnings, "
                             "and record every decision so its outcome can be checked later."})
    return {
        "shipments": {"label": REAL_LABEL, "is_available": True, "data_kind": "REAL", **ship},
        "inventory": {"label": M5_LABEL, "is_available": bool(inv.get("is_available")), "data_kind": "REAL",
                      **(inv.get("kpis", {}) if inv.get("is_available") else {"missing_reason": inv.get("reason"), "how_to": inv.get("how_to")})},
        "suppliers": {"label": SUP_LABEL, "is_available": bool(sup.get("is_available")), "data_kind": "REAL",
                      **(sup.get("kpis", {}) if sup.get("is_available") else {"missing_reason": sup.get("reason"), "how_to": sup.get("how_to")})},
        "model": {"name": chosen, "version": metrics.get("model_version"), "test_roc_auc": test["roc_auc"],
                  "rule_roc_auc": rule["roc_auc"], "threshold": metrics["decision"]["threshold"],
                  "brier_calibrated": metrics["calibration"]["brier_calibrated"]},
        "high_risk_suppliers": sup["kpis"]["high_risk_vendors"] if sup.get("is_available") else 0,
        "suppliers_total": sup["kpis"]["vendors_ranked"] if sup.get("is_available") else 0,
        "late_by_month": monthly,
        "late_by_mode": modes,
        "findings": findings,
        "capabilities": {"overview": True, "logistics": True, "suppliers": bool(sup.get("is_available")),
                         "inventory": bool(inv.get("is_available")), "ml_predictive": True},
        "missing_capabilities": [m for m, ok in (("inventory", inv.get("is_available")), ("suppliers", sup.get("is_available"))) if not ok],
        "data_kind": "REAL",
    }


# --------------------------------------------------------------- suppliers ----
@app.get("/api/suppliers")
def suppliers(dataset_id: str = "default"):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return DatasetEngine.compute_suppliers(df, report)
    out = mods.suppliers_overview()
    if out.get("is_available"):
        for v in out["vendors"]:
            v["action"] = recommend.for_supplier(v)[0]
    return out


# --------------------------------------------------------------- inventory ----
@app.get("/api/inventory")
def inventory(dataset_id: str = "default", warehouse: Optional[str] = None, category: Optional[str] = None,
              supplier: Optional[str] = None, status: Optional[str] = None, dept: Optional[str] = None):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return DatasetEngine.compute_inventory(df, report, warehouse, category, supplier, status)
    return mods.inventory_overview(dept=norm(dept or category), status=norm(status))

# --------------------------------------------------------------- logistics ----
@app.get("/api/logistics")
def logistics(dataset_id: str = "default", market: Optional[str] = None, shipping_mode: Optional[str] = None, year: Optional[int] = None):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return DatasetEngine.compute_logistics(df, report, market, shipping_mode, year)

    p = dict(mk=norm(market), sm=norm(shipping_mode), yr=year)
    where = ("WHERE (:mk IS NULL OR market = :mk) AND (:sm IS NULL OR shipping_mode = :sm) "
             "AND (:yr IS NULL OR YEAR(order_date) = :yr)")
    kpis = one(f"""SELECT COUNT(*) AS total_orders,
                          COALESCE(SUM(is_late), 0) AS late_orders,
                          ROUND(100.0 * SUM(is_late) / NULLIF(COUNT(*), 0), 1) AS late_rate_pct,
                          ROUND(AVG(scheduled_days), 2) AS avg_scheduled_days,
                          ROUND(AVG(actual_days), 2) AS avg_actual_days,
                          ROUND(AVG(CASE WHEN is_late = 1 THEN actual_days - scheduled_days END), 2) AS avg_days_over_when_late
                   FROM shipments {where}""", **p)
    by_mode = query(f"""SELECT shipping_mode, MAX(scheduled_days) AS scheduled_days, COUNT(*) AS orders,
                               ROUND(100.0 * SUM(is_late) / COUNT(*), 1) AS late_rate_pct,
                               ROUND(AVG(actual_days), 2) AS avg_actual_days
                        FROM shipments {where} GROUP BY shipping_mode ORDER BY scheduled_days""", **p)
    by_market = query(f"""SELECT market, COUNT(*) AS orders, ROUND(100.0 * SUM(is_late) / COUNT(*), 1) AS late_rate_pct
                          FROM shipments {where} GROUP BY market ORDER BY late_rate_pct DESC""", **p)
    by_month = query(f"""SELECT DATE_FORMAT(order_date, '%Y-%m') AS month, COUNT(*) AS orders,
                                ROUND(100.0 * SUM(is_late) / COUNT(*), 1) AS late_rate_pct
                         FROM shipments {where} GROUP BY DATE_FORMAT(order_date, '%Y-%m') ORDER BY month""", **p)
    by_region = query(f"""SELECT order_region, COUNT(*) AS orders, ROUND(100.0 * SUM(is_late) / COUNT(*), 1) AS late_rate_pct
                          FROM shipments {where} GROUP BY order_region HAVING COUNT(*) >= 100
                          ORDER BY late_rate_pct DESC, orders DESC LIMIT 8""", **p)
    days_over = query(f"""SELECT CASE WHEN actual_days - scheduled_days >= 3 THEN '3+ days late'
                                      WHEN actual_days - scheduled_days = 2 THEN '2 days late'
                                      ELSE '1 day late' END AS bucket, COUNT(*) AS orders
                          FROM shipments {where} AND is_late = 1
                          GROUP BY bucket ORDER BY bucket""", **p)
    options = {
        "markets": [r["market"] for r in query("SELECT DISTINCT market FROM shipments ORDER BY 1")],
        "shipping_modes": [r["shipping_mode"] for r in query(
            "SELECT shipping_mode FROM shipments GROUP BY shipping_mode ORDER BY MAX(scheduled_days)")],
        "years": [int(r["y"]) for r in query("SELECT DISTINCT YEAR(order_date) AS y FROM shipments ORDER BY 1")],
    }
    return {"label": REAL_LABEL, "kpis": kpis, "by_mode": by_mode, "by_market": by_market,
            "by_month": by_month, "by_region": by_region, "days_over": days_over, "options": options, "is_available": True,
            "definition": "An order is LATE when the real shipping days are more than the scheduled shipping days."}



@app.get("/api/model")
def model_info(dataset_id: str = "default"):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return DatasetEngine.train_dynamic_model(df, report, dataset_id=dataset_id)
    m = load_metrics()
    return {"label": REAL_LABEL, "available": True, "data_kind": "REAL", **m}


# ------------------------------------------------------------------ alerts ----
@app.get("/api/alerts")
def alerts(dataset_id: str = "default"):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return DatasetEngine.compute_alerts(df, report)

    out = []
    # 1) shipment alerts - MACHINE LEARNING (test-period orders only, High band)
    try:
        ship_rows = query("""SELECT order_id, order_date, shipping_mode, market, order_region, order_sales,
                                    risk_probability, actually_late, prediction_set, top_factor
                             FROM vw_high_risk_shipments WHERE risk_level = 'High'
                             ORDER BY risk_probability DESC, order_sales DESC LIMIT 12""")
    except Exception:
        ship_rows = query("""SELECT order_id, order_date, shipping_mode, market, order_region, order_sales,
                                    risk_probability, actually_late
                             FROM vw_high_risk_shipments WHERE risk_level = 'High'
                             ORDER BY risk_probability DESC, order_sales DESC LIMIT 12""")
    for r in ship_rows:
        why = f" Strongest factor: {r['top_factor']}." if r.get("top_factor") else ""
        out.append({
            "id": f"ship-{r['order_id']}", "type": "shipment", "severity": "High", "entity_id": str(r["order_id"]),
            "title": f"Order {r['order_id']} ({r['shipping_mode']}, {r['order_region']}) may arrive late",
            "detail": f"Calibrated estimate: {round(100 * r['risk_probability'])}% chance of being late.{why} "
                      f"(Replay of a past order - real outcome: {'late' if r['actually_late'] else 'not late'}.)",
            "action": "Confirm carrier status and prepare to inform the customer.",
            "source": "ML MODEL", "label": REAL_LABEL, "data_kind": "REAL", "prediction_set": r.get("prediction_set")})
    # 2) supplier alerts - transparent score (Olist sellers)
    sup = mods.suppliers_overview()
    if sup.get("is_available"):
        for v in [v for v in sup["vendors"] if v["ranked"] and v["risk_level"] == "High"][:8]:
            out.append({
                "id": f"sup-{v['vendor']}", "type": "supplier", "severity": "High", "entity_id": v["vendor"],
                "title": f"{v['vendor']} is a high-risk supplier (score {v['risk_score']} / 100)",
                "detail": f"{v['late_pct']}% of {v['orders']} shipments missed the seller's shipping deadline; "
                          f"{v['avg_days_late_when_late']} days late on average when late.",
                "action": recommend.for_supplier(v)[0]["text"], "source": "RULE", "label": SUP_LABEL, "data_kind": "REAL"})
    # 3) inventory alerts - forecast + stated stock assumption (M5)
    inv = mods.inventory_overview(status="Critical")
    if inv.get("is_available"):
        for it in inv["items"][:10]:
            out.append({
                "id": f"inv-{it['item_id']}", "type": "inventory", "severity": "High", "entity_id": it["item_id"],
                "title": f"{it['item_id']} could run short before a new order arrives",
                "detail": f"Assumed stock covers {it['days_of_cover']} days; forecast {it['forecast_daily']} units/day; "
                          f"shortage probability {round(100 * it['shortage_probability'])}% (stock is an ASSUMPTION).",
                "action": f"Verify the real stock count, then order about {it['suggested_order_qty']} units.",
                "source": "ML MODEL", "label": M5_LABEL, "data_kind": "REAL"})
    counts = {t: sum(1 for a in out if a["type"] == t) for t in ("inventory", "supplier", "shipment")}
    shipment_total = one("SELECT COUNT(*) AS n FROM vw_high_risk_shipments WHERE risk_level = 'High'")["n"]
    return {"alerts": out, "counts": counts, "high_risk_shipments_total": shipment_total,
            "modules": {"inventory": bool(inv.get("is_available")), "suppliers": bool(sup.get("is_available"))}}


# ----------------------------------------------------------------- what-if ----
class ShipmentWhatIf(BaseModel):
    shipping_mode: str
    order_region: str
    customer_segment: str = "Consumer"
    payment_type: str = "DEBIT"
    total_quantity: int = Field(default=3, ge=1, le=50)
    order_month: int = Field(default=6, ge=1, le=12)
    order_hour: Optional[int] = Field(default=None, ge=0, le=23)
    order_weekday: Optional[int] = Field(default=None, ge=0, le=6)


@app.get("/api/whatif/options")
def whatif_options(dataset_id: str = "default"):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        modes = sorted(df["shipping_mode"].dropna().unique().tolist()) if "shipping_mode" in df.columns else ["Same Day", "First Class", "Second Class", "Standard Class"]
        mode_days = {m: (0 if m == "Same Day" else (1 if m == "First Class" else (2 if m == "Second Class" else 4))) for m in modes}
        regs = df["order_region"].dropna().unique().tolist() if "order_region" in df.columns else ["Western Europe", "US East", "East Asia"]
        mkts = df["market"].dropna().unique().tolist() if "market" in df.columns else ["Europe", "North America", "Pacific Asia"]
        reg_objs = [{"region": r, "market": mkts[0]} for r in regs]
        segs = df["customer_segment"].dropna().unique().tolist() if "customer_segment" in df.columns else ["Consumer", "Corporate", "Home Office"]
        pays = df["payment_type"].dropna().unique().tolist() if "payment_type" in df.columns else ["DEBIT", "TRANSFER", "PAYMENT"]
        sups = df["supplier"].dropna().unique().tolist() if "supplier" in df.columns else []
        return {
            "shipping_modes": modes,
            "mode_days": mode_days,
            "regions": reg_objs,
            "customer_segments": segs,
            "payment_types": pays,
            "suppliers": sups
        }

    b = load_model()
    seg = [r["customer_segment"] for r in query("SELECT DISTINCT customer_segment FROM shipments ORDER BY 1")]
    pay = [r["payment_type"] for r in query("SELECT DISTINCT payment_type FROM shipments ORDER BY 1")]
    inv = mods.inventory_overview()
    return {"shipping_modes": sorted(b["mode_days"], key=b["mode_days"].get),
            "mode_days": b["mode_days"],
            "regions": [{"region": r, "market": m} for r, m in sorted(b["region_market"].items())],
            "customer_segments": seg, "payment_types": pay,
            "suppliers": [],
            "m5_depts": inv["options"]["depts"] if inv.get("is_available") else [],
            "m5_assumptions": inv["summary"]["assumptions"] if inv.get("is_available") else None,
            "inventory_available": bool(inv.get("is_available"))}


@app.post("/api/whatif/shipment")
def whatif_shipment(body: ShipmentWhatIf, dataset_id: str = "default"):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return DatasetEngine.compute_whatif_shipment(df, report, body.model_dump())

    b = load_model()
    if body.shipping_mode not in b["mode_days"]:
        raise HTTPException(422, f"Unknown shipping mode: {body.shipping_mode}")
    if body.order_region not in b["region_market"]:
        raise HTTPException(422, f"Unknown region: {body.order_region}")
    hist = {r["shipping_mode"]: r["late_rate_pct"] for r in query("SELECT shipping_mode, late_rate_pct FROM vw_late_by_shipping_mode")}
    payload = body.model_dump()
    rows = {mode: ships.features_from_whatif(payload, mode) for mode in sorted(b["mode_days"], key=b["mode_days"].get)}
    from ml_core import add_time_features
    scored = ships.score_frame(add_time_features(pd.DataFrame(list(rows.values()))))
    compare = []
    for (mode, _), (_, s) in zip(rows.items(), scored.iterrows()):
        compare.append({"shipping_mode": mode, "scheduled_days": b["mode_days"][mode],
                        "probability": round(float(s["probability"]), 4), "raw_probability": round(float(s["raw_probability"]), 4),
                        "level": s["band"], "prediction_set": s["prediction_set"],
                        "historical_late_rate_pct": hist.get(mode)})
    chosen = next(c for c in compare if c["shipping_mode"] == body.shipping_mode)
    detail = ships.predict_order(rows[body.shipping_mode])
    recs = recommend.for_shipment({"order_id": "this order", "shipping_mode": body.shipping_mode}, detail)
    advice = [{"text": r["text"], "source": r["source"], "code": r["code"], "docs": r["docs"]} for r in recs]
    best = min(compare, key=lambda c: c["probability"])
    if best["shipping_mode"] != body.shipping_mode and chosen["probability"] - best["probability"] >= 0.20:
        advice.append({"text": f"{best['shipping_mode']} has a lower estimated late risk "
                               f"({round(100 * best['probability'])}% vs {round(100 * chosen['probability'])}%). "
                               f"This compares past patterns. It does not prove that switching would remove the delay.",
                       "source": "ML MODEL", "code": "SHIP-COMPARE-MODE", "docs": ["KB-04#shipping-mode-and-promise-dates"]})
    return {"label": REAL_LABEL, "data_kind": "REAL", "probability": chosen["probability"], "level": chosen["level"],
            "band": chosen["level"], "prediction_set": detail["prediction_set"], "prediction_set_text": detail["prediction_set_text"],
            "alert": detail["alert"], "threshold": detail["threshold"], "explanation": detail["explanation"],
            "model": b["model_name"], "model_version": b["version"], "compare": compare, "advice": advice,
            "note": "Calibrated estimate from a model trained on past DataCo orders. Not a guarantee."}


class InventoryWhatIf(BaseModel):
    demand_change_pct: float = Field(default=0, ge=-50, le=200)
    stock_cover_days: float = Field(default=14, ge=1, le=90)
    lead_time_days: int = Field(default=7, ge=1, le=28)
    service_level: float = Field(default=0.95, ge=0.5, le=0.999)
    review_period_days: int = Field(default=7, ge=1, le=28)
    dept: Optional[str] = None
    # older fields (version 2) - still accepted
    extra_delay_days: float = Field(default=0, ge=0, le=21)
    supplier: str = "All"


@app.post("/api/whatif/inventory")
def whatif_inventory(body: InventoryWhatIf, dataset_id: str = "default"):
    if dataset_id and dataset_id != "default":
        df, report = DatasetEngine.load_dataframe(dataset_id)
        return DatasetEngine.compute_whatif_inventory(df, report, body.model_dump())
    lead = int(min(body.lead_time_days + round(body.extra_delay_days), 28))
    return mods.inventory_whatif(body.stock_cover_days, lead, body.service_level, body.demand_change_pct,
                                 body.review_period_days, norm(body.dept))
