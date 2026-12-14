@echo off
REM Starts the API at http://127.0.0.1:8000  (keep this window open)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m uvicorn backend.main:app --port 8000
pause
