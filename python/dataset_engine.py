"""
SupplyChain Sentinel — Dynamic Dataset Engine
=============================================
Manages standalone and uploaded supply-chain datasets:
- Validation (schema, data types, missing values, anomalies)
- Automatic column alias mapping
- Dynamic analytical calculations for all 5 dashboard modules
- Graceful degradation when certain column groups are absent
- Transparent business analytics (Descriptive, Diagnostic, Predictive, Prescriptive)
- On-the-fly ML model evaluation on valid uploaded data
"""

import json
import math
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, precision_recall_curve, precision_score, recall_score, roc_auc_score, roc_curve)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
UPLOAD_DIR = Path(os.getenv("SCS_UPLOADS", ROOT / "data" / "uploads"))
METADATA_FILE = UPLOAD_DIR / "datasets_manifest.json"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Aliases dictionary for flexible user CSV mapping
COLUMN_ALIASES = {
    # Shipments
    "order_id": ["order_id", "order id", "order_number", "ord_id", "id", "order"],
    "order_date": ["order_date", "order date", "date", "order_timestamp", "order_time"],
    "shipping_mode": ["shipping_mode", "shipping mode", "ship_mode", "delivery_mode", "mode"],
    "scheduled_days": ["scheduled_days", "days for shipment (scheduled)", "promised_days", "sched_days", "scheduled_shipping_days"],
    "actual_days": ["actual_days", "days for shipping (real)", "real_days", "delivery_days", "actual_shipping_days"],
    "is_late": ["is_late", "late_delivery_risk", "late", "is_delayed", "delay_flag"],
    "delivery_status": ["delivery_status", "delivery status", "status", "shipment_status"],
    "market": ["market", "sales_market", "region_market", "destination_market"],
    "order_region": ["order_region", "order region", "region", "destination_region"],
    "order_country": ["order_country", "order country", "country", "destination_country"],
    "customer_segment": ["customer_segment", "customer segment", "segment"],
    "payment_type": ["payment_type", "type", "payment_method", "payment"],
    "total_quantity": ["total_quantity", "quantity", "order item quantity", "units", "qty", "order_qty"],
    "order_sales": ["order_sales", "sales", "revenue", "order_value", "amount", "order_amount"],
    "discount_rate": ["discount_rate", "avg_discount_rate", "order item discount rate", "discount"],
    
    # Suppliers
    "supplier": ["supplier", "supplier_name", "vendor", "vendor_name", "supplier_id"],
    "po_id": ["po_id", "purchase_order", "po_number", "po"],
    "supplier_promised_days": ["supplier_promised_days", "promised_lead_days", "promised_lead_time", "contract_lead_time"],
    "supplier_actual_lead_days": ["supplier_actual_lead_days", "actual_lead_days", "lead_time_days", "lead_days", "lead_time"],
    "supplier_delay_days": ["supplier_delay_days", "days_late", "delay_days", "lead_delay"],
    "supplier_qty_ordered": ["supplier_qty_ordered", "qty_ordered", "quantity_ordered", "ordered_quantity", "po_quantity_ordered"],
    "supplier_qty_received": ["supplier_qty_received", "qty_received", "quantity_received", "received_quantity", "po_quantity_received"],
    
    # Inventory
    "sku_id": ["sku_id", "product_id", "sku", "item_id", "product_code"],
    "product_name": ["product_name", "product", "item_name", "description", "product_title"],
    "category": ["category", "product_category", "item_category"],
    "warehouse": ["warehouse", "warehouse_name", "facility", "storage_location"],
    "stock_on_hand": ["stock_on_hand", "stock", "current_stock", "inventory_level", "stock_level", "on_hand"],
    "avg_daily_demand": ["avg_daily_demand", "daily_demand", "demand_rate", "daily_sales", "demand"],
    "safety_days": ["safety_days", "safety_stock_days", "buffer_days"],
    "unit_cost": ["unit_cost", "cost", "cost_per_unit", "unit_price", "price"]
}


def normalize_col_name(c: str) -> str:
    """Normalize string for fuzzy matching (lowercase, alphanumeric only)."""
    return re.sub(r"[^a-z0-9]", "", c.lower().strip())


def map_columns(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, str], List[str]]:
    """Maps arbitrary user CSV columns to standard schema names."""
    detected = {}
    used_orig = set()
    norm_to_orig = {normalize_col_name(c): c for c in df.columns}
    
    for std_name, aliases in COLUMN_ALIASES.items():
        matched = False
        for alias in aliases:
            norm_alias = normalize_col_name(alias)
            if norm_alias in norm_to_orig:
                orig_col = norm_to_orig[norm_alias]
                if orig_col not in used_orig:
                    detected[std_name] = orig_col
                    used_orig.add(orig_col)
                    matched = True
                    break
        if matched:
            continue

    unmapped = [c for c in df.columns if c not in used_orig]
    
    # Rename DataFrame to standardized column names
    rename_dict = {orig: std for std, orig in detected.items()}
    standardized_df = df.rename(columns=rename_dict).copy()
    
    # Derive missing dependent fields if possible
    if "is_late" not in standardized_df.columns and "actual_days" in standardized_df.columns and "scheduled_days" in standardized_df.columns:
        standardized_df["is_late"] = (standardized_df["actual_days"] > standardized_df["scheduled_days"]).astype(int)
        detected["is_late"] = "(derived: actual_days > scheduled_days)"
        
    if "delivery_status" not in standardized_df.columns and "is_late" in standardized_df.columns:
        standardized_df["delivery_status"] = np.where(
            standardized_df["is_late"] == 1, "Late delivery", "Shipping on time"
        )
        detected["delivery_status"] = "(derived from is_late)"

    return standardized_df, detected, unmapped


def validate_dataset(df: pd.DataFrame, filename: str) -> Dict[str, Any]:
    """Inspects dataset and generates a thorough validation and capability report."""
    std_df, detected, unmapped = map_columns(df)
    
    total_rows = len(df)
    total_cols = len(df.columns)
    
    errors = []
    warnings = []
    
    if total_rows == 0:
        raise ValueError("The uploaded CSV is empty (0 rows). Please upload a CSV containing data rows.")

    if not detected:
        raise ValueError("No recognizable supply chain columns found. Please upload a file containing shipment, supplier, or inventory columns.")
        
    # Check data cleanliness
    null_counts = std_df.isnull().sum()
    high_null_cols = null_counts[null_counts > (0.4 * total_rows)].index.tolist()
    if high_null_cols:
        warnings.append(f"Columns with >40% missing values: {', '.join(high_null_cols)}.")
        
    # Check numerical sanity
    if "actual_days" in std_df.columns:
        neg_days = (std_df["actual_days"] < 0).sum()
        if neg_days > 0:
            warnings.append(f"Found {neg_days} rows with negative shipping days.")
            std_df["actual_days"] = std_df["actual_days"].clip(lower=0)
            
    if "stock_on_hand" in std_df.columns:
        neg_stock = (std_df["stock_on_hand"] < 0).sum()
        if neg_stock > 0:
            warnings.append(f"Found {neg_stock} rows with negative stock levels.")
            std_df["stock_on_hand"] = std_df["stock_on_hand"].clip(lower=0)

    # Capability assessment
    has_shipments = any(k in detected for k in ["order_id", "shipping_mode", "actual_days", "scheduled_days", "is_late"])
    has_suppliers = "supplier" in detected
    has_inventory = any(k in detected for k in ["sku_id", "product_name"]) and ("stock_on_hand" in detected and "avg_daily_demand" in detected)
    
    has_ml = False
    ml_reason = "Requires 'is_late' target column and at least 50 rows."
    if "is_late" in std_df.columns and total_rows >= 50:
        unique_targets = std_df["is_late"].dropna().unique()
        if len(unique_targets) >= 2:
            has_ml = True
            ml_reason = f"Ready for training ({total_rows:,} rows, binary late target present)."
        else:
            ml_reason = "Target column has only one unique class."
            
    capabilities = {
        "overview": bool(has_shipments or has_inventory or has_suppliers),
        "logistics": bool(has_shipments and "shipping_mode" in std_df.columns),
        "suppliers": bool(has_suppliers),
        "inventory": bool(has_inventory),
        "alerts_whatif": bool(has_inventory or has_suppliers or has_shipments),
        "ml_predictive": has_ml,
        "ml_reason": ml_reason
    }
    
    missing_capabilities = []
    if not capabilities["logistics"]:
        missing_capabilities.append("Logistics: Missing shipping_mode or delivery days columns.")
    if not capabilities["suppliers"]:
        missing_capabilities.append("Suppliers: Missing supplier column.")
    if not capabilities["inventory"]:
        missing_capabilities.append("Inventory: Missing SKU/Product, stock_on_hand, or avg_daily_demand columns.")
        
    return {
        "valid": True,
        "filename": filename,
        "total_rows": total_rows,
        "total_cols": total_cols,
        "errors": errors,
        "warnings": warnings,
        "detected_columns": detected,
        "unmapped_columns": unmapped,
        "capabilities": capabilities,
        "missing_capabilities": missing_capabilities,
        "preview_columns": list(df.columns[:12]),
        "preview_rows": df.head(8).to_dict(orient="records")
    }


