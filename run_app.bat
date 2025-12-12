@echo off
chcp 65001 > nul
cd /d "%~dp0"

echo ====================================
echo AdsPower Instagram Automation
echo ====================================
echo.

REM 仮想環境の確認
if not exist venv (
    echo [エラー] 仮想環境が見つかりません
    echo setup_environment.bat を先に実行してください
    echo.
    echo または「起動.bat」を使用すると自動セットアップされます
    pause
    exit /b 1
)

call venv\Scripts\activate.bat
echo アプリケーションを起動中...
echo.
python instagram_automation.py

if errorlevel 1 (
    echo.
    echo [エラー] アプリケーションの起動に失敗しました
    pause
)
