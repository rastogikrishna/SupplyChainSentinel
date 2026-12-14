"""
Step 1 - Prepare the SHIPMENT dataset (real public data: DataCo).

What this script does (Pandas):
  1. Reads only the columns we need from the big DataCo CSV (53 columns -> 14).
  2. Turns "one row per order ITEM" into "one row per ORDER"
     (the delivery columns are identical for every item of the same order).
  3. Removes orders whose shipping was cancelled (they never travelled, so
     "late or not" has no meaning for them).
  4. Takes a random sample of 10,000 orders (fixed seed, so it is repeatable).
  5. Saves  data/processed/shipments_sample.csv  and a short data-quality report.

The original file in data/raw/ is only READ. It is never changed.

Run:  python python/prepare_shipments.py
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "DataCoSupplyChainDataset.csv"
OUT = ROOT / "data" / "processed" / "shipments_sample.csv"
REPORT = ROOT / "outputs" / "shipments_data_quality.txt"

SAMPLE_SIZE = 10_000
SEED = 42

# Only the columns we really use. Customer names, e-mails, passwords, street
# addresses and product images are NOT loaded at all (privacy + simplicity).
USE_COLS = {
    "Order Id": "order_id",
    "order date (DateOrders)": "order_date",
    "Shipping Mode": "shipping_mode",
    "Days for shipment (scheduled)": "scheduled_days",
    "Days for shipping (real)": "actual_days",
    "Late_delivery_risk": "is_late",
    "Delivery Status": "delivery_status",
    "Market": "market",
    "Order Region": "order_region",
    "Order Country": "order_country",
    "Customer Segment": "customer_segment",
    "Type": "payment_type",
    "Order Item Quantity": "quantity",
    "Sales": "sales",
    "Order Item Discount Rate": "discount_rate",
}


def aggregate_orders(df: pd.DataFrame) -> pd.DataFrame:
    """One row per ORDER. Delivery columns are the same for all items of one order
    (checked in the audit); quantity / sales / discount are summed or averaged."""
    return (
        df.groupby("order_id")
        .agg(
            order_date=("order_date", "first"),
            shipping_mode=("shipping_mode", "first"),
            scheduled_days=("scheduled_days", "first"),
            actual_days=("actual_days", "first"),
            is_late=("is_late", "first"),
            delivery_status=("delivery_status", "first"),
            market=("market", "first"),
            order_region=("order_region", "first"),
            order_country=("order_country", "first"),
            customer_segment=("customer_segment", "first"),
            payment_type=("payment_type", "first"),
            items_in_order=("quantity", "size"),
            total_quantity=("quantity", "sum"),
            order_sales=("sales", "sum"),
            avg_discount_rate=("discount_rate", "mean"),
        )
        .reset_index()
    )


def main() -> None:
    lines = []

    def log(msg: str) -> None:
        print(msg)
        lines.append(msg)

    df = pd.read_csv(RAW, encoding="latin-1", usecols=list(USE_COLS))
    df = df.rename(columns=USE_COLS)
    log(f"Rows read from raw file (order items): {len(df):,}")

    df["order_date"] = pd.to_datetime(df["order_date"], format="%m/%d/%Y %H:%M")

    per_order = aggregate_orders(df)
    log(f"Orders (1 row per order): {len(per_order):,}")

    cancelled = per_order["delivery_status"].eq("Shipping canceled")
    log(f"Orders with cancelled shipping removed: {cancelled.sum():,}")
    per_order = per_order[~cancelled].copy()

    # ---- basic quality checks ------------------------------------------
    log(f"Missing values in kept orders: {int(per_order.isna().sum().sum())}")
    log(f"Duplicate order ids: {int(per_order['order_id'].duplicated().sum())}")
    check = (per_order["actual_days"] > per_order["scheduled_days"]).astype(int)
    mismatch = int((check != per_order["is_late"]).sum())
    log(f"Orders where is_late disagrees with (actual_days > scheduled_days): {mismatch:,}")

    sample = per_order.sample(n=SAMPLE_SIZE, random_state=SEED).sort_values("order_date")
    sample["order_date"] = sample["order_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
    sample["avg_discount_rate"] = sample["avg_discount_rate"].round(4)
    sample["order_sales"] = sample["order_sales"].round(2)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    sample.to_csv(OUT, index=False)

    log(f"\nSample size: {len(sample):,} orders (seed={SEED})")
    log(f"Date range: {sample['order_date'].min()}  ->  {sample['order_date'].max()}")
    log(f"Late-delivery rate in sample: {sample['is_late'].mean():.1%}")
    log(f"Late-delivery rate in all kept orders: {per_order['is_late'].mean():.1%}")
    log(f"Saved: {OUT}")
    REPORT.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
