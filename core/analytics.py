"""
解析モジュール
instagrapiを使用した個人アカウント解析
公式API (Graph API) も併用可能
"""

import time
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict, field
from enum import Enum
from pathlib import Path
import json

from instagrapi import Client
from instagrapi.types import Media, User


class MetricPeriod(Enum):
    """メトリクス期間"""
    DAY = "day"
    WEEK = "week"
    DAYS_28 = "days_28"
    LIFETIME = "lifetime"


@dataclass
class FollowerData:
    """フォロワーデータ"""
    date: str
    follower_count: int
    following_count: int = 0
    media_count: int = 0
    change: int = 0  # 前日比


@dataclass
class MediaInsight:
    """メディアインサイト"""
    media_id: str
    media_type: str  # "reel", "photo", "video", "album"
    caption: str
    timestamp: str
    thumbnail_url: str = ""
    # エンゲージメント
    likes: int = 0
    comments: int = 0
    views: int = 0  # 動画/リールの再生数
    play_count: int = 0
    # 追加情報
    media_url: str = ""
    code: str = ""  # Instagramショートコード


@dataclass
class AccountInsight:
    """アカウントインサイト"""
    account_id: str
    username: str
    full_name: str
    date: str
    follower_count: int
    following_count: int
    media_count: int
    biography: str = ""
    profile_pic_url: str = ""
    is_business: bool = False
    is_private: bool = False


@dataclass
class ReelInsight:
    """リールインサイト"""
    media_id: str
    code: str
    caption: str
    timestamp: str
    thumbnail_url: str
    play_count: int = 0
    likes: int = 0
    comments: int = 0
    video_duration: float = 0.0


@dataclass
class StoryInsight:
    """ストーリーインサイト"""
    story_id: str
    timestamp: str
    reach: int = 0
    impressions: int = 0
    replies: int = 0
    exits: int = 0
    taps_forward: int = 0
    taps_back: int = 0


