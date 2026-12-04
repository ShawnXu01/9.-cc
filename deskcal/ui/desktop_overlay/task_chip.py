"""任务条小组件：日历格子与待办收纳侧栏共用。

只负责展示和交互（勾选完成、查看和编辑），不直接持有任务对象，
由调用方通过信号回调去操作 store，保持组件本身与具体任务类型（DatedTask/FloatingTask）解耦。
"""
from __future__ import annotations

import sys

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QWidget

from deskcal.ui.desktop_overlay.day_tasks import TaskDragHandle
from deskcal.ui.style_utils import ElidingLabel


class TaskChipWidget(QWidget):
    editRequested = pyqtSignal()
    detailsRequested = pyqtSignal(QWidget)
    toggleCompleteRequested = pyqtSignal(bool)

    def __init__(
        self, *, name: str, color: str, completed: bool | None = None, font_size: int | None = None, parent=None,
    ):
        super().__init__(parent)
        self._completed = completed
        self._font_size = font_size
        self._details_pressed = False
        self._is_calendar_task = completed is None
        if completed is None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setAccessibleName(f"查看日程：{name}")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 1, 2, 1)
        layout.setSpacing(4)

        if completed is None:
            self.setObjectName("calendarTaskChip")
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            self.setStyleSheet(
                'QWidget#calendarTaskChip[dragging="true"] { background: #434c5e; border-radius: 4px; }'
            )
            self.drag_handle = TaskDragHandle(name)
            layout.addWidget(self.drag_handle)
        else:
            self._checkbox = QCheckBox()
            self._checkbox.setAccessibleName(f"完成：{name}")
            self._checkbox.setCursor(Qt.CursorShape.ArrowCursor)
            self._checkbox.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
            self._checkbox.setChecked(completed)
            self._checkbox.toggled.connect(self.toggleCompleteRequested.emit)
            layout.addWidget(self._checkbox)

        self._color_dot = QLabel()
        self._color_dot.setFixedSize(8, 8)
        self._color_dot.setStyleSheet(f"background-color: {color}; border-radius: 2px;")
        layout.addWidget(self._color_dot)

        self._name_label = ElidingLabel(name)
        self._name_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self._name_label, 1)

        self._apply_text_style()

    def _apply_text_style(self) -> None:
        color = "#aaaaaa" if self._completed else "#ffffff"
        font_size = f" font-size: {self._font_size}px;" if self._font_size is not None else ""
        self._name_label.setStyleSheet(f"color: {color};{font_size}")

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._details_pressed = False
            event.accept()
            self.editRequested.emit()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event) -> None:
        if self._is_calendar_task and event.button() == Qt.MouseButton.LeftButton:
            self._details_pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._details_pressed and event.button() == Qt.MouseButton.LeftButton:
            self._details_pressed = False
            event.accept()
            if self.rect().contains(event.position().toPoint()):
                self.detailsRequested.emit(self)
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        event.accept()
        if sys.platform != "darwin" or not self._is_calendar_task:
            self.editRequested.emit()

    def keyPressEvent(self, event) -> None:
        if self._is_calendar_task and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            event.accept()
            self.detailsRequested.emit(self)
            return
        super().keyPressEvent(event)

    def hideEvent(self, event) -> None:
        self._details_pressed = False
        super().hideEvent(event)
