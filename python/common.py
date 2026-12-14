"""Small helpers used by all Python scripts and by the backend.

* Database connection (MySQL by default, read from the .env file).
* Optional DATABASE_URL override. The automated tests use this to run the whole
  API against a temporary SQLite file, so they work on any computer without MySQL.
* Standard folder paths, so every script agrees on where files live.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override="pytest" not in sys.modules)  # .env wins over stale shell vars (keep pytest overrides)

# SCS_DATA_RAW / SCS_OUTPUTS let the automated tests use a temporary folder.
DATA_RAW = Path(os.getenv("SCS_DATA_RAW", ROOT / "data" / "raw"))
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUTS = Path(os.getenv("SCS_OUTPUTS", ROOT / "outputs"))
KNOWLEDGE_DIR = ROOT / "knowledge"


def db_settings() -> dict:
    return dict(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "supplychain_sentinel"),
    )


def _sqlite_functions(dbapi_conn, _record) -> None:
    """Give SQLite the few MySQL functions our SQL uses (tests only)."""
    def _dt(v):
        if v is None:
            return None
        return datetime.fromisoformat(str(v)[:19])

    def date_format(v, fmt):
        d = _dt(v)
        return None if d is None else d.strftime(fmt.replace("%i", "%M"))

    def year(v):
        d = _dt(v)
        return None if d is None else d.year

    dbapi_conn.create_function("DATE_FORMAT", 2, date_format)
    dbapi_conn.create_function("YEAR", 1, year)


def get_engine(with_database: bool = True):
    override = os.getenv("DATABASE_URL")
    if override:
        eng = create_engine(override, pool_pre_ping=True)
        if eng.dialect.name == "sqlite":
            event.listen(eng, "connect", _sqlite_functions)
        return eng
    s = db_settings()
    url = URL.create(
        "mysql+pymysql",
        username=s["user"],
        password=s["password"],
        host=s["host"],
        port=s["port"],
        database=s["database"] if with_database else None,
        query={"charset": "utf8mb4"},
    )
    return create_engine(url, pool_pre_ping=True)


def is_sqlite(engine) -> bool:
    return engine.dialect.name == "sqlite"


def _clean_json(o):
    """NaN / inf are not valid JSON (the browser cannot read them) -> None."""
    import math as _m
    import numpy as _np
    if isinstance(o, dict):
        return {str(k): _clean_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean_json(v) for v in o]
    if isinstance(o, (_np.integer,)):
        return int(o)
    if isinstance(o, (_np.floating, float)):
        f = float(o)
        return None if (_m.isnan(f) or _m.isinf(f)) else f
    if isinstance(o, _np.bool_):
        return bool(o)
    return o


def write_json(path, obj) -> None:
    import json as _json
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(_json.dumps(_clean_json(obj), indent=2, default=str), encoding="utf-8")
