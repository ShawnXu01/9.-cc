"""Details for one occurrence of a calendar task."""
from __future__ import annotations

import sys
from datetime import date
from typing import Callable

from PyQt6.QtCore import QEvent, QRect, Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from deskcal.core.calendar_metadata import Category
from deskcal.core.models import DatedTask, RecurrenceType
from deskcal.ui.dialogs.anchored_card import AnchoredCard

if sys.platform == "darwin":
    from AppKit import NSEvent, NSEventMaskLeftMouseDown


class TaskDetailsPopup(AnchoredCard):
    def __init__(self, parent: QWidget, task: DatedTask, day: date, category: Category, on_edit: Callable[[], None]):
        # A calendar click or drag must reach its target even while this card is open.
        super().__init__(parent, "日程详情", Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self._outside_click_monitor = None
        header = QHBoxLayout()
        header.setSpacing(10)
        accent = QWidget()
        accent.setFixedWidth(4)
        accent.setStyleSheet(f"background-color: {category.color}; border-radius: 2px;")
        header.addWidget(accent)
        heading = QVBoxLayout()
        heading.setSpacing(4)
        heading.addWidget(self.text_label(task.name, "cardTitle"))
        clock = "全天" if task.start_time is None else task.start_time.strftime("%H:%M")
        if task.start_time is not None and task.end_time is not None:
            clock += f" – {task.end_time:%H:%M}"
        heading.addWidget(self.text_label(f"{day.year}年{day.month}月{day.day}日  ·  {clock}"))
        header.addLayout(heading, 1)
        self.content.addLayout(header)

        address = " ".join(line.strip() for line in task.location.splitlines() if line.strip())
        for caption, value in (("地点", address), ("备注", task.notes)):
            if value:
                section = QVBoxLayout()
                section.setSpacing(4)
                section.addWidget(self.text_label(caption, "cardCaption"))
                section.addWidget(self.text_label(value))
                self.content.addLayout(section)

        footer = self.add_footer()
        summary = category.name
        if task.recurrence.type is RecurrenceType.SPECIFIC_DATES:
            summary += f"  ·  共 {len(task.recurrence.dates)} 天"
        footer.addWidget(self.text_label(summary, "cardCaption"), 1)
        edit_button = QPushButton("编辑")
        edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_button.clicked.connect(lambda: self._edit(on_edit))
        footer.addWidget(edit_button)

    def _edit(self, on_edit: Callable[[], None]) -> None:
        self.close()
        on_edit()

    def show_at(self, anchor: QRect) -> None:
        for window in QApplication.topLevelWidgets():
            if isinstance(window, TaskDetailsPopup) and window is not self and window.isVisible():
                window.close()
        super().show_at(anchor, beside=True)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QApplication.instance().installEventFilter(self)
        if sys.platform == "darwin" and QGuiApplication.platformName() == "cocoa":
            self._outside_click_monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                NSEventMaskLeftMouseDown, lambda _event: self.close(),
            )

    def hideEvent(self, event) -> None:
        QApplication.instance().removeEventFilter(self)
        if self._outside_click_monitor is not None:
            NSEvent.removeMonitor_(self._outside_click_monitor)
            self._outside_click_monitor = None
        super().hideEvent(event)

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if (
            sys.platform == "darwin" and kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)
            and event.button() != Qt.MouseButton.LeftButton
        ):
            return False
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel):
            if isinstance(watched, QWidget) and watched.window() is not self:
                self.close()
        elif kind == QEvent.Type.ApplicationDeactivate or (
            kind == QEvent.Type.Hide and watched is self.parentWidget()
        ):
            self.close()
        elif kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.close()
            return True
        return False
