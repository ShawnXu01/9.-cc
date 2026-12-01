"""An independently positioned desktop panel for non-calendar components."""

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from deskcal.core.storage import load_component_panel_geometry, save_component_panel_geometry
from deskcal.ui.desktop_overlay.desktop_panel import DesktopPanel
from deskcal.ui.desktop_overlay.sidebar_todo import SidebarTodo
from deskcal.ui.desktop_overlay.widgets.schedule_widget import ScheduleWidget
from deskcal.ui.desktop_overlay.widgets.weather_widget import WeatherWidget
from deskcal.ui.style_utils import make_scroll_area_transparent
from deskcal.utils.monitor import compute_monitor_signature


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
        self.setMinimumSize(240, 150)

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
        self.restore_geometry()

    def restore_geometry(self) -> None:
        signature = compute_monitor_signature()
        if self._monitor_signature == signature:
            return
        self._monitor_signature = signature
        saved = load_component_panel_geometry(self.panel_id, signature)
        if saved:
            candidate = QRect(*saved)
            for screen in QGuiApplication.screens():
                if screen.availableGeometry().contains(candidate):
                    self.setGeometry(candidate)
                    return

        available = QGuiApplication.primaryScreen().availableGeometry()
        left_space = self._calendar.geometry().left() - available.left() - 24
        width = min(340, left_space) if left_space >= 240 else 320
        height = min(440, available.height() - 24)
        offset = (self._index % 8) * 18
        self.setGeometry(available.x() + 12 + offset, available.y() + available.height() - height - 12 - offset, width, height)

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
