"""Every endpoint answers, labels its data, and all evaluation and upload features behave."""
import json


def test_health_and_status(client):
    h = client.get("/api/health").json()
    assert h["database"] is True and h["model_ready"] is True
    s = client.get("/api/system/status").json()
    assert s["shipment_model"]["ready"] and s["inventory_m5"]["available"] and s["suppliers"]["available"]


def test_original_endpoints_still_work(client):
    for path in ("/api/datasets", "/api/overview", "/api/logistics", "/api/suppliers", "/api/inventory",
                 "/api/model", "/api/alerts", "/api/whatif/options"):
        r = client.get(path)
        assert r.status_code == 200, (path, r.text[:300])
        assert "NaN" not in r.text


def test_overview_is_all_real(client):
    o = client.get("/api/overview").json()
    assert o["data_kind"] == "REAL"
    assert all(f["data_kind"] in ("REAL", "RULE") for f in o["findings"])
    assert "DEMO" not in json.dumps(o)


def test_logistics_filters(client):
    r = client.get("/api/logistics", params={"market": "Europe", "shipping_mode": "Second Class"}).json()
    assert r["kpis"]["total_orders"] > 0


def test_model_lab_contents(client):
    m = client.get("/api/model").json()
    for k in ("validation_scores", "test_results", "curves", "calibration", "threshold_curve_validation",
              "conformal", "ml_vs_rule", "experiments", "monitoring", "decision"):
        assert k in m, k
    assert m["experiments"]["historical_reproduction"]["matches"] is True
    s = client.get("/api/model/shap").json()
    assert s["global_importance"][0]["mean_abs_shap"] > 0
    assert s["additivity_max_error"] < 1e-9


def test_whatif_shipment_explains(client):
    o = client.get("/api/whatif/options").json()
    body = {"shipping_mode": o["shipping_modes"][0], "order_region": o["regions"][0]["region"], "total_quantity": 3, "order_month": 6}
    r = client.post("/api/whatif/shipment", json=body).json()
    assert 0 <= r["probability"] <= 1 and r["band"] in ("Low", "Medium", "High")
    e = r["explanation"]
    assert abs(e["base_value"] + sum(c["contribution"] for c in e["contributions"]) - e["prediction"]) < 0.002
    assert client.post("/api/whatif/shipment", json={**body, "shipping_mode": "Teleport"}).status_code == 422


def test_shipments_at_risk_and_detail(client):
    r = client.get("/api/shipments/at-risk", params={"band": "High", "limit": 5}).json()
    assert r["orders"] and all(o["risk_level"] == "High" for o in r["orders"])
    oid = r["orders"][0]["order_id"]
    d = client.get(f"/api/shipments/{oid}").json()
    assert d["order"]["in_test_period"] is True
    assert d["prediction"]["explanation"]["top"]
    assert d["recommendations"] and all(rec["docs"] for rec in d["recommendations"])
    assert client.get("/api/shipments/999999999").status_code == 404


def test_inventory_module(client):
    inv = client.get("/api/inventory").json()
    assert inv["is_available"] and inv["kpis"]["items"] == 15
    item = inv["items"][0]["item_id"]
    d = client.get(f"/api/inventory/item/{item}").json()
    assert d["forecast"] and d["recommendations"]
    w = client.post("/api/whatif/inventory", json={"stock_cover_days": 3, "lead_time_days": 14, "demand_change_pct": 50}).json()
    assert w["after"]["Critical"] >= w["before"]["Critical"]
    legacy = client.post("/api/whatif/inventory", json={"demand_change_pct": 20, "extra_delay_days": 5, "supplier": "All"})
    assert legacy.status_code == 200


def test_supplier_module(client):
    s = client.get("/api/suppliers").json()
    assert s["is_available"] and s["vendors"]
    assert all(0 <= v["risk_score"] <= 100 for v in s["vendors"])
    v = s["vendors"][0]["vendor"]
    d = client.get("/api/suppliers/detail", params={"vendor": v}).json()
    assert d["recommendations"]


def test_decision_log_round_trip(client):
    base = {"entity_type": "shipment", "entity_id": "123", "recommendation_code": "SHIP-CHECK-CARRIER",
            "recommendation_text": "Confirm carrier status", "recommendation_source": "ML MODEL",
            "evidence": {"p": 0.9}, "risk_probability": 0.9}
    a = client.post("/api/decisions", json={**base, "decision": "accepted"}).json()
    assert a["id"] and a["final_action"] == "Confirm carrier status"
    assert client.post("/api/decisions", json={**base, "decision": "rejected"}).status_code == 422   # reason needed
    assert client.post("/api/decisions", json={**base, "decision": "modified", "reason": "x"}).status_code == 422
    m = client.post("/api/decisions", json={**base, "decision": "modified", "reason": "carrier known", "final_action": "Call depot"}).json()
    assert m["final_action"] == "Call depot"
    o = client.patch(f"/api/decisions/{a['id']}/outcome", json={"outcome": "problem_avoided"}).json()
    assert o["outcome"] == "problem_avoided" and o["outcome_recorded_at"]
    lst = client.get("/api/decisions", params={"entity_type": "shipment", "entity_id": "123"}).json()["decisions"]
    assert len(lst) == 2
    summ = client.get("/api/decisions/summary").json()
    assert summ["total"] >= 2 and summ["by_decision"]["accepted"] >= 1


def test_assistant_grounded_offline(client):
    oid = client.get("/api/shipments/at-risk", params={"limit": 1}).json()["orders"][0]["order_id"]
    r = client.post("/api/assistant/ask", json={"question": f"Why is order {oid} risky and what should I do?"}).json()
    kinds = {e["kind"] for e in r["evidence"]}
    assert {"F", "P", "D", "R"} <= kinds
    assert r["checks"]["invalid_citations"] == [] and r["checks"]["grounded"]
    off = client.post("/api/assistant/ask", json={"question": "Who won the football world cup in 1966?"}).json()
    assert off["abstained"] is True
    vend = client.get("/api/suppliers").json()["vendors"][0]
    sid = vend["seller_id"][:8]
    v = client.post("/api/assistant/ask", json={"question": f"Is seller {sid} a risky supplier?"}).json()
    assert any(vend["vendor"] in e["text"] for e in v["evidence"] if e["kind"] == "F")
    st = client.get("/api/assistant/status").json()
    assert st["llm"]["provider"] == "none" and st["sections"] > 20


def test_provenance_and_monitoring(client):
    p = client.get("/api/provenance").json()
    assert all(f["kind"] != "SYNTHETIC" for f in p["files"])
    m = client.get("/api/monitoring").json()
    assert m["by_month"] and m["feature_drift_train_vs_test"]
