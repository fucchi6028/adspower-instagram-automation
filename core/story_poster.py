"""
ストーリー投稿モジュール
Instagramストーリー（画像/動画 + リンク）の自動投稿を担当
"""

import time
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Callable, Any
from dataclasses import dataclass
from datetime import datetime, timedelta
from collections import defaultdict

from instagrapi import Client
from instagrapi.types import StoryLink, StoryMention, StoryHashtag, StoryLocation
from instagrapi.exceptions import (
    LoginRequired,
    ChallengeRequired,
    PleaseWaitFewMinutes
)

from .account_manager import AccountManager, get_account_manager, AccountInfo


@dataclass
class StoryInfo:
    """ストーリー投稿情報"""
    story_id: str
    account_key: str
    media_path: str  # 画像または動画のパス
    media_type: str = "image"  # "image" or "video"
    link_url: str = ""  # リンクステッカーのURL
    link_title: str = ""  # リンクステッカーのタイトル（オプション）
    mentions: List[str] = None  # メンション対象ユーザー名リスト
    hashtags: List[str] = None  # ハッシュタグリスト
    scheduled_datetime: Optional[datetime] = None
    status: str = "PENDING"  # PENDING, PROCESSING, POSTED, ERROR, SKIPPED
    posted_at: Optional[datetime] = None
    ig_media_pk: str = ""
    last_error: str = ""

    def __post_init__(self):
        if self.mentions is None:
            self.mentions = []
        if self.hashtags is None:
            self.hashtags = []


@dataclass
class StoryResult:
    """ストーリー投稿結果"""
    success: bool
    message: str
    media_pk: str = ""
    posted_at: Optional[datetime] = None


