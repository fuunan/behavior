@echo off
cd /d "%~dp0"

echo ============================================
echo   Animal Behavior Analysis Platform v1.0
echo ============================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.8+
    echo Download: https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [CHECK] Installing dependencies...
pip install -r requirements.txt -q 2>nul

set "PYTHONPATH=%~dp0;%PYTHONPATH%"

echo [START] Launching...
python main.py

if errorlevel 1 (
    echo.
    echo [ERROR] Launch failed. Check console output above.
    pause
)
