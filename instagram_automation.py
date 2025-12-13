import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import requests
import json
from typing import List, Dict, Optional
import os
import random
import time
import threading
# concurrent.futuresは不使用（バッチ方式に変更）
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
import openpyxl
import gspread
from google.oauth2.service_account import Credentials

class GoogleSheetsManager:
    """Googleスプレッドシート管理クラス"""

    def __init__(self, credentials_file='credentials.json'):
        """
        初期化
        Args:
            credentials_file: サービスアカウントキーファイルのパス
        """
        self.credentials_file = credentials_file
        self.client = None
        self._initialize_client()

    def _initialize_client(self):
        """Google Sheets APIクライアントを初期化"""
        try:
            # credentials.jsonがない場合は警告のみ表示（アプリは起動）
            if not os.path.exists(self.credentials_file):
                print(f"[WARNING] 認証ファイルが見つかりません: {self.credentials_file}")
                print(f"  スプレッドシート機能を使用する場合は、GOOGLE_SHEETS_SETUP.mdを参照してください")
                self.client = None
                self.service_account_email = None
                return False

            scopes = [
                'https://www.googleapis.com/auth/spreadsheets',
                'https://www.googleapis.com/auth/drive'
            ]
            creds = Credentials.from_service_account_file(self.credentials_file, scopes=scopes)
            self.client = gspread.authorize(creds)

            # サービスアカウントのメールアドレスを保存
            with open(self.credentials_file, 'r', encoding='utf-8') as f:
                creds_data = json.load(f)
                self.service_account_email = creds_data.get('client_email', 'unknown')

            print("[OK] Google Sheets API初期化成功")
            print(f"[INFO] サービスアカウント: {self.service_account_email}")
            print(f"[INFO] スプレッドシートに上記のメールアドレスを「編集者」として共有してください")
            return True
        except Exception as e:
            print(f"[ERROR] Google Sheets API初期化エラー: {str(e)}")
            self.client = None
            self.service_account_email = None
            return False

    def get_sheet_by_url(self, url, sheet_name=None):
        """
        URLからスプレッドシートを取得
        Args:
            url: スプレッドシートのURL
            sheet_name: シート名（省略時は最初のシート）
        Returns:
            worksheet: シートオブジェクト
        """
        try:
            if not self.client:
                raise Exception("Google Sheets APIが初期化されていません")

            spreadsheet = self.client.open_by_url(url)
            if sheet_name:
                worksheet = spreadsheet.worksheet(sheet_name)
            else:
                worksheet = spreadsheet.sheet1
            return worksheet
        except gspread.exceptions.APIError as e:
            # APIエラー（404など）の場合、詳細情報を表示
            error_msg = f"スプレッドシート取得エラー:\n"
            error_msg += f"  URL: {url}\n"
            if "404" in str(e):
                error_msg += f"  エラー: スプレッドシートが見つかりません（404）\n"
                error_msg += f"  原因:\n"
                error_msg += f"    1. URLが間違っている\n"
                error_msg += f"    2. スプレッドシートが削除されている\n"
                error_msg += f"    3. サービスアカウントに共有権限が付与されていない\n"
                error_msg += f"  解決方法:\n"
                error_msg += f"    - URLを確認してください\n"
                if hasattr(self, 'service_account_email') and self.service_account_email:
                    error_msg += f"    - 以下のメールアドレスをスプレッドシートに「編集者」として共有してください:\n"
                    error_msg += f"      {self.service_account_email}"
                else:
                    error_msg += f"    - credentials.jsonのclient_emailをスプレッドシートに「編集者」として共有してください"
            else:
                error_msg += f"  詳細: {str(e)}"
            raise Exception(error_msg)
        except Exception as e:
            error_msg = f"スプレッドシート取得エラー:\n"
            error_msg += f"  URL: {url}\n"
            error_msg += f"  詳細: {str(e)}"
            raise Exception(error_msg)

    def read_column_a(self, url, sheet_name=None, start_row=1):
        """
        A列のデータを読み込み
        Args:
            url: スプレッドシートのURL
            sheet_name: シート名
            start_row: 開始行（1から始まる）
        Returns:
            list: A列のデータリスト
        """
        try:
            worksheet = self.get_sheet_by_url(url, sheet_name)
            values = worksheet.col_values(1)  # A列（1列目）を取得

            # start_rowから取得（空白セルで終了）
            result = []
            for i in range(start_row - 1, len(values)):
                value = values[i].strip() if values[i] else ""
                if not value:
                    break
                result.append(value)

            return result
        except Exception as e:
            raise Exception(f"スプレッドシート読み込みエラー: {str(e)}")

    def append_log(self, url, sheet_name, log_data, cell_colors=None):
        """
        ログをスプレッドシートに追記
        Args:
            url: スプレッドシートのURL
            sheet_name: シート名
            log_data: 追記するデータ（リスト）
            cell_colors: セルの背景色指定（dict形式: {列インデックス: RGB値}）
        """
        try:
            worksheet = self.get_sheet_by_url(url, sheet_name)
            worksheet.append_row(log_data)

            # 色付けが指定されている場合
            if cell_colors:
                # 最後の行番号を取得
                last_row = len(worksheet.get_all_values())

                # 各セルに色を設定
                for col_index, color in cell_colors.items():
                    cell = worksheet.cell(last_row, col_index + 1)  # gspreadは1から始まる
                    worksheet.format(cell.address, {
                        "backgroundColor": {
                            "red": color[0],
                            "green": color[1],
                            "blue": color[2]
                        }
                    })

            return True
        except Exception as e:
            raise Exception(f"ログ書き込みエラー: {str(e)}")

    def append_logs_batch(self, url, sheet_name, all_log_data, retry_count=3):
        """
        複数のログ行をバッチでスプレッドシートに追記（API制限回避）
        Args:
            url: スプレッドシートのURL
            sheet_name: シート名
            all_log_data: 追記するデータのリスト（2次元配列）
            retry_count: リトライ回数
        """
        for attempt in range(retry_count):
            try:
                worksheet = self.get_sheet_by_url(url, sheet_name)

                # 一度に全ての行を追加（append_rowsを使用）
                if all_log_data:
                    worksheet.append_rows(all_log_data, value_input_option='USER_ENTERED')

                return True
            except Exception as e:
                error_str = str(e)
                # レート制限エラーの場合はリトライ
                if '429' in error_str or 'Quota exceeded' in error_str:
                    if attempt < retry_count - 1:
                        wait_time = (attempt + 1) * 30  # 30秒、60秒、90秒と待機時間を増やす
                        print(f"[ログ] API制限エラー。{wait_time}秒待機後リトライ ({attempt + 1}/{retry_count})...")
                        time.sleep(wait_time)
                        continue
                raise Exception(f"ログバッチ書き込みエラー: {str(e)}")

        raise Exception("ログバッチ書き込みエラー: 最大リトライ回数を超えました")

    def create_log_sheet_if_not_exists(self, url, sheet_name="実行ログ"):
        """
        ログ用シートが存在しない場合は作成
        Args:
            url: スプレッドシートのURL
            sheet_name: シート名
        """
        try:
            if not self.client:
                return False

            spreadsheet = self.client.open_by_url(url)

            # シートが存在するか確認
            try:
                spreadsheet.worksheet(sheet_name)
                return True  # 既に存在する
            except gspread.exceptions.WorksheetNotFound:
                # シートを作成
                worksheet = spreadsheet.add_worksheet(title=sheet_name, rows=1000, cols=12)
                # ヘッダー行を追加
                headers = ["実行日時", "実行タイプ", "プロファイル名", "視聴動画数", "エラー件数", "いいね", "ブックマーク", "コメント", "エラー内容"]
                worksheet.append_row(headers)
                return True
        except Exception as e:
            print(f"✗ ログシート作成エラー: {str(e)}")
            return False

