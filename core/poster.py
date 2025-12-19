"""
リール投稿モジュール
Instagramリール（短尺動画）の自動投稿を担当
"""

import re
import time
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Callable, Any
from dataclasses import dataclass
from datetime import datetime, timedelta
from collections import defaultdict

from instagrapi import Client
from instagrapi.exceptions import (
    LoginRequired,
    ChallengeRequired,
    PleaseWaitFewMinutes,
    UnknownError
)

from .account_manager import AccountManager, get_account_manager, AccountInfo


@dataclass
class PostInfo:
    """投稿情報"""
    post_id: str
    account_key: str
    video_path: str
    caption: str = ""
    hashtags: str = ""
    scheduled_datetime: Optional[datetime] = None
    status: str = "PENDING"  # PENDING, PROCESSING, POSTED, ERROR, SKIPPED
    posted_at: Optional[datetime] = None
    ig_media_code: str = ""
    last_error: str = ""


@dataclass
class PostResult:
    """投稿結果"""
    success: bool
    message: str
    media_code: str = ""
    media_pk: str = ""
    posted_at: Optional[datetime] = None


class InstagramPoster:
    """Instagramリール投稿クラス"""

    def __init__(self, account_manager: Optional[AccountManager] = None):
        self.account_manager = account_manager or get_account_manager()

        # 投稿履歴（レート制限用）
        # {account_key: [datetime, datetime, ...]}
        self.post_history: Dict[str, List[datetime]] = defaultdict(list)

        # 処理中の投稿IDセット（重複防止）
        self.processing_posts: set = set()

    def can_post(
        self,
        account_key: str,
        account_info: AccountInfo
    ) -> Tuple[bool, str]:
        """
        投稿可能かチェック

        Args:
            account_key: アカウントキー
            account_info: アカウント情報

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
        self.post_history[account_key] = [
            dt for dt in self.post_history[account_key]
            if dt > cutoff
        ]

        history = self.post_history[account_key]

        # 日次制限チェック
        today_posts = [dt for dt in history if dt >= today_start]
        if len(today_posts) >= account_info.max_reels_per_day:
            return False, f"日次制限に達しました ({account_info.max_reels_per_day}件/日)"

        # 最小間隔チェック
        if history:
            last_post = max(history)
            minutes_since_last = (now - last_post).total_seconds() / 60

            if minutes_since_last < account_info.min_interval_minutes:
                wait_time = account_info.min_interval_minutes - minutes_since_last
                return False, f"投稿間隔制限: あと{wait_time:.1f}分待ってください"

        return True, "投稿可能"

    def post_reel(
        self,
        post_info: PostInfo,
        account_info: AccountInfo,
        callback: Optional[Callable[[str], None]] = None
    ) -> PostResult:
        """
        リールを投稿

        Args:
            post_info: 投稿情報
            account_info: アカウント情報
            callback: 進捗コールバック

        Returns:
            PostResult
        """
        def log(msg: str):
            if callback:
                callback(msg)

        username = account_info.username
        log(f"投稿開始: {post_info.post_id} -> @{username}")

        # ログイン確認
        success, msg, client = self.account_manager.ensure_logged_in(
            username=username,
            proxy=account_info.proxy,
            callback=callback
        )

        if not success or not client:
            return PostResult(
                success=False,
                message=f"ログイン失敗: {msg}"
            )

        # 動画ファイル確認
        video_path = Path(post_info.video_path)

        # Google Drive URLの場合はダウンロード処理（別途実装）
        if post_info.video_path.startswith("http"):
            log("URLからの動画取得は未実装です")
            # TODO: Google Drive Handler連携
            return PostResult(
                success=False,
                message="URLからの動画取得は未実装です"
            )

        if not video_path.exists():
            return PostResult(
                success=False,
                message=f"動画ファイルが見つかりません: {video_path}"
            )

        # キャプション構築
        full_caption = post_info.caption
        if post_info.hashtags:
            full_caption += "\n\n" + post_info.hashtags

        try:
            log("リールをアップロード中...")

            # リール投稿
            media = client.clip_upload(
                path=str(video_path),
                caption=full_caption
            )

            # 成功処理
            media_code = media.code if hasattr(media, 'code') else ""
            media_pk = str(media.pk) if hasattr(media, 'pk') else ""

            # 投稿履歴に追加
            posted_at = datetime.now()
            self.post_history[account_info.account_key].append(posted_at)

            log(f"投稿成功: {media_code}")

            return PostResult(
                success=True,
                message="投稿成功",
                media_code=media_code,
                media_pk=media_pk,
                posted_at=posted_at
            )

        except LoginRequired as e:
            log("セッション期限切れ、再ログインを試行...")
            # 再ログイン試行
            self.account_manager.logout(username)
            return PostResult(
                success=False,
                message="セッション期限切れ。再ログインが必要です。"
            )

        except ChallengeRequired as e:
            return PostResult(
                success=False,
                message="Instagram認証チャレンジが必要です"
            )

        except PleaseWaitFewMinutes as e:
            return PostResult(
                success=False,
                message="レート制限: しばらく待ってから再試行してください"
            )

        except UnknownError as e:
            # UnknownErrorでも投稿成功の場合がある
            error_str = str(e)
            log(f"UnknownError発生、投稿確認中... ({error_str[:100]}...)")

            # エラーメッセージからメディア情報を抽出
            extracted_pk = self._extract_media_pk_from_error(error_str)

            if extracted_pk:
                # media_pkが見つかった場合、投稿成功として扱う
                log(f"エラーレスポンスからメディアPKを抽出: {extracted_pk}")
                posted_at = datetime.now()
                self.post_history[account_info.account_key].append(posted_at)
                return PostResult(
                    success=True,
                    message="投稿成功（UnknownError発生も投稿確認済み）",
                    media_code="",
                    media_pk=extracted_pk,
                    posted_at=posted_at
                )

            # PKが見つからない場合は通常の確認処理
            verify_result = self._verify_post_success(
                client,
                username,
                post_info.video_path,
                callback
            )
            if verify_result.success:
                self.post_history[account_info.account_key].append(verify_result.posted_at)
            return verify_result

        except Exception as e:
            error_str = str(e)
            error_str_lower = error_str.lower()

            # UnknownエラーまたはResponse 200を含む場合は投稿成功の可能性がある
            if "unknown" in error_str_lower and "response [200]" in error_str_lower:
                log("Unknown (HTTP 200) エラー発生、投稿確認中...")

                # エラーメッセージからメディア情報を抽出
                extracted_pk = self._extract_media_pk_from_error(error_str)

                if extracted_pk:
                    log(f"エラーレスポンスからメディアPKを抽出: {extracted_pk}")
                    posted_at = datetime.now()
                    self.post_history[account_info.account_key].append(posted_at)
                    return PostResult(
                        success=True,
                        message="投稿成功（Unknownエラー発生も投稿確認済み）",
                        media_code="",
                        media_pk=extracted_pk,
                        posted_at=posted_at
                    )

                # PKが見つからない場合は通常の確認処理
                verify_result = self._verify_post_success(
                    client,
                    username,
                    post_info.video_path,
                    callback
                )
                if verify_result.success:
                    self.post_history[account_info.account_key].append(verify_result.posted_at)
                return verify_result

            # バリデーションエラーでも投稿成功の場合がある（Pydantic検証エラー）
            if "validation error" in error_str_lower:
                log("バリデーションエラー発生（Pydantic検証）、投稿確認中...")
                verify_result = self._verify_post_success(
                    client,
                    username,
                    post_info.video_path,
                    callback
                )
                if verify_result.success:
                    # 投稿履歴に追加
                    self.post_history[account_info.account_key].append(verify_result.posted_at)
                return verify_result

            return PostResult(
                success=False,
                message=f"投稿エラー: {str(e)}"
            )

    def _extract_media_pk_from_error(self, error_str: str) -> Optional[str]:
        """
        エラーメッセージからメディアPK（media_pk）を抽出

        Args:
            error_str: エラーメッセージ文字列

        Returns:
            media_pk（見つからない場合はNone）
        """
        try:
            # 'pk': 数字 のパターンを探す
            pk_match = re.search(r"'pk':\s*(\d+)", error_str)
            if pk_match:
                return pk_match.group(1)

            # 'media_id': 数字 のパターンを探す
            media_id_match = re.search(r"'media_id':\s*'?(\d+)'?", error_str)
            if media_id_match:
                return media_id_match.group(1)

            # 'id': 数字 のパターンを探す（mediaオブジェクト内）
            id_match = re.search(r"'media':\s*\{[^}]*'id':\s*'?(\d+)'?", error_str)
            if id_match:
                return id_match.group(1)

            # fbid から抽出（Facebook media ID）
            fbid_match = re.search(r"'fbid':\s*(\d+)", error_str)
            if fbid_match:
                return fbid_match.group(1)

        except Exception:
            pass

        return None

    def _verify_post_success(
        self,
        client: Client,
        username: str,
        video_path: str,
        callback: Optional[Callable[[str], None]] = None
    ) -> PostResult:
        """
        バリデーションエラー後に実際に投稿されたか確認

        Args:
            client: Instagram client
            username: ユーザー名
            video_path: 投稿した動画のパス（重複検証用）
            callback: ログコールバック
        """
        def log(msg: str):
            if callback:
                callback(msg)

        # 2回試行
        for attempt in range(2):
            try:
                time.sleep(3)  # 少し待機

                # ユーザーの最新メディアを取得
                user_id = client.user_id
                result = client.private_request(
                    f"feed/user/{user_id}/",
                    params={"count": 1}
                )

                items = result.get('items', [])
                if items:
                    latest = items[0]
                    media_pk = str(latest.get('pk', ''))
                    media_code = latest.get('code', '')

                    # 投稿時刻を確認（直近120秒以内の投稿か、アップロード時間考慮）
                    taken_at = latest.get('taken_at', 0)
                    now_timestamp = time.time()

                    if now_timestamp - taken_at < 120 and media_pk:
                        log(f"投稿確認成功: {media_pk}")
                        return PostResult(
                            success=True,
                            message="投稿成功",
                            media_code=media_code,
                            media_pk=media_pk,
                            posted_at=datetime.now()
                        )
                    elif attempt == 0:
                        log(f"最新投稿は古い投稿です（{int(now_timestamp - taken_at)}秒前）、再試行...")

            except Exception as e:
                if attempt == 0:
                    log(f"投稿確認中...再試行します")

        return PostResult(
            success=False,
            message="投稿確認失敗（Instagramで手動確認してください）"
        )

    def process_pending_posts(
        self,
        posts: List[PostInfo],
        accounts: Dict[str, AccountInfo],
        callback: Optional[Callable[[str], None]] = None
    ) -> Tuple[int, int, int]:
        """
        保留中の投稿を処理

        Args:
            posts: 投稿情報リスト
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

        # スケジュール時刻が過ぎた保留中の投稿をフィルタ
        pending_posts = [
            p for p in posts
            if p.status == "PENDING"
            and p.scheduled_datetime
            and p.scheduled_datetime <= now
            and p.post_id not in self.processing_posts
        ]

        log(f"処理対象: {len(pending_posts)}件")

        for post in pending_posts:
            # 重複防止
            if post.post_id in self.processing_posts:
                continue

            self.processing_posts.add(post.post_id)

            try:
                # アカウント情報取得
                account = accounts.get(post.account_key)
                if not account:
                    log(f"アカウントが見つかりません: {post.account_key}")
                    post.status = "ERROR"
                    post.last_error = "アカウントが見つかりません"
                    failed_count += 1
                    continue

                # 投稿可能チェック
                can_post, reason = self.can_post(post.account_key, account)
                if not can_post:
                    log(f"スキップ [{post.post_id}]: {reason}")
                    continue

                # ステータス更新
                post.status = "PROCESSING"

                # 投稿実行
                result = self.post_reel(post, account, callback)

                processed += 1

                if result.success:
                    post.status = "POSTED"
                    post.posted_at = result.posted_at
                    post.ig_media_code = result.media_code
                    post.last_error = ""
                    success_count += 1
                    log(f"成功: {post.post_id}")
                else:
                    post.status = "ERROR"
                    post.last_error = result.message
                    failed_count += 1
                    log(f"失敗: {post.post_id} - {result.message}")

                # 次の投稿まで少し待機
                if processed < len(pending_posts):
                    wait_time = random.uniform(5, 15)
                    log(f"{wait_time:.1f}秒待機中...")
                    time.sleep(wait_time)

            finally:
                self.processing_posts.discard(post.post_id)

        log(f"処理完了: 成功={success_count}, 失敗={failed_count}")
        return processed, success_count, failed_count

    def get_post_history(self, account_key: str) -> List[datetime]:
        """アカウントの投稿履歴を取得"""
        return self.post_history.get(account_key, []).copy()

    def clear_post_history(self, account_key: Optional[str] = None) -> None:
        """投稿履歴をクリア"""
        if account_key:
            self.post_history[account_key] = []
        else:
            self.post_history.clear()


# シングルトンインスタンス
_poster: Optional[InstagramPoster] = None


def get_poster() -> InstagramPoster:
    """InstagramPosterのシングルトンインスタンスを取得"""
    global _poster
    if _poster is None:
        _poster = InstagramPoster()
    return _poster
