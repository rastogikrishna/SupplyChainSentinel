@echo off
REM Prepares data, loads MySQL, trains and evaluates every module, then checks the numbers.
REM Add --reload to refill the shipments tables. M5 / Olist steps are skipped until their data is downloaded.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python python\run_all.py %*
pause
