@echo off
REM ONE-TIME SETUP (Windows). Double-click or run in Command Prompt from this folder.
cd /d "%~dp0"
echo === 1/3 Creating Python virtual environment (.venv) ===
py -3 -m venv .venv || (echo Python not found. Install Python 3.10+ from python.org and tick "Add to PATH". & pause & exit /b 1)
echo === 2/3 Installing Python packages ===
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || (echo Package install failed. & pause & exit /b 1)
echo === 3/3 Installing website packages (needs Node.js 20+) ===
cd frontend
call npm install || (echo npm install failed. Install Node.js LTS from nodejs.org. & pause & exit /b 1)
cd ..
if not exist .env copy .env.example .env
echo.
echo Setup finished. NEXT: open .env in Notepad and type your MySQL password after DB_PASSWORD=
pause
