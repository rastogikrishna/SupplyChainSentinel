"""
Evidence-linked recommendations (transparent rules, not a language model).

Each suggestion carries:
  code      - stable id, so decisions can be analysed later per rule
  text      - what a manager could consider doing
  source    - RULE (fixed, documented logic) or ML MODEL (depends on a model estimate)
  evidence  - the exact numbers that triggered it
  docs      - the approved playbook section it comes from
They are suggestions for a human to accept, reject or modify - never automatic actions.
"""
from __future__ import annotations


def _rec(code, text, source, evidence, docs, priority):
    return dict(code=code, text=text, source=source, evidence=evidence, docs=docs, priority=priority,
                note="Suggestion only - a manager decides.")


def for_shipment(order: dict, pred: dict) -> list[dict]:
    p, band, pset = pred["probability"], pred["band"], pred["prediction_set"]
    top = (pred.get("explanation") or {}).get("top") or []
    top_txt = ", ".join(f"{c['label']} = {c['value']}" for c in top[:2] if c["contribution"] > 0) or "no single factor"
    ev = dict(calibrated_probability=p, band=band, prediction_set=pset, model_version=pred.get("model_version"),
              top_factors=top_txt)
    oid = order.get("order_id")
    ref = f"order {oid}" if str(oid).isdigit() else "this order"
    out = []
    if pset == "uncertain":
        out.append(_rec("SHIP-REVIEW-UNCERTAIN", f"The model is unsure about {ref}. Review it manually before taking any action.",
                        "ML MODEL", ev, ["KB-04#when-the-model-is-uncertain", "KB-08#prediction-sets-conformal-prediction"], 1))
    if band == "High":
        out.append(_rec("SHIP-CHECK-CARRIER", f"Confirm dispatch and carrier status for {ref} before the promised date.",
                        "ML MODEL", ev, ["KB-04#when-an-order-has-high-predicted-delay-risk"], 1))
        out.append(_rec("SHIP-TELL-CUSTOMER", f"Prepare to tell the customer early that {ref} may arrive late.",
                        "ML MODEL", ev, ["KB-04#when-an-order-has-high-predicted-delay-risk"], 2))
    if order.get("shipping_mode") == "First Class":
        out.append(_rec("SHIP-REVIEW-PROMISE", "Review the First Class promise date: in the DataCo data every First Class order took 2 days "
                        "against a 1-day schedule.", "RULE", dict(shipping_mode="First Class", scheduled_days=1),
                        ["KB-04#shipping-mode-and-promise-dates", "KB-01#known-dataset-patterns-and-limitations"], 2))
    if band == "Medium" and pset != "uncertain":
        out.append(_rec("SHIP-WATCH", f"Keep {ref} on a watch list and re-check its status midway through shipping.",
                        "ML MODEL", ev, ["KB-08#risk-bands"], 3))
    if band == "Low" and not out:
        out.append(_rec("SHIP-NORMAL", "No special action needed. Keep normal tracking.", "ML MODEL", ev, ["KB-04#low-risk-orders"], 4))
    return out


def for_supplier(v: dict) -> list[dict]:
    ev = dict(risk_score=v.get("risk_score"), risk_level=v.get("risk_level"), late_pct=v.get("late_pct"),
              smoothed_late_rate=v.get("smoothed_late_rate"), avg_days_late_when_late=v.get("avg_days_late_when_late"),
              orders=v.get("orders"))
    name = v.get("vendor")
    lvl = v.get("risk_level")
    out = []
    if not v.get("ranked", True):
        out.append(_rec("SUP-TOO-FEW", f"{name} has too few deliveries for a reliable score. Gather more history before acting.",
                        "RULE", ev, ["KB-05#small-vendors"], 2))
    if lvl == "High":
        out.append(_rec("SUP-RECOVERY-PLAN", f"Ask {name} for updated delivery estimates on open orders and a written recovery plan.",
                        "RULE", ev, ["KB-05#high-risk-vendors-score-60-or-more"], 1))
        out.append(_rec("SUP-ALT-SOURCE", f"Check whether a qualified alternative supplier exists for products bought from {name}.",
                        "RULE", ev, ["KB-05#high-risk-vendors-score-60-or-more"], 2))
    elif lvl == "Medium":
        buf = v.get("avg_days_late_when_late")
        out.append(_rec("SUP-ADD-BUFFER", f"Add a buffer of about {round(buf) if buf == buf and buf is not None else 'a few'} days to "
                        f"{name}'s promised lead time when planning orders.", "RULE", ev, ["KB-05#medium-risk-vendors-score-35-to-59-9"], 2))
    else:
        out.append(_rec("SUP-MONITOR", f"Keep normal monitoring of {name}.", "RULE", ev, ["KB-05#low-risk-vendors-score-below-35"], 4))
    return out


def for_inventory(item: dict) -> list[dict]:
    ev = dict(status=item.get("status"), assumed_on_hand=item.get("assumed_on_hand"), days_of_cover=item.get("days_of_cover"),
              forecast_daily=item.get("forecast_daily"), shortage_probability=item.get("shortage_probability"),
              suggested_order_qty=item.get("suggested_order_qty"))
    iid = item.get("item_id")
    st = item.get("status")
    out = [_rec("INV-VERIFY-STOCK", f"Check the real stock count of {iid} first: the stock figure is an assumption (M5 has no stock data).",
                "RULE", ev, ["KB-06#always-verify-the-stock-count-first", "KB-02#what-m5-does-not-contain"], 1)] if st != "OK" else []
    if st == "Critical":
        out.append(_rec("INV-ORDER-NOW", f"Place a replenishment order for about {item.get('suggested_order_qty')} units of {iid} now and ask "
                        "about faster delivery.", "ML MODEL", ev, ["KB-06#critical-items"], 1))
    elif st == "Reorder":
        out.append(_rec("INV-REORDER", f"Place the next replenishment order for about {item.get('suggested_order_qty')} units of {iid}.",
                        "ML MODEL", ev, ["KB-06#reorder-items"], 2))
    else:
        out.append(_rec("INV-NONE", f"No action needed for {iid} under the current assumptions.", "ML MODEL", ev, ["KB-06#status-rules"], 4))
    return out
