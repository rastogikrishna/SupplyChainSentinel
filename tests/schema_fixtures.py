"""
TEST-ONLY schema fixtures.

These functions write tiny RANDOM files that have the same column layout as the
real M5 and Olist downloads. They exist only so the automated tests can check
that the code runs. They are written to a temporary folder during the tests,
are never saved in data/, and are never used for any model evaluation result.
"""
from pathlib import Path

import numpy as np
import pandas as pd


def make_m5(folder: Path, days: int = 420, items: int = 20, seed: int = 0) -> None:
    rng = np.random.default_rng(seed)
    folder.mkdir(parents=True, exist_ok=True)
    dates = pd.date_range("2014-01-01", periods=days + 28, freq="D")
    cal = pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"), "wm_yr_wk": 11101 + np.arange(len(dates)) // 7,
        "weekday": dates.day_name(), "wday": (dates.day_of_week + 2) % 7 + 1, "month": dates.month, "year": dates.year,
        "d": [f"d_{i + 1}" for i in range(len(dates))],
        "event_name_1": np.where(rng.random(len(dates)) < 0.03, "Event", None), "event_type_1": None,
        "event_name_2": None, "event_type_2": None,
        "snap_CA": (rng.random(len(dates)) < 0.3).astype(int), "snap_TX": 0, "snap_WI": 0,
    })
    cal.to_csv(folder / "calendar.csv", index=False)
    rows, prices = [], []
    for store, state in (("CA_1", "CA"), ("TX_1", "TX")):
        for k in range(items):
            item = f"FOODS_1_{k:03d}"
            lam = rng.uniform(0.5, 8) * (1 + 0.3 * np.sin(np.arange(days) * 2 * np.pi / 7))
            y = rng.poisson(lam)
            rows.append([f"{item}_{store}_evaluation", item, "FOODS_1", "FOODS", store, state, *y])
            for w in cal["wm_yr_wk"].unique():
                prices.append([store, item, w, round(rng.uniform(1, 5), 2)])
    cols = ["id", "item_id", "dept_id", "cat_id", "store_id", "state_id"] + [f"d_{i + 1}" for i in range(days)]
    pd.DataFrame(rows, columns=cols).to_csv(folder / "sales_train_evaluation.csv", index=False)
    pd.DataFrame(prices, columns=["store_id", "item_id", "wm_yr_wk", "sell_price"]).to_csv(folder / "sell_prices.csv", index=False)


def make_olist(folder: Path, n_orders: int = 3000, n_sellers: int = 40, seed: int = 0) -> None:
    """Random files with the Olist column layout (TEST ONLY)."""
    rng = np.random.default_rng(seed)
    folder.mkdir(parents=True, exist_ok=True)
    sellers = [f"{rng.integers(0, 16**12):012x}{k:020d}" for k in range(n_sellers)]
    states = ["SP", "RJ", "MG", "PR", "SC"]
    pd.DataFrame({"seller_id": sellers, "seller_zip_code_prefix": rng.integers(10000, 99999, n_sellers),
                  "seller_city": rng.choice(["sao paulo", "curitiba", "rio de janeiro"], n_sellers),
                  "seller_state": rng.choice(states, n_sellers)}).to_csv(folder / "olist_sellers_dataset.csv", index=False)
    order_ids = [f"o{k:031d}" for k in range(n_orders)]
    cust_ids = [f"c{k:031d}" for k in range(n_orders)]
    purchase = pd.Timestamp("2017-01-01") + pd.to_timedelta(np.sort(rng.integers(0, 600 * 24, n_orders)), unit="h")
    limit = purchase + pd.to_timedelta(rng.integers(48, 150, n_orders), unit="h")
    carrier = limit + pd.to_timedelta(rng.integers(-100, 40, n_orders), unit="h")
    est = purchase + pd.to_timedelta(rng.integers(10, 30, n_orders), unit="D")
    delivered = carrier + pd.to_timedelta(rng.integers(2, 25, n_orders), unit="D")
    status = np.where(rng.random(n_orders) < 0.97, "delivered", "canceled")
    f = lambda s: pd.Series(s).dt.strftime("%Y-%m-%d %H:%M:%S")
    pd.DataFrame({"order_id": order_ids, "customer_id": cust_ids, "order_status": status,
                  "order_purchase_timestamp": f(purchase), "order_approved_at": f(purchase),
                  "order_delivered_carrier_date": f(carrier), "order_delivered_customer_date": f(delivered),
                  "order_estimated_delivery_date": f(est)}).to_csv(folder / "olist_orders_dataset.csv", index=False)
    rows = []
    products = [f"p{k:031d}" for k in range(200)]
    for i, oid in enumerate(order_ids):
        s = sellers[rng.integers(0, n_sellers)]
        for j in range(1 + int(rng.random() < 0.1)):
            rows.append([oid, j + 1, products[rng.integers(0, 200)], s, f(pd.DatetimeIndex([limit[i]]))[0],
                         round(rng.uniform(10, 500), 2), round(rng.uniform(5, 60), 2)])
    rows.append([order_ids[0], 3, products[0], sellers[1], f(pd.DatetimeIndex([limit[0]]))[0], 10.0, 5.0])  # a 2-seller order
    pd.DataFrame(rows, columns=["order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date", "price",
                                "freight_value"]).to_csv(folder / "olist_order_items_dataset.csv", index=False)
    pd.DataFrame({"product_id": products, "product_category_name": rng.choice(["beleza_saude", "esporte_lazer", "moveis"], 200),
                  "product_weight_g": rng.integers(100, 5000, 200)}).to_csv(folder / "olist_products_dataset.csv", index=False)
    pd.DataFrame({"customer_id": cust_ids, "customer_state": rng.choice(states, n_orders)}).to_csv(folder / "olist_customers_dataset.csv", index=False)
