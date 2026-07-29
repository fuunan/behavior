@echo off
setlocal
cd /d "%~dp0"

echo ==================================
echo   BehaviorApp Standalone
echo ==================================
echo.

python -c "import PySide6, PySide6.QtWebEngineWidgets, cv2, pandas, numpy, scipy" 2>nul
if not errorlevel 1 goto start_app

echo Desktop dependencies are missing.
echo Run: python -m pip install -e ".[gui]"
pause
exit /b 1

:start_app
python main.py
set APP_EXIT_CODE=%ERRORLEVEL%
if "%APP_EXIT_CODE%"=="0" goto finished

echo.
echo BehaviorApp failed to start. Review the error above.
pause
exit /b %APP_EXIT_CODE%

:finished
endlocal