class InstagrapiAnalytics:
    """instagrapiを使用した解析クライアント"""

    def __init__(self, account_manager=None):
        """
        Args:
            account_manager: AccountManagerインスタンス
        """
        self.account_manager = account_manager
        self._delay_range = [2, 5]

    def _delay(self):
        """リクエスト間の遅延"""
        time.sleep(random.uniform(*self._delay_range))

    def get_user_info(self, client: Client, username: str) -> Optional[AccountInsight]:
        """
        ユーザー情報を取得

        Args:
            client: ログイン済みClient
            username: 対象ユーザー名

        Returns:
            AccountInsight
        """
        try:
            user_info = client.user_info_by_username(username)

            return AccountInsight(
                account_id=str(user_info.pk),
                username=user_info.username,
                full_name=user_info.full_name or "",
                date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                follower_count=user_info.follower_count,
                following_count=user_info.following_count,
                media_count=user_info.media_count,
                biography=user_info.biography or "",
                profile_pic_url=str(user_info.profile_pic_url) if user_info.profile_pic_url else "",
                is_business=user_info.is_business,
                is_private=user_info.is_private
            )
        except Exception as e:
            print(f"ユーザー情報取得エラー: {e}")
            return None

    def get_own_info(self, client: Client) -> Optional[AccountInsight]:
        """
        自分自身の情報を取得

        Args:
            client: ログイン済みClient

        Returns:
            AccountInsight
        """
        try:
            user_id = client.user_id
            user_info = client.user_info(user_id)

            return AccountInsight(
                account_id=str(user_info.pk),
                username=user_info.username,
                full_name=user_info.full_name or "",
                date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                follower_count=user_info.follower_count,
                following_count=user_info.following_count,
                media_count=user_info.media_count,
                biography=user_info.biography or "",
                profile_pic_url=str(user_info.profile_pic_url) if user_info.profile_pic_url else "",
                is_business=user_info.is_business,
                is_private=user_info.is_private
            )
        except Exception as e:
            print(f"自己情報取得エラー: {e}")
            return None

    def get_user_medias(
        self,
        client: Client,
        user_id: int,
        amount: int = 20
    ) -> List[MediaInsight]:
        """
        ユーザーのメディア一覧を取得

        Args:
            client: ログイン済みClient
            user_id: ユーザーID
            amount: 取得件数

        Returns:
            MediaInsightリスト
        """
        try:
            medias = client.user_medias(user_id, amount)
            results = []

            for media in medias:
                media_type = str(media.media_type)
                if media.media_type == 1:
                    media_type = "photo"
                elif media.media_type == 2:
                    if media.product_type == "clips":
                        media_type = "reel"
                    else:
                        media_type = "video"
                elif media.media_type == 8:
                    media_type = "album"

                insight = MediaInsight(
                    media_id=str(media.pk),
                    media_type=media_type,
                    caption=(media.caption_text or "")[:200],
                    timestamp=media.taken_at.strftime("%Y-%m-%d %H:%M:%S") if media.taken_at else "",
                    thumbnail_url=str(media.thumbnail_url) if media.thumbnail_url else "",
                    likes=media.like_count or 0,
                    comments=media.comment_count or 0,
                    views=media.view_count or 0,
                    play_count=media.play_count or 0,
                    media_url=str(media.video_url or media.thumbnail_url or ""),
                    code=media.code or ""
                )
                results.append(insight)

            return results

        except Exception as e:
            print(f"メディア一覧取得エラー: {e}")
            return []

    def get_user_reels(
        self,
        client: Client,
        user_id: int,
        amount: int = 20
    ) -> List[ReelInsight]:
        """
        ユーザーのリール一覧を取得

        Args:
            client: ログイン済みClient
            user_id: ユーザーID
            amount: 取得件数

        Returns:
            ReelInsightリスト
        """
        results = []

        # 方法1: 生のAPIを直接呼び出す（Pydanticバリデーションをバイパス）
        try:
            print("  clips/user/ APIを直接呼び出し中...")
            results = self._get_reels_raw_api(client, user_id, amount)
            if results:
                print(f"  生APIで{len(results)}件のリール取得成功")
                return results
        except Exception as e:
            print(f"生APIでエラー: {str(e)[:100]}")

        # 方法2: user_clipsを試す（instagrapiの通常メソッド）
        try:
            reels = client.user_clips(user_id, amount)

            for reel in reels:
                play_count = reel.play_count or 0
                view_count = reel.view_count or 0

                if play_count == 0 and view_count == 0:
                    try:
                        detailed_media = client.media_info(str(reel.pk))
                        play_count = detailed_media.play_count or 0
                        view_count = detailed_media.view_count or 0
                        time.sleep(0.5)
                    except Exception:
                        pass

                final_play_count = max(play_count, view_count)

                insight = ReelInsight(
                    media_id=str(reel.pk),
                    code=reel.code or "",
                    caption=(reel.caption_text or "")[:200],
                    timestamp=reel.taken_at.strftime("%Y-%m-%d %H:%M:%S") if reel.taken_at else "",
                    thumbnail_url=str(reel.thumbnail_url) if reel.thumbnail_url else "",
                    play_count=final_play_count,
                    likes=reel.like_count or 0,
                    comments=reel.comment_count or 0,
                    video_duration=reel.video_duration or 0.0
                )
                results.append(insight)

            if results:
                return results

        except Exception as e:
            error_str = str(e)
            print(f"user_clipsでエラー: {error_str[:100]}")

        # 方法3: user_mediasを試す
        try:
            print("  user_mediasでフォールバック中...")
            results = self._get_reels_from_medias(client, user_id, amount)
            if results:
                return results
        except Exception as e:
            print(f"user_mediasでエラー: {str(e)[:100]}")

        # 方法4: user_medias_gqlを試す（GraphQL API）
        try:
            print("  user_medias_gqlでフォールバック中...")
            results = self._get_reels_from_medias_gql(client, user_id, amount)
            if results:
                return results
        except Exception as e:
            print(f"user_medias_gqlでエラー: {str(e)[:100]}")

        print(f"リール取得: 全ての方法が失敗しました")
        return []

    def _get_reels_raw_api(
        self,
        client: Client,
        user_id: int,
        amount: int = 20
    ) -> List[ReelInsight]:
        """
        生のAPIを直接呼び出してリールを取得（Pydanticバリデーションをバイパス）
        """
        results = []
        max_id = None

        while len(results) < amount:
            data = {
                "target_user_id": user_id,
                "page_size": min(amount - len(results), 12),
                "include_feed_video": True
            }
            if max_id:
                data["max_id"] = max_id

            try:
                response = client.private_request("clips/user/", data)
            except Exception as e:
                print(f"private_request エラー: {e}")
                break

            items = response.get("items", [])
            if not items:
                break

            for item in items:
                media = item.get("media", {})

                # 再生回数を取得
                play_count = media.get("play_count", 0) or 0
                view_count = media.get("video_view_count", 0) or media.get("view_count", 0) or 0
                final_play_count = max(play_count, view_count)

                # タイムスタンプ
                taken_at = media.get("taken_at", 0)
                if taken_at:
                    timestamp = datetime.fromtimestamp(taken_at).strftime("%Y-%m-%d %H:%M:%S")
                else:
                    timestamp = ""

                # キャプション
                caption_obj = media.get("caption", {})
                if isinstance(caption_obj, dict):
                    caption = caption_obj.get("text", "")
                else:
                    caption = str(caption_obj) if caption_obj else ""

                # サムネイル
                thumbnail_url = ""
                image_versions = media.get("image_versions2", {})
                candidates = image_versions.get("candidates", [])
                if candidates:
                    thumbnail_url = candidates[0].get("url", "")

                insight = ReelInsight(
                    media_id=str(media.get("pk", "")),
                    code=media.get("code", ""),
                    caption=caption[:200],
                    timestamp=timestamp,
                    thumbnail_url=thumbnail_url,
                    play_count=final_play_count,
                    likes=media.get("like_count", 0) or 0,
                    comments=media.get("comment_count", 0) or 0,
                    video_duration=media.get("video_duration", 0.0) or 0.0
                )
                results.append(insight)

                if len(results) >= amount:
                    break

            # 次のページ
            max_id = response.get("paging_info", {}).get("max_id")
            if not max_id or not response.get("paging_info", {}).get("more_available"):
                break

            time.sleep(1)  # レート制限対策

        return results

    def get_user_reels_with_insights(
        self,
        client: Client,
        amount: int = 20
    ) -> List[ReelInsight]:
        """
        insights_media_feed_allを使用してリールのインサイトを取得
        （ビジネス/クリエイターアカウント向け）

        Args:
            client: ログイン済みClient
            amount: 取得件数

        Returns:
            ReelInsightリスト
        """
        try:
            # VIDEOタイプでVIDEO_VIEW_COUNTでソート
            insights = client.insights_media_feed_all(
                post_type='VIDEO',
                time_frame='ONE_YEAR',
                data_ordering='VIDEO_VIEW_COUNT',
                count=amount,
                sleep=1
            )

            results = []
            for insight_data in insights:
                # リール（clips）のみ抽出
                product_type = insight_data.get('product_type', '')
                if product_type != 'clips':
                    continue

                # インサイトデータから再生回数を取得
                inline_insights = insight_data.get('inline_insights_node', {})
                metrics = inline_insights.get('metrics', {})
                play_count = metrics.get('video_view_count', {}).get('value', 0)

                # フォールバック: play_countフィールド
                if play_count == 0:
                    play_count = insight_data.get('play_count', 0) or insight_data.get('view_count', 0) or 0

                taken_at = insight_data.get('taken_at')
                timestamp = ""
                if taken_at:
                    if isinstance(taken_at, (int, float)):
                        timestamp = datetime.fromtimestamp(taken_at).strftime("%Y-%m-%d %H:%M:%S")
                    elif isinstance(taken_at, datetime):
                        timestamp = taken_at.strftime("%Y-%m-%d %H:%M:%S")

                insight = ReelInsight(
                    media_id=str(insight_data.get('pk', '')),
                    code=insight_data.get('code', ''),
                    caption=(insight_data.get('caption', {}).get('text', '') or '')[:200],
                    timestamp=timestamp,
                    thumbnail_url=str(insight_data.get('thumbnail_url', '') or ''),
                    play_count=play_count,
                    likes=insight_data.get('like_count', 0) or 0,
                    comments=insight_data.get('comment_count', 0) or 0,
                    video_duration=insight_data.get('video_duration', 0.0) or 0.0
                )
                results.append(insight)

                if len(results) >= amount:
                    break

            return results

        except Exception as e:
            print(f"インサイトからのリール取得エラー: {e}")
            return []

    def _get_reels_from_medias(
        self,
        client: Client,
        user_id: int,
        amount: int = 20
    ) -> List[ReelInsight]:
        """
        user_mediasからリールを取得（フォールバック）
        """
        try:
            medias = client.user_medias(user_id, amount * 2)
            results = []

            for media in medias:
                if media.media_type == 2 and media.product_type == "clips":
                    play_count = media.play_count or 0
                    view_count = media.view_count or 0

                    if play_count == 0 and view_count == 0:
                        try:
                            detailed_media = client.media_info(str(media.pk))
                            play_count = detailed_media.play_count or 0
                            view_count = detailed_media.view_count or 0
                            time.sleep(0.5)
                        except Exception:
                            pass

                    final_play_count = max(play_count, view_count)

                    insight = ReelInsight(
                        media_id=str(media.pk),
                        code=media.code or "",
                        caption=(media.caption_text or "")[:200],
                        timestamp=media.taken_at.strftime("%Y-%m-%d %H:%M:%S") if media.taken_at else "",
                        thumbnail_url=str(media.thumbnail_url) if media.thumbnail_url else "",
                        play_count=final_play_count,
                        likes=media.like_count or 0,
                        comments=media.comment_count or 0,
                        video_duration=media.video_duration or 0.0
                    )
                    results.append(insight)

                    if len(results) >= amount:
                        break

            return results

        except Exception as e:
            print(f"メディアからのリール取得エラー: {e}")
            return []

    def _get_reels_from_medias_gql(
        self,
        client: Client,
        user_id: int,
        amount: int = 20
    ) -> List[ReelInsight]:
        """
        user_medias_gqlからリールを取得（GraphQL APIフォールバック）
        """
        try:
            medias = client.user_medias_gql(user_id, amount * 2)
            results = []

            for media in medias:
                if media.media_type == 2 and media.product_type == "clips":
                    play_count = media.play_count or 0
                    view_count = media.view_count or 0

                    if play_count == 0 and view_count == 0:
                        try:
                            detailed_media = client.media_info(str(media.pk))
                            play_count = detailed_media.play_count or 0
                            view_count = detailed_media.view_count or 0
                            time.sleep(0.5)
                        except Exception:
                            pass

                    final_play_count = max(play_count, view_count)

                    insight = ReelInsight(
                        media_id=str(media.pk),
                        code=media.code or "",
                        caption=(media.caption_text or "")[:200],
                        timestamp=media.taken_at.strftime("%Y-%m-%d %H:%M:%S") if media.taken_at else "",
                        thumbnail_url=str(media.thumbnail_url) if media.thumbnail_url else "",
                        play_count=final_play_count,
                        likes=media.like_count or 0,
                        comments=media.comment_count or 0,
                        video_duration=media.video_duration or 0.0
                    )
                    results.append(insight)

                    if len(results) >= amount:
                        break

            return results

        except Exception as e:
            print(f"GQLメディアからのリール取得エラー: {e}")
            return []

    def get_media_likers(
        self,
        client: Client,
        media_id: str,
        amount: int = 50
    ) -> List[Dict]:
        """
        メディアにいいねしたユーザー一覧を取得

        Args:
            client: ログイン済みClient
            media_id: メディアID
            amount: 取得件数

        Returns:
            ユーザー情報リスト
        """
        try:
            likers = client.media_likers(int(media_id))
            return [
                {
                    "user_id": str(u.pk),
                    "username": u.username,
                    "full_name": u.full_name
                }
                for u in likers[:amount]
            ]
        except Exception as e:
            print(f"いいねユーザー取得エラー: {e}")
            return []

    def get_media_comments(
        self,
        client: Client,
        media_id: str,
        amount: int = 50
    ) -> List[Dict]:
        """
        メディアのコメント一覧を取得

        Args:
            client: ログイン済みClient
            media_id: メディアID
            amount: 取得件数

        Returns:
            コメント情報リスト
        """
        try:
            comments = client.media_comments(int(media_id), amount)
            return [
                {
                    "comment_id": str(c.pk),
                    "user_id": str(c.user.pk),
                    "username": c.user.username,
                    "text": c.text,
                    "created_at": c.created_at_utc.strftime("%Y-%m-%d %H:%M:%S") if c.created_at_utc else ""
                }
                for c in comments
            ]
        except Exception as e:
            print(f"コメント取得エラー: {e}")
            return []


