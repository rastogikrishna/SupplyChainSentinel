"""Tests for uploaded CSV support across Assistant, Model Lab, Decision Log, and Delete."""
import io


def _make_full_csv(rows: int = 60) -> bytes:
    buf = io.StringIO()
    buf.write("order_id,order_date,shipping_mode,scheduled_days,actual_days,market,supplier,sku_id,stock_on_hand,avg_daily_demand\n")
    modes = ["First Class", "Second Class", "Standard Class"]
    sups = ["AlphaSupply", "BetaFreight"]
    for i in range(rows):
        mode = modes[i % len(modes)]
        sched = 1 if mode == "First Class" else (2 if mode == "Second Class" else 4)
        actual = sched + (1 if (mode == "First Class" or i % 3 == 0) else 0)
        sup = sups[i % len(sups)]
        sku = f"TEST_SKU_{(i % 4) + 1}"
        stock = 20 if i % 4 == 0 else 200
        demand = 10
        buf.write(f"{1000 + i},2026-01-{(i % 28) + 1:02d},{mode},{sched},{actual},Europe,{sup},{sku},{stock},{demand}\n")
    return buf.getvalue().encode("utf-8")


def _make_no_target_csv(rows: int = 30) -> bytes:
    buf = io.StringIO()
    buf.write("sku_id,product_name,stock_on_hand,avg_daily_demand,supplier\n")
    for i in range(rows):
        buf.write(f"INV_{i},Widget {i},{50 + i},{10},AcmeCo\n")
    return buf.getvalue().encode("utf-8")


def test_upload_full_workflow_and_delete(client, tmp_root):
    # 1. Upload valid CSV
    up = client.post("/api/upload", files={"file": ("my_test_upload.csv", _make_full_csv(), "text/csv")})
    assert up.status_code == 200, up.text
    ds_id = up.json()["dataset_id"]
    assert ds_id == "my_test_upload"

    # 2. Assistant uses upload cards (UP-<id>-*) and general method guides only
    st = client.get("/api/assistant/status", params={"dataset_id": ds_id})
    assert st.status_code == 200
    doc_ids = {d["doc_id"] for d in st.json()["documents"]}
    assert f"UP-{ds_id}-1" in doc_ids
    assert not (doc_ids & {"KB-G1", "KB-G2", "KB-G3", "KB-01", "KB-02", "KB-03"})

    ask = client.post("/api/assistant/ask", json={
        "question": "Summarize the uploaded dataset and late delivery model results.",
        "dataset_id": ds_id,
    })
    assert ask.status_code == 200, ask.text
    ans = ask.json()
    assert ans["checks"]["grounded"] is True
    assert ans["checks"]["invalid_citations"] == []
    assert any(e.get("doc_id", "").startswith(f"UP-{ds_id}-") for e in ans["evidence"])

    abstain = client.post("/api/assistant/ask", json={"question": "Who won the 1966 world cup?", "dataset_id": ds_id}).json()
    assert abstain["abstained"] is True

    # 3. Model endpoint returns 4-model comparison, split info, top features, and caches result
    mdl = client.get("/api/model", params={"dataset_id": ds_id})
    assert mdl.status_code == 200, mdl.text
    mj = mdl.json()
    assert mj["available"] is True
    assert mj["split_type"] == "time-based"
    assert set(mj["models_compared"]) == {"Dummy baseline", "Simple rule (shipping mode)", "Logistic Regression", "Random Forest"}
    for name in mj["models_compared"]:
        assert {"roc_auc", "accuracy", "precision", "recall"} <= set(mj["test_results"][name])
    assert mj["top_features"]
    assert (tmp_root / "uploads" / f"{ds_id}_model.json").exists()
    assert (tmp_root / "uploads" / f"{ds_id}_cards.json").exists()

    # 4. Decisions saved with dataset_id and filtered per dataset
    dec = client.post("/api/decisions", json={
        "dataset_id": ds_id,
        "entity_type": "supplier",
        "entity_id": "AlphaSupply",
        "recommendation_code": "SUP-RECOVERY-PLAN",
        "recommendation_text": "Ask AlphaSupply for updated estimates.",
        "decision": "accepted",
    })
    assert dec.status_code == 200, dec.text
    assert dec.json()["dataset_id"] == ds_id

    up_list = client.get("/api/decisions", params={"dataset_id": ds_id}).json()["decisions"]
    assert len(up_list) == 1 and up_list[0]["entity_id"] == "AlphaSupply"
    up_sum = client.get("/api/decisions/summary", params={"dataset_id": ds_id}).json()
    assert up_sum["total"] == 1
    builtin_list = client.get("/api/decisions", params={"dataset_id": "default"}).json()["decisions"]
    assert all(d["dataset_id"] == "builtin" for d in builtin_list)

    # 5. Built-in dataset cannot be deleted; uploaded dataset delete removes CSV + cache + manifest
    assert client.delete("/api/datasets/default").status_code == 400
    dlt = client.delete(f"/api/datasets/{ds_id}")
    assert dlt.status_code == 200 and dlt.json()["deleted"] == ds_id
    assert not (tmp_root / "uploads" / f"{ds_id}.csv").exists()
    assert not (tmp_root / "uploads" / f"{ds_id}_model.json").exists()
    assert not (tmp_root / "uploads" / f"{ds_id}_cards.json").exists()
    assert all(d["id"] != ds_id for d in client.get("/api/datasets").json())


