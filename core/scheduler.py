"""
スケジューラーモジュール
APSchedulerを使用した定期ジョブ管理を担当
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass
from enum import Enum

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import (
    EVENT_JOB_EXECUTED,
    EVENT_JOB_ERROR,
    EVENT_JOB_MISSED,
    JobExecutionEvent
)

# ロギング設定
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class JobType(Enum):
    """ジョブタイプ"""
    POST_CHECK = "post_check"
    STORY_CHECK = "story_check"
    ANALYTICS_COLLECT = "analytics_collect"
    SESSION_VALIDATE = "session_validate"
    CLEANUP = "cleanup"


@dataclass
class JobInfo:
    """ジョブ情報"""
    job_id: str
    job_type: JobType
    description: str
    is_enabled: bool = True
    last_run: Optional[datetime] = None
    next_run: Optional[datetime] = None
    last_result: str = ""
    run_count: int = 0
    error_count: int = 0


class SchedulerManager:
    """APScheduler管理クラス"""

    def __init__(self):
        self.scheduler = BackgroundScheduler(
            timezone='Asia/Tokyo',
            job_defaults={
                'coalesce': True,  # 複数の実行が溜まった場合は1回にまとめる
                'max_instances': 1,  # 同時実行は1インスタンスまで
                'misfire_grace_time': 60  # 実行遅延の許容時間（秒）
            }
        )

        # ジョブ情報の追跡
        self.job_info: Dict[str, JobInfo] = {}

        # コールバック関数の登録
        self.job_callbacks: Dict[str, Callable] = {}

        # イベントリスナー追加
        self.scheduler.add_listener(
            self._on_job_executed,
            EVENT_JOB_EXECUTED
        )
        self.scheduler.add_listener(
            self._on_job_error,
            EVENT_JOB_ERROR
        )
        self.scheduler.add_listener(
            self._on_job_missed,
            EVENT_JOB_MISSED
        )

        # UIへの通知コールバック
        self.ui_callback: Optional[Callable[[str, str], None]] = None

    def _on_job_executed(self, event: JobExecutionEvent):
        """ジョブ実行完了時のコールバック"""
        job_id = event.job_id
        if job_id in self.job_info:
            self.job_info[job_id].last_run = datetime.now()
            self.job_info[job_id].run_count += 1
            self.job_info[job_id].last_result = "成功"

            # 次回実行時刻を更新
            job = self.scheduler.get_job(job_id)
            if job:
                self.job_info[job_id].next_run = job.next_run_time

        logger.info(f"ジョブ実行完了: {job_id}")

        if self.ui_callback:
            self.ui_callback(job_id, "completed")

    def _on_job_error(self, event: JobExecutionEvent):
        """ジョブエラー時のコールバック"""
        job_id = event.job_id
        if job_id in self.job_info:
            self.job_info[job_id].last_run = datetime.now()
            self.job_info[job_id].error_count += 1
            self.job_info[job_id].last_result = f"エラー: {str(event.exception)}"

        logger.error(f"ジョブエラー: {job_id} - {event.exception}")

        if self.ui_callback:
            self.ui_callback(job_id, "error")

    def _on_job_missed(self, event: JobExecutionEvent):
        """ジョブ実行ミス時のコールバック"""
        job_id = event.job_id
        logger.warning(f"ジョブ実行ミス: {job_id}")

        if self.ui_callback:
            self.ui_callback(job_id, "missed")

    def start(self) -> bool:
        """スケジューラーを開始"""
        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("スケジューラー開始")
            return True
        return False

    def stop(self, wait: bool = True) -> bool:
        """スケジューラーを停止"""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=wait)
            logger.info("スケジューラー停止")
            return True
        return False

    def restart(self) -> bool:
        """スケジューラーを再起動（設定変更を反映）"""
        try:
            # 停止中の場合は新しいスケジューラーを作成
            if not self.scheduler.running:
                self.scheduler = BackgroundScheduler(
                    timezone='Asia/Tokyo',
                    job_defaults={
                        'coalesce': True,
                        'max_instances': 1,
                        'misfire_grace_time': 60
                    }
                )
                # イベントリスナーを再登録
                self.scheduler.add_listener(self._on_job_executed, EVENT_JOB_EXECUTED)
                self.scheduler.add_listener(self._on_job_error, EVENT_JOB_ERROR)
                self.scheduler.add_listener(self._on_job_missed, EVENT_JOB_MISSED)

            self.scheduler.start()
            logger.info("スケジューラー再起動")
            return True
        except Exception as e:
            logger.error(f"スケジューラー再起動エラー: {e}")
            return False

    def is_running(self) -> bool:
        """スケジューラー実行状態を取得"""
        return self.scheduler.running

    def add_interval_job(
        self,
        job_id: str,
        job_type: JobType,
        func: Callable,
        description: str,
        minutes: int = 30,
        start_now: bool = False,
        **kwargs
    ) -> bool:
        """
        インターバルジョブを追加

        Args:
            job_id: ジョブID
            job_type: ジョブタイプ
            func: 実行関数
            description: 説明
            minutes: 実行間隔（分）
            start_now: 今すぐ初回実行するか
            **kwargs: 実行関数への追加引数

        Returns:
            成功/失敗
        """
        try:
            # 既存ジョブがあれば削除
            if self.scheduler.get_job(job_id):
                self.scheduler.remove_job(job_id)

            # ジョブ追加
            trigger = IntervalTrigger(minutes=minutes)
            job = self.scheduler.add_job(
                func,
                trigger=trigger,
                id=job_id,
                kwargs=kwargs,
                replace_existing=True
            )

            # ジョブ情報登録
            next_run = None
            try:
                next_run = job.next_run_time
            except AttributeError:
                pass

            self.job_info[job_id] = JobInfo(
                job_id=job_id,
                job_type=job_type,
                description=description,
                is_enabled=True,
                next_run=next_run
            )

            # コールバック登録
            self.job_callbacks[job_id] = func

            logger.info(f"インターバルジョブ追加: {job_id} (間隔: {minutes}分)")

            # 即時実行
            if start_now:
                self.run_job_now(job_id)

            return True

        except Exception as e:
            logger.error(f"ジョブ追加エラー: {e}")
            return False

    def add_cron_job(
        self,
        job_id: str,
        job_type: JobType,
        func: Callable,
        description: str,
        hour: int = 0,
        minute: int = 0,
        day_of_week: str = '*',
        **kwargs
    ) -> bool:
        """
        Cronジョブを追加

        Args:
            job_id: ジョブID
            job_type: ジョブタイプ
            func: 実行関数
            description: 説明
            hour: 実行時刻（時）
            minute: 実行時刻（分）
            day_of_week: 曜日 ('mon-fri', '*', etc.)
            **kwargs: 実行関数への追加引数

        Returns:
            成功/失敗
        """
        try:
            # 既存ジョブがあれば削除
            if self.scheduler.get_job(job_id):
                self.scheduler.remove_job(job_id)

            # ジョブ追加
            trigger = CronTrigger(
                hour=hour,
                minute=minute,
                day_of_week=day_of_week
            )
            job = self.scheduler.add_job(
                func,
                trigger=trigger,
                id=job_id,
                kwargs=kwargs,
                replace_existing=True
            )

            # ジョブ情報登録
            next_run = None
            try:
                next_run = job.next_run_time
            except AttributeError:
                pass

            self.job_info[job_id] = JobInfo(
                job_id=job_id,
                job_type=job_type,
                description=description,
                is_enabled=True,
                next_run=next_run
            )

            # コールバック登録
            self.job_callbacks[job_id] = func

            logger.info(f"Cronジョブ追加: {job_id} ({hour}:{minute:02d})")

            return True

        except Exception as e:
            logger.error(f"ジョブ追加エラー: {e}")
            return False

    def remove_job(self, job_id: str) -> bool:
        """ジョブを削除"""
        try:
            if self.scheduler.get_job(job_id):
                self.scheduler.remove_job(job_id)

            if job_id in self.job_info:
                del self.job_info[job_id]

            if job_id in self.job_callbacks:
                del self.job_callbacks[job_id]

            logger.info(f"ジョブ削除: {job_id}")
            return True

        except Exception as e:
            logger.error(f"ジョブ削除エラー: {e}")
            return False

    def pause_job(self, job_id: str) -> bool:
        """ジョブを一時停止"""
        try:
            self.scheduler.pause_job(job_id)
            if job_id in self.job_info:
                self.job_info[job_id].is_enabled = False
            logger.info(f"ジョブ一時停止: {job_id}")
            return True
        except Exception as e:
            logger.error(f"ジョブ一時停止エラー: {e}")
            return False

    def resume_job(self, job_id: str) -> bool:
        """ジョブを再開"""
        try:
            self.scheduler.resume_job(job_id)
            if job_id in self.job_info:
                self.job_info[job_id].is_enabled = True
            logger.info(f"ジョブ再開: {job_id}")
            return True
        except Exception as e:
            logger.error(f"ジョブ再開エラー: {e}")
            return False

    def run_job_now(self, job_id: str) -> bool:
        """ジョブを即座に実行"""
        try:
            job = self.scheduler.get_job(job_id)
            if job:
                job.modify(next_run_time=datetime.now())
                logger.info(f"ジョブ即時実行: {job_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"ジョブ即時実行エラー: {e}")
            return False

    def get_job_info(self, job_id: str) -> Optional[JobInfo]:
        """ジョブ情報を取得"""
        return self.job_info.get(job_id)

    def get_all_jobs(self) -> List[JobInfo]:
        """全ジョブ情報を取得"""
        # 次回実行時刻を更新
        for job_id, info in self.job_info.items():
            job = self.scheduler.get_job(job_id)
            if job:
                info.next_run = job.next_run_time

        return list(self.job_info.values())

    def get_jobs_by_type(self, job_type: JobType) -> List[JobInfo]:
        """タイプ別ジョブ情報を取得"""
        return [
            info for info in self.job_info.values()
            if info.job_type == job_type
        ]

    def modify_interval(self, job_id: str, minutes: int) -> bool:
        """インターバルジョブの間隔を変更"""
        try:
            job = self.scheduler.get_job(job_id)
            if job:
                trigger = IntervalTrigger(minutes=minutes)
                job.reschedule(trigger)
                logger.info(f"ジョブ間隔変更: {job_id} -> {minutes}分")
                return True
            return False
        except Exception as e:
            logger.error(f"ジョブ間隔変更エラー: {e}")
            return False

    def set_ui_callback(self, callback: Callable[[str, str], None]) -> None:
        """UI通知コールバックを設定"""
        self.ui_callback = callback

    def setup_default_jobs(
        self,
        post_check_func: Callable,
        story_check_func: Callable,
        analytics_func: Callable,
        post_check_minutes: int = 30,
        story_check_minutes: int = 60,
        analytics_hour: int = 0,
        analytics_minute: int = 0
    ) -> None:
        """
        デフォルトジョブをセットアップ

        Args:
            post_check_func: 投稿チェック関数
            story_check_func: ストーリーチェック関数
            analytics_func: 解析データ収集関数
            post_check_minutes: 投稿チェック間隔（分）
            story_check_minutes: ストーリーチェック間隔（分）
            analytics_hour: 解析実行時刻（時）
            analytics_minute: 解析実行時刻（分）
        """
        # 投稿チェック
        self.add_interval_job(
            job_id="post_check",
            job_type=JobType.POST_CHECK,
            func=post_check_func,
            description="スケジュール投稿チェック",
            minutes=post_check_minutes
        )

        # ストーリーチェック
        self.add_interval_job(
            job_id="story_check",
            job_type=JobType.STORY_CHECK,
            func=story_check_func,
            description="ストーリー投稿チェック",
            minutes=story_check_minutes
        )

        # 解析データ収集（毎日指定時刻）
        self.add_cron_job(
            job_id="analytics_collect",
            job_type=JobType.ANALYTICS_COLLECT,
            func=analytics_func,
            description="解析データ収集",
            hour=analytics_hour,
            minute=analytics_minute
        )

        logger.info("デフォルトジョブセットアップ完了")


# シングルトンインスタンス
_scheduler_manager: Optional[SchedulerManager] = None


def get_scheduler_manager() -> SchedulerManager:
    """SchedulerManagerのシングルトンインスタンスを取得"""
    global _scheduler_manager
    if _scheduler_manager is None:
        _scheduler_manager = SchedulerManager()
    return _scheduler_manager
