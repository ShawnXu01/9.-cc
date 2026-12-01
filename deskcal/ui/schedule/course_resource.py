"""使用系统默认应用打开课程的 Syllabus 或课程网页。"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QPushButton, QSizePolicy, QWidget

from deskcal.core.schedule_models import CourseResource
from deskcal.ui.dialogs.anchored_card import AnchoredCard


class CourseResourcePopup(AnchoredCard):
    """Clickable course links attached to the selected course."""

    def __init__(self, parent: QWidget, resources: list[CourseResource], choose: Callable[[str], None]):
        super().__init__(parent, "课程资料")
        self.content.addWidget(self.text_label("课程资料", "cardTitle"))
        self.content.setSpacing(6)
        for resource in resources:
            button = QPushButton(resource.name.replace("&", "&&"))
            button.setObjectName("cardLink")
            button.setMinimumHeight(34)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setToolTip(resource.name)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, target=resource.target: self._select(target, choose))
            self.content.addWidget(button)

    def _select(self, target: str, choose: Callable[[str], None]) -> None:
        self.close()
        choose(target)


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
