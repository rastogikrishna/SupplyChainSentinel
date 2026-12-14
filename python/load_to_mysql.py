"""
Step 2 - Load the prepared shipments into MySQL and create the tables and views.

What it does:
  1. Creates the database  supplychain_sentinel  (if it does not exist)
  2. Creates the tables (shipments, shipment_risk_scores, decision_log) from sql/01_schema.sql
     and adds any NEW columns that an older database is missing (never removes anything)
  3. Loads data/processed/shipments_sample.csv (real DataCo orders)
  4. Creates the SQL views from sql/02_views.sql (and removes the old synthetic views)

Safety:
  * If the shipments table already has data, the script STOPS and tells you.
    Add  --reload  to empty and refill ONLY shipments + shipment_risk_scores.
  * The decision log (human decisions) is NEVER emptied by this script.
  * It never drops tables or databases. Old synthetic tables are left untouched.

Run:  python python/load_to_mysql.py
      python python/load_to_mysql.py --reload
"""
import argparse
import re
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import inspect, text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, db_settings, get_engine  # noqa: E402

SQL_DIR = ROOT / "sql"
DATA_DIR = ROOT / "data" / "processed"
DEFAULT_DB = "supplychain_sentinel"
OLD_SYNTHETIC_VIEWS = ("vw_inventory_kpis", "vw_inventory_status", "vw_supplier_performance")
NEW_SCORE_COLUMNS = (("raw_probability", "DECIMAL(6,4) NULL"), ("prediction_set", "VARCHAR(12) NULL"),
                     ("top_factor", "VARCHAR(80) NULL"))


def run_sql_file(conn, path: Path, db_name: str) -> int:
    """Run every statement in a .sql file (comment lines removed, db name replaced)."""
    sql = path.read_text(encoding="utf-8").replace(DEFAULT_DB, db_name)
    sql = "\n".join(line for line in sql.splitlines() if not line.strip().startswith("--"))
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    for stmt in statements:
        conn.execute(text(stmt))
    return len(statements)


def ensure_score_columns(conn) -> list[str]:
    """Older databases (v2) lack the new score columns. Add them; never drop anything."""
    cols = {c["name"] for c in inspect(conn).get_columns("shipment_risk_scores")}
    added = []
    for col, typ in NEW_SCORE_COLUMNS:
        if col not in cols:
            conn.execute(text(f"ALTER TABLE shipment_risk_scores ADD COLUMN {col} {typ}"))
            added.append(col)
    return added


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reload", action="store_true", help="empty and refill shipments + scores")
    args = parser.parse_args()

    db = db_settings()["database"]
    if not re.fullmatch(r"[A-Za-z0-9_]+", db):
        sys.exit(f"DB_NAME '{db}' has unusual characters. Use letters, numbers and _ only.")
    if not (DATA_DIR / "shipments_sample.csv").exists():
        sys.exit(f"Missing {DATA_DIR / 'shipments_sample.csv'}. Run prepare_shipments.py first.")

    engine0 = get_engine(with_database=False)
    with engine0.begin() as conn:
        conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    engine = get_engine()
    with engine.begin() as conn:
        n = run_sql_file(conn, SQL_DIR / "01_schema.sql", db)
        added = ensure_score_columns(conn)
        print(f"Schema ready ({n} statements).{' Added columns: ' + ', '.join(added) if added else ''}")
        for v in OLD_SYNTHETIC_VIEWS:
            conn.execute(text(f"DROP VIEW IF EXISTS `{v}`"))

    with engine.begin() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM shipments")).scalar()
        if count:
            if not args.reload:
                print(f"shipments already contains {count:,} rows. Nothing was changed. "
                      "Use  --reload  to empty and refill shipments + scores.")
                run_sql_file(conn, SQL_DIR / "02_views.sql", db)
                print("Views refreshed.")
                return
            conn.execute(text("DELETE FROM shipment_risk_scores"))
            conn.execute(text("DELETE FROM shipments"))
            print("Old rows removed from shipments + shipment_risk_scores (--reload). decision_log kept.")

    ship = pd.read_csv(DATA_DIR / "shipments_sample.csv")
    with engine.begin() as conn:
        ship.to_sql("shipments", conn, if_exists="append", index=False, chunksize=2000)
        run_sql_file(conn, SQL_DIR / "02_views.sql", db)
    with engine.connect() as conn:
        print(f"  shipments {conn.execute(text('SELECT COUNT(*) FROM shipments')).scalar():>7,} rows")
    print("Views created. Database is ready.")


if __name__ == "__main__":
    main()
