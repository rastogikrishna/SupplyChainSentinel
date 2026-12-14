@echo off
REM Runs every automatic check. Stops at the first failure.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo [1/4] Python tests (no MySQL needed)
python -m pytest || goto :fail
echo [2/4] Number checks against MySQL
python python\validate.py || goto :fail
echo [3/4] Website type check
cd frontend
call npx tsc -b || goto :fail
echo [4/4] Website build
call npm run build || goto :fail
cd ..
echo ALL CHECKS PASSED
pause
exit /b 0
:fail
echo A CHECK FAILED - read the message above.
pause
exit /b 1
