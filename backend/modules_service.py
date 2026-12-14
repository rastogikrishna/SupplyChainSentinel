"""Inventory (M5) and supplier (Olist sellers) results: read the pipeline outputs and run what-if scenarios."""
from __future__ import annotations

import json
import math
from functools import lru_cache

import numpy as np
import pandas as pd

from common import OUTPUTS
import m5_forecast
import supplier_olist

M5_OUT = OUTPUTS / "m5"
SUP_OUT = OUTPUTS / "suppliers"

M5_HOWTO = ("Download the M5 files (calendar.csv, sell_prices.csv, sales_train_evaluation.csv) from Kaggle into "
            "data/raw/m5/, then run:  python python/m5_forecast.py  (see README.md).")
SUP_HOWTO = ("Download the Olist 'Brazilian E-Commerce Public Dataset' from Kaggle into data/raw/olist/, then run:  "
             "python python/supplier_olist.py  (see README.md).")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.to_json(orient="records"))


# ----------------------------------------------------------------- M5
@lru_cache(maxsize=1)
def m5_frames() -> dict | None:
    s = _read_json(M5_OUT / "summary.json")
    if not s or not s.get("available"):
        return None
    fc = pd.read_csv(M5_OUT / "item_forecasts.csv")
    hist = pd.read_csv(M5_OUT / "item_history.csv")
    risk = pd.read_csv(M5_OUT / "item_risk.csv")
    sd = pd.read_csv(M5_OUT / "residual_sd.csv").set_index("item_id")["residual_sd"]
    return dict(summary=s, forecasts=fc, history=hist, risk=risk, residual_sd=sd)


def m5_status() -> dict:
    f = m5_frames()
    if f is None:
        s = _read_json(M5_OUT / "summary.json") or {}
        installed, msg = m5_forecast.available()
        return dict(available=False, data_installed=installed,
                    reason=s.get("reason") or (msg if not installed else "M5 files found but not processed yet. Run python python/m5_forecast.py"),
                    how_to=M5_HOWTO)
    return dict(available=True)


def inventory_overview(dept: str | None = None, status: str | None = None) -> dict:
    f = m5_frames()
    if f is None:
        return dict(is_available=False, data_kind="REAL", **m5_status())
    s, risk = f["summary"], f["risk"].copy()
    if dept:
        risk = risk[risk["dept_id"] == dept]
    if status:
        risk = risk[risk["status"] == status]
    order = {"Critical": 0, "Reorder": 1, "OK": 2}
    risk = risk.assign(_o=risk["status"].map(order)).sort_values(["_o", "shortage_probability"], ascending=[True, False]).drop(columns="_o")
    all_risk = f["risk"]
    kpis = dict(items=int(len(all_risk)), critical=int((all_risk["status"] == "Critical").sum()),
                reorder=int((all_risk["status"] == "Reorder").sum()), ok=int((all_risk["status"] == "OK").sum()),
                avg_days_of_cover=round(float(all_risk["days_of_cover"].mean()), 1),
                mean_shortage_probability=round(float(all_risk["shortage_probability"].mean()), 4),
                suggested_units=int(all_risk["suggested_order_qty"].sum()))
    by_dept = (all_risk.groupby("dept_id").agg(items=("item_id", "size"), critical=("status", lambda x: int((x == "Critical").sum())),
                                               reorder=("status", lambda x: int((x == "Reorder").sum())),
                                               ok=("status", lambda x: int((x == "OK").sum())))
               .reset_index())
    return dict(is_available=True, data_kind="REAL", label="REAL DATA - M5 Walmart sales (stock levels ASSUMED)",
                summary={k: s[k] for k in ("data", "horizon_days", "folds", "mean_scores", "chosen_forecast", "evaluation",
                                           "assumptions", "last_window", "warning_quality", "sensitivity", "limitations")},
                kpis=kpis, items=_records(risk), by_dept=_records(by_dept),
                options=dict(depts=sorted(all_risk["dept_id"].unique().tolist()), statuses=["Critical", "Reorder", "OK"]))


def inventory_item(item_id: str) -> dict | None:
    f = m5_frames()
    if f is None:
        return None
    r = f["risk"][f["risk"]["item_id"] == item_id]
    if r.empty:
        return None
    fc = f["forecasts"][f["forecasts"]["item_id"] == item_id].sort_values("day")
    hist = f["history"][f["history"]["item_id"] == item_id].sort_values("day")
    return dict(item=_records(r)[0], forecast=_records(fc), history=_records(hist),
                assumptions=f["summary"]["assumptions"])


