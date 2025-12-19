"""
データベースハンドラーモジュール
SQLiteを使用した解析データの永続化を担当
"""

import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from contextlib import contextmanager
from dataclasses import asdict

# 型インポート
import sys
sys.path.append(str(Path(__file__).parent.parent))

from core.analytics import (
    FollowerData,
    MediaInsight,
    AccountInsight,
    StoryInsight
)


class DatabaseHandler:
    """SQLiteデータベースハンドラー"""

    def __init__(self, db_path: str = "database/analytics.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()

    def _init_database(self):
        """データベースとテーブルを初期化"""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # アカウントインサイトテーブル
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS account_insights (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    username TEXT NOT NULL,
                    date TEXT NOT NULL,
                    follower_count INTEGER DEFAULT 0,
                    following_count INTEGER DEFAULT 0,
                    media_count INTEGER DEFAULT 0,
                    reach INTEGER DEFAULT 0,
                    impressions INTEGER DEFAULT 0,
                    profile_views INTEGER DEFAULT 0,
                    website_clicks INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(account_id, date)
                )
            """)

            # メディアインサイトテーブル
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS media_insights (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_key TEXT NOT NULL,
                    media_id TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    caption TEXT,
                    timestamp TEXT,
                    reach INTEGER DEFAULT 0,
                    impressions INTEGER DEFAULT 0,
                    plays INTEGER DEFAULT 0,
                    likes INTEGER DEFAULT 0,
                    comments INTEGER DEFAULT 0,
                    saves INTEGER DEFAULT 0,
                    shares INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(media_id)
                )
            """)

            # ストーリーインサイトテーブル
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS story_insights (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_key TEXT NOT NULL,
                    story_id TEXT NOT NULL,
                    timestamp TEXT,
                    reach INTEGER DEFAULT 0,
                    impressions INTEGER DEFAULT 0,
                    replies INTEGER DEFAULT 0,
                    exits INTEGER DEFAULT 0,
                    taps_forward INTEGER DEFAULT 0,
                    taps_back INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(story_id)
                )
            """)

            # フォロワー履歴テーブル（日次）
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS follower_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_key TEXT NOT NULL,
                    date TEXT NOT NULL,
                    follower_count INTEGER DEFAULT 0,
                    change INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(account_key, date)
                )
            """)

            # メディア再生数履歴テーブル（日次）
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS media_plays_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_key TEXT NOT NULL,
                    media_id TEXT NOT NULL,
                    date TEXT NOT NULL,
                    plays INTEGER DEFAULT 0,
                    likes INTEGER DEFAULT 0,
                    comments INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(account_key, media_id, date)
                )
            """)

            # インデックス作成
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_account_insights_date
                ON account_insights(account_id, date)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_media_insights_account
                ON media_insights(account_key, media_type)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_follower_history_account
                ON follower_history(account_key, date)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_media_plays_history
                ON media_plays_history(account_key, date)
            """)

            conn.commit()

    @contextmanager
    def _get_connection(self):
        """データベース接続のコンテキストマネージャー"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def save_account_insight(self, insight: AccountInsight) -> bool:
        """アカウントインサイトを保存"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    INSERT OR REPLACE INTO account_insights
                    (account_id, username, date, follower_count, following_count,
                     media_count, reach, impressions, profile_views, website_clicks)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    insight.account_id,
                    insight.username,
                    insight.date,
                    insight.follower_count,
                    insight.following_count,
                    insight.media_count,
                    getattr(insight, 'reach', 0),
                    getattr(insight, 'impressions', 0),
                    getattr(insight, 'profile_views', 0),
                    getattr(insight, 'website_clicks', 0)
                ))

                # フォロワー履歴も更新
                self._update_follower_history(
                    conn,
                    insight.account_id,
                    insight.date,
                    insight.follower_count
                )

                conn.commit()
                return True

        except Exception as e:
            print(f"アカウントインサイト保存エラー: {e}")
            return False

    def _update_follower_history(
        self,
        conn: sqlite3.Connection,
        account_key: str,
        date: str,
        follower_count: int
    ):
        """フォロワー履歴を更新"""
        cursor = conn.cursor()

        # 前日のデータを取得して変化量を計算
        cursor.execute("""
            SELECT follower_count FROM follower_history
            WHERE account_key = ? AND date < ?
            ORDER BY date DESC LIMIT 1
        """, (account_key, date))

        row = cursor.fetchone()
        prev_count = row['follower_count'] if row else follower_count
        change = follower_count - prev_count

        cursor.execute("""
            INSERT OR REPLACE INTO follower_history
            (account_key, date, follower_count, change)
            VALUES (?, ?, ?, ?)
        """, (account_key, date, follower_count, change))

    def save_media_insight(
        self,
        account_key: str,
        insight: MediaInsight
    ) -> bool:
        """メディアインサイトを保存"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # play_count または plays のどちらかを使用
                plays_value = getattr(insight, 'play_count', 0) or getattr(insight, 'plays', 0) or getattr(insight, 'views', 0) or 0

                cursor.execute("""
                    INSERT OR REPLACE INTO media_insights
                    (account_key, media_id, media_type, caption, timestamp,
                     reach, impressions, plays, likes, comments, saves, shares,
                     updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    account_key,
                    insight.media_id,
                    insight.media_type,
                    insight.caption,
                    insight.timestamp,
                    getattr(insight, 'reach', 0) or 0,
                    getattr(insight, 'impressions', 0) or 0,
                    plays_value,
                    insight.likes or 0,
                    insight.comments or 0,
                    getattr(insight, 'saves', 0) or 0,
                    getattr(insight, 'shares', 0) or 0,
                    datetime.now().isoformat()
                ))

                conn.commit()
                return True

        except Exception as e:
            print(f"メディアインサイト保存エラー: {e}")
            return False

    def save_story_insight(
        self,
        account_key: str,
        insight: StoryInsight
    ) -> bool:
        """ストーリーインサイトを保存"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    INSERT OR REPLACE INTO story_insights
                    (account_key, story_id, timestamp, reach, impressions,
                     replies, exits, taps_forward, taps_back)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    account_key,
                    insight.story_id,
                    insight.timestamp,
                    insight.reach,
                    insight.impressions,
                    insight.replies,
                    insight.exits,
                    insight.taps_forward,
                    insight.taps_back
                ))

                conn.commit()
                return True

        except Exception as e:
            print(f"ストーリーインサイト保存エラー: {e}")
            return False

    def save_media_plays_history(
        self,
        account_key: str,
        media_id: str,
        plays: int,
        likes: int = 0,
        comments: int = 0,
        date: Optional[str] = None
    ) -> bool:
        """メディア再生数履歴を保存（日次）"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                if date is None:
                    date = datetime.now().strftime("%Y-%m-%d")

                cursor.execute("""
                    INSERT OR REPLACE INTO media_plays_history
                    (account_key, media_id, date, plays, likes, comments)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (account_key, media_id, date, plays, likes, comments))

                conn.commit()
                return True

        except Exception as e:
            print(f"メディア再生数履歴保存エラー: {e}")
            return False

    def get_media_plays_history(
        self,
        account_key: str,
        days: int = 30,
        media_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """メディア再生数履歴を取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cutoff_date = (
                    datetime.now() - timedelta(days=days)
                ).strftime("%Y-%m-%d")

                if media_id:
                    cursor.execute("""
                        SELECT date, media_id, plays, likes, comments
                        FROM media_plays_history
                        WHERE account_key = ? AND media_id = ? AND date >= ?
                        ORDER BY date ASC
                    """, (account_key, media_id, cutoff_date))
                else:
                    cursor.execute("""
                        SELECT date, media_id, plays, likes, comments
                        FROM media_plays_history
                        WHERE account_key = ? AND date >= ?
                        ORDER BY date ASC
                    """, (account_key, cutoff_date))

                return [dict(row) for row in cursor.fetchall()]

        except Exception as e:
            print(f"メディア再生数履歴取得エラー: {e}")
            return []

    def get_daily_total_plays(
        self,
        account_key: str,
        days: int = 30
    ) -> List[Dict[str, Any]]:
        """日別の総再生数を取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cutoff_date = (
                    datetime.now() - timedelta(days=days)
                ).strftime("%Y-%m-%d")

                cursor.execute("""
                    SELECT date,
                           SUM(plays) as total_plays,
                           SUM(likes) as total_likes,
                           SUM(comments) as total_comments,
                           COUNT(DISTINCT media_id) as media_count
                    FROM media_plays_history
                    WHERE account_key = ? AND date >= ?
                    GROUP BY date
                    ORDER BY date ASC
                """, (account_key, cutoff_date))

                return [dict(row) for row in cursor.fetchall()]

        except Exception as e:
            print(f"日別総再生数取得エラー: {e}")
            return []

    def get_follower_history(
        self,
        account_key: str,
        days: int = 30
    ) -> List[FollowerData]:
        """フォロワー履歴を取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cutoff_date = (
                    datetime.now() - timedelta(days=days)
                ).strftime("%Y-%m-%d")

                cursor.execute("""
                    SELECT date, follower_count, change
                    FROM follower_history
                    WHERE account_key = ? AND date >= ?
                    ORDER BY date ASC
                """, (account_key, cutoff_date))

                return [
                    FollowerData(
                        date=row['date'],
                        follower_count=row['follower_count'],
                        following_count=0,
                        media_count=0,
                        change=row['change']
                    )
                    for row in cursor.fetchall()
                ]

        except Exception as e:
            print(f"フォロワー履歴取得エラー: {e}")
            return []

    def get_total_reels_views(self, account_key: str) -> int:
        """リール総閲覧数を取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT SUM(plays) as total_plays
                    FROM media_insights
                    WHERE account_key = ? AND media_type IN ('REELS', 'VIDEO')
                """, (account_key,))

                row = cursor.fetchone()
                return row['total_plays'] or 0 if row else 0

        except Exception as e:
            print(f"リール閲覧数取得エラー: {e}")
            return 0

    def get_media_insights(
        self,
        account_key: str,
        media_type: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict]:
        """メディアインサイト一覧を取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                if media_type:
                    cursor.execute("""
                        SELECT * FROM media_insights
                        WHERE account_key = ? AND media_type = ?
                        ORDER BY timestamp DESC LIMIT ?
                    """, (account_key, media_type, limit))
                else:
                    cursor.execute("""
                        SELECT * FROM media_insights
                        WHERE account_key = ?
                        ORDER BY timestamp DESC LIMIT ?
                    """, (account_key, limit))

                return [dict(row) for row in cursor.fetchall()]

        except Exception as e:
            print(f"メディアインサイト取得エラー: {e}")
            return []

    def get_story_insights(
        self,
        account_key: str,
        days: int = 7
    ) -> List[Dict]:
        """ストーリーインサイト一覧を取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cutoff_date = (
                    datetime.now() - timedelta(days=days)
                ).isoformat()

                cursor.execute("""
                    SELECT * FROM story_insights
                    WHERE account_key = ? AND created_at >= ?
                    ORDER BY timestamp DESC
                """, (account_key, cutoff_date))

                return [dict(row) for row in cursor.fetchall()]

        except Exception as e:
            print(f"ストーリーインサイト取得エラー: {e}")
            return []

    def get_account_summary(self, account_key: str) -> Dict[str, Any]:
        """アカウントサマリーを取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # 最新のアカウントインサイト
                cursor.execute("""
                    SELECT * FROM account_insights
                    WHERE account_id = ?
                    ORDER BY date DESC LIMIT 1
                """, (account_key,))

                latest = cursor.fetchone()

                # フォロワー変化（7日間）
                cursor.execute("""
                    SELECT SUM(change) as total_change
                    FROM follower_history
                    WHERE account_key = ?
                    AND date >= date('now', '-7 days')
                """, (account_key,))

                change_7d = cursor.fetchone()

                # リール総再生数
                cursor.execute("""
                    SELECT SUM(plays) as total_plays,
                           COUNT(*) as reel_count
                    FROM media_insights
                    WHERE account_key = ?
                    AND media_type IN ('REELS', 'VIDEO')
                """, (account_key,))

                reels_stats = cursor.fetchone()

                return {
                    "latest_insight": dict(latest) if latest else None,
                    "follower_change_7d": change_7d['total_change'] if change_7d else 0,
                    "total_reels_views": reels_stats['total_plays'] if reels_stats else 0,
                    "total_reels_count": reels_stats['reel_count'] if reels_stats else 0
                }

        except Exception as e:
            print(f"アカウントサマリー取得エラー: {e}")
            return {}

    def get_all_accounts_summary(self) -> List[Dict[str, Any]]:
        """全アカウントのサマリーを取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # 全アカウントIDを取得
                cursor.execute("""
                    SELECT DISTINCT account_id FROM account_insights
                """)

                accounts = [row['account_id'] for row in cursor.fetchall()]

                return [
                    {"account_key": acc, **self.get_account_summary(acc)}
                    for acc in accounts
                ]

        except Exception as e:
            print(f"全アカウントサマリー取得エラー: {e}")
            return []

    def get_all_accounts_overview(self) -> List[Dict[str, Any]]:
        """
        全アカウントの概要一覧を取得
        - フォロワー数
        - 直近投稿日
        - リール総閲覧数
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # 全アカウントの最新データを1クエリで取得
                cursor.execute("""
                    SELECT
                        ai.account_id,
                        ai.username,
                        ai.follower_count,
                        ai.following_count,
                        ai.media_count,
                        ai.date as last_updated,
                        (SELECT SUM(plays) FROM media_insights
                         WHERE account_key = ai.account_id
                         AND media_type IN ('REELS', 'VIDEO')) as total_reels_views,
                        (SELECT COUNT(*) FROM media_insights
                         WHERE account_key = ai.account_id
                         AND media_type IN ('REELS', 'VIDEO')) as reels_count,
                        (SELECT MAX(timestamp) FROM media_insights
                         WHERE account_key = ai.account_id) as last_post_date
                    FROM account_insights ai
                    INNER JOIN (
                        SELECT account_id, MAX(date) as max_date
                        FROM account_insights
                        GROUP BY account_id
                    ) latest ON ai.account_id = latest.account_id AND ai.date = latest.max_date
                    ORDER BY ai.follower_count DESC
                """)

                results = []
                for row in cursor.fetchall():
                    results.append({
                        'account_id': row['account_id'],
                        'username': row['username'],
                        'follower_count': row['follower_count'] or 0,
                        'following_count': row['following_count'] or 0,
                        'media_count': row['media_count'] or 0,
                        'last_updated': row['last_updated'],
                        'total_reels_views': row['total_reels_views'] or 0,
                        'reels_count': row['reels_count'] or 0,
                        'last_post_date': row['last_post_date'] or ''
                    })

                return results

        except Exception as e:
            print(f"全アカウント概要取得エラー: {e}")
            return []

    def get_latest_reels(self, account_key: str, limit: int = 10) -> List[Dict]:
        """最新のリール一覧を取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT * FROM media_insights
                    WHERE account_key = ? AND media_type IN ('REELS', 'VIDEO')
                    ORDER BY timestamp DESC LIMIT ?
                """, (account_key, limit))

                return [dict(row) for row in cursor.fetchall()]

        except Exception as e:
            print(f"最新リール取得エラー: {e}")
            return []

    def cleanup_old_data(self, days: int = 90) -> int:
        """古いデータを削除"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cutoff = (
                    datetime.now() - timedelta(days=days)
                ).strftime("%Y-%m-%d")

                # 古いストーリーデータを削除
                cursor.execute("""
                    DELETE FROM story_insights
                    WHERE created_at < ?
                """, (cutoff,))

                deleted = cursor.rowcount
                conn.commit()

                return deleted

        except Exception as e:
            print(f"データクリーンアップエラー: {e}")
            return 0

    def delete_account_data(self, account_key: str) -> Dict[str, int]:
        """
        指定アカウントの全データを削除

        Args:
            account_key: 削除するアカウントのキー（ユーザー名）

        Returns:
            削除された各テーブルの行数
        """
        deleted_counts = {
            'account_insights': 0,
            'media_insights': 0,
            'story_insights': 0,
            'follower_history': 0,
            'media_plays_history': 0
        }

        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # account_insights テーブル（account_id で削除）
                cursor.execute("""
                    DELETE FROM account_insights WHERE account_id = ?
                """, (account_key,))
                deleted_counts['account_insights'] = cursor.rowcount

                # media_insights テーブル
                cursor.execute("""
                    DELETE FROM media_insights WHERE account_key = ?
                """, (account_key,))
                deleted_counts['media_insights'] = cursor.rowcount

                # story_insights テーブル
                cursor.execute("""
                    DELETE FROM story_insights WHERE account_key = ?
                """, (account_key,))
                deleted_counts['story_insights'] = cursor.rowcount

                # follower_history テーブル
                cursor.execute("""
                    DELETE FROM follower_history WHERE account_key = ?
                """, (account_key,))
                deleted_counts['follower_history'] = cursor.rowcount

                # media_plays_history テーブル
                cursor.execute("""
                    DELETE FROM media_plays_history WHERE account_key = ?
                """, (account_key,))
                deleted_counts['media_plays_history'] = cursor.rowcount

                conn.commit()

                total = sum(deleted_counts.values())
                print(f"アカウント {account_key} のデータを削除: 合計 {total} 件")

        except Exception as e:
            print(f"アカウントデータ削除エラー: {e}")

        return deleted_counts

    def get_all_account_ids(self) -> List[str]:
        """DBに存在する全アカウントIDを取得"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT DISTINCT account_id FROM account_insights
                    UNION
                    SELECT DISTINCT account_key FROM media_insights
                    UNION
                    SELECT DISTINCT account_key FROM follower_history
                """)

                return [row[0] for row in cursor.fetchall() if row[0]]

        except Exception as e:
            print(f"アカウントID取得エラー: {e}")
            return []


# シングルトンインスタンス
_db_handler: Optional[DatabaseHandler] = None


def get_database_handler(db_path: str = "database/analytics.db") -> DatabaseHandler:
    """DatabaseHandlerのシングルトンインスタンスを取得"""
    global _db_handler
    if _db_handler is None:
        _db_handler = DatabaseHandler(db_path)
    return _db_handler
