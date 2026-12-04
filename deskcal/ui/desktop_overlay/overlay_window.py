"""桌面层窗口：左侧上下分区（滚动组件区 + 课表）与右侧日历主体，
外加无边框/贴底层/半透明背景，以及解锁=可拖动缩放、锁定=恢复日历交互 的窗口行为。

解锁状态下用一个盖住全窗口的半透明"调整模式"层挡住所有点击，由它统一处理拖动/缩放，
日历和内容区本身不需要任何"是否可交互"开关，天然避免了拖动手势和右键建任务的区域冲突。
"""
from __future__ import annotations

import sys
from typing import Callable, Optional

from PyQt6.QtCore import QPoint, QRect, Qt, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from deskcal.core.storage import (
    TaskStore,
    get_main_tour_completed_version,
    list_desktop_layouts,
    load_calendar_font_scale,
    load_calendar_interaction_mode,
    load_calendar_scroll_sensitivity,
    mark_main_tour_completed,
    normalize_calendar_font_scale,
    remove_component_panel_geometry,
    save_calendar_font_scale,
    save_calendar_interaction_mode,
    save_calendar_scroll_sensitivity,
    save_appearance,
    save_window_geometry,
)
from deskcal.core.sync.gist_provider import GistSyncProvider
from deskcal.services.sync_manager import SyncManager
from deskcal.ui.config_panel.config_window import ConfigWindow
from deskcal.ui.desktop_overlay.calendar_grid import COLS, ROWS, CalendarGrid
from deskcal.ui.desktop_overlay.component_panel import (
    DEFAULT_COMPONENT_WIDTH,
    DESKTOP_MARGIN,
    MIN_COMPONENT_WIDTH,
    ComponentPanel,
    default_component_geometry,
    retire_component,
)
from deskcal.ui.desktop_overlay.desktop_panel import DesktopPanel
from deskcal.ui.desktop_overlay.sidebar_todo import SidebarTodo
from deskcal.ui.desktop_overlay.widgets.registry import MAIN_PANEL_ID, WIDGET_DEFINITIONS, WidgetConfigStore, WidgetInstanceConfig
from deskcal.ui.desktop_overlay.widgets.schedule_widget import ScheduleWidget
from deskcal.ui.onboarding.guided_tour import GuidedTourOverlay, TOUR_VERSION
from deskcal.ui.style_utils import make_scroll_area_transparent
from deskcal.utils import crypto
from deskcal.utils.monitor import (
    compute_monitor_signature,
    compute_screen_signature,
    describe_screen,
    screen_layout_signature,
)

DEFAULT_LEFT_AREA_WIDTH = 388
DEFAULT_LEFT_TOP_RATIO = 0.58
MARGIN = 8
GAP = 8
OUTER_MARGIN = MARGIN * 2
COLUMN_SPACING = GAP

# 左侧整体宽度和上下两区高度均可在调整模式中拖动；下限保证内容仍可操作。
MIN_LEFT_AREA_WIDTH = 260
MIN_LEFT_TOP_HEIGHT = 180
MIN_SCHEDULE_HEIGHT = 260

# 最小尺寸不是拍脑袋定的数字，而是反推"日历格子至少能显示日期数字+一条任务"所需的空间
MIN_CELL_WIDTH = 60
MIN_CELL_HEIGHT = 48
CALENDAR_CHROME_HEIGHT = 60  # 年月标题行 + 星期表头行的估算高度

MIN_CALENDAR_WIDTH = MIN_CELL_WIDTH * COLS
MIN_CALENDAR_HEIGHT = CALENDAR_CHROME_HEIGHT + MIN_CELL_HEIGHT * ROWS

MIN_WINDOW_WIDTH = MIN_LEFT_AREA_WIDTH + MIN_CALENDAR_WIDTH + OUTER_MARGIN + COLUMN_SPACING
MIN_WINDOW_HEIGHT = max(MIN_CALENDAR_HEIGHT + OUTER_MARGIN, MIN_LEFT_TOP_HEIGHT + MIN_SCHEDULE_HEIGHT + GAP + OUTER_MARGIN)

