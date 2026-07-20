@echo off
cd /d "%~dp0"

echo ============================================
echo   Build Standalone EXE
echo ============================================
echo.

python -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo [INSTALL] PyInstaller...
    pip install pyinstaller -q
)

echo [BUILD] Packaging...

pyinstaller --onefile --windowed --name "BehaviorApp" --hidden-import scipy.cluster.hierarchy --hidden-import scipy.ndimage --hidden-import cv2 main.py

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed
) else (
    echo.
    echo ============================================
    echo   Build complete!
    echo   EXE: dist\BehaviorApp.exe
    echo ============================================
)

pause