class DatasetEngine:
    """Analytical query engine for dynamic supply chain datasets."""

    @classmethod
    def _upload_dir(cls) -> Path:
        d = Path(os.getenv("SCS_UPLOADS")) if os.getenv("SCS_UPLOADS") else UPLOAD_DIR
        d.mkdir(parents=True, exist_ok=True)
        return d

    @classmethod
    def _manifest_file(cls) -> Path:
        return cls._upload_dir() / "datasets_manifest.json"

    @classmethod
    def get_manifest(cls) -> Dict[str, Any]:
        """Returns catalog of all registered datasets."""
        manifest = {
            "default": {
                "id": "default",
                "name": "Built-in datasets: DataCo + M5 Walmart + Olist sellers",
                "kind": "REAL",
                "label": "REAL DATA - three separate public datasets",
                "rows": 10000,
                "unit": "orders",
                "description": "Built-in public datasets: DataCo shipment orders (CC BY 4.0), M5 Walmart demand, and Olist sellers (CC BY-NC-SA 4.0).",
                "source": "DataCo (Mendeley, CC BY 4.0) | M5 (Kaggle) | Olist (Kaggle, CC BY-NC-SA 4.0)",
                "licence": "See data/PROVENANCE.md",
                "is_active": True,
                "is_builtin": True
            }
        }
        
        # Load user uploads manifest
        meta_file = cls._manifest_file()
        if meta_file.exists():
            try:
                uploaded = json.loads(meta_file.read_text(encoding="utf-8"))
                for k, v in uploaded.items():
                    manifest[k] = v
            except Exception:
                pass
                
        return manifest

    @classmethod
    def save_upload(cls, file_content: bytes, filename: str) -> Dict[str, Any]:
        """Saves an uploaded CSV and updates the manifest."""
        up_dir = cls._upload_dir()
        meta_file = cls._manifest_file()
        dataset_id = re.sub(r"[^a-zA-Z0-9_]", "_", Path(filename).stem.lower())
        file_path = up_dir / f"{dataset_id}.csv"
        file_path.write_bytes(file_content)
        for suffix in ("_model.json", "_cards.json", "_pipeline.joblib"):
            cache_p = up_dir / f"{dataset_id}{suffix}"
            if cache_p.exists():
                cache_p.unlink(missing_ok=True)
        
        try:
            df = pd.read_csv(file_path, encoding="latin1")
            report = validate_dataset(df, filename)
        except Exception:
            if file_path.exists():
                try:
                    file_path.unlink()
                except Exception:
                    pass
            raise
        
        manifest = {}
        if meta_file.exists():
            try:
                manifest = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                pass
                
        manifest[dataset_id] = {
            "id": dataset_id,
            "name": filename,
            "kind": "USER_UPLOAD",
            "label": f"YOUR UPLOAD • {filename}",
            "rows": len(df),
            "unit": "records",
            "description": f"Uploaded CSV ({len(df):,} rows, {len(df.columns)} columns)",
            "source": f"Uploaded file: {filename}",
            "upload_time": datetime.now().isoformat(),
            "capabilities": report["capabilities"],
            "is_builtin": False
        }
        meta_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return {"dataset_id": dataset_id, "report": report}

    @classmethod
    def delete_upload(cls, dataset_id: str) -> None:
        """Deletes an uploaded CSV, its cached model/cards, and its manifest entry."""
        if dataset_id in ("default", "builtin"):
            raise ValueError("Built-in datasets cannot be deleted.")
        up_dir = cls._upload_dir()
        meta_file = cls._manifest_file()
        manifest = {}
        if meta_file.exists():
            try:
                manifest = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                manifest = {}
        csv_path = up_dir / f"{dataset_id}.csv"
        if dataset_id not in manifest and not csv_path.exists():
            raise FileNotFoundError(f"Uploaded dataset '{dataset_id}' not found.")
        for suffix in (".csv", "_model.json", "_cards.json", "_pipeline.joblib"):
            p = up_dir / f"{dataset_id}{suffix}"
            if p.exists():
                p.unlink(missing_ok=True)
        if dataset_id in manifest:
            manifest.pop(dataset_id, None)
            meta_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    @classmethod
    def load_dataframe(cls, dataset_id: str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """Loads and standardizes a dataset by ID."""
        path = cls._upload_dir() / f"{dataset_id}.csv"
            
        if not path.exists():
            raise FileNotFoundError(f"Dataset file {path} not found.")
            
        raw_df = pd.read_csv(path, encoding="latin1")
        std_df, detected, unmapped = map_columns(raw_df)
        report = validate_dataset(raw_df, path.name)
        return std_df, report

    # ------------------------------------------------------------- Analytics --
    @classmethod
    def compute_overview(cls, df: pd.DataFrame, report: Dict[str, Any]) -> Dict[str, Any]:
        """Calculates dynamic Executive Overview with 4-tier Business Analytics."""
        caps = report["capabilities"]
        
        # 1. Shipments
        has_ship_cols = any(c in df.columns for c in ("order_id", "shipping_mode", "scheduled_days", "actual_days", "is_late"))
        if caps["logistics"] or has_ship_cols:
            total_orders = len(df)
            has_late = "is_late" in df.columns
            if has_late:
                late_series = pd.to_numeric(df["is_late"], errors="coerce").dropna()
                late_orders: Optional[int] = int((late_series == 1).sum())
                late_rate_pct: Optional[float] = round(100.0 * late_orders / max(len(late_series), 1), 1) if len(late_series) > 0 else None
            else:
                late_orders = None
                late_rate_pct = None
            sched = round(float(pd.to_numeric(df["scheduled_days"], errors="coerce").mean()), 2) if "scheduled_days" in df.columns else None
            actual = round(float(pd.to_numeric(df["actual_days"], errors="coerce").mean()), 2) if "actual_days" in df.columns else None
            if has_late and "actual_days" in df.columns and "scheduled_days" in df.columns:
                lmask = pd.to_numeric(df["is_late"], errors="coerce") == 1
                if lmask.any():
                    avg_over: Optional[float] = round(float((pd.to_numeric(df.loc[lmask, "actual_days"], errors="coerce") - pd.to_numeric(df.loc[lmask, "scheduled_days"], errors="coerce")).mean()), 2)
                else:
                    avg_over = None
            else:
                avg_over = None
            shipment_kpi: Dict[str, Any] = {
                "total_orders": total_orders,
                "late_orders": late_orders,
                "late_rate_pct": late_rate_pct,
                "avg_scheduled_days": sched,
                "avg_actual_days": actual,
                "avg_days_over_when_late": avg_over,
                "has_late_data": has_late,
                "note": None if has_late else "late/on-time column not available",
                "is_available": True
            }
        else:
            shipment_kpi = {
                "total_orders": len(df),
                "late_orders": None,
                "late_rate_pct": None,
                "avg_scheduled_days": None,
                "avg_actual_days": None,
                "avg_days_over_when_late": None,
                "has_late_data": False,
                "is_available": False,
                "missing_reason": "No shipment transit or late-delivery columns detected."
            }

        # 2. Inventory (reuse compute_inventory so no defaults or logic diverge)
        inv_res = cls.compute_inventory(df, report)
        if inv_res.get("is_available"):
            ik = inv_res["kpis"]
            inventory_kpi: Dict[str, Any] = {
                "total_skus": ik["total_skus"],
                "critical_skus": ik["critical_skus"],
                "reorder_skus": ik["reorder_skus"],
                "ok_skus": ik["ok_skus"],
                "avg_days_of_supply": ik["avg_days_of_supply"],
                "total_stock_value": ik["total_stock_value"],
                "has_lead_time": ik.get("has_lead_time", False),
                "is_available": True
            }
        else:
            inventory_kpi = {
                "total_skus": 0,
                "critical_skus": None,
                "reorder_skus": None,
                "ok_skus": None,
                "avg_days_of_supply": None,
                "total_stock_value": None,
                "has_lead_time": False,
                "is_available": False,
                "missing_reason": inv_res.get("missing_reason", "Inventory columns missing."),
                "needs_columns": inv_res.get("needs_columns", "sku_id (or product_name), stock_on_hand, avg_daily_demand"),
            }

        # 3. Suppliers
        if caps["suppliers"]:
            sup_perf = cls.compute_suppliers(df, report)["suppliers"]
            high_risk_sups = sum(1 for s in sup_perf if s["risk_level"] == "High")
            total_sups = len(sup_perf)
        else:
            sup_perf = []
            high_risk_sups = 0
            total_sups = 0

        # 4. Late by mode & month
        late_by_mode = []
        if caps["logistics"] and "shipping_mode" in df.columns:
            has_late = "is_late" in df.columns
            agg_mode: Dict[str, Tuple[str, str]] = {"orders": ("shipping_mode", "size")}
            if has_late:
                agg_mode["late_orders"] = ("is_late", "sum")
            if "scheduled_days" in df.columns:
                agg_mode["sched"] = ("scheduled_days", "max")
            if "actual_days" in df.columns:
                agg_mode["actual"] = ("actual_days", "mean")
            m_grp = df.groupby("shipping_mode").agg(**agg_mode).reset_index()
            for _, r in m_grp.iterrows():
                ord_n = int(r["orders"])
                late_n = int(r["late_orders"]) if "late_orders" in r.index and pd.notna(r["late_orders"]) else None
                late_by_mode.append({
                    "shipping_mode": str(r["shipping_mode"]),
                    "scheduled_days": int(r["sched"]) if "sched" in r.index and pd.notna(r["sched"]) else None,
                    "orders": ord_n,
                    "late_orders": late_n,
                    "late_rate_pct": round(100.0 * late_n / max(ord_n, 1), 1) if late_n is not None else None,
                    "avg_actual_days": round(float(r["actual"]), 2) if "actual" in r.index and pd.notna(r["actual"]) else None
                })
            late_by_mode.sort(key=lambda x: (x["scheduled_days"] is None, x["scheduled_days"] or 0))

        late_by_month = []
        if "order_date" in df.columns and "is_late" in df.columns:
            try:
                date_s = pd.to_datetime(df["order_date"], errors="coerce")
                m_series = date_s.dt.strftime("%Y-%m")
                mo_grp = df.assign(month=m_series).groupby("month").agg(
                    orders=("order_date", "size"),
                    late_orders=("is_late", "sum")
                ).dropna().reset_index()
                for _, r in mo_grp.iterrows():
                    late_by_month.append({
                        "month": str(r["month"]),
                        "orders": int(r["orders"]),
                        "late_rate_pct": round(100.0 * r["late_orders"] / max(int(r["orders"]), 1), 1)
                    })
                late_by_month.sort(key=lambda x: x["month"])
            except Exception:
                pass

        # 5. Operational Key Findings (Descriptive, Diagnostic, Predictive, Prescriptive)
        findings = []
        # Descriptive
        if shipment_kpi["is_available"]:
            if shipment_kpi["late_rate_pct"] is not None:
                findings.append({
                    "type": "Descriptive",
                    "label": "ANALYSIS",
                    "text": f"Observed {shipment_kpi['total_orders']:,} total orders with a {shipment_kpi['late_rate_pct']}% delivery delay rate."
                })
            else:
                findings.append({
                    "type": "Descriptive",
                    "label": "ANALYSIS",
                    "text": f"Observed {shipment_kpi['total_orders']:,} orders (late/on-time column not available)."
                })
        if inventory_kpi["is_available"]:
            findings.append({
                "type": "Descriptive",
                "label": "INVENTORY",
                "text": f"Tracking {inventory_kpi['total_skus']} catalog products with an average days of supply of {inventory_kpi['avg_days_of_supply']} days."
            })

        # Diagnostic
        scored_modes = [x for x in late_by_mode if x["late_rate_pct"] is not None]
        if scored_modes:
            worst_mode = max(scored_modes, key=lambda x: x["late_rate_pct"])
            best_mode = min(scored_modes, key=lambda x: x["late_rate_pct"])
            findings.append({
                "type": "Diagnostic",
                "label": "FREIGHT DIAGNOSIS",
                "text": f"{worst_mode['shipping_mode']} incurs the highest delay rate ({worst_mode['late_rate_pct']}%), compared to {best_mode['shipping_mode']} ({best_mode['late_rate_pct']}%)."
            })
        scored_sups = [s for s in sup_perf if s["risk_score"] is not None]
        if caps["suppliers"] and scored_sups:
            top_risk = max(scored_sups, key=lambda x: x["risk_score"])
            if top_risk["risk_score"] >= 60:
                late_txt = f", {top_risk['late_pct']}% late orders" if top_risk["late_pct"] is not None else ""
                findings.append({
                    "type": "Diagnostic",
                    "label": "SUPPLIER BOTTLENECK",
                    "text": f"Root-cause supplier delay concentrated in {top_risk['supplier']} (Risk Score {top_risk['risk_score']}/100{late_txt})."
                })

        # Predictive
        crit_cnt = inventory_kpi.get("critical_skus") or 0
        if inventory_kpi["is_available"] and crit_cnt > 0:
            findings.append({
                "type": "Predictive",
                "label": "STOCKOUT RISK",
                "text": f"Projected stockout within lead time for {crit_cnt} critical products unless emergency replenishment is issued."
            })
        elif shipment_kpi["is_available"] and shipment_kpi["late_rate_pct"] is not None:
            findings.append({
                "type": "Predictive",
                "label": "LOGISTICS PROJECTION",
                "text": "Late deliveries recorded in this file; train or view Risk scoring in Shipments / Model Lab for per-order probabilities."
            })

        # Prescriptive
        if inventory_kpi["is_available"] and crit_cnt > 0:
            findings.append({
                "type": "Prescriptive",
                "label": "RECOMMENDED ACTION",
                "text": f"Immediately review the {crit_cnt} critical SKUs and replenish before stock runs out."
            })
        elif caps["suppliers"] and high_risk_sups > 0:
            findings.append({
                "type": "Prescriptive",
                "label": "VENDOR STRATEGY",
                "text": f"Audit agreements for the {high_risk_sups} high-risk supplier(s) and confirm backup sourcing."
            })
        else:
            findings.append({
                "type": "Prescriptive",
                "label": "SUMMARY",
                "text": "Review the active modules for item, supplier, or shipment actions."
            })

        return {
            "shipments": shipment_kpi,
            "inventory": inventory_kpi,
            "high_risk_suppliers": high_risk_sups,
            "suppliers_total": total_sups,
            "late_by_mode": late_by_mode,
            "late_by_month": late_by_month,
            "findings": findings,
            "capabilities": caps,
            "missing_capabilities": report["missing_capabilities"]
        }

    @classmethod
    def compute_suppliers(cls, df: pd.DataFrame, report: Dict[str, Any]) -> Dict[str, Any]:
        """Calculates dynamic Supplier Analytics metrics."""
        caps = report["capabilities"]
        if not caps["suppliers"]:
            msg = "No 'supplier' column detected in the uploaded dataset."
            return {
                "suppliers": [],
                "is_available": False,
                "available": False,
                "reason": msg,
                "missing_reason": msg,
                "needs_columns": "supplier (or vendor_name), plus supplier_actual_lead_days & supplier_promised_lead_days (or is_late)",
                "score_formula": "Risk score = 100 x (0.5 x late share + 0.3 x missing quantity + 0.2 x average delay)"
            }

        rows = []
        for sup, g in df.groupby("supplier"):
            total_orders = len(g)

            # Late orders & delay days (only from real columns)
            late_orders: Optional[int] = None
            avg_days_late: Optional[float] = None
            if "supplier_delay_days" in g.columns:
                late_orders = int((pd.to_numeric(g["supplier_delay_days"], errors="coerce") > 0).sum())
                avg_days_late = round(float(pd.to_numeric(g["supplier_delay_days"], errors="coerce").clip(lower=0).mean()), 2)
            elif "supplier_actual_lead_days" in g.columns and "supplier_promised_days" in g.columns:
                diff = pd.to_numeric(g["supplier_actual_lead_days"], errors="coerce") - pd.to_numeric(g["supplier_promised_days"], errors="coerce")
                late_orders = int((diff > 0).sum())
                avg_days_late = round(float(diff.clip(lower=0).mean()), 2)
            elif "is_late" in g.columns:
                late_orders = int(pd.to_numeric(g["is_late"], errors="coerce").fillna(0).sum())

            late_pct = round(100.0 * late_orders / max(total_orders, 1), 1) if late_orders is not None else None
            on_time_pct = round(100.0 - late_pct, 1) if late_pct is not None else None

            # Lead days
            if "supplier_actual_lead_days" in g.columns:
                lead_s = pd.to_numeric(g["supplier_actual_lead_days"], errors="coerce").dropna()
                avg_lead: Optional[float] = round(float(lead_s.mean()), 2) if len(lead_s) > 0 else None
                std_lead: Optional[float] = round(float(lead_s.std(ddof=0)), 2) if len(lead_s) > 0 else None
            else:
                avg_lead = None
                std_lead = None

            promised_lead = (
                round(float(pd.to_numeric(g["supplier_promised_days"], errors="coerce").mean()), 1)
                if "supplier_promised_days" in g.columns
                else None
            )

            # Fill rate
            if "supplier_qty_received" in g.columns and "supplier_qty_ordered" in g.columns:
                total_rec = pd.to_numeric(g["supplier_qty_received"], errors="coerce").sum()
                total_ord = pd.to_numeric(g["supplier_qty_ordered"], errors="coerce").sum()
                fill_rate: Optional[float] = float(total_rec / max(total_ord, 1)) if total_ord > 0 else None
            else:
                fill_rate = None
            fill_pct = round(100.0 * fill_rate, 1) if fill_rate is not None else None

            # Risk score (0 to 100) using only the components present in this CSV
            late_part = min((late_pct / 100.0) / 0.40, 1.0) if late_pct is not None else None
            shortage_part = min((1.0 - fill_rate) / 0.20, 1.0) if fill_rate is not None else None
            delay_part = min(avg_days_late / 2.0, 1.0) if avg_days_late is not None else None

            comp_weights = [
                (0.5, late_part),
                (0.3, shortage_part),
                (0.2, delay_part),
            ]
            avail_comps = [(w, v) for w, v in comp_weights if v is not None]
            if avail_comps:
                w_sum = sum(w for w, _ in avail_comps)
                score: Optional[float] = round(100.0 * sum(w * v for w, v in avail_comps) / w_sum, 1)
                risk_level = "High" if score >= 60.0 else ("Medium" if score >= 35.0 else "Low")
            else:
                score = None
                risk_level = "Not available"

            if risk_level == "High":
                action_text = f"Review {sup} immediately. Activate backup supply agreements and renegotiate lead-time commitments."
            elif risk_level == "Medium":
                action_text = f"Monitor {sup} closely. Increase local buffer stock on components supplied by {sup}."
            elif risk_level == "Low":
                action_text = "Healthy supplier. Standard automated purchase order processing."
            else:
                action_text = "Delivery delay, lead time, or fill-rate columns are not in this file."

            rows.append({
                "supplier": str(sup),
                "total_orders": total_orders,
                "late_orders": late_orders,
                "late_pct": late_pct,
                "on_time_pct": on_time_pct,
                "avg_lead_days": avg_lead,
                "lead_days_std": std_lead,
                "avg_days_late": avg_days_late,
                "fill_rate_pct": fill_pct,
                "promised_lead_days": promised_lead,
                "critical_skus": 0,
                "late_part": round(late_part, 3) if late_part is not None else None,
                "shortage_part": round(shortage_part, 3) if shortage_part is not None else None,
                "delay_part": round(delay_part, 3) if delay_part is not None else None,
                "risk_score": score,
                "risk_level": risk_level,
                "action": {"text": action_text, "source": "RULE"}
            })

        rows.sort(key=lambda x: (x["risk_score"] is None, -(x["risk_score"] or 0)))
        return {
            "suppliers": rows,
            "is_available": True,
            "score_formula": "Risk score = 100 x weighted average of available components (50% late share, 30% missing quantity, 20% average delay). High >= 60, Medium 35-59.9, Low < 35."
        }

    @classmethod
    def compute_inventory(cls, df: pd.DataFrame, report: Dict[str, Any],
                          warehouse: Optional[str] = None, category: Optional[str] = None,
                          supplier: Optional[str] = None, status: Optional[str] = None) -> Dict[str, Any]:
        """Calculates dynamic Inventory Analytics with filtering."""
        caps = report["capabilities"]
        has_inv_cols = (
            ("sku_id" in df.columns or "product_name" in df.columns)
            and "stock_on_hand" in df.columns
            and "avg_daily_demand" in df.columns
        )
        if not caps["inventory"] or not has_inv_cols:
            msg = "Inventory status requires sku_id (or product_name), stock_on_hand, and avg_daily_demand columns."
            return {
                "items": [],
                "kpis": {
                    "total_skus": 0, "critical_skus": None, "reorder_skus": None, "ok_skus": None,
                    "avg_days_of_supply": None, "total_stock_value": None, "suggested_units": None,
                    "has_lead_time": False,
                },
                "by_supplier": [],
                "by_warehouse": [],
                "options": {"warehouses": [], "categories": [], "suppliers": [], "statuses": ["Critical", "Reorder", "OK"]},
                "is_available": False,
                "missing_reason": msg,
                "needs_columns": "sku_id (or product_name), stock_on_hand, avg_daily_demand",
                "rules": {}
            }

        # Deduplicate to SKU grain
        sku_col = "sku_id" if "sku_id" in df.columns else "product_name"
        grp_cols = [sku_col]
        has_cat = "category" in df.columns
        has_wh = "warehouse" in df.columns
        has_sup = "supplier" in df.columns
        has_lt = "supplier_actual_lead_days" in df.columns
        has_safety = "safety_days" in df.columns
        has_cost = "unit_cost" in df.columns

        for opt in ["product_name", "category", "warehouse", "supplier"]:
            if opt in df.columns and opt not in grp_cols:
                grp_cols.append(opt)

        agg_dict: Dict[str, Tuple[str, str]] = {}
        for col in ("stock_on_hand", "avg_daily_demand", "safety_days", "unit_cost"):
            if col in df.columns:
                agg_dict[col] = (col, "first")
        if has_lt:
            agg_dict["lead_time_days"] = ("supplier_actual_lead_days", "mean")

        if agg_dict:
            sku_df = df.groupby(grp_cols, dropna=False).agg(**agg_dict).reset_index()
        else:
            sku_df = df[grp_cols].drop_duplicates(subset=[sku_col]).reset_index(drop=True)

        sku_df["stock_on_hand"] = pd.to_numeric(sku_df["stock_on_hand"], errors="coerce")
        sku_df["avg_daily_demand"] = pd.to_numeric(sku_df["avg_daily_demand"], errors="coerce")
        if has_lt:
            sku_df["lead_time_days"] = pd.to_numeric(sku_df["lead_time_days"], errors="coerce").round(1)
        if has_safety:
            sku_df["safety_days"] = pd.to_numeric(sku_df["safety_days"], errors="coerce")
        if has_cost:
            sku_df["unit_cost"] = pd.to_numeric(sku_df["unit_cost"], errors="coerce")

        sku_df["product_name"] = sku_df["product_name"] if "product_name" in sku_df.columns else sku_df[sku_col]
        sku_df["sku_id"] = sku_df[sku_col]

        # Days of supply (needs only stock_on_hand and avg_daily_demand)
        valid_dem = sku_df["avg_daily_demand"] > 0
        sku_df["days_of_supply"] = np.where(
            valid_dem & sku_df["stock_on_hand"].notna(),
            (sku_df["stock_on_hand"] / sku_df["avg_daily_demand"]).round(1),
            np.nan,
        )

        # Lead-time status & reorder calculation ONLY when lead_time_days is present
        if has_lt:
            safety_vec = sku_df["safety_days"].fillna(0) if has_safety else 0
            sku_df["reorder_point"] = np.ceil(sku_df["avg_daily_demand"] * (sku_df["lead_time_days"] + safety_vec))
            sku_df["stock_status"] = np.where(
                sku_df["days_of_supply"].isna() | sku_df["lead_time_days"].isna(),
                "Not available",
                np.where(
                    sku_df["days_of_supply"] < sku_df["lead_time_days"],
                    "Critical",
                    np.where(sku_df["stock_on_hand"] <= sku_df["reorder_point"], "Reorder", "OK"),
                ),
            )
            sku_df["suggested_order_qty"] = np.where(
                sku_df["stock_status"].isin(["Critical", "Reorder"]),
                np.maximum(np.ceil(sku_df["avg_daily_demand"] * (sku_df["lead_time_days"] + safety_vec + 14) - sku_df["stock_on_hand"]), 0),
                0,
            )
        else:
            sku_df["lead_time_days"] = np.nan
            sku_df["reorder_point"] = np.nan
            sku_df["stock_status"] = "Not available"
            sku_df["suggested_order_qty"] = np.nan

        if has_cost:
            sku_df["stock_value"] = (sku_df["stock_on_hand"] * sku_df["unit_cost"]).round(2)
        else:
            sku_df["stock_value"] = np.nan

        # Apply filters
        filtered = sku_df.copy()
        if warehouse and warehouse != "All" and has_wh:
            filtered = filtered[filtered["warehouse"] == warehouse]
        if category and category != "All" and has_cat:
            filtered = filtered[filtered["category"] == category]
        if supplier and supplier != "All" and has_sup:
            filtered = filtered[filtered["supplier"] == supplier]
        if status and status != "All":
            filtered = filtered[filtered["stock_status"] == status]

        # KPIs
        crit_n: Optional[int] = int((filtered["stock_status"] == "Critical").sum()) if has_lt else None
        reorder_n: Optional[int] = int((filtered["stock_status"] == "Reorder").sum()) if has_lt else None
        ok_n: Optional[int] = int((filtered["stock_status"] == "OK").sum()) if has_lt else None
        tot_val: Optional[float] = round(float(filtered["stock_value"].dropna().sum()), 2) if has_cost and len(filtered) > 0 else None
        sug_units: Optional[int] = int(filtered["suggested_order_qty"].dropna().sum()) if has_lt and len(filtered) > 0 else None
        dos_valid = filtered["days_of_supply"].dropna()
        avg_dos: Optional[float] = round(float(dos_valid.mean()), 1) if len(dos_valid) > 0 else None

        # Breakdowns (only when the grouping column is present)
        by_sup = []
        if has_sup and has_lt:
            for s_name, sg in filtered.groupby("supplier"):
                by_sup.append({
                    "supplier": str(s_name),
                    "critical": int((sg["stock_status"] == "Critical").sum()),
                    "reorder": int((sg["stock_status"] == "Reorder").sum()),
                    "ok": int((sg["stock_status"] == "OK").sum()),
                    "lead_time_days": round(float(sg["lead_time_days"].mean()), 1) if sg["lead_time_days"].notna().any() else None
                })

        by_wh = []
        if has_wh and has_lt:
            for w_name, wg in filtered.groupby("warehouse"):
                by_wh.append({
                    "warehouse": str(w_name),
                    "critical": int((wg["stock_status"] == "Critical").sum()),
                    "reorder": int((wg["stock_status"] == "Reorder").sum()),
                    "ok": int((wg["stock_status"] == "OK").sum())
                })

        sorted_df = filtered.sort_values(by=["days_of_supply"], ascending=[True], na_position="last")
        items = []
        for _, row in sorted_df.iterrows():
            items.append({
                "sku_id": str(row["sku_id"]),
                "product_name": str(row["product_name"]),
                "category": str(row["category"]) if has_cat and pd.notna(row.get("category")) else None,
                "warehouse": str(row["warehouse"]) if has_wh and pd.notna(row.get("warehouse")) else None,
                "supplier": str(row["supplier"]) if has_sup and pd.notna(row.get("supplier")) else None,
                "stock_on_hand": float(row["stock_on_hand"]) if pd.notna(row["stock_on_hand"]) else None,
                "avg_daily_demand": float(row["avg_daily_demand"]) if pd.notna(row["avg_daily_demand"]) else None,
                "days_of_supply": float(row["days_of_supply"]) if pd.notna(row["days_of_supply"]) else None,
                "lead_time_days": float(row["lead_time_days"]) if has_lt and pd.notna(row["lead_time_days"]) else None,
                "safety_days": float(row["safety_days"]) if has_safety and pd.notna(row.get("safety_days")) else None,
                "reorder_point": float(row["reorder_point"]) if has_lt and pd.notna(row["reorder_point"]) else None,
                "stock_status": str(row["stock_status"]),
                "suggested_order_qty": float(row["suggested_order_qty"]) if has_lt and pd.notna(row["suggested_order_qty"]) else None,
                "stock_value": float(row["stock_value"]) if has_cost and pd.notna(row["stock_value"]) else None,
            })

        options = {
            "warehouses": sorted(sku_df["warehouse"].dropna().astype(str).unique().tolist()) if has_wh else [],
            "categories": sorted(sku_df["category"].dropna().astype(str).unique().tolist()) if has_cat else [],
            "suppliers": sorted(sku_df["supplier"].dropna().astype(str).unique().tolist()) if has_sup else [],
            "statuses": ["Critical", "Reorder", "OK"] if has_lt else []
        }

        note = None if has_lt else "Supplier lead time is not in this file, so days of cover is shown without Critical/Reorder classification."
        return {
            "kpis": {
                "total_skus": len(filtered),
                "critical_skus": crit_n,
                "reorder_skus": reorder_n,
                "ok_skus": ok_n,
                "avg_days_of_supply": avg_dos,
                "total_stock_value": tot_val,
                "suggested_units": sug_units,
                "has_lead_time": has_lt,
            },
            "items": items,
            "by_supplier": by_sup,
            "by_warehouse": by_wh,
            "options": options,
            "is_available": True,
            "note": note,
            "rules": {
                "days_of_supply": "Stock on hand / average daily demand",
                "critical": "Days of supply is less than supplier lead time (requires supplier_actual_lead_days)",
                "reorder": "Stock is at or below daily demand x (lead time + safety days)",
                "suggested_order": "Daily demand x (lead time + safety days + 14 days) - stock on hand"
            }
        }

    @classmethod
    def compute_logistics(cls, df: pd.DataFrame, report: Dict[str, Any],
                          market: Optional[str] = None, shipping_mode: Optional[str] = None,
                          year: Optional[int] = None) -> Dict[str, Any]:
        """Calculates dynamic Logistics Analytics with filtering."""
        caps = report["capabilities"]
        has_ship_cols = any(c in df.columns for c in ("order_id", "shipping_mode", "scheduled_days", "actual_days", "is_late"))
        if not caps["logistics"] and not has_ship_cols:
            return {
                "kpis": {
                    "total_orders": 0, "late_orders": None, "late_rate_pct": None,
                    "avg_scheduled_days": None, "avg_actual_days": None, "avg_days_over_when_late": None,
                },
                "by_mode": [],
                "by_market": [],
                "by_month": [],
                "by_region": [],
                "days_over": [],
                "options": {"markets": [], "shipping_modes": [], "years": []},
                "is_available": False,
                "missing_reason": "No shipping mode or delivery delay records detected.",
                "needs_columns": "order_id, shipping_mode, scheduled_days, actual_days (or is_late)",
            }

        filtered = df.copy()
        if "order_date" in filtered.columns:
            filtered["_dt"] = pd.to_datetime(filtered["order_date"], errors="coerce")
            filtered["_year"] = filtered["_dt"].dt.year

        if market and market != "All" and "market" in filtered.columns:
            filtered = filtered[filtered["market"] == market]
        if shipping_mode and shipping_mode != "All" and "shipping_mode" in filtered.columns:
            filtered = filtered[filtered["shipping_mode"] == shipping_mode]
        if year and year != "All" and "_year" in filtered.columns:
            filtered = filtered[filtered["_year"] == int(year)]

        tot = len(filtered)
        has_late = "is_late" in filtered.columns
        if has_late:
            late_s = pd.to_numeric(filtered["is_late"], errors="coerce").dropna()
            late: Optional[int] = int((late_s == 1).sum())
            rate: Optional[float] = round(100.0 * late / max(len(late_s), 1), 1) if len(late_s) > 0 else None
        else:
            late = None
            rate = None
        sched = round(float(pd.to_numeric(filtered["scheduled_days"], errors="coerce").mean()), 2) if "scheduled_days" in filtered.columns and tot > 0 else None
        actual = round(float(pd.to_numeric(filtered["actual_days"], errors="coerce").mean()), 2) if "actual_days" in filtered.columns and tot > 0 else None

        if has_late and "actual_days" in filtered.columns and "scheduled_days" in filtered.columns:
            l_mask = pd.to_numeric(filtered["is_late"], errors="coerce") == 1
            if l_mask.any():
                avg_over: Optional[float] = round(float((pd.to_numeric(filtered.loc[l_mask, "actual_days"], errors="coerce") - pd.to_numeric(filtered.loc[l_mask, "scheduled_days"], errors="coerce")).mean()), 2)
            else:
                avg_over = None
        else:
            avg_over = None

        kpis = {
            "total_orders": tot,
            "late_orders": late,
            "late_rate_pct": rate,
            "avg_scheduled_days": sched,
            "avg_actual_days": actual,
            "avg_days_over_when_late": avg_over,
            "has_late_data": has_late,
            "note": None if has_late else "late/on-time column not available",
        }

        # by_mode (still show order counts if shipping_mode exists without is_late)
        by_mode = []
        if "shipping_mode" in filtered.columns:
            for m_name, mg in filtered.groupby("shipping_mode"):
                m_tot = len(mg)
                m_late = int(pd.to_numeric(mg["is_late"], errors="coerce").fillna(0).sum()) if has_late else None
                by_mode.append({
                    "shipping_mode": str(m_name),
                    "scheduled_days": int(pd.to_numeric(mg["scheduled_days"], errors="coerce").max()) if "scheduled_days" in mg.columns else None,
                    "orders": m_tot,
                    "late_orders": m_late,
                    "late_rate_pct": round(100.0 * m_late / max(m_tot, 1), 1) if m_late is not None else None,
                    "avg_actual_days": round(float(pd.to_numeric(mg["actual_days"], errors="coerce").mean()), 2) if "actual_days" in mg.columns else None
                })

        # by_market
        by_market = []
        if "market" in filtered.columns and has_late:
            for mkt, mg in filtered.groupby("market"):
                m_tot = len(mg)
                m_late = int(pd.to_numeric(mg["is_late"], errors="coerce").fillna(0).sum())
                by_market.append({
                    "market": str(mkt),
                    "orders": m_tot,
                    "late_rate_pct": round(100.0 * m_late / max(m_tot, 1), 1)
                })

        # by_month
        by_month = []
        if "_dt" in filtered.columns and has_late:
            filtered["_month"] = filtered["_dt"].dt.strftime("%Y-%m")
            for mo, mg in filtered.groupby("_month"):
                if pd.notna(mo):
                    m_tot = len(mg)
                    m_late = int(pd.to_numeric(mg["is_late"], errors="coerce").fillna(0).sum())
                    by_month.append({
                        "month": str(mo),
                        "orders": m_tot,
                        "late_rate_pct": round(100.0 * m_late / max(m_tot, 1), 1)
                    })

        # by_region
        by_region = []
        if "order_region" in filtered.columns and has_late:
            for reg, rg in filtered.groupby("order_region"):
                r_tot = len(rg)
                r_late = int(pd.to_numeric(rg["is_late"], errors="coerce").fillna(0).sum())
                by_region.append({
                    "order_region": str(reg),
                    "orders": r_tot,
                    "late_rate_pct": round(100.0 * r_late / max(r_tot, 1), 1)
                })
            by_region.sort(key=lambda x: x["late_rate_pct"], reverse=True)
            by_region = by_region[:8]

        # days_over buckets
        days_over = []
        if has_late and "actual_days" in filtered.columns and "scheduled_days" in filtered.columns:
            late_df = filtered[pd.to_numeric(filtered["is_late"], errors="coerce") == 1].copy()
            if len(late_df) > 0:
                diff = pd.to_numeric(late_df["actual_days"], errors="coerce") - pd.to_numeric(late_df["scheduled_days"], errors="coerce")
                days_over = [
                    {"bucket": "1 day late", "orders": int((diff == 1).sum())},
                    {"bucket": "2 days late", "orders": int((diff == 2).sum())},
                    {"bucket": "3+ days late", "orders": int((diff >= 3).sum())}
                ]

        options = {
            "markets": sorted(df["market"].dropna().astype(str).unique().tolist()) if "market" in df.columns else [],
            "shipping_modes": sorted(df["shipping_mode"].dropna().astype(str).unique().tolist()) if "shipping_mode" in df.columns else [],
            "years": sorted([int(y) for y in filtered["_year"].dropna().unique().tolist()]) if "_year" in filtered.columns else []
        }

        return {
            "kpis": kpis,
            "by_mode": by_mode,
            "by_market": by_market,
            "by_month": by_month,
            "by_region": by_region,
            "days_over": days_over,
            "options": options,
            "has_late_data": has_late,
            "note": None if has_late else "late/on-time column not available",
            "is_available": True
        }

    @classmethod
    def compute_alerts(cls, df: pd.DataFrame, report: Dict[str, Any]) -> Dict[str, Any]:
        """Aggregates rule-based and predictive alerts for the dataset."""
        out = []
        caps = report["capabilities"]
        
        # Inventory alerts
        if caps["inventory"]:
            inv_res = cls.compute_inventory(df, report)
            if inv_res.get("is_available"):
                for item in inv_res["items"]:
                    if item["stock_status"] in ["Critical", "Reorder"]:
                        crit = item["stock_status"] == "Critical"
                        wh_txt = item["warehouse"] or "Warehouse not in file"
                        sup_txt = item["supplier"] or "supplier not in file"
                        lt_txt = f"{item['lead_time_days']} days" if item["lead_time_days"] is not None else "—"
                        qty_val = int(item["suggested_order_qty"] or 0)
                        out.append({
                            "id": f"inv-{item['sku_id']}",
                            "entity_id": str(item["sku_id"]),
                            "type": "inventory",
                            "severity": "High" if crit else "Medium",
                            "title": f"{item['product_name']} ({item['sku_id']}) — {'Stock ends before delivery arrives' if crit else 'Stock below reorder point'}",
                            "detail": f"{wh_txt}: {item['days_of_supply']} days of supply. Lead time ({sup_txt}): {lt_txt}.",
                            "action": f"Order {qty_val} units" + (f" from {item['supplier']}." if item["supplier"] else "."),
                            "source": "RULE",
                            "label": "INVENTORY ALERT"
                        })

        # Supplier alerts
        if caps["suppliers"]:
            sup_res = cls.compute_suppliers(df, report)
            for s in sup_res["suppliers"]:
                if s["risk_level"] == "High":
                    parts = []
                    if s["late_pct"] is not None:
                        parts.append(f"{s['late_pct']}% late delivery rate")
                    if s["fill_rate_pct"] is not None:
                        parts.append(f"{round(100 - s['fill_rate_pct'], 1)}% unfulfilled units")
                    out.append({
                        "id": f"sup-{s['supplier']}",
                        "entity_id": str(s["supplier"]),
                        "type": "supplier",
                        "severity": "High",
                        "title": f"{s['supplier']} flagged as High-Risk (Score {s['risk_score']}/100)",
                        "detail": ", ".join(parts) + "." if parts else "Flagged high risk from uploaded supplier metrics.",
                        "action": s["action"]["text"],
                        "source": "RULE",
                        "label": "VENDOR DISRUPTION"
                    })

        # Shipment alerts
        if "is_late" in df.columns:
            late_shipments = df[pd.to_numeric(df["is_late"], errors="coerce") == 1].head(10)
            for idx, r in late_shipments.iterrows():
                ord_id = str(r["order_id"]) if "order_id" in r.index and pd.notna(r["order_id"]) else f"ROW-{idx + 1}"
                mode = str(r["shipping_mode"]) if "shipping_mode" in r.index and pd.notna(r["shipping_mode"]) else "—"
                reg = str(r["order_region"]) if "order_region" in r.index and pd.notna(r["order_region"]) else "—"
                sales_val = pd.to_numeric(r.get("order_sales"), errors="coerce") if "order_sales" in r.index else np.nan
                detail = f"Order value ${float(sales_val):,.2f}. Delayed beyond schedule." if pd.notna(sales_val) else "Recorded as late in this CSV."
                out.append({
                    "id": f"ship-{ord_id}",
                    "entity_id": ord_id,
                    "type": "shipment",
                    "severity": "High",
                    "title": f"Order {ord_id} ({mode}, {reg}) delayed",
                    "detail": detail,
                    "action": "Review order risk drivers and notify recipient if needed.",
                    "source": "RULE",
                    "label": "FREIGHT ALERT"
                })

        counts = {
            "inventory": sum(1 for a in out if a["type"] == "inventory"),
            "supplier": sum(1 for a in out if a["type"] == "supplier"),
            "shipment": sum(1 for a in out if a["type"] == "shipment")
        }
        return {
            "alerts": out,
            "counts": counts,
            "high_risk_shipments_total": counts["shipment"],
            "capabilities": caps,
            "missing_capabilities": report.get("missing_capabilities", []),
        }

    @classmethod
    def compute_whatif_shipment(cls, df: pd.DataFrame, report: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
        """Simulates freight mode what-if probabilities dynamically from uploaded data."""
        if "shipping_mode" not in df.columns or "is_late" not in df.columns:
            return {
                "is_available": False,
                "missing_reason": "Shipment what-if requires shipping_mode and late/on-time outcome columns in this CSV.",
                "needs_columns": "shipping_mode and late_delivery_risk (or actual_days + scheduled_days)",
                "compare": [],
                "advice": [],
            }
        mode_in = body.get("shipping_mode")
        modes = sorted(df["shipping_mode"].dropna().astype(str).unique().tolist())
        compare = []
        for m in modes:
            sub = df[df["shipping_mode"].astype(str) == m]
            p = float(pd.to_numeric(sub["is_late"], errors="coerce").dropna().mean())
            sd = int(round(float(pd.to_numeric(sub["scheduled_days"], errors="coerce").mean()))) if "scheduled_days" in sub.columns and sub["scheduled_days"].notna().any() else None
            compare.append({
                "shipping_mode": m,
                "scheduled_days": sd,
                "probability": round(p, 4),
                "level": "High" if p >= 0.70 else ("Medium" if p >= 0.40 else "Lower"),
                "historical_late_rate_pct": round(p * 100, 1)
            })

        chosen = next((c for c in compare if c["shipping_mode"] == mode_in), compare[0])
        best = min(compare, key=lambda c: c["probability"])

        advice = []
        if chosen["level"] == "High":
            advice.append({
                "text": f"Warning: {chosen['shipping_mode']} has a high late rate ({round(chosen['probability']*100)}%) in this file. Consider another mode or alert the recipient.",
                "source": "SIMULATION"
            })
        if best["shipping_mode"] != chosen["shipping_mode"]:
            advice.append({
                "text": f"Switching to {best['shipping_mode']} shows a lower historical late rate ({round(best['probability']*100)}% vs {round(chosen['probability']*100)}%).",
                "source": "RECOMMENDATION"
            })

        return {
            "is_available": True,
            "label": "SIMULATED WHAT-IF",
            "probability": chosen["probability"],
            "level": chosen["level"],
            "model": "Empirical Delay Distribution",
            "compare": compare,
            "advice": advice,
            "note": "Calculated from observed late rates in the selected dataset."
        }

    @classmethod
    def compute_whatif_inventory(cls, df: pd.DataFrame, report: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
        """Simulates inventory stress scenarios dynamically."""
        demand_change = float(body.get("demand_change_pct", 0))
        extra_delay = float(body.get("extra_delay_days", 0))
        supplier_filter = body.get("supplier", "All")

        inv_res = cls.compute_inventory(df, report)
        if not inv_res.get("is_available") or not inv_res["kpis"].get("has_lead_time"):
            return {
                "is_available": False,
                "missing_reason": inv_res.get("missing_reason") or "Inventory stress simulation requires stock_on_hand, avg_daily_demand, and supplier_actual_lead_days.",
                "needs_columns": "sku_id, stock_on_hand, avg_daily_demand, supplier_actual_lead_days",
                "before": {"Critical": 0, "Reorder": 0, "OK": 0},
                "after": {"Critical": 0, "Reorder": 0, "OK": 0},
                "changed": [],
                "changed_total": 0,
                "advice": [],
            }
        items = inv_res["items"]

        before = {"Critical": 0, "Reorder": 0, "OK": 0}
        after = {"Critical": 0, "Reorder": 0, "OK": 0}
        changed = []

        for item in items:
            if item["stock_status"] not in before or item["lead_time_days"] is None or item["avg_daily_demand"] is None or item["stock_on_hand"] is None:
                continue
            before[item["stock_status"]] += 1

            hit = supplier_filter in ["All", item["supplier"]]
            new_demand = item["avg_daily_demand"] * (1.0 + demand_change / 100.0)
            new_lead = item["lead_time_days"] + (extra_delay if hit else 0.0)

            new_dos = round(item["stock_on_hand"] / max(new_demand, 1), 1)
            safety_d = item["safety_days"] if item["safety_days"] is not None else 0
            new_rop = math.ceil(new_demand * (new_lead + safety_d))

            if new_dos < new_lead:
                new_status = "Critical"
            elif item["stock_on_hand"] <= new_rop:
                new_status = "Reorder"
            else:
                new_status = "OK"

            after[new_status] += 1
            if new_status != item["stock_status"]:
                changed.append({
                    "sku_id": item["sku_id"],
                    "product_name": item["product_name"],
                    "warehouse": item["warehouse"],
                    "supplier": item["supplier"],
                    "from": item["stock_status"],
                    "to": new_status,
                    "days_of_supply_before": item["days_of_supply"],
                    "days_of_supply_after": new_dos,
                    "lead_time_after": new_lead,
                    "worse": (item["stock_status"] == "OK" and new_status != "OK") or (item["stock_status"] == "Reorder" and new_status == "Critical")
                })

        advice = []
        worse_n = sum(1 for c in changed if c["worse"])
        if worse_n > 0:
            advice.append({
                "text": f"Simulation Impact: {worse_n} product(s) deteriorate under +{demand_change}% demand and +{extra_delay}d supplier lag.",
                "source": "STRESS TEST"
            })
        else:
            advice.append({
                "text": "Supply chain absorbs this simulated disruption without newly triggered critical stockouts.",
                "source": "SIMULATION RESULT"
            })

        return {
            "is_available": True,
            "label": "INVENTORY SIMULATION",
            "before": before,
            "after": after,
            "changed": changed[:15],
            "changed_total": len(changed),
            "advice": advice,
            "note": "Calculated by applying demand and lead-time shocks to dataset baseline inventory."
        }

    @classmethod
    def train_dynamic_model(cls, df: pd.DataFrame, report: Dict[str, Any], dataset_id: Optional[str] = None) -> Dict[str, Any]:
        """Trains and compares Dummy, Simple Rule, Logistic Regression, and Random Forest on uploaded data."""
        up_dir = cls._upload_dir()
        csv_path = (up_dir / f"{dataset_id}.csv") if dataset_id else None
        cache_path = (up_dir / f"{dataset_id}_model.json") if dataset_id else None
        if csv_path and cache_path and csv_path.exists() and cache_path.exists():
            try:
                st = csv_path.stat()
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if cached.get("csv_mtime_ns") == st.st_mtime_ns and cached.get("csv_size") == st.st_size:
                    return cached["result"]
            except Exception:
                pass

        needed = {
            "target": COLUMN_ALIASES["is_late"],
            "or_derive_from": {
                "actual_days": COLUMN_ALIASES["actual_days"],
                "scheduled_days": COLUMN_ALIASES["scheduled_days"],
            },
            "features": COLUMN_ALIASES["shipping_mode"][:4] + COLUMN_ALIASES["scheduled_days"][:3] + COLUMN_ALIASES["market"][:2],
        }
        if not report["capabilities"]["ml_predictive"]:
            return {
                "available": False,
                "reason": report["capabilities"]["ml_reason"],
                "needed_columns": needed,
            }

        candidate_features = [
            "shipping_mode", "market", "order_region", "customer_segment",
            "payment_type", "scheduled_days", "total_quantity", "order_sales", "discount_rate"
        ]
        features = [f for f in candidate_features if f in df.columns]
        if not features:
            return {"available": False, "reason": "No predictive input columns found.", "needed_columns": needed}

        work = df.dropna(subset=["is_late"]).copy()
        work["is_late"] = pd.to_numeric(work["is_late"], errors="coerce")
        work = work.dropna(subset=["is_late"])
        work["is_late"] = work["is_late"].astype(int)
        if len(work) < 50 or len(work["is_late"].unique()) < 2:
            return {"available": False, "reason": report["capabilities"]["ml_reason"], "needed_columns": needed}

        cat_cols = [c for c in ["shipping_mode", "market", "order_region", "customer_segment", "payment_type"] if c in features]
        num_cols = [c for c in features if c not in cat_cols]
        for col in num_cols:
            work[col] = pd.to_numeric(work[col], errors="coerce").fillna(0.0)
        for col in cat_cols:
            work[col] = work[col].astype(str).fillna("Unknown")

        # Time-based split if order_date parses cleanly; otherwise stratified 75/25 split
        split_type = "stratified"
        split_note = ""
        use_time = False
        if "order_date" in work.columns:
            dt = pd.to_datetime(work["order_date"], errors="coerce")
            if dt.notna().mean() >= 0.8 and int(dt.notna().sum()) >= 50:
                valid = work.loc[dt.notna()].copy()
                valid["_dt"] = dt.loc[dt.notna()]
                valid = valid.sort_values("_dt").reset_index(drop=True)
                cut = int(len(valid) * 0.75)
                tr_df, te_df = valid.iloc[:cut].copy(), valid.iloc[cut:].copy()
                if len(tr_df["is_late"].unique()) >= 2 and len(te_df["is_late"].unique()) >= 2:
                    use_time = True
                    split_type = "time-based"
                    split_note = (
                        f"Time-based split on order_date: oldest 75% ({len(tr_df):,} rows, "
                        f"{tr_df['_dt'].iloc[0].strftime('%Y-%m-%d')} to {tr_df['_dt'].iloc[-1].strftime('%Y-%m-%d')}) train, "
                        f"newest 25% ({len(te_df):,} rows, "
                        f"{te_df['_dt'].iloc[0].strftime('%Y-%m-%d')} to {te_df['_dt'].iloc[-1].strftime('%Y-%m-%d')}) test."
                    )
        if not use_time:
            tr_df, te_df = train_test_split(work, test_size=0.25, random_state=42, stratify=work["is_late"])
            split_note = f"Stratified 75% / 25% split ({len(tr_df):,} train, {len(te_df):,} test rows; no usable order_date column for time split)."

        X_train, y_train = tr_df[features], tr_df["is_late"].to_numpy()
        X_test, y_test = te_df[features], te_df["is_late"].to_numpy()

        def _downsample(xs, ys, limit=60):
            pts = [[round(float(a), 4), round(float(b), 4)] for a, b in zip(xs, ys)]
            if len(pts) <= limit:
                return pts
            idx = np.linspace(0, len(pts) - 1, limit, dtype=int)
            return [pts[i] for i in idx]

        def _score(y_true, y_prob):
            y_pred = (y_prob >= 0.5).astype(int)
            tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
            fpr, tpr, _ = roc_curve(y_true, y_prob)
            prec_c, rec_c, _ = precision_recall_curve(y_true, y_prob)
            return {
                "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
                "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
                "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
                "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
                "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
                "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
                "brier": round(float(brier_score_loss(y_true, y_prob)), 4),
                "confusion": {"true_negative": int(tn), "false_positive": int(fp), "false_negative": int(fn), "true_positive": int(tp)},
            }, {"roc": _downsample(fpr, tpr), "pr": _downsample(rec_c, prec_c)}

        test_results: Dict[str, Any] = {}
        curves: Dict[str, Any] = {}
        models_compared: List[str] = []

        # 1. Dummy baseline
        dummy = DummyClassifier(strategy="most_frequent").fit(X_train, y_train)
        d_prob = dummy.predict_proba(X_test)[:, 1]
        test_results["Dummy baseline"], curves["Dummy baseline"] = _score(y_test, d_prob)
        models_compared.append("Dummy baseline")

        # 2. Simple shipping-mode rule (if shipping_mode is present)
        if "shipping_mode" in features:
            mode_rates = tr_df.groupby("shipping_mode")["is_late"].mean().to_dict()
            fallback_rate = float(y_train.mean())
            r_prob = te_df["shipping_mode"].map(mode_rates).fillna(fallback_rate).to_numpy(dtype=float)
            test_results["Simple rule (shipping mode)"], curves["Simple rule (shipping mode)"] = _score(y_test, r_prob)
            models_compared.append("Simple rule (shipping mode)")

        # 3. Logistic Regression
        prep_lr = ColumnTransformer(
            [("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
             ("num", StandardScaler(), num_cols)],
            remainder="drop",
        )
        lr_pipe = Pipeline([("prep", prep_lr), ("clf", LogisticRegression(max_iter=1000, random_state=42))])
        lr_pipe.fit(X_train, y_train)
        test_results["Logistic Regression"], curves["Logistic Regression"] = _score(y_test, lr_pipe.predict_proba(X_test)[:, 1])
        models_compared.append("Logistic Regression")

        # 4. Random Forest
        prep_rf = ColumnTransformer(
            [("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
             ("num", "passthrough", num_cols)],
            remainder="drop",
        )
        rf_pipe = Pipeline([("prep", prep_rf), ("clf", RandomForestClassifier(n_estimators=150, max_depth=10, random_state=42, n_jobs=-1))])
        rf_pipe.fit(X_train, y_train)
        test_results["Random Forest"], curves["Random Forest"] = _score(y_test, rf_pipe.predict_proba(X_test)[:, 1])
        models_compared.append("Random Forest")

        ml_pipes = {"Logistic Regression": lr_pipe, "Random Forest": rf_pipe}
        chosen_name = max(ml_pipes, key=lambda name: test_results[name]["roc_auc"])
        chosen_pipe = ml_pipes[chosen_name]

        perm = permutation_importance(chosen_pipe, X_test, y_test, n_repeats=5, random_state=42, scoring="roc_auc")
        top_features = sorted(
            [{"feature": f, "auc_drop": round(float(imp), 4)} for f, imp in zip(features, perm.importances_mean)],
            key=lambda x: x["auc_drop"],
            reverse=True,
        )

        result = {
            "available": True,
            "dataset_id": dataset_id,
            "label": f"YOUR UPLOAD · {report.get('filename', dataset_id or 'Uploaded CSV')}",
            "chosen_model": chosen_name,
            "features": features,
            "split": split_note,
            "split_type": split_type,
            "train_rows": int(len(y_train)),
            "test_rows": int(len(y_test)),
            "late_rate_test": round(float(y_test.mean()), 4),
            "models_compared": models_compared,
            "test_results": test_results,
            "curves": curves,
            "top_features": top_features,
        }
        if csv_path and cache_path and csv_path.exists():
            try:
                st = csv_path.stat()
                cache_path.write_text(
                    json.dumps({"csv_mtime_ns": st.st_mtime_ns, "csv_size": st.st_size, "result": result}, indent=2),
                    encoding="utf-8",
                )
                baselines = {col: float(tr_df[col].median()) for col in num_cols}
                for col in cat_cols:
                    mode_vals = tr_df[col].mode()
                    baselines[col] = str(mode_vals.iloc[0]) if len(mode_vals) > 0 else "Unknown"
                pipe_path = up_dir / f"{dataset_id}_pipeline.joblib"
                joblib.dump(
                    {
                        "csv_mtime_ns": st.st_mtime_ns,
                        "csv_size": st.st_size,
                        "pipeline": chosen_pipe,
                        "chosen_model": chosen_name,
                        "features": features,
                        "cat_cols": cat_cols,
                        "num_cols": num_cols,
                        "baselines": baselines,
                        "base_rate": float(y_train.mean()),
                    },
                    pipe_path,
                )
            except Exception:
                pass
        return result

    @classmethod
    def build_cards(cls, dataset_id: str) -> List[Dict[str, Any]]:
        """Builds and caches dataset-specific knowledge cards (UP-<dataset_id>-*) for the Assistant."""
        up_dir = cls._upload_dir()
        csv_path = up_dir / f"{dataset_id}.csv"
        cards_path = up_dir / f"{dataset_id}_cards.json"
        if not csv_path.exists():
            raise FileNotFoundError(f"Uploaded dataset '{dataset_id}' not found.")
        st = csv_path.stat()
        if cards_path.exists():
            try:
                cached = json.loads(cards_path.read_text(encoding="utf-8"))
                if cached.get("csv_mtime_ns") == st.st_mtime_ns and cached.get("csv_size") == st.st_size:
                    return cached["cards"]
            except Exception:
                pass

        df, report = cls.load_dataframe(dataset_id)
        ov = cls.compute_overview(df, report)
        sup = cls.compute_suppliers(df, report)
        inv = cls.compute_inventory(df, report)
        log = cls.compute_logistics(df, report)
        al = cls.compute_alerts(df, report)
        mdl = cls.train_dynamic_model(df, report, dataset_id=dataset_id)

        fname = report.get("filename", dataset_id)
        src_path = f"data/uploads/{dataset_id}.csv"
        cards: List[Dict[str, Any]] = []

        # Card 1: Overview + Logistics
        c1_sections = []
        sh = ov["shipments"]
        if sh.get("is_available"):
            if sh.get("late_rate_pct") is not None:
                sched_txt = f"{sh['avg_scheduled_days']} days" if sh.get("avg_scheduled_days") is not None else "not available"
                act_txt = f"{sh['avg_actual_days']} days" if sh.get("avg_actual_days") is not None else "not available"
                c1_sections.append((
                    "Dataset overview and shipment summary",
                    f"Uploaded dataset {fname} has {report['total_rows']} rows and {report['total_cols']} columns. "
                    f"Shipment summary: {sh['total_orders']} orders, {sh['late_orders']} late ({sh['late_rate_pct']} percent late rate), "
                    f"average scheduled {sched_txt}, average actual {act_txt}.",
                ))
            else:
                c1_sections.append((
                    "Dataset overview and shipment summary",
                    f"Uploaded dataset {fname} has {report['total_rows']} rows and {report['total_cols']} columns. "
                    f"Shipment summary: {sh['total_orders']} orders recorded; late/on-time column not available in this file.",
                ))
        else:
            c1_sections.append((
                "Dataset overview",
                f"Uploaded dataset {fname} has {report['total_rows']} rows and {report['total_cols']} columns. "
                f"Shipment delay metrics are not available because late-delivery columns were not found.",
            ))
        if log.get("is_available") and log.get("by_mode"):
            scored_modes = [m for m in log["by_mode"] if m.get("late_rate_pct") is not None]
            if scored_modes:
                modes_txt = "; ".join(f"{m['shipping_mode']}: {m['late_rate_pct']} percent late ({m['orders']} orders)" for m in scored_modes)
                c1_sections.append(("Late rate by shipping mode", modes_txt + "."))
            else:
                modes_txt = "; ".join(f"{m['shipping_mode']}: {m['orders']} orders" for m in log["by_mode"])
                c1_sections.append(("Orders by shipping mode", modes_txt + " (late/on-time column not available)."))
        if log.get("is_available") and log.get("by_market"):
            mkts_txt = "; ".join(f"{m['market']}: {m['late_rate_pct']} percent late ({m['orders']} orders)" for m in log["by_market"][:5])
            c1_sections.append(("Late rate by market", mkts_txt + "."))
        cards.append({"doc_id": f"UP-{dataset_id}-1", "title": f"{fname} — overview and shipments", "path": src_path, "sections": c1_sections})

        # Card 2: Inventory
        if inv.get("is_available"):
            ik = inv["kpis"]
            urgent = [it for it in inv["items"] if it["stock_status"] in ("Critical", "Reorder")][:5]
            parts = [f"Inventory tracks {ik['total_skus']} items."]
            if ik.get("has_lead_time"):
                parts.append(f"Status counts: {ik['critical_skus']} Critical, {ik['reorder_skus']} Reorder, {ik['ok_skus']} OK.")
            if ik.get("avg_days_of_supply") is not None:
                parts.append(f"Average days of supply is {ik['avg_days_of_supply']} days.")
            if ik.get("total_stock_value") is not None:
                parts.append(f"Total stock value is {ik['total_stock_value']}.")
            if ik.get("suggested_units") is not None:
                parts.append(f"Total suggested order quantity is {ik['suggested_units']} units.")
            inv_sections = [("Inventory status summary", " ".join(parts))]
            if urgent:
                inv_sections.append((
                    "Most urgent inventory items",
                    "; ".join(
                        f"{it['product_name']} ({it['sku_id']}): {it['stock_status']}, {it['days_of_supply']} days of supply, "
                        f"suggested order {int(it['suggested_order_qty'] or 0)} units"
                        for it in urgent
                    ) + ".",
                ))
            cards.append({"doc_id": f"UP-{dataset_id}-2", "title": f"{fname} — inventory status", "path": src_path, "sections": inv_sections})

        # Card 3: Suppliers
        if sup.get("is_available") and sup.get("suppliers"):
            sups = sup["suppliers"]
            hi_n = sum(1 for s in sups if s["risk_level"] == "High")
            scored_sups = [s for s in sups if s["risk_score"] is not None]
            if scored_sups:
                top_sups = "; ".join(
                    f"{s['supplier']}: risk score {s['risk_score']} out of 100 ({s['risk_level']})"
                    + (f", {s['late_pct']} percent late" if s["late_pct"] is not None else "")
                    + f" across {s['total_orders']} orders"
                    for s in scored_sups[:5]
                )
                sup_sections = [
                    ("Supplier reliability summary", f"There are {len(sups)} suppliers in {fname}, with {hi_n} High-risk suppliers. {sup['score_formula']}"),
                    ("Highest-risk suppliers", top_sups + "."),
                ]
            else:
                sup_sections = [
                    ("Supplier summary", f"There are {len(sups)} suppliers in {fname}; delivery delay and fill-rate columns are not available in this file."),
                ]
            cards.append({"doc_id": f"UP-{dataset_id}-3", "title": f"{fname} — supplier reliability", "path": src_path, "sections": sup_sections})

        # Card 4: Model & Alerts
        c4_sections = []
        if mdl.get("available"):
            ch = mdl["chosen_model"]
            perf = "; ".join(
                f"{name}: ROC-AUC {res['roc_auc']}, accuracy {res['accuracy']}, precision {res['precision']}, recall {res['recall']}"
                for name, res in mdl["test_results"].items()
            )
            top_f = ", ".join(f"{f['feature']} ({f['auc_drop']})" for f in mdl.get("top_features", [])[:5])
            c4_sections.append((
                "Late delivery model results",
                f"Model trained on {fname} using {mdl['split']} Chosen model: {ch} (test ROC-AUC {mdl['test_results'][ch]['roc_auc']}). "
                f"All models: {perf}. Top features by permutation importance: {top_f}.",
            ))
        else:
            c4_sections.append(("Model availability", f"No predictive model was trained for {fname}: {mdl.get('reason', 'missing target column')}"))
        cnt = al["counts"]
        alert_txt = f"Active alerts: {cnt['inventory']} inventory, {cnt['supplier']} supplier, {cnt['shipment']} shipment alerts."
        if al["alerts"]:
            alert_txt += " Top alerts: " + "; ".join(a["title"] for a in al["alerts"][:3]) + "."
        c4_sections.append(("Operational alerts", alert_txt))
        cards.append({"doc_id": f"UP-{dataset_id}-4", "title": f"{fname} — model and alerts", "path": src_path, "sections": c4_sections})

        try:
            cards_path.write_text(
                json.dumps({"csv_mtime_ns": st.st_mtime_ns, "csv_size": st.st_size, "cards": cards}, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass
        return cards

    @staticmethod
    def _band_from_prob(prob: float) -> str:
        pct = 100.0 * prob
        if pct >= 70.0:
            return "High"
        if pct >= 40.0:
            return "Medium"
        return "Low"

    @classmethod
    def _load_or_build_scorer(cls, dataset_id: str, df: pd.DataFrame, report: Dict[str, Any]) -> Dict[str, Any]:
        """Loads cached ML pipeline for dataset_id (training if eligible) or builds rule scorer."""
        if "is_late" not in df.columns:
            return {
                "available": False,
                "missing_reason": "Cannot score shipment risk: no late-delivery column (or actual vs scheduled days) found in this CSV.",
                "needs_columns": "order_id, shipping_mode, order_region, and late_delivery_risk (or actual_days + scheduled_days)",
            }

        up_dir = cls._upload_dir()
        csv_path = up_dir / f"{dataset_id}.csv"
        pipe_path = up_dir / f"{dataset_id}_pipeline.joblib"
        bundle = None

        if report.get("capabilities", {}).get("ml_predictive"):
            if csv_path.exists() and pipe_path.exists():
                try:
                    st = csv_path.stat()
                    loaded = joblib.load(pipe_path)
                    if loaded.get("csv_mtime_ns") == st.st_mtime_ns and loaded.get("csv_size") == st.st_size:
                        bundle = loaded
                except Exception:
                    bundle = None
            if bundle is None:
                cls.train_dynamic_model(df, report, dataset_id=dataset_id)
                if pipe_path.exists():
                    try:
                        bundle = joblib.load(pipe_path)
                    except Exception:
                        bundle = None

        if bundle is not None:
            return {"available": True, "method": "model", "bundle": bundle}

        # Fallback rule: historical late rate of shipping_mode + order_region
        if "shipping_mode" not in df.columns and "order_region" not in df.columns:
            return {
                "available": False,
                "missing_reason": "Not enough data to train a model (<50 rows or single class), and no shipping_mode or order_region column for the historical late-rate rule.",
                "needs_columns": "shipping_mode and order_region (or 50+ rows with both late and on-time orders for ML)",
            }

        work = df.copy()
        work["_y"] = pd.to_numeric(work["is_late"], errors="coerce")
        work = work.dropna(subset=["_y"])
        if len(work) == 0:
            return {
                "available": False,
                "missing_reason": "No valid late/on-time values found to score orders.",
                "needs_columns": "late_delivery_risk (0/1) or actual_days + scheduled_days",
            }
        overall = float(work["_y"].mean())
        mode_stats: Dict[str, Tuple[float, int]] = {}
        reg_stats: Dict[str, Tuple[float, int]] = {}
        pair_stats: Dict[Tuple[str, str], Tuple[float, int]] = {}

        if "shipping_mode" in work.columns:
            for k, g in work.groupby(work["shipping_mode"].astype(str)):
                mode_stats[str(k)] = (float(g["_y"].mean()), int(len(g)))
        if "order_region" in work.columns:
            for k, g in work.groupby(work["order_region"].astype(str)):
                reg_stats[str(k)] = (float(g["_y"].mean()), int(len(g)))
        if "shipping_mode" in work.columns and "order_region" in work.columns:
            for (m, r), g in work.groupby([work["shipping_mode"].astype(str), work["order_region"].astype(str)]):
                pair_stats[(str(m), str(r))] = (float(g["_y"].mean()), int(len(g)))

        return {
            "available": True,
            "method": "rule",
            "overall": overall,
            "total_rows": int(len(work)),
            "mode_stats": mode_stats,
            "reg_stats": reg_stats,
            "pair_stats": pair_stats,
        }

    @classmethod
    def _explain_rows(cls, rows_df: pd.DataFrame, scorer: Dict[str, Any], probs: List[float]) -> List[List[Dict[str, Any]]]:
        """Computes top feature reasons per row for either model or rule scorer."""
        feature_labels = {
            "shipping_mode": "Shipping mode",
            "market": "Market",
            "order_region": "Region",
            "customer_segment": "Customer segment",
            "payment_type": "Payment type",
            "scheduled_days": "Scheduled days",
            "total_quantity": "Order quantity",
            "order_sales": "Order value",
            "discount_rate": "Discount rate",
        }
        if scorer["method"] == "model":
            bundle = scorer["bundle"]
            pipe = bundle["pipeline"]
            features = bundle["features"]
            cat_cols = set(bundle["cat_cols"])
            baselines = bundle["baselines"]
            X = pd.DataFrame(index=rows_df.index)
            for f in features:
                if f in cat_cols:
                    X[f] = rows_df[f].astype(str).fillna("Unknown") if f in rows_df.columns else baselines.get(f, "Unknown")
                else:
                    X[f] = pd.to_numeric(rows_df[f], errors="coerce").fillna(baselines.get(f, 0.0)) if f in rows_df.columns else baselines.get(f, 0.0)
            orig_p = np.array(probs, dtype=float)
            diffs_by_feat: Dict[str, np.ndarray] = {}
            for f in features:
                X_b = X.copy()
                X_b[f] = baselines[f]
                p_b = pipe.predict_proba(X_b)[:, 1]
                diffs_by_feat[f] = orig_p - p_b

            out_list: List[List[Dict[str, Any]]] = []
            for pos in range(len(rows_df)):
                contribs = []
                for f in features:
                    d = float(diffs_by_feat[f][pos])
                    val = X[f].iloc[pos]
                    if isinstance(val, (float, np.floating)):
                        val_disp: Any = round(float(val), 2)
                    else:
                        val_disp = str(val)
                    lbl = feature_labels.get(f, f.replace("_", " ").title())
                    sign = "+" if d >= 0 else ""
                    contribs.append({
                        "feature": f,
                        "label": lbl,
                        "value": val_disp,
                        "contribution": round(d, 4),
                        "direction": "increases risk" if d >= 0 else "lowers risk",
                        "text": f"{lbl} = {val_disp} ({sign}{round(d * 100, 1)}% risk vs baseline)",
                    })
                contribs.sort(key=lambda c: abs(c["contribution"]), reverse=True)
                out_list.append(contribs)
            return out_list

        # Rule-based reasons
        overall = scorer["overall"]
        mode_stats = scorer["mode_stats"]
        reg_stats = scorer["reg_stats"]
        pair_stats = scorer["pair_stats"]
        out_list = []
        for idx, r in rows_df.iterrows():
            mode = str(r.get("shipping_mode", "Unknown"))
            reg = str(r.get("order_region", "Unknown"))
            contribs: List[Dict[str, Any]] = []
            if (mode, reg) in pair_stats:
                pr, pn = pair_stats[(mode, reg)]
                d = pr - overall
                contribs.append({
                    "feature": "shipping_mode+order_region",
                    "label": "Mode + Region",
                    "value": f"{mode} / {reg}",
                    "contribution": round(d, 4),
                    "direction": "increases risk" if d >= 0 else "lowers risk",
                    "text": f"{mode} in {reg} is late {round(100 * pr, 1)}% of the time ({pn} orders)",
                })
            if mode in mode_stats:
                mr, mn = mode_stats[mode]
                d = mr - overall
                contribs.append({
                    "feature": "shipping_mode",
                    "label": "Shipping mode",
                    "value": mode,
                    "contribution": round(d, 4),
                    "direction": "increases risk" if d >= 0 else "lowers risk",
                    "text": f"Mode '{mode}' is late {round(100 * mr, 1)}% of the time ({mn} orders)",
                })
            if reg in reg_stats:
                rr, rn = reg_stats[reg]
                d = rr - overall
                contribs.append({
                    "feature": "order_region",
                    "label": "Region",
                    "value": reg,
                    "contribution": round(d, 4),
                    "direction": "increases risk" if d >= 0 else "lowers risk",
                    "text": f"Region '{reg}' is late {round(100 * rr, 1)}% of the time ({rn} orders)",
                })
            if "scheduled_days" in r.index and pd.notna(r.get("scheduled_days")):
                sd = r.get("scheduled_days")
                contribs.append({
                    "feature": "scheduled_days",
                    "label": "Scheduled days",
                    "value": round(float(sd), 1),
                    "contribution": 0.0,
                    "direction": "increases risk",
                    "text": f"Scheduled delivery window is {round(float(sd), 1)} days",
                })
            out_list.append(contribs[:3])
        return out_list

    @classmethod
    def _prepare_scored_orders_df(cls, dataset_id: str) -> Tuple[Optional[pd.DataFrame], Dict[str, Any], Optional[Dict[str, Any]]]:
        """Returns deduplicated order dataframe with _ord_id, _prob, _band plus scorer and report."""
        df, report = cls.load_dataframe(dataset_id)
        scorer = cls._load_or_build_scorer(dataset_id, df, report)
        if not scorer.get("available"):
            return None, scorer, report

        work = df.copy()
        if "order_id" in work.columns:
            work["_ord_id"] = work["order_id"].astype(str).str.strip()
        else:
            work["_ord_id"] = [f"ROW-{i + 1}" for i in range(len(work))]
        work = work.drop_duplicates(subset=["_ord_id"], keep="first").reset_index(drop=True)

        if scorer["method"] == "model":
            bundle = scorer["bundle"]
            features = bundle["features"]
            cat_cols = set(bundle["cat_cols"])
            baselines = bundle["baselines"]
            X = pd.DataFrame(index=work.index)
            for f in features:
                if f in cat_cols:
                    X[f] = work[f].astype(str).fillna("Unknown") if f in work.columns else baselines.get(f, "Unknown")
                else:
                    X[f] = pd.to_numeric(work[f], errors="coerce").fillna(baselines.get(f, 0.0)) if f in work.columns else baselines.get(f, 0.0)
            probs = bundle["pipeline"].predict_proba(X)[:, 1].astype(float)
        else:
            overall = scorer["overall"]
            mode_stats = scorer["mode_stats"]
            reg_stats = scorer["reg_stats"]
            pair_stats = scorer["pair_stats"]
            p_list = []
            for _, r in work.iterrows():
                mode = str(r.get("shipping_mode", "Unknown"))
                reg = str(r.get("order_region", "Unknown"))
                if (mode, reg) in pair_stats:
                    p_list.append(pair_stats[(mode, reg)][0])
                elif mode in mode_stats:
                    p_list.append(mode_stats[mode][0])
                elif reg in reg_stats:
                    p_list.append(reg_stats[reg][0])
                else:
                    p_list.append(overall)
            probs = np.array(p_list, dtype=float)

        work["_prob"] = np.clip(probs, 0.0, 1.0)
        work["_band"] = [cls._band_from_prob(float(p)) for p in work["_prob"]]
        return work, scorer, report

    @classmethod
    def compute_at_risk_shipments(
        cls,
        dataset_id: str,
        band: str = "All",
        page: int = 1,
        page_size: int = 25,
        sort_by: str = "risk_probability",
        sort_dir: str = "desc",
    ) -> Dict[str, Any]:
        """Returns paginated, sortable scored orders and top-3 reasons for an uploaded CSV."""
        work, scorer, report = cls._prepare_scored_orders_df(dataset_id)
        fname = (report or {}).get("filename", dataset_id)
        if work is None:
            return {
                "is_available": False,
                "orders": [],
                "page": 1,
                "page_size": page_size,
                "total": 0,
                "total_pages": 0,
                "band": band,
                "band_counts": {"High": 0, "Medium": 0, "Low": 0},
                "method": None,
                "missing_reason": scorer.get("missing_reason", "Required shipment columns are missing."),
                "needs_columns": scorer.get("needs_columns", "shipping_mode, order_region, is_late"),
                "label": f"YOUR UPLOAD • {fname}",
                "data_kind": "USER_UPLOAD",
            }

        band_counts = {
            "High": int((work["_band"] == "High").sum()),
            "Medium": int((work["_band"] == "Medium").sum()),
            "Low": int((work["_band"] == "Low").sum()),
        }
        filtered = work if band in ("All", "", None) else work[work["_band"] == band].copy()

        sort_map = {
            "risk_probability": "_prob",
            "order_id": "_ord_id",
            "order_date": "order_date" if "order_date" in filtered.columns else "_ord_id",
            "shipping_mode": "shipping_mode" if "shipping_mode" in filtered.columns else "_prob",
            "order_region": "order_region" if "order_region" in filtered.columns else "_prob",
            "order_sales": "order_sales" if "order_sales" in filtered.columns else "_prob",
            "actually_late": "is_late" if "is_late" in filtered.columns else "_prob",
        }
        sort_col = sort_map.get(sort_by, "_prob")
        asc = str(sort_dir).lower() == "asc"
        if len(filtered) > 0:
            filtered = filtered.sort_values(by=[sort_col, "_prob"], ascending=[asc, False], kind="mergesort")

        total = int(len(filtered))
        total_pages = max(1, math.ceil(total / max(page_size, 1))) if total > 0 else 0
        page_clamped = min(max(1, page), total_pages) if total_pages > 0 else 1
        start = (page_clamped - 1) * page_size
        page_df = filtered.iloc[start : start + page_size].copy()

        explanations = cls._explain_rows(page_df, scorer, page_df["_prob"].tolist()) if len(page_df) > 0 else []
        orders = []
        for idx, (_, r) in enumerate(page_df.iterrows()):
            prob = round(float(r["_prob"]), 4)
            late_val = pd.to_numeric(r.get("is_late"), errors="coerce") if "is_late" in r.index else np.nan
            reasons_full = explanations[idx] if idx < len(explanations) else []
            top3 = reasons_full[:3]
            date_val = r.get("order_date", "") if "order_date" in r.index else ""
            orders.append({
                "order_id": str(r["_ord_id"]),
                "order_date": "" if pd.isna(date_val) else str(date_val)[:10],
                "shipping_mode": str(r.get("shipping_mode", "Unknown")) if "shipping_mode" in r.index else "Unknown",
                "order_region": str(r.get("order_region", "Unknown")) if "order_region" in r.index else "Unknown",
                "market": str(r.get("market", "")) if "market" in r.index else "",
                "scheduled_days": round(float(r["scheduled_days"]), 1) if "scheduled_days" in r.index and pd.notna(r["scheduled_days"]) else None,
                "order_sales": round(float(r["order_sales"]), 2) if "order_sales" in r.index and pd.notna(r["order_sales"]) else None,
                "actually_late": int(late_val) if pd.notna(late_val) else None,
                "risk_probability": prob,
                "risk_pct": round(100.0 * prob, 1),
                "risk_level": str(r["_band"]),
                "reasons": [c["text"] for c in top3],
                "top_factor": top3[0]["text"] if top3 else None,
            })

        method = scorer["method"]
        model_name = scorer["bundle"]["chosen_model"] if method == "model" else "Historical mode + region late rate"
        return {
            "is_available": True,
            "label": f"YOUR UPLOAD • {fname}",
            "data_kind": "USER_UPLOAD",
            "method": method,
            "model_name": model_name,
            "band": band or "All",
            "band_counts": band_counts,
            "page": page_clamped,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "sort_by": sort_by,
            "sort_dir": "asc" if asc else "desc",
            "orders": orders,
            "note": (
                f"Scored with your trained {model_name} pipeline ({total:,} orders matching band)."
                if method == "model"
                else f"Scored with the historical shipping_mode + order_region late-rate rule ({total:,} orders matching band)."
            ),
        }

    @classmethod
    def get_upload_order_detail(cls, dataset_id: str, order_id: str) -> Optional[Dict[str, Any]]:
        """Returns ShipmentDetail-compatible payload for a single order in an uploaded CSV."""
        work, scorer, report = cls._prepare_scored_orders_df(dataset_id)
        if work is None:
            return None
        match = work[work["_ord_id"] == str(order_id)]
        if len(match) == 0:
            return None
        row = match.iloc[0]
        prob = round(float(row["_prob"]), 4)
        band = str(row["_band"])
        contribs = cls._explain_rows(match, scorer, [prob])[0]
        top3 = contribs[:3]
        method = scorer["method"]
        model_name = scorer["bundle"]["chosen_model"] if method == "model" else "Historical mode + region rate"
        base_val = round(float(scorer["bundle"]["base_rate"] if method == "model" else scorer["overall"]), 4)

        mode = str(row.get("shipping_mode", "Unknown")) if "shipping_mode" in row.index else "Unknown"
        reg = str(row.get("order_region", "Unknown")) if "order_region" in row.index else "Unknown"
        mkt = str(row.get("market", "")) if "market" in row.index else ""
        date_val = str(row.get("order_date", ""))[:10] if "order_date" in row.index and pd.notna(row.get("order_date")) else ""
        late_val = pd.to_numeric(row.get("is_late"), errors="coerce") if "is_late" in row.index else np.nan
        sched = round(float(row["scheduled_days"]), 1) if "scheduled_days" in row.index and pd.notna(row.get("scheduled_days")) else None
        actual = round(float(row["actual_days"]), 1) if "actual_days" in row.index and pd.notna(row.get("actual_days")) else None
        sales = round(float(row["order_sales"]), 2) if "order_sales" in row.index and pd.notna(row.get("order_sales")) else None

        recs: List[Dict[str, Any]] = []
        if band == "High":
            recs.append({
                "code": "UP-SHIP-EXPEDITE",
                "text": f"High delay risk ({round(100 * prob)}%): upgrade from {mode} to faster transit or split urgent items for {reg}.",
                "source": "RULE",
                "evidence": {"risk_probability": prob, "shipping_mode": mode, "order_region": reg},
                "docs": [f"UP-{dataset_id}-1"],
                "priority": 1,
                "note": "High-risk threshold >= 70%.",
            })
            recs.append({
                "code": "UP-SHIP-NOTIFY",
                "text": f"Proactively notify customer / hub in {reg} of potential transit delay and monitor carrier milestones.",
                "source": "RULE",
                "evidence": {"order_id": str(order_id), "mode": mode},
                "docs": [f"UP-{dataset_id}-1"],
                "priority": 2,
                "note": "Reduces surprise stockouts at destination.",
            })
        elif band == "Medium":
            recs.append({
                "code": "UP-SHIP-WATCH",
                "text": f"Moderate delay risk ({round(100 * prob)}%): keep {mode} to {reg} on dispatch watch list and confirm carrier pickup.",
                "source": "RULE",
                "evidence": {"risk_probability": prob, "shipping_mode": mode},
                "docs": [f"UP-{dataset_id}-1"],
                "priority": 1,
                "note": "Medium-risk threshold 40%-69.9%.",
            })
        else:
            recs.append({
                "code": "UP-SHIP-STD",
                "text": f"Low delay risk ({round(100 * prob)}%): proceed with standard {mode} dispatch to {reg}.",
                "source": "RULE",
                "evidence": {"risk_probability": prob, "shipping_mode": mode},
                "docs": [f"UP-{dataset_id}-1"],
                "priority": 1,
                "note": "Low-risk threshold < 40%.",
            })

        fname = (report or {}).get("filename", dataset_id)
        sentence = "; ".join(c["text"] for c in top3) if top3 else "Scored from available upload columns."
        return {
            "label": f"YOUR UPLOAD • {fname}",
            "data_kind": "USER_UPLOAD",
            "order": {
                "order_id": str(order_id),
                "order_date": date_val,
                "shipping_mode": mode,
                "order_region": reg,
                "market": mkt,
                "scheduled_days": sched,
                "actual_days": actual,
                "order_sales": sales,
                "actually_late": int(late_val) if pd.notna(late_val) else None,
                "in_test_period": True,
            },
            "prediction": {
                "raw_probability": prob,
                "probability": prob,
                "band": band,
                "prediction_set": "late" if prob >= 0.7 else ("uncertain" if prob >= 0.4 else "on_time"),
                "prediction_set_text": f"Scored by {method} ({model_name})",
                "alert": band == "High",
                "threshold": 0.7,
                "model": model_name,
                "model_version": f"upload-{dataset_id}",
                "method": method,
                "bands": {"medium_min": 0.4, "high_min": 0.7},
                "explanation": {
                    "base_value": base_val,
                    "prediction": prob,
                    "contributions": contribs,
                    "top": top3,
                    "method": "Baseline replacement per feature" if method == "model" else "Historical mode + region late rate",
                    "sentence": sentence,
                    "caution": "Contributions reflect your uploaded CSV patterns and should not be read as causal effects.",
                },
            },
            "recommendations": recs,
            "outcome_note": (
                f"Recorded outcome in CSV: {'Late delivery' if int(late_val) == 1 else 'Delivered on time'}."
                if pd.notna(late_val)
                else "No realised late outcome recorded in this row."
            ),
        }

    @classmethod
    def get_upload_item_detail(cls, dataset_id: str, item_id: str) -> Optional[Dict[str, Any]]:
        """Returns detail + recommendations for one SKU/item in an uploaded CSV."""
        df, report = cls.load_dataframe(dataset_id)
        inv = cls.compute_inventory(df, report)
        if not inv.get("is_available"):
            return None
        match = next((it for it in inv["items"] if str(it["sku_id"]) == str(item_id)), None)
        if match is None:
            return None

        qty = int(match["suggested_order_qty"] or 0)
        dos = match["days_of_supply"]
        lt = match["lead_time_days"]
        sup = match["supplier"] or "supplier not in file"
        recs: List[Dict[str, Any]] = []
        if match["stock_status"] == "Critical":
            recs.append({
                "code": "UP-INV-CRITICAL",
                "text": f"Stock covers {dos} days while lead time from {sup} is {lt} days. Place emergency order for {qty:,} units now.",
                "source": "RULE",
                "evidence": {"days_of_supply": dos, "lead_time_days": lt, "suggested_order_qty": qty},
                "docs": [f"UP-{dataset_id}-2"],
                "priority": 1,
                "note": "Critical: days of cover < lead time.",
            })
        elif match["stock_status"] == "Reorder":
            rop = int(match["reorder_point"] or 0)
            stock_val = int(match["stock_on_hand"] or 0)
            recs.append({
                "code": "UP-INV-REORDER",
                "text": f"Stock ({stock_val:,} units) is at or below reorder point ({rop:,}). Replenish {qty:,} units from {sup}.",
                "source": "RULE",
                "evidence": {"stock_on_hand": match["stock_on_hand"], "reorder_point": match["reorder_point"], "suggested_order_qty": qty},
                "docs": [f"UP-{dataset_id}-2"],
                "priority": 1,
                "note": "Reorder: stock <= reorder point.",
            })
        elif match["stock_status"] == "OK":
            recs.append({
                "code": "UP-INV-OK",
                "text": f"Inventory healthy ({dos} days of cover vs {lt}d lead time). Keep standard monitoring.",
                "source": "RULE",
                "evidence": {"days_of_supply": dos, "lead_time_days": lt},
                "docs": [f"UP-{dataset_id}-2"],
                "priority": 1,
                "note": "Above reorder point.",
            })
        else:
            recs.append({
                "code": "UP-INV-DOS-ONLY",
                "text": f"Estimated cover is {dos} days. Lead time is not in this file, so reorder point could not be computed.",
                "source": "RULE",
                "evidence": {"days_of_supply": dos},
                "docs": [f"UP-{dataset_id}-2"],
                "priority": 1,
                "note": "Upload supplier_actual_lead_days to classify Critical/Reorder status.",
            })
        return {
            "label": f"YOUR UPLOAD • {report.get('filename', dataset_id)}",
            "data_kind": "USER_UPLOAD",
            "item": match,
            "rules": inv["rules"],
            "recommendations": recs,
        }

    @classmethod
    def get_upload_vendor_detail(cls, dataset_id: str, vendor: str) -> Optional[Dict[str, Any]]:
        """Returns detail + recommendations + recent orders for one supplier in an uploaded CSV."""
        df, report = cls.load_dataframe(dataset_id)
        sup_res = cls.compute_suppliers(df, report)
        if not sup_res.get("is_available"):
            return None
        match = next((s for s in sup_res["suppliers"] if str(s["supplier"]) == str(vendor)), None)
        if match is None:
            return None

        recent = []
        if "supplier" in df.columns:
            sub = df[df["supplier"].astype(str) == str(vendor)].head(20)
            for idx, r in sub.iterrows():
                late_val = pd.to_numeric(r.get("is_late"), errors="coerce") if "is_late" in r.index else np.nan
                recent.append({
                    "order_id": str(r.get("order_id", f"ROW-{idx + 1}")),
                    "order_date": str(r.get("order_date", ""))[:10] if "order_date" in r.index and pd.notna(r.get("order_date")) else "",
                    "shipping_mode": str(r.get("shipping_mode", "")) if "shipping_mode" in r.index else "",
                    "actual_lead_days": round(float(r["supplier_actual_lead_days"]), 1) if "supplier_actual_lead_days" in r.index and pd.notna(r.get("supplier_actual_lead_days")) else None,
                    "promised_lead_days": round(float(r["supplier_promised_days"]), 1) if "supplier_promised_days" in r.index and pd.notna(r.get("supplier_promised_days")) else None,
                    "is_late": int(late_val) if pd.notna(late_val) else None,
                })

        recs = [{
            "code": f"UP-SUP-{match['risk_level'].upper()}",
            "text": match["action"]["text"],
            "source": "RULE",
            "evidence": {
                "risk_score": match["risk_score"],
                "late_pct": match["late_pct"],
                "fill_rate_pct": match["fill_rate_pct"],
                "avg_days_late": match["avg_days_late"],
            },
            "docs": [f"UP-{dataset_id}-3"],
            "priority": 1,
            "note": sup_res["score_formula"],
        }]
        return {
            "label": f"YOUR UPLOAD • {report.get('filename', dataset_id)}",
            "data_kind": "USER_UPLOAD",
            "vendor": match,
            "score_formula": sup_res["score_formula"],
            "recommendations": recs,
            "recent_orders": recent,
        }