class OverlayWindow(DesktopPanel):
    def __init__(self, store: TaskStore, parent=None):
        super().__init__(parent)

        self.setWindowTitle("DeskToDo")
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self._store = store
        self._left_area_width = DEFAULT_LEFT_AREA_WIDTH
        self._left_top_ratio = DEFAULT_LEFT_TOP_RATIO
        self._left_split_manual = False
        self._schedule_enabled = False
        self._calendar_screen_signature = ""
        self._calendar_screen_label = ""
        self._screen_signal_connected = False
        self._widget_store = WidgetConfigStore()
        self._widget_store.load()
        self._restore_geometry()

        self._component_panels: dict[str, ComponentPanel] = {}
        self._retiring_panels: set[ComponentPanel] = set()
        self._config_window: Optional[ConfigWindow] = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(GAP)

        self._left_container = QWidget()
        self._left_container.setFixedWidth(self._left_area_width)
        left_layout = QVBoxLayout(self._left_container)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(GAP)

        self._widget_area_container = QWidget()
        self._widget_area_layout = QVBoxLayout(self._widget_area_container)
        self._widget_area_layout.setContentsMargins(0, 0, 8, 0)
        self._widget_area_layout.setSpacing(4)
        self._widget_area_layout.addStretch(1)

        self._widget_area_scroll = QScrollArea()
        self._widget_area_scroll.setWidget(self._widget_area_container)
        self._widget_area_scroll.setWidgetResizable(True)
        self._widget_area_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._widget_area_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        make_scroll_area_transparent(self._widget_area_scroll)
        left_layout.addWidget(self._widget_area_scroll)

        self._schedule_container = QWidget()
        self._schedule_layout = QVBoxLayout(self._schedule_container)
        self._schedule_layout.setContentsMargins(0, 0, 8, 0)
        self._schedule_layout.setSpacing(0)
        self._schedule_scroll = QScrollArea()
        self._schedule_scroll.setWidget(self._schedule_container)
        self._schedule_scroll.setWidgetResizable(True)
        self._schedule_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._schedule_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._schedule_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        make_scroll_area_transparent(self._schedule_scroll)
        left_layout.addWidget(self._schedule_scroll, 1)

        layout.addWidget(self._left_container)

        self._calendar = CalendarGrid(
            store,
            interaction_mode=load_calendar_interaction_mode(),
            scroll_sensitivity=load_calendar_scroll_sensitivity(),
        )
        layout.addWidget(self._calendar, 1)
        self._refresh_calendar_font_for_current_screen()

        self.render_widgets()

        self._sync_manager: Optional[SyncManager] = None
        gist_token = crypto.load_gist_token()
        if gist_token:
            provider = GistSyncProvider(gist_token)
            self._sync_manager = SyncManager(store, provider, parent=self)
            self._sync_manager.data_changed.connect(self._on_sync_data_changed)

        self._tour_tray_hint_callback: Optional[Callable[[], None]] = None
        self._guided_tour = GuidedTourOverlay(self._guided_tour_anchor, parent=self)
        self._guided_tour.setGeometry(self.rect())
        self._guided_tour.dismissed.connect(self._mark_guided_tour_completed)
        self._guided_tour.stepChanged.connect(self._on_guided_tour_step_changed)

    def set_panel_alpha(self, alpha: int) -> None:
        save_appearance(panel_alpha=alpha)
        self.set_background_opacity(alpha)
        for panel in self._component_panels.values():
            panel.set_background_opacity(alpha)

    def _restore_geometry(self) -> None:
        self._monitor_signature = compute_monitor_signature()
        self._apply_saved_or_default_geometry()

        # Qt may already have moved a window off a disconnected screen. Restore
        # the new layout without saving those interim coordinates to the old one.
        app = QGuiApplication.instance()
        self._screen_change_timer = QTimer(self)
        self._screen_change_timer.setSingleShot(True)
        self._screen_change_timer.timeout.connect(self._on_monitor_signature_maybe_changed)
        app.screenAdded.connect(self._queue_monitor_update)
        app.screenRemoved.connect(self._queue_monitor_update)
        if sys.platform == "darwin":
            app.primaryScreenChanged.connect(self._queue_monitor_update)
            app.screenAdded.connect(self._watch_screen_geometry)
            for screen in app.screens():
                self._watch_screen_geometry(screen)

    def _watch_screen_geometry(self, screen) -> None:
        screen.geometryChanged.connect(self._queue_monitor_update)

    def _queue_monitor_update(self) -> None:
        self._screen_change_timer.start(500)

    def _on_monitor_signature_maybe_changed(self) -> None:
        signature = compute_monitor_signature()
        if signature == self._monitor_signature:
            return
        self._monitor_signature = signature
        self._apply_saved_or_default_geometry()
        self._refresh_calendar_font_for_current_screen()
        for panel in self._component_panels.values():
            self._restore_component_geometry(panel)

    def _current_screen(self):
        return QGuiApplication.screenAt(self.frameGeometry().center()) or self.screen()

    def _refresh_calendar_font_for_current_screen(self) -> None:
        if not hasattr(self, "_calendar"):
            return
        screen = self._current_screen()
        if screen is None:
            return
        signature = compute_screen_signature(screen)
        if signature == self._calendar_screen_signature:
            return
        self._calendar_screen_signature = signature
        self._calendar_screen_label = describe_screen(screen)
        scale = load_calendar_font_scale(signature)
        self._calendar.set_font_scale(scale)
        if self._config_window is not None:
            self._config_window.set_calendar_font_context(scale, self._calendar_screen_label)

    def _set_current_calendar_font_scale(self, scale: int) -> None:
        if not self._calendar_screen_signature:
            self._refresh_calendar_font_for_current_screen()
        normalized = normalize_calendar_font_scale(scale)
        save_calendar_font_scale(self._calendar_screen_signature, normalized)
        self._calendar.set_font_scale(normalized)

    def _set_calendar_interaction_mode(self, mode: str) -> None:
        save_calendar_interaction_mode(mode)
        self._calendar.set_interaction_mode(mode)

    def _set_calendar_scroll_sensitivity(self, value: int) -> None:
        save_calendar_scroll_sensitivity(value)
        self._calendar.set_scroll_sensitivity(value)

    def _apply_saved_or_default_geometry(self) -> None:
        profiles, components = list_desktop_layouts()
        saved = profiles.get(self._monitor_signature)
        self._use_saved_layout = True
        self._fallback_layout_signature = None
        available = None
        if sys.platform == "darwin":
            primary = QGuiApplication.primaryScreen()
            available = primary.availableGeometry()
            primary_signature = screen_layout_signature(primary)
            if saved is not None:
                candidate = self._saved_geometry(saved)
                if not available.intersects(candidate) or (
                    not available.contains(candidate)
                    and self._overlaps_saved_component(candidate, components, self._monitor_signature)
                ):
                    # An older version could save the calendar's tile frame at exit.
                    saved = None
            if (
                saved is not None
                and "|" in self._monitor_signature
                and self._is_legacy_overlapping_layout(saved, components, available)
            ):
                self._use_saved_layout = False
                saved = None
            if saved is None:
                # Reuse one complete layout from the same primary screen when
                # the external display combination has never been saved.
                compatible = (
                    signature for signature in reversed(profiles)
                    if signature not in (primary_signature, self._monitor_signature)
                    and primary_signature in signature.split("|")
                )
                for signature in (primary_signature, *compatible):
                    profile = profiles.get(signature)
                    if profile is None:
                        continue
                    candidate = self._saved_geometry(profile)
                    if not available.contains(candidate):
                        continue
                    if self._overlaps_saved_component(candidate, components, signature):
                        continue
                    saved = profile
                    self._fallback_layout_signature = signature
                    break

        if saved is not None:
            legacy_left_width = (
                saved.get("widget_area_width", 200) + saved.get("sidebar_width", 180) + GAP
            )
            self._left_area_width = max(saved.get("left_area_width", legacy_left_width), MIN_LEFT_AREA_WIDTH)
            ratio = saved.get("left_top_ratio", DEFAULT_LEFT_TOP_RATIO)
            self._left_top_ratio = min(0.9, max(0.1, ratio)) if isinstance(ratio, (int, float)) else DEFAULT_LEFT_TOP_RATIO
            self._left_split_manual = bool(saved.get("left_split_manual", False))

            candidate = self._saved_geometry(saved)
            on_screen = available.intersects(candidate) if available is not None else any(
                screen.availableGeometry().intersects(candidate) for screen in QGuiApplication.screens()
            )
            if on_screen:
                self.setGeometry(self.fit_to_desktop(candidate))
                if hasattr(self, "_left_container"):
                    self.set_left_area_width(self._left_area_width)
                    self._apply_left_split()
                return
        if available is not None:
            component_space = available.width() - MIN_WINDOW_WIDTH - 3 * DESKTOP_MARGIN
            if self._widget_store.component_panels and component_space >= MIN_COMPONENT_WIDTH:
                # Leave room for an independent panel to the left of the calendar.
                reserve = min(DEFAULT_COMPONENT_WIDTH, component_space) + 2 * DESKTOP_MARGIN
                available.adjust(reserve, 0, 0, 0)
            self.setGeometry(self.fit_to_desktop(self._default_calendar_geometry(available)))
        else:
            self.resize(1100, 700)

    def _is_legacy_overlapping_layout(self, profile: dict, components: dict, available: QRect) -> bool:
        calendar = self._saved_geometry(profile)
        if "layout_version" in profile or calendar != self._default_calendar_geometry(available):
            return False

        overlaps = False
        for index, panel_id in enumerate(self._widget_store.component_panels):
            saved = components.get(panel_id, {}).get(self._monitor_signature)
            if saved is None:
                continue
            panel = QRect(*saved)
            if panel != default_component_geometry(calendar, available, index):
                return False
            overlaps = overlaps or calendar.intersects(panel)
        return overlaps

    def _overlaps_saved_component(self, calendar: QRect, components: dict, signature: str) -> bool:
        return any(
            calendar.intersects(QRect(*panel_profiles[signature]))
            for panel_id, panel_profiles in components.items()
            if panel_id in self._widget_store.component_panels and signature in panel_profiles
        )

    @staticmethod
    def _default_calendar_geometry(available: QRect) -> QRect:
        width = max(MIN_WINDOW_WIDTH, min(1100, available.width() - 2 * DESKTOP_MARGIN))
        height = max(MIN_WINDOW_HEIGHT, min(700, available.height() - 2 * DESKTOP_MARGIN))
        return QRect(
            available.x() + (available.width() - width) // 2,
            available.bottom() + 1 - height - DESKTOP_MARGIN,
            width,
            height,
        )

    @staticmethod
    def _saved_geometry(profile: dict) -> QRect:
        return QRect(
            profile["x"], profile["y"],
            max(profile["width"], MIN_WINDOW_WIDTH), max(profile["height"], MIN_WINDOW_HEIGHT),
        )

    def persist_geometry(self, *, include_components: bool = False) -> None:
        geo = self.geometry()
        save_window_geometry(
            self._monitor_signature,
            geo.x(),
            geo.y(),
            geo.width(),
            geo.height(),
            self._left_area_width,
            round(self._left_top_ratio, 4),
            self._left_split_manual,
            component_geometries={
                panel_id: panel.geometry_values() for panel_id, panel in self._component_panels.items()
            } if include_components else None,
        )

    def closeEvent(self, event) -> None:
        self.persist_all_geometry()
        super().closeEvent(event)

    def persist_all_geometry(self) -> None:
        self._on_monitor_signature_maybe_changed()
        self.persist_geometry(include_components=True)

    def left_area_width(self) -> int:
        return self._left_area_width

    def left_top_height(self) -> int:
        return self._widget_area_scroll.height()

    def main_divider_x(self) -> int:
        return MARGIN + self._left_area_width + GAP // 2

    def left_split_y(self) -> int:
        return MARGIN + self.left_top_height() + GAP // 2

    def has_widget_panel(self) -> bool:
        return not self._left_container.isHidden()

    def has_schedule_panel(self) -> bool:
        return self._schedule_enabled

    def set_left_area_width(self, width: int) -> None:
        max_width = self.width() - OUTER_MARGIN - GAP - MIN_CALENDAR_WIDTH
        self._left_area_width = max(MIN_LEFT_AREA_WIDTH, min(width, max_width))
        self._left_container.setFixedWidth(self._left_area_width)

    def set_left_top_height(self, height: int) -> None:
        if not self._schedule_enabled:
            return
        available = max(1, self.height() - OUTER_MARGIN - GAP)
        top_height = max(MIN_LEFT_TOP_HEIGHT, min(height, available - MIN_SCHEDULE_HEIGHT))
        self._left_top_ratio = top_height / available
        self._left_split_manual = True
        self._apply_left_split()

    def _apply_left_split(self) -> None:
        if not hasattr(self, "_widget_area_scroll"):
            return
        self._schedule_scroll.setVisible(self._schedule_enabled)
        if not self._schedule_enabled:
            self._schedule_container.setMinimumHeight(0)
            self._widget_area_scroll.setMinimumHeight(0)
            self._widget_area_scroll.setMaximumHeight(16777215)
            return
        available = max(1, self.height() - OUTER_MARGIN - GAP)
        self._schedule_container.setMinimumHeight(0)
        self._schedule_layout.activate()
        desired_schedule_height = max(MIN_SCHEDULE_HEIGHT, self._schedule_container.sizeHint().height())
        self._schedule_container.setMinimumHeight(desired_schedule_height)
        if self._left_split_manual:
            top_height = round(available * self._left_top_ratio)
        else:
            top_height = available - desired_schedule_height
        top_height = max(MIN_LEFT_TOP_HEIGHT, min(top_height, available - MIN_SCHEDULE_HEIGHT))
        self._left_top_ratio = top_height / available
        self._widget_area_scroll.setFixedHeight(top_height)

    def _on_sync_data_changed(self) -> None:
        self._calendar.render()
        if self._config_window is not None:
            self._config_window.refresh_categories()
        if self._sidebar is not None:
            self._sidebar.render()
        for panel in self._component_panels.values():
            panel.refresh_tasks()

    def render_widgets(self) -> None:
        enabled_items = self._widget_store.enabled_items(MAIN_PANEL_ID)
        show_widgets = bool(enabled_items)
        refresh_adjustment = (
            hasattr(self, "_adjust_overlay")
            and self._adjust_overlay.isVisible()
            and show_widgets != self.has_widget_panel()
        )
        if refresh_adjustment:
            self._adjust_overlay.hide()

        while self._widget_area_layout.count() > 1:
            item = self._widget_area_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                retire_component(widget)

        while self._schedule_layout.count():
            item = self._schedule_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                retire_component(widget)

        self._sidebar = None
        self._schedule_enabled = False
        for instance in enabled_items:
            widget = self._create_widget(instance)
            if isinstance(widget, SidebarTodo):
                self._sidebar = widget
            if instance.type_id == "schedule":
                self._schedule_layout.addWidget(widget)
                self._schedule_enabled = True
                continue
            self._widget_area_layout.insertWidget(self._widget_area_layout.count() - 1, widget)
        self._left_container.setVisible(show_widgets)
        self._apply_left_split()
        if refresh_adjustment:
            super().set_locked(False)
        self._render_component_panels()

    def _create_widget(self, instance: WidgetInstanceConfig) -> QWidget:
        if instance.type_id == "floating_todo":
            widget = SidebarTodo(self._store)
        else:
            widget = WIDGET_DEFINITIONS[instance.type_id].widget_class(instance.config)
        self._enable_widget_settings(widget, instance.type_id)
        if isinstance(widget, ScheduleWidget):
            widget.config_changed.connect(lambda config: self._save_schedule_config(instance, config))
        return widget

    def _save_schedule_config(self, instance: WidgetInstanceConfig, config: dict) -> None:
        instance.config = config
        self._widget_store.save()

    def _render_component_panels(self) -> None:
        definitions = self._widget_store.component_panels
        for panel_id in self._component_panels.keys() - definitions.keys():
            panel = self._component_panels.pop(panel_id)
            self._retiring_panels.add(panel)
            panel.destroyed.connect(lambda _object=None, retired=panel: self._retiring_panels.discard(retired))
            panel.dispose()
            remove_component_panel_geometry(panel_id)

        for index, (panel_id, name) in enumerate(definitions.items()):
            panel = self._component_panels.get(panel_id)
            if panel is None:
                panel = ComponentPanel(panel_id, name, self, index)
                self._restore_component_geometry(panel)
                self._component_panels[panel_id] = panel
                panel.render_components(self._widget_store.enabled_items(panel_id), self._create_widget)
                panel.setVisible(self.isVisible())
                if not self.is_locked():
                    panel.set_locked(False)
            else:
                panel.setWindowTitle(name)
                panel.render_components(self._widget_store.enabled_items(panel_id), self._create_widget)

    def _restore_component_geometry(self, panel: ComponentPanel) -> None:
        panel.restore_geometry(
            self._monitor_signature, self._fallback_layout_signature, use_saved_layout=self._use_saved_layout,
        )

    def set_locked(self, locked: bool) -> None:
        if locked and sys.platform == "darwin":
            self._on_monitor_signature_maybe_changed()
        super().set_locked(locked)
        for panel in self._component_panels.values():
            panel.set_locked(locked)

    def _enable_widget_settings(self, widget: QWidget, type_id: str) -> None:
        widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        widget.customContextMenuRequested.connect(
            lambda _position, target_type_id=type_id: self.open_config_panel(target_type_id)
        )

    def open_config_panel(self, widget_type_id: Optional[str] = None) -> None:
        if self._config_window is None:
            self._config_window = ConfigWindow(
                self._widget_store,
                on_widgets_changed=self.render_widgets,
                sync_manager=self._sync_manager,
                current_panel_alpha=self._panel_alpha,
                on_panel_alpha_changed=self.set_panel_alpha,
                current_calendar_font_scale=load_calendar_font_scale(self._calendar_screen_signature),
                current_calendar_screen_label=self._calendar_screen_label,
                on_calendar_font_scale_changed=self._set_current_calendar_font_scale,
                on_holidays_changed=self._calendar.render,
                current_calendar_interaction_mode=load_calendar_interaction_mode(),
                on_calendar_interaction_mode_changed=self._set_calendar_interaction_mode,
                current_calendar_scroll_sensitivity=load_calendar_scroll_sensitivity(),
                on_calendar_scroll_sensitivity_changed=self._set_calendar_scroll_sensitivity,
                on_save_desktop_layout=self.persist_all_geometry,
                task_store=self._store,
                on_categories_changed=self._calendar.render,
            )
        self._config_window.show()
        self._config_window.raise_()
        self._config_window.activateWindow()
        if isinstance(widget_type_id, str):
            QTimer.singleShot(
                0,
                lambda target_type_id=widget_type_id: self._config_window.open_widget_settings(target_type_id),
            )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not hasattr(self, "_left_container"):
            return  # 构造阶段 _restore_geometry() 里的 resize() 也会触发这个事件，那时子控件还没建好
        if hasattr(self, "_guided_tour"):
            self._guided_tour.setGeometry(self.rect())
        self.set_left_area_width(self._left_area_width)
        self._apply_left_split()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        for panel in self._component_panels.values():
            panel.show()
        window_handle = self.windowHandle()
        if window_handle is not None and not self._screen_signal_connected:
            window_handle.screenChanged.connect(lambda _screen: self._refresh_calendar_font_for_current_screen())
            self._screen_signal_connected = True
        self._refresh_calendar_font_for_current_screen()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        for panel in self._component_panels.values():
            panel.hide()

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        self._refresh_calendar_font_for_current_screen()

    def set_tour_tray_hint_callback(self, callback: Callable[[], None]) -> None:
        self._tour_tray_hint_callback = callback

    def maybe_start_guided_tour(self) -> None:
        if get_main_tour_completed_version() < TOUR_VERSION:
            self.start_guided_tour()

    def start_guided_tour(self) -> None:
        self._guided_tour.setGeometry(self.rect())
        self._guided_tour.start()

    def _mark_guided_tour_completed(self) -> None:
        mark_main_tour_completed(TOUR_VERSION)

    def _on_guided_tour_step_changed(self, step_key: str) -> None:
        if step_key == "tray" and self._tour_tray_hint_callback is not None:
            self._tour_tray_hint_callback()

    def _guided_tour_anchor(self, key: str) -> Optional[QRect]:
        if key == "calendar_day":
            widget = self._calendar.tour_target_cell()
        elif key == "widgets":
            widget = self._widget_area_scroll
        elif key == "schedule":
            widget = self._schedule_scroll if self._schedule_enabled and self._schedule_scroll.isVisible() else None
        else:
            widget = None
        if widget is None or not widget.isVisible():
            return None

        top_left = widget.mapTo(self, QPoint(0, 0))
        rect = QRect(top_left, widget.size()).intersected(self.rect())
        if key in {"widgets", "schedule"} and rect.height() > 220:
            rect.setHeight(220)
        return rect if rect.isValid() else None
