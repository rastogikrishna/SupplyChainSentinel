# SupplyChain Sentinel

**AI-assisted supply chain early-warning and decision-support dashboard.**

SupplyChain Sentinel helps logistics and operations teams identify late shipments, stockout risks, and unreliable suppliers early. Rather than showing an opaque risk score alone, every flagged order, SKU, or supplier displays **what is at risk, why (SHAP / rule drivers), how reliable the estimate is (calibration and conformal prediction sets), supporting evidence (grounded RAG assistant), and an auditable decision workflow (Accept / Reject / Modify saved to MySQL).**

---

## Screenshots

**Overview**: key numbers, module status and the 5-step workflow
![Overview](docs/overview.png)

**Shipments**: orders ranked by late-delivery risk, with the reasons behind each score
![Shipments](docs/shipments.png)

**Model Lab**: models compared on a time-based test split against simple baselines
![Model Lab](docs/model-lab.png)

**Assistant**: answers grounded in the project's own results, with citations
![Assistant](docs/assistant.png)

---

## Key Features

- **Shipment Delay Prediction & Explainability**: Compares multiple models (Dummy, Shipping-Mode Rule, Logistic Regression, Random Forest, Gradient Boosting, XGBoost) with calibrated probabilities, conformal prediction sets, and exact SHAP attributions.
- **Inventory Shortage & Reorder Planning**: Tracks days of stock cover (`stock_on_hand / avg_daily_demand`), Critical/Reorder/OK status when lead times are present, and live demand/delay stress simulations.
- **Supplier Reliability Scorecards**: Scores vendor on-time delivery, fulfillment rate, and delay severity with clickable per-vendor drilldowns and historical transaction inspection.
- **Bring Your Own CSV (Upload Engine)**: Upload any CSV from the dashboard header. Column aliases map automatically, missing columns degrade gracefully to `"—"` or `"Not in this file"` with no fabricated defaults, and an on-the-fly ML pipeline trains and scores orders when late outcomes and sufficient rows exist (falling back to a shipping-mode + region rule otherwise).
- **Grounded Operations Assistant**: Answers questions using retrieved knowledge cards, live database/upload facts, predictions, and business rules with citation verification (`[F#]`, `[P#]`, `[D#]`, `[R#]`), automatic abstention when evidence is missing, offline mode, and optional Gemini / OpenAI / Anthropic / Ollama LLM integration.
- **Decision Log**: Records manager decisions (`accepted`, `rejected`, `modified`) in MySQL scoped per dataset (`builtin` or `<dataset_id>`).

---

## Tech Stack

- **Frontend**: React, TypeScript, Vite, Tailwind CSS, Framer Motion, Lucide Icons
- **Backend API**: Python 3.10+, FastAPI, SQLAlchemy, PyMySQL, Pydantic
- **ML & Data**: Pandas, NumPy, scikit-learn, XGBoost, SHAP, joblib
- **Database**: MySQL 8 (SQLite used automatically during offline `pytest` runs)

---

## Quick Start

### Prerequisites
- Python **3.10+**
- Node.js **20+** and npm
- MySQL **8.x** running locally

### Option A — Windows One-Click Setup

See [docs/03_SETUP_WINDOWS.md](docs/03_SETUP_WINDOWS.md) for full Windows details.

1. Double-click `setup_windows.bat` to create `.venv`, install Python & frontend packages, and copy `.env.example` to `.env`.
2. Edit `.env` and set your `DB_PASSWORD` (plus optional `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=...`).
3. Download the three public datasets into `data/raw/` (see **Getting the Datasets** below), then run `run_data_pipeline.bat` to load MySQL, train models, build cards, and run checks.
4. Start the servers with `run_backend.bat` and `run_frontend.bat`, then open `http://localhost:5173`.
5. Run `check_all.bat` at any time to verify tests, validation checks, TypeScript, and Vite build.

### Option B — Manual CLI Commands

