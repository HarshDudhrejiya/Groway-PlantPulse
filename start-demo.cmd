@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  python -m venv .venv
  if errorlevel 1 goto failed
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Open http://127.0.0.1:5000 once the demo has started.
.venv\Scripts\python.exe demo.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Setup or startup failed. See README.md for manual setup.
pause
exit /b 1
