"""
設定管理モジュール
アプリケーション設定の読み込み・保存を担当
"""

import yaml
import json
from pathlib import Path
from typing import Any, Optional
from dataclasses import dataclass, field, asdict
from datetime import datetime


@dataclass
class InstagramAPIConfig:
    """Instagram API設定"""
    # 公式API (Graph API) 設定
    use_official_api: bool = True
    app_id: str = ""
    app_secret: str = ""
    access_token: str = ""

    # instagrapi設定
    delay_range: list = field(default_factory=lambda: [3, 8])
    device_settings: dict = field(default_factory=dict)


@dataclass
class SchedulerConfig:
    """APScheduler設定"""
    # 投稿チェック
    post_check_enabled: bool = True
    post_check_interval_minutes: int = 30

    # 解析データ収集
    analytics_enabled: bool = True
    analytics_interval_hours: int = 24
    analytics_time: str = "00:00"  # 毎日の実行時刻

    # ストーリーチェック
    story_check_enabled: bool = True
    story_check_interval_minutes: int = 60


@dataclass
class DataSourceConfig:
    """データソース設定"""
    # Excel設定
    use_excel: bool = True
    accounts_excel_path: str = ""
    posts_excel_path: str = ""
    stories_excel_path: str = ""

    # Google Sheets設定
    use_google_sheets: bool = False
    google_credentials_path: str = "credentials/google_credentials.json"
    accounts_spreadsheet_url: str = ""
    posts_spreadsheet_url: str = ""
    stories_spreadsheet_url: str = ""

    # コメント機能用スプレッドシート
    personas_spreadsheet_url: str = ""  # 人物像シート
    comments_spreadsheet_url: str = ""  # コメントログシート

    # SQLite設定（解析データ用）
    database_path: str = "database/analytics.db"


@dataclass
class CommentConfig:
    """コメント返信設定"""
    enabled: bool = False
    check_interval_minutes: int = 30  # コメントチェック間隔
    auto_reply_enabled: bool = False  # 自動返信を有効にするか
    reply_delay_min_minutes: int = 5  # 返信までの最小待機時間
    reply_delay_max_minutes: int = 15  # 返信までの最大待機時間
    grok_api_key: str = ""  # Grok APIキー
    grok_model: str = "grok-4-fast"  # 使用モデル（grok-4-fast, grok-3-latest, grok-2-latest, grok-beta）


@dataclass
class UIConfig:
    """UI設定"""
    theme: str = "light"
    language: str = "ja"
    items_per_page: int = 20
    auto_refresh_interval: int = 60  # 秒


@dataclass
class AppConfig:
    """アプリケーション全体設定"""
    instagram: InstagramAPIConfig = field(default_factory=InstagramAPIConfig)
    scheduler: SchedulerConfig = field(default_factory=SchedulerConfig)
    data_source: DataSourceConfig = field(default_factory=DataSourceConfig)
    comment: CommentConfig = field(default_factory=CommentConfig)
    ui: UIConfig = field(default_factory=UIConfig)

    # メタデータ
    version: str = "2.0.0"
    last_updated: str = ""


