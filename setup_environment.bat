@echo off
chcp 65001 > nul
setlocal enabledelayedexpansion

echo ====================================
echo AdsPower Instagram Automation
echo 環境構築スクリプト
echo ====================================
echo.

REM Pythonが存在するか確認
echo [1/4] Pythonのバージョンを確認中...
python --version > nul 2>&1
if errorlevel 1 (
    echo.
    echo [エラー] Pythonがインストールされていません
    echo Python 3.8以上をインストールしてください
    echo ダウンロード: https://www.python.org/downloads/
    echo.
    echo インストール時に「Add Python to PATH」にチェックを入れてください
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('python --version') do set PYTHON_VERSION=%%v
echo Python %PYTHON_VERSION% が見つかりました
echo.

REM 仮想環境の作成（既存の場合はスキップ、強制再作成オプションあり）
echo [2/4] 仮想環境を確認中...
if "%1"=="--force" (
    echo 強制再作成モード：既存のvenvを削除します...
    if exist venv rmdir /s /q venv
)

if exist venv (
    echo 既存の仮想環境が見つかりました
    echo ^(再作成する場合は: setup_environment.bat --force^)
) else (
    echo 仮想環境を作成中...
    python -m venv venv
    if errorlevel 1 (
        echo [エラー] 仮想環境の作成に失敗しました
        pause
        exit /b 1
    )
    echo 仮想環境を作成しました
)
echo.

REM 仮想環境をアクティブ化
echo [3/4] 仮想環境をアクティブ化中...
call venv\Scripts\activate.bat
if errorlevel 1 (
    echo [エラー] 仮想環境のアクティブ化に失敗しました
    pause
    exit /b 1
)
echo 仮想環境をアクティブ化しました
echo.

REM パッケージをインストール
echo [4/4] 必要なパッケージをインストール中...
echo ^(初回は時間がかかる場合があります^)
echo.
python -m pip install --upgrade pip > nul 2>&1
pip install -r requirements.txt
if errorlevel 1 (
    echo [エラー] パッケージのインストールに失敗しました
    pause
    exit /b 1
)
echo.

echo ====================================
echo 環境構築が完了しました！
echo ====================================
echo.
echo 次のステップ:
echo   1. アプリ起動: 起動.bat をダブルクリック
echo   2. EXEビルド: build_exe.bat を実行
echo.
echo 他のPCへの移設方法:
echo   1. このフォルダをコピー
echo   2. 移設先でこのスクリプトを実行
echo.
pause
