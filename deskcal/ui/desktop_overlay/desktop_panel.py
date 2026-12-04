from __future__ import annotations

import sys
from typing import Optional

from PyQt6.QtCore import QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene, QLabel, QVBoxLayout, QWidget

from deskcal.core.storage import load_appearance

if sys.platform == "darwin":
    from deskcal.ui.desktop_overlay.macos_window import apply_desktop_level


PANEL_RADIUS = 16
PANEL_COLOR = QColor(20, 20, 20, 230)
BLUR_TINT_COLOR = QColor(20, 20, 20, 140)
BLUR_RADIUS = 18

# 整窗统一走 paintEvent 画圆角背板（见 OverlayWindow.paintEvent），子控件一律透明，
# 这里只保留按钮/滚动条这些“样式无法直接画在背板上”的控件外观。
WIDGET_QSS = """
QPushButton {
    background-color: rgba(255, 255, 255, 30);
    color: #ffffff;
    border: none;
    border-radius: 4px;
    padding: 4px 8px;
}
QPushButton:hover { background-color: rgba(255, 255, 255, 60); }
QPushButton:checked { background-color: rgba(255, 255, 255, 90); }
QScrollBar:vertical {
    width: 4px;
    background: transparent;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 80);
    border-radius: 2px;
    min-height: 20px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""

RESIZE_MARGIN = 8
DIVIDER_HIT_MARGIN = 6
DIVIDER_LINE_COLOR = QColor(255, 255, 255, 160)


class AdjustModeOverlay(QWidget):
    """解锁状态下盖住整个窗口的调整层：拖动空白处移动窗口，拖动边缘缩放。"""

    def __init__(self, target: "DesktopPanel", parent=None):
        super().__init__(parent)
        self._target = target
        self._drag_start_mouse = None
        self._drag_start_geometry = None
        self._resize_edges: set[str] = set()
        self._backdrop: Optional[QPixmap] = None
        self._dragging_divider: Optional[str] = None
        self._divider_drag_start_mouse = None
        self._divider_drag_start_value = 0

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)

        layout = QVBoxLayout(self)
        self._hint = QLabel()
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: bold; background: transparent;")
        layout.addWidget(self._hint)

    def set_backdrop(self, pixmap: QPixmap) -> None:
        """截一张当前窗口内容的快照、做高斯模糊，当作调整模式的磨砂玻璃底图。"""
        scene = QGraphicsScene()
        item = QGraphicsPixmapItem(pixmap)
        blur = QGraphicsBlurEffect()
        blur.setBlurRadius(BLUR_RADIUS)
        item.setGraphicsEffect(blur)
        scene.addItem(item)

        blurred = QPixmap(pixmap.size())
        blurred.fill(Qt.GlobalColor.transparent)
        painter = QPainter(blurred)
        scene.render(painter)
        painter.end()

        self._backdrop = blurred
        divider_hint = "拖动分隔线调整区域大小 · " if self._target.has_widget_panel() else ""
        self._hint.setText(f"调整模式\n拖动空白处移动窗口 · 拖动边缘缩放 · {divider_hint}锁定后生效")
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if self._backdrop is not None:
            painter.drawPixmap(self.rect(), self._backdrop)
        painter.fillRect(self.rect(), BLUR_TINT_COLOR)

        pen = QPen(DIVIDER_LINE_COLOR)
        pen.setWidth(2)
        painter.setPen(pen)
        if self._target.has_widget_panel():
            divider_x = self._target.main_divider_x()
            painter.drawLine(divider_x, 0, divider_x, self.height())
            if self._target.has_schedule_panel():
                divider_y = self._target.left_split_y()
                painter.drawLine(0, divider_y, divider_x, divider_y)

        painter.end()
        super().paintEvent(event)

    def _divider_at(self, pos) -> Optional[str]:
        if not self._target.has_widget_panel():
            return None
        if abs(pos.x() - self._target.main_divider_x()) <= DIVIDER_HIT_MARGIN:
            return "main"
        if (
            self._target.has_schedule_panel()
            and pos.x() <= self._target.main_divider_x()
            and abs(pos.y() - self._target.left_split_y()) <= DIVIDER_HIT_MARGIN
        ):
            return "left_split"
        return None

    def _edges_at(self, pos) -> set[str]:
        edges: set[str] = set()
        if pos.x() <= RESIZE_MARGIN:
            edges.add("left")
        elif pos.x() >= self.width() - RESIZE_MARGIN:
            edges.add("right")
        if pos.y() <= RESIZE_MARGIN:
            edges.add("top")
        elif pos.y() >= self.height() - RESIZE_MARGIN:
            edges.add("bottom")
        return edges

    def _update_cursor(self, edges: set[str]) -> None:
        diagonal_nw_se = {"left", "top"}, {"right", "bottom"}
        diagonal_ne_sw = {"right", "top"}, {"left", "bottom"}
        if edges in diagonal_nw_se:
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edges in diagonal_ne_sw:
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif "left" in edges or "right" in edges:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif "top" in edges or "bottom" in edges:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event) -> None:
        if self._target.is_locked() or event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        pos = event.position().toPoint()
        divider = self._divider_at(pos)
        if divider is not None:
            self._dragging_divider = divider
            self._divider_drag_start_mouse = event.globalPosition().toPoint()
            self._divider_drag_start_value = (
                self._target.left_area_width() if divider == "main" else self._target.left_top_height()
            )
            return

        self._drag_start_mouse = event.globalPosition().toPoint()
        self._drag_start_geometry = self._target.geometry()
        self._resize_edges = self._edges_at(pos)

    def mouseMoveEvent(self, event) -> None:
        if self._target.is_locked():
            return
        if not event.buttons() & Qt.MouseButton.LeftButton:
            self._clear_drag()

        if self._dragging_divider is not None:
            delta = event.globalPosition().toPoint() - self._divider_drag_start_mouse
            if self._dragging_divider == "main":
                self._target.set_left_area_width(self._divider_drag_start_value + delta.x())
            else:
                self._target.set_left_top_height(self._divider_drag_start_value + delta.y())
            self.update()
            return

        if self._drag_start_mouse is None:
            divider = self._divider_at(event.position().toPoint())
            if divider == "main":
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            elif divider == "left_split":
                self.setCursor(Qt.CursorShape.SizeVerCursor)
            else:
                self._update_cursor(self._edges_at(event.position().toPoint()))
            return

        delta = event.globalPosition().toPoint() - self._drag_start_mouse
        geo = self._drag_start_geometry

        if self._resize_edges:
            new_rect = QRect(geo)
            if "left" in self._resize_edges:
                new_rect.setLeft(geo.left() + delta.x())
            if "right" in self._resize_edges:
                new_rect.setRight(geo.right() + delta.x())
            if "top" in self._resize_edges:
                new_rect.setTop(geo.top() + delta.y())
            if "bottom" in self._resize_edges:
                new_rect.setBottom(geo.bottom() + delta.y())

            min_width = self._target.minimumWidth()
            min_height = self._target.minimumHeight()
            if new_rect.width() < min_width:
                if "left" in self._resize_edges:
                    new_rect.setLeft(new_rect.right() - min_width + 1)
                else:
                    new_rect.setWidth(min_width)
            if new_rect.height() < min_height:
                if "top" in self._resize_edges:
                    new_rect.setTop(new_rect.bottom() - min_height + 1)
                else:
                    new_rect.setHeight(min_height)

            self._target.setGeometry(self._target.fit_to_desktop(new_rect, resizing=True))
        else:
            self._target.move(self._target.fit_to_desktop(geo.translated(delta)).topLeft())

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self._clear_drag()
        self._update_cursor(self._edges_at(event.position().toPoint()))

    def hideEvent(self, event) -> None:
        self._clear_drag()
        super().hideEvent(event)

    def _clear_drag(self) -> None:
        self._dragging_divider = None
        self._divider_drag_start_mouse = None
        self._drag_start_mouse = None
        self._drag_start_geometry = None
        self._resize_edges = set()


class DesktopPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if sys.platform == "darwin":
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        else:
            flags |= Qt.WindowType.WindowStaysOnBottomHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(WIDGET_QSS)
        self._panel_alpha = load_appearance().get("panel_alpha", PANEL_COLOR.alpha())
        self._locked = True
        self._adjust_overlay = AdjustModeOverlay(self, parent=self)
        self._adjust_overlay.hide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._adjust_overlay.setGeometry(self.rect())

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if sys.platform == "darwin" and QGuiApplication.platformName() == "cocoa":
            apply_desktop_level(self)

    def set_background_opacity(self, alpha: int) -> None:
        self._panel_alpha = alpha
        self.update()

    def has_widget_panel(self) -> bool:
        return False

    def fit_to_desktop(self, candidate: QRect, *, resizing: bool = False) -> QRect:
        if sys.platform != "darwin":
            return candidate
        available = QGuiApplication.primaryScreen().availableGeometry()
        if resizing and available.intersects(candidate):
            candidate = candidate.intersected(available)
        width = max(self.minimumWidth(), min(candidate.width(), available.width()))
        height = max(self.minimumHeight(), min(candidate.height(), available.height()))
        x = max(available.left(), min(candidate.x(), available.right() - width + 1))
        y = max(available.top(), min(candidate.y(), available.bottom() - height + 1))
        return QRect(x, y, width, height)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), PANEL_RADIUS, PANEL_RADIUS)
        panel_color = QColor(PANEL_COLOR.red(), PANEL_COLOR.green(), PANEL_COLOR.blue(), self._panel_alpha)
        painter.fillPath(path, panel_color)
        painter.end()
        super().paintEvent(event)

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        if locked:
            self._adjust_overlay.hide()
            self.persist_geometry()
        else:
            self._adjust_overlay.hide()
            self.layout().activate()
            self._adjust_overlay.set_backdrop(self.grab())
            self._adjust_overlay.setGeometry(self.rect())
            self._adjust_overlay.show()
            self._adjust_overlay.raise_()

    def is_locked(self) -> bool:
        return self._locked
