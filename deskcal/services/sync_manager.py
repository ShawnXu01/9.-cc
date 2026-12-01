"""Gist 同步管理器：定时轮询 + 手动立即同步。

网络调用（pull/merge/push）全部在后台 QThread 里做，结果通过信号送回主线程后才真正
写入 TaskStore——这样所有跨线程共享的可变状态（store 的字典）只在主线程被修改，
避免后台线程和 UI 线程同时改同一份数据。失败时只记日志、发状态信号，不弹错误框。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal

from deskcal.core.calendar_metadata import CalendarMetadata
from deskcal.core.storage import TaskStore
from deskcal.core.sync import SyncProvider, merge_payloads

logger = logging.getLogger("deskcal.sync")

DEFAULT_SYNC_INTERVAL_MS = 5 * 60 * 1000  # 5 分钟


class _SyncOnceThread(QThread):
    succeeded = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, provider: SyncProvider, local_payload: dict, parent=None):
        super().__init__(parent)
        self._provider = provider
        self._local_payload = local_payload

    def run(self) -> None:
        try:
            remote_payload = self._provider.pull()
            merged = merge_payloads(self._local_payload, remote_payload)
            self._provider.push_changes(merged, remote_payload)
            self.succeeded.emit(merged)
        except Exception as exc:  # 静默容错：只记日志和状态信号，绝不弹窗
            logger.exception("同步失败，将在下一轮重试")
            self.failed.emit(str(exc))


class SyncManager(QObject):
    state_changed = pyqtSignal(str)
    data_changed = pyqtSignal()

    def __init__(
        self,
        store: TaskStore,
        provider: SyncProvider,
        interval_ms: int = DEFAULT_SYNC_INTERVAL_MS,
        parent=None,
    ):
        super().__init__(parent)
        self._store = store
        self._provider = provider
        self._thread: Optional[_SyncOnceThread] = None

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.sync_now)
        self._timer.start(interval_ms)

    def sync_now(self) -> None:
        if self._thread is not None:
            return  # 已经在同步，跳过这一次，避免并发

        self._thread = _SyncOnceThread(self._provider, self._payload(), self)
        self._thread.succeeded.connect(self._on_succeeded)
        self._thread.failed.connect(self._on_failed)
        self._thread.finished.connect(self._on_finished)
        self.state_changed.emit("同步中…")
        self._thread.start()

    def _on_succeeded(self, merged: dict) -> None:
        current = self._payload()
        latest = merge_payloads(current, merged)
        tasks_changed = any(latest[key] != current[key] for key in ("dated_tasks", "floating_tasks"))
        calendar_changed = latest.get("calendar_metadata") != current.get("calendar_metadata")
        if tasks_changed:
            self._store.load_tasks_payload(latest)
            self._store.save()
        if calendar_changed:
            self._store.calendar = CalendarMetadata(latest.get("calendar_metadata"))
            self._store.save_calendar()
        self.state_changed.emit(f"上次同步成功：{datetime.now().strftime('%H:%M:%S')}")
        if tasks_changed or calendar_changed:
            self.data_changed.emit()

    def _payload(self) -> dict:
        payload = self._store.tasks_payload()
        if self._store.calendar.to_dict():
            payload["calendar_metadata"] = self._store.calendar.to_dict()
        return payload

    def _on_finished(self) -> None:
        self._thread.deleteLater()
        self._thread = None

    def _on_failed(self, message: str) -> None:
        self.state_changed.emit(f"同步失败（{message}），已记录日志，将自动重试")
