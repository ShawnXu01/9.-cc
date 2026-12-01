"""使用系统默认应用打开课程的 Syllabus 或课程网页。"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from deskcal.core.schedule_models import CourseResource


class CourseResourcePopup(QWidget):
    """Clickable course links in a bubble anchored to the selected course."""

    def __init__(self, parent: QWidget, resources: list[CourseResource], choose: Callable[[str], None]):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._below_anchor = True
        self._arrow_x = 30
        self.setStyleSheet("""
            QScrollArea, QWidget#courseResourceList { background: transparent; border: none; }
            QPushButton { padding: 6px 9px; text-align: left; border-radius: 5px;
                color: #f3f3f3; background: #303030; border: 1px solid transparent; }
            QPushButton:hover, QPushButton:focus { background: #404654; border-color: #67748d; }
        """)
        self._layout = QVBoxLayout(self)
        scroll = QScrollArea(self)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._layout.addWidget(scroll)
        content = QWidget()
        content.setObjectName("courseResourceList")
        links = QVBoxLayout(content)
        links.setContentsMargins(0, 0, 0, 0)
        links.setSpacing(4)
        for resource in resources:
            button = QPushButton(resource.name.replace("&", "&&"))
            button.setMinimumHeight(30)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setToolTip(resource.name)
            button.clicked.connect(lambda _checked=False, target=resource.target: self._select(target, choose))
            links.addWidget(button)
        scroll.setWidget(content)
        self._preferred_height = min(320, 34 * len(resources) + 26)

    def show_at(self, anchor: QRect) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or self.screen()
        available = screen.availableGeometry().adjusted(6, 6, -6, -6)
        width = min(280, available.width())
        below = available.bottom() - anchor.bottom()
        above = anchor.top() - available.top()
        self._below_anchor = below >= self._preferred_height or below >= above
        height = min(self._preferred_height, max(42, below if self._below_anchor else above))
        left = max(available.left(), min(anchor.center().x() - width // 2, available.right() - width + 1))
        top = anchor.bottom() + 1 if self._below_anchor else anchor.top() - height
        top = max(available.top(), min(top, available.bottom() - height + 1))
        self._arrow_x = max(17, min(anchor.center().x() - left, width - 17))
        self._layout.setContentsMargins(8, 17 if self._below_anchor else 8, 8, 8 if self._below_anchor else 17)
        self.setGeometry(left, top, width, height)
        self.show()

    def _select(self, target: str, choose: Callable[[str], None]) -> None:
        self.close()
        choose(target)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(self.rect()).adjusted(1, 9 if self._below_anchor else 1, -1, -1 if self._below_anchor else -9)
        edge = body.top() + 1 if self._below_anchor else body.bottom() - 1
        tip = 1 if self._below_anchor else self.height() - 2
        shape = QPainterPath()
        shape.addRoundedRect(body, 10, 10)
        arrow = QPainterPath(QPointF(self._arrow_x - 8, edge))
        arrow.lineTo(self._arrow_x, tip)
        arrow.lineTo(self._arrow_x + 8, edge)
        arrow.closeSubpath()
        painter.setPen(QPen(QColor("#535660")))
        painter.setBrush(QColor("#23252a"))
        painter.drawPath(shape.united(arrow))


def open_course_resource(target: str) -> tuple[bool, str]:
    value = target.strip()
    if not value:
        return False, ""

    url = QUrl(value)
    scheme = url.scheme().lower()
    if scheme in {"http", "https"}:
        if not url.isValid() or not url.host():
            return False, "课程资料网址无效，请在课程设置中检查。"
    elif scheme == "file":
        path = Path(url.toLocalFile())
        if not path.is_file():
            return False, f"找不到课程资料文件：\n{path}"
        url = QUrl.fromLocalFile(str(path))
    else:
        path = Path(value).expanduser()
        if not path.is_file():
            return False, f"找不到课程资料文件：\n{path}"
        url = QUrl.fromLocalFile(str(path.resolve()))

    if not QDesktopServices.openUrl(url):
        return False, "系统无法打开该课程资料，请检查默认浏览器或 PDF 阅读器设置。"
    return True, ""
