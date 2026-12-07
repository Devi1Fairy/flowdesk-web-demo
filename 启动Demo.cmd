@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import flask, waitress" >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
if not exist "dist\index.html" (
    call npm ci --no-fund
    if errorlevel 1 goto failed
    call npm run build
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" serve.py
if errorlevel 1 goto failed
goto end

:failed
echo FlowDesk could not start. Check the error above and the README.
pause
:end
