"""DeskToDo 的系统托盘与 macOS 菜单栏操作。"""
from __future__ import annotations

import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from deskcal.ui.desktop_overlay.overlay_window import OverlayWindow
from deskcal.utils.icons import app_icon

if sys.platform == "darwin":
    from deskcal.services.macos_notifications import show_reminder

HIDE_DURATION_MS = 15_000
HIDE_LABEL = "临时隐藏 15 秒"


class TrayIcon(QSystemTrayIcon):
    def __init__(self, window: OverlayWindow, parent=None):
        super().__init__(app_icon(), parent)
        self._window = window

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._restore_panels)

        menu = QMenu()

        self._config_action = menu.addAction("打开设置面板")
        self._config_action.triggered.connect(self._window.open_config_panel)

        self._tour_action = menu.addAction("重新查看使用引导")
        self._tour_action.triggered.connect(self._restart_tour)
        self._window.set_tour_tray_hint_callback(self._show_tour_tray_hint)

        self._lock_action = menu.addAction("锁定桌面位置")
        self._lock_action.setCheckable(True)
        self._lock_action.setChecked(True)
        self._lock_action.toggled.connect(self._window.set_locked)

        self._hide_action = menu.addAction(HIDE_LABEL)
        self._hide_action.triggered.connect(self._toggle_temporary_hide)

        menu.addSeparator()
        quit_action = menu.addAction("退出")
        quit_action.triggered.connect(QApplication.quit)

        self.setContextMenu(menu)
        self.setToolTip("DeskToDo")
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # The Cocoa tray icon already opens its assigned menu on a primary click.
        if sys.platform != "darwin" and reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._window.open_config_panel()

    def _toggle_temporary_hide(self) -> None:
        if self._hide_timer.isActive():
            self._restore_panels()
            return
        self._window.hide()
        self._hide_timer.start(HIDE_DURATION_MS)
        self._hide_action.setText("提前结束隐藏")

    def _restore_panels(self) -> None:
        self._hide_timer.stop()
        self._window.show()
        self._hide_action.setText(HIDE_LABEL)

    def _restart_tour(self) -> None:
        if self._hide_timer.isActive():
            self._restore_panels()
        self._window.start_guided_tour()

    def _show_tour_tray_hint(self) -> None:
        message = "左键托盘图标可以打开设置；右键可以解锁布局、临时隐藏或退出。"
        if sys.platform == "darwin":
            message = "点击菜单栏的 DeskToDo 图标，再从菜单选择打开设置、解锁布局或临时隐藏。"
        self.showMessage(
            "DeskToDo 在这里",
            message,
            QSystemTrayIcon.MessageIcon.Information,
            5000,
        )

    def show_course_reminder(self, title: str, message: str) -> None:
        if sys.platform == "darwin":
            show_reminder(title, message)
            return
        self.showMessage(
            title,
            message,
            QSystemTrayIcon.MessageIcon.Information,
            10_000,
        )
