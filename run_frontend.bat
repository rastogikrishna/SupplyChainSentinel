@echo off
REM Starts the website at http://localhost:5173  (keep this window open)
cd /d "%~dp0frontend"
call npm run dev
pause
