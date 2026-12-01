"""配置面板：同程序的第二个窗口，有边框。左侧导航 + 右侧内容，各 tab 见下方对应类的 docstring。"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Callable, Optional

from PyQt6.QtCore import QPoint, QSize, QTimer, Qt
from PyQt6.QtWidgets import (
    QToolTip,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from deskcal import __version__
from deskcal.core.storage import (
    CALENDAR_INTERACTION_CLICK,
    CALENDAR_INTERACTION_SCROLL,
    DEFAULT_CALENDAR_INTERACTION_MODE,
    DEFAULT_CALENDAR_SCROLL_SENSITIVITY,
    MAX_CALENDAR_FONT_SCALE,
    MAX_CALENDAR_SCROLL_SENSITIVITY,
    MIN_CALENDAR_FONT_SCALE,
    MIN_CALENDAR_SCROLL_SENSITIVITY,
    TaskStore,
    list_desktop_layouts,
    load_appearance,
    normalize_calendar_font_scale,
    normalize_calendar_interaction_mode,
    normalize_calendar_scroll_sensitivity,
    save_appearance,
)
from deskcal.services import autostart
from deskcal.services.lunar_holiday import get_holidays_file
from deskcal.services.sync_manager import SyncManager
from deskcal.ui.desktop_overlay.widgets.registry import MAIN_PANEL_ID, WIDGET_DEFINITIONS, WidgetConfigStore
from deskcal.ui.dialogs.date_field import DateField
from deskcal.ui.schedule.schedule_settings import ScheduleSettingsDialog
from deskcal.ui.style_utils import ElidingLabel
from deskcal.utils import crypto
from deskcal.utils.icons import app_icon
from deskcal.utils.monitor import compute_monitor_signature

CONFIG_WINDOW_QSS = """
QWidget { color: #f1f2f3; font-size: 13px; }
QWidget#settingsWindow, QFrame#settingsContent, QDialog { background-color: #191a1c; }
QFrame#settingsSidebar { background-color: #202123; border-right: 1px solid #303236; }
QLabel { background: transparent; }
QLabel#settingsBrand { color: #f6f6f7; font-size: 16px; font-weight: 700; }
QLabel#settingsTitle { color: #ffffff; font-size: 23px; font-weight: 700; }
QLabel#settingsSectionTitle { color: #f6f6f7; font-size: 14px; font-weight: 600; }
QLabel#settingsSubtitle, QLabel#widgetDescription { color: #aeb0b5; }
QLabel#widgetDescription { font-size: 12px; }
QLabel#settingsValue { color: #e0e2e6; font-weight: 600; }
QFrame#settingsCard, QFrame#settingsEmpty {
    background-color: #222326; border: 1px solid #35373c; border-radius: 9px;
}
QFrame#settingsDivider { background-color: #35373c; border: none; }
QPushButton {
    min-height: 30px; padding: 0 11px;
    background-color: #2c2e32; border: 1px solid #42454b; border-radius: 6px;
}
QPushButton:hover { background-color: #36393e; border-color: #545961; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus { border-color: #538bc9; }
QPushButton:pressed { background-color: #25272b; }
QPushButton:checked { background-color: #233f60; border-color: #426a97; color: #edf4ff; }
QPushButton[primary="true"] { background-color: #205b96; border-color: #407fbd; color: #ffffff; }
QPushButton[primary="true"]:hover { background-color: #276baf; }
QPushButton:disabled, QPushButton[primary="true"]:disabled {
    color: #80838a; background-color: #27282b; border-color: #35373b;
}
QPushButton#componentAction { min-height: 26px; padding: 0 8px; }
QLineEdit, QTimeEdit, QComboBox#desktopPanelPicker {
    min-height: 30px; padding: 0 8px;
    background-color: #1d1e21; border: 1px solid #41444a; border-radius: 6px;
}
QMenu, QComboBox QAbstractItemView { background-color: #27292d; color: #f3f3f3; border: 1px solid #454951; }
QMenu::item { padding: 6px 24px 6px 12px; }
QMenu::item:selected, QComboBox QAbstractItemView::item:selected { background-color: #25486f; }
QMenu::item:disabled { color: #858a92; }
QListWidget {
    background-color: #222326; color: #f1f2f3; border: 1px solid #35373c; border-radius: 8px;
}
QListWidget::item { min-height: 33px; padding: 0 8px; }
QListWidget::item:selected { background-color: #274869; color: white; }
QListWidget#settingsNav { background: transparent; border: none; }
QListWidget#settingsNav::item { min-height: 38px; margin: 2px 0; padding: 0 10px; border-radius: 6px; }
QListWidget#settingsNav::item:hover { background-color: #2b2d30; }
QListWidget#settingsNav::item:selected { background-color: #253c55; color: #f2f7ff; }
QListWidget#settingsNav::item:focus { border: 1px solid #4c749e; }
QListWidget#widgetSettingsList { background-color: #222326; }
QListWidget#widgetSettingsList::item { padding: 0; }
QListWidget#widgetSettingsList::item:selected { background-color: #2b3d52; }
QFrame#widgetSettingsRow { border-bottom: 1px solid #35373c; background: transparent; }
QLabel#dragHandle { color: #a0a4ab; font-size: 17px; }
QLabel#previewValue { color: #bfc5ce; font-size: 12px; }
QScrollArea#settingsPageScroll { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: #595d64; border-radius: 4px; min-height: 22px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QCheckBox { spacing: 8px; }
QSlider::groove:horizontal { height: 4px; background: #41444a; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #4c86c4; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 14px; margin: -5px 0; background: #edf2f9; border: 1px solid #6b9bd1; border-radius: 7px;
}
QLabel#settingsCode { background: #1c1d20; color: #e0e4ed; border-radius: 5px; padding: 9px; }
"""


def _section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("settingsSectionTitle")
    return label


def _settings_caption(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("settingsSubtitle")
    label.setWordWrap(True)
    return label


def _settings_card(layout: QVBoxLayout, title: str = "") -> QVBoxLayout:
    card = QFrame()
    card.setObjectName("settingsCard")
    content = QVBoxLayout(card)
    content.setContentsMargins(14, 12, 14, 12)
    content.setSpacing(8)
    if title:
        content.addWidget(_section_title(title))
    layout.addWidget(card)
    return content


def _settings_divider() -> QFrame:
    divider = QFrame()
    divider.setObjectName("settingsDivider")
    divider.setFixedHeight(1)
    return divider


def _add_checkable_row(list_widget: QListWidget, text: str) -> QCheckBox:
    """倒计时/进度条设置列表共用：每行前面加一个复选框，方便批量选中后删除。"""
    row = QWidget()
    row_layout = QHBoxLayout(row)
    row_layout.setContentsMargins(4, 2, 4, 2)
    checkbox = QCheckBox()
    label = QLabel(text)
    row_layout.addWidget(checkbox)
    row_layout.addWidget(label, 1)

    item = QListWidgetItem()
    list_widget.addItem(item)
    list_widget.setItemWidget(item, row)
    return checkbox


class WeatherSettingsDialog(QDialog):
    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("天气设置")
        self.setWindowIcon(app_icon())
        self.setStyleSheet(CONFIG_WINDOW_QSS)
        self.setMinimumWidth(455)
        self._config = dict(config)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        location = _settings_card(layout, "城市定位")
        self._location_edit = QLineEdit(self._config.get("location", ""))
        self._location_edit.setAccessibleName("城市定位")
        self._location_edit.setPlaceholderText("例：120.68,30.51 或 101210303")
        location.addWidget(self._location_edit)
        location.addWidget(_settings_caption(
            "填写经度,纬度，或填写和风天气城市页网址末尾的数字（LocationID）。保存后会自动获取城市名称。"
        ))

        button_row = QHBoxLayout()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存")
        save_btn.setProperty("primary", True)
        save_btn.clicked.connect(self.accept)
        button_row.addStretch(1)
        button_row.addWidget(cancel_btn)
        button_row.addWidget(save_btn)
        layout.addLayout(button_row)

    def result_config(self) -> dict:
        return {"location": self._location_edit.text().strip()}


class CountdownSettingsDialog(QDialog):
    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("倒计时设置")
        self.setWindowIcon(app_icon())
        self.setStyleSheet(CONFIG_WINDOW_QSS)
        self.resize(520, 340)
        self._items: list[dict] = list(config.get("items", []))
        self._checkboxes: list[QCheckBox] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        toolbar = QHBoxLayout()
        toolbar.addWidget(_section_title("倒计时列表"), 1)
        remove_btn = QPushButton("删除选中")
        remove_btn.clicked.connect(self._remove_selected)
        toolbar.addWidget(remove_btn)
        layout.addLayout(toolbar)
        self._list_widget = QListWidget()
        layout.addWidget(self._list_widget, 1)

        entry = _settings_card(layout, "添加倒计时")
        add_row = QHBoxLayout()
        self._title_edit = QLineEdit()
        self._title_edit.setPlaceholderText("标题，如 AAAI 截稿")
        self._deadline_date_edit = DateField()
        self._deadline_time_edit = QTimeEdit(datetime.now().time())
        add_btn = QPushButton("添加")
        add_btn.clicked.connect(self._add_item)
        add_row.addWidget(self._title_edit)
        add_row.addWidget(self._deadline_date_edit)
        add_row.addWidget(self._deadline_time_edit)
        add_row.addWidget(add_btn)
        entry.addLayout(add_row)

        button_row = QHBoxLayout()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存")
        save_btn.setProperty("primary", True)
        save_btn.clicked.connect(self.accept)
        button_row.addStretch(1)
        button_row.addWidget(cancel_btn)
        button_row.addWidget(save_btn)
        layout.addLayout(button_row)

        self._refresh_list()

    def _refresh_list(self) -> None:
        self._list_widget.clear()
        self._checkboxes = [
            _add_checkable_row(self._list_widget, f"{item['title']} — {item['deadline']}")
            for item in self._items
        ]

    def _add_item(self) -> None:
        title = self._title_edit.text().strip()
        if not title:
            return
        deadline_dt = datetime.combine(self._deadline_date_edit.date(), self._deadline_time_edit.time().toPyTime())
        deadline_iso = deadline_dt.isoformat()
        self._items.append({"title": title, "deadline": deadline_iso})
        self._title_edit.clear()
        self._refresh_list()

    def _remove_selected(self) -> None:
        for index in sorted(
            (i for i, cb in enumerate(self._checkboxes) if cb.isChecked()), reverse=True
        ):
            del self._items[index]
        self._refresh_list()

    def result_config(self) -> dict:
        return {"items": self._items}


class ProgressSettingsDialog(QDialog):
    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("进度条设置")
        self.setWindowIcon(app_icon())
        self.setStyleSheet(CONFIG_WINDOW_QSS)
        self.resize(520, 340)
        self._items: list[dict] = list(config.get("items", []))
        self._checkboxes: list[QCheckBox] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        toolbar = QHBoxLayout()
        toolbar.addWidget(_section_title("进度条列表"), 1)
        remove_btn = QPushButton("删除选中")
        remove_btn.clicked.connect(self._remove_selected)
        toolbar.addWidget(remove_btn)
        layout.addLayout(toolbar)
        self._list_widget = QListWidget()
        layout.addWidget(self._list_widget, 1)

        entry = _settings_card(layout, "添加进度条")
        add_row = QHBoxLayout()
        self._title_edit = QLineEdit()
        self._title_edit.setPlaceholderText("标题，如 本学期进度")
        self._start_edit = DateField()
        self._start_edit.setToolTip("开始日期")
        self._end_edit = DateField()
        self._end_edit.setToolTip("结束日期")
        add_btn = QPushButton("添加")
        add_btn.clicked.connect(self._add_item)
        add_row.addWidget(self._title_edit)
        add_row.addWidget(self._start_edit)
        add_row.addWidget(self._end_edit)
        add_row.addWidget(add_btn)
        entry.addLayout(add_row)

        button_row = QHBoxLayout()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存")
        save_btn.setProperty("primary", True)
        save_btn.clicked.connect(self.accept)
        button_row.addStretch(1)
        button_row.addWidget(cancel_btn)
        button_row.addWidget(save_btn)
        layout.addLayout(button_row)

        self._refresh_list()

    def _refresh_list(self) -> None:
        self._list_widget.clear()
        self._checkboxes = [
            _add_checkable_row(self._list_widget, f"{item['title']} — {item['start']} ~ {item['end']}")
            for item in self._items
        ]

    def _add_item(self) -> None:
        title = self._title_edit.text().strip()
        if not title:
            return
        start_iso = self._start_edit.date().isoformat()
        end_iso = self._end_edit.date().isoformat()
        self._items.append({"title": title, "start": start_iso, "end": end_iso})
        self._title_edit.clear()
        self._refresh_list()

    def _remove_selected(self) -> None:
        for index in sorted(
            (i for i, cb in enumerate(self._checkboxes) if cb.isChecked()), reverse=True
        ):
            del self._items[index]
        self._refresh_list()

    def result_config(self) -> dict:
        return {"items": self._items}


SETTINGS_DIALOGS = {
    "weather": WeatherSettingsDialog,
    "countdown": CountdownSettingsDialog,
    "progress": ProgressSettingsDialog,
    "schedule": ScheduleSettingsDialog,
}


_WIDGET_DESCRIPTIONS = {
    "clock": "当前时间，每秒自动更新",
    "weather": "当前天气与未来几日预报",
    "floating_todo": "集中显示没有日期的待办",
    "countdown": "跟踪临近事件的剩余时间",
    "progress": "查看长期目标的完成进度",
    "schedule": "查看当前学期的周课表",
}


class _DragHandle(QLabel):
    def __init__(self, begin_drag: Callable[[], None], parent=None):
        super().__init__("⋮⋮", parent)
        self.setObjectName("dragHandle")
        self.setToolTip("按住并拖动以调整桌面顺序")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._begin_drag = begin_drag
        self._press_position: Optional[QPoint] = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._press_position is not None:
            distance = (event.position().toPoint() - self._press_position).manhattanLength()
            if distance >= QApplication.startDragDistance():
                self._press_position = None
                self._begin_drag()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._press_position = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)


class _WidgetPreview(ElidingLabel):
    def __init__(self, type_id: str, config: dict, parent=None):
        super().__init__(parent=parent)
        self.setObjectName("previewValue")
        self.setMinimumWidth(70)
        self.setMaximumWidth(128)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._type_id = type_id
        self._config = config

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(1_000 if type_id == "clock" else 60_000)
        self._refresh()

    def _refresh(self) -> None:
        if self._type_id == "clock":
            text = datetime.now().strftime("%H:%M:%S")
        elif self._type_id == "weather":
            text = "城市已配置" if self._config.get("location") else "尚未设置城市"
        elif self._type_id == "floating_todo":
            text = "无日期待办列表"
        elif self._type_id == "countdown":
            items = self._config.get("items", [])
            text = f"{len(items)} 个倒计时" if items else "暂无倒计时"
        elif self._type_id == "progress":
            items = self._config.get("items", [])
            text = f"{len(items)} 个长期目标" if items else "暂无长期目标"
        else:
            time_format = "24 小时" if self._config.get("time_format") == "24h" else "12 小时"
            weekends = "显示周末" if self._config.get("show_weekends") else "工作日课表"
            text = f"{time_format} · {weekends}"
        self.setText(text)
        self.setToolTip(text)


class WidgetsTab(QWidget):
    def __init__(
        self,
        store: WidgetConfigStore,
        on_changed: Callable[[], None],
        parent=None,
    ):
        super().__init__(parent)
        self._store = store
        self._on_changed = on_changed

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(12)

        panel_card = _settings_card(self._layout)
        panel_row = QHBoxLayout()
        panel_row.setSpacing(8)
        panel_row.addWidget(_section_title("面板"))
        self._active_panel = MAIN_PANEL_ID
        self._panel_picker = QComboBox()
        self._panel_picker.setObjectName("desktopPanelPicker")
        self._panel_picker.setAccessibleName("当前桌面面板")
        self._panel_picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._panel_picker.setMinimumContentsLength(12)
        self._panel_picker.currentIndexChanged.connect(self._select_panel)
        panel_row.addWidget(self._panel_picker, 1)
        new_panel = QPushButton("新建面板…")
        new_panel.clicked.connect(self._create_panel)
        panel_row.addWidget(new_panel)
        self._panel_actions = QPushButton("面板操作")
        menu = QMenu(self._panel_actions)
        menu.addAction("重命名…", self._rename_panel)
        menu.addAction("移除面板…", self._remove_panel)
        self._panel_actions.setMenu(menu)
        panel_row.addWidget(self._panel_actions)
        panel_card.addLayout(panel_row)

        widgets_header = QHBoxLayout()
        widgets_header.addWidget(_section_title("组件"))
        self._component_count = _settings_caption("")
        widgets_header.addWidget(self._component_count, 1)
        self._disable_all_button = QPushButton("全部关闭")
        self._disable_all_button.setToolTip("关闭当前面板的所有组件")
        self._disable_all_button.clicked.connect(self._disable_all)
        widgets_header.addWidget(self._disable_all_button)
        self._add_component_button = QPushButton("添加组件")
        self._add_component_button.setProperty("primary", True)
        widgets_header.addWidget(self._add_component_button)
        self._layout.addLayout(widgets_header)

        self._list_pages = QStackedWidget()
        self._list = QListWidget()
        self._list.setObjectName("widgetSettingsList")
        self._list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self._list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._list.setDropIndicatorShown(True)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.model().rowsMoved.connect(self._on_rows_moved)
        self._list_pages.addWidget(self._list)
        empty = QFrame()
        empty.setObjectName("settingsEmpty")
        empty_layout = QVBoxLayout(empty)
        empty_layout.addWidget(_settings_caption("当前面板还没有组件。"), alignment=Qt.AlignmentFlag.AlignCenter)
        self._list_pages.addWidget(empty)
        self._layout.addWidget(self._list_pages, 1)

        self.render()

    def render(self) -> None:
        panels = {MAIN_PANEL_ID: "主面板 · 日历", **self._store.component_panels}
        if self._active_panel not in panels:
            self._active_panel = MAIN_PANEL_ID
        self._panel_picker.blockSignals(True)
        self._panel_picker.clear()
        for panel_id, name in panels.items():
            self._panel_picker.addItem(name, panel_id)
        self._panel_picker.setCurrentIndex(self._panel_picker.findData(self._active_panel))
        self._panel_picker.blockSignals(False)
        self._panel_actions.setEnabled(self._active_panel != MAIN_PANEL_ID)
        indices = [i for i, item in enumerate(self._store.items) if item.panel_id == self._active_panel]
        enabled_count = len(self._store.enabled_items(self._active_panel))
        self._component_count.setText(f"{enabled_count} 个已启用 / 共 {len(indices)} 个" if indices else "")
        self._disable_all_button.setEnabled(bool(enabled_count))
        self._set_add_items_menu(panels)
        self._list.clear()
        self._list_pages.setCurrentIndex(0 if indices else 1)

        for index in indices:
            instance = self._store.items[index]
            definition = WIDGET_DEFINITIONS[instance.type_id]

            row = QFrame()
            row.setObjectName("widgetSettingsRow")
            row.setFixedHeight(60)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 7, 10, 7)
            row_layout.setSpacing(8)

            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, instance.type_id)
            item.setSizeHint(QSize(0, 60))
            self._list.addItem(item)

            drag_handle = _DragHandle(lambda list_item=item: self._begin_drag(list_item))
            row_layout.addWidget(drag_handle)

            enabled_checkbox = QPushButton("已启用" if instance.enabled else "已关闭")
            enabled_checkbox.setObjectName("componentAction")
            enabled_checkbox.setAccessibleName(f"启用{definition.display_name}")
            enabled_checkbox.setFixedWidth(66)
            enabled_checkbox.setCheckable(True)
            enabled_checkbox.setChecked(instance.enabled)
            enabled_checkbox.toggled.connect(lambda checked, i=index: self._toggle_enabled(i, checked))

            text_column = QVBoxLayout()
            text_column.setSpacing(1)
            name_label = ElidingLabel(definition.display_name)
            name_label.setObjectName("settingsValue")
            description = ElidingLabel(_WIDGET_DESCRIPTIONS[instance.type_id])
            description.setObjectName("widgetDescription")
            text_column.addWidget(name_label)
            text_column.addWidget(description)
            row_layout.addLayout(text_column, 1)

            row_layout.addWidget(_WidgetPreview(instance.type_id, instance.config))
            row_layout.addWidget(enabled_checkbox)

            if len(panels) > 1 or definition.configurable:
                manage = QPushButton("管理" if len(panels) > 1 else "设置")
                manage.setObjectName("componentAction")
                manage.setFixedWidth(68)
                manage.setAccessibleName(f"管理{definition.display_name}")
                if len(panels) > 1:
                    menu = QMenu(manage)
                    if definition.configurable:
                        menu.addAction("设置", lambda _checked=False, i=index: self._open_settings(i))
                    move_menu = menu.addMenu("移动到")
                    for panel_id, name in panels.items():
                        if panel_id != self._active_panel:
                            move_menu.addAction(name, lambda _checked=False, i=index, target=panel_id: self._move_widget(i, target))
                    manage.setMenu(menu)
                else:
                    manage.clicked.connect(lambda _checked=False, i=index: self._open_settings(i))
                row_layout.addWidget(manage)
            else:
                row_layout.addSpacing(68)
            self._list.setItemWidget(item, row)

    def _select_panel(self) -> None:
        self._active_panel = self._panel_picker.currentData() or MAIN_PANEL_ID
        self.render()

    def _set_add_items_menu(self, panels: dict[str, str]) -> None:
        old_menu = self._add_component_button.menu()
        menu = QMenu(self._add_component_button)
        for index, item in enumerate(self._store.items):
            if item.panel_id == self._active_panel and item.enabled:
                continue
            name = WIDGET_DEFINITIONS[item.type_id].display_name
            if item.panel_id != self._active_panel:
                name = f"{name}（从 {panels[item.panel_id]} 移入）"
            menu.addAction(name, lambda _checked=False, i=index: self._add_widget(i))
        self._add_component_button.setMenu(menu)
        self._add_component_button.setEnabled(not menu.isEmpty())
        if old_menu is not None:
            old_menu.deleteLater()

    def _create_panel(self) -> None:
        name, accepted = QInputDialog.getText(self, "新建面板", "面板名称", text="组件面板")
        if accepted and name.strip():
            self._active_panel = self._store.create_panel(name.strip())
            self._save_and_refresh()

    def _rename_panel(self) -> None:
        current = self._store.component_panels[self._active_panel]
        name, accepted = QInputDialog.getText(self, "重命名面板", "面板名称", text=current)
        if accepted and name.strip():
            self._store.component_panels[self._active_panel] = name.strip()
            self._save_and_refresh()

    def _remove_panel(self) -> None:
        answer = QMessageBox.question(self, "移除面板", "此面板上的组件会回到主面板，并设为关闭。要移除吗？")
        if answer == QMessageBox.StandardButton.Yes:
            self._store.remove_panel(self._active_panel)
            self._active_panel = MAIN_PANEL_ID
            self._save_and_refresh()

    def _add_widget(self, index: int) -> None:
        self._store.set_enabled(index, True)
        self._move_widget(index, self._active_panel)

    def _move_widget(self, index: int, panel_id: str) -> None:
        self._store.items[index].panel_id = panel_id
        self._save_and_refresh()

    def _begin_drag(self, item: QListWidgetItem) -> None:
        self._list.setCurrentItem(item)
        self._list.startDrag(Qt.DropAction.MoveAction)

    def _on_rows_moved(self, *_args) -> None:
        type_ids = [
            self._list.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self._list.count())
        ]
        self._store.reorder(type_ids, self._active_panel)
        self._store.save()
        self._on_changed()
        QTimer.singleShot(0, self.render)

    def _toggle_enabled(self, index: int, checked: bool) -> None:
        self._store.set_enabled(index, checked)
        self._save_and_refresh()

    def _disable_all(self) -> None:
        for index, item in enumerate(self._store.items):
            if item.panel_id == self._active_panel:
                self._store.set_enabled(index, False)
        self._save_and_refresh()

    def _save_and_refresh(self) -> None:
        self._store.save()
        self._on_changed()
        self.render()

    def open_widget_settings(self, type_id: str) -> None:
        index = next(
            (index for index, instance in enumerate(self._store.items) if instance.type_id == type_id),
            None,
        )
        if index is None:
            return
        panel_id = self._store.items[index].panel_id
        if self._active_panel != panel_id:
            self._active_panel = panel_id
            self.render()
        for row in range(self._list.count()):
            item = self._list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == type_id:
                self._list.setCurrentItem(item)
                self._list.scrollToItem(item)
                break
        if WIDGET_DEFINITIONS[type_id].configurable:
            self._open_settings(index)

    def _open_settings(self, index: int) -> None:
        instance = self._store.items[index]
        dialog_class = SETTINGS_DIALOGS.get(instance.type_id)
        if dialog_class is None:
            return
        dialog = dialog_class(instance.config, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._store.update_config(index, dialog.result_config())
            self._store.save()
            self._on_changed()


class UISettingsTab(QWidget):
    """界面外观调整：日历悬浮窗背板透明度与启动行为。"""

    def __init__(
        self,
        current_panel_alpha: int,
        on_panel_alpha_changed: Callable[[int], None],
        current_calendar_font_scale: int,
        current_calendar_screen_label: str,
        on_calendar_font_scale_changed: Callable[[int], None],
        parent=None,
        *,
        current_calendar_interaction_mode: str = DEFAULT_CALENDAR_INTERACTION_MODE,
        on_calendar_interaction_mode_changed: Optional[Callable[[str], None]] = None,
        current_calendar_scroll_sensitivity: int = DEFAULT_CALENDAR_SCROLL_SENSITIVITY,
        on_calendar_scroll_sensitivity_changed: Optional[Callable[[int], None]] = None,
    ):
        super().__init__(parent)
        self._on_panel_alpha_changed = on_panel_alpha_changed
        self._on_calendar_font_scale_changed = on_calendar_font_scale_changed

        self._on_calendar_interaction_mode_changed = on_calendar_interaction_mode_changed or (lambda _mode: None)
        self._on_calendar_scroll_sensitivity_changed = (
            on_calendar_scroll_sensitivity_changed or (lambda _value: None)
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        calendar = _settings_card(layout, "月历浏览")
        calendar_row = QFrame()
        calendar_row_layout = QHBoxLayout(calendar_row)
        calendar_row_layout.setContentsMargins(0, 0, 0, 0)
        calendar_row_layout.setSpacing(8)

        calendar_text = QVBoxLayout()
        calendar_text.setSpacing(1)
        calendar_name = QLabel("月份浏览")
        calendar_description = QLabel("使用按钮翻月，或连续滚动浏览")
        calendar_description.setObjectName("widgetDescription")
        calendar_text.addWidget(calendar_name)
        calendar_text.addWidget(calendar_description)
        calendar_row_layout.addLayout(calendar_text, 1)

        self._calendar_mode_group = QButtonGroup(self)
        self._calendar_mode_group.setExclusive(True)
        self._click_mode_button = QPushButton("点击模式")
        self._scroll_mode_button = QPushButton("滚动模式")
        for button in (self._click_mode_button, self._scroll_mode_button):
            button.setObjectName("calendarModeButton")
            button.setCheckable(True)
            self._calendar_mode_group.addButton(button)
            calendar_row_layout.addWidget(button)
        self._click_mode_button.clicked.connect(
            lambda: self._set_calendar_interaction_mode(CALENDAR_INTERACTION_CLICK)
        )
        self._scroll_mode_button.clicked.connect(
            lambda: self._set_calendar_interaction_mode(CALENDAR_INTERACTION_SCROLL)
        )
        self.set_calendar_interaction_mode(current_calendar_interaction_mode)
        calendar.addWidget(calendar_row)
        calendar.addWidget(_settings_divider())

        sensitivity_row = QFrame()
        sensitivity_layout = QHBoxLayout(sensitivity_row)
        sensitivity_layout.setContentsMargins(0, 0, 0, 0)
        sensitivity_layout.setSpacing(12)

        sensitivity_text = QVBoxLayout()
        sensitivity_text.setSpacing(1)
        sensitivity_name = QLabel("滚动灵敏度")
        sensitivity_description = QLabel("数值越低，每次滚动移动的距离越短")
        sensitivity_description.setObjectName("widgetDescription")
        sensitivity_text.addWidget(sensitivity_name)
        sensitivity_text.addWidget(sensitivity_description)
        sensitivity_layout.addLayout(sensitivity_text, 1)

        self._scroll_sensitivity_slider = QSlider(Qt.Orientation.Horizontal)
        self._scroll_sensitivity_slider.setRange(
            MIN_CALENDAR_SCROLL_SENSITIVITY,
            MAX_CALENDAR_SCROLL_SENSITIVITY,
        )
        self._scroll_sensitivity_slider.setSingleStep(5)
        self._scroll_sensitivity_slider.setPageStep(25)
        self._scroll_sensitivity_slider.setMinimumWidth(170)
        self._scroll_sensitivity_slider.setValue(
            normalize_calendar_scroll_sensitivity(current_calendar_scroll_sensitivity)
        )
        self._scroll_sensitivity_value = QLabel(f"{self._scroll_sensitivity_slider.value()}%")
        self._scroll_sensitivity_value.setMinimumWidth(42)
        self._scroll_sensitivity_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._scroll_sensitivity_slider.valueChanged.connect(self._set_calendar_scroll_sensitivity)
        sensitivity_layout.addWidget(self._scroll_sensitivity_slider)
        sensitivity_layout.addWidget(self._scroll_sensitivity_value)
        calendar.addWidget(sensitivity_row)

        appearance = _settings_card(layout, "外观")
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(QLabel("面板背景不透明度"))
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, 100)
        self._slider.setValue(round(current_panel_alpha / 255 * 100))
        self._value_label = QLabel(f"{self._slider.value()}%")
        self._value_label.setObjectName("settingsValue")
        self._value_label.setMinimumWidth(44)
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._slider.valueChanged.connect(self._on_slider_changed)
        opacity_row.addWidget(self._slider, 1)
        opacity_row.addWidget(self._value_label)
        appearance.addLayout(opacity_row)
        appearance.addWidget(_settings_divider())

        font_row = QHBoxLayout()
        font_row.addWidget(QLabel("当前显示器的月历字号"))
        self._calendar_font_slider = QSlider(Qt.Orientation.Horizontal)
        self._calendar_font_slider.setRange(MIN_CALENDAR_FONT_SCALE, MAX_CALENDAR_FONT_SCALE)
        self._calendar_font_slider.setSingleStep(5)
        self._calendar_font_slider.setPageStep(10)
        self._calendar_font_slider.setValue(normalize_calendar_font_scale(current_calendar_font_scale))
        self._calendar_font_value_label = QLabel(f"{self._calendar_font_slider.value()}%")
        self._calendar_font_value_label.setObjectName("settingsValue")
        self._calendar_font_value_label.setMinimumWidth(44)
        self._calendar_font_value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._calendar_font_slider.valueChanged.connect(self._on_calendar_font_slider_changed)
        font_row.addWidget(self._calendar_font_slider, 1)
        font_row.addWidget(self._calendar_font_value_label)
        appearance.addLayout(font_row)
        self._calendar_screen_label = _settings_caption(current_calendar_screen_label)
        appearance.addWidget(self._calendar_screen_label)
        appearance.addWidget(_settings_caption("每块显示器单独记忆字号，月历移到另一块屏幕时自动切换。"))

        startup = _settings_card(layout, "启动")
        self._autostart_checkbox = QCheckBox("开机自动启动")
        self._autostart_checkbox.setChecked(load_appearance()["autostart_enabled"])
        self._autostart_checkbox.toggled.connect(self._on_autostart_toggled)
        startup.addWidget(self._autostart_checkbox)
        layout.addStretch(1)

    def _set_calendar_interaction_mode(self, mode: str) -> None:
        normalized = normalize_calendar_interaction_mode(mode)
        self.set_calendar_interaction_mode(normalized)
        self._on_calendar_interaction_mode_changed(normalized)

    def set_calendar_interaction_mode(self, mode: str) -> None:
        normalized = normalize_calendar_interaction_mode(mode)
        self._click_mode_button.blockSignals(True)
        self._scroll_mode_button.blockSignals(True)
        self._click_mode_button.setChecked(normalized == CALENDAR_INTERACTION_CLICK)
        self._scroll_mode_button.setChecked(normalized == CALENDAR_INTERACTION_SCROLL)
        self._click_mode_button.blockSignals(False)
        self._scroll_mode_button.blockSignals(False)

    def _set_calendar_scroll_sensitivity(self, value: int) -> None:
        normalized = normalize_calendar_scroll_sensitivity(value)
        self._scroll_sensitivity_value.setText(f"{normalized}%")
        self._on_calendar_scroll_sensitivity_changed(normalized)

    def _on_autostart_toggled(self, checked: bool) -> None:
        save_appearance(autostart_enabled=checked)
        error = autostart.enable_autostart() if checked else autostart.disable_autostart()
        self._autostart_checkbox.setToolTip(error or "")
        if error:
            QToolTip.showText(self._autostart_checkbox.mapToGlobal(self._autostart_checkbox.rect().bottomLeft()), error)

    def _on_slider_changed(self, percent: int) -> None:
        self._value_label.setText(f"{percent}%")
        alpha = round(percent / 100 * 255)
        self._on_panel_alpha_changed(alpha)

    def _on_calendar_font_slider_changed(self, percent: int) -> None:
        self._calendar_font_value_label.setText(f"{percent}%")
        self._on_calendar_font_scale_changed(percent)

    def set_calendar_font_context(self, scale: int, screen_label: str) -> None:
        normalized = normalize_calendar_font_scale(scale)
        self._calendar_screen_label.setText(screen_label)
        self._calendar_font_slider.blockSignals(True)
        self._calendar_font_slider.setValue(normalized)
        self._calendar_font_slider.blockSignals(False)
        self._calendar_font_value_label.setText(f"{normalized}%")


class HolidayInfoTab(QWidget):
    """法定节假日每年安排不同，需要用户自行下载当年数据导入；母亲节/父亲节等公式类特殊日期不需要导入，自动计算。"""

    def __init__(self, on_holidays_changed: Callable[[], None], parent=None):
        super().__init__(parent)
        self._on_holidays_changed = on_holidays_changed

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        overview = _settings_card(layout)
        row = QHBoxLayout()
        summary = QVBoxLayout()
        summary.addWidget(_section_title("节假日数据"))
        self._status_label = _settings_caption(self._current_status_text())
        summary.addWidget(self._status_label)
        row.addLayout(summary, 1)
        import_btn = QPushButton("选择 JSON 文件…")
        import_btn.setProperty("primary", True)
        import_btn.clicked.connect(self._import_file)
        row.addWidget(import_btn)
        overview.addLayout(row)
        overview.addWidget(_settings_caption("导入会替换当前数据，月历会立即更新。感恩节等按规则计算的日期会继续自动显示。"))

        format_card = _settings_card(layout, "文件格式")
        format_card.addWidget(_settings_caption(
            "使用日期对应名称的 JSON 对象。中国法定节假日可参考国务院当年的通知，"
            "美国报税截止日等特殊日期可从对应政府网站核对。"
        ))
        example = QLabel(
            '{\n  "2026-01-01": "元旦",\n  "2026-04-15": "美国报税截止日",\n  "2026-05-01": "劳动节"\n}'
        )
        example.setObjectName("settingsCode")
        example.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        format_card.addWidget(example)
        layout.addStretch(1)

    def _current_status_text(self) -> str:
        path = get_holidays_file()
        if not path.exists():
            return "当前未导入任何节假日数据"
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return f"当前已导入 {len(data)} 条节假日数据"
        except (json.JSONDecodeError, OSError):
            return "当前节假日数据文件格式异常"

    def _import_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "选择节假日数据文件", "", "JSON 文件 (*.json)")
        if not file_path:
            return
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("根节点必须是对象")
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "导入失败", f"文件格式不正确：{exc}")
            return

        with open(get_holidays_file(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        self._status_label.setText(self._current_status_text())
        self._on_holidays_changed()


class MonitorSettingsTab(QWidget):
    """Every saved desktop panel, grouped by display configuration."""

    def __init__(
        self, store: WidgetConfigStore, on_save_layout: Optional[Callable[[], None]], parent=None,
    ):
        super().__init__(parent)
        self._store = store
        self._on_save_layout = on_save_layout
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        toolbar = QHBoxLayout()
        toolbar.addWidget(_section_title("已保存的布局"), 1)
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.refresh_layouts)
        toolbar.addWidget(refresh_btn)
        if on_save_layout is not None:
            self._save_layout_btn = QPushButton("保存当前布局")
            self._save_layout_btn.setProperty("primary", True)
            self._save_layout_btn.clicked.connect(self._save_current_layout)
            toolbar.addWidget(self._save_layout_btn)
        layout.addLayout(toolbar)

        self._summary = _settings_caption("重新连接同一组显示器时，各面板会恢复各自保存的位置和尺寸。")
        layout.addWidget(self._summary)
        self._groups = QVBoxLayout()
        self._groups.setSpacing(12)
        layout.addLayout(self._groups)
        layout.addStretch(1)
        self.refresh_layouts()

    def _save_current_layout(self) -> None:
        if self._on_save_layout is None:
            return
        try:
            self._on_save_layout()
        except OSError as error:
            QMessageBox.warning(self, "保存布局失败", str(error))
            return
        self.refresh_layouts()
        self._summary.setText("已保存当前显示器组合下所有面板的位置和尺寸。")

    def refresh_layouts(self) -> None:
        while self._groups.count():
            widget = self._groups.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

        current = compute_monitor_signature()
        main_profiles, component_profiles = list_desktop_layouts()
        panels = [
            (name, component_profiles.get(panel_id, {}))
            for panel_id, name in self._store.component_panels.items()
        ]
        signatures = set(main_profiles)
        for _, profiles in panels:
            signatures.update(profiles)
        if not signatures:
            _settings_card(self._groups).addWidget(_settings_caption("当前还没有保存显示器布局。"))
            return

        for signature in sorted(signatures, key=lambda value: (value != current, value)):
            is_current = signature == current
            title = "当前显示器组合" if is_current else "显示器组合"
            group = _settings_card(self._groups, title)
            group.addWidget(_settings_caption(signature))
            group.addWidget(_settings_divider())

            grid = QGridLayout()
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(8)
            for column, header in enumerate(("面板", "位置 (X, Y)", "尺寸", "左栏宽度", "上区比例")):
                self._add_cell(grid, 0, column, header, heading=True)
                grid.setColumnStretch(column, (3, 2, 2, 1, 1)[column])
            group.addLayout(grid)

            row = 1
            main = main_profiles.get(signature)
            if main is not None:
                ratio = main.get("left_top_ratio")
                self._add_panel_row(
                    grid, row, "主面板 · 日历",
                    (main.get("x"), main.get("y"), main.get("width"), main.get("height")),
                    left_width=str(main.get("left_area_width", "—")),
                    ratio=f"{ratio:.0%}" if isinstance(ratio, (int, float)) else "—",
                )
                row += 1
            for name, profiles in panels:
                geometry = profiles.get(signature)
                if geometry is not None:
                    self._add_panel_row(grid, row, name, geometry)
                    row += 1

    def _add_panel_row(self, grid, row, name, geometry, *, left_width="—", ratio="—") -> None:
        x, y, width, height = geometry
        values = (name, f"({x}, {y})", f"{width} × {height}", left_width, ratio)
        for column, value in enumerate(values):
            self._add_cell(grid, row, column, value)

    @staticmethod
    def _add_cell(grid: QGridLayout, row: int, column: int, text: str, *, heading: bool = False) -> None:
        label = ElidingLabel(text)
        label.setObjectName("settingsValue" if heading else "settingsSubtitle")
        label.setToolTip(text)
        grid.addWidget(label, row, column)


class SyncTab(QWidget):
    """Gist Token 填写 + 立即同步 + 状态显示。Token 改动需要重启 DeskToDo 才会生效，
    不在面板里动态重建同步线程，避免运行时热切换带来的复杂度。"""

    def __init__(self, sync_manager: Optional[SyncManager], parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        status_card = _settings_card(layout)
        status_row = QHBoxLayout()
        status_row.setSpacing(12)
        state = QVBoxLayout()
        state.addWidget(_section_title("同步状态"))
        self._status_label = _settings_caption("尚未配置同步" if sync_manager is None else "等待下一次同步…")
        self._status_label.setTextFormat(Qt.TextFormat.PlainText)
        state.addWidget(self._status_label)
        status_row.addLayout(state, 1)
        sync_now_btn = QPushButton("立即同步")
        sync_now_btn.setProperty("primary", True)
        sync_now_btn.setEnabled(sync_manager is not None)
        if sync_manager is not None:
            sync_now_btn.clicked.connect(sync_manager.sync_now)
            sync_manager.state_changed.connect(self._status_label.setText)
        status_row.addWidget(sync_now_btn)
        status_card.addLayout(status_row)

        token_card = _settings_card(layout, "GitHub Gist Token")
        token_row = QHBoxLayout()
        self._token_edit = QLineEdit(crypto.load_gist_token() or "")
        self._token_edit.setAccessibleName("GitHub Gist Token")
        self._token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        token_row.addWidget(self._token_edit, 1)
        save_btn = QPushButton("保存 Token")
        save_btn.clicked.connect(self._save_token)
        token_row.addWidget(save_btn)
        token_card.addLayout(token_row)
        token_card.addWidget(_settings_caption("保存后退出并重新打开 DeskToDo。"))

        gist_card = _settings_card(layout, "Gist ID")
        gist_card.addWidget(_settings_caption("默认查找当前账号的 DeskToDo Gist。要指定已有的 Gist，请填写 ID。"))
        gist_id_row = QHBoxLayout()
        self._gist_id_edit = QLineEdit(crypto.load_gist_id() or "")
        self._gist_id_edit.setAccessibleName("Gist ID")
        gist_id_row.addWidget(self._gist_id_edit, 1)
        copy_gist_id_btn = QPushButton("复制")
        copy_gist_id_btn.clicked.connect(self._copy_gist_id)
        gist_id_row.addWidget(copy_gist_id_btn)
        clear_gist_id_btn = QPushButton("清除")
        clear_gist_id_btn.clicked.connect(self._clear_gist_id)
        gist_id_row.addWidget(clear_gist_id_btn)
        save_gist_id_btn = QPushButton("保存 Gist ID")
        save_gist_id_btn.clicked.connect(self._save_gist_id)
        gist_id_row.addWidget(save_gist_id_btn)
        gist_card.addLayout(gist_id_row)
        gist_card.addWidget(_settings_caption("更改完成后重新打开 DeskToDo，即可使用新配置。"))
        layout.addStretch(1)

    def _save_token(self) -> None:
        token = self._token_edit.text().strip()
        if token:
            crypto.save_gist_token(token)

    def _save_gist_id(self) -> None:
        gist_id = self._gist_id_edit.text().strip()
        if gist_id:
            crypto.save_gist_id(gist_id)

    def _clear_gist_id(self) -> None:
        crypto.clear_gist_id()
        self._gist_id_edit.clear()

    def _copy_gist_id(self) -> None:
        gist_id = self._gist_id_edit.text().strip() or crypto.load_gist_id() or ""
        QApplication.clipboard().setText(gist_id)


class AboutTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        card = _settings_card(layout)
        row = QHBoxLayout()
        row.setSpacing(14)
        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(48, 48))
        row.addWidget(icon)
        details = QVBoxLayout()
        details.setSpacing(2)
        details.addWidget(_section_title("DeskToDo"))
        details.addWidget(_settings_caption(f"版本 {__version__}"))
        row.addLayout(details, 1)
        card.addLayout(row)
        card.addWidget(_settings_divider())
        card.addWidget(_settings_caption("联系 XCH_ShawnXu"))
        layout.addStretch(1)


class CalendarCategoriesTab(QWidget):
    def __init__(self, store: TaskStore, on_changed: Callable[[], None]):
        super().__init__()
        self._store = store
        self._on_changed = on_changed
        self._fields: dict[str, tuple[QLineEdit, QCheckBox]] = {}
        self._baseline: dict[str, tuple[str, bool]] = {}

        layout = QVBoxLayout(self)
        card = _settings_card(layout)
        for category in store.calendar.categories():
            row = QHBoxLayout()
            row.setSpacing(10)
            swatch = QWidget()
            swatch.setFixedSize(16, 16)
            swatch.setStyleSheet(f"background: {category.color}; border: 1px solid #6c7179; border-radius: 4px;")
            row.addWidget(swatch)
            name = QLineEdit()
            name.setAccessibleName(f"类别名称：{category.name}")
            row.addWidget(name, 1)
            enabled = QCheckBox("启用")
            enabled.setAccessibleName(f"启用：{category.name}")
            row.addWidget(enabled)
            self._fields[category.id] = name, enabled
            card.addLayout(row)

        save = QPushButton("保存类别")
        save.clicked.connect(self._save)
        layout.addWidget(save, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        for category in self._store.calendar.categories():
            name, enabled = self._fields[category.id]
            self._baseline[category.id] = category.name, category.enabled
            name.setText(category.name)
            enabled.setChecked(category.enabled)

    def _values(self) -> dict[str, tuple[str, bool]]:
        return {key: (name.text().strip(), enabled.isChecked()) for key, (name, enabled) in self._fields.items()}

    def refresh_if_clean(self) -> None:
        if self._values() == self._baseline:
            self.refresh()

    def _save(self) -> None:
        values = self._values()
        changes = {key: value for key, value in values.items() if value != self._baseline[key]}
        if any(not name for name, _ in changes.values()):
            QMessageBox.warning(self, "类别名称", "请输入类别名称。")
            return
        enabled = {category.id: category.enabled for category in self._store.calendar.categories()}
        enabled.update({key: value[1] for key, value in changes.items()})
        if not any(enabled.values()):
            QMessageBox.warning(self, "日程类别", "请至少启用一个类别。")
            return
        changed = False
        for key, (name, is_enabled) in changes.items():
            changed |= self._store.calendar.set_category(key, name, is_enabled)
        if changed:
            self._store.save_calendar()
            self._on_changed()
        self.refresh()


class ConfigWindow(QWidget):
    _PAGE_INFO = [
        ("桌面组件", "选择面板，然后添加、调整顺序或移动组件。"),
        ("月历与外观", "调整翻月方式、面板背景、字号和开机启动。"),
        ("数据同步", "通过 GitHub Gist 在设备间同步待办任务。"),
        ("节假日信息", "更新月历上的年度节假日和特定日期。"),
        ("显示屏设置", "查看和保存各桌面面板在不同显示器组合下的布局。"),
        ("关于", ""),
    ]

    def __init__(
        self,
        store: WidgetConfigStore,
        on_widgets_changed: Callable[[], None],
        sync_manager: Optional[SyncManager] = None,
        current_panel_alpha: int = 230,
        on_panel_alpha_changed: Optional[Callable[[int], None]] = None,
        current_calendar_font_scale: int = 100,
        current_calendar_screen_label: str = "",
        on_calendar_font_scale_changed: Optional[Callable[[int], None]] = None,
        on_holidays_changed: Optional[Callable[[], None]] = None,
        current_calendar_interaction_mode: str = DEFAULT_CALENDAR_INTERACTION_MODE,
        on_calendar_interaction_mode_changed: Optional[Callable[[str], None]] = None,
        current_calendar_scroll_sensitivity: int = DEFAULT_CALENDAR_SCROLL_SENSITIVITY,
        on_calendar_scroll_sensitivity_changed: Optional[Callable[[int], None]] = None,
        parent=None,
        *,
        on_save_desktop_layout: Optional[Callable[[], None]] = None,
        task_store: TaskStore | None = None,
        on_categories_changed: Callable[[], None] | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("DeskToDo 设置")
        self.setWindowIcon(app_icon())
        self.setWindowFlags(Qt.WindowType.Window)
        self.setObjectName("settingsWindow")
        self.resize(900, 630)
        self.setMinimumSize(760, 520)
        self.setStyleSheet(CONFIG_WINDOW_QSS)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("settingsSidebar")
        sidebar.setFixedWidth(172)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(13, 22, 13, 14)
        sidebar_layout.setSpacing(0)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 0, 0)
        brand_row.setSpacing(8)
        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(29, 29))
        brand_row.addWidget(icon)
        brand = QLabel("DeskToDo")
        brand.setObjectName("settingsBrand")
        brand_row.addWidget(brand, 1)
        sidebar_layout.addLayout(brand_row)
        sidebar_layout.addSpacing(18)

        self._nav_list = QListWidget()
        self._nav_list.setObjectName("settingsNav")
        self._nav_list.setAccessibleName("设置导航")
        self._page_info = list(self._PAGE_INFO)
        if task_store is not None:
            self._page_info.insert(-1, ("日程类别", "重命名或停用预设类别。停用后，已有日程仍显示该类别。"))
        self._nav_list.addItems([title for title, _subtitle in self._page_info])
        self._nav_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sidebar_layout.addWidget(self._nav_list)
        layout.addWidget(sidebar)

        content = QFrame()
        content.setObjectName("settingsContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(26, 21, 24, 19)
        content_layout.setSpacing(6)

        self._page_title = QLabel()
        self._page_title.setObjectName("settingsTitle")
        content_layout.addWidget(self._page_title)
        self._page_subtitle = _settings_caption("")
        content_layout.addWidget(self._page_subtitle)
        content_layout.addSpacing(4)
        content_layout.addWidget(_settings_divider())
        content_layout.addSpacing(5)

        self._stack = QStackedWidget()
        content_layout.addWidget(self._stack, 1)
        layout.addWidget(content, 1)

        self._widgets_tab = WidgetsTab(store, on_widgets_changed)
        self._stack.addWidget(self._widgets_tab)
        self._ui_settings_tab = UISettingsTab(
            current_panel_alpha,
            on_panel_alpha_changed or (lambda alpha: None),
            current_calendar_font_scale,
            current_calendar_screen_label,
            on_calendar_font_scale_changed or (lambda scale: None),
            current_calendar_interaction_mode=current_calendar_interaction_mode,
            on_calendar_interaction_mode_changed=on_calendar_interaction_mode_changed,
            current_calendar_scroll_sensitivity=current_calendar_scroll_sensitivity,
            on_calendar_scroll_sensitivity_changed=on_calendar_scroll_sensitivity_changed,
        )
        self._monitor_tab = MonitorSettingsTab(store, on_save_desktop_layout)
        pages = [
            self._ui_settings_tab,
            SyncTab(sync_manager),
            HolidayInfoTab(on_holidays_changed or (lambda: None)),
            self._monitor_tab,
            AboutTab(),
        ]
        self._categories_tab = None
        if task_store is not None:
            self._categories_tab = CalendarCategoriesTab(task_store, on_categories_changed or (lambda: None))
            pages.insert(-1, self._categories_tab)
        for page in pages:
            page.layout().setContentsMargins(0, 0, 3, 2)
            scroll = QScrollArea()
            scroll.setObjectName("settingsPageScroll")
            scroll.viewport().setStyleSheet("background: #191a1c;")
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(page)
            self._stack.addWidget(scroll)

        self._nav_list.currentRowChanged.connect(self._on_page_changed)
        self._nav_list.setCurrentRow(0)

    def _on_page_changed(self, index: int) -> None:
        if not 0 <= index < len(self._page_info):
            return
        self._stack.setCurrentIndex(index)
        page = self._stack.currentWidget()
        if isinstance(page, QScrollArea) and page.widget() is self._monitor_tab:
            self._monitor_tab.refresh_layouts()
        self.refresh_categories()
        title, subtitle = self._page_info[index]
        self._page_title.setText(title)
        self._page_subtitle.setText(subtitle)
        self._page_subtitle.setVisible(bool(subtitle))

    def refresh_categories(self) -> None:
        if self._categories_tab is not None:
            self._categories_tab.refresh_if_clean()

    def set_calendar_font_context(self, scale: int, screen_label: str) -> None:
        self._ui_settings_tab.set_calendar_font_context(scale, screen_label)

    def open_widget_settings(self, type_id: str) -> None:
        self._nav_list.setCurrentRow(0)
        self._widgets_tab.open_widget_settings(type_id)