class AdsPowerInstagramApp:
    def __init__(self, root):
        self.root = root
        self.root.title("AdsPower Instagram Automation")
        self.root.geometry("1200x900")  # ウィンドウサイズを拡大

        # API設定のデフォルト値
        self.api_host = tk.StringVar(value="http://local.adspower.net")
        self.api_port = tk.StringVar(value="50325")

        # データ保存用
        self.groups = []
        self.profiles = []
        self.selected_group_id = None

        # スレッドセーフ用のロック（並列実行時のカウンター保護）
        self.counter_lock = threading.Lock()

        # 設定ファイルのパス
        self.settings_file = os.path.join(os.path.dirname(__file__), "settings.json")

        # Googleスプレッドシート管理
        self.sheets_manager = GoogleSheetsManager()

        # スプレッドシート設定（リール視聴用）
        self.spreadsheet_url = tk.StringVar(value="")  # スプレッドシートURL
        self.sheet_name = tk.StringVar(value="")  # シート名（空白なら最初のシート）
        self.viewing_duration = tk.IntVar(value=30)  # デフォルト30秒
        self.scroll_count = tk.IntVar(value=5)  # デフォルト5回スクロール
        self.video_loop_count = tk.IntVar(value=5)  # デフォルト5回ループ
        self.account_loop_count = tk.IntVar(value=3)  # デフォルト3アカウント

        # 旧Excel設定（互換性のため残す）
        self.excel_file_path = tk.StringVar(value="")

        # いいね・ブックマーク・コメント設定
        self.enable_like = tk.BooleanVar(value=False)
        self.like_frequency = tk.IntVar(value=5)  # デフォルト5回に1回
        self.enable_bookmark = tk.BooleanVar(value=False)
        self.bookmark_frequency = tk.IntVar(value=5)  # デフォルト5回に1回
        self.enable_comment = tk.BooleanVar(value=False)
        self.comment_frequency = tk.IntVar(value=5)  # デフォルト5回に1回
        self.comment_spreadsheet_url = tk.StringVar(value="")  # コメント用スプレッドシートURL
        self.comment_sheet_name = tk.StringVar(value="")  # コメント用シート名
        self.comment_index = 0  # 現在のコメントインデックス（順番に取得するため）
        # 旧Excel設定（互換性のため残す）
        self.comment_excel_file_path = tk.StringVar(value="")

        # 並列実行設定
        self.parallel_browser_count = tk.IntVar(value=1)  # デフォルト1（並列実行なし）

        # スケジュール設定（リール視聴のみ）
        self.schedule_enabled = tk.BooleanVar(value=False)  # スケジュールON/OFF
        self.schedules = []  # スケジュールリスト [{"hour": 10, "minute": 30}, ...]
        self.schedule_hour = tk.IntVar(value=9)  # 入力用：時
        self.schedule_minute = tk.IntVar(value=0)  # 入力用：分

        # プロファイルのチェック状態を保存
        self.profile_checked = {}  # {item_id: True/False}

        # スケジュールチェック用スレッド
        self.schedule_thread = None
        self.schedule_running = False

        # フォロー機能の設定
        self.follow_spreadsheet_url = tk.StringVar(value="")  # フォロー用スプレッドシートURL
        self.follow_sheet_name = tk.StringVar(value="")  # フォロー用シート名
        self.follow_count = tk.IntVar(value=10)  # デフォルト10回
        # 旧Excel設定（互換性のため残す）
        self.follow_excel_file_path = tk.StringVar(value="")

        # 新規動画閲覧機能の設定
        self.new_video_spreadsheet_url = tk.StringVar(value="")  # 新規動画閲覧用スプレッドシートURL
        self.new_video_sheet_name = tk.StringVar(value="")  # 新規動画閲覧用シート名
        self.new_video_count = tk.IntVar(value=10)  # デフォルト10動画
        self.new_video_viewing_duration = tk.IntVar(value=20)  # デフォルト20秒
        # 旧Excel設定（互換性のため残す）
        self.new_video_excel_file_path = tk.StringVar(value="")

        # 新規動画閲覧のいいね・ブックマーク・コメント設定
        self.new_video_enable_like = tk.BooleanVar(value=False)
        self.new_video_like_frequency = tk.IntVar(value=10)
        self.new_video_enable_bookmark = tk.BooleanVar(value=False)
        self.new_video_bookmark_frequency = tk.IntVar(value=20)
        self.new_video_enable_comment = tk.BooleanVar(value=False)
        self.new_video_comment_frequency = tk.IntVar(value=40)

        # 新規動画閲覧スケジュール設定
        self.new_video_schedule_enabled = tk.BooleanVar(value=False)  # スケジュールON/OFF
        self.new_video_schedules = []  # スケジュールリスト
        self.new_video_schedule_hour = tk.IntVar(value=9)  # 入力用：時
        self.new_video_schedule_minute = tk.IntVar(value=0)  # 入力用：分

        # 実行ログ用スプレッドシート設定
        self.log_spreadsheet_url = tk.StringVar(value="")  # ログ用スプレッドシートURL
        self.log_sheet_name = tk.StringVar(value="実行ログ")  # ログ用シート名

        # ヘッドレスモード設定（デフォルトON：通常運用時はブラウザ非表示）
        self.headless_mode = tk.BooleanVar(value=True)

        # タスクキューシステム（複数タスクの順次実行用）
        self.task_queue = []  # タスクキュー
        self.task_queue_lock = threading.Lock()  # キューアクセス用ロック
        self.is_automation_running = False  # 自動操作実行中フラグ
        self.current_task_name = tk.StringVar(value="")  # 現在実行中のタスク名

        # 進捗表示用
        self.progress_var = tk.DoubleVar(value=0)  # 進捗率（0-100）
        self.progress_text = tk.StringVar(value="待機中")  # 進捗テキスト

        # 実行時間計測用
        self.execution_start_time = None

        # 設定を読み込み
        self.load_settings()

        self.create_widgets()

    def create_widgets(self):
        # メインフレーム（スクロール可能）
        main_canvas = tk.Canvas(self.root)
        scrollbar = ttk.Scrollbar(self.root, orient="vertical", command=main_canvas.yview)
        scrollable_frame = ttk.Frame(main_canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: main_canvas.configure(scrollregion=main_canvas.bbox("all"))
        )

        main_canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        main_canvas.configure(yscrollcommand=scrollbar.set)

        # API設定セクション
        api_frame = ttk.LabelFrame(scrollable_frame, text="API設定", padding=10)
        api_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        ttk.Label(api_frame, text="APIホスト:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(api_frame, textvariable=self.api_host, width=30).grid(row=0, column=1, padx=5, pady=5)

        ttk.Label(api_frame, text="ポート:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(api_frame, textvariable=self.api_port, width=30).grid(row=1, column=1, padx=5, pady=5)

        ttk.Button(api_frame, text="接続テスト", command=self.test_connection).grid(row=0, column=2, padx=10, pady=5)
        ttk.Button(api_frame, text="グループ取得", command=self.fetch_groups).grid(row=1, column=2, padx=10, pady=5)

        # 接続状態表示
        self.connection_status = ttk.Label(api_frame, text="未接続", foreground="red")
        self.connection_status.grid(row=0, column=3, padx=10, pady=5)

        # ヘッドレスモード設定
        ttk.Checkbutton(api_frame, text="ヘッドレスモード（ブラウザ非表示）",
                       variable=self.headless_mode).grid(row=2, column=0, columnspan=2, sticky="w", padx=5, pady=5)
        ttk.Label(api_frame, text="※OFFにすると動作確認用にブラウザが表示されます",
                 foreground="gray").grid(row=2, column=2, columnspan=2, sticky="w", padx=5, pady=5)

        # グループ選択セクション
        group_frame = ttk.LabelFrame(scrollable_frame, text="グループ選択", padding=10)
        group_frame.grid(row=1, column=0, padx=10, pady=10, sticky="ew")

        ttk.Label(group_frame, text="グループ:").grid(row=0, column=0, sticky="w", padx=5, pady=5)

        self.group_listbox = tk.Listbox(group_frame, height=6, width=50)
        self.group_listbox.grid(row=1, column=0, padx=5, pady=5, sticky="ew")
        self.group_listbox.bind('<<ListboxSelect>>', self.on_group_select)

        group_scrollbar = ttk.Scrollbar(group_frame, orient="vertical", command=self.group_listbox.yview)
        group_scrollbar.grid(row=1, column=1, sticky="ns")
        self.group_listbox.config(yscrollcommand=group_scrollbar.set)

        ttk.Button(group_frame, text="選択したグループのプロファイル取得",
                  command=self.fetch_profiles).grid(row=2, column=0, padx=5, pady=10)

        # プロファイル表示セクション
        profile_frame = ttk.LabelFrame(scrollable_frame, text="プロファイル一覧（クリックでチェック切替）", padding=10)
        profile_frame.grid(row=2, column=0, padx=10, pady=10, sticky="ew")

        # Treeviewでプロファイル表示
        columns = ("user_id", "name", "group", "remark")
        self.profile_tree = ttk.Treeview(profile_frame, columns=columns, show="tree headings", height=10)

        self.profile_tree.heading("#0", text="☑")
        self.profile_tree.heading("user_id", text="User ID")
        self.profile_tree.heading("name", text="名前")
        self.profile_tree.heading("group", text="グループ")
        self.profile_tree.heading("remark", text="備考")

        self.profile_tree.column("#0", width=50)
        self.profile_tree.column("user_id", width=150)
        self.profile_tree.column("name", width=200)
        self.profile_tree.column("group", width=150)
        self.profile_tree.column("remark", width=200)

        self.profile_tree.grid(row=0, column=0, padx=5, pady=5, sticky="ew")

        # クリックでチェックボックスをトグル
        self.profile_tree.bind('<Button-1>', self.toggle_profile_check)

        profile_scrollbar = ttk.Scrollbar(profile_frame, orient="vertical",
                                         command=self.profile_tree.yview)
        profile_scrollbar.grid(row=0, column=1, sticky="ns")
        self.profile_tree.config(yscrollcommand=profile_scrollbar.set)

        # 一括選択ボタン
        button_frame = ttk.Frame(profile_frame)
        button_frame.grid(row=1, column=0, padx=5, pady=5)
        ttk.Button(button_frame, text="全て選択", command=self.select_all_profiles).pack(side="left", padx=5)
        ttk.Button(button_frame, text="全て解除", command=self.deselect_all_profiles).pack(side="left", padx=5)

        # タブ（機能選択）
        tab_control = ttk.Notebook(scrollable_frame)
        tab_control.grid(row=3, column=0, padx=10, pady=10, sticky="ew")

        # タブ1: リール視聴
        reel_tab = ttk.Frame(tab_control)
        tab_control.add(reel_tab, text="📹 リール視聴")

        # タブ2: フォロー
        follow_tab = ttk.Frame(tab_control)
        tab_control.add(follow_tab, text="👤 フォロー")

        # タブ3: 新規動画閲覧
        new_video_tab = ttk.Frame(tab_control)
        tab_control.add(new_video_tab, text="🆕 新規動画閲覧")

        # === リール視聴タブの内容 ===
        # スプレッドシート設定セクション
        sheet_frame = ttk.LabelFrame(reel_tab, text="スプレッドシート設定（リール動画リンク）", padding=10)
        sheet_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        ttk.Label(sheet_frame, text="スプレッドシートURL:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(sheet_frame, textvariable=self.spreadsheet_url, width=60).grid(row=0, column=1, columnspan=2, padx=5, pady=5, sticky="ew")

        ttk.Label(sheet_frame, text="シート名（任意）:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(sheet_frame, textvariable=self.sheet_name, width=30).grid(row=1, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(sheet_frame, text="※空白の場合は最初のシート", foreground="gray").grid(row=1, column=2, sticky="w", padx=5, pady=5)

        ttk.Label(sheet_frame, text="スクロール回数:").grid(row=2, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(sheet_frame, from_=1, to=20, textvariable=self.scroll_count, width=10,
                   command=self.save_settings).grid(row=2, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(sheet_frame, text="回").grid(row=2, column=2, sticky="w", padx=0, pady=5)

        ttk.Label(sheet_frame, text="閲覧時間（秒）:").grid(row=3, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(sheet_frame, from_=10, to=300, textvariable=self.viewing_duration, width=10,
                   command=self.save_settings).grid(row=3, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(sheet_frame, text="秒").grid(row=3, column=2, sticky="w", padx=0, pady=5)

        ttk.Label(sheet_frame, text="動画ループ回数:").grid(row=4, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(sheet_frame, from_=1, to=50, textvariable=self.video_loop_count, width=10,
                   command=self.save_settings).grid(row=4, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(sheet_frame, text="回").grid(row=4, column=2, sticky="w", padx=0, pady=5)

        ttk.Label(sheet_frame, text="アカウントループ回数:").grid(row=5, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(sheet_frame, from_=1, to=20, textvariable=self.account_loop_count, width=10,
                   command=self.save_settings).grid(row=5, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(sheet_frame, text="回").grid(row=5, column=2, sticky="w", padx=0, pady=5)

        ttk.Label(sheet_frame, text="同時実行ブラウザ数:").grid(row=6, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(sheet_frame, from_=1, to=20, textvariable=self.parallel_browser_count, width=10,
                   command=self.save_settings).grid(row=6, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(sheet_frame, text="個（並列実行）").grid(row=6, column=2, sticky="w", padx=0, pady=5)

        # いいね・ブックマーク・コメント設定
        ttk.Separator(sheet_frame, orient='horizontal').grid(row=7, column=0, columnspan=3, sticky="ew", pady=10)

        # いいね設定
        like_frame = ttk.Frame(sheet_frame)
        like_frame.grid(row=8, column=0, columnspan=3, sticky="w", padx=5, pady=5)

        ttk.Checkbutton(like_frame, text="動画にいいねを付ける",
                       variable=self.enable_like, command=self.save_settings).pack(side="left", padx=5)
        ttk.Spinbox(like_frame, from_=1, to=50, textvariable=self.like_frequency, width=10,
                   command=self.save_settings).pack(side="left", padx=2)
        ttk.Label(like_frame, text="回に1回").pack(side="left", padx=2)

        # ブックマーク設定
        bookmark_frame = ttk.Frame(sheet_frame)
        bookmark_frame.grid(row=9, column=0, columnspan=3, sticky="w", padx=5, pady=5)

        ttk.Checkbutton(bookmark_frame, text="動画をブックマークする",
                       variable=self.enable_bookmark, command=self.save_settings).pack(side="left", padx=5)
        ttk.Spinbox(bookmark_frame, from_=1, to=50, textvariable=self.bookmark_frequency, width=10,
                   command=self.save_settings).pack(side="left", padx=2)
        ttk.Label(bookmark_frame, text="回に1回").pack(side="left", padx=2)

        # コメント設定
        comment_check_frame = ttk.Frame(sheet_frame)
        comment_check_frame.grid(row=10, column=0, columnspan=3, sticky="w", padx=5, pady=5)

        ttk.Checkbutton(comment_check_frame, text="動画にコメントする",
                       variable=self.enable_comment, command=self.save_settings).pack(side="left", padx=5)
        ttk.Spinbox(comment_check_frame, from_=1, to=50, textvariable=self.comment_frequency, width=10,
                   command=self.save_settings).pack(side="left", padx=2)
        ttk.Label(comment_check_frame, text="回に1回").pack(side="left", padx=2)

        comment_sheet_frame = ttk.Frame(sheet_frame)
        comment_sheet_frame.grid(row=11, column=0, columnspan=3, sticky="w", padx=5, pady=5)

        ttk.Label(comment_sheet_frame, text="コメント用スプレッドシートURL:").pack(side="left", padx=5)
        ttk.Entry(comment_sheet_frame, textvariable=self.comment_spreadsheet_url, width=40).pack(side="left", padx=5)

        # 自動操作実行ボタン
        ttk.Button(sheet_frame, text="🎬 リール視聴を開始", command=self.start_automation,
                  style="Accent.TButton").grid(row=12, column=0, columnspan=3, padx=5, pady=15)

        # スケジュール設定セクション（リール視聴タブ内）
        schedule_frame = ttk.LabelFrame(reel_tab, text="スケジュール設定（リール視聴の自動実行タイマー）", padding=10)
        schedule_frame.grid(row=1, column=0, padx=10, pady=10, sticky="ew")

        # 現在時刻表示
        time_display_frame = ttk.Frame(schedule_frame)
        time_display_frame.grid(row=0, column=0, columnspan=4, padx=5, pady=5, sticky="w")

        ttk.Label(time_display_frame, text="現在時刻:").pack(side="left", padx=5)
        self.current_time_label = ttk.Label(time_display_frame, text="--:--:--", font=("Arial", 14, "bold"))
        self.current_time_label.pack(side="left", padx=5)

        # 次回実行予定表示
        next_exec_frame = ttk.Frame(schedule_frame)
        next_exec_frame.grid(row=0, column=0, columnspan=4, padx=5, pady=5, sticky="e")

        ttk.Label(next_exec_frame, text="次回実行予定:").pack(side="left", padx=5)
        self.next_schedule_label = ttk.Label(next_exec_frame, text="--:--", font=("Arial", 12, "bold"), foreground="blue")
        self.next_schedule_label.pack(side="left", padx=5)

        # スケジュールON/OFF
        ttk.Checkbutton(schedule_frame, text="スケジュールタイマーを有効にする",
                       variable=self.schedule_enabled, command=self.toggle_schedule).grid(row=1, column=0, columnspan=4, sticky="w", padx=5, pady=5)

        # スケジュールリスト
        ttk.Label(schedule_frame, text="起動スケジュール一覧:").grid(row=2, column=0, columnspan=4, sticky="w", padx=5, pady=(10, 5))

        schedule_list_frame = ttk.Frame(schedule_frame)
        schedule_list_frame.grid(row=3, column=0, columnspan=4, padx=5, pady=5, sticky="ew")

        self.schedule_tree = ttk.Treeview(schedule_list_frame, columns=("time",), show="headings", height=5)
        self.schedule_tree.heading("time", text="起動時刻")
        self.schedule_tree.column("time", width=150, anchor="center")
        self.schedule_tree.pack(side="left", fill="both", expand=True)

        schedule_scrollbar = ttk.Scrollbar(schedule_list_frame, orient="vertical", command=self.schedule_tree.yview)
        schedule_scrollbar.pack(side="right", fill="y")
        self.schedule_tree.config(yscrollcommand=schedule_scrollbar.set)

        # 新規スケジュール追加
        add_schedule_frame = ttk.Frame(schedule_frame)
        add_schedule_frame.grid(row=4, column=0, columnspan=4, padx=5, pady=10, sticky="w")

        ttk.Label(add_schedule_frame, text="新規追加:").pack(side="left", padx=5)
        ttk.Spinbox(add_schedule_frame, from_=0, to=23, textvariable=self.schedule_hour, width=5).pack(side="left", padx=2)
        ttk.Label(add_schedule_frame, text="時").pack(side="left", padx=2)
        ttk.Spinbox(add_schedule_frame, from_=0, to=59, textvariable=self.schedule_minute, width=5).pack(side="left", padx=2)
        ttk.Label(add_schedule_frame, text="分").pack(side="left", padx=2)
        ttk.Button(add_schedule_frame, text="➕ 追加", command=self.add_schedule).pack(side="left", padx=10)
        ttk.Button(add_schedule_frame, text="➖ 削除", command=self.remove_schedule).pack(side="left", padx=5)

        ttk.Label(schedule_frame, text="※ スケジュール実行は「リール視聴」のみが対象です（フォロー機能は手動実行のみ）",
                 foreground="gray").grid(row=5, column=0, columnspan=4, sticky="w", padx=5, pady=5)

        # 実行ログ設定
        log_settings_frame = ttk.LabelFrame(reel_tab, text="実行ログ設定（スケジュール実行時のみ）", padding=10)
        log_settings_frame.grid(row=2, column=0, padx=10, pady=10, sticky="ew")

        ttk.Label(log_settings_frame, text="ログ用スプレッドシートURL:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        log_url_entry = ttk.Entry(log_settings_frame, textvariable=self.log_spreadsheet_url, width=60)
        log_url_entry.grid(row=0, column=1, columnspan=2, padx=5, pady=5, sticky="ew")
        log_url_entry.bind('<FocusOut>', lambda e: self.save_settings())

        ttk.Label(log_settings_frame, text="ログシート名:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        log_sheet_entry = ttk.Entry(log_settings_frame, textvariable=self.log_sheet_name, width=30)
        log_sheet_entry.grid(row=1, column=1, sticky="w", padx=5, pady=5)
        log_sheet_entry.bind('<FocusOut>', lambda e: self.save_settings())
        ttk.Label(log_settings_frame, text="※デフォルト: 実行ログ", foreground="gray").grid(row=1, column=2, sticky="w", padx=5, pady=5)

        ttk.Label(log_settings_frame, text="記録内容: 実行日時、実行タイプ、プロファイル名、成功件数、エラー件数、エラー内容",
                 foreground="gray").grid(row=2, column=0, columnspan=3, sticky="w", padx=5, pady=5)

        # === フォロータブの内容 ===
        # スプレッドシート設定セクション（フォロー用）
        follow_sheet_frame = ttk.LabelFrame(follow_tab, text="スプレッドシート設定（アカウントリンク）", padding=10)
        follow_sheet_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        ttk.Label(follow_sheet_frame, text="スプレッドシートURL:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(follow_sheet_frame, textvariable=self.follow_spreadsheet_url, width=60).grid(row=0, column=1, columnspan=2, padx=5, pady=5, sticky="ew")

        ttk.Label(follow_sheet_frame, text="シート名（任意）:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(follow_sheet_frame, textvariable=self.follow_sheet_name, width=30).grid(row=1, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(follow_sheet_frame, text="※空白の場合は最初のシート", foreground="gray").grid(row=1, column=2, sticky="w", padx=5, pady=5)

        ttk.Label(follow_sheet_frame, text="フォロー回数:").grid(row=2, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(follow_sheet_frame, from_=1, to=100, textvariable=self.follow_count, width=10,
                   command=self.save_settings).grid(row=2, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(follow_sheet_frame, text="回").grid(row=2, column=2, sticky="w", padx=0, pady=5)

        # 説明
        ttk.Label(follow_sheet_frame, text="※ スプレッドシートのA列にInstagramアカウントのURLを記載してください",
                 foreground="gray").grid(row=3, column=0, columnspan=3, sticky="w", padx=5, pady=5)
        ttk.Label(follow_sheet_frame, text="※ 既にフォロー済みのアカウントはスキップされます",
                 foreground="gray").grid(row=4, column=0, columnspan=3, sticky="w", padx=5, pady=5)

        # フォロー実行ボタン
        ttk.Button(follow_sheet_frame, text="👤 フォローを開始", command=self.start_follow_automation,
                  style="Accent.TButton").grid(row=5, column=0, columnspan=3, padx=5, pady=15)

        # === 新規動画閲覧タブの内容 ===
        # スプレッドシート設定セクション（新規動画閲覧用）
        new_video_sheet_frame = ttk.LabelFrame(new_video_tab, text="スプレッドシート設定（アカウントリンク）", padding=10)
        new_video_sheet_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        ttk.Label(new_video_sheet_frame, text="スプレッドシートURL:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(new_video_sheet_frame, textvariable=self.new_video_spreadsheet_url, width=60).grid(row=0, column=1, columnspan=2, padx=5, pady=5, sticky="ew")

        ttk.Label(new_video_sheet_frame, text="シート名（任意）:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(new_video_sheet_frame, textvariable=self.new_video_sheet_name, width=30).grid(row=1, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(new_video_sheet_frame, text="※空白の場合は最初のシート", foreground="gray").grid(row=1, column=2, sticky="w", padx=5, pady=5)

        ttk.Label(new_video_sheet_frame, text="閲覧動画数:").grid(row=2, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(new_video_sheet_frame, from_=1, to=100, textvariable=self.new_video_count, width=10,
                   command=self.save_settings).grid(row=2, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(new_video_sheet_frame, text="動画（1アカウントあたり）").grid(row=2, column=2, sticky="w", padx=5, pady=5)

        ttk.Label(new_video_sheet_frame, text="1動画あたりの閲覧時間:").grid(row=3, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(new_video_sheet_frame, from_=5, to=300, textvariable=self.new_video_viewing_duration, width=10,
                   command=self.save_settings).grid(row=3, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(new_video_sheet_frame, text="秒").grid(row=3, column=2, sticky="w", padx=5, pady=5)

        ttk.Label(new_video_sheet_frame, text="同時実行ブラウザ数:").grid(row=4, column=0, sticky="w", padx=5, pady=5)
        ttk.Spinbox(new_video_sheet_frame, from_=1, to=20, textvariable=self.parallel_browser_count, width=10,
                   command=self.save_settings).grid(row=4, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(new_video_sheet_frame, text="個（並列実行）").grid(row=4, column=2, sticky="w", padx=5, pady=5)

        ttk.Label(new_video_sheet_frame, text="※ 指定したアカウントの新規投稿動画のみを閲覧します（全アカウント対象）",
                 foreground="gray").grid(row=5, column=0, columnspan=3, sticky="w", padx=5, pady=5)

        # いいね・ブックマーク・コメント設定セクション（新規動画閲覧用）
        actions_frame = ttk.LabelFrame(new_video_tab, text="アクション設定（いいね・ブックマーク・コメント）", padding=10)
        actions_frame.grid(row=0, column=1, rowspan=2, padx=10, pady=10, sticky="new")

        # いいね設定
        ttk.Checkbutton(actions_frame, text="いいね機能を有効にする",
                       variable=self.new_video_enable_like, command=self.save_settings).grid(row=0, column=0, columnspan=2, sticky="w", padx=5, pady=5)
        ttk.Label(actions_frame, text="いいね頻度:").grid(row=1, column=0, sticky="w", padx=20, pady=5)
        ttk.Spinbox(actions_frame, from_=1, to=100, textvariable=self.new_video_like_frequency, width=10,
                   command=self.save_settings).grid(row=1, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(actions_frame, text="回に1回").grid(row=1, column=2, sticky="w", padx=5, pady=5)

        # ブックマーク設定
        ttk.Checkbutton(actions_frame, text="ブックマーク機能を有効にする",
                       variable=self.new_video_enable_bookmark, command=self.save_settings).grid(row=2, column=0, columnspan=2, sticky="w", padx=5, pady=5)
        ttk.Label(actions_frame, text="ブックマーク頻度:").grid(row=3, column=0, sticky="w", padx=20, pady=5)
        ttk.Spinbox(actions_frame, from_=1, to=100, textvariable=self.new_video_bookmark_frequency, width=10,
                   command=self.save_settings).grid(row=3, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(actions_frame, text="回に1回").grid(row=3, column=2, sticky="w", padx=5, pady=5)

        # コメント設定
        ttk.Checkbutton(actions_frame, text="コメント機能を有効にする",
                       variable=self.new_video_enable_comment, command=self.save_settings).grid(row=4, column=0, columnspan=2, sticky="w", padx=5, pady=5)
        ttk.Label(actions_frame, text="コメント頻度:").grid(row=5, column=0, sticky="w", padx=20, pady=5)
        ttk.Spinbox(actions_frame, from_=1, to=100, textvariable=self.new_video_comment_frequency, width=10,
                   command=self.save_settings).grid(row=5, column=1, sticky="w", padx=5, pady=5)
        ttk.Label(actions_frame, text="回に1回").grid(row=5, column=2, sticky="w", padx=5, pady=5)

        # コメント用スプレッドシートURL
        ttk.Label(actions_frame, text="コメント用スプレッドシートURL:", foreground="gray").grid(row=6, column=0, columnspan=3, sticky="w", padx=20, pady=(10, 2))
        comment_url_entry = ttk.Entry(actions_frame, textvariable=self.comment_spreadsheet_url, width=35)
        comment_url_entry.grid(row=7, column=0, columnspan=3, sticky="ew", padx=20, pady=2)
        comment_url_entry.bind('<FocusOut>', lambda e: self.save_settings())

        ttk.Label(actions_frame, text="シート名（空白=最初のシート）:", foreground="gray").grid(row=8, column=0, columnspan=3, sticky="w", padx=20, pady=(5, 2))
        comment_sheet_entry = ttk.Entry(actions_frame, textvariable=self.comment_sheet_name, width=20)
        comment_sheet_entry.grid(row=9, column=0, columnspan=2, sticky="w", padx=20, pady=2)
        comment_sheet_entry.bind('<FocusOut>', lambda e: self.save_settings())

        # 新規動画閲覧実行ボタン
        ttk.Button(new_video_sheet_frame, text="🆕 新規動画閲覧を開始", command=self.start_new_video_automation,
                  style="Accent.TButton").grid(row=6, column=0, columnspan=3, padx=5, pady=15)

        # スケジュール設定セクション（新規動画閲覧用）
        new_video_schedule_frame = ttk.LabelFrame(new_video_tab, text="スケジュール設定（新規動画閲覧の自動実行タイマー）", padding=10)
        new_video_schedule_frame.grid(row=1, column=0, padx=10, pady=10, sticky="ew")

        # 現在時刻表示（新規動画閲覧用）
        new_video_time_display_frame = ttk.Frame(new_video_schedule_frame)
        new_video_time_display_frame.grid(row=0, column=0, columnspan=4, padx=5, pady=5, sticky="w")

        ttk.Label(new_video_time_display_frame, text="現在時刻:").pack(side="left", padx=5)
        self.new_video_current_time_label = ttk.Label(new_video_time_display_frame, text="--:--:--", font=("Arial", 14, "bold"))
        self.new_video_current_time_label.pack(side="left", padx=5)

        # 次回実行予定表示（新規動画閲覧用）
        new_video_next_exec_frame = ttk.Frame(new_video_schedule_frame)
        new_video_next_exec_frame.grid(row=0, column=0, columnspan=4, padx=5, pady=5, sticky="e")

        ttk.Label(new_video_next_exec_frame, text="次回実行予定:").pack(side="left", padx=5)
        self.new_video_next_schedule_label = ttk.Label(new_video_next_exec_frame, text="--:--", font=("Arial", 12, "bold"), foreground="blue")
        self.new_video_next_schedule_label.pack(side="left", padx=5)

        # スケジュールON/OFF
        ttk.Checkbutton(new_video_schedule_frame, text="スケジュールタイマーを有効にする",
                       variable=self.new_video_schedule_enabled, command=self.toggle_new_video_schedule).grid(row=1, column=0, columnspan=4, sticky="w", padx=5, pady=5)

        # スケジュールリスト
        ttk.Label(new_video_schedule_frame, text="起動スケジュール一覧:").grid(row=2, column=0, columnspan=4, sticky="w", padx=5, pady=(10, 5))

        new_video_schedule_list_frame = ttk.Frame(new_video_schedule_frame)
        new_video_schedule_list_frame.grid(row=3, column=0, columnspan=4, padx=5, pady=5, sticky="ew")

        self.new_video_schedule_tree = ttk.Treeview(new_video_schedule_list_frame, columns=("time",), show="headings", height=5)
        self.new_video_schedule_tree.heading("time", text="起動時刻")
        self.new_video_schedule_tree.column("time", width=150, anchor="center")
        self.new_video_schedule_tree.pack(side="left", fill="both", expand=True)

        new_video_schedule_scrollbar = ttk.Scrollbar(new_video_schedule_list_frame, orient="vertical", command=self.new_video_schedule_tree.yview)
        new_video_schedule_scrollbar.pack(side="right", fill="y")
        self.new_video_schedule_tree.config(yscrollcommand=new_video_schedule_scrollbar.set)

        # 新規スケジュール追加
        add_new_video_schedule_frame = ttk.Frame(new_video_schedule_frame)
        add_new_video_schedule_frame.grid(row=4, column=0, columnspan=4, padx=5, pady=10, sticky="w")

        ttk.Label(add_new_video_schedule_frame, text="新規追加:").pack(side="left", padx=5)
        ttk.Spinbox(add_new_video_schedule_frame, from_=0, to=23, textvariable=self.new_video_schedule_hour, width=5).pack(side="left", padx=2)
        ttk.Label(add_new_video_schedule_frame, text="時").pack(side="left", padx=2)
        ttk.Spinbox(add_new_video_schedule_frame, from_=0, to=59, textvariable=self.new_video_schedule_minute, width=5).pack(side="left", padx=2)
        ttk.Label(add_new_video_schedule_frame, text="分").pack(side="left", padx=2)
        ttk.Button(add_new_video_schedule_frame, text="➕ 追加", command=self.add_new_video_schedule).pack(side="left", padx=10)
        ttk.Button(add_new_video_schedule_frame, text="➖ 削除", command=self.remove_new_video_schedule).pack(side="left", padx=5)

        # 操作ボタンセクション
        action_frame = ttk.LabelFrame(scrollable_frame, text="手動操作", padding=10)
        action_frame.grid(row=4, column=0, padx=10, pady=10, sticky="ew")

        ttk.Button(action_frame, text="選択したプロファイルのブラウザを起動",
                  command=self.open_browser).grid(row=0, column=0, padx=5, pady=5)
        ttk.Button(action_frame, text="ブラウザを閉じる",
                  command=self.close_browser).grid(row=0, column=1, padx=5, pady=5)

        # 進捗表示セクション
        progress_frame = ttk.LabelFrame(scrollable_frame, text="実行状況", padding=10)
        progress_frame.grid(row=5, column=0, padx=10, pady=10, sticky="ew")

        # タスク名と進捗率表示
        status_frame = ttk.Frame(progress_frame)
        status_frame.grid(row=0, column=0, sticky="ew", padx=5, pady=5)

        ttk.Label(status_frame, text="状態:").pack(side="left", padx=(0, 5))
        self.progress_label = ttk.Label(status_frame, textvariable=self.progress_text, font=("Arial", 10, "bold"))
        self.progress_label.pack(side="left", padx=(0, 20))

        ttk.Label(status_frame, text="タスク:").pack(side="left", padx=(0, 5))
        self.task_label = ttk.Label(status_frame, textvariable=self.current_task_name, font=("Arial", 10))
        self.task_label.pack(side="left", padx=(0, 20))

        # キュー待ち表示
        ttk.Label(status_frame, text="待機中:").pack(side="left", padx=(0, 5))
        self.queue_count_var = tk.StringVar(value="0件")
        ttk.Label(status_frame, textvariable=self.queue_count_var, font=("Arial", 10)).pack(side="left")

        # プログレスバー
        progress_bar_frame = ttk.Frame(progress_frame)
        progress_bar_frame.grid(row=1, column=0, sticky="ew", padx=5, pady=5)

        self.progress_bar = ttk.Progressbar(progress_bar_frame, variable=self.progress_var,
                                            maximum=100, length=600, mode='determinate')
        self.progress_bar.pack(side="left", padx=(0, 10))

        self.progress_percent_label = ttk.Label(progress_bar_frame, text="0%", font=("Arial", 12, "bold"), width=6)
        self.progress_percent_label.pack(side="left")

        # ログ表示セクション
        log_frame = ttk.LabelFrame(scrollable_frame, text="ログ", padding=10)
        log_frame.grid(row=6, column=0, padx=10, pady=10, sticky="ew")

        self.log_text = scrolledtext.ScrolledText(log_frame, height=20, width=100)  # ログ表示範囲を拡大
        self.log_text.grid(row=0, column=0, padx=5, pady=5)

        # スクロールバーの配置
        main_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # マウスホイールでスクロール
        def _on_mousewheel(event):
            main_canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        main_canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # リアルタイム時計を開始
        self.update_current_time()

        # スケジュールタイマーが有効な場合は自動的に開始
        if self.schedule_enabled.get() and self.schedules:
            self.log("[起動] リール視聴スケジュールタイマーを自動的に開始します")
            self.start_schedule_checker()

        # 新規動画閲覧スケジュールタイマーが有効な場合も自動的に開始
        if self.new_video_schedule_enabled.get() and self.new_video_schedules:
            if not self.schedule_running:
                self.log("[起動] 新規動画閲覧スケジュールタイマーを自動的に開始します")
                self.start_schedule_checker()

    def update_current_time(self):
        """現在時刻をリアルタイム表示"""
        now = datetime.now()
        current_time = now.strftime("%H:%M:%S")
        self.current_time_label.config(text=current_time)

        # 新規動画閲覧タブの現在時刻も更新
        if hasattr(self, 'new_video_current_time_label'):
            self.new_video_current_time_label.config(text=current_time)

        # 次回実行予定を計算・表示
        self.update_next_schedule(now)
        self.update_next_new_video_schedule(now)

        # 1秒後に再度更新
        self.root.after(1000, self.update_current_time)

    def update_next_schedule(self, now=None):
        """次回実行予定を計算して表示"""
        if now is None:
            now = datetime.now()

        if not self.schedules or not self.schedule_enabled.get():
            self.next_schedule_label.config(text="--:--", foreground="gray")
            return

        current_time = (now.hour, now.minute)

        # 今日の残りのスケジュールを探す
        next_schedule = None
        for schedule in self.schedules:
            schedule_time = (schedule['hour'], schedule['minute'])
            if schedule_time > current_time:
                next_schedule = schedule
                break

        # 今日のスケジュールがなければ、明日の最初のスケジュール
        if next_schedule is None and self.schedules:
            next_schedule = self.schedules[0]
            self.next_schedule_label.config(
                text=f"{next_schedule['hour']:02d}:{next_schedule['minute']:02d} (明日)",
                foreground="orange"
            )
        elif next_schedule:
            self.next_schedule_label.config(
                text=f"{next_schedule['hour']:02d}:{next_schedule['minute']:02d}",
                foreground="blue"
            )
        else:
            self.next_schedule_label.config(text="--:--", foreground="gray")

    def update_next_new_video_schedule(self, now=None):
        """新規動画閲覧の次回実行予定を計算して表示"""
        if now is None:
            now = datetime.now()

        # ラベルが存在しない場合は何もしない
        if not hasattr(self, 'new_video_next_schedule_label'):
            return

        if not self.new_video_schedules or not self.new_video_schedule_enabled.get():
            self.new_video_next_schedule_label.config(text="--:--", foreground="gray")
            return

        current_time = (now.hour, now.minute)

        # 今日の残りのスケジュールを探す
        next_schedule = None
        for schedule in self.new_video_schedules:
            schedule_time = (schedule['hour'], schedule['minute'])
            if schedule_time > current_time:
                next_schedule = schedule
                break

        # 今日のスケジュールがなければ、明日の最初のスケジュール
        if next_schedule is None and self.new_video_schedules:
            next_schedule = self.new_video_schedules[0]
            self.new_video_next_schedule_label.config(
                text=f"{next_schedule['hour']:02d}:{next_schedule['minute']:02d} (明日)",
                foreground="orange"
            )
        elif next_schedule:
            self.new_video_next_schedule_label.config(
                text=f"{next_schedule['hour']:02d}:{next_schedule['minute']:02d}",
                foreground="blue"
            )
        else:
            self.new_video_next_schedule_label.config(text="--:--", foreground="gray")

    def add_schedule(self):
        """スケジュールを追加"""
        hour = self.schedule_hour.get()
        minute = self.schedule_minute.get()

        # 重複チェック
        for schedule in self.schedules:
            if schedule['hour'] == hour and schedule['minute'] == minute:
                messagebox.showwarning("警告", "同じ時刻が既に登録されています")
                return

        # スケジュールを追加
        self.schedules.append({'hour': hour, 'minute': minute})
        self.schedules.sort(key=lambda x: (x['hour'], x['minute']))  # 時刻順にソート
        self.refresh_schedule_list()
        self.save_settings()
        self.log(f"スケジュール追加: {hour:02d}:{minute:02d}")
        # 次回実行予定を更新
        self.update_next_schedule()

    def remove_schedule(self):
        """選択したスケジュールを削除"""
        selected = self.schedule_tree.selection()
        if not selected:
            messagebox.showwarning("警告", "削除するスケジュールを選択してください")
            return

        for item in selected:
            values = self.schedule_tree.item(item)['values']
            time_str = values[0]
            hour, minute = map(int, time_str.split(':'))

            # リストから削除
            self.schedules = [s for s in self.schedules if not (s['hour'] == hour and s['minute'] == minute)]

        self.refresh_schedule_list()
        self.save_settings()
        self.log("スケジュールを削除しました")
        # 次回実行予定を更新
        self.update_next_schedule()

    def refresh_schedule_list(self):
        """スケジュールリストを更新"""
        # 既存の項目をクリア
        for item in self.schedule_tree.get_children():
            self.schedule_tree.delete(item)

        # スケジュールを追加
        for schedule in self.schedules:
            time_str = f"{schedule['hour']:02d}:{schedule['minute']:02d}"
            self.schedule_tree.insert('', 'end', values=(time_str,))

    def toggle_schedule(self):
        """スケジュールタイマーのON/OFF切り替え"""
        if self.schedule_enabled.get():
            # スケジュール有効化
            if not self.schedules:
                messagebox.showwarning("警告", "スケジュールが登録されていません")
                self.schedule_enabled.set(False)
                return

            self.log("[OK] スケジュールタイマーを有効にしました")
            self.start_schedule_checker()
        else:
            # スケジュール無効化
            self.log("[INFO] スケジュールタイマーを無効にしました")
            self.stop_schedule_checker()

        self.save_settings()
        # 次回実行予定を更新
        self.update_next_schedule()

    def add_new_video_schedule(self):
        """新規動画閲覧スケジュールを追加"""
        hour = self.new_video_schedule_hour.get()
        minute = self.new_video_schedule_minute.get()

        # 重複チェック
        for schedule in self.new_video_schedules:
            if schedule['hour'] == hour and schedule['minute'] == minute:
                messagebox.showwarning("警告", "同じ時刻が既に登録されています")
                return

        # スケジュールを追加
        self.new_video_schedules.append({'hour': hour, 'minute': minute})
        self.new_video_schedules.sort(key=lambda x: (x['hour'], x['minute']))
        self.refresh_new_video_schedule_list()
        self.update_next_new_video_schedule()
        self.save_settings()
        self.log(f"[新規動画] スケジュール追加: {hour:02d}:{minute:02d}")

    def remove_new_video_schedule(self):
        """選択した新規動画閲覧スケジュールを削除"""
        selected = self.new_video_schedule_tree.selection()
        if not selected:
            messagebox.showwarning("警告", "削除するスケジュールを選択してください")
            return

        for item in selected:
            values = self.new_video_schedule_tree.item(item)['values']
            time_str = values[0]
            hour, minute = map(int, time_str.split(':'))

            # リストから削除
            self.new_video_schedules = [s for s in self.new_video_schedules if not (s['hour'] == hour and s['minute'] == minute)]

        self.refresh_new_video_schedule_list()
        self.update_next_new_video_schedule()
        self.save_settings()
        self.log("[新規動画] スケジュールを削除しました")

    def refresh_new_video_schedule_list(self):
        """新規動画閲覧スケジュールリストを更新"""
        # 既存の項目をクリア
        for item in self.new_video_schedule_tree.get_children():
            self.new_video_schedule_tree.delete(item)

        # スケジュールを追加
        for schedule in self.new_video_schedules:
            time_str = f"{schedule['hour']:02d}:{schedule['minute']:02d}"
            self.new_video_schedule_tree.insert('', 'end', values=(time_str,))

    def toggle_new_video_schedule(self):
        """新規動画閲覧スケジュールタイマーのON/OFF切り替え"""
        if self.new_video_schedule_enabled.get():
            # スケジュール有効化
            if not self.new_video_schedules:
                messagebox.showwarning("警告", "スケジュールが登録されていません")
                self.new_video_schedule_enabled.set(False)
                return

            self.log(f"[新規動画] スケジュールタイマーを有効にしました")
            self.log(f"[新規動画] 登録スケジュール: {len(self.new_video_schedules)}件")
            for schedule in self.new_video_schedules:
                self.log(f"[新規動画]   - {schedule['hour']:02d}:{schedule['minute']:02d}")
            self.update_next_new_video_schedule()
            self.start_schedule_checker()
        else:
            # スケジュール無効化
            self.log("[新規動画] スケジュールタイマーを無効にしました")
            self.update_next_new_video_schedule()
            # リール視聴のスケジュールが有効な場合はチェッカーは継続
            if not self.schedule_enabled.get():
                self.stop_schedule_checker()

        self.save_settings()

    def start_schedule_checker(self):
        """スケジュールチェックスレッドを開始"""
        if not self.schedule_running:
            self.schedule_running = True
            self.schedule_thread = threading.Thread(target=self._schedule_checker_thread, daemon=True)
            self.schedule_thread.start()
            self.log("[デバッグ] スケジュールチェックスレッドを開始しました")

    def stop_schedule_checker(self):
        """スケジュールチェックスレッドを停止"""
        self.schedule_running = False
        self.log("[デバッグ] スケジュールチェックスレッドを停止しました")

    def _schedule_checker_thread(self):
        """スケジュールをチェックするスレッド"""
        executed_today = set()  # 今日実行済みのリール視聴スケジュール
        new_video_executed_today = set()  # 今日実行済みの新規動画閲覧スケジュール
        self.log("[スケジュール] チェックスレッドを開始しました")

        # 登録されているスケジュールをログ表示
        if self.schedules and self.schedule_enabled.get():
            schedule_times = [f"{s['hour']:02d}:{s['minute']:02d}" for s in self.schedules]
            self.log(f"[リール視聴] 登録スケジュール: {', '.join(schedule_times)}")

        if self.new_video_schedules and self.new_video_schedule_enabled.get():
            new_video_schedule_times = [f"{s['hour']:02d}:{s['minute']:02d}" for s in self.new_video_schedules]
            self.log(f"[新規動画閲覧] 登録スケジュール: {', '.join(new_video_schedule_times)}")

        # デバッグ用：ループカウンター
        loop_count = 0

        while self.schedule_running:
            try:
                now = datetime.now()
                current_time = (now.hour, now.minute)
                current_date = now.date()

                loop_count += 1

                # 日付が変わったら実行済みリストをクリア
                if not hasattr(self, '_last_check_date') or self._last_check_date != current_date:
                    executed_today.clear()
                    new_video_executed_today.clear()
                    self._last_check_date = current_date
                    self.log("[スケジュール] 日付が変わりました - 実行済みリストをクリア")

                # リール視聴スケジュールをチェック
                if self.schedule_enabled.get():
                    for schedule in self.schedules:
                        schedule_time = (schedule['hour'], schedule['minute'])

                        # 現在時刻と一致し、まだ今日実行していない場合
                        if schedule_time == current_time and schedule_time not in executed_today:
                            self.log(f"\n{'='*50}", force_update=True)
                            self.log(f"[リール視聴 スケジュール実行] {schedule['hour']:02d}:{schedule['minute']:02d}", force_update=True)
                            self.log(f"{'='*50}", force_update=True)
                            executed_today.add(schedule_time)

                            # リール視聴自動操作を実行
                            self.root.after(0, self._execute_scheduled_automation)

                # 新規動画閲覧スケジュールをチェック
                if self.new_video_schedule_enabled.get():
                    for schedule in self.new_video_schedules:
                        schedule_time = (schedule['hour'], schedule['minute'])

                        # 現在時刻と一致し、まだ今日実行していない場合
                        if schedule_time == current_time and schedule_time not in new_video_executed_today:
                            self.log(f"\n{'='*50}", force_update=True)
                            self.log(f"[新規動画閲覧 スケジュール実行] {schedule['hour']:02d}:{schedule['minute']:02d}", force_update=True)
                            self.log(f"{'='*50}", force_update=True)
                            new_video_executed_today.add(schedule_time)

                            # 新規動画閲覧自動操作を実行
                            self.root.after(0, self._execute_scheduled_new_video_automation)

                # 30秒待機（1分に2回チェック）
                time.sleep(30)

            except Exception as e:
                self.log(f"✗ スケジュールチェックエラー: {str(e)}")
                import traceback
                self.log(f"[デバッグ] エラー詳細:\n{traceback.format_exc()}")
                time.sleep(60)

    def _execute_scheduled_automation(self):
        """スケジュールから自動操作を実行"""
        self.log("[デバッグ] _execute_scheduled_automation が呼び出されました")

        # チェックされたプロファイルがあるか確認
        checked_profiles = self.get_checked_profiles()
        self.log(f"[デバッグ] チェックされたプロファイル数: {len(checked_profiles)}")

        if not checked_profiles:
            self.log("[警告] プロファイルが選択されていません。スケジュール実行をスキップしました。")
            return

        # 自動操作を開始（start_automationと同じ処理）
        self.log("=" * 50, force_update=True)
        self.log("[スケジュール] 自動操作を開始します")
        self.log(f"選択プロファイル数: {len(checked_profiles)}件")
        self.log("=" * 50, force_update=True)

        # 別スレッドで自動操作を実行（スケジュール実行であることを示すフラグを渡す）
        thread = threading.Thread(
            target=self._run_automation_thread,
            args=(checked_profiles, True),  # is_scheduled=True
            daemon=True
        )
        thread.start()
        self.log("[デバッグ] 自動操作スレッドを開始しました（スケジュール実行）")

    def _execute_scheduled_new_video_automation(self):
        """スケジュールから新規動画閲覧自動操作を実行"""
        self.log("[デバッグ] _execute_scheduled_new_video_automation が呼び出されました")

        # チェックされたプロファイルがあるか確認
        checked_profiles = self.get_checked_profiles()
        self.log(f"[デバッグ] チェックされたプロファイル数: {len(checked_profiles)}")

        if not checked_profiles:
            self.log("[警告] プロファイルが選択されていません。新規動画閲覧スケジュール実行をスキップしました。")
            return

        # スプレッドシートURLまたはExcelファイルが設定されているか確認
        spreadsheet_url = self.new_video_spreadsheet_url.get().strip()
        excel_path = self.new_video_excel_file_path.get()
        if not spreadsheet_url and not excel_path:
            self.log("[警告] 新規動画閲覧用のスプレッドシートURLまたはExcelファイルが設定されていません。スケジュール実行をスキップしました。")
            return

        # 新規動画閲覧自動操作を開始
        self.log("=" * 50, force_update=True)
        self.log("[スケジュール] 新規動画閲覧自動操作を開始します")
        self.log(f"選択プロファイル数: {len(checked_profiles)}件")
        self.log("=" * 50, force_update=True)

        # 別スレッドで新規動画閲覧自動操作を実行（スケジュール実行）
        thread = threading.Thread(
            target=self._run_new_video_automation_thread,
            args=(checked_profiles, True),  # is_scheduled=True
            daemon=True
        )
        thread.start()
        self.log("[デバッグ] 新規動画閲覧自動操作スレッドを開始しました（スケジュール実行）")

    def write_execution_log(self, execution_type, profile_results):
        """
        実行ログをGoogleスプレッドシートに書き込み（バッチ処理でAPI制限を回避）
        Args:
            execution_type: 実行タイプ（'リール視聴', 'フォロー', '新規動画閲覧'）
            profile_results: プロファイルごとの実行結果リスト
                            [{'profile_name': str, 'success_count': int, 'error_count': int, 'errors': list}]
        """
        try:
            # ログ用スプレッドシートURLが設定されていない場合はスキップ
            log_url = self.log_spreadsheet_url.get().strip()
            if not log_url:
                self.log("[ログ] ログ用スプレッドシートが設定されていません - スキップ")
                return

            # Google Sheets APIが初期化されていない場合はスキップ
            if not self.sheets_manager.client:
                self.log("[ログ] Google Sheets APIが初期化されていません - スキップ")
                return

            # ログシートを作成（存在しない場合）
            sheet_name = self.log_sheet_name.get().strip() or "実行ログ"
            self.sheets_manager.create_log_sheet_if_not_exists(log_url, sheet_name)

            # 実行日時
            execution_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # 全プロファイルのログデータをまとめて作成
            all_log_data = []
            for result in profile_results:
                profile_name = result.get('profile_name', '不明')
                success_count = result.get('success_count', 0)
                error_count = result.get('error_count', 0)
                errors = result.get('errors', [])

                # いいね・ブックマーク・コメントの結果
                like_success = result.get('like_success', 0)
                like_total = result.get('like_total', 0)
                bookmark_success = result.get('bookmark_success', 0)
                bookmark_total = result.get('bookmark_total', 0)
                comment_success = result.get('comment_success', 0)
                comment_total = result.get('comment_total', 0)

                # 成功数/実行数のフォーマット
                like_text = f"{like_success}/{like_total}" if like_total > 0 else "-"
                bookmark_text = f"{bookmark_success}/{bookmark_total}" if bookmark_total > 0 else "-"
                comment_text = f"{comment_success}/{comment_total}" if comment_total > 0 else "-"

                # エラー内容を簡潔にまとめる（最大3件まで）
                error_summary = ""
                if errors:
                    error_summary = "; ".join(errors[:3])
                    if len(errors) > 3:
                        error_summary += f" ...他{len(errors)-3}件"

                # ログデータ: [実行日時, 実行タイプ, プロファイル名, 視聴動画数, エラー件数, いいね, ブックマーク, コメント, エラー内容]
                log_data = [
                    execution_time,
                    execution_type,
                    profile_name,
                    success_count,
                    error_count,
                    like_text,
                    bookmark_text,
                    comment_text,
                    error_summary
                ]
                all_log_data.append(log_data)

            # バッチでスプレッドシートに追記（API制限回避）
            self.sheets_manager.append_logs_batch(log_url, sheet_name, all_log_data)

            self.log(f"[OK] 実行ログをスプレッドシートに記録しました ({len(profile_results)}件)")

        except Exception as e:
            self.log(f"[ERROR] ログ書き込みエラー: {str(e)}")

    def get_api_base_url(self) -> str:
        """APIのベースURLを取得"""
        return f"{self.api_host.get()}:{self.api_port.get()}"

    def log(self, message: str, force_update=False):
        """ログメッセージを表示"""
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        # 強制更新フラグがある場合のみGUIを更新（パフォーマンス改善）
        if force_update:
            self.root.update_idletasks()

    def update_progress(self, current, total, status_text=None):
        """進捗状況を更新"""
        if total > 0:
            progress = (current / total) * 100
            self.progress_var.set(progress)
            self.root.after(0, lambda: self.progress_percent_label.config(text=f"{progress:.1f}%"))
        if status_text:
            self.progress_text.set(status_text)
        self.root.update_idletasks()

    def reset_progress(self):
        """進捗状況をリセット"""
        self.progress_var.set(0)
        self.progress_text.set("待機中")
        self.current_task_name.set("")
        self.root.after(0, lambda: self.progress_percent_label.config(text="0%"))
        self.update_queue_display()

    def update_queue_display(self):
        """キュー待ち件数表示を更新"""
        with self.task_queue_lock:
            count = len(self.task_queue)
        self.queue_count_var.set(f"{count}件")

    def add_task_to_queue(self, task_name, task_func, *args, **kwargs):
        """タスクをキューに追加"""
        with self.task_queue_lock:
            self.task_queue.append({
                'name': task_name,
                'func': task_func,
                'args': args,
                'kwargs': kwargs
            })
            self.log(f"[キュー] タスク追加: {task_name}（待機中: {len(self.task_queue)}件）")
        self.update_queue_display()

        # 実行中でなければキュー処理を開始
        if not self.is_automation_running:
            self.process_task_queue()

    def process_task_queue(self):
        """キューからタスクを取り出して実行"""
        with self.task_queue_lock:
            if not self.task_queue or self.is_automation_running:
                return
            task = self.task_queue.pop(0)
            self.is_automation_running = True

        self.update_queue_display()
        self.current_task_name.set(task['name'])
        self.progress_text.set("実行中")
        self.execution_start_time = time.time()

        self.log(f"[キュー] タスク開始: {task['name']}")

        # タスクを別スレッドで実行
        def run_task():
            try:
                task['func'](*task['args'], **task['kwargs'])
            finally:
                self.is_automation_running = False
                # 次のタスクを処理
                self.root.after(100, self.process_task_queue)

        thread = threading.Thread(target=run_task, daemon=True)
        thread.start()

    def format_elapsed_time(self, seconds):
        """経過時間をフォーマット"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        if hours > 0:
            return f"{hours}時間{minutes}分{secs}秒"
        elif minutes > 0:
            return f"{minutes}分{secs}秒"
        else:
            return f"{secs}秒"

    def get_elapsed_time_str(self):
        """実行開始からの経過時間を取得"""
        if self.execution_start_time:
            elapsed = time.time() - self.execution_start_time
            return self.format_elapsed_time(elapsed)
        return "不明"

    def test_connection(self):
        """API接続テスト"""
        try:
            base_url = self.get_api_base_url()
            self.log(f"接続テスト中: {base_url}")

            # ステータス確認のエンドポイント
            response = requests.get(f"{base_url}/status", timeout=5)

            if response.status_code == 200:
                self.connection_status.config(text="接続成功", foreground="green")
                self.log("✓ API接続成功")
                messagebox.showinfo("成功", "AdsPower APIに接続できました")
            else:
                self.connection_status.config(text="接続失敗", foreground="red")
                self.log(f"✗ 接続失敗: ステータスコード {response.status_code}")
                messagebox.showerror("エラー", f"接続失敗: {response.status_code}")
        except requests.exceptions.ConnectionError:
            self.connection_status.config(text="接続失敗", foreground="red")
            self.log("✗ 接続失敗: AdsPowerが起動していない可能性があります")
            messagebox.showerror("エラー", "AdsPowerに接続できません。\nAdsPowerが起動しているか確認してください。")
        except Exception as e:
            self.connection_status.config(text="接続失敗", foreground="red")
            self.log(f"✗ エラー: {str(e)}")
            messagebox.showerror("エラー", f"エラーが発生しました: {str(e)}")

    def fetch_groups(self):
        """グループ一覧を取得"""
        try:
            base_url = self.get_api_base_url()
            self.log("グループ一覧を取得中...")

            # ページサイズを大きく設定して全グループを取得
            params = {
                'page_size': 1000  # 大きなページサイズを指定
            }

            response = requests.get(f"{base_url}/api/v1/group/list", params=params)

            if response.status_code == 200:
                data = response.json()

                # デバッグ: レスポンスをログに出力
                self.log(f"[デバッグ] API Response Code: {data.get('code')}")

                if data.get('code') == 0:
                    # データ構造を確認
                    response_data = data.get('data', {})
                    self.groups = response_data.get('list', [])

                    # デバッグ情報
                    total_count = response_data.get('total', len(self.groups))
                    self.log(f"[デバッグ] Total groups: {total_count}, Fetched: {len(self.groups)}")

                    self.group_listbox.delete(0, tk.END)

                    for group in self.groups:
                        group_name = group.get('group_name', 'Unnamed')
                        group_id = group.get('group_id', '')
                        self.group_listbox.insert(tk.END, f"{group_name} (ID: {group_id})")

                    self.log(f"✓ グループを{len(self.groups)}件取得しました")
                    messagebox.showinfo("成功", f"{len(self.groups)}件のグループを取得しました")
                else:
                    self.log(f"✗ APIエラー: {data.get('msg', 'Unknown error')}")
                    self.log(f"[デバッグ] Full response: {json.dumps(data, ensure_ascii=False)}")
                    messagebox.showerror("エラー", f"グループ取得失敗: {data.get('msg')}")
            else:
                self.log(f"✗ HTTPエラー: {response.status_code}")
                messagebox.showerror("エラー", f"HTTP {response.status_code}")
        except Exception as e:
            self.log(f"✗ エラー: {str(e)}")
            messagebox.showerror("エラー", f"グループ取得エラー: {str(e)}")

    def on_group_select(self, event):
        """グループが選択されたときの処理"""
        selection = self.group_listbox.curselection()
        if selection:
            index = selection[0]
            if index < len(self.groups):
                self.selected_group_id = self.groups[index].get('group_id')
                self.log(f"グループ選択: {self.groups[index].get('group_name')}")

    def fetch_profiles(self):
        """選択したグループのプロファイルを取得（全ページ対応）"""
        if not self.selected_group_id:
            messagebox.showwarning("警告", "先にグループを選択してください")
            return

        try:
            base_url = self.get_api_base_url()
            self.log(f"プロファイル取得中 (グループID: {self.selected_group_id})...")

            # 全プロファイルを格納するリスト
            all_profiles = []
            page = 1
            page_size = 100

            # 全ページを取得するループ
            while True:
                params = {
                    'group_id': self.selected_group_id,
                    'page': page,
                    'page_size': page_size
                }

                # 2ページ目以降は少し待機（APIレート制限対策）
                if page > 1:
                    self.log(f"[API制限対策] 1秒待機中...")
                    time.sleep(1)

                self.log(f"[デバッグ] ページ {page} を取得中... (パラメータ: {params})")
                response = requests.get(f"{base_url}/api/v1/user/list", params=params)

                if response.status_code == 200:
                    data = response.json()
                    self.log(f"[デバッグ] レスポンスコード: {data.get('code')}")

                    if data.get('code') == 0:
                        response_data = data.get('data', {})
                        profiles = response_data.get('list', [])
                        total_count = response_data.get('total', 0)
                        page_info = response_data.get('page', page)
                        page_size_info = response_data.get('page_size', page_size)

                        self.log(f"[デバッグ] 取得件数: {len(profiles)}, 累計: {len(all_profiles)}, Total: {total_count}")
                        self.log(f"[デバッグ] レスポンスのpage情報: page={page_info}, page_size={page_size_info}")

                        # データがない場合は終了
                        if len(profiles) == 0:
                            self.log(f"[デバッグ] プロファイルが0件のため終了")
                            break

                        # 取得したプロファイルを追加
                        all_profiles.extend(profiles)

                        # total_countが正しく取得できている場合は表示
                        if total_count > 0:
                            self.log(f"  ページ {page}: {len(profiles)}件取得 (累計: {len(all_profiles)}/{total_count}件)")
                        else:
                            self.log(f"  ページ {page}: {len(profiles)}件取得 (累計: {len(all_profiles)}件)")

                        # 終了条件チェック
                        # 1. total_countが有効な場合：全件取得完了
                        if total_count > 0 and len(all_profiles) >= total_count:
                            self.log(f"[デバッグ] 全件取得完了 ({len(all_profiles)}/{total_count})")
                            break

                        # 2. total_countが0または無効な場合：取得件数がpage_size未満なら最終ページ
                        if len(profiles) < page_size:
                            self.log(f"[デバッグ] 取得件数({len(profiles)})がpage_size({page_size})未満のため最終ページ")
                            break

                        # 最大50ページまで（安全装置）
                        if page >= 50:
                            self.log(f"[警告] 最大ページ数に達したため終了")
                            break

                        # 次のページへ
                        page += 1
                    else:
                        self.log(f"✗ APIエラー: {data.get('msg', 'Unknown error')}")
                        self.log(f"[デバッグ] 完全なレスポンス: {json.dumps(data, ensure_ascii=False)}")
                        messagebox.showerror("エラー", f"プロファイル取得失敗: {data.get('msg')}")
                        return
                else:
                    self.log(f"✗ HTTPエラー: {response.status_code}")
                    messagebox.showerror("エラー", f"HTTP {response.status_code}")
                    return

            # 取得完了
            self.profiles = all_profiles
            self.log(f"[デバッグ] 最終取得件数: {len(self.profiles)}件")

            # ツリービューをクリア
            for item in self.profile_tree.get_children():
                self.profile_tree.delete(item)

            # チェック状態をクリア
            self.profile_checked.clear()

            # プロファイルを追加
            for profile in self.profiles:
                user_id = profile.get('user_id', '')
                name = profile.get('name', '')
                group_name = profile.get('group_name', '')
                remark = profile.get('remark', '')

                # チェックボックス未選択状態で追加
                item_id = self.profile_tree.insert('', 'end', text="☐",
                                                   values=(user_id, name, group_name, remark))
                self.profile_checked[item_id] = False

            self.log(f"✓ プロファイルを全{len(self.profiles)}件取得しました (全{page}ページ)")
            messagebox.showinfo("成功", f"{len(self.profiles)}件のプロファイルを取得しました")

        except Exception as e:
            self.log(f"✗ エラー: {str(e)}")
            import traceback
            self.log(f"[デバッグ] スタックトレース: {traceback.format_exc()}")
            messagebox.showerror("エラー", f"プロファイル取得エラー: {str(e)}")

    def open_browser(self):
        """選択したプロファイルのブラウザを起動"""
        selected_items = self.profile_tree.selection()
        if not selected_items:
            messagebox.showwarning("警告", "プロファイルを選択してください")
            return

        try:
            base_url = self.get_api_base_url()

            for item in selected_items:
                values = self.profile_tree.item(item)['values']
                user_id = values[0]

                self.log(f"ブラウザ起動中 (User ID: {user_id})...")

                params = {'user_id': user_id}
                response = requests.get(f"{base_url}/api/v1/browser/start", params=params)

                if response.status_code == 200:
                    data = response.json()
                    if data.get('code') == 0:
                        self.log(f"✓ ブラウザ起動成功: {user_id}")
                    else:
                        self.log(f"✗ ブラウザ起動失敗: {data.get('msg')}")
                        messagebox.showerror("エラー", f"起動失敗: {data.get('msg')}")
                else:
                    self.log(f"✗ HTTPエラー: {response.status_code}")

            messagebox.showinfo("完了", "選択したブラウザの起動を試みました")
        except Exception as e:
            self.log(f"✗ エラー: {str(e)}")
            messagebox.showerror("エラー", f"ブラウザ起動エラー: {str(e)}")

    def close_browser(self):
        """選択したプロファイルのブラウザを閉じる"""
        selected_items = self.profile_tree.selection()
        if not selected_items:
            messagebox.showwarning("警告", "プロファイルを選択してください")
            return

        try:
            base_url = self.get_api_base_url()

            for item in selected_items:
                values = self.profile_tree.item(item)['values']
                user_id = values[0]

                self.log(f"ブラウザ停止中 (User ID: {user_id})...")

                params = {'user_id': user_id}
                response = requests.get(f"{base_url}/api/v1/browser/stop", params=params)

                if response.status_code == 200:
                    data = response.json()
                    if data.get('code') == 0:
                        self.log(f"✓ ブラウザ停止成功: {user_id}")
                    else:
                        self.log(f"✗ ブラウザ停止失敗: {data.get('msg')}")
                        messagebox.showerror("エラー", f"停止失敗: {data.get('msg')}")
                else:
                    self.log(f"✗ HTTPエラー: {response.status_code}")

            messagebox.showinfo("完了", "選択したブラウザの停止を試みました")
        except Exception as e:
            self.log(f"✗ エラー: {str(e)}")
            messagebox.showerror("エラー", f"ブラウザ停止エラー: {str(e)}")

    def select_excel_file(self):
        """Excelファイル選択ダイアログを表示（リール視聴用）"""
        file_path = filedialog.askopenfilename(
            title="Excelファイルを選択（リール視聴用）",
            filetypes=[("Excelファイル", "*.xlsx *.xls"), ("全てのファイル", "*.*")]
        )
        if file_path:
            self.excel_file_path.set(file_path)
            self.log(f"リール視聴用Excelファイル選択: {os.path.basename(file_path)}")
            self.save_settings()

    def select_follow_excel_file(self):
        """Excelファイル選択ダイアログを表示（フォロー用）"""
        file_path = filedialog.askopenfilename(
            title="Excelファイルを選択（フォロー用）",
            filetypes=[("Excelファイル", "*.xlsx *.xls"), ("全てのファイル", "*.*")]
        )
        if file_path:
            self.follow_excel_file_path.set(file_path)
            self.log(f"フォロー用Excelファイル選択: {os.path.basename(file_path)}")
            self.save_settings()

    def select_comment_excel_file(self):
        """Excelファイル選択ダイアログを表示（コメント用）"""
        file_path = filedialog.askopenfilename(
            title="Excelファイルを選択（コメント用）",
            filetypes=[("Excelファイル", "*.xlsx *.xls"), ("全てのファイル", "*.*")]
        )
        if file_path:
            self.comment_excel_file_path.set(file_path)
            self.log(f"コメント用Excelファイル選択: {os.path.basename(file_path)}")
            self.save_settings()

    def select_new_video_excel_file(self):
        """Excelファイル選択ダイアログを表示（新規動画閲覧用）"""
        file_path = filedialog.askopenfilename(
            title="Excelファイルを選択（新規動画閲覧用）",
            filetypes=[("Excelファイル", "*.xlsx *.xls"), ("全てのファイル", "*.*")]
        )
        if file_path:
            self.new_video_excel_file_path.set(file_path)
            self.log(f"新規動画閲覧用Excelファイル選択: {os.path.basename(file_path)}")
            self.save_settings()

    def load_comment_texts(self):
        """スプレッドシートまたはExcelファイルからA列のコメントテキストを読み込み（A2から開始、空白で終了）"""
        try:
            # スプレッドシートURLが設定されている場合はスプレッドシートから読み込み
            spreadsheet_url = self.comment_spreadsheet_url.get().strip()
            if spreadsheet_url:
                self.log(f"[コメント] スプレッドシートから読み込み中...")
                sheet_name = self.comment_sheet_name.get().strip() if self.comment_sheet_name.get().strip() else None
                comments = self.sheets_manager.read_column_a(spreadsheet_url, sheet_name, start_row=2)  # A2から開始
                self.comment_texts = comments  # 成功時に保存
                self.log(f"✓ スプレッドシートから{len(comments)}件のコメントを読み込みました（A2～A{len(comments)+1}）")
                return comments

            # 旧Excel方式（互換性のため）
            excel_path = self.comment_excel_file_path.get()
            if not excel_path:
                self.comment_texts = []  # 空リストをセット
                raise ValueError("スプレッドシートURLまたはExcelファイルパスが設定されていません")

            workbook = openpyxl.load_workbook(excel_path)
            sheet = workbook.active

            comments = []
            # A2から開始（min_row=2）、空白セルに到達したら終了
            for row in sheet.iter_rows(min_row=2, max_col=1, values_only=True):
                # 空白セルに到達したら終了
                if not row[0] or not isinstance(row[0], str) or not row[0].strip():
                    break

                comment_text = row[0].strip()
                comments.append(comment_text)

            workbook.close()
            self.comment_texts = comments  # 成功時に保存
            self.log(f"✓ Excelから{len(comments)}件のコメントを読み込みました（A2～A{len(comments)+1}）")
            return comments
        except Exception as e:
            self.comment_texts = []  # エラー時は空リストをセット
            self.log(f"✗ コメントデータ読み込みエラー: {str(e)}")
            raise

    def toggle_profile_check(self, event):
        """プロファイルのチェックボックスをトグル"""
        region = self.profile_tree.identify("region", event.x, event.y)
        if region == "tree":
            item = self.profile_tree.identify_row(event.y)
            if item:
                # チェック状態をトグル
                current_state = self.profile_checked.get(item, False)
                new_state = not current_state
                self.profile_checked[item] = new_state

                # 表示を更新
                if new_state:
                    self.profile_tree.item(item, text="☑")
                else:
                    self.profile_tree.item(item, text="☐")

    def select_all_profiles(self):
        """全てのプロファイルを選択"""
        for item in self.profile_tree.get_children():
            self.profile_checked[item] = True
            self.profile_tree.item(item, text="☑")
        self.log("全プロファイルを選択しました")

    def deselect_all_profiles(self):
        """全てのプロファイルの選択を解除"""
        for item in self.profile_tree.get_children():
            self.profile_checked[item] = False
            self.profile_tree.item(item, text="☐")
        self.log("全プロファイルの選択を解除しました")

    def get_checked_profiles(self):
        """チェックされたプロファイルのリストを取得"""
        checked = []
        for item in self.profile_tree.get_children():
            if self.profile_checked.get(item, False):
                values = self.profile_tree.item(item)['values']
                user_id = values[0]
                name = values[1]
                checked.append({'item_id': item, 'user_id': user_id, 'name': name})
        return checked

    def save_settings(self):
        """設定をJSONファイルに保存"""
        try:
            settings = {
                'api_host': self.api_host.get(),
                'api_port': self.api_port.get(),
                # スプレッドシート設定
                'spreadsheet_url': self.spreadsheet_url.get(),
                'sheet_name': self.sheet_name.get(),
                'viewing_duration': self.viewing_duration.get(),
                'scroll_count': self.scroll_count.get(),
                'video_loop_count': self.video_loop_count.get(),
                'account_loop_count': self.account_loop_count.get(),
                'enable_like': self.enable_like.get(),
                'like_frequency': self.like_frequency.get(),
                'enable_bookmark': self.enable_bookmark.get(),
                'bookmark_frequency': self.bookmark_frequency.get(),
                'enable_comment': self.enable_comment.get(),
                'comment_frequency': self.comment_frequency.get(),
                'comment_spreadsheet_url': self.comment_spreadsheet_url.get(),
                'comment_sheet_name': self.comment_sheet_name.get(),
                'comment_index': self.comment_index,
                'parallel_browser_count': self.parallel_browser_count.get(),
                'schedule_enabled': self.schedule_enabled.get(),
                'schedules': self.schedules,
                'new_video_schedule_enabled': self.new_video_schedule_enabled.get(),
                'new_video_schedules': self.new_video_schedules,
                'follow_spreadsheet_url': self.follow_spreadsheet_url.get(),
                'follow_sheet_name': self.follow_sheet_name.get(),
                'follow_count': self.follow_count.get(),
                'new_video_spreadsheet_url': self.new_video_spreadsheet_url.get(),
                'new_video_sheet_name': self.new_video_sheet_name.get(),
                'new_video_count': self.new_video_count.get(),
                'new_video_viewing_duration': self.new_video_viewing_duration.get(),
                'new_video_enable_like': self.new_video_enable_like.get(),
                'new_video_like_frequency': self.new_video_like_frequency.get(),
                'new_video_enable_bookmark': self.new_video_enable_bookmark.get(),
                'new_video_bookmark_frequency': self.new_video_bookmark_frequency.get(),
                'new_video_enable_comment': self.new_video_enable_comment.get(),
                'new_video_comment_frequency': self.new_video_comment_frequency.get(),
                'log_spreadsheet_url': self.log_spreadsheet_url.get(),
                'log_sheet_name': self.log_sheet_name.get(),
                # ヘッドレスモード設定
                'headless_mode': self.headless_mode.get(),
                # 旧Excel設定（互換性のため）
                'excel_file_path': self.excel_file_path.get(),
                'comment_excel_file_path': self.comment_excel_file_path.get(),
                'follow_excel_file_path': self.follow_excel_file_path.get(),
                'new_video_excel_file_path': self.new_video_excel_file_path.get()
            }

            with open(self.settings_file, 'w', encoding='utf-8') as f:
                json.dump(settings, f, ensure_ascii=False, indent=2)

            self.log("設定を保存しました")
        except Exception as e:
            self.log(f"✗ 設定保存エラー: {str(e)}")

    def load_settings(self):
        """設定をJSONファイルから読み込み"""
        try:
            if os.path.exists(self.settings_file):
                with open(self.settings_file, 'r', encoding='utf-8') as f:
                    settings = json.load(f)

                self.api_host.set(settings.get('api_host', 'http://local.adspower.net'))
                self.api_port.set(settings.get('api_port', '50325'))
                # スプレッドシート設定
                self.spreadsheet_url.set(settings.get('spreadsheet_url', ''))
                self.sheet_name.set(settings.get('sheet_name', ''))
                self.viewing_duration.set(settings.get('viewing_duration', 30))
                self.scroll_count.set(settings.get('scroll_count', 5))
                self.video_loop_count.set(settings.get('video_loop_count', 5))
                self.account_loop_count.set(settings.get('account_loop_count', 3))
                self.enable_like.set(settings.get('enable_like', False))
                self.like_frequency.set(settings.get('like_frequency', 5))
                self.enable_bookmark.set(settings.get('enable_bookmark', False))
                self.bookmark_frequency.set(settings.get('bookmark_frequency', 5))
                self.enable_comment.set(settings.get('enable_comment', False))
                self.comment_frequency.set(settings.get('comment_frequency', 5))
                self.comment_spreadsheet_url.set(settings.get('comment_spreadsheet_url', ''))
                self.comment_sheet_name.set(settings.get('comment_sheet_name', ''))
                self.comment_index = settings.get('comment_index', 0)
                self.parallel_browser_count.set(settings.get('parallel_browser_count', 1))
                self.schedule_enabled.set(settings.get('schedule_enabled', False))
                self.schedules = settings.get('schedules', [])
                self.new_video_schedule_enabled.set(settings.get('new_video_schedule_enabled', False))
                self.new_video_schedules = settings.get('new_video_schedules', [])
                self.follow_spreadsheet_url.set(settings.get('follow_spreadsheet_url', ''))
                self.follow_sheet_name.set(settings.get('follow_sheet_name', ''))
                self.follow_count.set(settings.get('follow_count', 10))
                self.new_video_spreadsheet_url.set(settings.get('new_video_spreadsheet_url', ''))
                self.new_video_sheet_name.set(settings.get('new_video_sheet_name', ''))
                self.new_video_count.set(settings.get('new_video_count', 10))
                self.new_video_viewing_duration.set(settings.get('new_video_viewing_duration', 20))
                self.new_video_enable_like.set(settings.get('new_video_enable_like', False))
                self.new_video_like_frequency.set(settings.get('new_video_like_frequency', 10))
                self.new_video_enable_bookmark.set(settings.get('new_video_enable_bookmark', False))
                self.new_video_bookmark_frequency.set(settings.get('new_video_bookmark_frequency', 20))
                self.new_video_enable_comment.set(settings.get('new_video_enable_comment', False))
                self.new_video_comment_frequency.set(settings.get('new_video_comment_frequency', 40))
                self.log_spreadsheet_url.set(settings.get('log_spreadsheet_url', ''))
                self.log_sheet_name.set(settings.get('log_sheet_name', '実行ログ'))
                # ヘッドレスモード設定（デフォルトTrue: 通常運用時はブラウザ非表示）
                self.headless_mode.set(settings.get('headless_mode', True))
                # 旧Excel設定（互換性のため）
                self.excel_file_path.set(settings.get('excel_file_path', ''))
                self.comment_excel_file_path.set(settings.get('comment_excel_file_path', ''))
                self.follow_excel_file_path.set(settings.get('follow_excel_file_path', ''))
                self.new_video_excel_file_path.set(settings.get('new_video_excel_file_path', ''))

                # スケジュールリストを表示
                self.refresh_schedule_list()
                self.refresh_new_video_schedule_list()

                # 次回実行予定を更新
                self.update_next_schedule()
                self.update_next_new_video_schedule()

                # スケジュールが有効な場合はチェッカーを開始
                if self.schedule_enabled.get() and self.schedules:
                    self.start_schedule_checker()

                # 新規動画閲覧スケジュールが有効な場合もチェッカーを開始
                if self.new_video_schedule_enabled.get() and self.new_video_schedules:
                    if not self.schedule_running:  # まだ開始していない場合のみ
                        self.start_schedule_checker()

        except Exception as e:
            # 設定ファイルが読めない場合はデフォルト値を使用
            pass

    def start_automation(self):
        """自動操作を開始"""
        # Excelファイルのチェック
        if not self.excel_file_path.get():
            messagebox.showerror("エラー", "Excelファイルを選択してください")
            return

        if not os.path.exists(self.excel_file_path.get()):
            messagebox.showerror("エラー", "指定されたExcelファイルが存在しません")
            return

        # チェックされたプロファイルを取得
        checked_profiles = self.get_checked_profiles()
        if not checked_profiles:
            messagebox.showerror("エラー", "実行するプロファイルを選択してください")
            return

        self.log("=" * 50, force_update=True)
        self.log("自動操作を開始します")
        self.log(f"Excelファイル: {os.path.basename(self.excel_file_path.get())}")
        self.log(f"スクロール回数: {self.scroll_count.get()}回")
        self.log(f"閲覧時間: {self.viewing_duration.get()}秒")
        self.log(f"動画ループ回数: {self.video_loop_count.get()}回")
        self.log(f"アカウントループ回数: {self.account_loop_count.get()}回")
        self.log(f"同時実行ブラウザ数: {self.parallel_browser_count.get()}個")
        self.log(f"いいね: {'有効' if self.enable_like.get() else '無効'}")
        self.log(f"ブックマーク: {'有効' if self.enable_bookmark.get() else '無効'}")
        self.log(f"選択プロファイル数: {len(checked_profiles)}件")
        self.log("=" * 50, force_update=True)

        # タスクキューに追加（実行中の場合はキュー待ちになる）
        if self.is_automation_running:
            messagebox.showinfo("キュー追加", "現在別のタスクが実行中です。\nキューに追加して順番待ちします。")

        self.add_task_to_queue(
            "リール視聴",
            self._run_automation_thread,
            checked_profiles
        )

    def _run_automation_thread(self, checked_profiles, is_scheduled=False):
        """自動操作を別スレッドで実行"""
        try:
            profile_results = self.execute_automation(checked_profiles)

            # 手動実行でもスケジュール実行でも、常にログを記録
            if profile_results:
                execution_type = 'リール視聴（スケジュール）' if is_scheduled else 'リール視聴（手動）'
                self.log(f"[ログ記録] 実行ログをスプレッドシートに書き込み中...")
                self.write_execution_log(execution_type, profile_results)
                self.log(f"[ログ記録] ✓ 実行ログを書き込みました")

        except Exception as e:
            self.log(f"✗ 自動操作エラー: {str(e)}", force_update=True)
            # メインスレッドでメッセージボックスを表示
            self.root.after(0, lambda: messagebox.showerror("エラー",
                f"自動操作中にエラーが発生しました:\n{str(e)}"))

    def load_excel_links(self):
        """スプレッドシートまたはExcelファイルからA列のリンクを読み込み（リール視聴用）"""
        try:
            # スプレッドシートURLが設定されている場合はスプレッドシートから読み込み
            spreadsheet_url = self.spreadsheet_url.get().strip()
            if spreadsheet_url:
                self.log(f"スプレッドシートから読み込み中...")
                sheet_name = self.sheet_name.get().strip() if self.sheet_name.get().strip() else None
                links = self.sheets_manager.read_column_a(spreadsheet_url, sheet_name, start_row=1)

                # Instagramのリンクのみをフィルタ
                instagram_links = [link for link in links if 'instagram.com' in link]
                self.log(f"✓ スプレッドシートから{len(instagram_links)}件のリンクを読み込みました")
                return instagram_links

            # 旧Excel方式（互換性のため）
            excel_path = self.excel_file_path.get()
            if not excel_path:
                raise ValueError("スプレッドシートURLまたはExcelファイルパスが設定されていません")

            workbook = openpyxl.load_workbook(excel_path)
            sheet = workbook.active

            links = []
            for row in sheet.iter_rows(min_row=1, max_col=1, values_only=True):
                if row[0] and isinstance(row[0], str) and row[0].strip():
                    link = row[0].strip()
                    if 'instagram.com' in link:
                        links.append(link)

            workbook.close()
            self.log(f"✓ Excelから{len(links)}件のリンクを読み込みました")
            return links
        except Exception as e:
            self.log(f"✗ データ読み込みエラー: {str(e)}")
            raise

    def load_follow_links(self):
        """スプレッドシートまたはExcelファイルからA列のリンクを読み込み（フォロー用）"""
        try:
            # スプレッドシートURLが設定されている場合はスプレッドシートから読み込み
            spreadsheet_url = self.follow_spreadsheet_url.get().strip()
            if spreadsheet_url:
                self.log(f"[フォロー] スプレッドシートから読み込み中...")
                sheet_name = self.follow_sheet_name.get().strip() if self.follow_sheet_name.get().strip() else None
                links = self.sheets_manager.read_column_a(spreadsheet_url, sheet_name, start_row=1)

                # Instagramのリンクのみをフィルタ
                instagram_links = [link for link in links if 'instagram.com' in link]
                self.log(f"✓ フォロー用スプレッドシートから{len(instagram_links)}件のリンクを読み込みました")
                return instagram_links

            # 旧Excel方式（互換性のため）
            excel_path = self.follow_excel_file_path.get()
            if not excel_path:
                raise ValueError("スプレッドシートURLまたはExcelファイルパスが設定されていません")

            self.log(f"[デバッグ] Excelファイル読み込み中: {excel_path}")

            if not os.path.exists(excel_path):
                self.log(f"✗ Excelファイルが存在しません: {excel_path}")
                raise FileNotFoundError(f"ファイルが見つかりません: {excel_path}")

            workbook = openpyxl.load_workbook(excel_path)
            sheet = workbook.active

            links = []
            for row in sheet.iter_rows(min_row=1, max_col=1, values_only=True):
                if row[0] and isinstance(row[0], str) and row[0].strip():
                    link = row[0].strip()
                    if 'instagram.com' in link:
                        links.append(link)

            workbook.close()
            self.log(f"✓ フォロー用Excelから{len(links)}件のリンクを読み込みました")
            return links
        except Exception as e:
            self.log(f"✗ フォロー用データ読み込みエラー: {str(e)}")
            import traceback
            self.log(f"[デバッグ] エラー詳細:\n{traceback.format_exc()}")
            raise

    def load_new_video_links(self):
        """スプレッドシートまたはExcelファイルからA列のリンクを読み込み（新規動画閲覧用）"""
        try:
            # スプレッドシートURLが設定されている場合はスプレッドシートから読み込み
            spreadsheet_url = self.new_video_spreadsheet_url.get().strip()
            if spreadsheet_url:
                self.log(f"[新規動画閲覧] スプレッドシートから読み込み中...")
                sheet_name = self.new_video_sheet_name.get().strip() if self.new_video_sheet_name.get().strip() else None
                links = self.sheets_manager.read_column_a(spreadsheet_url, sheet_name, start_row=1)

                # Instagramのリンクのみをフィルタ
                instagram_links = [link for link in links if 'instagram.com' in link]
                self.log(f"✓ 新規動画閲覧用スプレッドシートから{len(instagram_links)}件のリンクを読み込みました")
                return instagram_links

            # 旧Excel方式（互換性のため）
            excel_path = self.new_video_excel_file_path.get()
            if not excel_path:
                raise ValueError("スプレッドシートURLまたはExcelファイルパスが設定されていません")

            self.log(f"[新規動画閲覧] Excelファイル読み込み中: {excel_path}")

            if not os.path.exists(excel_path):
                self.log(f"✗ Excelファイルが存在しません: {excel_path}")
                raise FileNotFoundError(f"ファイルが見つかりません: {excel_path}")

            workbook = openpyxl.load_workbook(excel_path)
            sheet = workbook.active

            links = []
            for row in sheet.iter_rows(min_row=1, max_col=1, values_only=True):
                if row[0] and isinstance(row[0], str) and row[0].strip():
                    link = row[0].strip()
                    if 'instagram.com' in link:
                        links.append(link)

            workbook.close()
            self.log(f"✓ 新規動画閲覧用Excelから{len(links)}件のリンクを読み込みました")
            return links
        except Exception as e:
            self.log(f"✗ 新規動画閲覧用データ読み込みエラー: {str(e)}")
            import traceback
            self.log(f"[デバッグ] エラー詳細:\n{traceback.format_exc()}")
            raise

    def start_browser(self, user_id, max_retries=3):
        """AdsPowerブラウザを起動してSeleniumで接続（リトライ対応）"""
        for attempt in range(max_retries):
            try:
                base_url = self.get_api_base_url()
                params = {'user_id': user_id}

                # ヘッドレスモードの設定
                if self.headless_mode.get():
                    params['headless'] = '1'

                response = requests.get(f"{base_url}/api/v1/browser/start", params=params)

                if response.status_code == 200:
                    data = response.json()
                    if data.get('code') == 0:
                        browser_data = data.get('data', {})

                        # デバッグ: レスポンス内容を確認（最初の試行のみ）
                        if attempt == 0:
                            self.log(f"[デバッグ] Browser API Response: {json.dumps(browser_data, ensure_ascii=False)}")

                        webdriver_path = browser_data.get('webdriver')
                        selenium_address = browser_data.get('ws', {}).get('selenium')
                        debug_port = browser_data.get('debug_port')

                        if attempt == 0:
                            self.log(f"[デバッグ] Webdriver: {webdriver_path}")
                            self.log(f"[デバッグ] Selenium Address: {selenium_address}")
                            self.log(f"[デバッグ] Debug Port: {debug_port}")

                        if not webdriver_path or not selenium_address:
                            raise Exception("WebdriverパスまたはSeleniumアドレスが取得できませんでした")

                        # AdsPowerが提供するChromeDriverを使用
                        chrome_options = Options()
                        chrome_options.add_experimental_option("debuggerAddress", selenium_address)

                        service = Service(executable_path=webdriver_path)
                        driver = webdriver.Chrome(service=service, options=chrome_options)

                        # ブラウザウィンドウを最大化して最前面に表示
                        try:
                            driver.maximize_window()
                            if attempt == 0:
                                self.log("ブラウザウィンドウを最大化しました")
                        except:
                            pass

                        self.log(f"✓ ブラウザ接続成功: {user_id}")
                        return driver
                    else:
                        error_msg = data.get('msg', '不明なエラー')

                        # レート制限エラーの場合はリトライ
                        if 'Too many request' in error_msg or 'too many' in error_msg.lower():
                            if attempt < max_retries - 1:
                                wait_time = (attempt + 1) * 2  # 2秒、4秒、6秒...
                                self.log(f"⚠ レート制限エラー（試行{attempt + 1}/{max_retries}）: {wait_time}秒待機してリトライします...")
                                time.sleep(wait_time)
                                continue

                        raise Exception(f"ブラウザ起動失敗: {error_msg}")
                else:
                    raise Exception(f"HTTP {response.status_code}")

            except Exception as e:
                if attempt < max_retries - 1:
                    # レート制限エラーの場合のみリトライ
                    if 'Too many request' in str(e) or 'too many' in str(e).lower():
                        wait_time = (attempt + 1) * 2
                        self.log(f"⚠ ブラウザ起動エラー（試行{attempt + 1}/{max_retries}）: {wait_time}秒待機してリトライします...")
                        time.sleep(wait_time)
                        continue

                # 最後の試行またはリトライ対象外のエラー
                self.log(f"✗ ブラウザ起動エラー: {str(e)}")
                raise

        # すべてのリトライが失敗
        raise Exception(f"ブラウザ起動失敗: 最大リトライ回数（{max_retries}回）を超えました")

    def load_page_with_retry(self, driver, url, max_retries=3, wait_time=5):
        """
        ページを読み込み、必要に応じてリロードする
        プロキシが遅い場合やページ読み込みに失敗した場合に自動リロード

        Args:
            driver: Seleniumドライバー
            url: 読み込むURL
            max_retries: 最大リトライ回数（デフォルト: 3）
            wait_time: ページ読み込み後の待機時間（秒、デフォルト: 5）

        Returns:
            bool: 読み込み成功時True、失敗時False
        """
        from selenium.common.exceptions import WebDriverException, TimeoutException

        for attempt in range(max_retries):
            try:
                # ページを読み込む
                if attempt == 0:
                    self.log(f"ページを読み込み中: {url[:60]}...")
                    driver.get(url)
                else:
                    self.log(f"⚠ リロード中（{attempt}/{max_retries - 1}回目）...")
                    driver.refresh()

                # タブを最前面に表示
                try:
                    driver.switch_to.window(driver.current_window_handle)
                except:
                    pass

                # ページが完全に読み込まれるまで待機
                time.sleep(wait_time)

                # ページの読み込み状態を確認
                ready_state = driver.execute_script("return document.readyState")
                if ready_state != "complete":
                    self.log(f"  ⚠ ページ読み込みが未完了 (readyState: {ready_state})")
                    if attempt < max_retries - 1:
                        continue

                # Instagram特有のチェック: bodyタグが存在するか
                body_exists = driver.execute_script("return document.body !== null")
                if not body_exists:
                    self.log("  ⚠ bodyタグが見つかりません（ページ読み込み失敗）")
                    if attempt < max_retries - 1:
                        continue

                # 正常に読み込まれた
                if attempt > 0:
                    self.log(f"  ✓ リロード成功")
                else:
                    self.log(f"  ✓ ページ読み込み完了")
                return True

            except WebDriverException as e:
                error_msg = str(e)

                # invalid session idエラーの場合は即座に失敗
                if "invalid session id" in error_msg.lower():
                    self.log(f"  ✗ セッション切断エラー: ブラウザセッションが無効です")
                    raise

                # その他のエラー
                if attempt < max_retries - 1:
                    self.log(f"  ⚠ ページ読み込みエラー（{attempt + 1}/{max_retries}）: {error_msg[:100]}")
                    time.sleep(2)
                    continue
                else:
                    self.log(f"  ✗ ページ読み込み失敗: {error_msg[:100]}")
                    return False

            except Exception as e:
                if attempt < max_retries - 1:
                    self.log(f"  ⚠ 予期しないエラー（{attempt + 1}/{max_retries}）: {str(e)[:100]}")
                    time.sleep(2)
                    continue
                else:
                    self.log(f"  ✗ ページ読み込み失敗: {str(e)[:100]}")
                    return False

        # すべてのリトライが失敗
        self.log(f"  ✗ ページ読み込み失敗: 最大リトライ回数（{max_retries}回）を超えました")
        return False

    def detect_reel_action_buttons(self, driver):
        """リール動画ページのアクションボタン（いいね、コメント、シェア、ブックマーク）を検出"""
        try:
            # SVGのpath要素を使ってボタンを特定する（より確実）
            buttons_info = driver.execute_script("""
                const windowWidth = window.innerWidth;
                const windowHeight = window.innerHeight;

                // ハートアイコン（いいね）のpath要素を探す
                const heartPaths = Array.from(document.querySelectorAll('path')).filter(path => {
                    const d = path.getAttribute('d');
                    // いいねボタンのハート型アイコンのパターン
                    return d && (d.includes('M16.792') || d.includes('M34.6') || d.includes('M20.16'));
                });

                // ブックマークアイコンのpolygon要素を探す
                const bookmarkPolygons = Array.from(document.querySelectorAll('polygon')).filter(polygon => {
                    const points = polygon.getAttribute('points');
                    // ブックマークアイコンのパターン
                    return points && (points.includes('20 21 12') || points.includes('12 13.44'));
                });

                // それぞれのアイコンから親ボタン要素を取得
                function findParentButton(element) {
                    let parent = element;
                    for (let i = 0; i < 8; i++) {
                        parent = parent.parentElement;
                        if (!parent) return null;

                        if (parent.getAttribute('role') === 'button' || parent.tagName === 'BUTTON') {
                            return parent;
                        }
                    }
                    return null;
                }

                const likeButtons = heartPaths.map(path => findParentButton(path)).filter(btn => btn !== null);
                const bookmarkButtons = bookmarkPolygons.map(polygon => findParentButton(polygon)).filter(btn => btn !== null);

                // 画面右側のボタンのみを抽出（サンプル用、最大10件）
                const allButtons = Array.from(document.querySelectorAll('[role="button"], button'));
                const rightSideButtonsSample = allButtons
                    .filter(btn => {
                        const rect = btn.getBoundingClientRect();
                        return rect.left > windowWidth / 2;
                    })
                    .slice(0, 10)
                    .map(btn => {
                        const rect = btn.getBoundingClientRect();
                        const svg = btn.querySelector('svg');
                        const ariaLabel = svg ? svg.getAttribute('aria-label') : btn.getAttribute('aria-label');
                        return {
                            top: Math.round(rect.top),
                            left: Math.round(rect.left),
                            ariaLabel: ariaLabel || 'なし'
                        };
                    });

                return {
                    likeButton: likeButtons.length > 0 ? {
                        top: Math.round(likeButtons[0].getBoundingClientRect().top),
                        left: Math.round(likeButtons[0].getBoundingClientRect().left),
                        found: true
                    } : {found: false},
                    bookmarkButton: bookmarkButtons.length > 0 ? {
                        top: Math.round(bookmarkButtons[0].getBoundingClientRect().top),
                        left: Math.round(bookmarkButtons[0].getBoundingClientRect().left),
                        found: true
                    } : {found: false},
                    rightSideButtonsSample: rightSideButtonsSample
                };
            """)

            return buttons_info
        except Exception as e:
            self.log(f"  [デバッグエラー] ボタン検出エラー: {str(e)}")
            return {'likeButton': {'found': False}, 'bookmarkButton': {'found': False}, 'rightSideButtonsSample': []}

    def like_video(self, driver):
        """動画にいいねを付ける（既にいいね済みの場合はスキップ）"""
        try:
            self.log("  [いいね処理開始]")

            # ページの読み込みを十分に待機
            time.sleep(3)

            # 新しい検出方法: SVGアイコンベースでボタンを検出
            buttons_data = self.detect_reel_action_buttons(driver)
            like_button = buttons_data.get('likeButton', {})
            right_side_sample = buttons_data.get('rightSideButtonsSample', [])

            # デバッグ: 画面右側のボタンサンプルを表示
            self.log(f"  [デバッグ] 画面右側のボタンサンプル: {len(right_side_sample)}件")
            for i, btn in enumerate(right_side_sample):
                aria = btn.get('ariaLabel', 'なし')
                top = btn.get('top', 0)
                left = btn.get('left', 0)
                self.log(f"    右側ボタン#{i+1}: aria-label='{aria}' (位置:X={left},Y={top})")

            # いいねボタンの検出結果を表示
            if like_button.get('found'):
                top = like_button.get('top', 0)
                left = like_button.get('left', 0)
                self.log(f"  [検出成功] いいねボタン発見 (位置:X={left},Y={top})")

                # まず、いいね済みかチェック
                already_liked = driver.execute_script("""
                    // いいね済みかチェック（aria-label='いいね！を取り消す'または'Unlike'）
                    const allSvgs = Array.from(document.querySelectorAll('svg'));
                    const unlikeSvg = allSvgs.find(svg => {
                        const ariaLabel = svg.getAttribute('aria-label');
                        return ariaLabel && (ariaLabel.includes('取り消す') ||
                                           ariaLabel === 'Unlike' ||
                                           ariaLabel.includes('Unlike'));
                    });

                    return unlikeSvg !== undefined;
                """)

                if already_liked:
                    self.log("  ✓ 既にいいね済みです（スキップ）")
                    return True

                # 方法0: aria-label='いいね！'を持つSVGの親ボタンを直接検索してクリック（最も確実）
                success = driver.execute_script("""
                    // aria-label='いいね！'を持つSVGを探す
                    const allSvgs = Array.from(document.querySelectorAll('svg'));
                    const likeSvg = allSvgs.find(svg => {
                        const ariaLabel = svg.getAttribute('aria-label');
                        return ariaLabel && (ariaLabel === 'いいね！' || ariaLabel === 'Like');
                    });

                    if (likeSvg) {
                        // SVGの最も近い親ボタンを探す
                        let element = likeSvg.closest('[role="button"]') || likeSvg.closest('button');

                        if (element) {
                            element.click();
                            return true;
                        }

                        // closestが使えない場合は手動で辿る
                        let parent = likeSvg;
                        for (let i = 0; i < 10; i++) {
                            parent = parent.parentElement;
                            if (!parent) return false;

                            if (parent.getAttribute('role') === 'button' || parent.tagName === 'BUTTON') {
                                parent.click();
                                return true;
                            }
                        }
                    }
                    return false;
                """)

                if success:
                    self.log("  ✓ いいねを付けました（方法0: aria-label検索）")
                    time.sleep(1)
                    return True
                else:
                    self.log("  ⚠ 方法0失敗: aria-labelからのクリックに失敗")

                # 方法1: XPathでSVG要素を検索してSeleniumでクリック
                try:
                    like_svg_elements = driver.find_elements(By.XPATH,
                        "//svg[@aria-label='いいね！' or @aria-label='Like']")

                    if like_svg_elements:
                        svg_element = like_svg_elements[0]
                        # JavaScriptでSVGの親ボタンをクリック
                        driver.execute_script("""
                            let element = arguments[0].closest('[role="button"]') || arguments[0].closest('button');
                            if (element) {
                                element.click();
                            }
                        """, svg_element)
                        self.log("  ✓ いいねを付けました（方法1: XPath検索）")
                        time.sleep(1)
                        return True
                except Exception as e:
                    self.log(f"  ⚠ 方法1失敗: {str(e)}")

                # 方法2: ハートアイコンのpath要素を探す（フォールバック）
                success = driver.execute_script("""
                    // ハートアイコンのpath要素を探す（複数のパターンに対応）
                    const allPaths = Array.from(document.querySelectorAll('path'));
                    const heartPath = allPaths.find(path => {
                        const d = path.getAttribute('d');
                        if (!d) return false;

                        // ハート型アイコンの特徴的なパターン
                        return d.includes('M16.792') ||
                               d.includes('M34.6') ||
                               d.includes('M20.16') ||
                               d.includes('M19.5') ||
                               (d.includes('M') && d.includes('C') && d.includes('Z') && d.length > 100 && d.length < 300);
                    });

                    if (heartPath) {
                        // path要素から親ボタンを辿る
                        let parent = heartPath;
                        for (let i = 0; i < 8; i++) {
                            parent = parent.parentElement;
                            if (!parent) return false;

                            if (parent.getAttribute('role') === 'button' || parent.tagName === 'BUTTON') {
                                parent.click();
                                return true;
                            }
                        }
                    }
                    return false;
                """)

                if success:
                    self.log("  ✓ いいねを付けました")
                    time.sleep(1)
                    return True
                else:
                    self.log("  ⚠ いいねボタンのクリックに失敗しました")
                    return False
            else:
                self.log("  ⚠ いいねボタンが見つかりませんでした")
                return False

        except Exception as e:
            self.log(f"  ✗ いいねエラー: {str(e)}")
            return False

    def bookmark_video(self, driver):
        """動画をブックマークする（既にブックマーク済みの場合はスキップ）"""
        try:
            self.log("  [ブックマーク処理開始]")

            # ページの読み込みを待機
            time.sleep(2)

            # 新しい検出方法: SVGアイコンベースでボタンを検出
            buttons_data = self.detect_reel_action_buttons(driver)
            bookmark_button = buttons_data.get('bookmarkButton', {})

            # ブックマークボタンの検出結果を表示
            if bookmark_button.get('found'):
                top = bookmark_button.get('top', 0)
                left = bookmark_button.get('left', 0)
                self.log(f"  [検出成功] ブックマークボタン発見 (位置:X={left},Y={top})")

                # まず、ブックマーク済みかチェック
                already_bookmarked = driver.execute_script("""
                    // ブックマーク済みかチェック（aria-label='削除'または'Remove'）
                    const allSvgs = Array.from(document.querySelectorAll('svg'));
                    const removeSvg = allSvgs.find(svg => {
                        const ariaLabel = svg.getAttribute('aria-label');
                        return ariaLabel && (ariaLabel === '削除' ||
                                           ariaLabel === 'Remove' ||
                                           ariaLabel.includes('削除') ||
                                           ariaLabel.includes('Remove'));
                    });

                    // または、塗りつぶされたブックマークアイコンを探す
                    const bookmarkPolygons = Array.from(document.querySelectorAll('polygon')).filter(polygon => {
                        const points = polygon.getAttribute('points');
                        const fill = polygon.getAttribute('fill');
                        // points属性がブックマーク形状で、fillがnone以外（保存済み）
                        return points && (points.includes('20 21 12') || points.includes('12 13.44')) &&
                               fill && fill !== 'none';
                    });

                    return removeSvg !== undefined || bookmarkPolygons.length > 0;
                """)

                if already_bookmarked:
                    self.log("  ✓ 既にブックマーク済みです（スキップ）")
                    return True

                # 方法0: aria-label='保存する'を持つSVGの親ボタンをクリック
                success = driver.execute_script("""
                    // aria-label='保存する'を持つSVGを探す
                    const allSvgs = Array.from(document.querySelectorAll('svg'));
                    const saveSvg = allSvgs.find(svg => {
                        const ariaLabel = svg.getAttribute('aria-label');
                        return ariaLabel && (ariaLabel === '保存する' || ariaLabel === 'Save');
                    });

                    if (saveSvg) {
                        // SVGの最も近い親ボタンを探す
                        let element = saveSvg.closest('[role="button"]') || saveSvg.closest('button');

                        if (element) {
                            element.click();
                            return true;
                        }
                    }
                    return false;
                """)

                if success:
                    self.log("  ✓ ブックマークしました（方法0: aria-label検索）")
                    time.sleep(1)
                    return True

                # 方法1: ブックマークアイコンのpolygon要素を見つけてクリック
                success = driver.execute_script("""
                    // ブックマークアイコンのpolygon要素を探す
                    const bookmarkPolygons = Array.from(document.querySelectorAll('polygon')).filter(polygon => {
                        const points = polygon.getAttribute('points');
                        const fill = polygon.getAttribute('fill');
                        // points属性がブックマーク形状で、fillがnone（未保存）
                        return points && (points.includes('20 21 12') || points.includes('12 13.44')) &&
                               (!fill || fill === 'none');
                    });

                    if (bookmarkPolygons.length > 0) {
                        // polygon要素から親ボタンを辿る
                        let parent = bookmarkPolygons[0];
                        for (let i = 0; i < 8; i++) {
                            parent = parent.parentElement;
                            if (!parent) return false;

                            if (parent.getAttribute('role') === 'button' || parent.tagName === 'BUTTON') {
                                parent.click();
                                return true;
                            }
                        }
                    }
                    return false;
                """)

                if success:
                    self.log("  ✓ ブックマークしました（方法1: polygon検索）")
                    time.sleep(1)
                    return True
                else:
                    self.log("  ⚠ ブックマークボタンのクリックに失敗しました")
                    return False
            else:
                self.log("  ⚠ ブックマークボタンが見つかりませんでした")
                return False

        except Exception as e:
            self.log(f"  ✗ ブックマークエラー: {str(e)}")
            return False

    def comment_video(self, driver, comment_text):
        """動画にコメントする（Selenium send_keys方式）"""
        try:
            self.log(f"  [コメント処理開始] テキスト: {comment_text[:30]}...")

            # ページの読み込みを待機
            time.sleep(2)

            # まずJavaScriptでテキストエリアを見つけてフォーカス
            self.log("  コメント入力欄を検索中...")
            textarea_found = driver.execute_script("""
                const textareas = Array.from(document.querySelectorAll('textarea'));
                const commentTextarea = textareas.find(textarea => {
                    const ariaLabel = textarea.getAttribute('aria-label');
                    const placeholder = textarea.getAttribute('placeholder');
                    return (ariaLabel && ariaLabel.includes('コメントを追加')) ||
                           (placeholder && placeholder.includes('コメントを追加')) ||
                           (ariaLabel && ariaLabel.includes('Add a comment')) ||
                           (placeholder && placeholder.includes('Add a comment'));
                });

                if (!commentTextarea) {
                    return false;
                }

                // スクロールして表示
                commentTextarea.scrollIntoView({ behavior: 'smooth', block: 'center' });

                // フォーカスとクリック
                commentTextarea.focus();
                commentTextarea.click();

                // グローバルに保存（Pythonから参照できるように）
                window.__commentTextarea = commentTextarea;
                return true;
            """)

            if not textarea_found:
                self.log("  ⚠ コメント入力欄が見つかりませんでした")
                return False

            time.sleep(0.5)

            # Selenium Actionsでキーボードからテキストを送信
            from selenium.webdriver.common.action_chains import ActionChains

            self.log("  Selenium経由でテキストを入力中...")

            # アクティブな要素にテキストを送信（JavaScriptでフォーカスしたtextarea）
            actions = ActionChains(driver)
            actions.send_keys(comment_text)
            actions.perform()

            self.log("  ✓ コメントテキストを入力しました")
            time.sleep(1.5)  # 投稿ボタンが有効になるまで待機

            # 投稿ボタンを探す（シェアボタンを除外）
            self.log("  投稿ボタンを検索中...")
            result = driver.execute_script("""
                // 全てのボタンとdiv[role="button"]を取得
                const allButtons = Array.from(document.querySelectorAll('div[role="button"], button'));

                // デバッグ: 全ボタンのテキストをログ
                const buttonTexts = allButtons.map(btn => btn.textContent.trim()).filter(t => t.length > 0);
                console.log('検出されたボタン:', buttonTexts);

                // 投稿ボタンを探す（シェアボタンを除外）
                const postButton = allButtons.find(btn => {
                    const text = btn.textContent.trim();

                    // シェアボタンを明示的に除外
                    if (text.includes('シェア') ||
                        text.includes('Share') ||
                        text.includes('共有') ||
                        text === 'シェア' ||
                        text === 'Share') {
                        return false;
                    }

                    // 完全一致を優先（投稿ボタンのみを検出）
                    return text === '投稿する' ||
                           text === 'Post' ||
                           text === '投稿';
                });

                if (postButton) {
                    window.__commentPostButton = postButton;
                    return { success: true, buttonText: postButton.textContent.trim() };
                } else {
                    return { success: false, buttonCount: allButtons.length, buttonTexts: buttonTexts.slice(0, 10) };
                }
            """)

            if not result or not result.get('success'):
                button_count = result.get('buttonCount', 0) if result else 0
                button_texts = result.get('buttonTexts', []) if result else []
                self.log(f"  ⚠ 投稿ボタンが見つかりませんでした (検出ボタン数: {button_count})")
                if button_texts:
                    self.log(f"  [デバッグ] 検出されたボタン (最大10個): {', '.join(button_texts[:10])}")
                    # シェアボタンが検出されているか確認
                    share_buttons = [text for text in button_texts if 'シェア' in text or 'Share' in text]
                    if share_buttons:
                        self.log(f"  [デバッグ] シェアボタンが検出されました（除外済み）: {', '.join(share_buttons)}")
                return False

            button_text = result.get('buttonText', '不明')
            self.log(f"  ✓ 投稿ボタンを検出: '{button_text}'")

            # 投稿ボタンをクリック
            self.log("  投稿ボタンをクリック中...")
            post_success = driver.execute_script("""
                if (window.__commentPostButton) {
                    window.__commentPostButton.click();
                    delete window.__commentPostButton;
                    delete window.__commentTextarea;
                    return true;
                }
                return false;
            """)

            if post_success:
                self.log("  ✓ コメントを投稿しました")
                time.sleep(2)
                return True
            else:
                self.log("  ⚠ 投稿ボタンのクリックに失敗しました")
                return False

        except Exception as e:
            self.log(f"  ✗ コメントエラー: {str(e)}")
            return False

    def check_if_following(self, driver):
        """フォロー済みかチェック"""
        try:
            time.sleep(2)  # ページ読み込み待機

            # フォロー済みかチェック
            is_following = driver.execute_script("""
                // フォロー済みかチェック（ボタンのテキストで判定）
                const allButtons = Array.from(document.querySelectorAll('button, div[role="button"]'));

                // 「フォロー中」または「Following」のテキストを持つボタンを探す
                // 注意: 「メッセージ」ボタンは除外（フォロー前でも表示される場合があるため）
                const followingButton = allButtons.find(btn => {
                    const text = btn.textContent.trim();
                    return text === 'フォロー中' ||
                           text === 'Following' ||
                           text.includes('フォロー中');
                });

                return followingButton !== undefined;
            """)

            return is_following

        except Exception as e:
            self.log(f"  ⚠ フォロー済みチェックエラー: {str(e)}")
            return False

    def follow_account(self, driver):
        """アカウントをフォローする"""
        try:
            self.log("  [フォロー処理開始]")

            # ページの読み込みを待機
            time.sleep(3)

            # フォローボタンを検出してクリック
            success = driver.execute_script("""
                // フォローボタンを探す
                const allButtons = Array.from(document.querySelectorAll('button, div[role="button"]'));

                // 「フォローする」または「Follow」のテキストを持つボタンを探す
                const followButton = allButtons.find(btn => {
                    const text = btn.textContent.trim();
                    return text === 'フォローする' ||
                           text === 'Follow' ||
                           text === 'フォロー' ||
                           text.includes('フォロー');
                });

                if (followButton) {
                    followButton.click();
                    return true;
                }
                return false;
            """)

            if success:
                self.log("  ✓ フォローしました")
                time.sleep(2)
                return True
            else:
                self.log("  ⚠ フォローボタンが見つかりませんでした")
                return False

        except Exception as e:
            self.log(f"  ✗ フォローエラー: {str(e)}")
            return False

    def process_single_profile(self, profile, links):
        """1つのプロファイルで自動操作を実行（並列実行用）"""
        # 実行結果を追跡
        result = {
            'profile_name': profile['name'],
            'success_count': 0,
            'error_count': 0,
            'errors': [],
            'like_success': 0,
            'like_total': 0,
            'bookmark_success': 0,
            'bookmark_total': 0,
            'comment_success': 0,
            'comment_total': 0
        }

        try:
            user_id = profile['user_id']
            name = profile['name']

            self.log(f"\n--- プロファイル: {name} ({user_id}) ---", force_update=True)

            driver = None
            try:
                # ブラウザ起動
                self.log("ブラウザを起動中...")
                driver = self.start_browser(user_id)

                # アカウントループ開始
                account_loop_count = self.account_loop_count.get()
                self.log(f"{account_loop_count}アカウントのリール動画を視聴します", force_update=True)

                for account_index in range(account_loop_count):
                    self.log(f"\n[アカウント {account_index + 1}/{account_loop_count}]", force_update=True)

                    # ランダムにリンクを選択
                    selected_link = random.choice(links)
                    self.log(f"選択したリンク: {selected_link}")

                    # リール一覧ページに移動（自動リロード対応）
                    if not self.load_page_with_retry(driver, selected_link, max_retries=3, wait_time=3):
                        self.log("⚠ ページ読み込みに失敗しました。次のアカウントへ...")
                        continue

                    # スクロールしてサムネイルを表示
                    scroll_count = self.scroll_count.get()
                    self.log(f"{scroll_count}回スクロールしてサムネイルを読み込み中...", force_update=True)

                    for i in range(scroll_count):
                        # スクロール前に画面をハイライト（視覚的フィードバック）
                        try:
                            # JavaScriptでスクロールを実行し、視覚的にわかりやすくする
                            driver.execute_script("""
                                window.scrollBy({
                                    top: 800,
                                    left: 0,
                                    behavior: 'smooth'
                                });
                            """)
                            time.sleep(1.5)  # スクロール後の読み込み待機（少し長めに）
                            self.log(f"  下スクロール {i+1}/{scroll_count} 完了")
                        except Exception as scroll_error:
                            self.log(f"  ⚠ スクロールエラー: {str(scroll_error)}")
                            # 通常のスクロールにフォールバック
                            driver.execute_script("window.scrollBy(0, 800);")
                            time.sleep(1.5)

                    # ランダムに上スクロール（より多様な動画を表示するため）
                    random_scroll_back = random.randint(0, min(3, scroll_count))  # 0～3回（最大でもスクロール回数まで）
                    if random_scroll_back > 0:
                        self.log(f"ランダムに{random_scroll_back}回上スクロール（表示位置をランダム化）...")
                        for i in range(random_scroll_back):
                            try:
                                scroll_amount = random.randint(600, 1000)  # スクロール量もランダム
                                driver.execute_script(f"""
                                    window.scrollBy({{
                                        top: -{scroll_amount},
                                        left: 0,
                                        behavior: 'smooth'
                                    }});
                                """)
                                time.sleep(1.0)
                                self.log(f"  上スクロール {i+1}/{random_scroll_back} 完了 ({scroll_amount}px)")
                            except Exception as e:
                                self.log(f"  ⚠ 上スクロールエラー: {str(e)}")
                                driver.execute_script(f"window.scrollBy(0, -{scroll_amount});")
                                time.sleep(1.0)

                    # リール動画のサムネイルをランダムに選択
                    self.log("表示されたリール動画からランダムで選択中...")

                    # Instagramのリールサムネイルを検索（複数のセレクタを試す）
                    possible_selectors = [
                        "a[href*='/reel/']",
                        "a[href*='/p/']",
                        "div[role='button']",
                    ]

                    reel_elements = []
                    for selector in possible_selectors:
                        try:
                            elements = driver.find_elements(By.CSS_SELECTOR, selector)
                            if elements:
                                reel_elements = elements
                                self.log(f"✓ {len(reel_elements)}件の動画要素を検出")
                                break
                        except:
                            continue

                    if not reel_elements:
                        self.log("⚠ リール動画が見つかりませんでした。ページをリロードして再試行します...")

                        # ページをリロードして再試行
                        try:
                            driver.refresh()
                            time.sleep(3)

                            # 簡単なスクロール（1回のみ）
                            driver.execute_script("window.scrollBy({top: 800, left: 0, behavior: 'smooth'});")
                            time.sleep(2)

                            # もう一度リール要素を検索
                            for selector in possible_selectors:
                                try:
                                    elements = driver.find_elements(By.CSS_SELECTOR, selector)
                                    if elements:
                                        reel_elements = elements
                                        self.log(f"✓ リロード後に{len(reel_elements)}件の動画要素を検出")
                                        break
                                except:
                                    continue

                            if not reel_elements:
                                self.log("⚠ リロード後もリール動画が見つかりませんでした。次のアカウントへ...")
                                continue

                        except Exception as reload_error:
                            self.log(f"⚠ リロードエラー: {str(reload_error)[:100]}")
                            continue

                    # より多様な動画を選択するため、画面内に表示されている要素に絞り込む
                    visible_reels = []
                    for element in reel_elements:
                        try:
                            if element.is_displayed():
                                visible_reels.append(element)
                        except:
                            pass

                    # 表示されている動画がある場合はそこから選択、なければ全体から選択
                    target_reels = visible_reels if visible_reels else reel_elements

                    # さらにランダム性を高めるため、中央付近の要素を優先的に選択
                    if len(target_reels) > 5:
                        # 最初と最後の要素を避け、中間部分からランダムに選択
                        start_idx = len(target_reels) // 4
                        end_idx = 3 * len(target_reels) // 4
                        candidate_reels = target_reels[start_idx:end_idx]
                        selected_reel = random.choice(candidate_reels)
                        self.log(f"中間部分（{start_idx}～{end_idx}）からランダムに選択した動画をクリック...")
                    else:
                        # 要素数が少ない場合は全体から選択
                        selected_reel = random.choice(target_reels)
                        self.log("ランダムに選択した動画をクリック...")

                    selected_reel.click()
                    time.sleep(2)  # クリック後の遷移待機

                    # 動画が開いたタブを最前面に表示
                    try:
                        # 最新のウィンドウハンドルに切り替え（新しいタブが開いた場合）
                        if len(driver.window_handles) > 1:
                            driver.switch_to.window(driver.window_handles[-1])
                        else:
                            driver.switch_to.window(driver.current_window_handle)
                        self.log("動画タブを最前面に表示しました")
                    except Exception as e:
                        self.log(f"⚠ タブ切り替えエラー: {str(e)}")

                    # 動画視聴ループ
                    loop_count = self.video_loop_count.get()
                    viewing_duration = self.viewing_duration.get()

                    self.log(f"{loop_count}回の動画視聴ループを開始...", force_update=True)

                    for loop_index in range(loop_count):
                        self.log(f"[{loop_index + 1}/{loop_count}] 動画を{viewing_duration}秒視聴中...", force_update=True)

                        # タブが最前面にあることを確認
                        try:
                            driver.switch_to.window(driver.current_window_handle)
                        except:
                            pass

                        # 全体の視聴回数をカウント（スレッドセーフ）
                        with self.counter_lock:
                            if not hasattr(self, 'total_video_watch_count'):
                                self.total_video_watch_count = 0
                            self.total_video_watch_count += 1
                            current_count = self.total_video_watch_count

                            # 各アクションの頻度チェック
                            like_frequency = self.like_frequency.get()
                            bookmark_frequency = self.bookmark_frequency.get()
                            comment_frequency = self.comment_frequency.get()

                            should_like = (current_count % like_frequency == 0)
                            should_bookmark = (current_count % bookmark_frequency == 0)
                            should_comment = (current_count % comment_frequency == 0)

                        # いいね処理（頻度制御）
                        if self.enable_like.get() and should_like:
                            self.log(f"  [いいね頻度到達] {current_count}回目の視聴（{like_frequency}回に1回）")
                            result['like_total'] += 1
                            like_success = self.like_video(driver)
                            if like_success:
                                result['like_success'] += 1

                        # ブックマーク処理（頻度制御）
                        if self.enable_bookmark.get() and should_bookmark:
                            self.log(f"  [ブックマーク頻度到達] {current_count}回目の視聴（{bookmark_frequency}回に1回）")
                            result['bookmark_total'] += 1
                            bookmark_success = self.bookmark_video(driver)
                            if bookmark_success:
                                result['bookmark_success'] += 1

                        # コメント処理（頻度制御）
                        if self.enable_comment.get() and should_comment and hasattr(self, 'comment_texts') and self.comment_texts:
                            self.log(f"  [コメント頻度到達] {current_count}回目の視聴（{comment_frequency}回に1回）")
                            # 順番にコメントテキストを選択（インデックスを使用）
                            comment_text = self.comment_texts[self.comment_index]
                            self.log(f"  [コメント選択] インデックス: {self.comment_index + 1}/{len(self.comment_texts)} (A{self.comment_index + 2})")

                            # コメント投稿
                            result['comment_total'] += 1
                            comment_success = self.comment_video(driver, comment_text)
                            if comment_success:
                                result['comment_success'] += 1

                            # インデックスを次に進める（最後まで行ったら0に戻す）
                            self.comment_index = (self.comment_index + 1) % len(self.comment_texts)
                            self.save_settings()  # インデックスを保存

                        # 動画を視聴
                        time.sleep(viewing_duration)

                        # 最後のループでなければ次の動画へ
                        if loop_index < loop_count - 1:
                            self.log("右矢印キーで次の動画へ移動...")
                            # Bodyにフォーカスを当てて矢印キーを送信
                            try:
                                body = driver.find_element(By.TAG_NAME, 'body')
                                body.send_keys(Keys.ARROW_RIGHT)
                                time.sleep(2)  # 次の動画読み込み待機
                            except Exception as e:
                                self.log(f"⚠ 矢印キー送信エラー: {str(e)}")
                                # エラーでも続行

                    self.log(f"✓ アカウント {account_index + 1} の視聴完了（{loop_count}本の動画を視聴）")

                    # 最後のアカウントでなければ、タブを閉じる（次のアカウント用に新しいタブで開く）
                    if account_index < account_loop_count - 1:
                        self.log("次のアカウントへ移動...")
                        time.sleep(random.randint(2, 5))

                self.log(f"✓ プロファイル {name} の操作完了（{account_loop_count}アカウント、合計{account_loop_count * loop_count}本の動画を視聴）", force_update=True)
                # 成功カウントを更新（視聴した動画数）
                result['success_count'] = account_loop_count * loop_count

            except Exception as e:
                error_msg = f"プロファイルエラー: {str(e)}"
                self.log(f"✗ プロファイル {name} でエラー: {str(e)}", force_update=True)
                import traceback
                self.log(f"[デバッグ] エラー詳細:\n{traceback.format_exc()}")
                result['error_count'] += 1
                result['errors'].append(error_msg)
                return result

            finally:
                # ブラウザを閉じる
                if driver:
                    try:
                        driver.quit()
                        self.log("ブラウザを閉じました")
                    except Exception as close_error:
                        self.log(f"⚠ ブラウザクローズエラー: {str(close_error)}")

                # プロファイルのブラウザを停止（AdsPower API）
                try:
                    base_url = self.get_api_base_url()
                    stop_response = requests.get(f"{base_url}/api/v1/browser/stop", params={'user_id': user_id})
                    if stop_response.status_code == 200:
                        self.log(f"AdsPowerブラウザ停止完了: {user_id}")
                except Exception as api_error:
                    self.log(f"⚠ AdsPower停止エラー: {str(api_error)}")

            return result

        except Exception as e:
            error_msg = f"予期しないエラー: {str(e)}"
            self.log(f"✗ プロファイル {profile['name']} で予期しないエラー: {str(e)}", force_update=True)
            import traceback
            self.log(f"[デバッグ] トレースバック:\n{traceback.format_exc()}")
            result['error_count'] += 1
            result['errors'].append(error_msg)
            return result

    def execute_automation(self, checked_profiles):
        """自動操作のメイン実行ロジック（並列実行対応）"""
        # 実行結果を保存するリスト
        profile_results = []

        # Excelからリンクを読み込み
        links = self.load_excel_links()
        if not links:
            messagebox.showerror("エラー", "Excelファイルにリンクが見つかりませんでした")
            return profile_results

        # コメント機能が有効な場合、コメントテキストを読み込み
        if self.enable_comment.get():
            if not self.comment_excel_file_path.get():
                messagebox.showwarning("警告", "コメント機能が有効ですが、Excelファイルが指定されていません")
                self.comment_texts = []
            else:
                try:
                    self.comment_texts = self.load_comment_texts()
                    if not self.comment_texts:
                        messagebox.showwarning("警告", "コメント用Excelファイルにテキストが見つかりませんでした")
                    else:
                        # インデックスの範囲チェック（範囲外の場合は0にリセット）
                        if self.comment_index >= len(self.comment_texts):
                            self.log(f"[コメント] インデックスをリセット（{self.comment_index} -> 0）")
                            self.comment_index = 0
                            self.save_settings()
                except Exception as e:
                    messagebox.showerror("エラー", f"コメントExcel読み込みエラー: {str(e)}")
                    self.comment_texts = []
        else:
            self.comment_texts = []

        # 視聴回数カウンターをリセット
        self.total_video_watch_count = 0

        # 並列実行数を取得
        max_workers = self.parallel_browser_count.get()

        # タイムアウト時間を計算: (閲覧時間 × 動画ループ回数 + 余裕60秒) × アカウントループ回数 + 起動時間120秒
        viewing_duration = self.viewing_duration.get()
        video_loop_count = self.video_loop_count.get()
        account_loop_count = self.account_loop_count.get()
        per_profile_timeout = (viewing_duration * video_loop_count + 60) * account_loop_count + 120
        profile_timeout = max(per_profile_timeout, 600)  # 最低10分

        self.log(f"\n{'=' * 50}")
        self.log(f"並列実行: {max_workers}ブラウザ同時実行")
        self.log(f"対象プロファイル数: {len(checked_profiles)}件")
        self.log(f"プロファイルあたりのタイムアウト: {profile_timeout}秒 ({profile_timeout//60}分)")
        self.log(f"{'=' * 50}\n", force_update=True)

        total_profiles = len(checked_profiles)

        if max_workers == 1:
            # 並列実行なし（従来の順次実行）
            for idx, profile in enumerate(checked_profiles):
                # 進捗更新
                self.update_progress(idx, total_profiles, f"実行中 ({idx+1}/{total_profiles})")

                result = self.process_single_profile(profile, links)
                profile_results.append(result)

                # 進捗更新（完了）
                self.update_progress(idx + 1, total_profiles, f"実行中 ({idx+1}/{total_profiles})")

                # 次のプロファイルまで少し待機
                if profile != checked_profiles[-1]:
                    wait_time = random.randint(3, 8)
                    self.log(f"次のプロファイルまで{wait_time}秒待機...")
                    time.sleep(wait_time)
        else:
            # 並列実行（バッチ方式）- 指定した数のブラウザのみ同時に動作
            results_lock = threading.Lock()

            def process_wrapper(profile):
                """プロファイル処理のラッパー関数"""
                result = self.process_single_profile(profile, links)
                with results_lock:
                    profile_results.append(result)

            # プロファイルをバッチに分割して処理
            total_batches = (len(checked_profiles) + max_workers - 1) // max_workers
            for batch_index in range(0, len(checked_profiles), max_workers):
                batch = checked_profiles[batch_index:batch_index + max_workers]
                current_batch_num = batch_index // max_workers + 1
                self.log(f"\n[バッチ {current_batch_num}/{total_batches}] {len(batch)}個のプロファイルを並列実行中...")

                # バッチ内のスレッドを作成・開始
                threads = []
                thread_profiles = []
                for idx, profile in enumerate(batch):
                    thread = threading.Thread(target=process_wrapper, args=(profile,), daemon=True)
                    thread.start()
                    threads.append(thread)
                    thread_profiles.append(profile)
                    self.log(f"✓ {profile['name']} の処理を開始しました")

                    # 各ブラウザ起動間に1秒待機（レート制限対策）
                    if idx < len(batch) - 1:
                        time.sleep(1)

                # バッチ内の全スレッドの完了を待つ（タイムアウト付き）
                for thread, profile in zip(threads, thread_profiles):
                    thread.join(timeout=profile_timeout)
                    if thread.is_alive():
                        self.log(f"⚠ [{profile['name']}] タイムアウト（{profile_timeout}秒）- 次のプロファイルへ進みます", force_update=True)
                        # タイムアウトしたプロファイルの結果を記録
                        with results_lock:
                            # 既に結果が追加されていないかチェック
                            if not any(r['profile_name'] == profile['name'] for r in profile_results):
                                profile_results.append({
                                    'profile_name': profile['name'],
                                    'success_count': 0,
                                    'error_count': 1,
                                    'errors': [f'タイムアウト ({profile_timeout}秒)'],
                                    'like_success': 0,
                                    'like_total': 0,
                                    'bookmark_success': 0,
                                    'bookmark_total': 0,
                                    'comment_success': 0,
                                    'comment_total': 0
                                })

                self.log(f"[バッチ {current_batch_num}/{total_batches}] 完了")

                # 進捗更新（バッチ完了）
                completed_count = min(batch_index + max_workers, total_profiles)
                self.update_progress(completed_count, total_profiles,
                    f"実行中 ({completed_count}/{total_profiles})")

                # 次のバッチまで少し待機（最後のバッチでない場合）
                if batch_index + max_workers < len(checked_profiles):
                    wait_time = random.randint(3, 8)
                    self.log(f"次のバッチまで{wait_time}秒待機...")
                    time.sleep(wait_time)

        self.log("=" * 50)
        elapsed_time = self.get_elapsed_time_str()
        self.log(f"全ての自動操作が完了しました（所要時間: {elapsed_time}）")
        self.log("=" * 50, force_update=True)

        # 進捗をリセット
        self.root.after(0, self.reset_progress)

        # メインスレッドでメッセージボックスを表示（所要時間付き）
        self.root.after(0, lambda: messagebox.showinfo("完了",
            f"自動操作が完了しました\n\n所要時間: {elapsed_time}"))

        return profile_results

    def start_follow_automation(self):
        """フォロー自動操作を開始"""
        # Excelファイルのチェック
        if not self.follow_excel_file_path.get():
            messagebox.showerror("エラー", "Excelファイルを選択してください")
            return

        if not os.path.exists(self.follow_excel_file_path.get()):
            messagebox.showerror("エラー", "指定されたExcelファイルが存在しません")
            return

        # チェックされたプロファイルを取得
        checked_profiles = self.get_checked_profiles()
        if not checked_profiles:
            messagebox.showerror("エラー", "実行するプロファイルを選択してください")
            return

        self.log("=" * 50, force_update=True)
        self.log("フォロー自動操作を開始します")
        self.log(f"Excelファイル: {os.path.basename(self.follow_excel_file_path.get())}")
        self.log(f"フォロー回数: {self.follow_count.get()}回")
        self.log(f"選択プロファイル数: {len(checked_profiles)}件")
        self.log("=" * 50, force_update=True)

        # タスクキューに追加（実行中の場合はキュー待ちになる）
        if self.is_automation_running:
            messagebox.showinfo("キュー追加", "現在別のタスクが実行中です。\nキューに追加して順番待ちします。")

        self.add_task_to_queue(
            "フォロー",
            self._run_follow_automation_thread,
            checked_profiles
        )

    def _run_follow_automation_thread(self, checked_profiles):
        """フォロー自動操作を別スレッドで実行"""
        try:
            self.execute_follow_automation(checked_profiles)
        except Exception as e:
            self.log(f"✗ フォロー自動操作エラー: {str(e)}", force_update=True)
            self.root.after(0, lambda: messagebox.showerror("エラー",
                f"フォロー自動操作中にエラーが発生しました:\n{str(e)}"))

    def execute_follow_automation(self, checked_profiles):
        """フォロー自動操作のメインロジック"""
        # デバッグ: 使用するExcelファイルを確認
        follow_excel_path = self.follow_excel_file_path.get()
        self.log(f"[デバッグ] フォロー用Excelパス: {follow_excel_path}")

        # Excelからリンクを読み込み
        links = self.load_follow_links()
        if not links:
            messagebox.showerror("エラー", "Excelファイルにリンクが見つかりませんでした")
            return

        follow_target_count = self.follow_count.get()

        # 実行結果を追跡
        profile_results = []

        # 各プロファイルで実行
        for profile in checked_profiles:
            user_id = profile['user_id']
            name = profile['name']

            self.log(f"\n--- プロファイル: {name} ({user_id}) ---", force_update=True)

            # プロファイルごとの結果を記録
            result = {
                'profile_name': name,
                'success_count': 0,
                'error_count': 0,
                'errors': []
            }

            driver = None
            try:
                # ブラウザ起動
                self.log("ブラウザを起動中...")
                driver = self.start_browser(user_id)

                followed_count = 0
                attempted_links = set()  # 既に試したリンクを記録

                while followed_count < follow_target_count:
                    # 全てのリンクを試した場合は終了
                    if len(attempted_links) >= len(links):
                        self.log(f"⚠ 全てのアカウントを確認しましたが、フォロー可能なアカウントは{followed_count}件でした")
                        break

                    # ランダムにリンクを選択（未試行のものから）
                    available_links = [link for link in links if link not in attempted_links]
                    if not available_links:
                        break

                    selected_link = random.choice(available_links)
                    attempted_links.add(selected_link)

                    self.log(f"\n[{followed_count + 1}/{follow_target_count}] アカウントページに移動中...")
                    self.log(f"URL: {selected_link}")

                    # アカウントページに移動（自動リロード対応）
                    if not self.load_page_with_retry(driver, selected_link, max_retries=3, wait_time=3):
                        self.log("⚠ ページ読み込みに失敗しました。次のアカウントへ...")
                        continue

                    # フォロー済みかチェック
                    if self.check_if_following(driver):
                        self.log("  ✓ 既にフォロー済みです（スキップ）")
                        continue

                    # フォロー実行
                    if self.follow_account(driver):
                        followed_count += 1
                        result['success_count'] += 1
                        self.log(f"  ✓ フォロー完了 ({followed_count}/{follow_target_count})")

                        # 次のアカウントまで少し待機
                        if followed_count < follow_target_count:
                            wait_time = random.randint(3, 8)
                            self.log(f"  次のアカウントまで{wait_time}秒待機...")
                            time.sleep(wait_time)
                    else:
                        result['error_count'] += 1
                        result['errors'].append(f"{selected_link}: フォロー失敗")
                        self.log("  ✗ フォローに失敗しました")

                self.log(f"✓ プロファイル {name} のフォロー操作完了（{followed_count}件フォロー）", force_update=True)

            except Exception as e:
                result['error_count'] += 1
                result['errors'].append(f"例外: {str(e)}")
                self.log(f"✗ プロファイル {name} でエラー: {str(e)}", force_update=True)

            finally:
                # ブラウザを閉じる
                if driver:
                    try:
                        driver.quit()
                        self.log("ブラウザを閉じました")
                    except:
                        pass

                # プロファイルのブラウザを停止
                try:
                    base_url = self.get_api_base_url()
                    requests.get(f"{base_url}/api/v1/browser/stop", params={'user_id': user_id})
                except:
                    pass

            # 結果をリストに追加
            profile_results.append(result)

            # 次のプロファイルまで少し待機
            if profile != checked_profiles[-1]:
                wait_time = random.randint(3, 8)
                self.log(f"次のプロファイルまで{wait_time}秒待機...")
                time.sleep(wait_time)

        # 実行ログを書き込み
        if profile_results:
            self.log(f"[ログ記録] 実行ログをスプレッドシートに書き込み中...")
            self.write_execution_log('フォロー（手動）', profile_results)
            self.log(f"[ログ記録] ✓ 実行ログを書き込みました")

        self.log("=" * 50)
        elapsed_time = self.get_elapsed_time_str()
        self.log(f"全てのフォロー自動操作が完了しました（所要時間: {elapsed_time}）")
        self.log("=" * 50, force_update=True)

        # 進捗をリセット
        self.root.after(0, self.reset_progress)

        # メインスレッドでメッセージボックスを表示（所要時間付き）
        self.root.after(0, lambda: messagebox.showinfo("完了",
            f"フォロー自動操作が完了しました\n\n所要時間: {elapsed_time}"))

    def start_new_video_automation(self):
        """新規動画閲覧自動操作を開始"""
        # プロファイルが選択されているか確認
        checked_profiles = self.get_checked_profiles()
        if not checked_profiles:
            messagebox.showwarning("警告", "プロファイルを選択してください")
            return

        # スプレッドシートURLまたはExcelファイルが設定されているか確認
        spreadsheet_url = self.new_video_spreadsheet_url.get().strip()
        excel_path = self.new_video_excel_file_path.get()
        if not spreadsheet_url and not excel_path:
            messagebox.showwarning("警告", "スプレッドシートURLまたはExcelファイルを設定してください")
            return

        # タスクキューに追加（実行中の場合はキュー待ちになる）
        if self.is_automation_running:
            messagebox.showinfo("キュー追加", "現在別のタスクが実行中です。\nキューに追加して順番待ちします。")

        self.add_task_to_queue(
            "新規動画閲覧",
            self._run_new_video_automation_thread,
            checked_profiles,
            False  # is_scheduled=False
        )

    def _run_new_video_automation_thread(self, checked_profiles, is_scheduled=False):
        """新規動画閲覧自動操作をスレッドで実行"""
        try:
            self.execute_new_video_automation(checked_profiles, is_scheduled)
        except Exception as e:
            # メインスレッドでエラーメッセージを表示
            self.root.after(0, lambda: messagebox.showerror("エラー",
                f"新規動画閲覧自動操作中にエラーが発生しました:\n{str(e)}"))

    def execute_new_video_automation(self, checked_profiles, is_scheduled=False):
        """新規動画閲覧自動操作のメインロジック"""
        # Excelからリンクを読み込み
        links = self.load_new_video_links()
        if not links:
            messagebox.showerror("エラー", "リンクが見つかりませんでした")
            return

        # コメント機能が有効な場合、コメントテキストを読み込み
        if self.new_video_enable_comment.get():
            self.log("[コメント] コメント機能が有効です。テキストを読み込みます...")
            comment_url = self.comment_spreadsheet_url.get().strip()
            if comment_url:
                self.log(f"[コメント] スプレッドシートURL:")
                self.log(f"  {comment_url}")
            else:
                self.log(f"[コメント] スプレッドシートURL: (未設定)")

            try:
                self.load_comment_texts()

                if not hasattr(self, 'comment_texts') or not self.comment_texts:
                    self.log("[警告] コメントテキストが読み込めませんでした。コメント機能は無効になります。")
                else:
                    self.log(f"[コメント] ✓ コメントテキストを{len(self.comment_texts)}件読み込みました")
                    self.log(f"[コメント] 開始インデックス: {self.comment_index}")
            except Exception as e:
                self.log(f"[コメントエラー] {str(e)}")
                self.log("[警告] コメント機能は無効になります")
        else:
            self.log("[コメント] コメント機能は無効です")

        new_video_count = self.new_video_count.get()
        viewing_duration = self.new_video_viewing_duration.get()

        self.log("=" * 50)
        self.log("🆕 新規動画閲覧自動操作を開始します")
        self.log(f"対象アカウント数: {len(links)}")
        self.log(f"1アカウントあたり閲覧動画数: {new_video_count}")
        self.log(f"1動画あたり閲覧時間: {viewing_duration}秒")
        self.log(f"選択プロファイル数: {len(checked_profiles)}")
        self.log("=" * 50)

        # 並列ブラウザ数を取得
        parallel_count = self.parallel_browser_count.get()
        self.log(f"並列ブラウザ数: {parallel_count}")

        # 実行結果を追跡
        profile_results = []
        results_lock = threading.Lock()

        def process_wrapper(profile):
            """プロファイル処理のラッパー関数"""
            result = self.process_single_new_video_profile(profile, links)
            with results_lock:
                profile_results.append(result)

        # プロファイルをグループに分割して並列実行
        # タイムアウト時間を計算: 1アカウントあたり (閲覧時間 × 動画数 + 余裕60秒) × アカウント数 + 起動時間120秒
        per_account_timeout = (viewing_duration * new_video_count + 60) * len(links) + 120
        profile_timeout = max(per_account_timeout, 600)  # 最低10分
        self.log(f"[設定] プロファイルあたりのタイムアウト: {profile_timeout}秒 ({profile_timeout//60}分)")

        for i in range(0, len(checked_profiles), parallel_count):
            batch = checked_profiles[i:i + parallel_count]
            self.log(f"\n[バッチ {i//parallel_count + 1}] {len(batch)}個のプロファイルを並列実行中...")

            # 並列実行（各ブラウザ起動間に待機時間を入れてレート制限を回避）
            threads = []
            thread_profiles = []  # スレッドとプロファイルの対応を記録
            for idx, profile in enumerate(batch):
                thread = threading.Thread(target=process_wrapper, args=(profile,), daemon=True)
                thread.start()
                threads.append(thread)
                thread_profiles.append(profile)

                # 各ブラウザ起動間に1秒待機（レート制限対策）
                if idx < len(batch) - 1:
                    time.sleep(1)

            # 全スレッドの完了を待つ（タイムアウト付き）
            for thread, profile in zip(threads, thread_profiles):
                thread.join(timeout=profile_timeout)
                if thread.is_alive():
                    self.log(f"⚠ [{profile['name']}] タイムアウト（{profile_timeout}秒）- 次のプロファイルへ進みます", force_update=True)
                    # タイムアウトしたプロファイルの結果を記録
                    with results_lock:
                        # 既に結果が追加されていないかチェック
                        if not any(r['profile_name'] == profile['name'] for r in profile_results):
                            profile_results.append({
                                'profile_name': profile['name'],
                                'success_count': 0,
                                'error_count': 1,
                                'errors': [f'タイムアウト ({profile_timeout}秒)'],
                                'like_success': 0,
                                'like_total': 0,
                                'bookmark_success': 0,
                                'bookmark_total': 0,
                                'comment_success': 0,
                                'comment_total': 0
                            })

            self.log(f"[バッチ {i//parallel_count + 1}] 完了")

            # 次のバッチまで少し待機
            if i + parallel_count < len(checked_profiles):
                wait_time = random.randint(3, 8)
                self.log(f"次のバッチまで{wait_time}秒待機...")
                time.sleep(wait_time)

        # 実行ログを書き込み（手動実行とスケジュール実行を区別）
        execution_type = '新規動画閲覧（スケジュール）' if is_scheduled else '新規動画閲覧（手動）'
        self.log(f"[ログ記録] 実行ログをスプレッドシートに書き込み中...")
        self.write_execution_log(execution_type, profile_results)
        self.log(f"[ログ記録] ✓ 実行ログを書き込みました")

        # 実行サマリーを表示
        total_success = sum(r['success_count'] for r in profile_results)
        total_errors = sum(r['error_count'] for r in profile_results)
        total_profiles = len(profile_results)
        success_profiles = len([r for r in profile_results if r['success_count'] > 0])

        self.log("=" * 50)
        self.log("📊 新規動画閲覧 実行サマリー")
        self.log("=" * 50)
        self.log(f"✓ 成功したプロファイル: {success_profiles}/{total_profiles}")
        self.log(f"✓ 視聴成功動画数: {total_success}")
        self.log(f"✗ エラー発生数: {total_errors}")

        # エラーがあったプロファイルを表示
        if total_errors > 0:
            error_profiles = [r for r in profile_results if r['error_count'] > 0]
            self.log(f"\n⚠ エラーが発生したプロファイル ({len(error_profiles)}件):")
            for r in error_profiles[:5]:  # 最大5件まで表示
                self.log(f"  - {r['profile_name']}: エラー{r['error_count']}件")
                if r['errors']:
                    for err in r['errors'][:2]:  # 各プロファイルで最大2件
                        self.log(f"      {err}")

        self.log("=" * 50)
        elapsed_time = self.get_elapsed_time_str()
        self.log(f"全ての新規動画閲覧自動操作が完了しました（所要時間: {elapsed_time}）")
        self.log("=" * 50, force_update=True)

        # 進捗をリセット
        self.root.after(0, self.reset_progress)

        # メインスレッドでメッセージボックスを表示（所要時間付き）
        self.root.after(0, lambda: messagebox.showinfo("完了",
            f"新規動画閲覧自動操作が完了しました\n\n所要時間: {elapsed_time}"))

    def process_single_new_video_profile(self, profile, links):
        """1つのプロファイルで新規動画閲覧を実行（並列実行用）"""
        # 実行結果を追跡
        result = {
            'profile_name': profile['name'],
            'success_count': 0,
            'error_count': 0,
            'errors': [],
            'like_success': 0,
            'like_total': 0,
            'bookmark_success': 0,
            'bookmark_total': 0,
            'comment_success': 0,
            'comment_total': 0
        }

        try:
            new_video_count = self.new_video_count.get()
            viewing_duration = self.new_video_viewing_duration.get()

            user_id = profile['user_id']
            name = profile['name']

            self.log(f"\n--- プロファイル: {name} ({user_id}) ---", force_update=True)

            driver = None
            try:
                # ブラウザ起動
                self.log("ブラウザを起動中...")
                driver = self.start_browser(user_id)

                # ブラウザのタイトルを変更して識別しやすくする
                try:
                    driver.execute_script(f"document.title = '🆕 新規動画閲覧中 - {name}';")
                except:
                    pass

                # リンクをシャッフル（ランダム順にアクセス）
                shuffled_links = links.copy()
                random.shuffle(shuffled_links)
                self.log(f"全{len(shuffled_links)}アカウントをランダム順でアクセスします")

                # 各アカウントのリンクにアクセス
                for account_index, account_link in enumerate(shuffled_links, 1):
                    self.log(f"\n[{account_index}/{len(shuffled_links)}] アカウント: {account_link}")

                    try:
                        # アカウントページに移動（自動リロード対応）
                        if not self.load_page_with_retry(driver, account_link, max_retries=3, wait_time=3):
                            self.log("⚠ ページ読み込みに失敗しました。次のアカウントへ...")
                            continue

                        # タイトルを更新
                        try:
                            driver.execute_script(
                                f"document.title = '🆕 [{name}] アカウント{account_index}/{len(shuffled_links)} を読み込み中...';"
                            )
                        except:
                            pass

                        # ページのタイトルとURLを確認
                        try:
                            page_title = driver.title
                            current_url = driver.current_url
                            self.log(f"  ページタイトル: {page_title[:50]}")
                            self.log(f"  現在のURL: {current_url}")
                        except:
                            pass

                        # スクロールしてサムネイルを読み込む
                        self.log("  スクロールしてリールを読み込み中...")
                        try:
                            for i in range(3):  # 3回スクロールに増やす
                                driver.execute_script("window.scrollBy({top: 800, left: 0, behavior: 'smooth'});")
                                time.sleep(2)  # 待機時間を増やす
                                self.log(f"    スクロール {i+1}/3 完了")
                        except Exception as e:
                            self.log(f"  ⚠ スクロールエラー: {str(e)}")

                        # 最初のリール動画をクリックして開く
                        self.log("  最初のリールを開きます...")

                        # 複数のセレクタを試す
                        possible_selectors = [
                            "a[href*='/reel/']",
                            "a[href*='/p/']",
                            "article a",  # 投稿リンク全般
                            "div[role='button']",
                        ]

                        reel_elements = []
                        used_selector = None
                        for selector in possible_selectors:
                            try:
                                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                                if elements:
                                    reel_elements = elements
                                    used_selector = selector
                                    self.log(f"  ✓ セレクタ '{selector}' で{len(reel_elements)}件の要素を検出")
                                    break
                            except Exception as e:
                                self.log(f"  セレクタ '{selector}' 失敗: {str(e)}")
                                continue

                        if not reel_elements:
                            self.log(f"  ⚠ 全てのセレクタで要素が見つかりませんでした")

                        if reel_elements:
                            # 表示されている要素に絞り込む
                            visible_reels = []
                            for i, element in enumerate(reel_elements):
                                try:
                                    if element.is_displayed():
                                        visible_reels.append(element)
                                except:
                                    pass

                            self.log(f"  表示可能な要素: {len(visible_reels)}/{len(reel_elements)}")

                            target_reels = visible_reels if visible_reels else reel_elements
                            if target_reels:
                                self.log(f"  最初の要素をクリックします（{len(target_reels)}件中）")
                                target_reels[0].click()
                                time.sleep(3)

                                # 動画が開いたタブを最前面に表示
                                try:
                                    driver.switch_to.window(driver.current_window_handle)
                                except:
                                    pass

                                self.log("  ✓ リールを開きました")

                                # 新規動画を閲覧
                                self.log(f"  新規動画を{new_video_count}本閲覧します...")

                                # 頻度設定を取得
                                like_frequency = self.new_video_like_frequency.get()
                                bookmark_frequency = self.new_video_bookmark_frequency.get()
                                comment_frequency = self.new_video_comment_frequency.get()

                                # 全体のカウンター（アカウント×動画の通算）
                                total_video_count = (account_index - 1) * new_video_count

                                # 動画視聴ループ
                                for video_index in range(new_video_count):
                                    current_count = total_video_count + video_index + 1
                                    self.log(f"  [{video_index + 1}/{new_video_count}] 動画を閲覧中... (通算{current_count}本目)")

                                    # ブラウザタイトルを更新して進捗を表示
                                    try:
                                        driver.execute_script(
                                            f"document.title = '🆕 [{name}] アカウント{account_index}/{len(shuffled_links)} - 動画{video_index + 1}/{new_video_count}';"
                                        )
                                    except:
                                        pass

                                    # 動画が表示されるまで少し待機
                                    time.sleep(2)

                                    # 動画を閲覧
                                    self.log(f"    {viewing_duration}秒間視聴中...")
                                    time.sleep(viewing_duration)
                                    result['success_count'] += 1
                                    self.log(f"    ✓ 動画視聴完了")

                                    # いいね処理（頻度制御）
                                    should_like = self.new_video_enable_like.get() and (current_count % like_frequency == 0)
                                    if should_like:
                                        self.log(f"  [いいね頻度到達] {current_count}回目の視聴（{like_frequency}回に1回）")
                                        result['like_total'] += 1
                                        like_success = self.like_video(driver)
                                        if like_success:
                                            result['like_success'] += 1

                                    # ブックマーク処理（頻度制御）
                                    should_bookmark = self.new_video_enable_bookmark.get() and (current_count % bookmark_frequency == 0)
                                    if should_bookmark:
                                        self.log(f"  [ブックマーク頻度到達] {current_count}回目の視聴（{bookmark_frequency}回に1回）")
                                        result['bookmark_total'] += 1
                                        bookmark_success = self.bookmark_video(driver)
                                        if bookmark_success:
                                            result['bookmark_success'] += 1

                                    # コメント処理（頻度制御）
                                    should_comment = self.new_video_enable_comment.get() and (current_count % comment_frequency == 0)
                                    if should_comment:
                                        if hasattr(self, 'comment_texts') and self.comment_texts:
                                            self.log(f"  [コメント頻度到達] {current_count}回目の視聴（{comment_frequency}回に1回）")
                                            result['comment_total'] += 1
                                            # コメントテキストを順番に取得
                                            comment_text = self.comment_texts[self.comment_index % len(self.comment_texts)]
                                            self.comment_index += 1
                                            comment_success = self.comment_video(driver, comment_text)
                                            if comment_success:
                                                result['comment_success'] += 1
                                        else:
                                            self.log(f"  [コメント警告] コメントテキストが読み込まれていません - スプレッドシートURLを確認してください")

                                    # 次の動画へ（「次へ」ボタンをクリック）
                                    if video_index < new_video_count - 1:
                                        self.log(f"    次の動画に移動します...")
                                        try:
                                            # 「次へ」ボタンをクリック
                                            next_button_clicked = driver.execute_script("""
                                                // 「次へ」ボタンを探す（複数の方法を試す）

                                                // 方法1: aria-label="次へ"のSVGを持つボタン
                                                const nextSvg = document.querySelector('svg[aria-label="次へ"]');
                                                if (nextSvg) {
                                                    // SVGの親ボタンを探す
                                                    let parent = nextSvg;
                                                    for (let i = 0; i < 5; i++) {
                                                        parent = parent.parentElement;
                                                        if (!parent) break;
                                                        if (parent.tagName === 'BUTTON') {
                                                            parent.click();
                                                            return { success: true, method: 'aria-label' };
                                                        }
                                                    }
                                                }

                                                // 方法2: button._abl-クラス
                                                const nextButton = document.querySelector('button._abl-');
                                                if (nextButton) {
                                                    nextButton.click();
                                                    return { success: true, method: 'class _abl-' };
                                                }

                                                // 方法3: 下矢印アイコンを含むボタン（transform: rotate(90deg)）
                                                const rotatedButtons = Array.from(document.querySelectorAll('button')).filter(btn => {
                                                    const span = btn.querySelector('span[style*="rotate(90deg)"]');
                                                    return span !== null;
                                                });
                                                if (rotatedButtons.length > 0) {
                                                    rotatedButtons[0].click();
                                                    return { success: true, method: 'rotated span' };
                                                }

                                                return { success: false, error: 'Next button not found' };
                                            """)

                                            if next_button_clicked and next_button_clicked.get('success'):
                                                method = next_button_clicked.get('method', '不明')
                                                self.log(f"    ✓ 次の動画に移動しました（方法: {method}）")
                                                time.sleep(3)  # 次の動画が読み込まれるまで待機
                                            else:
                                                self.log(f"    ⚠ 次へボタンが見つかりませんでした")
                                                self.log(f"    残り{new_video_count - video_index - 1}本の動画をスキップします")
                                                break
                                        except Exception as e:
                                            self.log(f"    ⚠ 次の動画への移動に失敗: {str(e)}")
                                            self.log(f"    残り{new_video_count - video_index - 1}本の動画をスキップします")
                                            break

                                # 次のアカウントまで少し待機
                                if account_index < len(shuffled_links):
                                    wait_time = random.randint(2, 5)
                                    self.log(f"  次のアカウントまで{wait_time}秒待機...")
                                    time.sleep(wait_time)
                            else:
                                error_msg = f"[{account_link}] 表示されているリールが見つかりません"
                                self.log(f"  ⚠ {error_msg}")
                                result['error_count'] += 1
                                result['errors'].append(error_msg)
                        else:
                            error_msg = f"[{account_link}] リール要素が検出できません（セレクタ不一致）"
                            self.log(f"  ⚠ {error_msg}")
                            result['error_count'] += 1
                            result['errors'].append(error_msg)

                    except Exception as e:
                        self.log(f"  ✗ アカウント処理エラー: {str(e)}")
                        result['error_count'] += 1
                        result['errors'].append(f"{account_link}: {str(e)}")

                self.log(f"✓ プロファイル {name} の新規動画閲覧完了", force_update=True)

            except Exception as e:
                self.log(f"✗ プロファイル {name} でエラー: {str(e)}", force_update=True)
                result['error_count'] += 1
                result['errors'].append(str(e))

            finally:
                # ブラウザを閉じる
                if driver:
                    try:
                        driver.quit()
                        self.log("ブラウザを閉じました")
                    except:
                        pass

                # プロファイルのブラウザを停止
                try:
                    base_url = self.get_api_base_url()
                    requests.get(f"{base_url}/api/v1/browser/stop", params={'user_id': user_id})
                except:
                    pass

        except Exception as e:
            self.log(f"✗ プロファイル処理全体でエラー: {str(e)}", force_update=True)
            result['error_count'] += 1
            result['errors'].append(str(e))

        return result


def main():
    root = tk.Tk()
    app = AdsPowerInstagramApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
