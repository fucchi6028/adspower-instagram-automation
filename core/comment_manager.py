"""
コメント管理モジュール
Instagramコメントの取得・返信を管理
"""

from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any, Callable
import time
import random

from instagrapi import Client


class CommentManager:
    """コメント管理クラス"""

    def __init__(
        self,
        sheets_handler,
        grok_api=None,
        config=None
    ):
        """
        初期化

        Args:
            sheets_handler: GoogleSheetsHandlerインスタンス
            grok_api: GrokAPIインスタンス（オプション）
            config: CommentConfig（オプション）
        """
        self.sheets_handler = sheets_handler
        self.grok_api = grok_api
        self.config = config

        # インスタンス管理
        self._clients: Dict[str, Client] = {}
        self._processing_comment_ids = set()
        self._is_processing = False

    def set_grok_api(self, grok_api):
        """Grok APIを設定"""
        self.grok_api = grok_api

    def get_client(self, ig_username: str) -> Optional[Client]:
        """クライアントを取得"""
        return self._clients.get(ig_username)

    def register_client(self, ig_username: str, client: Client):
        """クライアントを登録"""
        self._clients[ig_username] = client

    def unregister_client(self, ig_username: str):
        """クライアントを登録解除"""
        if ig_username in self._clients:
            del self._clients[ig_username]

    # ========== コメント取得 ==========

    def fetch_comments_for_post(
        self,
        account_key: str,
        ig_username: str,
        media_id: str,
        post_id: str = ""
    ) -> List[Dict]:
        """
        特定の投稿のコメントを取得

        Args:
            account_key: アカウントキー
            ig_username: Instagramユーザー名
            media_id: メディアID（コードまたはPK）
            post_id: 投稿ID（スプレッドシート上のID）
        """
        if not media_id or media_id == 'unknown' or str(media_id).strip() == '':
            print(f"メディアIDが無効です (post_id: {post_id})")
            return []

        client = self.get_client(ig_username)
        if not client:
            print(f"クライアントが見つかりません: @{ig_username}")
            return []

        try:
            # メディアPKを取得
            if '/' in str(media_id):
                media_pk = client.media_pk_from_code(media_id)
            elif str(media_id).isdigit():
                media_pk = str(media_id)
            else:
                try:
                    media_pk = client.media_pk_from_code(media_id)
                    print(f"メディアコード {media_id} をPK {media_pk} に変換")
                except Exception as e:
                    print(f"メディアコード変換エラー: {e}")
                    return []

            print(f"コメント取得中... (メディアPK: {media_pk})")

            # 生のAPIリクエストでコメントを取得
            result = client.private_request(
                f"media/{media_pk}/comments/",
                params={"can_support_threading": "true"}
            )

            raw_comments = result.get('comments', [])
            print(f"取得したコメント数: {len(raw_comments)}")

            # コメントデータを整形
            formatted_comments = []
            for comment_data in raw_comments:
                try:
                    comment_id = str(comment_data.get('pk', ''))
                    commenter_username = comment_data.get('user', {}).get('username', 'unknown')
                    comment_text = comment_data.get('text', '')

                    created_at = comment_data.get('created_at')
                    if created_at:
                        received_at = datetime.fromtimestamp(created_at).strftime('%Y-%m-%d %H:%M:%S')
                    else:
                        received_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

                    formatted_comment = {
                        'comment_id': comment_id,
                        'post_id': post_id or '',
                        'account_key': account_key,
                        'ig_media_code': media_id,
                        'commenter_username': commenter_username,
                        'comment_text': comment_text,
                        'received_at': received_at,
                        'reply_status': 'PENDING',
                        'reply_text': '',
                        'reply_scheduled_time': '',
                        'replied_at': '',
                        'last_error': ''
                    }
                    formatted_comments.append(formatted_comment)
                except Exception as e:
                    print(f"コメントパースエラー: {e}")
                    continue

            return formatted_comments

        except Exception as e:
            print(f"コメント取得エラー (メディア: {media_id}): {e}")
            return []

    def fetch_comments_for_posts(
        self,
        posts: List[Dict],
        accounts: List[Dict],
        callback: Optional[Callable] = None
    ) -> Dict:
        """
        複数の投稿のコメントを取得

        Args:
            posts: 投稿情報のリスト
            accounts: アカウント情報のリスト
            callback: 進捗報告用コールバック関数
        """
        all_comments = []
        total = len(posts)
        success_count = 0
        failed_count = 0

        # アカウント情報をキーでマップ
        account_map = {acc['account_key']: acc for acc in accounts}

        for i, post in enumerate(posts, 1):
            post_id = post.get('post_id', '')
            account_key = post.get('account_key', '')
            ig_media_code = post.get('ig_media_code', '')

            if callback:
                callback(f"[{i}/{total}] {post_id} のコメントを取得中...")

            if not ig_media_code:
                if callback:
                    callback(f"  ✗ {post_id}: メディアコードがありません")
                failed_count += 1
                continue

            account_info = account_map.get(account_key)
            if not account_info:
                if callback:
                    callback(f"  ✗ {post_id}: アカウント '{account_key}' が見つかりません")
                failed_count += 1
                continue

            ig_username = account_info.get('ig_username', '')

            comments = self.fetch_comments_for_post(
                account_key=account_key,
                ig_username=ig_username,
                media_id=ig_media_code,
                post_id=post_id
            )

            if comments:
                all_comments.extend(comments)
                success_count += 1
                if callback:
                    callback(f"  ✓ {post_id}: {len(comments)}件のコメント取得")
            else:
                if callback:
                    callback(f"  - {post_id}: コメントなし")
                success_count += 1

            # APIレート制限対策
            time.sleep(2)

        return {
            'comments': all_comments,
            'total_posts': total,
            'success': success_count,
            'failed': failed_count,
            'total_comments': len(all_comments)
        }

    def fetch_and_save_comments(
        self,
        posts: List[Dict],
        accounts: List[Dict],
        callback: Optional[Callable] = None
    ) -> Dict:
        """
        コメントを取得してスプレッドシートに保存

        Args:
            posts: 投稿情報のリスト
            accounts: アカウント情報のリスト
            callback: 進捗報告用コールバック関数
        """
        # コメントを取得
        result = self.fetch_comments_for_posts(posts, accounts, callback)

        # スプレッドシートに保存
        if result['comments']:
            saved_count = self.sheets_handler.save_comments(result['comments'])
            result['saved_count'] = saved_count
            if callback:
                callback(f"✓ {saved_count}件の新規コメントを保存しました")
        else:
            result['saved_count'] = 0
            if callback:
                callback("保存するコメントはありませんでした")

        return result

    # ========== 返信生成 ==========

    def generate_replies_for_pending_comments(
        self,
        callback: Optional[Callable] = None
    ) -> Dict:
        """
        PENDINGコメントに対して返信文を生成

        Args:
            callback: 進捗報告用コールバック関数
        """
        if not self.grok_api:
            if callback:
                callback("Grok APIが設定されていません")
            return {'processed': 0, 'success': 0, 'failed': 0, 'error': 'Grok API未設定'}

        # PENDINGのコメントを取得
        pending_comments = self.sheets_handler.get_pending_comments()
        if not pending_comments:
            if callback:
                callback("返信待ちのコメントはありません")
            return {'processed': 0, 'success': 0, 'failed': 0}

        # 人物像を取得
        personas = self.sheets_handler.load_personas()
        if not personas:
            if callback:
                callback("人物像データがありません")
            return {'processed': 0, 'success': 0, 'failed': 0, 'error': '人物像未設定'}

        processed = 0
        success_count = 0
        failed_count = 0

        # 設定から遅延時間を取得
        delay_min = 5
        delay_max = 15
        if self.config:
            delay_min = getattr(self.config, 'reply_delay_min_minutes', 5)
            delay_max = getattr(self.config, 'reply_delay_max_minutes', 15)

        for comment in pending_comments:
            comment_id = comment.get('comment_id')
            account_key = comment.get('account_key')
            comment_text = comment.get('comment_text')

            processed += 1

            if callback:
                callback(f"[{processed}/{len(pending_comments)}] {comment_id} の返信を生成中...")

            # 人物像を取得
            persona = personas.get(account_key)
            if not persona:
                if callback:
                    callback(f"  ✗ {comment_id}: アカウント {account_key} の人物像が見つかりません")
                failed_count += 1
                continue

            # 返信文を生成
            result = self.grok_api.generate_reply(
                comment_text=comment_text,
                persona=persona
            )

            if result['success']:
                reply_text = result['reply_text']
                success_count += 1

                if callback:
                    callback(f"  ✓ {comment_id}: 返信生成完了 - {reply_text[:50]}...")

                # スケジュール時刻を設定
                delay_minutes = random.randint(delay_min, delay_max)
                scheduled_time = datetime.now() + timedelta(minutes=delay_minutes)

                # スプレッドシート更新
                self.sheets_handler.update_comment_with_reply(
                    comment_id,
                    reply_text=reply_text,
                    reply_scheduled_time=scheduled_time,
                    status='SCHEDULED'
                )
            else:
                failed_count += 1
                if callback:
                    callback(f"  ✗ {comment_id}: {result['error']}")

                # エラー情報を更新
                self.sheets_handler.update_comment_status(
                    comment_id, 'PENDING',
                    error_message=result['error']
                )

            # APIレート制限対策
            time.sleep(1)

        return {
            'processed': processed,
            'success': success_count,
            'failed': failed_count
        }

    # ========== 返信実行 ==========

    def reply_to_comment(
        self,
        ig_username: str,
        comment_id: str,
        media_id: str,
        reply_text: str
    ) -> Dict:
        """
        コメントに返信

        Args:
            ig_username: Instagramユーザー名
            comment_id: コメントID
            media_id: メディアID
            reply_text: 返信本文
        """
        client = self.get_client(ig_username)
        if not client:
            return {
                'success': False,
                'error': f'クライアントが見つかりません: @{ig_username}'
            }

        try:
            # メディアPKを取得
            if '/' in str(media_id):
                try:
                    media_pk = client.media_pk_from_code(media_id)
                except:
                    media_pk = media_id
            elif str(media_id).isdigit():
                media_pk = str(media_id)
            else:
                try:
                    media_pk = client.media_pk_from_code(media_id)
                except:
                    media_pk = media_id

            print(f"コメント返信中... (コメントID: {comment_id}, メディアPK: {media_pk})")

            # 生のAPIリクエストでコメントに返信
            data = {
                'comment_text': reply_text,
                'replied_to_comment_id': comment_id
            }

            client.private_request(
                f"media/{media_pk}/comment/",
                data=data,
                with_signature=False
            )

            print(f"返信成功: {reply_text}")

            return {
                'success': True,
                'replied_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'error': None
            }

        except Exception as e:
            error_message = f"返信エラー: {str(e)}"
            print(error_message)
            return {
                'success': False,
                'replied_at': None,
                'error': error_message
            }

    def process_scheduled_replies(
        self,
        accounts: List[Dict],
        callback: Optional[Callable] = None
    ) -> Dict:
        """
        スケジュール済みの返信を処理

        Args:
            accounts: アカウント情報のリスト
            callback: 進捗報告用コールバック関数
        """
        if self._is_processing:
            if callback:
                callback("既に返信処理が実行中です")
            return {
                'processed': 0,
                'success': 0,
                'failed': 0,
                'skipped_reason': 'already_processing'
            }

        self._is_processing = True

        try:
            # SCHEDULEDのコメントを取得
            scheduled_comments = self.sheets_handler.get_scheduled_comments()

            if not scheduled_comments:
                if callback:
                    callback("スケジュール済みの返信はありません")
                return {'processed': 0, 'success': 0, 'failed': 0}

            # アカウント情報をキーでマップ
            account_map = {acc['account_key']: acc for acc in accounts}

            processed = 0
            success_count = 0
            failed_count = 0
            skipped_count = 0

            current_time = datetime.now()

            for comment in scheduled_comments:
                comment_id = comment.get('comment_id')
                account_key = comment.get('account_key')
                reply_scheduled_time = comment.get('reply_scheduled_time')
                reply_text = comment.get('reply_text')
                ig_media_code = comment.get('ig_media_code')

                # 既に処理中のコメントはスキップ
                if comment_id in self._processing_comment_ids:
                    if callback:
                        callback(f"⏭ {comment_id}: 既に処理中のためスキップ")
                    skipped_count += 1
                    continue

                # スケジュール時刻をチェック
                try:
                    scheduled_dt = datetime.strptime(reply_scheduled_time, '%Y-%m-%d %H:%M:%S')
                    if scheduled_dt > current_time:
                        continue  # まだ時刻が来ていない
                except:
                    if callback:
                        callback(f"✗ {comment_id}: スケジュール時刻が不正です")
                    continue

                # 処理中リストに追加
                self._processing_comment_ids.add(comment_id)
                processed += 1

                if callback:
                    callback(f"[{processed}] {comment_id} に返信中...")

                # アカウント情報を取得
                account_info = account_map.get(account_key)
                if not account_info:
                    if callback:
                        callback(f"  ✗ {comment_id}: アカウント {account_key} が見つかりません")
                    failed_count += 1
                    self.sheets_handler.update_comment_status(
                        comment_id, 'SCHEDULED',
                        error_message=f'アカウント {account_key} が見つかりません'
                    )
                    self._processing_comment_ids.discard(comment_id)
                    continue

                ig_username = account_info.get('ig_username')

                # 返信実行
                result = self.reply_to_comment(
                    ig_username=ig_username,
                    comment_id=comment_id,
                    media_id=ig_media_code,
                    reply_text=reply_text
                )

                if result['success']:
                    success_count += 1
                    if callback:
                        callback(f"  ✓ {comment_id}: 返信完了")

                    self.sheets_handler.update_comment_status(
                        comment_id, 'REPLIED',
                        replied_at=datetime.now()
                    )
                else:
                    failed_count += 1
                    if callback:
                        callback(f"  ✗ {comment_id}: {result['error']}")

                    self.sheets_handler.update_comment_status(
                        comment_id, 'SCHEDULED',
                        error_message=result['error']
                    )

                # 処理中リストから削除
                self._processing_comment_ids.discard(comment_id)

                # APIレート制限対策
                time.sleep(random.uniform(3, 7))

            return {
                'processed': processed,
                'success': success_count,
                'failed': failed_count,
                'skipped': skipped_count
            }
        finally:
            self._is_processing = False

    # ========== 統計・管理 ==========

    def get_statistics(self) -> Dict[str, int]:
        """コメント統計情報を取得"""
        return self.sheets_handler.get_comment_statistics()

    def get_all_comments(self) -> List[Dict]:
        """全コメントを取得"""
        return self.sheets_handler.load_comments()

    def get_pending_comments(self) -> List[Dict]:
        """PENDINGコメントを取得"""
        return self.sheets_handler.get_pending_comments()

    def get_scheduled_comments(self) -> List[Dict]:
        """SCHEDULEDコメントを取得"""
        return self.sheets_handler.get_scheduled_comments()