```bash
# 1. Python environment
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 2. Frontend dependencies
cd frontend
npm install
cd ..

# 3. Configure environment
cp .env.example .env
# Edit .env and add DB_PASSWORD (and optional LLM_PROVIDER / API key)

# 4. Run pipeline after placing raw CSVs in data/raw/
python python/run_all.py

# 5. Start backend & frontend in separate terminals
uvicorn backend.main:app --port 8000
cd frontend && npm run dev
```

Open `http://localhost:5173`. Even before downloading the full raw datasets, you can explore built-in sample/saved outputs or upload your own CSV directly in the UI.

---

## Getting the Datasets

> **Important:** Raw datasets are **not included** in this repository due to file size and licensing restrictions. Each dataset remains under its original licence — notably **Olist is CC BY-NC-SA 4.0 (Non-Commercial)**. Check each source page before using the data.

| Module | Dataset | Target Folder | Licence & Download Link |
|---|---|---|---|
| **Shipments** | **DataCo Smart Supply Chain** | `data/raw/` (`DataCoSupplyChainDataset.csv`) | **CC BY 4.0** — [Mendeley Data](https://data.mendeley.com/datasets/8gx2fvg2k6/5) |
| **Inventory** | **M5 Forecasting (Walmart)** | `data/raw/m5/` (`calendar.csv`, `sell_prices.csv`, `sales_train_evaluation.csv`) | **Kaggle Competition Rules** — [Kaggle M5 Data](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data) |
| **Suppliers** | **Olist Brazilian E-Commerce** | `data/raw/olist/` (`olist_orders_dataset.csv`, `olist_order_items_dataset.csv`, `olist_sellers_dataset.csv`, optional `olist_products_dataset.csv`, `olist_customers_dataset.csv`) | **CC BY-NC-SA 4.0 (Non-Commercial)** — [Kaggle Olist Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) |

Note: DataCo, M5, and Olist come from separate organisations with no shared entity IDs and are never joined together. Note also that M5 contains daily unit sales but no stock-on-hand records; shortage indicators use the stated stock-cover assumption in the UI.

After placing the CSVs in `data/raw/`, rebuild all artefacts with:

```bash
python python/run_all.py
```

---

## Uploading Your Own CSV

Click **Upload CSV** in the top bar of the dashboard to analyze any supply chain dataset. Missing columns are never filled with fabricated defaults — missing values display as `—` or `Not in this file`, and modules requiring absent columns display the exact columns needed.

Supported column aliases (case-insensitive; spaces/underscores ignored):

- **Shipments**:
  - Order ID: `order_id`, `order id`, `order_number`, `ord_id`, `id`, `order`
  - Order Date: `order_date`, `order date`, `date`, `order_timestamp`, `order_time`
  - Shipping Mode: `shipping_mode`, `shipping mode`, `ship_mode`, `delivery_mode`, `mode`
  - Scheduled Days: `scheduled_days`, `days for shipment (scheduled)`, `promised_days`, `sched_days`, `scheduled_shipping_days`
  - Actual Days: `actual_days`, `days for shipping (real)`, `real_days`, `delivery_days`, `actual_shipping_days`
  - Late Flag: `is_late`, `late_delivery_risk`, `late`, `is_delayed`, `delay_flag` *(or automatically derived from `actual_days > scheduled_days`)*
  - Location & Order Details: `market` (`sales_market`, `region_market`, `destination_market`), `order_region` (`region`, `destination_region`), `order_country` (`country`, `destination_country`), `customer_segment` (`segment`), `payment_type` (`payment_method`, `payment`, `type`), `total_quantity` (`quantity`, `units`, `qty`, `order_qty`), `order_sales` (`sales`, `revenue`, `order_value`, `amount`, `order_amount`), `discount_rate` (`avg_discount_rate`, `order item discount rate`, `discount`)
- **Suppliers**:
  - Supplier: `supplier`, `supplier_name`, `vendor`, `vendor_name`, `supplier_id`
  - Lead Time & Delays: `supplier_promised_days` (`promised_lead_days`, `promised_lead_time`, `contract_lead_time`), `supplier_actual_lead_days` (`actual_lead_days`, `lead_time_days`, `lead_days`, `lead_time`), `supplier_delay_days` (`days_late`, `delay_days`, `lead_delay`)
  - Quantities: `supplier_qty_ordered` (`qty_ordered`, `quantity_ordered`, `ordered_quantity`, `po_quantity_ordered`), `supplier_qty_received` (`qty_received`, `quantity_received`, `received_quantity`, `po_quantity_received`), `po_id` (`purchase_order`, `po_number`, `po`)
- **Inventory** *(requires SKU/product plus both stock on hand and average daily demand)*:
  - Item / Product: `sku_id` (`product_id`, `sku`, `item_id`, `product_code`), `product_name` (`product`, `item_name`, `description`, `product_title`), `category` (`product_category`, `item_category`), `warehouse` (`warehouse_name`, `facility`, `storage_location`)
  - Stock & Demand: `stock_on_hand` (`stock`, `current_stock`, `inventory_level`, `stock_level`, `on_hand`), `avg_daily_demand` (`daily_demand`, `demand_rate`, `daily_sales`, `demand`), `safety_days` (`safety_stock_days`, `buffer_days`), `unit_cost` (`cost`, `cost_per_unit`, `unit_price`, `price`)

---

## How the Models Are Evaluated

1. **Zero After-Delivery Leakage**: Models only use order-time features (`shipping_mode`, `scheduled_days`, `market`, `order_region`, order value, quantity, payment type, calendar timing). Post-delivery fields such as `actual_days`, `delivery_status`, or realized delays are strictly excluded from model inputs.
2. **Time-Based Train / Validation / Test Split**: Orders are sorted chronologically (`train < calibration/validation < threshold/validation < held-out test`) so models are evaluated strictly on future orders unseen during training (uploaded CSVs also use a chronological 75% / 25% split whenever a parseable `order_date` exists, falling back to a stratified split otherwise).
3. **Calibration & Conformal Uncertainty**: Probabilities are calibrated on a held-out validation slice and paired with split-conformal prediction sets (`late`, `on_time`, `uncertain`) to communicate confidence honestly.
4. **Rule & Dummy Baselines**: Every ML model is benchmarked directly against a most-frequent baseline and a simple shipping-mode historical rule.

---

## Assistant Configuration (Optional)

The Assistant runs completely offline out of the box using citation-checked evidence synthesis. To enable an LLM (while preserving citation verification and abstention):

- **Google Gemini**: set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=...` in `.env`
- **Anthropic / OpenAI / Ollama**: see `.env.example` for supported environment variables

Run `python python/eval_rag.py` to evaluate groundedness and with-RAG vs without-RAG behaviour.

---

## Verification

Run the automated test suite and integrity checks:

```bash
pytest
python python/validate.py
cd frontend && npm run build
```

All `pytest` checks run against a temporary SQLite copy and schema fixtures — MySQL is not required for CI tests.

---

## Project Structure

- `frontend/` — React + TypeScript + Vite dashboard
- `backend/` — FastAPI server (`main.py`, `v3_api.py`), decision log, RAG assistant, and analytics services
- `python/` — Data preparation, MySQL loader, model training, forecasting, provenance, validation, and CSV upload engine (`dataset_engine.py`)
- `knowledge/` — Markdown reference cards and RAG evaluation questions
- `sql/` — MySQL schema (`01_schema.sql`) and analytical views (`02_views.sql`)
- `outputs/` — Saved model artifacts, metrics, SHAP explanations, and evaluation outputs
- `tests/` — Pytest suite covering no-leakage rules, API endpoints, upload guards, and decision isolation
- `docs/` — Windows setup instructions ([03_SETUP_WINDOWS.md](docs/03_SETUP_WINDOWS.md))

---

## Dataset Licences

Public datasets (DataCo, M5 Walmart, Olist) are **not** included in this repository and keep their own original licences (Olist is CC BY-NC-SA 4.0: non-commercial).
