@echo off
chcp 65001 >nul
echo Starting Instagram Auto Manager...
echo.

REM Check if Python exists
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo Python not found. Please install Python.
    pause
    exit /b 1
)

REM Activate virtual environment if exists
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

REM Start Streamlit
streamlit run app.py --server.port 8502 --browser.gatherUsageStats false

pause
