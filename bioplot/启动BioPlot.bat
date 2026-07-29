@echo off
chcp 65001 >nul
title BioPlot — 科研绘图平台

echo ========================================
echo   BioPlot v0.1 — 科研绘图平台
echo   对标 GraphPad Prism
echo ========================================
echo.

cd /d "%~dp0.."

echo [检查] Python 环境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3.10+
    pause
    exit /b 1
)

echo [检查] 依赖包...
python -c "import PySide6,matplotlib,pandas,numpy" >nul 2>&1
if %errorlevel% neq 0 (
    echo [安装] 正在安装缺失依赖...
    pip install PySide6 matplotlib pandas numpy scipy openpyxl
)

echo [启动] BioPlot...
echo.
python -m bioplot.main

if %errorlevel% neq 0 (
    echo.
    echo [错误] 启动失败，请检查上方错误信息
    pause
)
