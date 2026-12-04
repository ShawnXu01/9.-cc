"""An independently positioned desktop panel for non-calendar components."""

import sys

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from deskcal.core.storage import load_component_panel_geometry, save_component_panel_geometry
from deskcal.ui.desktop_overlay.desktop_panel import DesktopPanel
from deskcal.ui.desktop_overlay.sidebar_todo import SidebarTodo
from deskcal.ui.desktop_overlay.widgets.schedule_widget import ScheduleWidget
from deskcal.ui.desktop_overlay.widgets.weather_widget import WeatherWidget
from deskcal.ui.style_utils import make_scroll_area_transparent
from deskcal.utils.monitor import screen_layout_signature


MIN_COMPONENT_WIDTH = 240
DEFAULT_COMPONENT_WIDTH = 320
DESKTOP_MARGIN = 12


def default_component_geometry(calendar: QRect, available: QRect, index: int) -> QRect:
    """The original bottom-left placement, also used when no adjacent space fits."""
    offset = (index % 8) * 18
    left_space = calendar.left() - available.left() - 2 * DESKTOP_MARGIN
    width = min(340, left_space) if left_space >= MIN_COMPONENT_WIDTH else DEFAULT_COMPONENT_WIDTH
    height = min(440, available.height() - 2 * DESKTOP_MARGIN)
    return QRect(
        available.x() + DESKTOP_MARGIN + offset,
        available.bottom() + 1 - height - DESKTOP_MARGIN - offset,
        width,
        height,
    )


def retire_component(widget: QWidget) -> None:
    if isinstance(widget, (ScheduleWidget, WeatherWidget)):
        widget.retire()
    else:
        widget.hide()
        widget.deleteLater()


class ComponentPanel(DesktopPanel):
    def __init__(self, panel_id: str, name: str, calendar: QWidget, index: int):
        super().__init__()
        self.panel_id = panel_id
        self._calendar = calendar
        self._index = index
        self._monitor_signature = ""
        self._rendered = None
        self.setWindowTitle(name)
        self.setMinimumSize(MIN_COMPONENT_WIDTH, 150)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        scroll = QScrollArea(self)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidgetResizable(True)
        make_scroll_area_transparent(scroll)
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        scroll.setWidget(content)
        layout.addWidget(scroll)

        self._components = QVBoxLayout(content)
        self._components.setContentsMargins(0, 0, 0, 0)
        self._components.setSpacing(8)

    def restore_geometry(
        self, signature: str, fallback_signature: str | None, *, use_saved_layout: bool,
    ) -> None:
        self._monitor_signature = signature
        primary = QGuiApplication.primaryScreen()
        available = primary.availableGeometry()
        macos = sys.platform == "darwin"
        saved = load_component_panel_geometry(self.panel_id, signature) if use_saved_layout else None
        if saved:
            candidate = QRect(*saved)
            if macos and available.intersects(candidate):
                self.setGeometry(self.fit_to_desktop(candidate))
                return
            if not macos and any(
                screen.availableGeometry().contains(candidate) for screen in QGuiApplication.screens()
            ):
                self.setGeometry(candidate)
                return
        if macos and fallback_signature is None:
            primary_signature = screen_layout_signature(primary)
            if primary_signature != signature:
                fallback_signature = primary_signature
        if fallback_signature is not None:
            saved = load_component_panel_geometry(self.panel_id, fallback_signature)
            if saved:
                candidate = QRect(*saved)
                if available.contains(candidate) and not candidate.intersects(self._calendar.geometry()):
                    self.setGeometry(candidate)
                    return

        calendar = self._calendar.geometry()
        offset = (self._index % 8) * 18
        if macos:
            margin = DESKTOP_MARGIN
            usable = available.adjusted(margin, margin, -margin, -margin)
            occupied = calendar.adjusted(-margin, -margin, margin, margin).intersected(usable)
            if occupied.isEmpty():
                spaces = (usable,)
            else:
                spaces = (
                    QRect(usable.x(), usable.y(), occupied.x() - usable.x(), usable.height()),
                    QRect(occupied.right() + 1, usable.y(), usable.right() - occupied.right(), usable.height()),
                    QRect(usable.x(), usable.y(), usable.width(), occupied.y() - usable.y()),
                    QRect(usable.x(), occupied.bottom() + 1, usable.width(), usable.bottom() - occupied.bottom()),
                )
            for space in spaces:
                if space.width() >= self.minimumWidth() and space.height() >= self.minimumHeight():
                    width = min(DEFAULT_COMPONENT_WIDTH, space.width())
                    height = min(440, space.height())
                    x = space.x() + min(offset, space.width() - width)
                    y = space.bottom() + 1 - height - min(offset, space.height() - height)
                    self.setGeometry(x, y, width, height)
                    return

        self.setGeometry(self.fit_to_desktop(default_component_geometry(calendar, available, self._index)))

    def geometry_values(self) -> list[int]:
        rect = self.geometry()
        return [rect.x(), rect.y(), rect.width(), rect.height()]

    def persist_geometry(self) -> None:
        save_component_panel_geometry(self.panel_id, self._monitor_signature, self.geometry_values())

    def render_components(self, instances, create_widget) -> None:
        rendered = [instance.to_dict() for instance in instances]
        if rendered == self._rendered:
            return
        self._rendered = rendered
        self.clear_components()
        for instance in instances:
            widget = create_widget(instance)
            if widget is not None:
                self._components.addWidget(widget)
        if not instances:
            label = QLabel("在设置中添加组件")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: #dddddd;")
            self._components.addWidget(label, 1)
        elif all(instance.type_id != "schedule" for instance in instances):
            self._components.addStretch(1)
        if not self.is_locked():
            self.set_locked(False)

    def clear_components(self) -> None:
        while self._components.count():
            widget = self._components.takeAt(0).widget()
            if widget is not None:
                retire_component(widget)

    def refresh_tasks(self) -> None:
        sidebar = self.findChild(SidebarTodo)
        if sidebar is not None:
            sidebar.render()

    def dispose(self) -> None:
        self.hide()
        self.clear_components()
        self._pending_weather = len(self.findChildren(WeatherWidget))
        for widget in self.findChildren(WeatherWidget):
            widget.destroyed.connect(self._weather_disposed)
        if not self._pending_weather:
            self.deleteLater()

    def _weather_disposed(self) -> None:
        self._pending_weather -= 1
        if not self._pending_weather:
            self.deleteLater()
