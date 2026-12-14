"""
Runs the whole data pipeline in the right order:
  1. prepare_shipments.py   DataCo -> 10,000-order sample (real data)
  2. load_to_mysql.py       tables + views + decision log in MySQL
  3. train_model.py         model lab: 6 approaches, calibration, SHAP, experiments (2-4 min)
  4. m5_forecast.py         M5 demand forecast + shortage risk   (skipped if M5 not downloaded)
  5. supplier_olist.py      Olist seller scores + delay model     (skipped if Olist not downloaded)
  6. rag.py                 result cards for the assistant's knowledge base
  7. provenance.py          data provenance record
  8. eval_rag.py            assistant retrieval evaluation
  9. validate.py            checks every important number

Run:  python python/run_all.py            (first time)
      python python/run_all.py --reload   (empty and refill shipments + scores; decisions are kept)
      python python/run_all.py --quick    (skip the slower robustness checks while developing)
"""
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
reload_flag = ["--reload"] if "--reload" in sys.argv else []
quick_flag = ["--quick"] if "--quick" in sys.argv else []
steps = [
    ("prepare_shipments.py", []),
    ("load_to_mysql.py", reload_flag),
    ("train_model.py", quick_flag),
    ("m5_forecast.py", []),
    ("supplier_olist.py", []),
    ("rag.py", []),
    ("provenance.py", []),
    ("eval_rag.py", []),
    ("validate.py", []),
]
for i, (script, args) in enumerate(steps, 1):
    print(f"\n===== STEP {i} of {len(steps)}: {script} =====")
    code = subprocess.call([sys.executable, str(here / script), *args])
    if code != 0:
        sys.exit(f"\nSTEP {i} ({script}) failed. Read the message above. Nothing after it was run.")
print("\nAll steps finished. Now start the backend (run_backend.bat) and the website (run_frontend.bat).")
