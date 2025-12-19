"""
Google Driveダウンロードユーティリティ
共有リンクからファイルをダウンロード
動画の長さ調整機能も含む
"""

import re
import requests
from pathlib import Path
from typing import Optional, Tuple
import tempfile
import os

# Instagram Stories の動画長さ制限
STORY_MIN_DURATION = 3.0   # 最小3秒
STORY_MAX_DURATION = 60.0  # 最大60秒


def get_video_duration(video_path: str) -> Optional[float]:
    """
    動画の長さを取得（秒）

    Args:
        video_path: 動画ファイルのパス

    Returns:
        動画の長さ（秒）、取得失敗時はNone
    """
    try:
        from moviepy.editor import VideoFileClip
        with VideoFileClip(video_path) as clip:
            return clip.duration
    except Exception as e:
        print(f"動画長さ取得エラー: {e}")
        return None


def trim_video_for_story(
    video_path: str,
    max_duration: float = STORY_MAX_DURATION,
    output_folder: Optional[str] = None
) -> Tuple[bool, str, bool]:
    """
    ストーリー用に動画をトリミング

    Args:
        video_path: 元の動画ファイルパス
        max_duration: 最大長さ（秒）
        output_folder: 出力先フォルダ（Noneの場合は一時フォルダ）

    Returns:
        (成功フラグ, ファイルパス, トリミングしたかどうか)
    """
    try:
        from moviepy.editor import VideoFileClip

        # 動画を読み込み
        clip = VideoFileClip(video_path)
        duration = clip.duration

        # トリミング不要の場合
        if duration <= max_duration:
            clip.close()
            return True, video_path, False

        # 出力先
        if output_folder:
            output_dir = Path(output_folder)
        else:
            output_dir = Path(tempfile.gettempdir()) / "instagram_auto_manager"
        output_dir.mkdir(parents=True, exist_ok=True)

        # 出力ファイル名
        original_name = Path(video_path).stem
        output_path = output_dir / f"{original_name}_trimmed.mp4"

        # トリミング（最初のmax_duration秒）
        trimmed_clip = clip.subclip(0, max_duration)

        # 書き出し
        trimmed_clip.write_videofile(
            str(output_path),
            codec='libx264',
            audio_codec='aac',
            temp_audiofile=str(output_dir / f"temp_audio_{original_name}.m4a"),
            remove_temp=True,
            logger=None  # ログ出力を抑制
        )

        trimmed_clip.close()
        clip.close()

        print(f"動画トリミング完了: {duration:.1f}秒 -> {max_duration}秒")
        return True, str(output_path), True

    except Exception as e:
        print(f"動画トリミングエラー: {e}")
        return False, f"トリミングエラー: {str(e)}", False


def prepare_video_for_story(
    video_path: str,
    temp_folder: Optional[str] = None
) -> Tuple[bool, str, bool]:
    """
    ストーリー投稿用に動画を準備（長さチェック・トリミング）

    Args:
        video_path: 動画ファイルパス
        temp_folder: 一時ファイルの保存先

    Returns:
        (成功フラグ, ファイルパス, 一時ファイルかどうか)
    """
    # 動画の長さを確認
    duration = get_video_duration(video_path)

    if duration is None:
        # 長さが取得できない場合はそのまま使用
        return True, video_path, False

    # 短すぎる場合
    if duration < STORY_MIN_DURATION:
        return False, f"動画が短すぎます（{duration:.1f}秒）。ストーリーは最低{STORY_MIN_DURATION}秒必要です。", False

    # 長すぎる場合はトリミング
    if duration > STORY_MAX_DURATION:
        print(f"動画が長すぎます（{duration:.1f}秒）。{STORY_MAX_DURATION}秒にトリミングします...")
        return trim_video_for_story(video_path, STORY_MAX_DURATION, temp_folder)

    # 適切な長さの場合
    return True, video_path, False


def extract_file_id(url: str) -> Optional[str]:
    """
    Google DriveのURLからファイルIDを抽出

    対応形式:
    - https://drive.google.com/file/d/{FILE_ID}/view?usp=sharing
    - https://drive.google.com/file/d/{FILE_ID}/view?usp=drive_link
    - https://drive.google.com/open?id={FILE_ID}
    - https://drive.google.com/uc?id={FILE_ID}
    """
    patterns = [
        r'/file/d/([a-zA-Z0-9_-]+)',  # /file/d/FILE_ID/
        r'[?&]id=([a-zA-Z0-9_-]+)',   # ?id=FILE_ID or &id=FILE_ID
    ]

    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)

    return None


def is_google_drive_url(url: str) -> bool:
    """Google DriveのURLかどうかを判定"""
    return 'drive.google.com' in url if url else False


