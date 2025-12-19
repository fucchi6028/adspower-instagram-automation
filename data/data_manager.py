"""
データマネージャーモジュール
Excel/Google Sheetsを統合的に管理
"""

from datetime import datetime
from typing import Dict, List, Optional, Any, Protocol

from .excel_handler import ExcelHandler
from .sheets_handler import GoogleSheetsHandler


class DataSourceProtocol(Protocol):
    """データソースのプロトコル（インターフェース）"""

    def load_accounts(self) -> List[Dict[str, Any]]: ...
    def load_posts(self) -> List[Dict[str, Any]]: ...
    def load_stories(self) -> List[Dict[str, Any]]: ...
    def update_post_status(
        self, post_id: str, status: str,
        posted_at: Optional[datetime], ig_media_code: str, error_message: str
    ) -> bool: ...
    def update_story_status(
        self, story_id: str, status: str,
        posted_at: Optional[datetime], ig_media_pk: str, error_message: str
    ) -> bool: ...
    def get_pending_posts(self, current_time: Optional[datetime], today_only: bool = True) -> List[Dict[str, Any]]: ...
    def get_pending_stories(self, current_time: Optional[datetime], today_only: bool = True) -> List[Dict[str, Any]]: ...


class DataManager:
    """
    統合データマネージャー

    Excel/Google Sheetsを透過的に扱うためのファサード
    """

    def __init__(
        self,
        use_google_sheets: bool = False,
        # Excel設定
        accounts_excel_path: str = "",
        posts_excel_path: str = "",
        stories_excel_path: str = "",
        # Google Sheets設定
        google_credentials_path: str = "",
        accounts_spreadsheet_url: str = "",
        posts_spreadsheet_url: str = "",
        stories_spreadsheet_url: str = ""
    ):
        self.use_google_sheets = use_google_sheets

        if use_google_sheets:
            self.handler = GoogleSheetsHandler(
                credentials_path=google_credentials_path,
                accounts_url=accounts_spreadsheet_url,
                posts_url=posts_spreadsheet_url,
                stories_url=stories_spreadsheet_url
            )
        else:
            self.handler = ExcelHandler(
                accounts_path=accounts_excel_path,
                posts_path=posts_excel_path,
                stories_path=stories_excel_path
            )

        # キャッシュ
        self._accounts_cache: Optional[List[Dict[str, Any]]] = None
        self._posts_cache: Optional[List[Dict[str, Any]]] = None
        self._stories_cache: Optional[List[Dict[str, Any]]] = None
        self._cache_time: Optional[datetime] = None
        self._cache_ttl_seconds: int = 60  # キャッシュ有効時間

    def _is_cache_valid(self) -> bool:
        """キャッシュが有効かチェック"""
        if self._cache_time is None:
            return False
        elapsed = (datetime.now() - self._cache_time).total_seconds()
        return elapsed < self._cache_ttl_seconds

    def clear_cache(self) -> None:
        """キャッシュをクリア"""
        self._accounts_cache = None
        self._posts_cache = None
        self._stories_cache = None
        self._cache_time = None

    def load_accounts(self, use_cache: bool = True) -> List[Dict[str, Any]]:
        """アカウント一覧を読み込み"""
        if use_cache and self._is_cache_valid() and self._accounts_cache is not None:
            return self._accounts_cache

        self._accounts_cache = self.handler.load_accounts()
        self._cache_time = datetime.now()
        return self._accounts_cache

    def load_posts(self, use_cache: bool = True, worksheet_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """投稿スケジュールを読み込み"""
        # ワークシート指定がある場合はキャッシュを使わない（シート別のデータのため）
        if worksheet_name:
            # Google Sheetsハンドラーの場合のみworksheet_nameを渡す
            if hasattr(self.handler, 'load_posts') and 'worksheet_name' in self.handler.load_posts.__code__.co_varnames:
                return self.handler.load_posts(worksheet_name)
            else:
                # Excelハンドラーなどはワークシート指定に対応していない
                posts = self.handler.load_posts()
                # 手動でフィルタリング
                return [p for p in posts if p.get('_worksheet') == worksheet_name]

        if use_cache and self._is_cache_valid() and self._posts_cache is not None:
            return self._posts_cache

        self._posts_cache = self.handler.load_posts()
        self._cache_time = datetime.now()
        return self._posts_cache

    def load_stories(self, use_cache: bool = True) -> List[Dict[str, Any]]:
        """ストーリースケジュールを読み込み"""
        if use_cache and self._is_cache_valid() and self._stories_cache is not None:
            return self._stories_cache

        self._stories_cache = self.handler.load_stories()
        self._cache_time = datetime.now()
        return self._stories_cache

    def get_account_by_key(self, account_key: str) -> Optional[Dict[str, Any]]:
        """アカウントキーでアカウント情報を取得"""
        accounts = self.load_accounts()
        for account in accounts:
            if account['account_key'] == account_key:
                return account
        return None

    def get_active_accounts(self) -> List[Dict[str, Any]]:
        """アクティブなアカウント一覧を取得"""
        accounts = self.load_accounts()
        return [a for a in accounts if a.get('is_active', False)]

    def get_pending_posts(
        self,
        current_time: Optional[datetime] = None,
        today_only: bool = True
    ) -> List[Dict[str, Any]]:
        """
        保留中の投稿を取得

        Args:
            current_time: 現在時刻
            today_only: 当日分のみ取得（デフォルト: True）
        """
        return self.handler.get_pending_posts(current_time, today_only)

    def get_pending_stories(
        self,
        current_time: Optional[datetime] = None,
        today_only: bool = True
    ) -> List[Dict[str, Any]]:
        """
        保留中のストーリーを取得

        Args:
            current_time: 現在時刻
            today_only: 当日分のみ取得（デフォルト: True）
        """
        return self.handler.get_pending_stories(current_time, today_only)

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
        result = self.handler.update_post_status(
            post_id, status, posted_at, ig_media_code, error_message,
            worksheet_name=worksheet_name
        )
        if result:
            self.clear_cache()  # キャッシュをクリア
        return result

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
        """ストーリーステータスを更新"""
        result = self.handler.update_story_status(
            story_id, status, posted_at, ig_media_pk, error_message,
            row_number=row_number, worksheet_name=worksheet_name
        )
        if result:
            self.clear_cache()
        return result

    def get_posts_by_status(self, status: str) -> List[Dict[str, Any]]:
        """ステータス別投稿一覧を取得"""
        posts = self.load_posts()
        return [p for p in posts if p.get('status') == status]

    def get_stories_by_status(self, status: str) -> List[Dict[str, Any]]:
        """ステータス別ストーリー一覧を取得"""
        stories = self.load_stories()
        return [s for s in stories if s.get('status') == status]

    def get_posts_by_account(self, account_key: str) -> List[Dict[str, Any]]:
        """アカウント別投稿一覧を取得"""
        posts = self.load_posts()
        return [p for p in posts if p.get('account_key') == account_key]

    def get_stories_by_account(self, account_key: str) -> List[Dict[str, Any]]:
        """アカウント別ストーリー一覧を取得"""
        stories = self.load_stories()
        return [s for s in stories if s.get('account_key') == account_key]

    def get_today_schedule(self) -> Dict[str, List[Dict[str, Any]]]:
        """今日のスケジュールを取得"""
        today = datetime.now().date()

        posts = self.load_posts()
        stories = self.load_stories()

        today_posts = [
            p for p in posts
            if p.get('scheduled_datetime')
            and p['scheduled_datetime'].date() == today
        ]

        today_stories = [
            s for s in stories
            if s.get('scheduled_datetime')
            and s['scheduled_datetime'].date() == today
        ]

        return {
            'posts': today_posts,
            'stories': today_stories
        }

    def get_statistics(self) -> Dict[str, Any]:
        """統計情報を取得"""
        accounts = self.load_accounts()
        posts = self.load_posts()
        stories = self.load_stories()

        return {
            'total_accounts': len(accounts),
            'active_accounts': len([a for a in accounts if a.get('is_active')]),
            'total_posts': len(posts),
            'pending_posts': len([p for p in posts if p.get('status') == 'PENDING']),
            'posted_posts': len([p for p in posts if p.get('status') == 'POSTED']),
            'error_posts': len([p for p in posts if p.get('status') == 'ERROR']),
            'total_stories': len(stories),
            'pending_stories': len([s for s in stories if s.get('status') == 'PENDING']),
            'posted_stories': len([s for s in stories if s.get('status') == 'POSTED']),
            'error_stories': len([s for s in stories if s.get('status') == 'ERROR'])
        }


# シングルトンインスタンス
_data_manager: Optional[DataManager] = None


def get_data_manager(**kwargs) -> DataManager:
    """DataManagerのシングルトンインスタンスを取得"""
    global _data_manager
    if _data_manager is None:
        _data_manager = DataManager(**kwargs)
    return _data_manager


def reset_data_manager() -> None:
    """DataManagerをリセット（設定変更時用）"""
    global _data_manager
    _data_manager = None
