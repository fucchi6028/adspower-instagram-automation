"""
Excelハンドラーモジュール
Excel/スプレッドシートのデータ読み書きを担当
"""

import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter


class ExcelHandler:
    """Excelファイルハンドラー"""

    def __init__(
        self,
        accounts_path: str = "",
        posts_path: str = "",
        stories_path: str = ""
    ):
        self.accounts_path = accounts_path
        self.posts_path = posts_path
        self.stories_path = stories_path

    def _load_workbook_safe(
        self,
        file_path: str,
        max_retries: int = 3
    ) -> Optional[Workbook]:
        """ファイルロック対応でワークブックを読み込み"""
        for attempt in range(max_retries):
            try:
                return load_workbook(file_path)
            except PermissionError:
                if attempt < max_retries - 1:
                    time.sleep(2)
                else:
                    print(f"ファイルを開けません（使用中）: {file_path}")
                    return None
            except Exception as e:
                print(f"ファイル読み込みエラー: {e}")
                return None
        return None

    def _save_workbook_safe(
        self,
        wb: Workbook,
        file_path: str,
        max_retries: int = 3
    ) -> bool:
        """ファイルロック対応でワークブックを保存"""
        for attempt in range(max_retries):
            try:
                wb.save(file_path)
                return True
            except PermissionError:
                if attempt < max_retries - 1:
                    time.sleep(2)
                else:
                    print(f"ファイルを保存できません（使用中）: {file_path}")
                    return False
            except Exception as e:
                print(f"ファイル保存エラー: {e}")
                return False
        return False

    def _parse_datetime(
        self,
        date_val: Any,
        time_val: Any
    ) -> Optional[datetime]:
        """日付と時刻をパースしてdatetimeを返す"""
        try:
            # 日付処理
            if isinstance(date_val, datetime):
                date_part = date_val.date()
            elif isinstance(date_val, str):
                date_part = datetime.strptime(date_val, "%Y-%m-%d").date()
            else:
                return None

            # 時刻処理
            if isinstance(time_val, datetime):
                time_part = time_val.time()
            elif isinstance(time_val, str):
                if ":" in time_val:
                    parts = time_val.split(":")
                    hour = int(parts[0])
                    minute = int(parts[1]) if len(parts) > 1 else 0
                    time_part = datetime.strptime(f"{hour}:{minute}", "%H:%M").time()
                else:
                    return None
            else:
                return None

            return datetime.combine(date_part, time_part)

        except Exception as e:
            print(f"日時パースエラー: {e}")
            return None

    def _parse_bool(self, value: Any) -> bool:
        """値をbooleanに変換"""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.upper() in ('TRUE', 'YES', '1', 'ON')
        return bool(value)

    def load_accounts(self) -> List[Dict[str, Any]]:
        """
        アカウント一覧を読み込み

        Expected columns:
        A: No
        B: account_key
        C: ig_username
        D: is_active
        E: max_reels_per_day
        F: min_interval_minutes
        G: proxy
        H: ig_user_id (公式API用)
        I: access_token (公式API用)

        Returns:
            アカウント情報のリスト
        """
        if not self.accounts_path:
            return []

        wb = self._load_workbook_safe(self.accounts_path)
        if not wb:
            return []

        ws = wb.active
        accounts = []

        for row in range(2, ws.max_row + 1):
            # 空行チェック
            if not ws.cell(row, 2).value:
                continue

            account = {
                'no': ws.cell(row, 1).value,
                'account_key': str(ws.cell(row, 2).value or ''),
                'ig_username': str(ws.cell(row, 3).value or ''),
                'is_active': self._parse_bool(ws.cell(row, 4).value),
                'max_reels_per_day': int(ws.cell(row, 5).value or 10),
                'min_interval_minutes': int(ws.cell(row, 6).value or 30),
                'proxy': str(ws.cell(row, 7).value or ''),
                'ig_user_id': str(ws.cell(row, 8).value or ''),
                'access_token': str(ws.cell(row, 9).value or '')
            }

            accounts.append(account)

        wb.close()
        return accounts

    def load_posts(self) -> List[Dict[str, Any]]:
        """
        投稿スケジュールを読み込み

        Expected columns:
        A: post_id
        B: account_key
        C: video_path
        D: caption
        E: hashtags
        F: scheduled_date
        G: scheduled_time
        H: status
        I: posted_at
        J: ig_media_code
        K: last_error

        Returns:
            投稿情報のリスト
        """
        if not self.posts_path:
            return []

        wb = self._load_workbook_safe(self.posts_path)
        if not wb:
            return []

        ws = wb.active
        posts = []

        for row in range(2, ws.max_row + 1):
            # 空行チェック
            if not ws.cell(row, 1).value:
                continue

            scheduled_dt = self._parse_datetime(
                ws.cell(row, 6).value,
                ws.cell(row, 7).value
            )

            post = {
                'post_id': str(ws.cell(row, 1).value or ''),
                'account_key': str(ws.cell(row, 2).value or ''),
                'video_path': str(ws.cell(row, 3).value or ''),
                'caption': str(ws.cell(row, 4).value or ''),
                'hashtags': str(ws.cell(row, 5).value or ''),
                'scheduled_date': ws.cell(row, 6).value,
                'scheduled_time': ws.cell(row, 7).value,
                'scheduled_datetime': scheduled_dt,
                'status': str(ws.cell(row, 8).value or 'PENDING'),
                'posted_at': ws.cell(row, 9).value,
                'ig_media_code': str(ws.cell(row, 10).value or ''),
                'last_error': str(ws.cell(row, 11).value or ''),
                '_row': row  # 行番号を保持（更新用）
            }

            posts.append(post)

        wb.close()
        return posts

    def load_stories(self) -> List[Dict[str, Any]]:
        """
        ストーリースケジュールを読み込み

        Expected columns:
        A: story_id
        B: account_key
        C: media_path
        D: media_type (image/video)
        E: link_url
        F: link_title
        G: scheduled_date
        H: scheduled_time
        I: status
        J: posted_at
        K: ig_media_pk
        L: last_error
        M: link_x (リンクステッカーX座標 0.0-1.0)
        N: link_y (リンクステッカーY座標 0.0-1.0)
        O: link_width (リンクステッカー幅 0.0-1.0)
        P: link_height (リンクステッカー高さ 0.0-1.0)
        Q: link_rotation (リンクステッカー回転角度)

        Returns:
            ストーリー情報のリスト
        """
        if not self.stories_path:
            return []

        wb = self._load_workbook_safe(self.stories_path)
        if not wb:
            return []

        ws = wb.active
        stories = []

        for row in range(2, ws.max_row + 1):
            # 空行チェック
            if not ws.cell(row, 1).value:
                continue

            scheduled_dt = self._parse_datetime(
                ws.cell(row, 7).value,
                ws.cell(row, 8).value
            )

            # リンクステッカー座標を取得（空の場合はNone）
            link_x_val = ws.cell(row, 13).value
            link_y_val = ws.cell(row, 14).value
            link_width_val = ws.cell(row, 15).value
            link_height_val = ws.cell(row, 16).value
            link_rotation_val = ws.cell(row, 17).value

            story = {
                'story_id': str(ws.cell(row, 1).value or ''),
                'account_key': str(ws.cell(row, 2).value or ''),
                'media_path': str(ws.cell(row, 3).value or ''),
                'media_type': str(ws.cell(row, 4).value or 'image'),
                'link_url': str(ws.cell(row, 5).value or ''),
                'link_title': str(ws.cell(row, 6).value or ''),
                'scheduled_date': ws.cell(row, 7).value,
                'scheduled_time': ws.cell(row, 8).value,
                'scheduled_datetime': scheduled_dt,
                'status': str(ws.cell(row, 9).value or 'PENDING'),
                'posted_at': ws.cell(row, 10).value,
                'ig_media_pk': str(ws.cell(row, 11).value or ''),
                'last_error': str(ws.cell(row, 12).value or ''),
                'link_x': float(link_x_val) if link_x_val is not None else None,
                'link_y': float(link_y_val) if link_y_val is not None else None,
                'link_width': float(link_width_val) if link_width_val is not None else None,
                'link_height': float(link_height_val) if link_height_val is not None else None,
                'link_rotation': float(link_rotation_val) if link_rotation_val is not None else None,
                '_row': row
            }

            stories.append(story)

        wb.close()
        return stories

    def update_post_status(
        self,
        post_id: str,
        status: str,
        posted_at: Optional[datetime] = None,
        ig_media_code: str = "",
        error_message: str = "",
        worksheet_name: Optional[str] = None  # Excelでは未使用
    ) -> bool:
        """投稿ステータスを更新"""
        if not self.posts_path:
            return False

        wb = self._load_workbook_safe(self.posts_path)
        if not wb:
            return False

        ws = wb.active

        # post_idで行を検索
        for row in range(2, ws.max_row + 1):
            if str(ws.cell(row, 1).value) == post_id:
                ws.cell(row, 8).value = status  # status
                if posted_at:
                    ws.cell(row, 9).value = posted_at.strftime("%Y-%m-%d %H:%M:%S")
                if ig_media_code:
                    ws.cell(row, 10).value = ig_media_code
                ws.cell(row, 11).value = error_message  # last_error

                success = self._save_workbook_safe(wb, self.posts_path)
                wb.close()
                return success

        wb.close()
        return False

    def update_story_status(
        self,
        story_id: str,
        status: str,
        posted_at: Optional[datetime] = None,
        ig_media_pk: str = "",
        error_message: str = "",
        row_number: int = None,
        worksheet_name: Optional[str] = None  # Excelでは未使用
    ) -> bool:
        """ストーリーステータスを更新"""
        if not self.stories_path:
            return False

        wb = self._load_workbook_safe(self.stories_path)
        if not wb:
            return False

        ws = wb.active

        # 行番号が指定されている場合はその行を更新
        if row_number:
            ws.cell(row_number, 9).value = status
            if posted_at:
                ws.cell(row_number, 10).value = posted_at.strftime("%Y-%m-%d %H:%M:%S")
            if ig_media_pk:
                ws.cell(row_number, 11).value = ig_media_pk
            ws.cell(row_number, 12).value = error_message

            success = self._save_workbook_safe(wb, self.stories_path)
            wb.close()
            return success

        # story_idで行を検索（空でない場合のみ）
        if story_id:
            for row in range(2, ws.max_row + 1):
                if str(ws.cell(row, 1).value or '') == story_id:
                    ws.cell(row, 9).value = status
                    if posted_at:
                        ws.cell(row, 10).value = posted_at.strftime("%Y-%m-%d %H:%M:%S")
                    if ig_media_pk:
                        ws.cell(row, 11).value = ig_media_pk
                    ws.cell(row, 12).value = error_message

                    success = self._save_workbook_safe(wb, self.stories_path)
                    wb.close()
                    return success

        wb.close()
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

    def create_accounts_template(self, file_path: str) -> bool:
        """アカウントテンプレートを作成"""
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Accounts"

            headers = [
                'No', 'account_key', 'ig_username', 'is_active',
                'max_reels_per_day', 'min_interval_minutes', 'proxy',
                'ig_user_id', 'access_token'
            ]

            for col, header in enumerate(headers, 1):
                ws.cell(1, col).value = header

            # サンプルデータ
            ws.cell(2, 1).value = 1
            ws.cell(2, 2).value = "main_account"
            ws.cell(2, 3).value = "your_username"
            ws.cell(2, 4).value = "TRUE"
            ws.cell(2, 5).value = 10
            ws.cell(2, 6).value = 30

            wb.save(file_path)
            wb.close()
            return True

        except Exception as e:
            print(f"テンプレート作成エラー: {e}")
            return False

    def create_posts_template(self, file_path: str) -> bool:
        """投稿テンプレートを作成"""
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Posts"

            headers = [
                'post_id', 'account_key', 'video_path', 'caption',
                'hashtags', 'scheduled_date', 'scheduled_time',
                'status', 'posted_at', 'ig_media_code', 'last_error'
            ]

            for col, header in enumerate(headers, 1):
                ws.cell(1, col).value = header

            # サンプルデータ
            ws.cell(2, 1).value = "POST001"
            ws.cell(2, 2).value = "main_account"
            ws.cell(2, 3).value = "C:/videos/reel1.mp4"
            ws.cell(2, 4).value = "Check out this video!"
            ws.cell(2, 5).value = "#reels #instagram"
            ws.cell(2, 6).value = datetime.now().strftime("%Y-%m-%d")
            ws.cell(2, 7).value = "12:00"
            ws.cell(2, 8).value = "PENDING"

            wb.save(file_path)
            wb.close()
            return True

        except Exception as e:
            print(f"テンプレート作成エラー: {e}")
            return False

    def create_stories_template(self, file_path: str) -> bool:
        """ストーリーテンプレートを作成"""
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Stories"

            headers = [
                'story_id', 'account_key', 'media_path', 'media_type',
                'link_url', 'link_title', 'scheduled_date', 'scheduled_time',
                'status', 'posted_at', 'ig_media_pk', 'last_error',
                'link_x', 'link_y', 'link_width', 'link_height', 'link_rotation'
            ]

            for col, header in enumerate(headers, 1):
                ws.cell(1, col).value = header

            # サンプルデータ
            ws.cell(2, 1).value = "STORY001"
            ws.cell(2, 2).value = "main_account"
            ws.cell(2, 3).value = "C:/images/story1.jpg"
            ws.cell(2, 4).value = "image"
            ws.cell(2, 5).value = "https://example.com"
            ws.cell(2, 6).value = "Check this link!"
            ws.cell(2, 7).value = datetime.now().strftime("%Y-%m-%d")
            ws.cell(2, 8).value = "15:00"
            ws.cell(2, 9).value = "PENDING"
            # リンクステッカー座標（任意、デフォルトは中央付近）
            ws.cell(2, 13).value = 0.5  # link_x: 中央
            ws.cell(2, 14).value = 0.8  # link_y: 下部（画像高さの80%位置）
            ws.cell(2, 15).value = 0.5  # link_width
            ws.cell(2, 16).value = 0.1  # link_height
            ws.cell(2, 17).value = 0.0  # link_rotation

            wb.save(file_path)
            wb.close()
            return True

        except Exception as e:
            print(f"テンプレート作成エラー: {e}")
            return False