def inventory_whatif(stock_cover_days: float, lead_time_days: int, service_level: float, demand_change_pct: float,
                     review_period_days: int = 7, dept: str | None = None) -> dict:
    f = m5_frames()
    if f is None:
        return dict(is_available=False, **m5_status())
    a = dict(f["summary"]["assumptions"], stock_cover_days=stock_cover_days, lead_time_days=int(lead_time_days),
             service_level=service_level, review_period_days=int(review_period_days))
    fc = f["forecasts"].copy()
    fc["date"] = pd.to_datetime(fc["date"])
    hist = f["history"].copy()
    if dept:
        fc = fc[fc["dept_id"] == dept]
        hist = hist[hist["item_id"].isin(fc["item_id"].unique())]
    base = f["risk"] if not dept else f["risk"][f["risk"]["dept_id"] == dept]
    new = m5_forecast.shortage_table(fc, hist, f["residual_sd"], a, demand_change_pct=demand_change_pct)
    before = base["status"].value_counts().reindex(["Critical", "Reorder", "OK"], fill_value=0).to_dict()
    after = new["status"].value_counts().reindex(["Critical", "Reorder", "OK"], fill_value=0).to_dict()
    rank = {"OK": 0, "Reorder": 1, "Critical": 2}
    merged = base[["item_id", "status", "days_of_cover", "shortage_probability"]].merge(
        new[["item_id", "status", "days_of_cover", "shortage_probability", "suggested_order_qty", "assumed_on_hand", "forecast_daily"]],
        on="item_id", suffixes=("_before", "_after"))
    changed = merged[merged["status_before"] != merged["status_after"]].copy()
    changed["worse"] = changed["status_after"].map(rank) > changed["status_before"].map(rank)
    changed = changed.sort_values(["worse", "shortage_probability_after"], ascending=[False, False])
    worse_n = int(changed["worse"].sum())
    advice = [dict(text=(f"{worse_n} item(s) move to a worse status under this scenario. Check their real stock counts first, "
                         "then bring their replenishment orders forward." if worse_n else
                         "No item gets worse under this scenario."), source="RULE", doc="KB-06")]
    return dict(is_available=True, data_kind="REAL", assumptions=a, demand_change_pct=demand_change_pct,
                before=before, after=after, suggested_units_before=int(base["suggested_order_qty"].sum()),
                suggested_units_after=int(new["suggested_order_qty"].sum()),
                mean_shortage_probability_after=round(float(new["shortage_probability"].mean()), 4),
                changed=_records(changed.head(20)), changed_total=int(len(changed)), advice=advice,
                note="Shortage risk under YOUR stock assumptions, using the M5 demand forecast. M5 has no real stock data.")


# ----------------------------------------------------------------- Olist sellers
@lru_cache(maxsize=1)
def supplier_frames() -> dict | None:
    s = _read_json(SUP_OUT / "summary.json")
    if not s or not s.get("available"):
        return None
    v = pd.read_csv(SUP_OUT / "vendor_scores.csv")
    lines = pd.read_csv(SUP_OUT / "line_scores_test.csv") if (SUP_OUT / "line_scores_test.csv").exists() else pd.DataFrame()
    return dict(summary=s, vendors=v, lines=lines)


def supplier_status() -> dict:
    f = supplier_frames()
    if f is None:
        s = _read_json(SUP_OUT / "summary.json") or {}
        installed, msg = supplier_olist.available()
        return dict(available=False, data_installed=installed,
                    reason=s.get("reason") or (msg if not installed else "Olist files found but not processed yet. Run python python/supplier_olist.py"),
                    how_to=SUP_HOWTO)
    return dict(available=True)


def suppliers_overview() -> dict:
    f = supplier_frames()
    if f is None:
        return dict(is_available=False, data_kind="REAL", **supplier_status())
    s = f["summary"]
    return dict(is_available=True, data_kind="REAL", label="REAL DATA - Olist marketplace sellers (2016-2018)", dataset=s.get("dataset"),
                kpis=s["kpis"], data=s["data"], definition=s["definition"], score_formula=s["score_formula"],
                weight_sensitivity=s["weight_sensitivity"], delay_model=s["delay_model"], patterns=s["patterns"],
                limitations=s["limitations"], vendors=_records(f["vendors"]))


def supplier_detail(vendor: str) -> dict | None:
    f = supplier_frames()
    if f is None:
        return None
    vv = f["vendors"]
    v = vv[(vv["vendor"].str.lower() == vendor.lower()) | (vv["seller_id"].astype(str).str.startswith(vendor.lower().replace("seller ", "")[:8]))]
    if v.empty:
        return None
    lines = f["lines"]
    name = v.iloc[0]["vendor"]
    recent = lines[lines["vendor"] == name].sort_values("late_probability", ascending=False).head(15) \
        if len(lines) else pd.DataFrame()
    return dict(vendor=_records(v)[0], test_period_lines=_records(recent), score_formula=f["summary"]["score_formula"]["text"])


def find_vendors_in_text(text: str) -> list[str]:
    """Sellers are anonymised: find them by the 8-character id shown on the dashboard (e.g. 'Seller 3442f8d4')."""
    f = supplier_frames()
    if f is None:
        return []
    import re
    ids = set(re.findall(r"\b([0-9a-f]{8})\b", text.lower()))
    if not ids:
        return []
    hits = f["vendors"][f["vendors"]["seller_id"].astype(str).str[:8].isin(ids)]["vendor"].tolist()
    return hits[:3]


def reset_cache() -> None:
    m5_frames.cache_clear()
    supplier_frames.cache_clear()


__all__ = ["inventory_overview", "inventory_item", "inventory_whatif", "suppliers_overview", "supplier_detail",
           "m5_status", "supplier_status", "find_vendors_in_text", "reset_cache", "np", "math"]