def download_from_google_drive(
    url: str,
    dest_folder: Optional[str] = None,
    filename: Optional[str] = None
) -> Tuple[bool, str, str]:
    """
    Google Driveからファイルをダウンロード

    Args:
        url: Google Driveの共有リンク
        dest_folder: 保存先フォルダ（Noneの場合は一時フォルダ）
        filename: 保存ファイル名（Noneの場合は自動決定）

    Returns:
        (成功フラグ, ファイルパス or エラーメッセージ, ファイルパス)
    """
    file_id = extract_file_id(url)
    if not file_id:
        return False, "Google DriveのファイルIDを抽出できません", ""

    # ダウンロードURL
    download_url = f"https://drive.google.com/uc?export=download&id={file_id}"

    try:
        session = requests.Session()

        # 最初のリクエスト
        response = session.get(download_url, stream=True, timeout=30)

        # 大きいファイルの場合、確認ページが表示される
        # confirm tokenを探す
        confirm_token = None
        for key, value in response.cookies.items():
            if key.startswith('download_warning'):
                confirm_token = value
                break

        if confirm_token:
            download_url = f"{download_url}&confirm={confirm_token}"
            response = session.get(download_url, stream=True, timeout=60)

        # Content-Dispositionからファイル名を取得
        if not filename:
            content_disp = response.headers.get('Content-Disposition', '')
            if 'filename=' in content_disp:
                # filename="xxx.mp4" または filename*=UTF-8''xxx.mp4 形式
                match = re.search(r'filename[*]?=["\']?([^"\';\n]+)', content_disp)
                if match:
                    filename = match.group(1)
                    # UTF-8エンコードされている場合
                    if filename.startswith("UTF-8''"):
                        filename = requests.utils.unquote(filename[7:])

        # ファイル名が取得できなかった場合
        if not filename:
            # Content-Typeから拡張子を推測
            content_type = response.headers.get('Content-Type', '')
            if 'video/mp4' in content_type:
                filename = f"{file_id}.mp4"
            elif 'video' in content_type:
                filename = f"{file_id}.mp4"
            elif 'image/jpeg' in content_type:
                filename = f"{file_id}.jpg"
            elif 'image/png' in content_type:
                filename = f"{file_id}.png"
            else:
                filename = f"{file_id}.mp4"  # デフォルトはmp4

        # 保存先フォルダ
        if dest_folder:
            save_dir = Path(dest_folder)
            save_dir.mkdir(parents=True, exist_ok=True)
        else:
            save_dir = Path(tempfile.gettempdir()) / "instagram_auto_manager"
            save_dir.mkdir(parents=True, exist_ok=True)

        file_path = save_dir / filename

        # ファイル保存
        with open(file_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=32768):
                if chunk:
                    f.write(chunk)

        # ファイルサイズ確認
        file_size = file_path.stat().st_size
        if file_size < 1000:  # 1KB未満はエラーの可能性
            # HTMLエラーページかもしれないので確認
            with open(file_path, 'rb') as f:
                content = f.read(500)
                if b'<!DOCTYPE html>' in content or b'<html' in content:
                    file_path.unlink()  # エラーファイルを削除
                    return False, "ファイルにアクセスできません（共有設定を確認してください）", ""

        return True, str(file_path), str(file_path)

    except requests.exceptions.Timeout:
        return False, "ダウンロードがタイムアウトしました", ""
    except requests.exceptions.RequestException as e:
        return False, f"ダウンロードエラー: {str(e)}", ""
    except Exception as e:
        return False, f"予期せぬエラー: {str(e)}", ""


def cleanup_temp_file(file_path: str) -> bool:
    """一時ファイルを削除"""
    try:
        path = Path(file_path)
        if path.exists():
            path.unlink()
            return True
        return False
    except Exception:
        return False


def get_video_file(video_path: str, temp_folder: Optional[str] = None) -> Tuple[bool, str, bool]:
    """
    動画ファイルを取得（ローカルまたはGoogle Driveから）

    Args:
        video_path: ローカルパスまたはGoogle DriveのURL
        temp_folder: 一時ファイルの保存先

    Returns:
        (成功フラグ, ファイルパス, 一時ファイルかどうか)
    """
    if not video_path:
        return False, "動画パスが指定されていません", False

    # Google DriveのURLかチェック
    if is_google_drive_url(video_path):
        success, result, file_path = download_from_google_drive(video_path, temp_folder)
        if success:
            return True, file_path, True  # 一時ファイル
        else:
            return False, result, False

    # ローカルファイル
    local_path = Path(video_path)
    if local_path.exists():
        return True, str(local_path), False  # ローカルファイル
    else:
        return False, f"ファイルが見つかりません: {video_path}", False
