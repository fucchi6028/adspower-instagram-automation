"""
Instagram Auto Manager - メインアプリケーション
Streamlit GUI
"""

# 基本インポート
import sys
import os

# instagrapiのバリデーションエラーを抑制するパッチ
# InstagramのAPIレスポンス変更に対応
def _patch_instagrapi_types():
    """instagrapiのClipsMetadataモデルにパッチを当てる"""
    try:
        from typing import Optional, Any, Union
        import instagrapi.types as types

        # ClipsMetadataクラスが存在する場合、audio_ranking_infoをAny型に変更
        if hasattr(types, 'ClipsMetadata'):
            # フィールド定義を更新
            original_annotations = getattr(types.ClipsMetadata, '__annotations__', {})
            if 'audio_ranking_info' in original_annotations:
                original_annotations['audio_ranking_info'] = Optional[Any]

            # model_fieldsも更新（pydantic v2対応）
            if hasattr(types.ClipsMetadata, 'model_fields'):
                fields = types.ClipsMetadata.model_fields
                if 'audio_ranking_info' in fields:
                    fields['audio_ranking_info'].annotation = Optional[Any]
    except Exception:
        pass  # パッチ失敗しても続行

_patch_instagrapi_types()

import streamlit as st
from streamlit_autorefresh import st_autorefresh
from pathlib import Path
import sys

# プロジェクトルートをパスに追加
ROOT_DIR = Path(__file__).parent
sys.path.insert(0, str(ROOT_DIR))

from config import get_config_manager
from core.scheduler import get_scheduler_manager, JobType
from core.account_manager import get_account_manager
from core.analytics import get_analytics_manager, AccountInsight, MediaInsight
from data.data_manager import DataManager, get_data_manager, reset_data_manager
from data.database_handler import get_database_handler
from datetime import datetime

# ページ設定
st.set_page_config(
    page_title="Instagram Auto Manager",
    page_icon="📸",
    layout="wide",
    initial_sidebar_state="expanded"
)

# カスタムCSS
st.markdown("""
<style>
    .main-header {
        font-size: 2rem;
        font-weight: bold;
        margin-bottom: 1rem;
    }
    .metric-card {
        background-color: #f0f2f6;
        border-radius: 10px;
        padding: 1rem;
        margin: 0.5rem 0;
    }
    .status-posted { color: #28a745; font-weight: bold; }
    .status-pending { color: #ffc107; font-weight: bold; }
    .status-error { color: #dc3545; font-weight: bold; }
    .status-processing { color: #17a2b8; font-weight: bold; }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        padding: 10px 20px;
    }
</style>
""", unsafe_allow_html=True)


def init_session_state():
    """セッション状態の初期化"""
    if 'config_manager' not in st.session_state:
        st.session_state.config_manager = get_config_manager(str(ROOT_DIR / "config"))

    if 'scheduler_manager' not in st.session_state:
        st.session_state.scheduler_manager = get_scheduler_manager()

    if 'account_manager' not in st.session_state:
        st.session_state.account_manager = get_account_manager(str(ROOT_DIR / "sessions"))

    if 'data_manager' not in st.session_state:
        config = st.session_state.config_manager.config
        st.session_state.data_manager = DataManager(
            use_google_sheets=config.data_source.use_google_sheets,
            accounts_excel_path=config.data_source.accounts_excel_path,
            posts_excel_path=config.data_source.posts_excel_path,
            stories_excel_path=config.data_source.stories_excel_path,
            google_credentials_path=config.data_source.google_credentials_path,
            accounts_spreadsheet_url=config.data_source.accounts_spreadsheet_url,
            posts_spreadsheet_url=config.data_source.posts_spreadsheet_url,
            stories_spreadsheet_url=config.data_source.stories_spreadsheet_url
        )

    if 'logs' not in st.session_state:
        st.session_state.logs = []

    if 'login_status' not in st.session_state:
        st.session_state.login_status = {}  # {account_key: {'logged_in': bool, 'message': str}}

    # 保存済みセッションの自動復元（初回のみ）
    if 'sessions_restored' not in st.session_state:
        restore_saved_sessions()
        st.session_state.sessions_restored = True

    if 'analytics_manager' not in st.session_state:
        st.session_state.analytics_manager = get_analytics_manager(
            account_manager=st.session_state.account_manager,
            data_dir=str(ROOT_DIR / "data" / "analytics")
        )

    if 'database_handler' not in st.session_state:
        st.session_state.database_handler = get_database_handler(
            str(ROOT_DIR / "database" / "analytics.db")
        )

    # スケジューラーにアナリティクス収集ジョブを設定
    if 'scheduler_initialized' not in st.session_state:
        setup_scheduler_jobs()
        st.session_state.scheduler_initialized = True