class StoryPoster:
    """Instagramストーリー投稿クラス"""

    # サポートする画像形式
    SUPPORTED_IMAGE_FORMATS = {'.jpg', '.jpeg', '.png'}

    # サポートする動画形式
    SUPPORTED_VIDEO_FORMATS = {'.mp4', '.mov'}

    # 推奨アスペクト比 (9:16)
    RECOMMENDED_ASPECT_RATIO = 9 / 16

    # 推奨解像度
    RECOMMENDED_RESOLUTION = (1080, 1920)

    def __init__(self, account_manager: Optional[AccountManager] = None):
        self.account_manager = account_manager or get_account_manager()

        # ストーリー投稿履歴（レート制限用）
        self.story_history: Dict[str, List[datetime]] = defaultdict(list)

        # 処理中のストーリーIDセット
        self.processing_stories: set = set()

    def _detect_media_type(self, media_path: str) -> str:
        """
        メディアタイプを自動検出

        Args:
            media_path: メディアファイルパス

        Returns:
            "image" or "video"
        """
        path = Path(media_path)
        suffix = path.suffix.lower()

        if suffix in self.SUPPORTED_IMAGE_FORMATS:
            return "image"
        elif suffix in self.SUPPORTED_VIDEO_FORMATS:
            return "video"
        else:
            # デフォルトは画像として扱う
            return "image"

    def _build_story_links(self, story_info: StoryInfo) -> List[StoryLink]:
        """
        ストーリーリンクステッカーを構築

        Args:
            story_info: ストーリー情報

        Returns:
            StoryLinkのリスト
        """
        links = []

        if story_info.link_url:
            link = StoryLink(webUri=story_info.link_url)
            links.append(link)

        return links

    def _build_story_mentions(
        self,
        client: Client,
        usernames: List[str]
    ) -> List[StoryMention]:
        """
        ストーリーメンションを構築

        Args:
            client: Instagramクライアント
            usernames: メンション対象ユーザー名リスト

        Returns:
            StoryMentionのリスト
        """
        mentions = []

        for username in usernames:
            try:
                # ユーザー情報を取得
                user = client.user_info_by_username(username)
                mention = StoryMention(
                    user=user,
                    x=0.5,  # 中央
                    y=0.5,
                    width=0.3,
                    height=0.1
                )
                mentions.append(mention)
            except Exception as e:
                print(f"メンションユーザー取得エラー ({username}): {e}")

        return mentions

    def _build_story_hashtags(self, hashtags: List[str]) -> List[StoryHashtag]:
        """
        ストーリーハッシュタグを構築

        Args:
            hashtags: ハッシュタグリスト

        Returns:
            StoryHashtagのリスト
        """
        story_hashtags = []

        for tag in hashtags:
            # #を除去
            clean_tag = tag.lstrip('#')
            hashtag = StoryHashtag(
                hashtag=clean_tag,
                x=0.5,
                y=0.7,
                width=0.3,
                height=0.1
            )
            story_hashtags.append(hashtag)

        return story_hashtags

    def can_post_story(
        self,
        account_key: str,
        account_info: AccountInfo,
        max_stories_per_day: int = 20,
        min_interval_minutes: int = 10
    ) -> Tuple[bool, str]:
        """
        ストーリー投稿可能かチェック

        Args:
            account_key: アカウントキー
            account_info: アカウント情報
            max_stories_per_day: 日次ストーリー上限
            min_interval_minutes: 最小投稿間隔（分）

        Returns:
            (can_post, reason)
        """
        # アクティブチェック
        if not account_info.is_active:
            return False, "アカウントが無効です"

        now = datetime.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        # 履歴のクリーンアップ（24時間以上前のデータを削除）
        cutoff = now - timedelta(hours=24)
        self.story_history[account_key] = [
            dt for dt in self.story_history[account_key]
            if dt > cutoff
        ]

        history = self.story_history[account_key]

        # 日次制限チェック
        today_stories = [dt for dt in history if dt >= today_start]
        if len(today_stories) >= max_stories_per_day:
            return False, f"日次ストーリー制限に達しました ({max_stories_per_day}件/日)"

        # 最小間隔チェック
        if history:
            last_story = max(history)
            minutes_since_last = (now - last_story).total_seconds() / 60

            if minutes_since_last < min_interval_minutes:
                wait_time = min_interval_minutes - minutes_since_last
                return False, f"ストーリー投稿間隔制限: あと{wait_time:.1f}分待ってください"

        return True, "投稿可能"

    def post_story(
        self,
        story_info: StoryInfo,
        account_info: AccountInfo,
        callback: Optional[Callable[[str], None]] = None
    ) -> StoryResult:
        """
        ストーリーを投稿

        Args:
            story_info: ストーリー情報
            account_info: アカウント情報
            callback: 進捗コールバック

        Returns:
            StoryResult
        """
        def log(msg: str):
            if callback:
                callback(msg)

        username = account_info.username
        log(f"ストーリー投稿開始: {story_info.story_id} -> @{username}")

        # ログイン確認
        success, msg, client = self.account_manager.ensure_logged_in(
            username=username,
            proxy=account_info.proxy,
            callback=callback
        )

        if not success or not client:
            return StoryResult(
                success=False,
                message=f"ログイン失敗: {msg}"
            )

        # メディアファイル確認
        media_path = Path(story_info.media_path)

        # URLの場合はダウンロード処理（別途実装）
        if story_info.media_path.startswith("http"):
            log("URLからのメディア取得は未実装です")
            return StoryResult(
                success=False,
                message="URLからのメディア取得は未実装です"
            )

        if not media_path.exists():
            return StoryResult(
                success=False,
                message=f"メディアファイルが見つかりません: {media_path}"
            )

        # メディアタイプ自動検出
        media_type = story_info.media_type or self._detect_media_type(str(media_path))

        # リンクステッカー構築
        links = self._build_story_links(story_info)

        # メンション構築（オプション）
        mentions = []
        if story_info.mentions:
            log("メンションユーザー情報を取得中...")
            mentions = self._build_story_mentions(client, story_info.mentions)

        # ハッシュタグ構築（オプション）
        hashtags = []
        if story_info.hashtags:
            hashtags = self._build_story_hashtags(story_info.hashtags)

        try:
            log(f"ストーリーをアップロード中... (タイプ: {media_type})")

            if media_type == "video":
                # 動画ストーリー
                media = client.video_upload_to_story(
                    path=str(media_path),
                    links=links if links else None,
                    mentions=mentions if mentions else None,
                    hashtags=hashtags if hashtags else None
                )
            else:
                # 画像ストーリー
                media = client.photo_upload_to_story(
                    path=str(media_path),
                    links=links if links else None,
                    mentions=mentions if mentions else None,
                    hashtags=hashtags if hashtags else None
                )

            # 成功処理
            media_pk = str(media.pk) if hasattr(media, 'pk') else ""

            # 投稿履歴に追加
            posted_at = datetime.now()
            self.story_history[account_info.account_key].append(posted_at)

            log(f"ストーリー投稿成功: {media_pk}")

            return StoryResult(
                success=True,
                message="ストーリー投稿成功",
                media_pk=media_pk,
                posted_at=posted_at
            )

        except LoginRequired as e:
            log("セッション期限切れ、再ログインを試行...")
            self.account_manager.logout(username)
            return StoryResult(
                success=False,
                message="セッション期限切れ。再ログインが必要です。"
            )

        except ChallengeRequired as e:
            return StoryResult(
                success=False,
                message="Instagram認証チャレンジが必要です"
            )

        except PleaseWaitFewMinutes as e:
            return StoryResult(
                success=False,
                message="レート制限: しばらく待ってから再試行してください"
            )

        except Exception as e:
            return StoryResult(
                success=False,
                message=f"ストーリー投稿エラー: {str(e)}"
            )

    def post_story_with_link(
        self,
        account_info: AccountInfo,
        media_path: str,
        link_url: str,
        link_title: str = "",
        callback: Optional[Callable[[str], None]] = None
    ) -> StoryResult:
        """
        リンク付きストーリーを簡単に投稿するヘルパーメソッド

        Args:
            account_info: アカウント情報
            media_path: メディアファイルパス
            link_url: リンクURL
            link_title: リンクタイトル（オプション）
            callback: 進捗コールバック

        Returns:
            StoryResult
        """
        story_info = StoryInfo(
            story_id=f"quick_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            account_key=account_info.account_key,
            media_path=media_path,
            media_type=self._detect_media_type(media_path),
            link_url=link_url,
            link_title=link_title,
            scheduled_datetime=datetime.now()
        )

        return self.post_story(story_info, account_info, callback)

    def process_pending_stories(
        self,
        stories: List[StoryInfo],
        accounts: Dict[str, AccountInfo],
        callback: Optional[Callable[[str], None]] = None
    ) -> Tuple[int, int, int]:
        """
        保留中のストーリーを処理

        Args:
            stories: ストーリー情報リスト
            accounts: アカウント情報辞書
            callback: コールバック関数

        Returns:
            (processed, success_count, failed_count)
        """
        def log(msg: str):
            if callback:
                callback(msg)

        now = datetime.now()
        processed = 0
        success_count = 0
        failed_count = 0

        # スケジュール時刻が過ぎた保留中のストーリーをフィルタ
        pending_stories = [
            s for s in stories
            if s.status == "PENDING"
            and s.scheduled_datetime
            and s.scheduled_datetime <= now
            and s.story_id not in self.processing_stories
        ]

        log(f"ストーリー処理対象: {len(pending_stories)}件")

        for story in pending_stories:
            # 重複防止
            if story.story_id in self.processing_stories:
                continue

            self.processing_stories.add(story.story_id)

            try:
                # アカウント情報取得
                account = accounts.get(story.account_key)
                if not account:
                    log(f"アカウントが見つかりません: {story.account_key}")
                    story.status = "ERROR"
                    story.last_error = "アカウントが見つかりません"
                    failed_count += 1
                    continue

                # 投稿可能チェック
                can_post, reason = self.can_post_story(story.account_key, account)
                if not can_post:
                    log(f"スキップ [{story.story_id}]: {reason}")
                    continue

                # ステータス更新
                story.status = "PROCESSING"

                # ストーリー投稿実行
                result = self.post_story(story, account, callback)

                processed += 1

                if result.success:
                    story.status = "POSTED"
                    story.posted_at = result.posted_at
                    story.ig_media_pk = result.media_pk
                    story.last_error = ""
                    success_count += 1
                    log(f"成功: {story.story_id}")
                else:
                    story.status = "ERROR"
                    story.last_error = result.message
                    failed_count += 1
                    log(f"失敗: {story.story_id} - {result.message}")

                # 次のストーリーまで少し待機
                if processed < len(pending_stories):
                    wait_time = random.uniform(5, 10)
                    log(f"{wait_time:.1f}秒待機中...")
                    time.sleep(wait_time)

            finally:
                self.processing_stories.discard(story.story_id)

        log(f"ストーリー処理完了: 成功={success_count}, 失敗={failed_count}")
        return processed, success_count, failed_count

    def get_story_history(self, account_key: str) -> List[datetime]:
        """アカウントのストーリー投稿履歴を取得"""
        return self.story_history.get(account_key, []).copy()

    def clear_story_history(self, account_key: Optional[str] = None) -> None:
        """ストーリー投稿履歴をクリア"""
        if account_key:
            self.story_history[account_key] = []
        else:
            self.story_history.clear()


# シングルトンインスタンス
_story_poster: Optional[StoryPoster] = None


def get_story_poster() -> StoryPoster:
    """StoryPosterのシングルトンインスタンスを取得"""
    global _story_poster
    if _story_poster is None:
        _story_poster = StoryPoster()
    return _story_poster
