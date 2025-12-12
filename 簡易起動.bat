@echo off
chcp 65001 > nul
cd /d "%~dp0"

REM 仮想環境があれば使用、なければグローバルPythonを使用
if exist venv (
    call venv\Scripts\activate.bat
)

python instagram_automation.py
if errorlevel 1 (
    echo.
    echo [エラー] アプリケーションの起動に失敗しました
    pause
)