class ConfigManager:
    """設定管理クラス"""

    def __init__(self, config_dir: str = "config"):
        self.config_dir = Path(config_dir)
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config_file = self.config_dir / "settings.yaml"
        self.account_settings_file = self.config_dir / "account_settings.json"
        self.config: AppConfig = self._load_or_create()
        self._account_settings: dict = self._load_account_settings()

    def _load_or_create(self) -> AppConfig:
        """設定ファイルを読み込むか、なければ作成"""
        if self.config_file.exists():
            return self._load_config()
        else:
            config = AppConfig()
            self._save_config(config)
            return config

    def _load_config(self) -> AppConfig:
        """YAMLファイルから設定を読み込み"""
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}

            # 各セクションを復元
            instagram = InstagramAPIConfig(**data.get('instagram', {}))
            scheduler = SchedulerConfig(**data.get('scheduler', {}))
            data_source = DataSourceConfig(**data.get('data_source', {}))
            comment = CommentConfig(**data.get('comment', {}))
            ui = UIConfig(**data.get('ui', {}))

            return AppConfig(
                instagram=instagram,
                scheduler=scheduler,
                data_source=data_source,
                comment=comment,
                ui=ui,
                version=data.get('version', '2.0.0'),
                last_updated=data.get('last_updated', '')
            )
        except Exception as e:
            print(f"設定ファイル読み込みエラー: {e}")
            return AppConfig()

    def _save_config(self, config: AppConfig) -> bool:
        """設定をYAMLファイルに保存"""
        try:
            config.last_updated = datetime.now().isoformat()
            data = {
                'instagram': asdict(config.instagram),
                'scheduler': asdict(config.scheduler),
                'data_source': asdict(config.data_source),
                'comment': asdict(config.comment),
                'ui': asdict(config.ui),
                'version': config.version,
                'last_updated': config.last_updated
            }

            with open(self.config_file, 'w', encoding='utf-8') as f:
                yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
            return True
        except Exception as e:
            print(f"設定ファイル保存エラー: {e}")
            return False

    def save(self) -> bool:
        """現在の設定を保存"""
        return self._save_config(self.config)

    def reload(self) -> AppConfig:
        """設定を再読み込み"""
        self.config = self._load_or_create()
        return self.config

    def get(self, key: str, default: Any = None) -> Any:
        """ドット記法で設定値を取得

        例: config.get('scheduler.post_check_interval_minutes')
        """
        keys = key.split('.')
        value = self.config

        for k in keys:
            if hasattr(value, k):
                value = getattr(value, k)
            elif isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default

        return value

    def set(self, key: str, value: Any) -> bool:
        """ドット記法で設定値を更新

        例: config.set('scheduler.post_check_interval_minutes', 60)
        """
        keys = key.split('.')
        obj = self.config

        for k in keys[:-1]:
            if hasattr(obj, k):
                obj = getattr(obj, k)
            else:
                return False

        if hasattr(obj, keys[-1]):
            setattr(obj, keys[-1], value)
            return self.save()

        return False

    def update_instagram_config(self, **kwargs) -> bool:
        """Instagram設定を更新"""
        for key, value in kwargs.items():
            if hasattr(self.config.instagram, key):
                setattr(self.config.instagram, key, value)
        return self.save()

    def update_scheduler_config(self, **kwargs) -> bool:
        """スケジューラー設定を更新"""
        for key, value in kwargs.items():
            if hasattr(self.config.scheduler, key):
                setattr(self.config.scheduler, key, value)
        return self.save()

    def update_data_source_config(self, **kwargs) -> bool:
        """データソース設定を更新"""
        for key, value in kwargs.items():
            if hasattr(self.config.data_source, key):
                setattr(self.config.data_source, key, value)
        return self.save()

    def to_dict(self) -> dict:
        """設定を辞書形式で取得"""
        return {
            'instagram': asdict(self.config.instagram),
            'scheduler': asdict(self.config.scheduler),
            'data_source': asdict(self.config.data_source),
            'comment': asdict(self.config.comment),
            'ui': asdict(self.config.ui),
            'version': self.config.version,
            'last_updated': self.config.last_updated
        }

    def update_comment_config(self, **kwargs) -> bool:
        """コメント設定を更新"""
        for key, value in kwargs.items():
            if hasattr(self.config.comment, key):
                setattr(self.config.comment, key, value)
        return self.save()

    # アカウント個別設定の管理
    def _load_account_settings(self) -> dict:
        """アカウント個別設定を読み込み"""
        if self.account_settings_file.exists():
            try:
                with open(self.account_settings_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"アカウント設定読み込みエラー: {e}")
        return {}

    def _save_account_settings(self) -> bool:
        """アカウント個別設定を保存"""
        try:
            with open(self.account_settings_file, 'w', encoding='utf-8') as f:
                json.dump(self._account_settings, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"アカウント設定保存エラー: {e}")
            return False

    def get_account_worksheet(self, account_key: str) -> str:
        """アカウントのワークシート設定を取得"""
        account_data = self._account_settings.get(account_key, {})
        return account_data.get('worksheet_name', '')

    def set_account_worksheet(self, account_key: str, worksheet_name: str) -> bool:
        """アカウントのワークシート設定を保存"""
        if account_key not in self._account_settings:
            self._account_settings[account_key] = {}
        self._account_settings[account_key]['worksheet_name'] = worksheet_name
        return self._save_account_settings()

    def get_account_setting(self, account_key: str, key: str, default: Any = None) -> Any:
        """アカウントの設定値を取得"""
        account_data = self._account_settings.get(account_key, {})
        return account_data.get(key, default)

    def set_account_setting(self, account_key: str, key: str, value: Any) -> bool:
        """アカウントの設定値を保存"""
        if account_key not in self._account_settings:
            self._account_settings[account_key] = {}
        self._account_settings[account_key][key] = value
        return self._save_account_settings()

    def get_all_account_settings(self) -> dict:
        """全アカウントの設定を取得"""
        return self._account_settings.copy()


# シングルトンインスタンス
_config_manager: Optional[ConfigManager] = None


def get_config_manager(config_dir: str = "config") -> ConfigManager:
    """ConfigManagerのシングルトンインスタンスを取得"""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager(config_dir)
    return _config_manager