def test_upload_without_target_returns_friendly_message(client):
    up = client.post("/api/upload", files={"file": ("no_target_inv.csv", _make_no_target_csv(), "text/csv")})
    assert up.status_code == 200, up.text
    ds_id = up.json()["dataset_id"]
    mdl = client.get("/api/model", params={"dataset_id": ds_id})
    assert mdl.status_code == 200
    body = mdl.json()
    assert body["available"] is False
    assert "reason" in body and body["needed_columns"]["target"]

    # Friendly needs_columns on shipments at-risk and suppliers when columns are missing
    ar = client.get("/api/shipments/at-risk", params={"dataset_id": ds_id}).json()
    assert ar["is_available"] is False
    assert ar["orders"] == []
    assert "needs_columns" in ar and ar["needs_columns"]

    assert client.delete(f"/api/datasets/{ds_id}").status_code == 200


def test_upload_watch_lists_drawers_and_decision_isolation(client):
    baseline_before = client.get("/api/decisions/summary", params={"dataset_id": "default"}).json()["total"]

    up = client.post("/api/upload", files={"file": ("watch_list_test.csv", _make_full_csv(60), "text/csv")})
    assert up.status_code == 200, up.text
    ds_id = up.json()["dataset_id"]

    # Shipments at-risk scored with cached ML model, paged 25/page
    ar = client.get("/api/shipments/at-risk", params={"dataset_id": ds_id, "band": "All", "page": 1, "page_size": 25})
    assert ar.status_code == 200, ar.text
    arj = ar.json()
    assert arj["is_available"] is True
    assert arj["method"] == "model"
    assert arj["total"] == 60
    assert len(arj["orders"]) == 25
    first_order = arj["orders"][0]
    assert first_order["risk_level"] in ("High", "Medium", "Low")
    assert len(first_order["reasons"]) >= 1

    # Order, item, supplier detail & overview alerts entity_id
    oid = first_order["order_id"]
    odet = client.get(f"/api/shipments/{oid}", params={"dataset_id": ds_id})
    assert odet.status_code == 200 and odet.json()["order"]["order_id"] == oid
    assert len(odet.json()["recommendations"]) >= 1

    idet = client.get("/api/inventory/item/TEST_SKU_1", params={"dataset_id": ds_id})
    assert idet.status_code == 200 and idet.json()["item"]["sku_id"] == "TEST_SKU_1"

    sdet = client.get("/api/suppliers/detail", params={"vendor": "AlphaSupply", "dataset_id": ds_id})
    assert sdet.status_code == 200 and sdet.json()["vendor"]["supplier"] == "AlphaSupply"

    alerts = client.get("/api/alerts", params={"dataset_id": ds_id}).json()["alerts"]
    assert any(a.get("entity_id") for a in alerts)

    # Record a decision on that order and verify Decision Log counts per dataset
    rec = odet.json()["recommendations"][0]
    post = client.post("/api/decisions", json={
        "dataset_id": ds_id,
        "entity_type": "shipment",
        "entity_id": str(oid),
        "recommendation_code": rec["code"],
        "recommendation_text": rec["text"],
        "decision": "accepted",
    })
    assert post.status_code == 200, post.text
    assert client.get("/api/decisions/summary", params={"dataset_id": ds_id}).json()["total"] == 1
    assert client.get("/api/decisions/summary", params={"dataset_id": "default"}).json()["total"] == baseline_before

    # Rule fallback on small <50-row CSV with shipping_mode + order_region
    small_csv = (
        "order_id,shipping_mode,order_region,is_late\n"
        + "\n".join(
            f"SM-{i},{'First Class' if i % 2 == 0 else 'Standard Class'},Europe,{1 if i % 2 == 0 else 0}"
            for i in range(12)
        )
    ).encode("utf-8")
    up_sm = client.post("/api/upload", files={"file": ("small_rule_test.csv", small_csv, "text/csv")})
    assert up_sm.status_code == 200
    sm_id = up_sm.json()["dataset_id"]
    sm_ar = client.get("/api/shipments/at-risk", params={"dataset_id": sm_id, "band": "All"}).json()
    assert sm_ar["is_available"] is True
    assert sm_ar["method"] == "rule"
    assert sm_ar["total"] == 12

    assert client.delete(f"/api/datasets/{ds_id}").status_code == 200
    assert client.delete(f"/api/datasets/{sm_id}").status_code == 200