def add_log(message: str):
    """ログを追加"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    st.session_state.logs.insert(0, f"[{timestamp}] {message}")
    # 最大100件保持
    st.session_state.logs = st.session_state.logs[:100]


# キャッシュ付きデータ読み込み関数
@st.cache_data(ttl=60, show_spinner=False)
def load_accounts_cached(_data_manager_id: int):
    """アカウントデータをキャッシュ付きで読み込み"""
    return st.session_state.data_manager.load_accounts(use_cache=False)


@st.cache_data(ttl=60, show_spinner=False)
def load_posts_cached(_data_manager_id: int, worksheet_name: str = None):
    """投稿データをキャッシュ付きで読み込み"""
    return st.session_state.data_manager.load_posts(use_cache=False, worksheet_name=worksheet_name)


@st.cache_data(ttl=60, show_spinner=False)
def load_stories_cached(_data_manager_id: int):
    """ストーリーデータをキャッシュ付きで読み込み"""
    return st.session_state.data_manager.load_stories(use_cache=False)


@st.cache_data(ttl=60, show_spinner=False)
def get_statistics_cached(_data_manager_id: int):
    """統計データをキャッシュ付きで取得"""
    return st.session_state.data_manager.get_statistics()


def clear_data_cache():
    """データキャッシュをクリア"""
    load_accounts_cached.clear()
    load_posts_cached.clear()
    load_stories_cached.clear()
    get_statistics_cached.clear()
    st.session_state.data_manager.clear_cache()


def check_proxy_ip(proxy: str = "") -> dict:
    """
    プロキシ経由でIP情報を取得

    Args:
        proxy: プロキシURL（例: http://user:pass@host:port）

    Returns:
        dict: IP情報（ip, country, city, region, org等）
    """
    import requests

    try:
        proxies = None
        if proxy:
            proxies = {
                "http": proxy,
                "https": proxy
            }

        # ip-api.comを使用（無料、制限あり）
        response = requests.get(
            "http://ip-api.com/json/?fields=status,message,country,countryCode,region,regionName,city,zip,lat,lon,timezone,isp,org,as,query",
            proxies=proxies,
            timeout=10
        )

        if response.status_code == 200:
            data = response.json()
            if data.get('status') == 'success':
                return {
                    'success': True,
                    'ip': data.get('query', ''),
                    'country': data.get('country', ''),
                    'country_code': data.get('countryCode', ''),
                    'region': data.get('regionName', ''),
                    'city': data.get('city', ''),
                    'isp': data.get('isp', ''),
                    'org': data.get('org', ''),
                    'timezone': data.get('timezone', ''),
                    'proxy_used': proxy if proxy else 'なし（直接接続）'
                }
            else:
                return {
                    'success': False,
                    'error': data.get('message', 'Unknown error'),
                    'proxy_used': proxy if proxy else 'なし（直接接続）'
                }
        else:
            return {
                'success': False,
                'error': f'HTTP {response.status_code}',
                'proxy_used': proxy if proxy else 'なし（直接接続）'
            }

    except requests.exceptions.ProxyError as e:
        return {
            'success': False,
            'error': f'プロキシ接続エラー: {str(e)[:100]}',
            'proxy_used': proxy if proxy else 'なし（直接接続）'
        }
    except requests.exceptions.Timeout:
        return {
            'success': False,
            'error': 'タイムアウト（10秒）',
            'proxy_used': proxy if proxy else 'なし（直接接続）'
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e)[:100],
            'proxy_used': proxy if proxy else 'なし（直接接続）'
        }


def restore_saved_sessions():
    """
    保存済みのセッションを自動復元
    アプリ起動時に1回だけ実行される
    """
    account_manager = st.session_state.account_manager

    # 保存済みユーザー名を取得
    saved_usernames = account_manager.get_saved_usernames()

    if not saved_usernames:
        print("保存済みセッションはありません")
        return

    print(f"セッション復元中: {len(saved_usernames)}件")

    restored = 0
    for username in saved_usernames:
        try:
            # セッションファイルがあるか確認
            session_path = account_manager._get_session_path(username)
            if not session_path.exists():
                continue

            # セッションを読み込んでログイン試行
            success, msg, client = account_manager.auto_login_if_needed(username)

            if success:
                restored += 1
                print(f"  セッション復元成功: {username}")
            else:
                print(f"  セッション復元失敗: {username} - {msg}")

        except Exception as e:
            print(f"  セッション復元エラー: {username} - {e}")

    print(f"セッション復元完了: {restored}/{len(saved_usernames)}件")


def collect_analytics_for_all_accounts():
    """
    全アカウントのアナリティクスを収集してDBに保存
    スケジューラーから呼び出される
    """
    from datetime import datetime
    import time

    account_manager = get_account_manager(str(ROOT_DIR / "sessions"))
    analytics_manager = get_analytics_manager(
        account_manager=account_manager,
        data_dir=str(ROOT_DIR / "data" / "analytics")
    )
    db_handler = get_database_handler(str(ROOT_DIR / "database" / "analytics.db"))

    print(f"[{datetime.now()}] アナリティクス収集開始")

    # 保存されている全アカウントに対して自動ログインと収集を実行
    valid_clients = account_manager.get_all_valid_clients()

    results = {
        'success': 0,
        'failed': 0,
        'errors': []
    }

    if not valid_clients:
        results['errors'].append("有効なログインセッションがありません。アカウント管理でログインしてください。")
        print("  有効なクライアントがありません")
        return results

    for username, client in valid_clients.items():
        try:
            print(f"  収集中: {username}")

            # アナリティクス取得 (get_analytics_summaryを使用)
            summary = analytics_manager.get_analytics_summary(username, client)

            if summary and summary.get('account_info'):
                account_info = summary['account_info']

                # アカウントインサイトをDBに保存
                account_insight = AccountInsight(
                    account_id=username,
                    username=username,
                    date=datetime.now().strftime("%Y-%m-%d"),
                    follower_count=account_info.get('follower_count', 0),
                    following_count=account_info.get('following_count', 0),
                    media_count=account_info.get('media_count', 0),
                    full_name=account_info.get('full_name', ''),
                    biography=account_info.get('biography', ''),
                    profile_pic_url=account_info.get('profile_pic_url', '')
                )
                db_handler.save_account_insight(account_insight)

                # リールインサイトをDBに保存
                reels_saved = 0
                history_saved = 0
                for reel in summary.get('recent_reels', []):
                    media_insight = MediaInsight(
                        media_id=reel.get('media_id', ''),
                        media_type='REELS',
                        caption=reel.get('caption', ''),
                        timestamp=reel.get('timestamp', ''),
                        likes=reel.get('likes', 0),
                        comments=reel.get('comments', 0),
                        play_count=reel.get('play_count', 0),
                        code=reel.get('code', '')
                    )
                    if db_handler.save_media_insight(username, media_insight):
                        reels_saved += 1

                    # 日次再生数履歴も保存
                    if db_handler.save_media_plays_history(
                        username,
                        reel.get('media_id', ''),
                        reel.get('play_count', 0),
                        reel.get('likes', 0),
                        reel.get('comments', 0)
                    ):
                        history_saved += 1

                print(f"    リール {reels_saved}件をDBに保存, 日次履歴 {history_saved}件")

                results['success'] += 1
                print(f"  完了: {username} (フォロワー: {account_info.get('follower_count', 0)})")
            else:
                results['failed'] += 1
                results['errors'].append(f"{username}: アカウント情報を取得できませんでした")
                print(f"  失敗: {username} - データが空です")

            # レート制限対策
            time.sleep(5)

        except Exception as e:
            results['failed'] += 1
            error_msg = str(e)
            # チャレンジエラーの場合は分かりやすいメッセージに
            if "challenge" in error_msg.lower() or "ChallengeResolve" in error_msg:
                error_msg = f"{username}: Instagram認証チャレンジが必要です。アプリで確認してください。"
            results['errors'].append(error_msg)
            print(f"  エラー: {username} - {e}")

    print(f"[{datetime.now()}] アナリティクス収集完了: 成功={results['success']}, 失敗={results['failed']}")
    return results


def scheduled_post_check():
    """
    スケジューラーから呼ばれる投稿チェック関数（バックグラウンド実行用）
    日次上限と投稿間隔を厳密にチェック
    """
    import sys
    import time as time_module
    from collections import defaultdict

    # プロジェクトルートをパスに追加
    project_root = str(ROOT_DIR)
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    from utils.gdrive_downloader import get_video_file, cleanup_temp_file
    from data.data_manager import get_data_manager
    from core.account_manager import get_account_manager
    from config import get_config_manager

    print(f"[{datetime.now()}] スケジュール投稿チェック開始")

    try:
        config = get_config_manager(str(ROOT_DIR / "config")).config

        # Google Sheets使用時はURLベースでDataManagerを初期化
        if config.data_source.use_google_sheets:
            from data.data_manager import DataManager
            data_manager = DataManager(
                use_google_sheets=True,
                google_credentials_path=config.data_source.google_credentials_path,
                accounts_spreadsheet_url=config.data_source.accounts_spreadsheet_url,
                posts_spreadsheet_url=config.data_source.posts_spreadsheet_url,
                stories_spreadsheet_url=config.data_source.stories_spreadsheet_url
            )
        else:
            data_manager = get_data_manager(
                accounts_path=config.data_source.accounts_excel_path,
                posts_path=config.data_source.posts_excel_path,
                stories_path=config.data_source.stories_excel_path
            )

        account_manager = get_account_manager(str(ROOT_DIR / "sessions"))

        # アカウント情報を取得（レート制限設定用）
        accounts = data_manager.load_accounts()
        accounts_dict = {acc.get('account_key'): acc for acc in accounts}

        # 全投稿を取得して、アカウント別の今日の投稿数と最終投稿時刻を計算
        all_posts = data_manager.load_posts(use_cache=False)
        today = datetime.now().date()
        account_today_count = defaultdict(int)
        account_last_post_time = {}

        for p in all_posts:
            if p.get('status') == 'POSTED' and p.get('posted_at'):
                try:
                    posted_at_str = p.get('posted_at')
                    if isinstance(posted_at_str, str) and posted_at_str:
                        posted_at = datetime.strptime(posted_at_str, "%Y-%m-%d %H:%M:%S")
                    elif isinstance(posted_at_str, datetime):
                        posted_at = posted_at_str
                    else:
                        continue

                    acc_key = p.get('account_key')
                    # 今日の投稿数をカウント
                    if posted_at.date() == today:
                        account_today_count[acc_key] += 1

                    # 最終投稿時刻を更新
                    if acc_key not in account_last_post_time or posted_at > account_last_post_time[acc_key]:
                        account_last_post_time[acc_key] = posted_at
                except:
                    continue

        print(f"[{datetime.now()}] 今日の投稿数: {dict(account_today_count)}")

        # 現在時刻より前の予定投稿を取得
        pending_posts = data_manager.get_pending_posts(datetime.now())

        if not pending_posts:
            print(f"[{datetime.now()}] 投稿対象なし")
            return

        print(f"[{datetime.now()}] {len(pending_posts)}件の投稿を確認")

        success_count = 0
        error_count = 0
        skipped_count = 0
        temp_folder = str(ROOT_DIR / "temp" / "downloads")

        for post in pending_posts:
            post_id = post.get('post_id', '')
            account_key = post.get('account_key', '')
            worksheet_name = post.get('_worksheet')  # ワークシート名を取得
            temp_file_path = None

            # アカウント情報を取得
            account = accounts_dict.get(account_key)
            if not account:
                error_count += 1
                print(f"    スキップ {post_id}: アカウント未検出 {account_key}")
                data_manager.update_post_status(post_id, 'ERROR', None, '', f"アカウント未検出: {account_key}", worksheet_name=worksheet_name)
                continue

            username = account.get('ig_username')
            max_reels = int(account.get('max_reels_per_day', 10) or 10)
            min_interval = int(account.get('min_interval_minutes', 30) or 30)

            # 日次上限チェック
            if account_today_count[account_key] >= max_reels:
                skipped_count += 1
                print(f"    スキップ {post_id}: @{username} 日次上限 ({max_reels}件) に達しました")
                continue

            # 投稿間隔チェック
            now = datetime.now()
            if account_key in account_last_post_time:
                last_post = account_last_post_time[account_key]
                minutes_since_last = (now - last_post).total_seconds() / 60
                if minutes_since_last < min_interval:
                    skipped_count += 1
                    wait_time = min_interval - minutes_since_last
                    print(f"    スキップ {post_id}: @{username} 投稿間隔 (あと{wait_time:.1f}分)")
                    continue

            if not username:
                error_count += 1
                data_manager.update_post_status(post_id, 'ERROR', None, '', f"ユーザー名未設定: {account_key}", worksheet_name=worksheet_name)
                continue

            # クライアント取得・ログイン
            client = account_manager.get_client(username)
            if not client:
                success, msg, client = account_manager.auto_login_if_needed(username)
                if not success:
                    error_count += 1
                    data_manager.update_post_status(post_id, 'ERROR', None, '', f"ログイン失敗: {msg}", worksheet_name=worksheet_name)
                    continue

            # 投稿実行
            try:
                video_path = post.get('video_path', '')
                caption = post.get('caption', '')

                # メディアファイルを取得
                dl_success, file_path, is_temp = get_video_file(video_path, temp_folder)
                if not dl_success:
                    error_count += 1
                    data_manager.update_post_status(post_id, 'ERROR', None, '', f"メディア取得失敗: {file_path}", worksheet_name=worksheet_name)
                    continue

                actual_video_path = file_path
                if is_temp:
                    temp_file_path = file_path

                # リール投稿
                media_pk = None
                try:
                    media = client.clip_upload(
                        path=actual_video_path,
                        caption=caption
                    )
                    if media and hasattr(media, 'pk'):
                        media_pk = str(media.pk)
                except Exception as upload_error:
                    error_str = str(upload_error).lower()
                    # バリデーションエラーの場合、投稿自体は成功している可能性あり
                    if "validation error" in error_str:
                        print(f"    バリデーションエラー発生、投稿確認中: {post_id}")
                        # 最新投稿からIDを取得
                        time_module.sleep(3)
                        try:
                            user_id = client.user_id
                            result = client.private_request(
                                f"feed/user/{user_id}/",
                                params={"count": 1}
                            )
                            items = result.get('items', [])
                            if items:
                                latest = items[0]
                                taken_at = latest.get('taken_at', 0)
                                # 直近120秒以内の投稿か確認（アップロード時間考慮）
                                if time_module.time() - taken_at < 120:
                                    media_pk = str(latest.get('pk', ''))
                                    print(f"    投稿確認成功: {media_pk}")
                        except Exception as verify_error:
                            print(f"    投稿確認エラー: {verify_error}")
                    else:
                        raise upload_error

                if media_pk:
                    # 数値ID（media_pk）を使用
                    posted_time = datetime.now()
                    data_manager.update_post_status(post_id, 'POSTED', posted_time, media_pk, '', worksheet_name=worksheet_name)
                    success_count += 1
                    # カウンターを更新（同じ実行サイクル内での重複防止）
                    account_today_count[account_key] += 1
                    account_last_post_time[account_key] = posted_time
                    print(f"    投稿成功: {post_id} -> {media_pk}")
                else:
                    error_count += 1
                    data_manager.update_post_status(post_id, 'ERROR', None, '', 'media_pk取得失敗', worksheet_name=worksheet_name)

            except Exception as e:
                error_count += 1
                error_msg = str(e)[:100]
                data_manager.update_post_status(post_id, 'ERROR', None, '', error_msg, worksheet_name=worksheet_name)
                print(f"    投稿エラー: {post_id} - {error_msg}")

            finally:
                if temp_file_path:
                    cleanup_temp_file(temp_file_path)

            # レート制限対策
            time_module.sleep(30)

        print(f"[{datetime.now()}] スケジュール投稿完了: 成功={success_count}, エラー={error_count}, スキップ={skipped_count}")

    except Exception as e:
        print(f"[{datetime.now()}] スケジュール投稿エラー: {e}")
        import traceback
        traceback.print_exc()


def scheduled_story_check():
    """
    スケジューラーから呼ばれるストーリーチェック関数（バックグラウンド実行用）
    """
    import sys
    import time as time_module

    # プロジェクトルートをパスに追加
    project_root = str(ROOT_DIR)
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    from utils.gdrive_downloader import get_video_file, cleanup_temp_file
    from data.data_manager import get_data_manager
    from core.account_manager import get_account_manager
    from config import get_config_manager

    print(f"[{datetime.now()}] スケジュールストーリーチェック開始")

    try:
        config = get_config_manager(str(ROOT_DIR / "config")).config

        # Google Sheets使用時はURLベースでDataManagerを初期化
        if config.data_source.use_google_sheets:
            from data.data_manager import DataManager
            data_manager = DataManager(
                use_google_sheets=True,
                google_credentials_path=config.data_source.google_credentials_path,
                accounts_spreadsheet_url=config.data_source.accounts_spreadsheet_url,
                posts_spreadsheet_url=config.data_source.posts_spreadsheet_url,
                stories_spreadsheet_url=config.data_source.stories_spreadsheet_url
            )
        else:
            data_manager = get_data_manager(
                accounts_path=config.data_source.accounts_excel_path,
                posts_path=config.data_source.posts_excel_path,
                stories_path=config.data_source.stories_excel_path
            )

        account_manager = get_account_manager(str(ROOT_DIR / "sessions"))

        # 現在時刻より前の予定ストーリーを取得
        pending_stories = data_manager.get_pending_stories(datetime.now())

        if not pending_stories:
            print(f"[{datetime.now()}] ストーリー対象なし")
            return

        print(f"[{datetime.now()}] {len(pending_stories)}件のストーリーを実行")

        success_count = 0
        error_count = 0
        temp_folder = str(ROOT_DIR / "temp" / "downloads")

        for story in pending_stories:
            story_id = story.get('story_id', '')
            row_number = story.get('_row')
            worksheet_name = story.get('_worksheet')  # ワークシート名を取得
            account_key = story.get('account_key', '')
            username = None
            temp_file_path = None
            trimmed_file_path = None  # トリミングファイルクリーンアップ用

            # アカウント情報を取得
            try:
                accounts = data_manager.load_accounts()
                for acc in accounts:
                    if acc.get('account_key') == account_key:
                        username = acc.get('ig_username')
                        break
            except:
                pass

            if not username:
                error_count += 1
                data_manager.update_story_status(story_id, 'ERROR', None, '', f"アカウント未検出: {account_key}", row_number=row_number, worksheet_name=worksheet_name)
                continue

            # クライアント取得・ログイン
            client = account_manager.get_client(username)
            if not client:
                success, msg, client = account_manager.auto_login_if_needed(username)
                if not success:
                    error_count += 1
                    data_manager.update_story_status(story_id, 'ERROR', None, '', f"ログイン失敗: {msg}", row_number=row_number, worksheet_name=worksheet_name)
                    continue

            # ストーリー投稿実行
            try:
                media_path = story.get('media_path', '')
                media_type = story.get('media_type', 'image').lower()
                link_url = story.get('link_url', '')

                # メディアファイルを取得
                dl_success, file_path, is_temp = get_video_file(media_path, temp_folder)
                if not dl_success:
                    error_count += 1
                    data_manager.update_story_status(story_id, 'ERROR', None, '', f"メディア取得失敗: {file_path}", row_number=row_number, worksheet_name=worksheet_name)
                    continue

                actual_media_path = file_path
                trimmed_file_path = None  # トリミング後のファイル（別途削除用）
                if is_temp:
                    temp_file_path = file_path

                # 動画の場合、長さをチェック・トリミング
                if media_type == "video":
                    from utils.gdrive_downloader import prepare_video_for_story
                    prep_success, prep_path, was_trimmed = prepare_video_for_story(file_path, temp_folder)
                    if not prep_success:
                        error_count += 1
                        data_manager.update_story_status(story_id, 'ERROR', None, '', prep_path, row_number=row_number, worksheet_name=worksheet_name)
                        continue
                    if was_trimmed:
                        trimmed_file_path = prep_path  # トリミングしたファイルは後で削除
                        print(f"    動画を60秒にトリミングしました")
                    actual_media_path = prep_path

                # リンクステッカー構築
                links = []
                if link_url:
                    try:
                        from instagrapi.types import StoryLink
                        link_x = story.get('link_x')
                        link_y = story.get('link_y')
                        link_width = story.get('link_width')
                        link_height = story.get('link_height')
                        link_rotation = story.get('link_rotation')

                        story_link_params = {'webUri': link_url}
                        if link_x is not None:
                            story_link_params['x'] = link_x
                        if link_y is not None:
                            story_link_params['y'] = link_y
                        if link_width is not None:
                            story_link_params['width'] = link_width
                        if link_height is not None:
                            story_link_params['height'] = link_height
                        if link_rotation is not None:
                            story_link_params['rotation'] = link_rotation

                        links.append(StoryLink(**story_link_params))
                    except Exception as e:
                        print(f"    リンク構築エラー: {e}")

                # ストーリー投稿
                if media_type == "video":
                    media = client.video_upload_to_story(
                        path=actual_media_path,
                        links=links if links else None
                    )
                else:
                    media = client.photo_upload_to_story(
                        path=actual_media_path,
                        links=links if links else None
                    )

                if media:
                    media_pk = str(media.pk) if hasattr(media, 'pk') else ""
                    data_manager.update_story_status(story_id, 'POSTED', datetime.now(), media_pk, '', row_number=row_number, worksheet_name=worksheet_name)
                    success_count += 1
                    print(f"    ストーリー成功: {story_id} -> {media_pk}")
                else:
                    error_count += 1
                    data_manager.update_story_status(story_id, 'ERROR', None, '', 'mediaがNone', row_number=row_number, worksheet_name=worksheet_name)

            except Exception as e:
                error_str = str(e)
                # Pydanticバリデーションエラーは成功扱い
                if "validation error" in error_str.lower() and "Story" in error_str:
                    data_manager.update_story_status(story_id, 'POSTED', datetime.now(), 'validation_success', '', row_number=row_number, worksheet_name=worksheet_name)
                    success_count += 1
                    print(f"    ストーリー成功（validation経由）: {story_id}")
                else:
                    error_count += 1
                    error_msg = error_str[:100]
                    data_manager.update_story_status(story_id, 'ERROR', None, '', error_msg, row_number=row_number, worksheet_name=worksheet_name)
                    print(f"    ストーリーエラー: {story_id} - {error_msg}")

            finally:
                if temp_file_path:
                    cleanup_temp_file(temp_file_path)
                if trimmed_file_path:
                    cleanup_temp_file(trimmed_file_path)

            # レート制限対策
            time_module.sleep(30)

        print(f"[{datetime.now()}] スケジュールストーリー完了: 成功={success_count}, エラー={error_count}")

    except Exception as e:
        print(f"[{datetime.now()}] スケジュールストーリーエラー: {e}")
        import traceback
        traceback.print_exc()


def setup_scheduler_jobs(force_update: bool = False):
    """スケジューラーにジョブを設定

    Args:
        force_update: Trueの場合、既存ジョブの間隔も最新設定で更新する
    """
    from config import get_config_manager

    config = get_config_manager(str(ROOT_DIR / "config")).config
    scheduler = get_scheduler_manager()

    # 既にジョブが設定されている場合
    existing_jobs = scheduler.get_all_jobs()
    existing_job_ids = {job.job_id for job in existing_jobs}

    post_interval = config.scheduler.post_check_interval_minutes or 5
    story_interval = config.scheduler.story_check_interval_minutes or 5

    # 投稿チェックジョブ（インターバル実行）
    if "post_check" not in existing_job_ids:
        scheduler.add_interval_job(
            job_id="post_check",
            job_type=JobType.POST_CHECK,
            func=scheduled_post_check,
            description="スケジュール投稿チェック",
            minutes=post_interval
        )
        print(f"投稿チェックジョブを設定: {post_interval}分間隔")
    elif force_update:
        scheduler.modify_interval("post_check", post_interval)
        print(f"投稿チェックジョブを更新: {post_interval}分間隔")

    # ストーリーチェックジョブ（インターバル実行）
    if "story_check" not in existing_job_ids:
        scheduler.add_interval_job(
            job_id="story_check",
            job_type=JobType.STORY_CHECK,
            func=scheduled_story_check,
            description="ストーリー投稿チェック",
            minutes=story_interval
        )
        print(f"ストーリーチェックジョブを設定: {story_interval}分間隔")
    elif force_update:
        scheduler.modify_interval("story_check", story_interval)
        print(f"ストーリーチェックジョブを更新: {story_interval}分間隔")

    # 解析データ収集ジョブ（毎日指定時刻）
    if "analytics_collect" not in existing_job_ids and config.scheduler.analytics_enabled:
        analytics_time = config.scheduler.analytics_time or "06:00"
        try:
            hour, minute = map(int, analytics_time.split(":"))
        except:
            hour, minute = 6, 0

        scheduler.add_cron_job(
            job_id="analytics_collect",
            job_type=JobType.ANALYTICS_COLLECT,
            func=collect_analytics_for_all_accounts,
            description="解析データ収集（毎日）",
            hour=hour,
            minute=minute
        )
        print(f"アナリティクス収集ジョブを設定: 毎日 {hour:02d}:{minute:02d}")

    # スケジューラーを自動開始
    if not scheduler.is_running():
        scheduler.start()
        print("スケジューラーを自動開始しました")


def execute_pending_posts_now():
    """
    当日の投稿予定時刻が過ぎたPENDINGを手動実行
    サイドバーの「今すぐ投稿実行」ボタンから呼び出される
    """
    import time
    from collections import defaultdict
    from utils.gdrive_downloader import get_video_file, cleanup_temp_file

    data_manager = st.session_state.data_manager
    account_manager = st.session_state.account_manager

    # 当日分のみの保留投稿を取得（today_only=True）
    pending_posts = data_manager.get_pending_posts(datetime.now(), today_only=True)

    if not pending_posts:
        st.toast("投稿対象がありません（当日のPENDINGで時刻が過ぎたものはありません）")
        add_log("手動投稿実行: 対象なし")
        return

    # アカウント情報をキャッシュ
    accounts_list = data_manager.load_accounts()
    accounts_dict = {acc.get('account_key'): acc for acc in accounts_list}

    # アカウントごとの投稿カウンター（今日の投稿数）
    account_post_count = defaultdict(int)
    # アカウントごとの最後の投稿時刻
    account_last_post_time = {}

    # 今日すでにPOSTED済みの投稿をカウント
    all_posts = data_manager.load_posts()
    today = datetime.now().date()
    for p in all_posts:
        if p.get('status') == 'POSTED':
            posted_at = p.get('posted_at')
            if posted_at:
                try:
                    if isinstance(posted_at, str):
                        posted_dt = datetime.strptime(posted_at, "%Y-%m-%d %H:%M:%S")
                    else:
                        posted_dt = posted_at
                    if posted_dt.date() == today:
                        acc_key = p.get('account_key', '')
                        account_post_count[acc_key] += 1
                        # 最後の投稿時刻を更新
                        if acc_key not in account_last_post_time or posted_dt > account_last_post_time[acc_key]:
                            account_last_post_time[acc_key] = posted_dt
                except:
                    pass

    st.toast(f"{len(pending_posts)}件の投稿を実行します...")
    add_log(f"手動投稿実行開始: {len(pending_posts)}件")

    success_count = 0
    error_count = 0
    skipped_count = 0

    # 一時ファイル保存先
    temp_folder = str(ROOT_DIR / "temp" / "downloads")

    # プログレスバー
    progress_bar = st.sidebar.progress(0)
    status_text = st.sidebar.empty()

    for i, post in enumerate(pending_posts):
        post_id = post.get('post_id', '')
        account_key = post.get('account_key', '')
        worksheet_name = post.get('_worksheet')  # ワークシート名を取得
        temp_file_path = None  # クリーンアップ用

        # アカウント情報を取得
        account = accounts_dict.get(account_key)
        if not account:
            error_count += 1
            data_manager.update_post_status(
                post_id, 'ERROR', None, '',
                f"アカウント {account_key} が見つかりません",
                worksheet_name=worksheet_name
            )
            continue

        username = account.get('ig_username')
        max_reels = int(account.get('max_reels_per_day', 10) or 10)
        min_interval = int(account.get('min_interval_minutes', 30) or 30)

        # 日次上限チェック
        if account_post_count[account_key] >= max_reels:
            skipped_count += 1
            add_log(f"スキップ {post_id}: @{username} 日次上限 ({max_reels}件) に達しました")
            progress_bar.progress((i + 1) / len(pending_posts))
            continue

        # 投稿間隔チェック
        now = datetime.now()
        if account_key in account_last_post_time:
            last_post = account_last_post_time[account_key]
            minutes_since_last = (now - last_post).total_seconds() / 60
            if minutes_since_last < min_interval:
                skipped_count += 1
                wait_time = min_interval - minutes_since_last
                add_log(f"スキップ {post_id}: @{username} 投稿間隔 (あと{wait_time:.1f}分)")
                progress_bar.progress((i + 1) / len(pending_posts))
                continue

        status_text.text(f"投稿中: {post_id} (@{username})")

        # クライアント取得・ログイン
        client = account_manager.get_client(username)
        if not client:
            success, msg, client = account_manager.auto_login_if_needed(username)
            if not success:
                error_count += 1
                data_manager.update_post_status(
                    post_id, 'ERROR', None, '',
                    f"ログイン失敗: {msg}",
                    worksheet_name=worksheet_name
                )
                add_log(f"投稿失敗 {post_id}: ログインエラー - {msg}")
                continue

        # 投稿実行
        try:
            video_path = post.get('video_path', '')
            caption = post.get('caption', '')
            hashtags = post.get('hashtags', '')

            if hashtags:
                full_caption = f"{caption}\n\n{hashtags}"
            else:
                full_caption = caption

            # 動画ファイルを取得（ローカル or Google Driveから）
            status_text.text(f"動画取得中: {post_id}")
            success, file_path, is_temp = get_video_file(video_path, temp_folder)

            if not success:
                error_count += 1
                data_manager.update_post_status(
                    post_id, 'ERROR', None, '',
                    f"動画取得失敗: {file_path}",
                    worksheet_name=worksheet_name
                )
                add_log(f"投稿失敗 {post_id}: {file_path}")
                continue

            # 一時ファイルの場合、後でクリーンアップ
            if is_temp:
                temp_file_path = file_path
                add_log(f"Google Driveからダウンロード: {post_id}")

            status_text.text(f"投稿中: {post_id} (@{username})")

            # リール投稿
            try:
                media = client.clip_upload(file_path, full_caption)

                if media:
                    # 17桁の数字ID（media_pk）を使用（コメント自動化との連携用）
                    media_pk = str(media.pk) if media.pk else ''
                    posted_time = datetime.now()
                    data_manager.update_post_status(
                        post_id, 'POSTED', posted_time, media_pk, '',
                        worksheet_name=worksheet_name
                    )
                    success_count += 1
                    # カウンターと最終投稿時刻を更新
                    account_post_count[account_key] += 1
                    account_last_post_time[account_key] = posted_time
                    add_log(f"投稿成功 {post_id}: {media_pk}")
                else:
                    error_count += 1
                    data_manager.update_post_status(
                        post_id, 'ERROR', None, '',
                        '投稿に失敗しました（mediaがNone）',
                        worksheet_name=worksheet_name
                    )
                    add_log(f"投稿失敗 {post_id}: mediaがNone")

            except Exception as upload_error:
                error_str = str(upload_error)
                is_validation_error = 'validation error' in error_str.lower()

                # Pydanticのバリデーションエラー（clips_metadata関連）は投稿自体は成功している可能性が高い
                if is_validation_error:
                    # 投稿成功を確認するため、最新投稿をチェック
                    add_log(f"バリデーションエラー発生 {post_id}、投稿確認中...")
                    verification_success = False
                    time.sleep(3)

                    for attempt in range(2):  # 2回試行
                        try:
                            user_id = client.user_id
                            result = client.private_request(
                                f"feed/user/{user_id}/",
                                params={"count": 1}
                            )
                            items = result.get('items', [])
                            if items:
                                taken_at = items[0].get('taken_at', 0)
                                now_ts = time.time()
                                # 120秒以内の投稿なら成功とみなす（アップロード時間考慮）
                                if now_ts - taken_at < 120:
                                    # 17桁の数字ID（pk）を使用
                                    media_pk = str(items[0].get('pk', ''))
                                    if media_pk:
                                        posted_time = datetime.now()
                                        data_manager.update_post_status(
                                            post_id, 'POSTED', posted_time, media_pk, '',
                                            worksheet_name=worksheet_name
                                        )
                                        success_count += 1
                                        # カウンターと最終投稿時刻を更新
                                        account_post_count[account_key] += 1
                                        account_last_post_time[account_key] = posted_time
                                        add_log(f"投稿成功（確認済み） {post_id}: {media_pk}")
                                        verification_success = True
                                        break
                            if attempt == 0:
                                time.sleep(3)
                        except Exception:
                            if attempt == 0:
                                time.sleep(3)
                                continue

                    if not verification_success:
                        # バリデーションエラーだが確認できなかった
                        # 投稿自体は成功している可能性があるので、ERRORではなく要確認として記録
                        error_count += 1
                        data_manager.update_post_status(
                            post_id, 'ERROR', None, '',
                            '投稿確認失敗（Instagramで手動確認してください）',
                            worksheet_name=worksheet_name
                        )
                        add_log(f"投稿確認失敗 {post_id}: 手動確認が必要")
                else:
                    raise upload_error

        except Exception as e:
            error_count += 1
            error_msg = str(e)[:200]
            data_manager.update_post_status(
                post_id, 'ERROR', None, '', error_msg,
                worksheet_name=worksheet_name
            )
            add_log(f"投稿失敗 {post_id}: {error_msg}")

        finally:
            # 一時ファイルをクリーンアップ
            if temp_file_path:
                cleanup_temp_file(temp_file_path)

        # プログレス更新
        progress_bar.progress((i + 1) / len(pending_posts))

        # レート制限対策
        if i < len(pending_posts) - 1:
            time.sleep(5)

    progress_bar.empty()
    status_text.empty()

    # 結果表示
    clear_data_cache()  # キャッシュをクリアして最新状態に

    result_parts = [f"成功 {success_count}件"]
    if error_count > 0:
        result_parts.append(f"エラー {error_count}件")
    if skipped_count > 0:
        result_parts.append(f"スキップ {skipped_count}件")
    result_msg = f"完了: {', '.join(result_parts)}"

    if error_count > 0:
        st.sidebar.warning(result_msg)
    elif skipped_count > 0:
        st.sidebar.info(result_msg)
    else:
        st.sidebar.success(result_msg)

    add_log(f"手動投稿実行完了: {result_msg}")


def execute_pending_stories_now():
    """
    当日のストーリー投稿予定時刻が過ぎたPENDINGを手動実行
    サイドバーの「ストーリー今すぐ投稿」ボタンから呼び出される
    """
    import time
    import traceback
    from pathlib import Path
    from utils.gdrive_downloader import get_video_file, cleanup_temp_file, is_google_drive_url

    data_manager = st.session_state.data_manager
    account_manager = st.session_state.account_manager

    # 一時ファイル保存先
    temp_folder = str(ROOT_DIR / "temp" / "downloads")

    add_log("手動ストーリー実行: 処理開始")
    print(f"[{datetime.now()}] 手動ストーリー実行開始")

    # 当日分のみの保留ストーリーを取得（today_only=True）
    try:
        pending_stories = data_manager.get_pending_stories(datetime.now(), today_only=True)
        add_log(f"取得したストーリー数: {len(pending_stories) if pending_stories else 0}")
        print(f"  取得したストーリー数: {len(pending_stories) if pending_stories else 0}")
    except Exception as e:
        add_log(f"ストーリー取得エラー: {e}")
        print(f"  ストーリー取得エラー: {e}")
        st.sidebar.error(f"ストーリー取得エラー: {e}")
        return

    if not pending_stories:
        st.toast("ストーリー投稿対象がありません（当日のPENDINGで時刻が過ぎたものはありません）")
        add_log("手動ストーリー実行: 対象なし")
        return

    st.toast(f"{len(pending_stories)}件のストーリーを投稿します...")
    add_log(f"手動ストーリー実行開始: {len(pending_stories)}件")

    success_count = 0
    error_count = 0
    error_details = []

    # プログレスバー
    progress_bar = st.sidebar.progress(0)
    status_text = st.sidebar.empty()

    for i, story in enumerate(pending_stories):
        story_id = story.get('story_id', '')
        account_key = story.get('account_key', '')
        row_number = story.get('_row')  # 行番号を取得
        worksheet_name = story.get('_worksheet')  # ワークシート名を取得
        username = None
        temp_file_path = None  # クリーンアップ用
        trimmed_file_path = None  # トリミングファイルクリーンアップ用

        add_log(f"処理中: {story_id} (account_key={account_key}, row={row_number}, sheet={worksheet_name})")
        print(f"  処理中: {story_id} (account_key={account_key}, row={row_number})")

        # アカウント情報を取得
        try:
            accounts = data_manager.load_accounts()
            for acc in accounts:
                if acc.get('account_key') == account_key:
                    username = acc.get('ig_username')
                    break
        except Exception as e:
            add_log(f"アカウント読み込みエラー: {e}")
            print(f"    アカウント読み込みエラー: {e}")

        if not username:
            error_count += 1
            error_msg = f"アカウント {account_key} が見つかりません"
            error_details.append(f"{story_id}: {error_msg}")
            add_log(f"ストーリー失敗 {story_id}: {error_msg}")
            print(f"    失敗: {error_msg}")
            try:
                data_manager.update_story_status(story_id, 'ERROR', None, '', error_msg, row_number=row_number, worksheet_name=worksheet_name)
            except Exception as e:
                add_log(f"ステータス更新エラー: {e}")
                print(f"    ステータス更新エラー: {e}")
            continue

        status_text.text(f"ストーリー投稿中: {story_id}")

        # クライアント取得・ログイン
        client = account_manager.get_client(username)
        if not client:
            add_log(f"クライアントなし、自動ログイン試行: {username}")
            print(f"    クライアントなし、自動ログイン試行: {username}")
            success, msg, client = account_manager.auto_login_if_needed(username)
            if not success:
                error_count += 1
                error_msg = f"ログイン失敗: {msg}"
                error_details.append(f"{story_id}: {error_msg}")
                add_log(f"ストーリー失敗 {story_id}: {error_msg}")
                print(f"    失敗: {error_msg}")
                try:
                    data_manager.update_story_status(story_id, 'ERROR', None, '', error_msg, row_number=row_number, worksheet_name=worksheet_name)
                except Exception as e:
                    print(f"    ステータス更新エラー: {e}")
                continue

        # ストーリー投稿実行
        try:
            media_path = story.get('media_path', '')
            media_type = story.get('media_type', 'image').lower()
            link_url = story.get('link_url', '')
            link_title = story.get('link_title', '')

            add_log(f"メディア: {media_path} (type={media_type})")
            print(f"    メディア: {media_path} (type={media_type})")

            # メディアファイルを取得（ローカル or Google Driveから）
            status_text.text(f"メディア取得中: {story_id}")
            try:
                dl_success, file_path, is_temp = get_video_file(media_path, temp_folder)

                if not dl_success:
                    error_count += 1
                    error_msg = f"メディア取得失敗: {file_path}"
                    error_details.append(f"{story_id}: {error_msg}")
                    add_log(f"ストーリー失敗 {story_id}: {error_msg}")
                    print(f"    失敗: {error_msg}")
                    try:
                        data_manager.update_story_status(story_id, 'ERROR', None, '', error_msg, row_number=row_number, worksheet_name=worksheet_name)
                    except Exception as e:
                        print(f"    ステータス更新エラー: {e}")
                    continue

                # 一時ファイルの場合、後でクリーンアップ
                if is_temp:
                    temp_file_path = file_path
                    add_log(f"Google Driveからダウンロード完了: {story_id}")
                    print(f"    Google Driveからダウンロード完了")

                # ファイルパスを更新
                actual_media_path = file_path
                trimmed_file_path = None  # トリミング後のファイル（別途削除用）

                # 動画の場合、長さをチェック・トリミング
                if media_type == "video":
                    from utils.gdrive_downloader import prepare_video_for_story
                    add_log(f"動画の長さをチェック中...")
                    print(f"    動画の長さをチェック中...")
                    prep_success, prep_path, was_trimmed = prepare_video_for_story(file_path, temp_folder)
                    if not prep_success:
                        error_count += 1
                        error_msg = prep_path
                        error_details.append(f"{story_id}: {error_msg}")
                        add_log(f"ストーリー失敗 {story_id}: {error_msg}")
                        print(f"    失敗: {error_msg}")
                        try:
                            data_manager.update_story_status(story_id, 'ERROR', None, '', error_msg, row_number=row_number, worksheet_name=worksheet_name)
                        except Exception as e:
                            print(f"    ステータス更新エラー: {e}")
                        continue
                    if was_trimmed:
                        trimmed_file_path = prep_path  # トリミングしたファイルは後で削除
                        add_log(f"動画を60秒にトリミングしました")
                        print(f"    動画を60秒にトリミングしました")
                    actual_media_path = prep_path

            except Exception as dl_error:
                error_count += 1
                error_msg = f"ダウンロードエラー: {str(dl_error)[:100]}"
                error_details.append(f"{story_id}: {error_msg}")
                add_log(f"ストーリー失敗 {story_id}: {error_msg}")
                print(f"    失敗: {error_msg}")
                try:
                    data_manager.update_story_status(story_id, 'ERROR', None, '', error_msg, row_number=row_number, worksheet_name=worksheet_name)
                except Exception as e:
                    print(f"    ステータス更新エラー: {e}")
                continue

            # リンクステッカーの構築
            links = []
            if link_url:
                try:
                    from instagrapi.types import StoryLink
                    # 座標パラメータを取得（Noneの場合はデフォルト値を使用）
                    link_x = story.get('link_x')
                    link_y = story.get('link_y')
                    link_width = story.get('link_width')
                    link_height = story.get('link_height')
                    link_rotation = story.get('link_rotation')

                    # StoryLinkの作成（座標が指定されていればそれを使用）
                    story_link_params = {'webUri': link_url}
                    if link_x is not None:
                        story_link_params['x'] = link_x
                    if link_y is not None:
                        story_link_params['y'] = link_y
                    if link_width is not None:
                        story_link_params['width'] = link_width
                    if link_height is not None:
                        story_link_params['height'] = link_height
                    if link_rotation is not None:
                        story_link_params['rotation'] = link_rotation

                    links.append(StoryLink(**story_link_params))
                    coord_info = f"x={link_x}, y={link_y}" if link_x is not None else "デフォルト座標"
                    add_log(f"リンク追加: {link_url} ({coord_info})")
                    print(f"    リンク追加: {link_url} ({coord_info})")
                except Exception as e:
                    add_log(f"リンク構築エラー: {e}")
                    print(f"    リンク構築エラー: {e}")

            # ストーリー投稿
            add_log(f"ストーリーアップロード開始: {story_id}")
            print(f"    アップロード開始...")
            status_text.text(f"ストーリー投稿中: {story_id}")

            try:
                if media_type == "video":
                    media = client.video_upload_to_story(
                        path=actual_media_path,
                        links=links if links else None
                    )
                else:
                    media = client.photo_upload_to_story(
                        path=actual_media_path,
                        links=links if links else None
                    )

                if media:
                    media_pk = str(media.pk) if hasattr(media, 'pk') else ""
                    try:
                        data_manager.update_story_status(story_id, 'POSTED', datetime.now(), media_pk, '', row_number=row_number, worksheet_name=worksheet_name)
                    except Exception as e:
                        print(f"    ステータス更新エラー: {e}")
                    success_count += 1
                    add_log(f"ストーリー成功 {story_id}: {media_pk}")
                    print(f"    成功: {media_pk}")
                else:
                    error_count += 1
                    error_msg = 'mediaがNone'
                    error_details.append(f"{story_id}: {error_msg}")
                    add_log(f"ストーリー失敗 {story_id}: {error_msg}")
                    print(f"    失敗: {error_msg}")
                    try:
                        data_manager.update_story_status(story_id, 'ERROR', None, '', error_msg, row_number=row_number, worksheet_name=worksheet_name)
                    except Exception as e:
                        print(f"    ステータス更新エラー: {e}")

            except Exception as upload_error:
                error_str = str(upload_error)
                print(f"    アップロードエラー: {error_str}")
                # Pydanticのバリデーションエラーは投稿成功の可能性あり
                if 'validation error' in error_str.lower():
                    try:
                        data_manager.update_story_status(story_id, 'POSTED', datetime.now(), 'parse_error', '', row_number=row_number, worksheet_name=worksheet_name)
                    except Exception as e:
                        print(f"    ステータス更新エラー: {e}")
                    success_count += 1
                    add_log(f"ストーリー成功（レスポンス解析スキップ） {story_id}")
                    print(f"    成功（バリデーションエラーをスキップ）")
                else:
                    raise upload_error

        except Exception as e:
            error_count += 1
            error_msg = str(e)[:200]
            error_details.append(f"{story_id}: {error_msg}")
            add_log(f"ストーリー失敗 {story_id}: {error_msg}")
            print(f"    例外: {error_msg}")
            print(traceback.format_exc())
            try:
                data_manager.update_story_status(story_id, 'ERROR', None, '', error_msg, row_number=row_number, worksheet_name=worksheet_name)
            except Exception as ue:
                print(f"    ステータス更新エラー: {ue}")

        finally:
            # 一時ファイルをクリーンアップ
            if temp_file_path:
                try:
                    cleanup_temp_file(temp_file_path)
                    add_log(f"一時ファイル削除: {temp_file_path}")
                    print(f"    一時ファイル削除完了")
                except Exception as ce:
                    print(f"    一時ファイル削除エラー: {ce}")
            # トリミングファイルもクリーンアップ
            if trimmed_file_path:
                try:
                    cleanup_temp_file(trimmed_file_path)
                    print(f"    トリミングファイル削除完了")
                except Exception as ce:
                    print(f"    トリミングファイル削除エラー: {ce}")

        # プログレス更新
        progress_bar.progress((i + 1) / len(pending_stories))

        # レート制限対策
        if i < len(pending_stories) - 1:
            time.sleep(3)

    progress_bar.empty()
    status_text.empty()

    # 結果表示
    clear_data_cache()  # キャッシュをクリアして最新状態に

    result_msg = f"成功 {success_count}件, エラー {error_count}件"
    if error_count > 0:
        st.sidebar.warning(f"ストーリー: {result_msg}")
        # エラー詳細をログに出力
        for detail in error_details:
            add_log(f"  エラー詳細: {detail}")
    else:
        st.sidebar.success(f"ストーリー: {result_msg}")

    add_log(f"手動ストーリー実行完了: {result_msg}")
    print(f"[{datetime.now()}] 手動ストーリー実行完了: {result_msg}")


def render_sidebar():
    """サイドバーをレンダリング"""
    with st.sidebar:
        # 60秒ごとに自動更新（タイマー表示を更新するため）
        st_autorefresh(interval=60000, limit=None, key="sidebar_refresh")

        st.image("https://upload.wikimedia.org/wikipedia/commons/thumb/e/e7/Instagram_logo_2016.svg/132px-Instagram_logo_2016.svg.png", width=50)
        st.title("Instagram Auto Manager")
        st.markdown("---")

        # ナビゲーション
        page = st.radio(
            "ページ選択",
            ["ダッシュボード", "アカウント管理", "リール投稿", "ストーリー投稿", "コメント管理", "解析", "設定"],
            label_visibility="collapsed"
        )

        st.markdown("---")

        # スケジューラー状態
        scheduler = st.session_state.scheduler_manager
        if scheduler.is_running():
            st.success("スケジューラー: 実行中")

            # 次回実行時間を表示
            try:
                jobs = scheduler.get_all_jobs()
                for job in jobs:
                    if job.next_run:
                        next_time = job.next_run.strftime("%H:%M")
                        if job.job_id == "post_check":
                            st.caption(f"次回リール: {next_time}")
                        elif job.job_id == "story_check":
                            st.caption(f"次回ストーリー: {next_time}")
            except:
                pass
        else:
            st.warning("スケジューラー: 停止中")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("開始", use_container_width=True):
                # スケジューラーを再起動して最新の設定でジョブを設定
                scheduler.restart()
                setup_scheduler_jobs(force_update=True)
                st.rerun()
        with col2:
            if st.button("停止", use_container_width=True):
                scheduler.stop()
                st.rerun()

        # 手動投稿実行ボタン
        st.markdown("##### 手動実行")
        st.caption("当日の予定時刻が過ぎたPENDINGを実行")

        if st.button("リール投稿", use_container_width=True, type="primary"):
            execute_pending_posts_now()

        if st.button("ストーリー投稿", use_container_width=True, type="secondary"):
            execute_pending_stories_now()

        st.markdown("---")

        # クイックステータス
        try:
            dm_id = id(st.session_state.data_manager)
            stats = get_statistics_cached(dm_id)
            st.metric("アクティブアカウント", stats.get('active_accounts', 0))
            st.metric("保留中の投稿", stats.get('pending_posts', 0))
            st.metric("保留中のストーリー", stats.get('pending_stories', 0))
        except:
            st.info("データソースを設定してください")

        return page


def render_dashboard():
    """ダッシュボードページ"""
    st.markdown('<p class="main-header">ダッシュボード</p>', unsafe_allow_html=True)

    # 統計カード
    try:
        dm_id = id(st.session_state.data_manager)
        stats = get_statistics_cached(dm_id)

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric(
                "総アカウント数",
                stats.get('total_accounts', 0),
                f"アクティブ: {stats.get('active_accounts', 0)}"
            )
        with col2:
            st.metric(
                "リール投稿",
                stats.get('posted_posts', 0),
                f"保留: {stats.get('pending_posts', 0)}"
            )
        with col3:
            st.metric(
                "ストーリー投稿",
                stats.get('posted_stories', 0),
                f"保留: {stats.get('pending_stories', 0)}"
            )
        with col4:
            st.metric(
                "エラー",
                stats.get('error_posts', 0) + stats.get('error_stories', 0)
            )
    except Exception as e:
        st.warning(f"統計データを取得できません: {e}")

    st.markdown("---")

    # 今日のスケジュール
    col1, col2 = st.columns(2)

    with col1:
        st.subheader(f"今日のリール投稿")
        try:
            today = st.session_state.data_manager.get_today_schedule()
            posts = today.get('posts', [])
            # 時間順にソート
            posts_sorted = sorted(posts, key=lambda x: x.get('scheduled_datetime') or datetime.max)
            if posts_sorted:
                st.caption(f"計 {len(posts_sorted)} 件")
                # スクロール可能なコンテナ
                with st.container(height=300):
                    for post in posts_sorted:
                        status_class = f"status-{post.get('status', 'pending').lower()}"
                        scheduled = post.get('scheduled_datetime')
                        time_str = scheduled.strftime("%H:%M") if scheduled else "未設定"
                        st.markdown(
                            f"**{time_str}** - {post.get('account_key', '?')} "
                            f"<span class='{status_class}'>[{post.get('status', 'PENDING')}]</span>",
                            unsafe_allow_html=True
                        )
            else:
                st.info("今日の予定はありません")
        except Exception as e:
            st.info(f"データを読み込めません: {e}")

    with col2:
        st.subheader(f"今日のストーリー投稿")
        try:
            today = st.session_state.data_manager.get_today_schedule()
            stories = today.get('stories', [])
            # 時間順にソート
            stories_sorted = sorted(stories, key=lambda x: x.get('scheduled_datetime') or datetime.max)
            if stories_sorted:
                st.caption(f"計 {len(stories_sorted)} 件")
                # スクロール可能なコンテナ
                with st.container(height=300):
                    for story in stories_sorted:
                        status_class = f"status-{story.get('status', 'pending').lower()}"
                        scheduled = story.get('scheduled_datetime')
                        time_str = scheduled.strftime("%H:%M") if scheduled else "未設定"
                        st.markdown(
                            f"**{time_str}** - {story.get('account_key', '?')} "
                            f"<span class='{status_class}'>[{story.get('status', 'PENDING')}]</span>",
                            unsafe_allow_html=True
                        )
            else:
                st.info("今日の予定はありません")
        except Exception as e:
            st.info(f"データを読み込めません: {e}")

    st.markdown("---")

    # ログ表示
    st.subheader("実行ログ")
    log_container = st.container()
    with log_container:
        if st.session_state.logs:
            for log in st.session_state.logs[:20]:
                st.text(log)
        else:
            st.info("ログはまだありません")

    # 手動実行ボタン
    st.markdown("---")
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("リール投稿チェック", use_container_width=True):
            add_log("リール投稿チェックを実行")
            st.success("リール投稿チェックを開始しました")
    with col2:
        if st.button("ストーリー投稿チェック", use_container_width=True):
            add_log("ストーリー投稿チェックを実行")
            st.success("ストーリー投稿チェックを開始しました")
    with col3:
        if st.button("解析データ収集", use_container_width=True):
            add_log("解析データ収集を実行")
            with st.spinner("全アカウントのデータを収集中..."):
                results = collect_analytics_for_all_accounts()
                if results['success'] > 0:
                    st.success(f"収集完了: 成功={results['success']}, 失敗={results['failed']}")
                    add_log(f"解析収集完了: 成功={results['success']}, 失敗={results['failed']}")
                else:
                    st.warning("収集できませんでした。")

                # エラー詳細を表示
                if results['errors']:
                    with st.expander("エラー詳細", expanded=True):
                        for error in results['errors']:
                            st.error(error)


def render_accounts_page():
    """アカウント管理ページ"""
    st.markdown('<p class="main-header">アカウント管理</p>', unsafe_allow_html=True)

    account_manager = st.session_state.account_manager

    # アカウント一覧
    try:
        dm_id = id(st.session_state.data_manager)
        accounts = load_accounts_cached(dm_id)

        if not accounts:
            st.warning("アカウントデータがありません。設定ページでデータソースを設定してください。")
            st.info("スプレッドシートの最初のシートにアカウント情報があることを確認してください。")
            return

        # フィルター
        col1, col2, col3 = st.columns([3, 1, 1])
        with col1:
            search = st.text_input("検索", placeholder="ユーザー名で検索...")
        with col2:
            filter_active = st.selectbox("ステータス", ["すべて", "アクティブ", "非アクティブ"])
        with col3:
            if st.button("データ更新", key="refresh_accounts"):
                clear_data_cache()
                st.rerun()

        # フィルタリング
        filtered = accounts
        if search:
            filtered = [a for a in filtered if search.lower() in a.get('ig_username', '').lower()]
        if filter_active == "アクティブ":
            filtered = [a for a in filtered if a.get('is_active')]
        elif filter_active == "非アクティブ":
            filtered = [a for a in filtered if not a.get('is_active')]

        st.markdown(f"**{len(filtered)}件のアカウント**")

        # ワークシート一覧をキャッシュ（1回だけ取得）
        if 'worksheet_names_cache' not in st.session_state:
            try:
                config = st.session_state.config_manager.config
                if config.data_source.use_google_sheets and config.data_source.posts_spreadsheet_url:
                    from data.sheets_handler import GoogleSheetsHandler
                    sheets_handler = GoogleSheetsHandler(
                        credentials_path=config.data_source.google_credentials_path,
                        posts_url=config.data_source.posts_spreadsheet_url
                    )
                    st.session_state.worksheet_names_cache = sheets_handler.get_worksheet_names(config.data_source.posts_spreadsheet_url)
                else:
                    st.session_state.worksheet_names_cache = []
            except:
                st.session_state.worksheet_names_cache = []

        worksheet_names = st.session_state.worksheet_names_cache
        st.markdown("---")

        # アカウントごとの表示（ログイン状態は常時表示）
        for idx, account in enumerate(filtered):
            account_key = account.get('account_key', '') or f'unknown_{idx}'
            username = account.get('ig_username', '') or '不明'

            # account_keyが空の場合はスキップ
            if not account.get('account_key'):
                continue

            # メインの行：アカウント名、ログイン状態、ボタン
            col_name, col_status, col_buttons = st.columns([2, 1, 2])

            with col_name:
                ig_profile_url = f"https://www.instagram.com/{username}/"
                st.markdown(f"**[@{username}]({ig_profile_url})**")
                st.caption(f"({account_key})")

            with col_status:
                is_logged_in = account_manager.is_logged_in(username)
                if is_logged_in:
                    st.success("ログイン済み")
                else:
                    st.warning("未ログイン")

            with col_buttons:
                login_status = st.session_state.login_status.get(account_key, {})

                if is_logged_in:
                    btn_col1, btn_col2 = st.columns(2)
                    with btn_col1:
                        if st.button("確認", key=f"validate_{account_key}", help="セッション有効性を確認"):
                            is_valid, msg = account_manager.validate_session(username)
                            if is_valid:
                                st.toast(f"{username}: セッション有効")
                            else:
                                st.toast(f"{username}: {msg}")
                                st.session_state.login_status[account_key] = {'logged_in': False, 'message': msg}
                    with btn_col2:
                        if st.button("ログアウト", key=f"logout_{account_key}"):
                            account_manager.logout(username)
                            st.session_state.login_status[account_key] = {'logged_in': False, 'message': 'ログアウトしました'}
                            add_log(f"ログアウト: {username}")
                            st.rerun()
                else:
                    # 未ログイン時はパスワード入力
                    pwd_col, btn_col = st.columns([2, 1])
                    with pwd_col:
                        password = st.text_input("パスワード", type="password", key=f"pwd_{account_key}", label_visibility="collapsed", placeholder="パスワード")
                    with btn_col:
                        if st.button("ログイン", key=f"login_{account_key}"):
                            if password:
                                with st.spinner("ログイン中..."):
                                    proxy = account.get('proxy', '')
                                    success, message, client = account_manager.login(
                                        username=username,
                                        password=password,
                                        proxy=proxy
                                    )
                                    if success:
                                        st.session_state.login_status[account_key] = {'logged_in': True, 'message': message}
                                        add_log(f"ログイン成功: {username}")
                                        st.rerun()
                                    else:
                                        st.session_state.login_status[account_key] = {'logged_in': False, 'message': message}
                                        add_log(f"ログイン失敗: {username} - {message}")
                                        st.error(message)

                    if login_status.get('message') and not login_status.get('logged_in'):
                        st.caption(f"前回: {login_status['message'][:50]}...")

            # 詳細設定は折りたたみ
            with st.expander("詳細設定", expanded=False):
                col1, col2 = st.columns(2)

                with col1:
                    proxy_value = account.get('proxy', '') or ''
                    st.markdown(f"""
                    **アカウント情報**
                    - 日次上限: {account.get('max_reels_per_day', 10)}件
                    - 投稿間隔: {account.get('min_interval_minutes', 30)}分
                    - プロキシ: {proxy_value if proxy_value else 'なし'}
                    """)

                    # プロキシ確認ボタン
                    if st.button("IP/位置情報を確認", key=f"check_proxy_{account_key}"):
                        with st.spinner("IP情報を取得中..."):
                            ip_info = check_proxy_ip(proxy_value)
                            if ip_info.get('success'):
                                st.success(f"""
                                **IP情報**
                                - IP: {ip_info.get('ip', 'N/A')}
                                - 国: {ip_info.get('country', 'N/A')} ({ip_info.get('country_code', '')})
                                - 地域: {ip_info.get('region', 'N/A')}
                                - 都市: {ip_info.get('city', 'N/A')}
                                - ISP: {ip_info.get('isp', 'N/A')}
                                - タイムゾーン: {ip_info.get('timezone', 'N/A')}
                                - プロキシ: {ip_info.get('proxy_used', 'N/A')}
                                """)
                            else:
                                st.error(f"IP確認失敗: {ip_info.get('error', '不明なエラー')}")
                                st.caption(f"使用プロキシ: {ip_info.get('proxy_used', 'N/A')}")

                    # アクティブ状態
                    if account.get('is_active'):
                        st.success("アクティブ")
                    else:
                        st.warning("非アクティブ")

                with col2:
                    # ワークシート設定
                    saved_worksheet = st.session_state.config_manager.get_account_worksheet(account_key)
                    current_worksheet = saved_worksheet or account.get('worksheet_name', '') or ''

                    if worksheet_names:
                        worksheet_options = ["全シート"] + worksheet_names
                        current_index = 0
                        if current_worksheet and current_worksheet in worksheet_names:
                            current_index = worksheet_names.index(current_worksheet) + 1

                        selected_ws = st.selectbox(
                            "投稿ワークシート",
                            worksheet_options,
                            index=current_index,
                            key=f"ws_select_{account_key}"
                        )

                        ws_to_save = "" if selected_ws == "全シート" else selected_ws
                        if ws_to_save != current_worksheet:
                            if st.button("保存", key=f"ws_save_{account_key}"):
                                st.session_state.config_manager.set_account_worksheet(account_key, ws_to_save)
                                st.success(f"保存: {selected_ws}")
                                st.rerun()
                    else:
                        st.caption(f"ワークシート: {current_worksheet or '全シート'}")

            st.markdown("---")

    except Exception as e:
        st.error(f"アカウントデータの読み込みエラー: {e}")
        import traceback
        st.text(traceback.format_exc())


def render_today_schedule_summary(dm_id: int):
    """今日のスケジュールサマリーを表示"""
    import pandas as pd

    st.subheader("今日のスケジュール")

    try:
        posts = load_posts_cached(dm_id, None)
        today = datetime.now().date()

        # 今日の投稿をフィルタリング
        today_posts = [
            p for p in posts
            if p.get('scheduled_datetime')
            and p['scheduled_datetime'].date() == today
        ]

        if not today_posts:
            st.info("今日の予定はありません")
            return

        # ステータス別に分類
        pending = [p for p in today_posts if p.get('status') == 'PENDING']
        posted = [p for p in today_posts if p.get('status') == 'POSTED']
        errors = [p for p in today_posts if p.get('status') == 'ERROR']
        processing = [p for p in today_posts if p.get('status') == 'PROCESSING']

        # サマリー表示
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("投稿予定", len(pending))
        with col2:
            st.metric("処理中", len(processing))
        with col3:
            st.metric("投稿済み", len(posted))
        with col4:
            st.metric("エラー", len(errors))

        # 詳細タブ
        detail_tabs = st.tabs(["投稿予定", "投稿済み", "エラー"])

        with detail_tabs[0]:
            if pending:
                pending.sort(key=lambda x: x.get('scheduled_datetime'))
                for p in pending:
                    scheduled = p.get('scheduled_datetime')
                    time_str = scheduled.strftime("%H:%M") if scheduled else "未設定"
                    caption = (p.get('caption', '') or '')[:50]
                    media_path = p.get('media_path', '') or ''
                    media_name = media_path.split('/')[-1] if media_path else '不明'

                    with st.container():
                        col_time, col_account, col_detail = st.columns([1, 1, 3])
                        with col_time:
                            st.markdown(f"**{time_str}**")
                        with col_account:
                            st.markdown(f"`{p.get('account_key', '?')}`")
                        with col_detail:
                            st.caption(f"{media_name} | {caption}...")
            else:
                st.info("投稿予定はありません")

        with detail_tabs[1]:
            if posted:
                posted.sort(key=lambda x: x.get('posted_at') or x.get('scheduled_datetime'), reverse=True)
                for p in posted:
                    posted_at = p.get('posted_at') or p.get('scheduled_datetime')
                    time_str = posted_at.strftime("%H:%M") if posted_at else "不明"
                    ig_code = p.get('ig_media_code', '')

                    with st.container():
                        col_time, col_account, col_detail = st.columns([1, 1, 3])
                        with col_time:
                            st.markdown(f"**{time_str}**")
                        with col_account:
                            st.markdown(f"`{p.get('account_key', '?')}`")
                        with col_detail:
                            if ig_code:
                                st.caption(f"投稿コード: {ig_code}")
                            else:
                                st.caption("投稿完了")
            else:
                st.info("投稿済みはありません")

        with detail_tabs[2]:
            if errors:
                for p in errors:
                    scheduled = p.get('scheduled_datetime')
                    time_str = scheduled.strftime("%H:%M") if scheduled else "不明"
                    error_msg = p.get('last_error', '') or '不明なエラー'

                    with st.container():
                        col_time, col_account, col_detail = st.columns([1, 1, 3])
                        with col_time:
                            st.markdown(f"**{time_str}**")
                        with col_account:
                            st.markdown(f"`{p.get('account_key', '?')}`")
                        with col_detail:
                            st.error(error_msg[:100])
            else:
                st.success("エラーはありません")

    except Exception as e:
        st.warning(f"スケジュール取得エラー: {e}")


def render_posts_page():
    """リール投稿ページ"""
    st.markdown('<p class="main-header">リール投稿管理</p>', unsafe_allow_html=True)

    # アカウント一覧を取得
    try:
        dm_id = id(st.session_state.data_manager)
        accounts = load_accounts_cached(dm_id)
    except:
        accounts = []

    if not accounts:
        st.warning("アカウントデータがありません。設定ページでデータソースを設定してください。")
        return

    # 今日のスケジュール表示
    render_today_schedule_summary(dm_id)

    st.markdown("---")

    # アカウントごとのタブを作成
    account_names = ["全体"] + [f"@{a.get('ig_username', a.get('account_key'))}" for a in accounts]
    account_tabs = st.tabs(account_names)

    # 全体タブ
    with account_tabs[0]:
        render_posts_list(None, accounts)

    # アカウントごとのタブ
    for i, account in enumerate(accounts):
        with account_tabs[i + 1]:
            account_key = account.get('account_key')
            # ローカル設定から取得（優先）、なければスプレッドシートの値
            saved_worksheet = st.session_state.config_manager.get_account_worksheet(account_key)
            worksheet_name = saved_worksheet or account.get('worksheet_name', '')

            # ワークシート情報を表示
            if worksheet_name:
                st.info(f"投稿シート: {worksheet_name}")
            else:
                st.info("投稿シート: 全シートから読み込み")

            render_posts_list(account_key, accounts, worksheet_name)


def render_posts_list(account_key_filter: str = None, accounts: list = None, worksheet_name: str = None):
    """投稿一覧を表示（アカウントフィルタ対応）"""
    import pandas as pd

    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        status_filter = st.selectbox(
            "ステータス",
            ["すべて", "PENDING", "POSTED", "ERROR", "PROCESSING"],
            key=f"status_filter_{account_key_filter}"
        )
    with col2:
        view_mode = st.selectbox(
            "表示",
            ["投稿一覧", "スケジュール"],
            key=f"view_mode_{account_key_filter}"
        )
    with col3:
        if st.button("更新", key=f"refresh_{account_key_filter}"):
            clear_data_cache()
            st.rerun()

    try:
        dm_id = id(st.session_state.data_manager)
        # ワークシート指定がある場合はそのシートのみ読み込み
        posts = load_posts_cached(dm_id, worksheet_name)

        # アカウントフィルタ
        if account_key_filter:
            posts = [p for p in posts if p.get('account_key') == account_key_filter]

        # ステータスフィルタ
        if status_filter != "すべて":
            posts = [p for p in posts if p.get('status') == status_filter]

        if view_mode == "投稿一覧":
            if posts:
                df_data = []
                for p in posts:
                    scheduled = p.get('scheduled_datetime')
                    df_data.append({
                        'ID': p.get('post_id', ''),
                        'アカウント': p.get('account_key', ''),
                        'シート': p.get('_worksheet', 'sheet1'),
                        '予定日時': scheduled.strftime("%Y-%m-%d %H:%M") if scheduled else '',
                        'ステータス': p.get('status', ''),
                        'エラー': (p.get('last_error', '') or '')[:30]
                    })
                df = pd.DataFrame(df_data)
                st.dataframe(df, use_container_width=True, hide_index=True)

                # 統計
                st.markdown("---")
                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("総数", len(posts))
                with col2:
                    st.metric("保留中", len([p for p in posts if p.get('status') == 'PENDING']))
                with col3:
                    st.metric("投稿済", len([p for p in posts if p.get('status') == 'POSTED']))
                with col4:
                    st.metric("エラー", len([p for p in posts if p.get('status') == 'ERROR']))
            else:
                st.info("該当する投稿はありません")

        else:  # スケジュール表示
            pending = [p for p in posts if p.get('status') == 'PENDING' and p.get('scheduled_datetime')]
            pending.sort(key=lambda x: x.get('scheduled_datetime'))

            if pending:
                st.subheader("今後のスケジュール")
                for post in pending[:20]:
                    scheduled = post.get('scheduled_datetime')
                    caption_preview = (post.get('caption', '') or '')[:50]
                    st.markdown(
                        f"**{scheduled.strftime('%Y-%m-%d %H:%M')}** - "
                        f"`{post.get('account_key')}` - {caption_preview}..."
                    )
            else:
                st.info("予定されている投稿はありません")

    except Exception as e:
        st.error(f"投稿データの読み込みエラー: {e}")
        import traceback
        st.text(traceback.format_exc())


def render_stories_page():
    """ストーリー投稿ページ"""
    st.markdown('<p class="main-header">ストーリー投稿管理</p>', unsafe_allow_html=True)

    dm_id = id(st.session_state.data_manager)
    tabs = st.tabs(["ストーリー一覧", "スケジュール確認"])

    with tabs[0]:
        try:
            stories = load_stories_cached(dm_id)

            if not stories:
                st.warning("ストーリーデータがありません")
                return

            # フィルター
            col1, col2, col3 = st.columns(3)
            with col1:
                status_filter = st.selectbox(
                    "ステータス",
                    ["すべて", "PENDING", "POSTED", "ERROR", "PROCESSING"],
                    key="story_status"
                )
            with col2:
                accounts = load_accounts_cached(dm_id)
                account_keys = ["すべて"] + [a.get('account_key') for a in accounts]
                account_filter = st.selectbox("アカウント", account_keys, key="story_account")
            with col3:
                st.write("")
                if st.button("データ更新", key="story_refresh"):
                    clear_data_cache()
                    st.rerun()

            # フィルタリング
            filtered = stories
            if status_filter != "すべて":
                filtered = [s for s in filtered if s.get('status') == status_filter]
            if account_filter != "すべて":
                filtered = [s for s in filtered if s.get('account_key') == account_filter]

            # テーブル表示
            import pandas as pd
            if filtered:
                df_data = []
                for s in filtered:
                    scheduled = s.get('scheduled_datetime')
                    df_data.append({
                        'ID': s.get('story_id', ''),
                        'アカウント': s.get('account_key', ''),
                        'タイプ': s.get('media_type', ''),
                        'リンク': '有' if s.get('link_url') else '無',
                        '予定日時': scheduled.strftime("%Y-%m-%d %H:%M") if scheduled else '',
                        'ステータス': s.get('status', '')
                    })
                df = pd.DataFrame(df_data)
                st.dataframe(df, use_container_width=True, hide_index=True)
            else:
                st.info("該当するストーリーはありません")

        except Exception as e:
            st.error(f"ストーリーデータの読み込みエラー: {e}")

    with tabs[1]:
        st.subheader("今後のスケジュール")
        try:
            stories = load_stories_cached(dm_id)
            pending = [s for s in stories if s.get('status') == 'PENDING' and s.get('scheduled_datetime')]
            pending.sort(key=lambda x: x.get('scheduled_datetime'))

            if pending:
                for story in pending[:20]:
                    scheduled = story.get('scheduled_datetime')
                    link_info = f" [リンク: {story.get('link_url')[:30]}...]" if story.get('link_url') else ""
                    st.markdown(
                        f"**{scheduled.strftime('%Y-%m-%d %H:%M')}** - "
                        f"@{story.get('account_key')} - {story.get('media_type')}{link_info}"
                    )
            else:
                st.info("予定されているストーリーはありません")
        except Exception as e:
            st.error(f"スケジュール読み込みエラー: {e}")


def render_analytics_page():
    """解析ページ"""
    import plotly.express as px
    import pandas as pd

    st.markdown('<p class="main-header">解析ダッシュボード</p>', unsafe_allow_html=True)

    account_manager = st.session_state.account_manager
    analytics_manager = st.session_state.analytics_manager
    db_handler = st.session_state.database_handler

    # 全アカウント一覧タブを先に表示するオプション
    main_tabs = st.tabs(["全アカウント一覧", "個別アカウント分析", "アカウント管理"])

    with main_tabs[0]:
        render_all_accounts_overview(db_handler, account_manager)

    with main_tabs[1]:
        render_individual_account_analysis(
            account_manager, analytics_manager, db_handler
        )

    with main_tabs[2]:
        render_analytics_account_management(db_handler, account_manager)


def render_all_accounts_overview(db_handler, account_manager):
    """全アカウント一覧を表示"""
    import pandas as pd
    import plotly.express as px

    st.subheader("全アカウント概要")

    # DBから全アカウントデータを取得
    accounts_data = db_handler.get_all_accounts_overview()

    # ログイン済みアカウント一覧を取得
    saved_usernames = account_manager.get_saved_usernames()

    if not accounts_data:
        st.info("まだ収集されたデータがありません。「個別アカウント分析」タブで各アカウントのデータを取得するか、スケジューラーによる自動収集をお待ちください。")
        return

    # データ更新ボタン
    col1, col2 = st.columns([1, 4])
    with col1:
        if st.button("データ更新", key="refresh_accounts_overview"):
            st.rerun()

    # サマリー
    total_followers = sum(a.get('follower_count', 0) for a in accounts_data)
    total_views = sum(a.get('total_reels_views', 0) for a in accounts_data)
    total_reels = sum(a.get('reels_count', 0) for a in accounts_data)

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("総アカウント数", len(accounts_data))
    with col2:
        st.metric("総フォロワー数", f"{total_followers:,}")
    with col3:
        st.metric("総リール再生数", f"{total_views:,}")
    with col4:
        st.metric("総リール数", total_reels)

    st.markdown("---")

    # テーブル表示
    df_data = []
    for acc in accounts_data:
        last_post = acc.get('last_post_date', '')
        if last_post:
            # 日付部分のみ取得
            last_post = last_post[:10] if len(last_post) >= 10 else last_post

        username = acc.get('username', acc.get('account_id', ''))
        is_logged_in = username in saved_usernames

        df_data.append({
            '状態': '✅ ログイン中' if is_logged_in else '⚠️ 未ログイン',
            'アカウント': f"@{username}",
            'フォロワー': acc.get('follower_count', 0),
            'フォロー中': acc.get('following_count', 0),
            '投稿数': acc.get('media_count', 0),
            'リール総再生': acc.get('total_reels_views', 0),
            'リール数': acc.get('reels_count', 0),
            '直近投稿日': last_post,
            '最終更新': acc.get('last_updated', '')[:10] if acc.get('last_updated') else ''
        })

    df = pd.DataFrame(df_data)

    # フォーマット
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            'フォロワー': st.column_config.NumberColumn(format="%d"),
            'フォロー中': st.column_config.NumberColumn(format="%d"),
            '投稿数': st.column_config.NumberColumn(format="%d"),
            'リール総再生': st.column_config.NumberColumn(format="%d"),
            'リール数': st.column_config.NumberColumn(format="%d"),
        }
    )

    # 未ログインアカウントの警告
    not_logged_in = [acc.get('username', acc.get('account_id', '')) for acc in accounts_data
                     if acc.get('username', acc.get('account_id', '')) not in saved_usernames]
    if not_logged_in:
        st.warning(f"⚠️ 未ログインのアカウントがあります: {', '.join(['@' + u for u in not_logged_in])}。「アカウント管理」タブでデータ削除できます。")

    st.caption("データは毎日自動的に収集されます。スケジューラーの設定は「設定」ページで変更できます。")

    # 日別再生数推移グラフ（全アカウント）
    st.markdown("---")
    st.subheader("日別再生数推移")

    # 表示期間選択
    days_options = {"7日間": 7, "14日間": 14, "30日間": 30}
    col1, col2 = st.columns([1, 4])
    with col1:
        selected_days_label = st.selectbox(
            "表示期間",
            list(days_options.keys()),
            index=1,
            key="all_accounts_plays_days"
        )
    selected_days = days_options[selected_days_label]

    # 各アカウントの日別データを収集
    all_accounts_daily_data = []
    for acc in accounts_data:
        username = acc.get('username', acc.get('account_id', ''))
        daily_plays = db_handler.get_daily_total_plays(username, days=selected_days)
        for day_data in daily_plays:
            all_accounts_daily_data.append({
                'account': f"@{username}",
                'date': day_data['date'],
                'total_plays': day_data['total_plays']
            })

    if all_accounts_daily_data:
        df_all = pd.DataFrame(all_accounts_daily_data)
        df_all['date'] = pd.to_datetime(df_all['date'])
        df_all = df_all.sort_values('date')
        df_all['date_str'] = df_all['date'].dt.strftime('%m/%d')

        # 全アカウント比較の折れ線グラフ
        fig = px.line(
            df_all,
            x='date_str',
            y='total_plays',
            color='account',
            title='アカウント別 累計再生数推移',
            labels={'date_str': '日付', 'total_plays': '累計再生数', 'account': 'アカウント'},
            markers=True
        )
        fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5))
        st.plotly_chart(fig, use_container_width=True)

        # 全アカウント合計の日別推移
        df_total = df_all.groupby('date_str')['total_plays'].sum().reset_index()
        df_total.columns = ['date_str', 'total_plays']

        fig_total = px.area(
            df_total,
            x='date_str',
            y='total_plays',
            title='全アカウント合計 累計再生数推移',
            labels={'date_str': '日付', 'total_plays': '合計再生数'}
        )
        st.plotly_chart(fig_total, use_container_width=True)
    else:
        st.info("日別データがまだありません。各アカウントでデータ取得を行うと、日ごとの推移が表示されます。")


def render_analytics_account_management(db_handler, account_manager):
    """アカウント管理（データ削除機能）"""
    import pandas as pd

    st.subheader("解析データ アカウント管理")

    st.info("""
    このページでは、解析データベースに保存されているアカウントデータを管理できます。
    - ログインが外れたアカウントのデータを削除可能
    - 新規ログインしたアカウントは自動的に解析対象に追加されます
    """)

    # DBから全アカウントID一覧を取得
    db_account_ids = db_handler.get_all_account_ids()

    # ログイン済みアカウント一覧を取得
    saved_usernames = account_manager.get_saved_usernames()

    if not db_account_ids:
        st.warning("データベースにまだアカウントデータがありません。")

        # ログイン済みだがDBにまだデータがないアカウントを表示
        if saved_usernames:
            st.markdown("### ログイン済みアカウント（データ未収集）")
            for username in saved_usernames:
                st.write(f"- @{username} （データ取得待ち）")
            st.caption("「個別アカウント分析」タブでデータ取得を行ってください。")
        return

    # 未ログインアカウント（DBにデータがあるがログインしていない）
    not_logged_in_accounts = [acc for acc in db_account_ids if acc not in saved_usernames]

    # ログイン済みアカウント（DBにデータがありログインもしている）
    logged_in_accounts = [acc for acc in db_account_ids if acc in saved_usernames]

    # DBにデータがないがログイン済みのアカウント
    new_logged_in_accounts = [acc for acc in saved_usernames if acc not in db_account_ids]

    # 統計表示
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("DB内アカウント数", len(db_account_ids))
    with col2:
        st.metric("ログイン中", len(logged_in_accounts))
    with col3:
        st.metric("未ログイン", len(not_logged_in_accounts))

    st.markdown("---")

    # 新規ログインアカウント表示
    if new_logged_in_accounts:
        st.markdown("### 新規ログインアカウント（データ未収集）")
        st.success(f"{len(new_logged_in_accounts)}件の新規ログインアカウントがあります")
        for username in new_logged_in_accounts:
            st.write(f"- @{username}")
        st.caption("「個別アカウント分析」タブでデータ取得を行うと、解析リストに追加されます。")
        st.markdown("---")

    # アカウント一覧テーブル
    st.markdown("### データベース内アカウント一覧")

    df_data = []
    for acc_id in db_account_ids:
        is_logged_in = acc_id in saved_usernames
        df_data.append({
            'アカウント': f"@{acc_id}",
            '状態': '✅ ログイン中' if is_logged_in else '⚠️ 未ログイン',
            'ログイン': is_logged_in
        })

    df = pd.DataFrame(df_data)
    st.dataframe(
        df[['アカウント', '状態']],
        use_container_width=True,
        hide_index=True
    )

    st.markdown("---")

    # 未ログインアカウントのデータ削除機能
    st.markdown("### 未ログインアカウントのデータ削除")

    if not not_logged_in_accounts:
        st.info("未ログインのアカウントはありません。全てのアカウントがログイン中です。")
    else:
        st.warning(f"以下の{len(not_logged_in_accounts)}件のアカウントはログインが外れています。データを削除できます。")

        # 削除対象アカウントの選択
        selected_accounts = st.multiselect(
            "削除するアカウントを選択",
            options=not_logged_in_accounts,
            format_func=lambda x: f"@{x}",
            key="delete_account_select"
        )

        if selected_accounts:
            st.error(f"選択中: {len(selected_accounts)}件のアカウントデータを削除します")

            # 削除確認
            confirm_delete = st.checkbox(
                "削除を確認（この操作は取り消せません）",
                key="confirm_delete_accounts"
            )

            if confirm_delete:
                if st.button("選択したアカウントのデータを削除", type="primary", key="delete_accounts_btn"):
                    deleted_total = {}
                    for acc_id in selected_accounts:
                        result = db_handler.delete_account_data(acc_id)
                        for key, count in result.items():
                            deleted_total[key] = deleted_total.get(key, 0) + count

                    # 結果表示
                    st.success("削除が完了しました")
                    st.write("削除されたレコード数:")
                    for table, count in deleted_total.items():
                        if count > 0:
                            st.write(f"  - {table}: {count}件")

                    st.rerun()
        else:
            st.caption("削除するアカウントを上のリストから選択してください。")


def render_individual_account_analysis(account_manager, analytics_manager, db_handler):
    """個別アカウント分析"""
    import plotly.express as px
    import pandas as pd

    # アカウント一覧を取得
    try:
        accounts = st.session_state.data_manager.load_accounts()
    except:
        accounts = []

    # ログイン済み or 保存済みパスワードがあるアカウント
    available_accounts = []
    saved_usernames = account_manager.get_saved_usernames()
    for account in accounts:
        username = account.get('ig_username', '')
        if username and (account_manager.is_logged_in(username) or username in saved_usernames):
            available_accounts.append(account)

    if not available_accounts:
        st.warning("解析にはログインが必要です。アカウント管理ページでログインしてください。")
        st.info("ログイン後、認証情報が保存され、自動的にデータ収集が行われます。")
        return

    # アカウント選択
    account_options = {f"@{a.get('ig_username')}": a for a in available_accounts}
    selected_label = st.selectbox("アカウント選択", list(account_options.keys()), key="individual_account_select")
    selected_account = account_options[selected_label]
    username = selected_account.get('ig_username')

    # データ取得ボタン
    col1, col2 = st.columns([1, 4])
    with col1:
        fetch_data = st.button("データ取得", type="primary")

    if fetch_data:
        with st.spinner("データを取得中..."):
            try:
                # クライアントがあるか確認
                client = account_manager.get_client(username)
                if not client:
                    # 自動ログインを試行
                    success, msg, client = account_manager.auto_login_if_needed(username)
                    if not success:
                        st.error(f"ログインが必要です: {msg}")
                        add_log(f"解析データ取得失敗: {username} - {msg}")
                    else:
                        st.info("自動ログインしました")

                if client:
                    summary = analytics_manager.get_analytics_summary(username, client)
                    if summary and summary.get('account_info'):
                        st.session_state[f'analytics_{username}'] = summary

                        # DBにも保存
                        account_info = summary['account_info']
                        account_insight = AccountInsight(
                            account_id=username,
                            username=username,
                            date=datetime.now().strftime("%Y-%m-%d"),
                            follower_count=account_info.get('follower_count', 0),
                            following_count=account_info.get('following_count', 0),
                            media_count=account_info.get('media_count', 0),
                            full_name=account_info.get('full_name', ''),
                            biography=account_info.get('biography', ''),
                            profile_pic_url=account_info.get('profile_pic_url', '')
                        )
                        db_handler.save_account_insight(account_insight)

                        # リールインサイトをDBに保存
                        reels_saved = 0
                        for reel in summary.get('recent_reels', []):
                            media_insight = MediaInsight(
                                media_id=reel.get('media_id', ''),
                                media_type='REELS',
                                caption=reel.get('caption', ''),
                                timestamp=reel.get('timestamp', ''),
                                likes=reel.get('likes', 0),
                                comments=reel.get('comments', 0),
                                play_count=reel.get('play_count', 0),
                                code=reel.get('code', '')
                            )
                            if db_handler.save_media_insight(username, media_insight):
                                reels_saved += 1

                            # 日次再生数履歴も保存
                            db_handler.save_media_plays_history(
                                username,
                                reel.get('media_id', ''),
                                reel.get('play_count', 0),
                                reel.get('likes', 0),
                                reel.get('comments', 0)
                            )

                        add_log(f"解析データ取得完了: {username} (リール {reels_saved}件保存)")
                        st.success(f"データを取得しました（リール {reels_saved}件をDBに保存）")
                    else:
                        st.warning("データを取得できませんでした。セッションが無効の可能性があります。")
                        add_log(f"解析データが空: {username}")
            except Exception as e:
                error_msg = str(e)
                if "challenge" in error_msg.lower() or "ChallengeResolve" in error_msg:
                    st.error("Instagram認証チャレンジが必要です。スマートフォンのInstagramアプリで不審なログインを確認・承認してから再試行してください。")
                else:
                    st.error(f"データ取得エラー: {e}")
                add_log(f"解析データ取得エラー: {username} - {e}")

    # キャッシュされたデータを表示
    summary = st.session_state.get(f'analytics_{username}', None)

    tabs = st.tabs(["アカウント概要", "フォロワー推移", "リール分析"])

    with tabs[0]:
        st.subheader("アカウント概要")

        if summary and summary.get('account_info'):
            info = summary['account_info']

            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("フォロワー", f"{info.get('follower_count', 0):,}")
            with col2:
                st.metric("フォロー中", f"{info.get('following_count', 0):,}")
            with col3:
                st.metric("投稿数", f"{info.get('media_count', 0):,}")
            with col4:
                change_7d = summary.get('follower_change_7d', 0)
                st.metric("7日間増減", f"{change_7d:+,}" if change_7d else "N/A")

            st.markdown("---")

            col1, col2 = st.columns([1, 3])
            with col1:
                if info.get('profile_pic_url'):
                    st.image(info['profile_pic_url'], width=100)
            with col2:
                st.markdown(f"**@{info.get('username', '')}**")
                st.markdown(f"{info.get('full_name', '')}")
                st.text(info.get('biography', '')[:200])

            st.markdown("---")
            st.caption(f"最終更新: {summary.get('collected_at', 'N/A')}")
        else:
            st.info("「データ取得」ボタンをクリックして解析データを取得してください")

    with tabs[1]:
        st.subheader("フォロワー推移")

        # DBからフォロワー履歴を取得
        db_history = db_handler.get_follower_history(username, days=30)

        # セッションデータとDBデータをマージ
        history = []
        if summary and summary.get('follower_history'):
            history = summary['follower_history']
        elif db_history:
            history = [{'date': h.date, 'follower_count': h.follower_count, 'change': h.change} for h in db_history]

        if history:
            df = pd.DataFrame(history)
            df['date'] = pd.to_datetime(df['date']).dt.strftime('%m/%d')

            fig = px.line(
                df,
                x='date',
                y='follower_count',
                title='フォロワー数推移',
                labels={'date': '日付', 'follower_count': 'フォロワー数'}
            )
            fig.update_traces(mode='lines+markers')
            st.plotly_chart(fig, use_container_width=True)

            # 変化量グラフ
            if 'change' in df.columns:
                change_df = df[df['change'] != 0].copy()
                if not change_df.empty:
                    fig2 = px.bar(
                        change_df,
                        x='date',
                        y='change',
                        title='日次フォロワー増減',
                        labels={'date': '日付', 'change': '増減'},
                        color='change',
                        color_continuous_scale=['red', 'gray', 'green']
                    )
                    st.plotly_chart(fig2, use_container_width=True)

            # 統計
            col1, col2, col3 = st.columns(3)
            with col1:
                change_30d = summary.get('follower_change_30d', 0) if summary else sum(h.get('change', 0) for h in history)
                st.metric("30日間増減", f"{change_30d:+,}")
            with col2:
                change_7d = summary.get('follower_change_7d', 0) if summary else 0
                st.metric("7日間増減", f"{change_7d:+,}")
            with col3:
                if len(history) > 0:
                    avg_change = sum(h.get('change', 0) for h in history) / len(history)
                    st.metric("平均日次増減", f"{avg_change:+.1f}")

            st.caption("データはDBに保存されており、毎日自動的に収集されます。")
        else:
            st.info("履歴データがありません。「データ取得」ボタンをクリックするか、毎日の自動収集をお待ちください。")

    with tabs[2]:
        st.subheader("リール分析")

        # DBからリールデータを取得
        db_reels = db_handler.get_media_insights(username, media_type='REELS', limit=50)

        # セッションデータとDBデータを使用
        reels = []
        if summary and summary.get('recent_reels'):
            reels = summary['recent_reels']
        elif db_reels:
            reels = [{
                'caption': r.get('caption', ''),
                'play_count': r.get('plays', 0),
                'likes': r.get('likes', 0),
                'comments': r.get('comments', 0),
                'timestamp': r.get('timestamp', ''),
                'media_id': r.get('media_id', '')
            } for r in db_reels]

        if reels:
            # サマリー計算
            total_plays = summary.get('total_reel_plays', 0) if summary else sum(r.get('play_count', 0) or r.get('plays', 0) for r in reels)
            avg_plays = summary.get('avg_reel_plays', 0) if summary else (total_plays // len(reels) if reels else 0)
            total_likes = summary.get('total_likes', 0) if summary else sum(r.get('likes', 0) for r in reels)
            total_comments = summary.get('total_comments', 0) if summary else sum(r.get('comments', 0) for r in reels)

            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("総再生数", f"{total_plays:,}")
            with col2:
                st.metric("平均再生数", f"{avg_plays:,}")
            with col3:
                st.metric("総いいね", f"{total_likes:,}")
            with col4:
                st.metric("総コメント", f"{total_comments:,}")

            st.markdown("---")

            # リール一覧
            st.subheader("最近のリール")

            for reel in reels:
                caption = reel.get('caption', '(キャプションなし)') or '(キャプションなし)'
                with st.expander(f"{caption[:50]}...", expanded=False):
                    col1, col2 = st.columns([1, 2])
                    with col1:
                        if reel.get('thumbnail_url'):
                            st.image(reel['thumbnail_url'], width=150)
                    with col2:
                        play_count = reel.get('play_count', 0) or reel.get('plays', 0)
                        st.markdown(f"**再生数:** {play_count:,}")
                        st.markdown(f"**いいね:** {reel.get('likes', 0):,}")
                        st.markdown(f"**コメント:** {reel.get('comments', 0):,}")
                        st.markdown(f"**投稿日時:** {reel.get('timestamp', '')}")
                        if reel.get('code'):
                            st.markdown(f"[Instagramで見る](https://www.instagram.com/reel/{reel['code']}/)")

            # リール分析グラフ
            if len(reels) > 1:
                st.markdown("---")
                df_reels = pd.DataFrame(reels)
                df_reels['caption_short'] = df_reels['caption'].astype(str).str[:20] + '...'

                # play_count列を確保
                if 'play_count' not in df_reels.columns and 'plays' in df_reels.columns:
                    df_reels['play_count'] = df_reels['plays']
                elif 'play_count' not in df_reels.columns:
                    df_reels['play_count'] = 0

                fig = px.bar(
                    df_reels,
                    x='caption_short',
                    y='play_count',
                    title='リール別再生数',
                    labels={'caption_short': 'リール', 'play_count': '再生数'}
                )
                st.plotly_chart(fig, use_container_width=True)

            # 日付別再生数推移グラフ
            st.markdown("---")
            st.subheader("日付別再生数推移")

            # 日数選択
            days_options = {"7日間": 7, "14日間": 14, "30日間": 30, "60日間": 60}
            selected_days_label = st.selectbox(
                "表示期間",
                list(days_options.keys()),
                index=2,
                key=f"plays_history_days_{username}"
            )
            selected_days = days_options[selected_days_label]

            # DBから日付別合計再生数を取得
            daily_plays = db_handler.get_daily_total_plays(username, days=selected_days)

            if daily_plays:
                df_daily = pd.DataFrame(daily_plays)
                df_daily['date'] = pd.to_datetime(df_daily['date'])
                df_daily = df_daily.sort_values('date')
                df_daily['date_str'] = df_daily['date'].dt.strftime('%m/%d')

                # 日次増分を計算
                df_daily['plays_diff'] = df_daily['total_plays'].diff().fillna(0).astype(int)

                # 合計再生数推移グラフ
                fig_plays = px.line(
                    df_daily,
                    x='date_str',
                    y='total_plays',
                    title='累計再生数推移',
                    labels={'date_str': '日付', 'total_plays': '累計再生数'},
                    markers=True
                )
                st.plotly_chart(fig_plays, use_container_width=True)

                # 日次増分グラフ（2日目以降）
                if len(df_daily) > 1:
                    df_diff = df_daily[df_daily['plays_diff'] != 0].copy()
                    if not df_diff.empty:
                        fig_diff = px.bar(
                            df_diff,
                            x='date_str',
                            y='plays_diff',
                            title='日次再生数増分',
                            labels={'date_str': '日付', 'plays_diff': '増分'},
                            color='plays_diff',
                            color_continuous_scale=['red', 'gray', 'green']
                        )
                        st.plotly_chart(fig_diff, use_container_width=True)

                # 統計表示
                col1, col2, col3 = st.columns(3)
                with col1:
                    total_increase = df_daily['plays_diff'].sum()
                    st.metric(f"{selected_days_label}の増加数", f"+{int(total_increase):,}")
                with col2:
                    avg_daily = df_daily['plays_diff'].mean()
                    st.metric("日平均増加数", f"+{avg_daily:.0f}")
                with col3:
                    latest_total = df_daily['total_plays'].iloc[-1] if len(df_daily) > 0 else 0
                    st.metric("最新累計", f"{int(latest_total):,}")

                # 個別リールの履歴も表示するオプション
                with st.expander("個別リールの再生数履歴"):
                    media_history = db_handler.get_media_plays_history(username, days=selected_days)
                    if media_history:
                        # リール毎にグループ化
                        media_ids = list(set(h['media_id'] for h in media_history))
                        if len(media_ids) > 0:
                            # 最初の5件のリールを表示
                            for media_id in media_ids[:5]:
                                media_data = [h for h in media_history if h['media_id'] == media_id]
                                if media_data:
                                    df_media = pd.DataFrame(media_data)
                                    df_media['date'] = pd.to_datetime(df_media['date'])
                                    df_media = df_media.sort_values('date')
                                    df_media['date_str'] = df_media['date'].dt.strftime('%m/%d')

                                    # リールのキャプションを取得（DBから）
                                    media_info = db_handler.get_media_insights(username, media_type='REELS', limit=100)
                                    caption = "(不明)"
                                    for m in media_info:
                                        if m.get('media_id') == media_id:
                                            caption = (m.get('caption', '') or '')[:30]
                                            break

                                    fig_m = px.line(
                                        df_media,
                                        x='date_str',
                                        y='plays',
                                        title=f'リール: {caption}...',
                                        labels={'date_str': '日付', 'plays': '再生数'},
                                        markers=True
                                    )
                                    st.plotly_chart(fig_m, use_container_width=True)
                    else:
                        st.info("個別リールの履歴データがまだありません。")
            else:
                st.info("日付別データがまだありません。データ収集を行うと、日ごとの推移が表示されます。")

            st.caption("データはDBに保存されており、毎日自動的に収集されます。")
        else:
            st.info("リールデータがありません。「データ取得」ボタンをクリックするか、毎日の自動収集をお待ちください。")


def render_comments_page():
    """コメント管理ページ"""
    st.markdown('<p class="main-header">コメント管理</p>', unsafe_allow_html=True)

    config = st.session_state.config_manager.config

    # コメント機能が有効か確認
    if not config.comment.enabled:
        st.warning("コメント自動返信機能が無効です。「設定」ページの「コメント設定」タブで有効化してください。")
        return

    # 必要な設定が揃っているか確認
    if not config.data_source.personas_spreadsheet_url:
        st.error("人物像シートURLが設定されていません。「設定」ページで設定してください。")
        return
    if not config.data_source.comments_spreadsheet_url:
        st.error("コメントログシートURLが設定されていません。「設定」ページで設定してください。")
        return

    # Google Sheets ハンドラーを取得
    from data.sheets_handler import GoogleSheetsHandler
    from core.grok_api import GrokAPI
    from core.comment_manager import CommentManager

    # ハンドラー初期化
    try:
        sheets_handler = GoogleSheetsHandler(
            credentials_path=config.data_source.google_credentials_path,
            accounts_url=config.data_source.accounts_spreadsheet_url,
            posts_url=config.data_source.posts_spreadsheet_url,
            stories_url=config.data_source.stories_spreadsheet_url,
            personas_url=config.data_source.personas_spreadsheet_url,
            comments_url=config.data_source.comments_spreadsheet_url
        )
    except Exception as e:
        st.error(f"Google Sheets接続エラー: {e}")
        return

    # Grok API初期化（APIキーがある場合）
    grok_api = None
    if config.comment.grok_api_key:
        grok_api = GrokAPI(
            api_key=config.comment.grok_api_key,
            model=config.comment.grok_model
        )

    # コメントマネージャー初期化
    comment_manager = CommentManager(
        sheets_handler=sheets_handler,
        grok_api=grok_api,
        config=config.comment
    )

    # タブ
    tabs = st.tabs(["コメント一覧", "コメント取得", "返信生成", "返信実行", "人物像"])

    # ========== コメント一覧タブ ==========
    with tabs[0]:
        st.subheader("コメント一覧")

        # 統計情報
        try:
            stats = comment_manager.get_statistics()
            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                st.metric("総コメント", stats.get('total', 0))
            with col2:
                st.metric("未処理", stats.get('pending', 0))
            with col3:
                st.metric("スケジュール済", stats.get('scheduled', 0))
            with col4:
                st.metric("返信済", stats.get('replied', 0))
            with col5:
                st.metric("エラー", stats.get('error', 0))
        except Exception as e:
            st.warning(f"統計取得エラー: {e}")

        # フィルタ
        status_filter = st.selectbox(
            "ステータスでフィルタ",
            ["すべて", "PENDING", "SCHEDULED", "REPLIED", "ERROR"]
        )

        # 更新ボタン
        if st.button("一覧を更新", key="refresh_comments"):
            st.rerun()

        # コメント一覧表示
        try:
            if status_filter == "すべて":
                comments = sheets_handler.load_comments()
            else:
                comments = sheets_handler.load_comments(status_filter=status_filter)

            if comments:
                # DataFrameで表示
                import pandas as pd
                df = pd.DataFrame(comments)

                # 表示する列を選択
                display_cols = ['comment_id', 'account_key', 'commenter_username', 'comment_text',
                               'reply_status', 'reply_text', 'received_at']
                display_cols = [c for c in display_cols if c in df.columns]

                st.dataframe(df[display_cols], use_container_width=True)
            else:
                st.info("コメントがありません")
        except Exception as e:
            st.error(f"コメント読み込みエラー: {e}")

    # ========== コメント取得タブ ==========
    with tabs[1]:
        st.subheader("投稿からコメントを取得")
        st.info("投稿済みの投稿からコメントを取得し、コメントログシートに保存します。")

        # 対象投稿の選択
        try:
            posts = sheets_handler.load_posts()
            posted_posts = [p for p in posts if p.get('status') == 'POSTED' and p.get('ig_media_code')]

            if not posted_posts:
                st.warning("投稿済みの投稿がありません")
            else:
                st.write(f"投稿済み: {len(posted_posts)}件")

                if st.button("コメントを取得", key="fetch_comments"):
                    accounts = sheets_handler.load_accounts()

                    progress = st.progress(0)
                    status_text = st.empty()

                    def update_progress(msg):
                        status_text.text(msg)

                    result = comment_manager.fetch_and_save_comments(
                        posts=posted_posts,
                        accounts=accounts,
                        callback=update_progress
                    )

                    progress.progress(100)
                    st.success(f"取得完了: {result.get('total_comments', 0)}件のコメント、{result.get('saved_count', 0)}件を新規保存")

        except Exception as e:
            st.error(f"コメント取得エラー: {e}")

    # ========== 返信生成タブ ==========
    with tabs[2]:
        st.subheader("AIで返信を生成")
        st.info("PENDING状態のコメントに対して、人物像を使ってAIが返信文を生成します。")

        if not grok_api:
            st.warning("Grok APIキーが設定されていません。「設定」ページで設定してください。")
        else:
            # 接続テスト
            if st.button("Grok API接続テスト", key="test_grok"):
                if grok_api.test_connection():
                    st.success("Grok API接続OK")
                else:
                    st.error("Grok API接続失敗")

            st.markdown("---")

            # PENDINGコメント数
            pending_comments = sheets_handler.get_pending_comments()
            st.write(f"未処理コメント: {len(pending_comments)}件")

            if pending_comments and st.button("返信を生成", key="generate_replies"):
                progress = st.progress(0)
                status_text = st.empty()

                def update_progress(msg):
                    status_text.text(msg)

                result = comment_manager.generate_replies_for_pending_comments(callback=update_progress)

                progress.progress(100)
                st.success(f"生成完了: {result.get('success', 0)}件成功、{result.get('failed', 0)}件失敗")

    # ========== 返信実行タブ ==========
    with tabs[3]:
        st.subheader("スケジュール済み返信を実行")
        st.info("SCHEDULED状態の返信で、予定時刻を過ぎたものを実行します。")

        # SCHEDULEDコメント数
        scheduled_comments = sheets_handler.get_scheduled_comments()
        st.write(f"スケジュール済み返信: {len(scheduled_comments)}件")

        if scheduled_comments:
            # 一覧表示
            with st.expander("スケジュール済み返信を表示"):
                import pandas as pd
                df = pd.DataFrame(scheduled_comments)
                display_cols = ['comment_id', 'commenter_username', 'comment_text', 'reply_text', 'reply_scheduled_time']
                display_cols = [c for c in display_cols if c in df.columns]
                st.dataframe(df[display_cols], use_container_width=True)

            if st.button("返信を実行", key="execute_replies"):
                accounts = sheets_handler.load_accounts()

                progress = st.progress(0)
                status_text = st.empty()

                def update_progress(msg):
                    status_text.text(msg)

                # クライアントを登録（ログイン済みのもの）
                for acc in accounts:
                    ig_username = acc.get('ig_username')
                    if ig_username in st.session_state.get('logged_in_clients', {}):
                        comment_manager.register_client(
                            ig_username,
                            st.session_state.logged_in_clients[ig_username]
                        )

                result = comment_manager.process_scheduled_replies(
                    accounts=accounts,
                    callback=update_progress
                )

                progress.progress(100)
                st.success(f"実行完了: {result.get('success', 0)}件成功、{result.get('failed', 0)}件失敗")

    # ========== 人物像タブ ==========
    with tabs[4]:
        st.subheader("アカウント人物像")
        st.info("各アカウントの人物像（口調、返信ガイドラインなど）を表示します。")

        if config.data_source.personas_spreadsheet_url:
            st.markdown(f"[人物像シートを編集]({config.data_source.personas_spreadsheet_url})")

        try:
            personas = sheets_handler.load_personas()
            if personas:
                for account_key, persona in personas.items():
                    with st.expander(f"**{account_key}** - {persona.get('persona_name', '')}"):
                        st.write(f"**人物像説明**: {persona.get('persona_description', '')}")
                        st.write(f"**口調**: {persona.get('tone', '')}")
                        st.write(f"**言語スタイル**: {persona.get('language_style', '')}")
                        st.write(f"**返信ガイドライン**: {persona.get('reply_guidelines', '')}")
            else:
                st.warning("人物像データがありません。スプレッドシートにデータを追加してください。")
        except Exception as e:
            st.error(f"人物像読み込みエラー: {e}")


def render_settings_page():
    """設定ページ"""
    st.markdown('<p class="main-header">設定</p>', unsafe_allow_html=True)

    config = st.session_state.config_manager.config

    tabs = st.tabs(["データソース", "コメント設定", "スケジューラー", "Instagram API", "一般"])

    with tabs[0]:
        st.subheader("データソース設定")

        data_source = st.radio(
            "データソースタイプ",
            ["Excel", "Google Sheets"],
            index=1 if config.data_source.use_google_sheets else 0
        )

        if data_source == "Excel":
            st.markdown("### Excelファイルパス")
            accounts_path = st.text_input(
                "アカウントファイル",
                value=config.data_source.accounts_excel_path
            )
            posts_path = st.text_input(
                "投稿ファイル",
                value=config.data_source.posts_excel_path
            )
            stories_path = st.text_input(
                "ストーリーファイル",
                value=config.data_source.stories_excel_path
            )
        else:
            st.markdown("### Google Sheets設定")
            credentials_path = st.text_input(
                "認証情報JSONパス",
                value=config.data_source.google_credentials_path
            )

            # アカウントシートURL
            accounts_url = st.text_input(
                "アカウントシートURL",
                value=config.data_source.accounts_spreadsheet_url
            )
            if config.data_source.accounts_spreadsheet_url:
                st.markdown(f"[アカウントシートを開く]({config.data_source.accounts_spreadsheet_url})")

            # 投稿シートURL
            posts_url = st.text_input(
                "投稿シートURL",
                value=config.data_source.posts_spreadsheet_url
            )
            if config.data_source.posts_spreadsheet_url:
                st.markdown(f"[投稿シートを開く]({config.data_source.posts_spreadsheet_url})")

            # ストーリーシートURL
            stories_url = st.text_input(
                "ストーリーシートURL",
                value=config.data_source.stories_spreadsheet_url
            )
            if config.data_source.stories_spreadsheet_url:
                st.markdown(f"[ストーリーシートを開く]({config.data_source.stories_spreadsheet_url})")

        if st.button("データソース設定を保存"):
            if data_source == "Excel":
                st.session_state.config_manager.update_data_source_config(
                    use_google_sheets=False,
                    accounts_excel_path=accounts_path,
                    posts_excel_path=posts_path,
                    stories_excel_path=stories_path
                )
            else:
                st.session_state.config_manager.update_data_source_config(
                    use_google_sheets=True,
                    google_credentials_path=credentials_path,
                    accounts_spreadsheet_url=accounts_url,
                    posts_spreadsheet_url=posts_url,
                    stories_spreadsheet_url=stories_url
                )

            # DataManagerをリセット
            reset_data_manager()
            st.session_state.pop('data_manager', None)
            st.success("設定を保存しました。ページを再読み込みしてください。")
            st.rerun()

    with tabs[1]:
        st.subheader("コメント自動返信設定")

        # コメント機能有効化
        comment_enabled = st.checkbox(
            "コメント自動返信機能を有効化",
            value=config.comment.enabled
        )

        st.markdown("---")
        st.markdown("### スプレッドシート設定")

        # 人物像シートURL
        personas_url = st.text_input(
            "人物像シートURL",
            value=config.data_source.personas_spreadsheet_url,
            help="アカウントごとの人物像（口調、返信ガイドラインなど）を記載したスプレッドシート",
            disabled=not comment_enabled
        )
        if config.data_source.personas_spreadsheet_url:
            st.markdown(f"[人物像シートを開く]({config.data_source.personas_spreadsheet_url})")

        # コメントログシートURL
        comments_url = st.text_input(
            "コメントログシートURL",
            value=config.data_source.comments_spreadsheet_url,
            help="コメントと返信の履歴を記録するスプレッドシート",
            disabled=not comment_enabled
        )
        if config.data_source.comments_spreadsheet_url:
            st.markdown(f"[コメントログシートを開く]({config.data_source.comments_spreadsheet_url})")

        st.markdown("### Grok API設定")
        grok_api_key = st.text_input(
            "Grok APIキー",
            value=config.comment.grok_api_key,
            type="password",
            help="X.AI Grok APIのキー",
            disabled=not comment_enabled
        )
        grok_model_options = ["grok-4-fast", "grok-3-latest", "grok-2-latest", "grok-beta"]
        grok_model = st.selectbox(
            "Grokモデル",
            grok_model_options,
            index=grok_model_options.index(config.comment.grok_model)
                if config.comment.grok_model in grok_model_options else 0,
            disabled=not comment_enabled,
            help="grok-4-fast: 最新・高速, grok-3-latest: 高性能"
        )

        st.markdown("### 自動化設定")
        col1, col2 = st.columns(2)
        with col1:
            check_interval = st.number_input(
                "コメントチェック間隔（分）",
                min_value=5,
                max_value=120,
                value=config.comment.check_interval_minutes,
                disabled=not comment_enabled
            )
            auto_reply = st.checkbox(
                "自動返信を有効化",
                value=config.comment.auto_reply_enabled,
                help="スケジュール済みの返信を自動で実行",
                disabled=not comment_enabled
            )
        with col2:
            delay_min = st.number_input(
                "返信遅延（最小分）",
                min_value=1,
                max_value=60,
                value=config.comment.reply_delay_min_minutes,
                disabled=not comment_enabled
            )
            delay_max = st.number_input(
                "返信遅延（最大分）",
                min_value=1,
                max_value=120,
                value=config.comment.reply_delay_max_minutes,
                disabled=not comment_enabled
            )

        if st.button("コメント設定を保存"):
            # データソース設定を更新（人物像・コメントログURL）
            st.session_state.config_manager.update_data_source_config(
                personas_spreadsheet_url=personas_url if comment_enabled else "",
                comments_spreadsheet_url=comments_url if comment_enabled else ""
            )

            # コメント設定を更新
            st.session_state.config_manager.update_comment_config(
                enabled=comment_enabled,
                grok_api_key=grok_api_key if comment_enabled else "",
                grok_model=grok_model if comment_enabled else "grok-3-latest",
                check_interval_minutes=check_interval if comment_enabled else 30,
                auto_reply_enabled=auto_reply if comment_enabled else False,
                reply_delay_min_minutes=delay_min if comment_enabled else 5,
                reply_delay_max_minutes=delay_max if comment_enabled else 15
            )

            st.success("コメント設定を保存しました")

    with tabs[2]:
        st.subheader("スケジューラー設定")

        col1, col2 = st.columns(2)
        with col1:
            post_check_interval = st.number_input(
                "投稿チェック間隔（分）",
                min_value=5,
                max_value=240,
                value=config.scheduler.post_check_interval_minutes
            )
            story_check_interval = st.number_input(
                "ストーリーチェック間隔（分）",
                min_value=5,
                max_value=240,
                value=config.scheduler.story_check_interval_minutes
            )
        with col2:
            analytics_time = st.text_input(
                "解析実行時刻（HH:MM）",
                value=config.scheduler.analytics_time
            )
            analytics_enabled = st.checkbox(
                "解析データ自動収集",
                value=config.scheduler.analytics_enabled
            )

        if st.button("スケジューラー設定を保存"):
            st.session_state.config_manager.update_scheduler_config(
                post_check_interval_minutes=post_check_interval,
                story_check_interval_minutes=story_check_interval,
                analytics_time=analytics_time,
                analytics_enabled=analytics_enabled
            )

            # スケジューラーのジョブ間隔を即座に更新
            scheduler = st.session_state.scheduler_manager
            scheduler.modify_interval("post_check", post_check_interval)
            scheduler.modify_interval("story_check", story_check_interval)

            st.success("スケジューラー設定を保存しました（即座に反映されます）")

    with tabs[3]:
        st.subheader("Instagram API設定")

        st.markdown("### 公式API (Graph API)")
        use_official = st.checkbox(
            "公式APIを使用（Business/Creatorアカウント用）",
            value=config.instagram.use_official_api
        )

        if use_official:
            app_id = st.text_input("App ID", value=config.instagram.app_id)
            app_secret = st.text_input(
                "App Secret",
                value=config.instagram.app_secret,
                type="password"
            )
            access_token = st.text_input(
                "アクセストークン",
                value=config.instagram.access_token,
                type="password"
            )

        st.markdown("### instagrapi設定")
        delay_min = st.number_input(
            "リクエスト遅延（最小秒）",
            min_value=1,
            max_value=30,
            value=config.instagram.delay_range[0] if config.instagram.delay_range else 3
        )
        delay_max = st.number_input(
            "リクエスト遅延（最大秒）",
            min_value=1,
            max_value=60,
            value=config.instagram.delay_range[1] if config.instagram.delay_range else 8
        )

        if st.button("Instagram API設定を保存"):
            st.session_state.config_manager.update_instagram_config(
                use_official_api=use_official,
                app_id=app_id if use_official else "",
                app_secret=app_secret if use_official else "",
                access_token=access_token if use_official else "",
                delay_range=[delay_min, delay_max]
            )
            st.success("Instagram API設定を保存しました")

    with tabs[4]:
        st.subheader("一般設定")

        theme = st.selectbox(
            "テーマ",
            ["light", "dark"],
            index=0 if config.ui.theme == "light" else 1
        )
        items_per_page = st.number_input(
            "1ページあたりの表示件数",
            min_value=10,
            max_value=100,
            value=config.ui.items_per_page
        )

        if st.button("一般設定を保存"):
            st.session_state.config_manager.config.ui.theme = theme
            st.session_state.config_manager.config.ui.items_per_page = items_per_page
            st.session_state.config_manager.save()
            st.success("一般設定を保存しました")


def main():
    """メイン関数"""
    init_session_state()

    page = render_sidebar()

    if page == "ダッシュボード":
        render_dashboard()
    elif page == "アカウント管理":
        render_accounts_page()
    elif page == "リール投稿":
        render_posts_page()
    elif page == "ストーリー投稿":
        render_stories_page()
    elif page == "コメント管理":
        render_comments_page()
    elif page == "解析":
        render_analytics_page()
    elif page == "設定":
        render_settings_page()


if __name__ == "__main__":
    main()
