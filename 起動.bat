@echo off
chcp 932 > nul
cd /d "%~dp0"
title AdsPower Instagram Tool

echo ====================================
echo AdsPower Instagram Tool
echo ====================================
echo.

REM Check Python
python --version > nul 2>&1
if errorlevel 1 (
    echo [Error] Python is not installed
    echo Please install Python 3.8 or later
    echo https://www.python.org/downloads/
    echo.
    echo Check "Add Python to PATH" during installation
    pause
    exit /b 1
)

REM Check/Create virtual environment
if not exist venv (
    echo [Initial Setup] Creating virtual environment...
    echo.
    python -m venv venv
    if errorlevel 1 (
        echo [Error] Failed to create virtual environment
        pause
        exit /b 1
    )

    echo Virtual environment created
    echo.

    REM Install packages
    echo Installing packages...
    call venv\Scripts\activate.bat
    python -m pip install --upgrade pip > nul 2>&1
    pip install -r requirements.txt
    if errorlevel 1 (
        echo [Error] Failed to install packages
        pause
        exit /b 1
    )
    echo Package installation complete
    echo.
) else (
    call venv\Scripts\activate.bat
)

REM Start application
echo Starting application...
echo.
python instagram_automation.py

if errorlevel 1 (
    echo.
    echo [Error] Failed to start application
    pause
    exit /b 1
)

echo.
echo Application terminated normally
pause
