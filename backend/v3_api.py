"""
New API endpoints: model lab, explanations, M5 / Olist details,
recommendations, decision log, assistant, provenance and system status.
The original endpoints stay in backend/main.py.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

import assistant as assistant_mod
import decisions
import modules_service as mods
import recommend
import shipment_service as ships
from common import ROOT
from dataset_engine import DatasetEngine
from rag import KnowledgeBase

router = APIRouter(prefix="/api")
_state: dict = {}


def init(engine) -> None:
    _state["engine"] = engine
    try:
        decisions.ensure_table(engine)
        _state["decisions_ready"] = True
    except Exception as e:  # database down at start-up - endpoints will report it
        _state["decisions_ready"] = False
        _state["decisions_error"] = type(e).__name__


def engine():
    return _state["engine"]


def kb(dataset_id: str = "default") -> KnowledgeBase:
    if dataset_id and dataset_id != "default":
        try:
            cards = DatasetEngine.build_cards(dataset_id)
        except FileNotFoundError:
            raise HTTPException(404, f"Uploaded dataset '{dataset_id}' not found.")
        return KnowledgeBase.for_upload(cards)
    if "kb" not in _state:
        _state["kb"] = KnowledgeBase()
    return _state["kb"]


def _clean(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat()
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def q(sql: str, **p) -> list[dict]:
    with engine().connect() as conn:
        return [{k: _clean(v) for k, v in r.items()} for r in conn.execute(text(sql), p).mappings().all()]


def _need_decisions():
    if not _state.get("decisions_ready"):
        try:
            decisions.ensure_table(engine())
            _state["decisions_ready"] = True
        except Exception:
            raise HTTPException(503, "Cannot reach the database to store decisions. Check MySQL and your .env file.")


# ------------------------------------------------------------------ shipments
def lookup_order(order_id: int) -> Optional[dict]:
    rows = q("SELECT * FROM shipments WHERE order_id = :o", o=order_id)
    if not rows:
        return None
    order = rows[0]
    scored = q("SELECT order_id FROM shipment_risk_scores WHERE order_id = :o", o=order_id)
    order["in_test_period"] = bool(scored)
    return order


@router.get("/model/shap")
def model_shap():
    return ships.shap_global()


@router.get("/monitoring")
def monitoring():
    m = ships.metrics()
    return dict(label="REAL DATA - DataCo test-period replay", data_kind="REAL", **(m.get("monitoring") or {}))


@router.get("/shipments/at-risk")
def shipments_at_risk(
    band: str = "High",
    limit: int = Query(60, ge=1, le=500),
    prediction_set: Optional[str] = None,
    dataset_id: str = "default",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    sort_by: str = "risk_probability",
    sort_dir: str = "desc",
):
    if dataset_id not in ("default", "builtin", ""):
        try:
            return DatasetEngine.compute_at_risk_shipments(
                dataset_id, band=band, page=page, page_size=page_size, sort_by=sort_by, sort_dir=sort_dir
            )
        except FileNotFoundError:
            raise HTTPException(404, f"Dataset '{dataset_id}' not found.")
    base = ("SELECT order_id, order_date, shipping_mode, scheduled_days, market, order_region, order_sales, actually_late, "
            "risk_probability, risk_level {extra} FROM vw_high_risk_shipments WHERE (:b = 'All' OR risk_level = :b) {flt} "
            "ORDER BY risk_probability DESC, order_sales DESC LIMIT :lim")
    try:
        rows = q(base.format(extra=", raw_probability, prediction_set, top_factor",
                             flt="AND (:ps IS NULL OR prediction_set = :ps)"), b=band, lim=limit, ps=prediction_set)
    except Exception:   # older database without the new columns
        rows = q(base.format(extra="", flt=""), b=band, lim=limit)
    counts = q("SELECT risk_level, COUNT(*) AS n FROM shipment_risk_scores GROUP BY risk_level")
    return dict(label="REAL DATA - DataCo test-period orders (replay)", data_kind="REAL", orders=rows,
                band_counts={r["risk_level"]: int(r["n"]) for r in counts},
                note="Scores are for the newest 20% of orders, which the model never saw during training.")


@router.get("/shipments/{order_id}")
def shipment_detail(order_id: str, dataset_id: str = "default"):
    if dataset_id not in ("default", "builtin", ""):
        try:
            d = DatasetEngine.get_upload_order_detail(dataset_id, order_id)
        except FileNotFoundError:
            raise HTTPException(404, f"Dataset '{dataset_id}' not found.")
        if not d:
            raise HTTPException(404, f"Order {order_id} not found in dataset '{dataset_id}'.")
        try:
            d["decisions"] = decisions.list_all(engine(), "shipment", str(order_id)[:60], 20, dataset_id=dataset_id)
        except Exception:
            d["decisions"] = []
        return d

    try:
        oid = int(order_id)
    except ValueError:
        raise HTTPException(404, f"Order {order_id} not found.")
    order = lookup_order(oid)
    if not order:
        raise HTTPException(404, f"Order {oid} not found.")
    pred = ships.predict_order(order)
    recs = recommend.for_shipment(order, pred)
    past = []
    try:
        past = decisions.list_all(engine(), "shipment", str(oid), 20, dataset_id="builtin")
    except Exception:
        pass
    return dict(label="REAL DATA - DataCo", data_kind="REAL", order=order, prediction=pred, recommendations=recs,
                decisions=past,
                outcome_note=("Historical replay: the real outcome is known for this order." if order["in_test_period"]
                              else "This order was in the TRAINING period, so the model has seen it. Use test-period orders to judge the model."))


# ------------------------------------------------------------------ inventory / suppliers detail
@router.get("/inventory/item/{item_id}")
def inventory_item(item_id: str, dataset_id: str = "default"):
    if dataset_id not in ("default", "builtin", ""):
        try:
            d = DatasetEngine.get_upload_item_detail(dataset_id, item_id)
        except FileNotFoundError:
            raise HTTPException(404, f"Dataset '{dataset_id}' not found.")
        if d is None:
            raise HTTPException(404, f"Item {item_id} not found in dataset '{dataset_id}'.")
        try:
            d["decisions"] = decisions.list_all(engine(), "inventory", str(item_id)[:60], 20, dataset_id=dataset_id)
        except Exception:
            d["decisions"] = []
        return d

    d = mods.inventory_item(item_id)
    if d is None:
        raise HTTPException(404, f"Item {item_id} not found (or M5 not installed).")
    d["recommendations"] = recommend.for_inventory(d["item"])
    try:
        d["decisions"] = decisions.list_all(engine(), "inventory", item_id, 20, dataset_id="builtin")
    except Exception:
        d["decisions"] = []
    return dict(label="REAL DATA - M5 Walmart (stock ASSUMED)", data_kind="REAL", **d)


@router.get("/suppliers/detail")
def supplier_detail(vendor: str, dataset_id: str = "default"):
    if dataset_id not in ("default", "builtin", ""):
        try:
            d = DatasetEngine.get_upload_vendor_detail(dataset_id, vendor)
        except FileNotFoundError:
            raise HTTPException(404, f"Dataset '{dataset_id}' not found.")
        if d is None:
            raise HTTPException(404, f"Vendor '{vendor}' not found in dataset '{dataset_id}'.")
        try:
            d["decisions"] = decisions.list_all(engine(), "supplier", str(vendor)[:60], 20, dataset_id=dataset_id)
        except Exception:
            d["decisions"] = []
        return d

    d = mods.supplier_detail(vendor)
    if d is None:
        raise HTTPException(404, f"Vendor '{vendor}' not found (or Olist not installed).")
    d["recommendations"] = recommend.for_supplier(d["vendor"])
    try:
        d["decisions"] = decisions.list_all(engine(), "supplier", d["vendor"]["vendor"][:60], 20, dataset_id="builtin")
    except Exception:
        d["decisions"] = []
    return dict(label="REAL DATA - Olist sellers", data_kind="REAL", **d)


@router.get("/recommendations")
def recommendations(entity_type: str, entity_id: str, dataset_id: str = "default"):
    if entity_type == "shipment":
        return shipment_detail(entity_id, dataset_id=dataset_id)["recommendations"]
    if entity_type == "inventory":
        return inventory_item(entity_id, dataset_id=dataset_id)["recommendations"]
    if entity_type == "supplier":
        return supplier_detail(entity_id, dataset_id=dataset_id)["recommendations"]
    raise HTTPException(422, "entity_type must be shipment, inventory or supplier")


# ------------------------------------------------------------------ decisions
@router.post("/decisions")
def create_decision(body: decisions.DecisionIn):
    _need_decisions()
    return decisions.create(engine(), body)


@router.get("/decisions")
def list_decisions(entity_type: Optional[str] = None, entity_id: Optional[str] = None,
                   dataset_id: str = "default", limit: int = Query(200, ge=1, le=1000)):
    _need_decisions()
    return dict(decisions=decisions.list_all(engine(), entity_type, entity_id, limit, dataset_id=dataset_id))


@router.patch("/decisions/{decision_id}/outcome")
def decision_outcome(decision_id: int, body: decisions.OutcomeIn):
    _need_decisions()
    return decisions.record_outcome(engine(), decision_id, body)


@router.get("/decisions/summary")
def decision_summary(dataset_id: str = "default"):
    _need_decisions()
    return decisions.summary(engine(), dataset_id=dataset_id)


# ------------------------------------------------------------------ assistant
def _model_summary() -> Optional[str]:
    try:
        m = ships.metrics()
    except HTTPException:
        return None
    ch = m["chosen_model"]
    t = m["test_results"]
    boot = m["ml_vs_rule"]["bootstrap_auc_difference_vs_rule"]
    return (f"Shipment model: {ch} (chosen on validation data). Test ROC-AUC {t[ch]['roc_auc']}, PR-AUC {t[ch]['pr_auc']}, "
            f"Brier {t[ch]['brier']}; shipping-mode rule ROC-AUC {t['Business rule (shipping mode)']['roc_auc']}; "
            f"paired bootstrap gain {boot['mean_difference']} (95% interval {boot['ci95'][0]} to {boot['ci95'][1]}). "
            f"Alert threshold {m['decision']['threshold']}.")


def _supplier_summary() -> Optional[str]:
    s = mods.suppliers_overview()
    if not s.get("is_available"):
        return "Supplier module: Olist data not installed yet."
    k = s["kpis"]
    top = [v for v in s["vendors"] if v["ranked"]][:3]
    return (f"Supplier module (Olist sellers): {k['lines']} seller shipments, {k['late_rate_pct']}% late, {k['high_risk_vendors']} high-risk "
            f"vendors. Highest scores: " + "; ".join(f"{v['vendor']} {v['risk_score']}" for v in top) + ".")


def _inventory_summary() -> Optional[str]:
    s = mods.inventory_overview()
    if not s.get("is_available"):
        return "Inventory module: M5 data not installed yet."
    k = s["kpis"]
    return (f"Inventory module (M5, stock ASSUMED): {k['items']} items, {k['critical']} Critical, {k['reorder']} Reorder, "
            f"{k['ok']} OK under the default assumptions.")


def _upload_tools(dataset_id: str) -> dict:
    try:
        df, report = DatasetEngine.load_dataframe(dataset_id)
    except FileNotFoundError:
        raise HTTPException(404, f"Uploaded dataset '{dataset_id}' not found.")
    sup_data = DatasetEngine.compute_suppliers(df, report)
    inv_data = DatasetEngine.compute_inventory(df, report)
    ov_data = DatasetEngine.compute_overview(df, report)

    def _lookup_order(oid: int) -> Optional[dict]:
        if "order_id" not in df.columns:
            return None
        matches = df[df["order_id"].astype(str) == str(oid)]
        if matches.empty:
            return None
        r = matches.iloc[0]
        return {
            "order_id": oid,
            "order_date": str(r.get("order_date", "")),
            "shipping_mode": str(r.get("shipping_mode", "Standard Class")),
            "scheduled_days": int(r["scheduled_days"]) if "scheduled_days" in df.columns and r.get("scheduled_days") == r.get("scheduled_days") else 2,
            "actual_days": int(r["actual_days"]) if "actual_days" in df.columns and r.get("actual_days") == r.get("actual_days") else 2,
            "is_late": int(r["is_late"]) if "is_late" in df.columns and r.get("is_late") == r.get("is_late") else 0,
            "market": str(r.get("market", "Unknown")),
            "order_region": str(r.get("order_region", "Unknown")),
            "customer_segment": str(r.get("customer_segment", "Unknown")),
            "order_sales": float(r["order_sales"]) if "order_sales" in df.columns and r.get("order_sales") == r.get("order_sales") else 0.0,
            "in_test_period": False,
        }

    def _predict_order(o: dict) -> dict:
        w = DatasetEngine.compute_whatif_shipment(df, report, {"shipping_mode": o.get("shipping_mode", "Standard Class"), "order_region": o.get("order_region", "")})
        p = float(w["probability"])
        band = "High" if p >= 0.70 else ("Medium" if p >= 0.40 else "Low")
        return {
            "probability": p,
            "band": band,
            "model": w["model"],
            "prediction_set": "uncertain" if 0.35 <= p <= 0.65 else ("late" if p > 0.65 else "on_time"),
            "prediction_set_text": "Based on empirical rate in uploaded dataset",
            "explanation": {"top": []},
        }

    def _find_vendors(q_text: str) -> list[str]:
        if not sup_data.get("is_available"):
            return []
        ql = q_text.lower()
        return [s["supplier"] for s in sup_data["suppliers"] if s["supplier"].lower() in ql][:2]

    def _vendor_detail(vname: str) -> Optional[dict]:
        if not sup_data.get("is_available"):
            return None
        s = next((x for x in sup_data["suppliers"] if x["supplier"].lower() == vname.lower()), None)
        if not s:
            return None
        return {
            "vendor": {
                "vendor": s["supplier"],
                "orders": s["total_orders"],
                "late_pct": s["late_pct"],
                "smoothed_late_rate": s["late_pct"] / 100.0,
                "avg_days_late_when_late": s["avg_days_late"],
                "median_lead_time_days": s["avg_lead_days"],
                "risk_score": s["risk_score"],
                "risk_level": s["risk_level"],
            }
        }

    def _find_items(q_text: str) -> list[str]:
        if not inv_data.get("is_available"):
            return []
        ql = q_text.lower()
        hits = []
        for it in inv_data["items"]:
            sid = str(it["sku_id"])
            pname = str(it["product_name"])
            if sid.lower() in ql or pname.lower() in ql:
                hits.append(sid)
        return hits[:2]

    def _item_detail(iid: str) -> Optional[dict]:
        if not inv_data.get("is_available"):
            return None
        it = next((x for x in inv_data["items"] if str(x["sku_id"]).lower() == iid.lower() or str(x["product_name"]).lower() == iid.lower()), None)
        if not it:
            return None
        prob = 0.9 if it["stock_status"] == "Critical" else (0.5 if it["stock_status"] == "Reorder" else 0.1)
        return {
            "item": {
                "item_id": it["sku_id"],
                "dept_id": it["category"],
                "recent_daily_sales": it["avg_daily_demand"],
                "assumed_on_hand": it["stock_on_hand"],
                "forecast_daily": it["avg_daily_demand"],
                "days_of_supply": it["days_of_supply"],
                "days_of_cover": it["days_of_supply"],
                "shortage_probability": prob,
                "status": it["stock_status"],
                "suggested_order_qty": it["suggested_order_qty"],
                "is_upload_item": True,
            },
            "assumptions": {"stock_cover_days": it["days_of_supply"], "lead_time_days": it["lead_time_days"]},
        }

    def _recs_ship(o: dict, pred: dict) -> list[dict]:
        band = pred["band"]
        oid = o.get("order_id", "this order")
        if band == "High":
            return [
                dict(code="SHIP-CHECK-CARRIER", text=f"Confirm dispatch and carrier status for order {oid} before the promised date.",
                     source="RULE", evidence={"probability": pred["probability"]}, docs=["KB-04#when-an-order-has-high-predicted-delay-risk"], priority=1, note="Suggestion only - a manager decides."),
                dict(code="SHIP-TELL-CUSTOMER", text=f"Prepare to tell the customer early that order {oid} may arrive late.",
                     source="RULE", evidence={"probability": pred["probability"]}, docs=["KB-04#when-an-order-has-high-predicted-delay-risk"], priority=2, note="Suggestion only - a manager decides."),
            ]
        return [dict(code="SHIP-NORMAL", text=f"Keep normal tracking for order {oid}.", source="RULE", evidence={"probability": pred["probability"]},
                     docs=["KB-04#low-risk-orders"], priority=3, note="Suggestion only - a manager decides.")]

    def _recs_sup(v: dict) -> list[dict]:
        lvl = v["risk_level"]
        if lvl == "High":
            return [
                dict(code="SUP-RECOVERY-PLAN", text=f"Ask {v['vendor']} for updated delivery estimates on open orders and a written recovery plan.",
                     source="RULE", evidence={"risk_score": v["risk_score"]}, docs=["KB-05#high-risk-vendors-score-60-or-more"], priority=1, note="Suggestion only - a manager decides."),
                dict(code="SUP-ALT-SOURCE", text=f"Check whether an alternative supplier exists for products bought from {v['vendor']}.",
                     source="RULE", evidence={"risk_score": v["risk_score"]}, docs=["KB-05#high-risk-vendors-score-60-or-more"], priority=2, note="Suggestion only - a manager decides."),
            ]
        return [dict(code="SUP-MONITOR", text=f"Monitor {v['vendor']} against promised lead times.", source="RULE",
                     evidence={"risk_score": v["risk_score"]}, docs=["KB-05#low-risk-vendors-score-below-35"], priority=3, note="Suggestion only - a manager decides.")]

    def _recs_inv(it: dict) -> list[dict]:
        st = it["status"]
        if st in ("Critical", "Reorder"):
            return [dict(code="INV-REORDER", text=f"Place a replenishment order for about {int(it['suggested_order_qty'])} units of {it['item_id']}.",
                         source="RULE", evidence={"status": st}, docs=["KB-06#critical-items" if st == "Critical" else "KB-06#reorder-items"], priority=1, note="Suggestion only - a manager decides.")]
        return [dict(code="INV-NONE", text=f"No replenishment action needed for {it['item_id']}.", source="RULE",
                     evidence={"status": st}, docs=["KB-06#status-rules"], priority=4, note="Suggestion only - a manager decides.")]

    def _model_sum() -> Optional[str]:
        m = DatasetEngine.train_dynamic_model(df, report, dataset_id=dataset_id)
        if not m.get("available"):
            return f"Model status for {report.get('filename', dataset_id)}: {m.get('reason', 'not available')}"
        ch = m["chosen_model"]
        res = m["test_results"][ch]
        top_f = ", ".join(f"{x['feature']} ({x['auc_drop']})" for x in m.get("top_features", [])[:3])
        return (f"Model for {report.get('filename', dataset_id)}: {ch} ({m['split']}). "
                f"Test ROC-AUC {res['roc_auc']}, accuracy {res['accuracy']}, precision {res['precision']}, recall {res['recall']}. "
                f"Top features: {top_f}.")

    def _sup_sum() -> Optional[str]:
        if not sup_data.get("is_available"):
            return f"Supplier analytics unavailable for {dataset_id}: {sup_data.get('missing_reason')}"
        sups = sup_data["suppliers"]
        hi = sum(1 for s in sups if s["risk_level"] == "High")
        top3 = "; ".join(f"{s['supplier']} {s['risk_score']}" for s in sups[:3])
        return f"Suppliers in {report.get('filename', dataset_id)}: {len(sups)} suppliers, {hi} high-risk. Highest scores: {top3}."

    def _inv_sum() -> Optional[str]:
        if not inv_data.get("is_available"):
            return f"Inventory analytics unavailable for {dataset_id}: {inv_data.get('missing_reason')}"
        ik = inv_data["kpis"]
        return (f"Inventory in {report.get('filename', dataset_id)}: {ik['total_skus']} items, {ik['critical_skus']} Critical, "
                f"{ik['reorder_skus']} Reorder, {ik['ok_skus']} OK (avg {ik['avg_days_of_supply']} days of supply).")

    def _ov_sum() -> Optional[str]:
        sh = ov_data["shipments"]
        return (f"Dataset {report.get('filename', dataset_id)} has {report['total_rows']} rows and {report['total_cols']} columns. "
                + (f"Shipments: {sh['total_orders']} orders, {sh['late_orders']} late ({sh['late_rate_pct']}% late rate)." if sh.get("is_available") else ""))

    return dict(
        order=_lookup_order, predict=_predict_order, vendor=_vendor_detail, item=_item_detail,
        find_vendors=_find_vendors, find_items=_find_items,
        recs_shipment=_recs_ship, recs_supplier=_recs_sup, recs_inventory=_recs_inv,
        model_summary=_model_sum, supplier_summary=_sup_sum, inventory_summary=_inv_sum, overview_summary=_ov_sum,
    )


def tools(dataset_id: str = "default") -> dict:
    if dataset_id and dataset_id != "default":
        return _upload_tools(dataset_id)
    return dict(
        order=lookup_order, predict=lambda o: ships.predict_order(o),
        vendor=mods.supplier_detail, item=mods.inventory_item, find_vendors=mods.find_vendors_in_text,
        recs_shipment=recommend.for_shipment, recs_supplier=recommend.for_supplier, recs_inventory=recommend.for_inventory,
        model_summary=_model_summary, supplier_summary=_supplier_summary, inventory_summary=_inventory_summary)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=600)
    use_retrieval: bool = True
    force_offline: bool = False
    dataset_id: str = "default"


@router.post("/assistant/ask")
def assistant_ask(body: AskIn):
    ds = body.dataset_id or "default"
    return assistant_mod.answer(body.question, tools(ds), kb(ds), body.use_retrieval, body.force_offline, dataset_id=ds)


@router.get("/assistant/status")
def assistant_status(dataset_id: str = "default"):
    ds = dataset_id or "default"
    cfg = assistant_mod.llm_config()
    active_kb = kb(ds)
    docs = active_kb.documents()
    if ds != "default":
        df, report = DatasetEngine.load_dataframe(ds)
        examples = ["Summarize this uploaded dataset."]
        if report["capabilities"].get("ml_predictive"):
            examples.append("How accurate is the late delivery model on this dataset?")
        if report["capabilities"].get("suppliers"):
            sups = DatasetEngine.compute_suppliers(df, report)["suppliers"]
            if sups:
                examples.append(f"Is supplier {sups[0]['supplier']} risky?")
            examples.append("Which suppliers are the riskiest?")
        if report["capabilities"].get("inventory"):
            inv = DatasetEngine.compute_inventory(df, report)["items"]
            if inv:
                examples.append(f"What is the stock status of {inv[0]['sku_id']}?")
        if "order_id" in df.columns and not df["order_id"].dropna().empty:
            oid = df["order_id"].dropna().iloc[0]
            examples.append(f"Why is order {oid} risky?")
    else:
        examples = ["Why is order 66358 risky and what should I do?", "How reliable are the delay probabilities?", "Why is order 64813 marked uncertain?",
                    "Does machine learning beat the simple shipping-mode rule?", "Does M5 contain real stock levels?",
                    "How is the supplier risk score calculated?", "Which sellers are the riskiest?", "What does an uncertain prediction set mean?"]
    return dict(dataset_id=ds, llm=cfg, documents=docs, sections=len(active_kb.chunks),
                mode_explained=("A language model writes the answer from the evidence." if cfg["ready"] else
                                "Offline mode: answers are built directly from the evidence (no language model). "
                                "Set LLM_PROVIDER and an API key in .env to enable one."),
                examples=examples)


@router.post("/assistant/reload")
def assistant_reload():
    _state.pop("kb", None)
    return dict(sections=len(kb().chunks))


# ------------------------------------------------------------------ provenance + status
@router.get("/provenance")
def provenance():
    p = ROOT / "data" / "provenance.json"
    if not p.exists():
        raise HTTPException(503, "Run  python python/provenance.py  to build the provenance record.")
    return json.loads(p.read_text(encoding="utf-8"))


@router.get("/system/status")
def system_status():
    db_ok = True
    try:
        q("SELECT 1 AS ok")
    except Exception:
        db_ok = False
    try:
        b = ships.bundle()
        model = dict(ready=True, name=b["model_name"], version=b["version"])
    except HTTPException as e:
        model = dict(ready=False, reason=e.detail)
    return dict(database=db_ok, shipment_model=model, inventory_m5=mods.m5_status(), suppliers=mods.supplier_status(),
                assistant=dict(llm=assistant_mod.llm_config(), knowledge_sections=len(kb().chunks)),
                decision_log=bool(_state.get("decisions_ready")))