def test_shipments_without_late_column_no_crash_and_no_fake_numbers(client):
    csv_bytes = (
        "order_id,order_date,shipping_mode,market,order_region\n"
        + "\n".join(f"NOLATE-{i},2026-03-0{(i % 9) + 1},First Class,Europe,Western Europe" for i in range(10))
    ).encode("utf-8")
    up = client.post("/api/upload", files={"file": ("shipments_no_late.csv", csv_bytes, "text/csv")})
    assert up.status_code == 200, up.text
    ds_id = up.json()["dataset_id"]

    # Overview must not KeyError 'is_late' or return fake 2.5 / 3.0 days
    ov = client.get("/api/overview", params={"dataset_id": ds_id})
    assert ov.status_code == 200, ov.text
    sh = ov.json()["shipments"]
    assert sh["is_available"] is True
    assert sh["total_orders"] == 10
    assert sh["late_orders"] is None
    assert sh["late_rate_pct"] is None
    assert sh["avg_scheduled_days"] is None
    assert sh["avg_actual_days"] is None
    assert "late/on-time column not available" in (sh.get("note") or "")

    # Logistics & assistant cards must succeed without KeyError
    log = client.get("/api/logistics", params={"dataset_id": ds_id})
    assert log.status_code == 200
    assert log.json()["kpis"]["late_rate_pct"] is None

    st = client.get("/api/assistant/status", params={"dataset_id": ds_id})
    assert st.status_code == 200
    assert any(d["doc_id"] == f"UP-{ds_id}-1" for d in st.json()["documents"])

    # At-risk endpoint returns 200 with friendly missing message
    ar = client.get("/api/shipments/at-risk", params={"dataset_id": ds_id})
    assert ar.status_code == 200
    assert ar.json()["is_available"] is False
    assert ar.json()["needs_columns"]

    assert client.delete(f"/api/datasets/{ds_id}").status_code == 200


def test_inventory_stock_without_demand_no_fake_numbers(client):
    stock_only = (
        "sku_id,product_name,stock_on_hand\n"
        "SKU-A,Pump A,50\n"
        "SKU-B,Valve B,120\n"
    ).encode("utf-8")
    up = client.post("/api/upload", files={"file": ("stock_only_inv.csv", stock_only, "text/csv")})
    assert up.status_code == 200, up.text
    ds_id = up.json()["dataset_id"]

    inv = client.get("/api/inventory", params={"dataset_id": ds_id})
    assert inv.status_code == 200
    ij = inv.json()
    assert ij["is_available"] is False
    assert ij["items"] == []
    assert "needs_columns" in ij and ij["needs_columns"]

    ov = client.get("/api/overview", params={"dataset_id": ds_id})
    assert ov.status_code == 200
    assert ov.json()["inventory"]["is_available"] is False
    assert ov.json()["inventory"]["total_skus"] == 0

    assert client.delete(f"/api/datasets/{ds_id}").status_code == 200

    # Minimal stock + demand (no warehouse, supplier, lead_time, safety, or cost) -> no fake defaults
    min_inv = (
        "sku_id,stock_on_hand,avg_daily_demand\n"
        "SKU-MIN-1,50,10\n"
    ).encode("utf-8")
    up2 = client.post("/api/upload", files={"file": ("stock_and_demand_min.csv", min_inv, "text/csv")})
    assert up2.status_code == 200
    ds2 = up2.json()["dataset_id"]
    inv2 = client.get("/api/inventory", params={"dataset_id": ds2}).json()
    assert inv2["is_available"] is True
    row = inv2["items"][0]
    assert row["days_of_supply"] == 5.0
    assert row["warehouse"] is None
    assert row["supplier"] is None
    assert row["lead_time_days"] is None
    assert row["safety_days"] is None
    assert row["stock_value"] is None
    assert row["stock_status"] == "Not available"

    assert client.delete(f"/api/datasets/{ds2}").status_code == 200
