# 03 — Setup on Windows (beginner guide)

You need three programs. Install them once.

| Program | Where | Check it worked (Command Prompt) |
|---|---|---|
| **Python 3.10 or newer** | https://www.python.org/downloads/ — tick **"Add python.exe to PATH"** | `py --version` |
| **Node.js LTS (20+)** | https://nodejs.org | `node --version` |
| **MySQL Community Server 8.x** (+ MySQL Workbench) | https://dev.mysql.com/downloads/installer/ | open *MySQL Workbench* and connect |

## Step 1 — MySQL
1. During the MySQL install, set a **root password** and remember it. Keep port **3306**.
2. Make sure the MySQL service is running (Windows → *Services* → `MySQL80` → Running).
3. Nothing else is needed. The script creates the database `supplychain_sentinel` by itself.
   (Optional: run `sql/00_optional_create_user.sql` in Workbench if you want a separate user instead of root.)

## Step 2 — One-time project setup
Unzip the project. Open the folder, then **double-click `setup_windows.bat`** (or run it in Command Prompt).
It creates a Python environment `.venv`, installs the Python packages and the website packages, and creates a file called `.env`.

Open `.env` in Notepad and set your MySQL details:
```
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=supplychain_sentinel
```
(No spaces around `=`, no quotes.)

Manual commands instead of the .bat file (Command Prompt, inside the project folder):
```
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd frontend
npm install
cd ..
copy .env.example .env
```

## Step 3 — Load the data, train the model, run the checks
Double-click **`run_data_pipeline.bat`** or:
```
.venv\Scripts\activate
python python\run_all.py
```
It runs 5 steps and ends with `43 of 43 checks passed.` If a step fails, it stops and shows why.
(Run again with `python python\run_all.py --reload` to empty and refill the 4 project tables.)

## Step 4 — Start the system (two windows, keep both open)
```
run_backend.bat       → API on  http://127.0.0.1:8000   (docs: http://127.0.0.1:8000/docs)
run_frontend.bat      → website on  http://localhost:5173
```
Open **http://localhost:5173** in your browser and click **OPEN DASHBOARD**. The green light "Backend + MySQL connected" must show.

## Common problems
| Message | Fix |
|---|---|
| `Access denied for user` | Wrong password in `.env`. |
| `Can't connect to MySQL server` | MySQL service not running, or wrong port. |
| Website says "Could not load data" | Backend window not running (Step 4) or pipeline (Step 3) not done. |
| `model file not found` | Run Step 3 (it trains the model). |
| Model errors after installing a different scikit-learn | Run `python python\train_model.py` again. |
| `py` not found | Re-install Python and tick "Add to PATH". |

## Features
* After Step 2, optionally download M5 and Olist: see `README.md`.
* `run_data_pipeline.bat` now runs 9 steps (about 3-5 minutes; the model lab takes the longest). Use `--quick` while developing.
* `check_all.bat` runs every automatic check.
* Optional assistant language model: set `LLM_PROVIDER` and an API key in `.env` (see `.env.example`). Without it, the assistant works in offline mode.
