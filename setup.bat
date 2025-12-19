@echo off
chcp 65001 >nul
echo Instagram Auto Manager Setup
echo.

REM Check if Python exists
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo Python not found. Please install Python.
    pause
    exit /b 1
)

echo Creating virtual environment...
python -m venv venv

echo Activating virtual environment...
call venv\Scripts\activate.bat

echo Installing dependencies...
pip install -r requirements.txt

echo.
echo Setup complete!
echo Run start.bat to launch the app.
echo.
pause