class AnalyticsManager:
    """解析データ管理クラス"""

    def __init__(self, account_manager=None, data_dir: str = "data/analytics"):
        """
        Args:
            account_manager: AccountManagerインスタンス
            data_dir: データ保存ディレクトリ
        """
        self.account_manager = account_manager
        self.instagrapi_analytics = InstagrapiAnalytics(account_manager)
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # データキャッシュ
        self._cache: Dict[str, Any] = {}
        self._cache_time: Dict[str, datetime] = {}
        self._cache_ttl = 300  # 5分

    def _get_history_file(self, account_key: str) -> Path:
        """履歴ファイルパスを取得"""
        return self.data_dir / f"{account_key}_history.json"

    def _load_history(self, account_key: str) -> List[Dict]:
        """履歴データを読み込み"""
        file_path = self._get_history_file(account_key)
        if file_path.exists():
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return []
        return []

    def _save_history(self, account_key: str, history: List[Dict]):
        """履歴データを保存"""
        file_path = self._get_history_file(account_key)
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"履歴保存エラー: {e}")

    def collect_account_insight(
        self,
        username: str,
        client: Optional[Client] = None
    ) -> Optional[AccountInsight]:
        """
        アカウントインサイトを収集

        Args:
            username: Instagramユーザー名
            client: ログイン済みClient（なければaccount_managerから取得）

        Returns:
            AccountInsight
        """
        if client is None and self.account_manager:
            client = self.account_manager.get_client(username)

        if client is None:
            print(f"クライアントが見つかりません: {username}")
            return None

        # 自分自身の情報を取得
        insight = self.instagrapi_analytics.get_own_info(client)

        if insight:
            # 履歴に保存
            self._add_to_history(username, insight)

        return insight

    def _add_to_history(self, account_key: str, insight: AccountInsight):
        """履歴にインサイトを追加"""
        history = self._load_history(account_key)

        # 今日のデータがあれば更新、なければ追加
        today = datetime.now().strftime("%Y-%m-%d")
        today_entry = None
        for entry in history:
            if entry.get("date", "").startswith(today):
                today_entry = entry
                break

        new_entry = {
            "date": insight.date,
            "follower_count": insight.follower_count,
            "following_count": insight.following_count,
            "media_count": insight.media_count
        }

        if today_entry:
            # 更新
            today_entry.update(new_entry)
        else:
            # 追加
            history.append(new_entry)

        # 90日分のみ保持
        history = history[-90:]

        self._save_history(account_key, history)

    def get_follower_history(
        self,
        account_key: str,
        days: int = 30
    ) -> List[FollowerData]:
        """
        フォロワー数の履歴を取得

        Args:
            account_key: アカウントキー
            days: 取得日数

        Returns:
            FollowerDataリスト
        """
        history = self._load_history(account_key)
        history = history[-days:]

        results = []
        prev_count = None

        for entry in history:
            follower_count = entry.get("follower_count", 0)
            change = 0
            if prev_count is not None:
                change = follower_count - prev_count
            prev_count = follower_count

            results.append(FollowerData(
                date=entry.get("date", ""),
                follower_count=follower_count,
                following_count=entry.get("following_count", 0),
                media_count=entry.get("media_count", 0),
                change=change
            ))

        return results

    def collect_reels_insights(
        self,
        username: str,
        amount: int = 20,
        client: Optional[Client] = None,
        use_insights_api: bool = True
    ) -> List[ReelInsight]:
        """
        リールインサイトを収集

        Args:
            username: Instagramユーザー名
            amount: 取得件数
            client: ログイン済みClient
            use_insights_api: insights_media_feed_allを優先使用（ビジネスアカウント向け）

        Returns:
            ReelInsightリスト
        """
        if client is None and self.account_manager:
            client = self.account_manager.get_client(username)

        if client is None:
            return []

        try:
            # まずinsights APIを試す（再生回数が取得できる可能性が高い）
            if use_insights_api:
                reels = self.instagrapi_analytics.get_user_reels_with_insights(client, amount)
                if reels:
                    print(f"  insights_media_feed_allでリール {len(reels)}件取得")
                    return reels

            # フォールバック: 通常のuser_clipsを使用
            user_id = client.user_id
            return self.instagrapi_analytics.get_user_reels(client, user_id, amount)
        except Exception as e:
            print(f"リール取得エラー: {e}")
            return []

    def collect_medias_insights(
        self,
        username: str,
        amount: int = 20,
        client: Optional[Client] = None
    ) -> List[MediaInsight]:
        """
        メディアインサイトを収集

        Args:
            username: Instagramユーザー名
            amount: 取得件数
            client: ログイン済みClient

        Returns:
            MediaInsightリスト
        """
        if client is None and self.account_manager:
            client = self.account_manager.get_client(username)

        if client is None:
            return []

        try:
            user_id = client.user_id
            return self.instagrapi_analytics.get_user_medias(client, user_id, amount)
        except Exception as e:
            print(f"メディア取得エラー: {e}")
            return []

    def get_analytics_summary(
        self,
        username: str,
        client: Optional[Client] = None
    ) -> Dict[str, Any]:
        """
        アカウント解析サマリーを取得

        Args:
            username: Instagramユーザー名
            client: ログイン済みClient

        Returns:
            サマリー辞書
        """
        summary = {
            "username": username,
            "account_info": None,
            "follower_history": [],
            "follower_change_7d": 0,
            "follower_change_30d": 0,
            "recent_reels": [],
            "recent_medias": [],
            "total_reel_plays": 0,
            "avg_reel_plays": 0,
            "total_likes": 0,
            "total_comments": 0,
            "collected_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        if client is None and self.account_manager:
            client = self.account_manager.get_client(username)

        if client is None:
            return summary

        # アカウント情報
        account_info = self.collect_account_insight(username, client)
        if account_info:
            summary["account_info"] = asdict(account_info)

        # フォロワー履歴
        history = self.get_follower_history(username, 30)
        summary["follower_history"] = [asdict(h) for h in history]

        # フォロワー変化
        if len(history) >= 7:
            summary["follower_change_7d"] = sum(h.change for h in history[-7:])
        if len(history) >= 2:
            summary["follower_change_30d"] = history[-1].follower_count - history[0].follower_count

        # リール情報
        reels = self.collect_reels_insights(username, 10, client)
        summary["recent_reels"] = [asdict(r) for r in reels]

        if reels:
            total_plays = sum(r.play_count for r in reels)
            summary["total_reel_plays"] = total_plays
            summary["avg_reel_plays"] = total_plays // len(reels)
            summary["total_likes"] = sum(r.likes for r in reels)
            summary["total_comments"] = sum(r.comments for r in reels)

        return summary


# シングルトンインスタンス
_analytics_manager: Optional[AnalyticsManager] = None


def get_analytics_manager(account_manager=None, data_dir: str = "data/analytics") -> AnalyticsManager:
    """AnalyticsManagerのシングルトンインスタンスを取得"""
    global _analytics_manager
    if _analytics_manager is None:
        _analytics_manager = AnalyticsManager(account_manager, data_dir)
    elif account_manager and _analytics_manager.account_manager is None:
        _analytics_manager.account_manager = account_manager
    return _analytics_manager
