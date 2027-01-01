@echo off
setlocal
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
    echo Missing backend environment. See README.md for installation steps.
    pause
    exit /b 1
)
"backend\.venv\Scripts\python.exe" "scripts\run_local.py" %*
if errorlevel 1 (
    pause
    exit /b 1
)
