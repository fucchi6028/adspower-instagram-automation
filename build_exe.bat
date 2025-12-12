@echo off
chcp 65001 > nul
cd /d "%~dp0"

echo ====================================
echo AdsPower Instagram Automation
echo EXEビルドスクリプト
echo ====================================
echo.

REM 仮想環境があれば使用
if exist venv (
    call venv\Scripts\activate.bat
)

echo [1/3] 古いビルドファイルを削除中...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist *.spec del /q *.spec 2>nul
echo 完了
echo.

echo [2/3] PyInstallerでEXEをビルド中...
echo ^(数分かかる場合があります^)
echo.

pyinstaller --onefile ^
    --windowed ^
    --name "AdsPower_Instagram_Automation" ^
    --icon=NONE ^
    instagram_automation.py

if errorlevel 1 (
    echo.
    echo [エラー] ビルドに失敗しました
    echo PyInstallerがインストールされているか確認: pip install pyinstaller
    pause
    exit /b 1
)

echo.
echo [3/3] ビルド完了！
echo.
echo ====================================
echo EXEファイルの場所:
echo   dist\AdsPower_Instagram_Automation.exe
echo ====================================
echo.
echo 配布に必要なファイル:
echo   - dist\AdsPower_Instagram_Automation.exe
echo   - settings.json （初回起動時に自動生成）
echo   - Excelファイル（リール視聴用・フォロー用）
echo   - credentials.json （スプレッドシート連携を使う場合）
echo.
pause
