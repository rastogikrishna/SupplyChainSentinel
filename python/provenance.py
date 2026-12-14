"""
Data provenance - a record of every data file used in the project.

For each file: where it came from, licence, size, rows x columns, SHA-256 hash,
whether it is REAL, DERIVED (made by our script from real data) or SYNTHETIC,
and the known limitations. Writes data/provenance.json and data/PROVENANCE.md.

Run:  python python/provenance.py          (build the record)
      python python/provenance.py check    (fail if a REAL raw file changed or is missing)

Fields marked "CONFIRM" must be checked by the project owner (for example the
exact date you downloaded a file). We never guess them.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, write_json  # noqa: E402

OUT_JSON = ROOT / "data" / "provenance.json"
OUT_MD = ROOT / "data" / "PROVENANCE.md"
OWNER_FILE = ROOT / "data" / "provenance_owner_notes.json"   # optional: download dates you type in yourself

SOURCES = {
    "dataco": dict(
        name="DataCo Smart Supply Chain for Big Data Analysis", kind="REAL",
        source_url="https://data.mendeley.com/datasets/8gx2fvg2k6", doi="10.17632/8gx2fvg2k6.5",
        citation="Constante, F., Silva, F., Pereira, A. (2019). DataCo SMART SUPPLY CHAIN FOR BIG DATA ANALYSIS. Mendeley Data, V5.",
        licence="CC BY 4.0", version="V5 (CONFIRM against the Mendeley page)", task="Shipment-delay prediction",
        target="Late_delivery_risk -> is_late (actual shipping days > scheduled days)",
        limitations=["Public teaching dataset; company is not identified.",
                     "Every First Class order is late and actual shipping days look evenly spread within each mode - possible dataset artefacts."]),
    "m5": dict(
        name="M5 Forecasting - Accuracy (Walmart)", kind="REAL",
        source_url="https://www.kaggle.com/competitions/m5-forecasting-accuracy/data", doi=None,
        citation="Makridakis, S., Spiliotis, E., Assimakopoulos, V. (2022). M5 accuracy competition: Results, findings, and conclusions. International Journal of Forecasting 38(4).",
        licence="Kaggle competition data - CONFIRM the competition rules allow your intended use", version="CONFIRM (file names list the evaluation/validation release)",
        task="Product-demand forecasting and potential shortage risk under stated stock assumptions",
        target="Daily unit sales per item and store",
        limitations=["No stock-on-hand, deliveries or stock-out labels.", "Zero sales may hide unrecorded stock-outs."]),
    "olist": dict(
        name="Brazilian E-Commerce Public Dataset by Olist", kind="REAL",
        source_url="https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce", doi=None,
        citation="Olist (2018). Brazilian E-Commerce Public Dataset by Olist. Kaggle.",
        licence="CC BY-NC-SA 4.0 (CONFIRM on the Kaggle page)", version="CONFIRM (Kaggle dataset version and download date)",
        task="Supplier (seller) shipping reliability and seller-delay prediction",
        target="Seller shipment late: order_delivered_carrier_date > shipping_limit_date",
        limitations=["One Brazilian marketplace, 2016-2018; sellers are SMEs.", "Multi-seller orders excluded; sellers anonymised."]),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def shape(path: Path) -> tuple[int | None, int | None]:
    try:
        cols = pd.read_csv(path, nrows=0, encoding="latin-1").shape[1]
        with open(path, "rb") as fh:
            rows = sum(1 for _ in fh) - 1
        return rows, cols
    except Exception:
        return None, None


def classify(rel: str) -> tuple[str, dict]:
    r = rel.replace("\\", "/")
    if r.startswith("data/raw/DataCo") or r.startswith("data/raw/DescriptionDataCo"):
        return "REAL", SOURCES["dataco"]
    if r.startswith("data/raw/m5/"):
        return "REAL", SOURCES["m5"]
    if r.startswith("data/raw/olist/"):
        return "REAL", SOURCES["olist"]
    if r == "data/processed/shipments_sample.csv":
        return "DERIVED", dict(SOURCES["dataco"], derived_by="python/prepare_shipments.py (one row per order, cancelled removed, random sample of 10,000, seed 42)")
    if r.startswith("data/uploads/"):
        return "USER_UPLOAD", dict(name="User upload", licence="User uploaded CSV", task="Uploaded dataset analysis")
    return "UNKNOWN", dict(name="Unclassified file - check before use")


def build() -> dict:
    owner = json.loads(OWNER_FILE.read_text(encoding="utf-8")) if OWNER_FILE.exists() else {}
    files = []
    for folder in ("data/raw", "data/processed", "data/uploads"):
        for p in sorted((ROOT / folder).rglob("*.csv")):
            rel = p.relative_to(ROOT).as_posix()
            kind, meta = classify(rel)
            rows, cols = shape(p)
            files.append(dict(path=rel, kind=kind, sha256=sha256(p), bytes=p.stat().st_size, rows=rows, columns=cols,
                              download_date=owner.get(rel, {}).get("download_date", "CONFIRM - not recorded yet"),
                              **{k: v for k, v in meta.items() if k != "kind"}))
    rec = dict(generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), files=files,
               rule="Only REAL and DERIVED files are used for training, testing and baseline results.",
               modules={k: dict(name=v["name"], task=v["task"], licence=v["licence"]) for k, v in SOURCES.items()},
               not_linked="The three datasets come from different organisations. They share no company, product, "
                          "supplier or order identifiers and are never joined.")
    return rec


def to_markdown(rec: dict) -> str:
    lines = ["# Data provenance (generated by python/provenance.py)", "", f"Generated: {rec['generated_at']}", "",
             rec["rule"], "", rec["not_linked"], "", "| File | Kind | Rows x Cols | Licence | SHA-256 (first 12) | Download date |",
             "|---|---|---|---|---|---|"]
    for f in rec["files"]:
        lines.append(f"| `{f['path']}` | {f['kind']} | {f.get('rows')} x {f.get('columns')} | {f.get('licence', '-')} | "
                     f"{f['sha256'][:12]} | {f['download_date']} |")
    lines += ["", "## Sources", ""]
    for k, s in SOURCES.items():
        lines += [f"### {s['name']}", f"* Task: {s['task']}", f"* Source: {s['source_url']}", f"* Licence: {s['licence']}",
                  f"* Citation: {s['citation']}", f"* Target: {s['target']}"] + [f"* Limitation: {x}" for x in s["limitations"]] + [""]
    lines += ["To record download dates, create `data/provenance_owner_notes.json` like:",
              '`{"data/raw/m5/calendar.csv": {"download_date": "2026-12-06"}}` and run this script again.']
    return "\n".join(lines) + "\n"


def check() -> int:
    if not OUT_JSON.exists():
        print("No provenance.json yet. Run: python python/provenance.py")
        return 1
    rec = json.loads(OUT_JSON.read_text(encoding="utf-8"))
    bad = 0
    for f in rec["files"]:
        if f["kind"] != "REAL":
            continue
        p = ROOT / f["path"]
        if not p.exists():
            print(f"MISSING  {f['path']}")
            bad += 1
        elif sha256(p) != f["sha256"]:
            print(f"CHANGED  {f['path']}")
            bad += 1
        else:
            print(f"OK       {f['path']}")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        sys.exit(check())
    r = build()
    write_json(OUT_JSON, r)
    OUT_MD.write_text(to_markdown(r), encoding="utf-8")
    print(f"Provenance written for {len(r['files'])} files -> data/provenance.json, data/PROVENANCE.md")
