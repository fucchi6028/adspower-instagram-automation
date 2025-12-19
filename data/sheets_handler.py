"""
Google Sheetsハンドラーモジュール
Google Sheets APIを使用したデータ読み書きを担当
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path

import gspread
from google.oauth2.service_account import Credentials


class GoogleSheetsHandler:
    """Google Sheetsハンドラー"""

    SCOPES = [
        'https://www.googleapis.com/auth/spreadsheets',
        'https://www.googleapis.com/auth/drive'
    ]

    def __init__(
        self,
        credentials_path: str,
        accounts_url: str = "",
        posts_url: str = "",
        stories_url: str = "",
        personas_url: str = "",
        comments_url: str = ""
    ):
        self.credentials_path = credentials_path
        self.accounts_url = accounts_url
        self.posts_url = posts_url
        self.stories_url = stories_url
        self.personas_url = personas_url
        self.comments_url = comments_url

        self.client: Optional[gspread.Client] = None
        self._connect()

        # アカウントごとのワークシートマッピングをキャッシュ
        self._account_worksheets: Dict[str, str] = {}

    def _connect(self) -> bool:
        """Google Sheets APIに接続"""
        try:
            if not Path(self.credentials_path).exists():
                print(f"認証情報ファイルが見つかりません: {self.credentials_path}")
                return False

            creds = Credentials.from_service_account_file(
                self.credentials_path,
                scopes=self.SCOPES
            )
            self.client = gspread.authorize(creds)
            return True

        except Exception as e:
            print(f"Google Sheets接続エラー: {e}")
            return False

    def _open_spreadsheet(self, url: str) -> Optional[gspread.Spreadsheet]:
        """URLからスプレッドシートを開く"""
        if not self.client or not url:
            return None

        try:
            return self.client.open_by_url(url)
        except Exception as e:
            print(f"スプレッドシートを開けません: {e}")
            return None

    def _parse_datetime(
        self,
        date_val: Any,
        time_val: Any
    ) -> Optional[datetime]:
        """日付と時刻をパース"""
        try:
            if not date_val or not time_val:
                return None

            # 日付処理
            if isinstance(date_val, str):
                date_part = datetime.strptime(date_val, "%Y-%m-%d").date()
            else:
                return None

            # 時刻処理
            if isinstance(time_val, str) and ":" in time_val:
                parts = time_val.split(":")
                hour = int(parts[0])
                minute = int(parts[1]) if len(parts) > 1 else 0
                time_part = datetime.strptime(f"{hour}:{minute}", "%H:%M").time()
            else:
                return None

            return datetime.combine(date_part, time_part)

        except Exception:
            return None

    def _parse_bool(self, value: Any) -> bool:
        """値をbooleanに変換"""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.upper() in ('TRUE', 'YES', '1', 'ON')
        return bool(value)

    def load_accounts(self) -> List[Dict[str, Any]]:
        """アカウント一覧を読み込み"""
        spreadsheet = self._open_spreadsheet(self.accounts_url)
        if not spreadsheet:
            return []

        try:
            worksheet = spreadsheet.sheet1
            # get_all_values()を使用して空ヘッダー問題を回避
            all_values = worksheet.get_all_values()
            if not all_values or len(all_values) < 2:
                return []

            # ヘッダー行を取得（空でないカラムのみ使用）
            headers = all_values[0]
            data_rows = all_values[1:]

            accounts = []
            for i, row in enumerate(data_rows, 1):
                # ヘッダーと値をマッピング
                record = {}
                for j, header in enumerate(headers):
                    if header and j < len(row):  # 空のヘッダーはスキップ
                        record[header] = row[j]

                # account_keyが空の行はスキップ
                account_key = str(record.get('account_key', '')).strip()
                if not account_key:
                    continue

                account = {
                    'no': i,
                    'account_key': account_key,
                    'ig_username': str(record.get('ig_username', '')).strip(),
                    'is_active': self._parse_bool(record.get('is_active', True)),
                    'max_reels_per_day': int(record.get('max_reels_per_day', 10) or 10),
                    'min_interval_minutes': int(record.get('min_interval_minutes', 30) or 30),
                    'proxy': str(record.get('proxy', '')),
                    'ig_user_id': str(record.get('ig_user_id', '')),
                    'access_token': str(record.get('access_token', '')),
                    # 投稿用ワークシート名（タブ名）
                    'worksheet_name': str(record.get('worksheet_name', '')).strip() or None
                }
                accounts.append(account)

                # ワークシートマッピングをキャッシュ
                if account['worksheet_name']:
                    self._account_worksheets[account['account_key']] = account['worksheet_name']

            return accounts

        except Exception as e:
            print(f"アカウント読み込みエラー: {e}")
            return []

    def get_worksheet_names(self, spreadsheet_url: str) -> List[str]:
        """スプレッドシート内の全ワークシート名を取得"""
        spreadsheet = self._open_spreadsheet(spreadsheet_url)
        if not spreadsheet:
            return []

        try:
            return [ws.title for ws in spreadsheet.worksheets()]
        except Exception as e:
            print(f"ワークシート一覧取得エラー: {e}")
            return []

    def _get_worksheet_by_name(
        self,
        spreadsheet: gspread.Spreadsheet,
        worksheet_name: Optional[str] = None,
        fallback_to_sheet1: bool = False
    ) -> Optional[gspread.Worksheet]:
        """ワークシート名でワークシートを取得

        Args:
            spreadsheet: スプレッドシートオブジェクト
            worksheet_name: ワークシート名
            fallback_to_sheet1: Trueの場合、見つからなければsheet1を返す
        """
        try:
            if worksheet_name:
                return spreadsheet.worksheet(worksheet_name)
            return spreadsheet.sheet1
        except gspread.WorksheetNotFound:
            print(f"ワークシート '{worksheet_name}' が見つかりません")
            if fallback_to_sheet1:
                return spreadsheet.sheet1
            return None
        except Exception as e:
            print(f"ワークシート取得エラー: {e}")
            if fallback_to_sheet1:
                return spreadsheet.sheet1
            return None

    def load_posts(self, worksheet_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        投稿スケジュールを読み込み

        Args:
            worksheet_name: 特定のワークシートから読み込む場合に指定
                          Noneの場合は全ワークシートから読み込み
        """
        spreadsheet = self._open_spreadsheet(self.posts_url)
        if not spreadsheet:
            return []

        try:
            posts = []

            # ワークシート名指定がある場合はそのシートのみ
            if worksheet_name:
                worksheets = [self._get_worksheet_by_name(spreadsheet, worksheet_name)]
            else:
                # 全ワークシートから読み込み
                worksheets = spreadsheet.worksheets()

            for worksheet in worksheets:
                if worksheet is None:
                    continue

                try:
                    records = worksheet.get_all_records()
                except Exception:
                    continue

                for i, record in enumerate(records, 2):  # ヘッダー行を考慮
                    # account_keyがない場合はスキップ（ヘッダー構造が違う可能性）
                    if not record.get('account_key') and not record.get('post_id'):
                        continue

                    scheduled_dt = self._parse_datetime(
                        record.get('scheduled_date'),
                        record.get('scheduled_time')
                    )

                    post = {
                        'post_id': str(record.get('post_id', '')),
                        'account_key': str(record.get('account_key', '')),
                        'video_path': str(record.get('video_path', '')),
                        'caption': str(record.get('caption', '')),
                        'hashtags': str(record.get('hashtags', '')),
                        'scheduled_date': record.get('scheduled_date'),
                        'scheduled_time': record.get('scheduled_time'),
                        'scheduled_datetime': scheduled_dt,
                        'status': str(record.get('status', 'PENDING')),
                        'posted_at': record.get('posted_at'),
                        'ig_media_code': str(record.get('ig_media_code', '')),
                        'last_error': str(record.get('last_error', '')),
                        '_row': i,
                        '_worksheet': worksheet.title
                    }
                    posts.append(post)

            return posts

        except Exception as e:
            print(f"投稿読み込みエラー: {e}")
            return []

    def load_posts_by_account(self, account_key: str) -> List[Dict[str, Any]]:
        """
        特定アカウント用の投稿を読み込み

        アカウントに紐づいたワークシートがあればそこから、
        なければ全シートから該当アカウントの投稿を抽出
        """
        worksheet_name = self._account_worksheets.get(account_key)

        if worksheet_name:
            # 指定ワークシートから読み込み
            posts = self.load_posts(worksheet_name)
            # 念のためaccount_keyでもフィルタ
            return [p for p in posts if p.get('account_key') == account_key]
        else:
            # 全シートから該当アカウントの投稿を抽出
            all_posts = self.load_posts()
            return [p for p in all_posts if p.get('account_key') == account_key]

    def load_stories(self) -> List[Dict[str, Any]]:
        """ストーリースケジュールを読み込み（全シートから）"""
        spreadsheet = self._open_spreadsheet(self.stories_url)
        if not spreadsheet:
            return []

        try:
            stories = []

            # 全ワークシートから読み込み
            for worksheet in spreadsheet.worksheets():
                try:
                    records = worksheet.get_all_records()
                except Exception:
                    continue

                for i, record in enumerate(records, 2):  # ヘッダー行を考慮
                    # story_idを取得（なければ行番号をIDとして使用）
                    story_id = str(record.get('story_id', '')).strip()

                    # account_keyまたはmedia_pathがあればデータとして扱う
                    account_key = str(record.get('account_key', '')).strip()
                    media_path = str(record.get('media_path', '')).strip()

                    # account_keyもmedia_pathもない場合はスキップ
                    if not account_key and not media_path:
                        continue

                    # story_idがなければ自動生成
                    if not story_id:
                        story_id = f"{worksheet.title}_row{i}"

                    scheduled_dt = self._parse_datetime(
                        record.get('scheduled_date'),
                        record.get('scheduled_time')
                    )

                    story = {
                        'story_id': story_id,
                        'account_key': account_key,
                        'media_path': media_path,
                        'media_type': str(record.get('media_type', 'image')),
                        'link_url': str(record.get('link_url', '')),
                        'link_title': str(record.get('link_title', '')),
                        'scheduled_date': record.get('scheduled_date'),
                        'scheduled_time': record.get('scheduled_time'),
                        'scheduled_datetime': scheduled_dt,
                        'status': str(record.get('status', 'PENDING')),
                        'posted_at': record.get('posted_at'),
                        'ig_media_pk': str(record.get('ig_media_pk', '')),
                        'last_error': str(record.get('last_error', '')),
                        '_row': i,
                        '_worksheet': worksheet.title
                    }
                    stories.append(story)

            return stories

        except Exception as e:
            print(f"ストーリー読み込みエラー: {e}")
            return []

    def update_post_status(
        self,
        post_id: str,
        status: str,
        posted_at: Optional[datetime] = None,
        ig_media_code: str = "",
        error_message: str = "",
        worksheet_name: Optional[str] = None
    ) -> bool:
        """投稿ステータスを更新"""
        print(f"    [DEBUG] 投稿ステータス更新開始: post_id={post_id}, status={status}, worksheet={worksheet_name}")

        spreadsheet = self._open_spreadsheet(self.posts_url)
        if not spreadsheet:
            print(f"    [DEBUG] スプレッドシートを開けませんでした")
            return False

        try:
            worksheet = None
            row = None

            # ワークシート名指定がある場合はそのシートを使用
            if worksheet_name:
                worksheet = self._get_worksheet_by_name(spreadsheet, worksheet_name, fallback_to_sheet1=False)
                if worksheet:
                    print(f"    [DEBUG] ワークシート '{worksheet_name}' を使用")
                    # そのシートでpost_idを検索
                    try:
                        cell = worksheet.find(post_id)
                        if cell:
                            row = cell.row
                            print(f"    [DEBUG] post_id '{post_id}' をシート '{worksheet_name}' の行 {row} で発見")
                        else:
                            print(f"    [DEBUG] post_id '{post_id}' がシート '{worksheet_name}' で見つかりません")
                    except Exception as e:
                        print(f"    [DEBUG] post_id検索エラー: {e}")
                else:
                    print(f"    [DEBUG] ワークシート '{worksheet_name}' が見つかりません。全シートから検索します。")

            # ワークシートが見つからない、またはpost_idが見つからない場合は全シートから検索
            if worksheet is None or row is None:
                print(f"    [DEBUG] 全シートからpost_id '{post_id}' を検索中...")
                for ws in spreadsheet.worksheets():
                    try:
                        cell = ws.find(post_id)
                        if cell:
                            worksheet = ws
                            row = cell.row
                            print(f"    [DEBUG] post_id '{post_id}' をシート '{ws.title}' の行 {row} で発見")
                            break
                    except:
                        continue

            if worksheet is None or row is None:
                print(f"    [DEBUG] post_id '{post_id}' がどのシートでも見つかりませんでした")
                return False

            print(f"    [DEBUG] 更新対象: シート '{worksheet.title}' 行 {row}")

            # ヘッダー行から列インデックスを取得
            headers = worksheet.row_values(1)
            headers_lower = [h.lower() for h in headers]

            # 列名を検索（大文字小文字を区別しない）
            def find_col(names, default):
                for name in names:
                    if name.lower() in headers_lower:
                        return headers_lower.index(name.lower()) + 1
                return default

            status_col = find_col(['status'], 8)
            posted_at_col = find_col(['posted_at', 'posted'], 9)
            media_code_col = find_col(['ig_media_code', 'media_code'], 10)
            error_col = find_col(['last_error', 'error', 'error_message'], 11)

            # バッチ更新
            updates = [
                {'range': f'{gspread.utils.rowcol_to_a1(row, status_col)}', 'values': [[status]]}
            ]

            # posted_atとig_media_codeは常に更新（空でも列を更新）
            updates.append({
                'range': f'{gspread.utils.rowcol_to_a1(row, posted_at_col)}',
                'values': [[posted_at.strftime("%Y-%m-%d %H:%M:%S") if posted_at else '']]
            })

            updates.append({
                'range': f'{gspread.utils.rowcol_to_a1(row, media_code_col)}',
                'values': [[ig_media_code if ig_media_code else '']]
            })

            updates.append({
                'range': f'{gspread.utils.rowcol_to_a1(row, error_col)}',
                'values': [[error_message]]
            })

            worksheet.batch_update(updates)
            print(f"    [DEBUG] 投稿ステータス更新成功 (シート: {worksheet.title})")
            return True

        except Exception as e:
            print(f"    [DEBUG] 投稿ステータス更新エラー: {e}")
            import traceback
            traceback.print_exc()
            return False

    def update_story_status(
        self,
        story_id: str,
        status: str,
        posted_at: Optional[datetime] = None,
        ig_media_pk: str = "",
        error_message: str = "",
        row_number: Optional[int] = None,
        worksheet_name: Optional[str] = None
    ) -> bool:
        """ストーリーステータスを更新

        Args:
            story_id: ストーリーID
            status: 新しいステータス
            posted_at: 投稿日時
            ig_media_pk: InstagramメディアPK
            error_message: エラーメッセージ
            row_number: 行番号（指定時はstory_id検索をスキップ）
            worksheet_name: ワークシート名（指定時はそのシートを使用）
        """
        print(f"    [DEBUG] ストーリーステータス更新開始: story_id={story_id}, status={status}, row={row_number}, worksheet={worksheet_name}")

        if not self.stories_url:
            print(f"    [DEBUG] stories_urlが未設定")
            return False

        spreadsheet = self._open_spreadsheet(self.stories_url)
        if not spreadsheet:
            print(f"    [DEBUG] スプレッドシートを開けませんでした")
            return False

        try:
            worksheet = None
            row = row_number

            # ワークシート名が指定されている場合はそのシートを使用
            if worksheet_name:
                worksheet = self._get_worksheet_by_name(spreadsheet, worksheet_name)
            elif row_number is not None:
                # 行番号のみ指定で、ワークシート名がない場合は全シートから検索
                for ws in spreadsheet.worksheets():
                    try:
                        cell = ws.find(story_id)
                        if cell:
                            worksheet = ws
                            row = cell.row
                            print(f"    [DEBUG] story_id '{story_id}' をシート '{ws.title}' で発見")
                            break
                    except:
                        continue
            else:
                # story_idで全シートから検索
                for ws in spreadsheet.worksheets():
                    try:
                        cell = ws.find(story_id)
                        if cell:
                            worksheet = ws
                            row = cell.row
                            print(f"    [DEBUG] story_id '{story_id}' をシート '{ws.title}' で発見")
                            break
                    except:
                        continue

            if worksheet is None:
                print(f"    [DEBUG] story_id '{story_id}' が見つかりませんでした")
                return False

            # ヘッダー行から列インデックスを取得
            headers = worksheet.row_values(1)
            print(f"    [DEBUG] シート: {worksheet.title}, ヘッダー: {headers}")

            status_col = headers.index('status') + 1 if 'status' in headers else 9
            posted_at_col = headers.index('posted_at') + 1 if 'posted_at' in headers else 10
            # ig_media_pkまたはig_media_codeのどちらかを探す
            if 'ig_media_pk' in headers:
                media_pk_col = headers.index('ig_media_pk') + 1
            elif 'ig_media_code' in headers:
                media_pk_col = headers.index('ig_media_code') + 1
            else:
                media_pk_col = 11
            error_col = headers.index('last_error') + 1 if 'last_error' in headers else 12

            print(f"    [DEBUG] 列位置: status={status_col}, posted_at={posted_at_col}, media_pk={media_pk_col}, error={error_col}")

            # バッチ更新
            updates = [
                {'range': f'{gspread.utils.rowcol_to_a1(row, status_col)}', 'values': [[status]]}
            ]

            if posted_at:
                updates.append({
                    'range': f'{gspread.utils.rowcol_to_a1(row, posted_at_col)}',
                    'values': [[posted_at.strftime("%Y-%m-%d %H:%M:%S")]]
                })

            if ig_media_pk:
                updates.append({
                    'range': f'{gspread.utils.rowcol_to_a1(row, media_pk_col)}',
                    'values': [[ig_media_pk]]
                })

            updates.append({
                'range': f'{gspread.utils.rowcol_to_a1(row, error_col)}',
                'values': [[error_message]]
            })

            print(f"    [DEBUG] 更新内容: row={row}, updates={updates}")
            worksheet.batch_update(updates)
            print(f"    [DEBUG] ストーリーステータス更新成功 (シート: {worksheet.title})")
            return True

        except Exception as e:
            print(f"    [DEBUG] ストーリーステータス更新エラー: {e}")
            import traceback
            traceback.print_exc()
            return False

    def get_pending_posts(
        self,
        current_time: Optional[datetime] = None,
        today_only: bool = True
    ) -> List[Dict[str, Any]]:
        """
        保留中の投稿を取得

        Args:
            current_time: 現在時刻
            today_only: Trueの場合、当日分のみを対象とする（デフォルト: True）
                       過去日のPENDINGは投稿しない
        """
        current_time = current_time or datetime.now()
        today = current_time.date()
        posts = self.load_posts()

        pending = []
        for p in posts:
            if p['status'] != 'PENDING':
                continue
            if not p['scheduled_datetime']:
                continue
            if p['scheduled_datetime'] > current_time:
                continue

            # 当日分のみモード
            if today_only:
                if p['scheduled_datetime'].date() == today:
                    pending.append(p)
            else:
                pending.append(p)

        return pending

    def get_pending_stories(
        self,
        current_time: Optional[datetime] = None,
        today_only: bool = True
    ) -> List[Dict[str, Any]]:
        """
        保留中のストーリーを取得

        Args:
            current_time: 現在時刻
            today_only: Trueの場合、当日分のみを対象とする（デフォルト: True）
        """
        current_time = current_time or datetime.now()
        today = current_time.date()
        stories = self.load_stories()

        pending = []
        for s in stories:
            if s['status'] != 'PENDING':
                continue
            if not s['scheduled_datetime']:
                continue
            if s['scheduled_datetime'] > current_time:
                continue

            if today_only:
                if s['scheduled_datetime'].date() == today:
                    pending.append(s)
            else:
                pending.append(s)

        return pending

    def test_connection(self) -> Dict[str, bool]:
        """接続テスト"""
        results = {
            'api_connected': self.client is not None,
            'accounts_accessible': False,
            'posts_accessible': False,
            'stories_accessible': False,
            'personas_accessible': False,
            'comments_accessible': False
        }

        if self.client:
            if self.accounts_url:
                results['accounts_accessible'] = self._open_spreadsheet(self.accounts_url) is not None

            if self.posts_url:
                results['posts_accessible'] = self._open_spreadsheet(self.posts_url) is not None

            if self.stories_url:
                results['stories_accessible'] = self._open_spreadsheet(self.stories_url) is not None

            if self.personas_url:
                results['personas_accessible'] = self._open_spreadsheet(self.personas_url) is not None

            if self.comments_url:
                results['comments_accessible'] = self._open_spreadsheet(self.comments_url) is not None

        return results

    # ========== 人物像（ペルソナ）関連 ==========

    def load_personas(self) -> Dict[str, Dict[str, Any]]:
        """
        アカウント人物像を読み込み

        Returns:
            dict: {account_key: persona_dict}

        シート構成:
            account_key, persona_name, persona_description, tone, language_style, reply_guidelines
        """
        spreadsheet = self._open_spreadsheet(self.personas_url)
        if not spreadsheet:
            print("人物像スプレッドシートが設定されていません")
            return {}

        try:
            worksheet = spreadsheet.sheet1
            records = worksheet.get_all_records()

            personas = {}
            for record in records:
                account_key = str(record.get('account_key', '')).strip()
                if not account_key:
                    continue

                persona = {
                    'account_key': account_key,
                    'persona_name': str(record.get('persona_name', '')),
                    'persona_description': str(record.get('persona_description', '')),
                    'tone': str(record.get('tone', '')),
                    'language_style': str(record.get('language_style', '')),
                    'reply_guidelines': str(record.get('reply_guidelines', '')),
                }
                personas[account_key] = persona

            return personas

        except Exception as e:
            print(f"人物像読み込みエラー: {e}")
            return {}

    def get_persona_by_account(self, account_key: str) -> Optional[Dict[str, Any]]:
        """特定アカウントの人物像を取得"""
        personas = self.load_personas()
        return personas.get(account_key)

    # ========== コメント関連 ==========

    def save_comments(self, comments: List[Dict[str, Any]]) -> int:
        """
        コメントをスプレッドシートに保存（重複チェック付き）

        Args:
            comments: コメント情報のリスト

        Returns:
            int: 保存した件数

        シート構成:
            comment_id, post_id, account_key, ig_media_code, commenter_username,
            comment_text, received_at, reply_status, reply_text, reply_scheduled_time,
            replied_at, last_error
        """
        spreadsheet = self._open_spreadsheet(self.comments_url)
        if not spreadsheet:
            print("コメントスプレッドシートが設定されていません")
            return 0

        try:
            worksheet = spreadsheet.sheet1
            all_values = worksheet.get_all_values()

            # 既存のコメントIDを取得（重複チェック用）
            existing_comment_ids = set()
            for row in all_values[1:]:  # ヘッダー行をスキップ
                if row and row[0]:
                    existing_comment_ids.add(row[0])

            # 新規コメントのみをフィルタ
            new_comments = [
                c for c in comments
                if c.get('comment_id') not in existing_comment_ids
            ]

            if not new_comments:
                print(f"新規コメントはありません（{len(comments)}件すべて既存）")
                return 0

            # 新規コメントを追加
            rows_to_append = []
            for comment in new_comments:
                row = [
                    comment.get('comment_id', ''),
                    comment.get('post_id', ''),
                    comment.get('account_key', ''),
                    comment.get('ig_media_code', ''),
                    comment.get('commenter_username', ''),
                    comment.get('comment_text', ''),
                    comment.get('received_at', ''),
                    comment.get('reply_status', 'PENDING'),
                    comment.get('reply_text', ''),
                    comment.get('reply_scheduled_time', ''),
                    comment.get('replied_at', ''),
                    comment.get('last_error', ''),
                ]
                rows_to_append.append(row)

            # 一括追加
            worksheet.append_rows(rows_to_append)
            print(f"{len(new_comments)}件の新規コメントを保存しました")
            return len(new_comments)

        except Exception as e:
            print(f"コメント保存エラー: {e}")
            return 0

    def load_comments(self, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        コメント一覧を読み込み

        Args:
            status_filter: ステータスでフィルタ（PENDING, SCHEDULED, REPLIED, ERROR）

        Returns:
            list: コメント情報のリスト
        """
        spreadsheet = self._open_spreadsheet(self.comments_url)
        if not spreadsheet:
            return []

        try:
            worksheet = spreadsheet.sheet1
            records = worksheet.get_all_records()

            comments = []
            for i, record in enumerate(records, 2):  # ヘッダー行を考慮
                comment_id = str(record.get('comment_id', '')).strip()
                if not comment_id:
                    continue

                status = str(record.get('reply_status', 'PENDING'))

                # ステータスフィルタ
                if status_filter and status != status_filter:
                    continue

                comment = {
                    'comment_id': comment_id,
                    'post_id': str(record.get('post_id', '')),
                    'account_key': str(record.get('account_key', '')),
                    'ig_media_code': str(record.get('ig_media_code', '')),
                    'commenter_username': str(record.get('commenter_username', '')),
                    'comment_text': str(record.get('comment_text', '')),
                    'received_at': str(record.get('received_at', '')),
                    'reply_status': status,
                    'reply_text': str(record.get('reply_text', '')),
                    'reply_scheduled_time': str(record.get('reply_scheduled_time', '')),
                    'replied_at': str(record.get('replied_at', '')),
                    'last_error': str(record.get('last_error', '')),
                    '_row': i
                }
                comments.append(comment)

            return comments

        except Exception as e:
            print(f"コメント読み込みエラー: {e}")
            return []

    def get_pending_comments(self) -> List[Dict[str, Any]]:
        """PENDINGステータスのコメントを取得"""
        return self.load_comments(status_filter='PENDING')

    def get_scheduled_comments(self) -> List[Dict[str, Any]]:
        """
        SCHEDULEDステータスのコメントを取得
        （既に返信日時が設定されているものは除外）
        """
        comments = self.load_comments(status_filter='SCHEDULED')

        # 返信日時が設定済みのものを除外
        return [c for c in comments if not c.get('replied_at')]

    def get_comments_by_account(self, account_key: str) -> List[Dict[str, Any]]:
        """アカウント別コメント一覧を取得"""
        comments = self.load_comments()
        return [c for c in comments if c.get('account_key') == account_key]

    def update_comment_status(
        self,
        comment_id: str,
        status: str,
        replied_at: Optional[datetime] = None,
        error_message: str = ""
    ) -> bool:
        """
        コメントステータスを更新

        Args:
            comment_id: コメントID
            status: 新しいステータス（PENDING, SCHEDULED, REPLIED, ERROR）
            replied_at: 返信日時
            error_message: エラーメッセージ
        """
        spreadsheet = self._open_spreadsheet(self.comments_url)
        if not spreadsheet:
            return False

        try:
            worksheet = spreadsheet.sheet1

            # comment_idで行を検索
            cell = worksheet.find(comment_id)
            if not cell:
                print(f"コメント '{comment_id}' が見つかりません")
                return False

            row = cell.row

            # ヘッダー行から列インデックスを取得
            headers = worksheet.row_values(1)
            status_col = headers.index('reply_status') + 1 if 'reply_status' in headers else 8
            replied_at_col = headers.index('replied_at') + 1 if 'replied_at' in headers else 11
            error_col = headers.index('last_error') + 1 if 'last_error' in headers else 12

            # バッチ更新
            updates = [
                {'range': f'{gspread.utils.rowcol_to_a1(row, status_col)}', 'values': [[status]]}
            ]

            if replied_at:
                updates.append({
                    'range': f'{gspread.utils.rowcol_to_a1(row, replied_at_col)}',
                    'values': [[replied_at.strftime("%Y-%m-%d %H:%M:%S")]]
                })

            updates.append({
                'range': f'{gspread.utils.rowcol_to_a1(row, error_col)}',
                'values': [[error_message]]
            })

            worksheet.batch_update(updates)
            print(f"コメント {comment_id} のステータスを {status} に更新しました")
            return True

        except Exception as e:
            print(f"コメントステータス更新エラー: {e}")
            return False

    def update_comment_with_reply(
        self,
        comment_id: str,
        reply_text: str,
        reply_scheduled_time: datetime,
        status: str = 'SCHEDULED'
    ) -> bool:
        """
        コメントに返信文とスケジュールを設定

        Args:
            comment_id: コメントID
            reply_text: 返信本文
            reply_scheduled_time: 返信予定日時
            status: ステータス（デフォルト: SCHEDULED）
        """
        spreadsheet = self._open_spreadsheet(self.comments_url)
        if not spreadsheet:
            return False

        try:
            worksheet = spreadsheet.sheet1

            # comment_idで行を検索
            cell = worksheet.find(comment_id)
            if not cell:
                print(f"コメント '{comment_id}' が見つかりません")
                return False

            row = cell.row

            # ヘッダー行から列インデックスを取得
            headers = worksheet.row_values(1)
            status_col = headers.index('reply_status') + 1 if 'reply_status' in headers else 8
            reply_text_col = headers.index('reply_text') + 1 if 'reply_text' in headers else 9
            scheduled_col = headers.index('reply_scheduled_time') + 1 if 'reply_scheduled_time' in headers else 10

            # バッチ更新
            updates = [
                {'range': f'{gspread.utils.rowcol_to_a1(row, status_col)}', 'values': [[status]]},
                {'range': f'{gspread.utils.rowcol_to_a1(row, reply_text_col)}', 'values': [[reply_text]]},
                {'range': f'{gspread.utils.rowcol_to_a1(row, scheduled_col)}',
                 'values': [[reply_scheduled_time.strftime("%Y-%m-%d %H:%M:%S")]]}
            ]

            worksheet.batch_update(updates)
            print(f"コメント {comment_id} に返信をスケジュールしました")
            return True

        except Exception as e:
            print(f"コメント返信設定エラー: {e}")
            return False

    def get_comment_statistics(self) -> Dict[str, int]:
        """コメント統計情報を取得"""
        comments = self.load_comments()

        return {
            'total': len(comments),
            'pending': len([c for c in comments if c.get('reply_status') == 'PENDING']),
            'scheduled': len([c for c in comments if c.get('reply_status') == 'SCHEDULED']),
            'replied': len([c for c in comments if c.get('reply_status') == 'REPLIED']),
            'error': len([c for c in comments if c.get('reply_status') == 'ERROR'])
        }
