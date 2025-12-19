"""
アカウント管理モジュール
Instagram認証・セッション管理を担当
"""

import json
import time
import random
import base64
import hashlib
from pathlib import Path
from typing import Dict, Optional, Tuple, Callable, Any
from dataclasses import dataclass, asdict
from datetime import datetime
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from instagrapi import Client
from instagrapi.exceptions import (
    LoginRequired,
    ChallengeRequired,
    PleaseWaitFewMinutes,
    BadPassword,
    TwoFactorRequired,
    RecaptchaChallengeForm,
    FeedbackRequired,
    SelectContactPointRecoveryForm,
    ReloginAttemptExceeded
)


@dataclass
class AccountInfo:
    """アカウント情報"""
    username: str
    account_key: str
    is_active: bool = True
    max_reels_per_day: int = 10
    min_interval_minutes: int = 30
    proxy: str = ""
    ig_user_id: str = ""
    # 公式API用
    access_token: str = ""
    token_expires_at: str = ""


@dataclass
class SessionInfo:
    """セッション情報"""
    username: str
    user_id: str
    is_valid: bool
    last_validated: str
    error_message: str = ""


class AccountManager:
    """Instagramアカウント管理クラス"""

    # デバイス設定 (Samsung Galaxy S23)
    DEVICE_SETTINGS = {
        "app_version": "314.0.0.37.120",
        "android_version": 33,
        "android_release": "13.0",
        "dpi": "480dpi",
        "resolution": "1080x2400",
        "manufacturer": "samsung",
        "device": "SM-S911B",
        "model": "Galaxy S23",
        "cpu": "qcom",
        "version_code": "552419706"
    }

    # 暗号化用のソルト（本番環境では環境変数から取得することを推奨）
    _SALT = b'instagram_auto_manager_salt_v1'

    def __init__(self, sessions_dir: str = "sessions"):
        self.sessions_dir = Path(sessions_dir)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

        # ログイン済みクライアントをキャッシュ
        self.clients: Dict[str, Client] = {}

        # アカウント情報をキャッシュ
        self.accounts: Dict[str, AccountInfo] = {}

        # パスワード一時保存（自動再ログイン用）
        self._passwords: Dict[str, str] = {}

        # 暗号化キーを生成
        self._cipher = self._create_cipher()

        # 保存済み認証情報を読み込み
        self._load_saved_credentials()

    def _create_cipher(self) -> Fernet:
        """暗号化用のFernetインスタンスを作成"""
        # マシン固有のキーを生成（ユーザー名 + ホスト名）
        import socket
        import getpass
        machine_id = f"{getpass.getuser()}@{socket.gethostname()}".encode()

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self._SALT,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(machine_id))
        return Fernet(key)

    def _get_credentials_file(self) -> Path:
        """認証情報ファイルのパスを取得"""
        return self.sessions_dir / "credentials.enc"

    def _save_credentials(self, username: str, password: str):
        """認証情報を暗号化して保存"""
        creds_file = self._get_credentials_file()

        # 既存の認証情報を読み込み
        credentials = {}
        if creds_file.exists():
            try:
                with open(creds_file, 'rb') as f:
                    encrypted = f.read()
                decrypted = self._cipher.decrypt(encrypted)
                credentials = json.loads(decrypted.decode())
            except:
                credentials = {}

        # 新しい認証情報を追加
        credentials[username] = {
            'password': password,
            'saved_at': datetime.now().isoformat()
        }

        # 暗号化して保存
        encrypted = self._cipher.encrypt(json.dumps(credentials).encode())
        with open(creds_file, 'wb') as f:
            f.write(encrypted)

    def _load_saved_credentials(self):
        """保存済み認証情報を読み込み"""
        creds_file = self._get_credentials_file()
        if not creds_file.exists():
            return

        try:
            with open(creds_file, 'rb') as f:
                encrypted = f.read()
            decrypted = self._cipher.decrypt(encrypted)
            credentials = json.loads(decrypted.decode())

            for username, data in credentials.items():
                self._passwords[username] = data['password']

        except Exception as e:
            print(f"認証情報読み込みエラー: {e}")

    def _remove_saved_credentials(self, username: str):
        """保存済み認証情報を削除"""
        creds_file = self._get_credentials_file()
        if not creds_file.exists():
            return

        try:
            with open(creds_file, 'rb') as f:
                encrypted = f.read()
            decrypted = self._cipher.decrypt(encrypted)
            credentials = json.loads(decrypted.decode())

            if username in credentials:
                del credentials[username]

                encrypted = self._cipher.encrypt(json.dumps(credentials).encode())
                with open(creds_file, 'wb') as f:
                    f.write(encrypted)
        except:
            pass

    def get_saved_usernames(self) -> list:
        """保存済みのユーザー名一覧を取得"""
        return list(self._passwords.keys())

    def _get_session_path(self, username: str) -> Path:
        """セッションファイルパスを取得"""
        return self.sessions_dir / f"{username}_session.json"

    def _create_client(self, proxy: str = "") -> Client:
        """新しいClientインスタンスを作成"""
        cl = Client()

        # プロキシ設定
        if proxy:
            cl.set_proxy(proxy)

        # デバイス設定
        cl.set_device(self.DEVICE_SETTINGS)

        # リクエスト間隔設定（3〜8秒のランダム遅延）
        cl.delay_range = [3, 8]

        return cl

    def login(
        self,
        username: str,
        password: str,
        proxy: str = "",
        callback: Optional[Callable[[str], None]] = None
    ) -> Tuple[bool, str, Optional[Client]]:
        """
        Instagramにログイン

        Args:
            username: Instagramユーザー名
            password: パスワード
            proxy: プロキシURL（オプション）
            callback: 進捗コールバック関数

        Returns:
            (success, message, client)
        """
        def log(msg: str):
            if callback:
                callback(msg)

        try:
            log(f"ログイン開始: {username}")

            # 既存セッションチェック
            session_path = self._get_session_path(username)
            cl = self._create_client(proxy)

            if session_path.exists():
                log("既存セッションを読み込み中...")
                try:
                    cl.load_settings(session_path)
                    cl.login(username, password)

                    # セッション検証（軽量版）
                    log("セッション検証中...")
                    if cl.user_id:
                        cl.user_info(cl.user_id)
                    else:
                        cl.get_timeline_feed()

                    log(f"セッション復元成功: {username}")
                    self.clients[username] = cl
                    self._passwords[username] = password
                    # 認証情報を暗号化して保存
                    self._save_credentials(username, password)
                    return True, "セッション復元成功", cl

                except Exception as e:
                    log(f"セッション復元失敗、新規ログインを試行: {e}")
                    cl = self._create_client(proxy)

            # 新規ログイン
            log("新規ログイン中...")
            time.sleep(random.uniform(2, 4))

            cl.login(username, password)

            # セッション検証（軽量版）
            log("ログイン検証中...")
            if cl.user_id:
                cl.user_info(cl.user_id)
            else:
                cl.get_timeline_feed()

            # セッション保存
            log("セッション保存中...")
            cl.dump_settings(session_path)

            self.clients[username] = cl
            self._passwords[username] = password

            # 認証情報を暗号化して保存
            self._save_credentials(username, password)

            log(f"ログイン成功: {username}")
            return True, "ログイン成功", cl

        except ChallengeRequired as e:
            msg = "Instagram認証チャレンジが必要です。Instagramアプリで確認してください。"
            log(msg)
            return False, msg, None

        except TwoFactorRequired as e:
            msg = "二要素認証が必要です。二要素認証を一時的に無効にするか、アプリで認証してください。"
            log(msg)
            return False, msg, None

        except BadPassword as e:
            msg = "パスワードが間違っています。"
            log(msg)
            return False, msg, None

        except PleaseWaitFewMinutes as e:
            msg = "レート制限: 数分待ってから再試行してください（5-10分程度）。"
            log(msg)
            return False, msg, None

        except RecaptchaChallengeForm as e:
            msg = "reCAPTCHAチャレンジが必要です。Instagramアプリで手動ログインしてください。"
            log(msg)
            return False, msg, None

        except FeedbackRequired as e:
            msg = f"Instagramからのフィードバック: {str(e)}。アカウントがブロックされている可能性があります。"
            log(msg)
            return False, msg, None

        except SelectContactPointRecoveryForm as e:
            msg = "アカウント復旧が必要です。Instagramアプリで確認してください。"
            log(msg)
            return False, msg, None

        except ReloginAttemptExceeded as e:
            msg = "再ログイン試行回数超過。しばらく待ってから再試行してください。"
            log(msg)
            return False, msg, None

        except Exception as e:
            error_str = str(e)
            # よくあるエラーメッセージを解析
            if "challenge_required" in error_str.lower():
                msg = "認証チャレンジが必要です。Instagramアプリで不審なログインを承認してください。"
            elif "checkpoint_required" in error_str.lower():
                msg = "セキュリティチェックポイントが必要です。Instagramアプリで確認してください。"
            elif "bad_password" in error_str.lower():
                msg = "パスワードが間違っています。"
            elif "rate_limit" in error_str.lower() or "wait" in error_str.lower():
                msg = "レート制限: しばらく待ってから再試行してください。"
            elif "num_results" in error_str.lower() and "0" in error_str:
                msg = "タイムライン取得失敗: アカウント制限の可能性があります。\n" \
                      "1. Instagramアプリで正常にログインできるか確認\n" \
                      "2. アカウントが一時的に制限されていないか確認\n" \
                      "3. 数時間待ってから再試行"
            elif "Sorry, there was a problem" in error_str:
                msg = "Instagram側でエラーが発生しました。以下を確認してください:\n" \
                      "1. Instagramアプリで不審なログインの通知がないか確認\n" \
                      "2. 数分待ってから再試行\n" \
                      "3. VPN/プロキシを使用している場合は無効にする"
            elif "Unknown" in error_str and "response" in error_str.lower():
                msg = "Instagram API応答エラー: セッションが無効か、アカウントに制限がかかっている可能性があります。\n" \
                      "セッションを削除して再ログインを試してください。"
            else:
                msg = f"ログインエラー: {error_str}"
            log(msg)
            return False, msg, None

    def get_client(self, username: str) -> Optional[Client]:
        """ログイン済みClientを取得"""
        return self.clients.get(username)

    def is_logged_in(self, username: str) -> bool:
        """ログイン状態を確認"""
        return username in self.clients

    def validate_session(
        self,
        username: str,
        callback: Optional[Callable[[str], None]] = None
    ) -> Tuple[bool, str]:
        """
        セッションの有効性を検証

        Returns:
            (is_valid, message)
        """
        client = self.clients.get(username)
        if not client:
            return False, "クライアントが見つかりません"

        try:
            if callback:
                callback(f"セッション検証中: {username}")

            # user_idを使った軽量な検証（timeline_feedより制限にかかりにくい）
            user_id = client.user_id
            if user_id:
                # 自分のuser_idで情報取得を試行
                client.user_info(user_id)
                return True, "セッション有効"
            else:
                # フォールバック: タイムラインフィード取得
                client.get_timeline_feed()
                return True, "セッション有効"

        except LoginRequired:
            return False, "セッション期限切れ"

        except Exception as e:
            error_str = str(e)
            if "num_results" in error_str.lower() and "0" in error_str:
                # timeline_feedが空でも投稿は可能な場合がある
                # user_idが取得できていればセッションは有効とみなす
                if client.user_id:
                    return True, "セッション有効（タイムライン空）"
            return False, f"検証エラー: {error_str}"

    def ensure_logged_in(
        self,
        username: str,
        password: str = "",
        proxy: str = "",
        callback: Optional[Callable[[str], None]] = None
    ) -> Tuple[bool, str, Optional[Client]]:
        """
        ログイン状態を確認し、必要なら再ログイン

        Args:
            username: ユーザー名
            password: パスワード（空の場合はキャッシュを使用）
            proxy: プロキシURL
            callback: コールバック関数

        Returns:
            (success, message, client)
        """
        # 既存クライアントチェック
        if username in self.clients:
            is_valid, msg = self.validate_session(username, callback)
            if is_valid:
                return True, "既存セッション有効", self.clients[username]

        # パスワード取得
        pwd = password or self._passwords.get(username, "")
        if not pwd:
            return False, "パスワードが必要です", None

        # 再ログイン
        return self.login(username, pwd, proxy, callback)

    def logout(self, username: str) -> bool:
        """ログアウト"""
        if username in self.clients:
            try:
                self.clients[username].logout()
            except:
                pass
            del self.clients[username]

        if username in self._passwords:
            del self._passwords[username]

        # セッションファイル削除
        session_path = self._get_session_path(username)
        if session_path.exists():
            session_path.unlink()

        return True

    def get_user_info(self, username: str) -> Optional[Dict[str, Any]]:
        """ユーザー情報を取得"""
        client = self.clients.get(username)
        if not client:
            return None

        try:
            user_info = client.user_info_by_username(username)
            return {
                'user_id': str(user_info.pk),
                'username': user_info.username,
                'full_name': user_info.full_name,
                'biography': user_info.biography,
                'follower_count': user_info.follower_count,
                'following_count': user_info.following_count,
                'media_count': user_info.media_count,
                'is_business': user_info.is_business,
                'profile_pic_url': str(user_info.profile_pic_url) if user_info.profile_pic_url else ""
            }
        except Exception as e:
            print(f"ユーザー情報取得エラー: {e}")
            return None

    def get_all_session_status(self) -> Dict[str, SessionInfo]:
        """全セッションのステータスを取得"""
        status = {}

        # ファイルから全セッションを列挙
        for session_file in self.sessions_dir.glob("*_session.json"):
            username = session_file.stem.replace("_session", "")

            if username in self.clients:
                is_valid, msg = self.validate_session(username)
                status[username] = SessionInfo(
                    username=username,
                    user_id=str(self.clients[username].user_id) if self.clients[username].user_id else "",
                    is_valid=is_valid,
                    last_validated=datetime.now().isoformat(),
                    error_message="" if is_valid else msg
                )
            else:
                status[username] = SessionInfo(
                    username=username,
                    user_id="",
                    is_valid=False,
                    last_validated="",
                    error_message="未ログイン"
                )

        return status

    def register_account(self, account_info: AccountInfo) -> None:
        """アカウント情報を登録"""
        self.accounts[account_info.account_key] = account_info

    def get_account(self, account_key: str) -> Optional[AccountInfo]:
        """アカウント情報を取得"""
        return self.accounts.get(account_key)

    def get_all_accounts(self) -> Dict[str, AccountInfo]:
        """全アカウント情報を取得"""
        return self.accounts.copy()

    def auto_login(
        self,
        username: str,
        proxy: str = "",
        callback: Optional[Callable[[str], None]] = None
    ) -> Tuple[bool, str, Optional[Client]]:
        """
        保存された認証情報を使用して自動ログイン

        Args:
            username: ユーザー名
            proxy: プロキシURL
            callback: コールバック関数

        Returns:
            (success, message, client)
        """
        # 保存されたパスワードを取得
        password = self._passwords.get(username, "")
        if not password:
            return False, "保存された認証情報がありません", None

        return self.login(username, password, proxy, callback)

    def auto_login_if_needed(
        self,
        username: str,
        proxy: str = "",
        callback: Optional[Callable[[str], None]] = None
    ) -> Tuple[bool, str, Optional[Client]]:
        """
        セッションが無効な場合のみ自動ログインを実行

        Args:
            username: ユーザー名
            proxy: プロキシURL
            callback: コールバック関数

        Returns:
            (success, message, client)
        """
        # 既存クライアントがあれば検証
        if username in self.clients:
            is_valid, msg = self.validate_session(username, callback)
            if is_valid:
                return True, "セッション有効", self.clients[username]

        # セッション無効または存在しない場合、自動ログイン
        if callback:
            callback(f"セッション期限切れ: {username} - 自動ログイン実行中...")

        return self.auto_login(username, proxy, callback)

    def get_all_valid_clients(
        self,
        callback: Optional[Callable[[str], None]] = None
    ) -> Dict[str, Client]:
        """
        全ての有効なクライアントを取得（自動ログイン含む）

        Returns:
            {username: client} の辞書
        """
        valid_clients = {}

        # 保存されているユーザー名を取得
        for username in self.get_saved_usernames():
            success, msg, client = self.auto_login_if_needed(username, callback=callback)
            if success and client:
                valid_clients[username] = client

        return valid_clients


# シングルトンインスタンス
_account_manager: Optional[AccountManager] = None


def get_account_manager(sessions_dir: str = "sessions") -> AccountManager:
    """AccountManagerのシングルトンインスタンスを取得"""
    global _account_manager
    if _account_manager is None:
        _account_manager = AccountManager(sessions_dir)
    return _account_manager
