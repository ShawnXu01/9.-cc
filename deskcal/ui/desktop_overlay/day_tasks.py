"""Reorder the visible occurrences within a single date."""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QScrollArea, QWidget


class TaskDragHandle(QWidget):
    pressed = pyqtSignal(QPoint)
    moved = pyqtSignal(QPoint)
    released = pyqtSignal(QPoint)
    cancelled = pyqtSignal()
    shiftRequested = pyqtSignal(int)

    def __init__(self, name: str):
        super().__init__()
        self._held = False
        self.setFixedSize(21, 16)
        self.setAccessibleName(f"调整顺序：{name}")
        self.setToolTip("拖动调整当天顺序")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_sortable(self, sortable: bool) -> None:
        self.setEnabled(sortable)
        self.setCursor(Qt.CursorShape.OpenHandCursor if sortable else Qt.CursorShape.ArrowCursor)
        self.setToolTip("拖动调整当天顺序" if sortable else "")

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        color = "#ffffff" if self.underMouse() or self.hasFocus() else "#b4bdcd"
        painter.setBrush(QColor(color if self.isEnabled() else "#757b84"))
        for y in (4, 7, 10):
            for x in (8, 12):
                painter.drawEllipse(x, y, 2, 2)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            self._held = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.pressed.emit(event.globalPosition().toPoint())
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._held and event.buttons() & Qt.MouseButton.LeftButton:
            self.moved.emit(event.globalPosition().toPoint())
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._held and event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            self._held = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.released.emit(event.globalPosition().toPoint())
            return
        super().mouseReleaseEvent(event)

    def event(self, event) -> bool:
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.Hide) and self._held:
            self._cancel_drag()
        return super().event(event)

    def _cancel_drag(self) -> None:
        self._held = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.cancelled.emit()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.shiftRequested.emit(-1 if key == Qt.Key.Key_Up else 1)
        elif key == Qt.Key.Key_Escape:
            self._cancel_drag()
        else:
            super().keyPressEvent(event)
            return
        event.accept()


class DayTaskList(QWidget):
    orderChanged = pyqtSignal(list)

    def __init__(self, scroll: QScrollArea):
        super().__init__()
        self._scroll = scroll
        self._rows: list[tuple[str, QWidget]] = []
        self._row_height = 1
        self._pressed: tuple[str, QWidget] | None = None
        self._original: list[tuple[str, QWidget]] | None = None
        self._press_position = QPoint()
        self._last_position = QPoint()
        self._pointer_offset = 0
        self._animation = QParallelAnimationGroup(self)
        self._autoscroll = QTimer(self, interval=35)
        self._autoscroll.timeout.connect(self._scroll_during_drag)

    def set_rows(self, rows: list[tuple[str, QWidget, TaskDragHandle]]) -> None:
        self._finish_drag(commit=False)
        self._animation.stop()
        self._animation.clear()
        for _, widget in self._rows:
            widget.hide()
            widget.deleteLater()
        self._rows = [(task_id, row) for task_id, row, _ in rows]
        for task_id, row, handle in rows:
            row.setParent(self)
            entry = (task_id, row)
            handle.set_sortable(len(rows) > 1)
            handle.pressed.connect(lambda position, item=entry: self._press(item, position))
            handle.moved.connect(self._move)
            handle.released.connect(self._release)
            handle.cancelled.connect(self._cancel)
            handle.shiftRequested.connect(lambda offset, item=entry: self._shift(item, offset))
            row.show()
        self._row_height = max((row.sizeHint().height() for _, row in self._rows), default=1)
        self.setMinimumHeight(len(self._rows) * self._row_height)
        self._position_rows(animate=False)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_rows(animate=False)

    def hideEvent(self, event) -> None:
        self._finish_drag(commit=False)
        super().hideEvent(event)

    def _position_rows(self, *, animate: bool) -> None:
        self._animation.stop()
        self._animation.clear()
        for index, entry in enumerate(self._rows):
            _, row = entry
            row.resize(self.width(), self._row_height)
            if self._original is not None and entry == self._pressed:
                continue
            destination = QPoint(0, index * self._row_height)
            if row.pos() == destination:
                continue
            if not animate:
                row.move(destination)
                continue
            transition = QPropertyAnimation(row, b"pos")
            transition.setDuration(130)
            transition.setEasingCurve(QEasingCurve.Type.OutCubic)
            transition.setStartValue(row.pos())
            transition.setEndValue(destination)
            self._animation.addAnimation(transition)
        if self._animation.animationCount():
            self._animation.start()

    def _press(self, entry: tuple[str, QWidget], position: QPoint) -> None:
        self._finish_drag(commit=False)
        self._pressed = entry
        self._press_position = position
        self._pointer_offset = entry[1].mapFromGlobal(position).y()

    def _move(self, position: QPoint) -> None:
        if self._pressed is None:
            return
        if self._original is None:
            threshold = min(QApplication.startDragDistance(), max(2, self._row_height // 3))
            if abs(position.y() - self._press_position.y()) < threshold:
                return
            self._original = list(self._rows)
            row = self._pressed[1]
            row.raise_()
            row.setProperty("dragging", True)
            row.style().polish(row)
            self._autoscroll.start()

        self._last_position = position
        top = self.mapFromGlobal(position).y() - self._pointer_offset
        top = max(0, min(top, (len(self._rows) - 1) * self._row_height))
        row = self._pressed[1]
        row.move(0, top)
        target = (top + self._row_height // 2) // self._row_height
        if target != self._rows.index(self._pressed):
            self._rows.remove(self._pressed)
            self._rows.insert(target, self._pressed)
            self._position_rows(animate=True)

    def _scroll_during_drag(self) -> None:
        viewport = self._scroll.viewport()
        position = viewport.mapFromGlobal(self._last_position)
        scrollbar = self._scroll.verticalScrollBar()
        if not 0 <= position.x() < viewport.width() or scrollbar.maximum() == 0:
            return
        edge = min(20, viewport.height() // 3)
        if position.y() < edge:
            scrollbar.setValue(scrollbar.value() - 7)
        elif position.y() > viewport.height() - edge:
            scrollbar.setValue(scrollbar.value() + 7)
        else:
            return
        self._move(self._last_position)

    def _release(self, position: QPoint) -> None:
        viewport = self._scroll.viewport()
        inside = viewport.rect().adjusted(-12, -12, 12, 12).contains(viewport.mapFromGlobal(position))
        if inside:
            self._move(position)
        self._finish_drag(commit=inside)

    def _cancel(self) -> None:
        self._finish_drag(commit=False)

    def _finish_drag(self, *, commit: bool) -> None:
        self._autoscroll.stop()
        entry, self._pressed = self._pressed, None
        original, self._original = self._original, None
        if entry is None or original is None:
            return
        row = entry[1]
        row.setProperty("dragging", False)
        row.style().polish(row)
        if not commit:
            self._rows = original
        self._position_rows(animate=self.isVisible())
        if commit and self._rows != original:
            self.orderChanged.emit([task_id for task_id, _ in self._rows])

    def _shift(self, entry: tuple[str, QWidget], offset: int) -> None:
        index = self._rows.index(entry)
        target = index + offset
        if self._pressed is None and 0 <= target < len(self._rows):
            self._rows.pop(index)
            self._rows.insert(target, entry)
            self._position_rows(animate=True)
            self.orderChanged.emit([task_id for task_id, _ in self._rows])
