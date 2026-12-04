import gc
import os
import sys
from datetime import date, time
from threading import Event

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, Qt, QTime, pyqtSignal
from PyQt6.QtGui import QColor, QContextMenuEvent, QGuiApplication, QHelpEvent, QMouseEvent, QPalette, QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QInputDialog, QLabel, QMessageBox, QPushButton, QScrollArea, QSystemTrayIcon, QToolTip, QVBoxLayout, QWidget

from deskcal.ui.config_panel.config_window import ConfigWindow, SyncTab, UISettingsTab, WidgetsTab
from deskcal.core.storage import (
    CALENDAR_INTERACTION_CLICK, CALENDAR_INTERACTION_SCROLL, TaskStore,
    atomic_write_json, get_window_state_file, list_desktop_layouts,
    save_component_panel_geometry, save_window_geometry,
)
from deskcal.core.models import DatedTask, Priority, RecurrenceRule, RecurrenceType
from deskcal.core.schedule_models import CourseEntry, CourseResource, Term
from deskcal.core.schedule_storage import ScheduleStore
from deskcal.ui.desktop_overlay.calendar_grid import (
    CalendarGrid,
    ClickCalendarView,
    DayCellWidget,
    ScrollCalendarView,
    ScrollMonthSection,
    shifted_month,
)
from deskcal.ui.desktop_overlay.desktop_panel import DesktopPanel
from deskcal.ui.desktop_overlay.overlay_window import OverlayWindow
from deskcal.ui.desktop_overlay.task_chip import TaskChipWidget
from deskcal.ui.desktop_overlay.task_details import TaskDetailsPopup
from deskcal.ui.desktop_overlay.widgets.registry import MAIN_PANEL_ID, WidgetConfigStore
from deskcal.ui.desktop_overlay.widgets.schedule_widget import ScheduleWidget
from deskcal.ui.desktop_overlay.widgets import schedule_widget as schedule_widgets
from deskcal.ui.desktop_overlay.widgets import weather_widget
from deskcal.ui.dialogs.task_dialog import TaskDialog
from deskcal.ui.schedule.course_resource import CourseResourcePopup
from deskcal.ui.schedule.schedule_settings import CourseEditDialog
from deskcal.tray import tray_icon
from deskcal.utils import crypto


@pytest.fixture(scope="module")
def qt_app():
    instance = QApplication.instance() or QApplication([])
    instance.setQuitOnLastWindowClosed(False)
    return instance


@pytest.fixture
def app(qt_app):
    yield qt_app
    qt_app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()


@pytest.fixture
def calendar_widget(app):
    widgets = []

    def create(widget_type, *args):
        widget = widget_type(*args)
        widgets.append(widget)
        return widget

    yield create
    for widget in widgets:
        widget.close()
        widget.deleteLater()
        app.sendPostedEvents(widget, QEvent.Type.DeferredDelete)


def test_today_cell_uses_red_border_without_changing_border_width(app):
    today_cell = DayCellWidget(date(2026, 9, 8), True, True, 100, lambda _day: None, lambda _day: None)
    regular_cell = DayCellWidget(date(2026, 9, 9), True, False, 100, lambda _day: None, lambda _day: None)

    assert "QFrame#dayCell { border: 2px solid #e53935; }" in today_cell.styleSheet()
    assert "QFrame#dayCell { border: 2px solid rgba(255, 255, 255, 160); }" in regular_cell.styleSheet()


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS menu bar behavior")
def test_menu_bar_opens_settings_only_from_menu_and_can_restore_hidden_panels(app, monkeypatch):
    class Window(QWidget):
        def __init__(self):
            super().__init__()
            self.settings_count = 0
            self.tour_count = 0

        def open_config_panel(self):
            self.settings_count += 1

        def start_guided_tour(self):
            assert self.isVisible()
            self.tour_count += 1

        def set_tour_tray_hint_callback(self, callback):
            pass

        def set_locked(self, locked):
            pass

    window = Window()
    window.show()
    tray = tray_icon.TrayIcon(window, parent=window)
    try:
        actions = {action.text(): action for action in tray.contextMenu().actions()}
        assert "显示桌面面板" not in actions
        tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
        assert window.settings_count == 0
        actions["打开设置面板"].trigger()
        assert window.settings_count == 1

        hide = actions[tray_icon.HIDE_LABEL]
        hide.trigger()
        assert not window.isVisible()
        assert hide.text() == "提前结束隐藏"
        assert tray._hide_timer.interval() == 15_000
        hide.trigger()
        assert window.isVisible()
        assert not tray._hide_timer.isActive()
        assert hide.text() == tray_icon.HIDE_LABEL

        hide.trigger()
        actions["重新查看使用引导"].trigger()
        assert window.isVisible() and window.tour_count == 1

        monkeypatch.setattr(tray_icon, "HIDE_DURATION_MS", 10)
        hide.trigger()
        QTest.qWait(50)
        assert window.isVisible()
        assert hide.text() == tray_icon.HIDE_LABEL
    finally:
        window.close()
        window.deleteLater()
        app.sendPostedEvents(window, QEvent.Type.DeferredDelete)


def test_calendar_task_area_keeps_panel_transparency(app, tmp_path, monkeypatch):
    monkeypatch.setenv("DESKTODO_DATA_DIR", str(tmp_path))
    day = date(2026, 12, 4)
    task = DatedTask.create("示例日程", Priority.RED, RecurrenceRule(RecurrenceType.ONCE, day))
    panel = DesktopPanel()
    panel.set_background_opacity(136)
    cell = DayCellWidget(day, True, False, 100, lambda *_: None, lambda *_: None)
    cell.set_tasks([task], lambda *_: None, TaskStore(tmp_path / "tasks.json"))
    QVBoxLayout(panel).addWidget(cell)
    panel.resize(290, 165)
    content = cell.findChild(QScrollArea).widget()
    palette = content.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#303030"))
    content.setPalette(palette)

    panel.show()
    try:
        app.processEvents()
        center = content.mapTo(panel, content.rect().center())
        pixmap = panel.grab()
        ratio = pixmap.devicePixelRatio()
        image = pixmap.toImage()
        blank_row = round(center.y() * ratio)
        backing = image.pixelColor(round(4 * ratio), blank_row)
        assert backing.alpha() == 136
        assert image.pixelColor(round(center.x() * ratio), blank_row) == backing
    finally:
        panel.close()
        panel.deleteLater()
        app.sendPostedEvents(panel, QEvent.Type.DeferredDelete)


def test_registered_widget_shortcut_opens_its_settings(app):
    opened = []

    class OverlayStub:
        def open_config_panel(self, type_id):
            opened.append(type_id)

    widget = QWidget()
    layout = QVBoxLayout(widget)
    child = QLabel("天气内容")
    layout.addWidget(child)
    OverlayWindow._enable_widget_settings(OverlayStub(), widget, "weather")
    widget.resize(200, 100)
    widget.show()
    app.processEvents()

    assert widget.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
    position = QPoint(4, 4)
    event = QContextMenuEvent(
        QContextMenuEvent.Reason.Mouse,
        position,
        child.mapToGlobal(position),
    )
    QApplication.sendEvent(child, event)
    assert opened == ["weather"]


def test_task_chip_keeps_its_existing_right_click_edit(app):
    opened = []

    class OverlayStub:
        def open_config_panel(self, type_id):
            opened.append(type_id)

    widget = QWidget()
    layout = QVBoxLayout(widget)
    task_chip = TaskChipWidget(name="任务", color="#e53935", completed=False)
    layout.addWidget(task_chip)
    OverlayWindow._enable_widget_settings(OverlayStub(), widget, "floating_todo")
    edits = []
    task_chip.editRequested.connect(lambda: edits.append(True))
    widget.resize(200, 100)
    widget.show()
    app.processEvents()

    position = QPoint(2, 2)
    event = QContextMenuEvent(
        QContextMenuEvent.Reason.Mouse,
        position,
        task_chip._name_label.mapToGlobal(position),
    )
    QApplication.sendEvent(task_chip._name_label, event)

    assert edits == [True]
    assert opened == []


def test_task_priority_marker_leaves_space_for_checkbox(app):
    chip = TaskChipWidget(name="示例任务", color="#e53935", completed=False)
    chip.show()
    try:
        app.processEvents()
        assert chip._checkbox.geometry().right() < chip._color_dot.geometry().left()
    finally:
        chip.close()


@pytest.mark.parametrize("editing", [False, True])
def test_once_task_dialog_fits_on_first_open_and_after_changing_recurrence(app, tmp_path, editing):
    selected_date = date(2026, 11, 30)
    task = DatedTask.create("示例任务", Priority.RED, RecurrenceRule(type=RecurrenceType.ONCE, date=selected_date))
    dialog = TaskDialog(
        TaskStore(file_path=tmp_path / "tasks.json"),
        default_date=selected_date,
        existing_task=task if editing else None,
    )
    dialog.show()
    try:
        app.processEvents()
        original_height = dialog.height()
        assert original_height >= dialog.sizeHint().height()
        assert dialog._recurrence_combo.height() >= dialog._recurrence_combo.sizeHint().height()
        assert dialog._once_date_edit.height() >= dialog._once_date_edit.sizeHint().height()
        assert dialog.maximumHeight() > original_height

        assert [dialog._recurrence_combo.itemData(i) for i in range(dialog._recurrence_combo.count())] == [
            RecurrenceType.ONCE, RecurrenceType.SPECIFIC_DATES,
        ]
        assert [dialog._category_combo.itemText(i) for i in range(dialog._category_combo.count())] == [
            "Exams", "School", "Trip", "General",
        ]
        dialog._all_day_check.setChecked(False)
        app.processEvents()
        assert dialog.height() > original_height
        dialog._all_day_check.setChecked(True)
        app.processEvents()
        assert dialog.height() == original_height
        assert dialog._once_date_edit.date() == selected_date
    finally:
        dialog.close()


def test_calendar_task_saves_details_and_reopens_for_the_clicked_date(app, tmp_path, monkeypatch):
    day = date(2026, 12, 11)
    second_day = date(2027, 1, 2)
    store = TaskStore(file_path=tmp_path / "tasks.json")
    dialog = TaskDialog(store, default_date=day)
    dialog._name_edit.setText("考试 <期末>")
    dialog._recurrence_combo.setCurrentIndex(dialog._recurrence_combo.findData(RecurrenceType.SPECIFIC_DATES))
    dialog._specific_dates = [day, second_day]
    dialog._all_day_check.setChecked(False)
    dialog._start_time_edit.setTime(QTime(8, 30))
    dialog._has_end_time_check.setChecked(True)
    dialog._end_time_edit.setTime(QTime(8, 0))
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args[1]))
    dialog._on_save()
    assert warnings == ["时间错误"]
    assert not store.dated_tasks

    dialog._end_time_edit.setTime(QTime(11, 0))
    dialog._location_edit.setText(" A & B 楼 ")
    dialog._notes_edit.setPlainText("带证件\n提前到")
    dialog._on_save()
    store.load()
    task, = store.dated_tasks.values()
    assert task.recurrence.dates == [day, second_day]
    assert (task.start_time, task.end_time) == (time(8, 30), time(11))
    assert task.location == "A & B 楼"
    assert task.notes == "带证件\n提前到"

    cell = DayCellWidget(second_day, True, False, 100, lambda _day: None, lambda _day: None)
    opened = []
    cell.set_tasks([task], lambda selected, clicked_day: opened.append((selected, clicked_day)), store)
    cell.resize(180, 120)
    cell.show()
    try:
        app.processEvents()
        chip = cell.findChild(TaskChipWidget)
        QTest.mouseClick(chip._name_label, Qt.MouseButton.LeftButton)
        assert opened == []
        popup = chip.findChild(TaskDetailsPopup)
        assert popup is not None and popup.isVisible()
        labels = [label.text() for label in popup.findChildren(QLabel)]
        for detail in ("考试 <期末>", "2027年1月2日  ·  08:30 – 11:00", "A & B 楼", "带证件\n提前到"):
            assert detail in labels
        QTest.mouseClick(cell, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
        assert not popup.isVisible()

        QTest.mouseClick(chip._name_label, Qt.MouseButton.LeftButton)
        QTest.mouseDClick(chip._name_label, Qt.MouseButton.LeftButton)
        assert opened == [(task, second_day)]
        assert not any(card.isVisible() for card in chip.findChildren(TaskDetailsPopup))
        QTest.mouseClick(chip.drag_handle, Qt.MouseButton.LeftButton)
        assert opened == [(task, second_day)]
        assert store.calendar.order_for(second_day) == []
    finally:
        cell.close()

    edit = TaskDialog(store, default_date=second_day, existing_task=task)
    assert edit._start_time_edit.time() == QTime(8, 30)
    assert edit._end_time_edit.time() == QTime(11, 0)
    assert edit._notes_edit.toPlainText() == task.notes
    edit._all_day_check.setChecked(True)
    edit._on_save()
    store.load()
    assert store.dated_tasks[task.id].start_time is None
    assert store.dated_tasks[task.id].end_time is None


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS calendar input")
def test_macos_date_add_opens_on_first_click_and_right_click_does_nothing(app, tmp_path):
    calendar = ClickCalendarView(TaskStore(tmp_path / "tasks.json"))
    calendar.resize(1000, 720)
    calendar.show()
    try:
        app.processEvents()
        cell = next(cell for cell in calendar._day_cells if not cell._is_current_month)
        QTest.mouseClick(cell, Qt.MouseButton.RightButton)
        assert calendar._task_dialog is None

        add = next(button for button in cell.findChildren(QPushButton) if button.text() == "+")
        QTest.mouseClick(add, Qt.MouseButton.LeftButton)
        dialog = calendar._task_dialog
        assert dialog is not None and dialog.isVisible()
        assert dialog._default_date == cell._day
        assert dialog.windowModality() == Qt.WindowModality.NonModal

        dialog._name_edit.setText("未保存")
        QTest.mouseClick(add, Qt.MouseButton.LeftButton)
        assert calendar._task_dialog is dialog
        assert dialog._name_edit.text() == "未保存"
        dialog.reject()
        assert calendar._task_dialog is None
    finally:
        calendar.close()
        calendar.deleteLater()
        app.sendPostedEvents(calendar, QEvent.Type.DeferredDelete)


def test_calendar_address_uses_full_card_width(app, tmp_path):
    day = date(2026, 12, 15)
    address = "2079 Natural History Building; 100 Noyes Laboratory"
    store = TaskStore(tmp_path / "tasks.json")
    task = DatedTask.create("期末考试", Priority.RED, RecurrenceRule(RecurrenceType.ONCE, day), location=address)
    cell = DayCellWidget(day, True, False, 100, lambda *_: None, lambda *_: None)
    cell.set_tasks([task], lambda *_: None, store)
    cell.resize(180, 100)
    cell.show()
    try:
        chip = cell.findChild(TaskChipWidget)
        QTest.mouseClick(chip._name_label, Qt.MouseButton.LeftButton)
        popup = chip.findChild(TaskDetailsPopup)
        label = next(label for label in popup.findChildren(QLabel) if label.text() == address)
        assert label.width() >= popup.width() - 55
        assert label.height() <= label.fontMetrics().lineSpacing() * 3
        popup.close()
    finally:
        cell.close()


def test_calendar_handle_reorders_only_one_date_without_rewriting_tasks(app, tmp_path):
    day = date(2026, 12, 15)
    next_day = date(2026, 12, 16)
    rule = RecurrenceRule(RecurrenceType.SPECIFIC_DATES, dates=[day, next_day])
    store = TaskStore(tmp_path / "tasks.json")
    first = DatedTask.create("第一项", Priority.RED, rule)
    second = DatedTask.create("第二项", Priority.GREEN, rule)
    for task in (first, second):
        store.add_dated_task(task)
    store.save()
    original = store.file_path.read_bytes()

    cell = DayCellWidget(day, True, False, 100, lambda *_: None, lambda *_: None)
    cell.set_tasks([first, second], lambda *_: None, store)
    cell.resize(220, 135)
    cell.show()
    try:
        app.processEvents()
        chip, next_chip = cell.findChildren(TaskChipWidget)
        handle = chip.drag_handle
        start = handle.rect().center()
        target = next_chip.drag_handle.mapToGlobal(next_chip.drag_handle.rect().center())
        QTest.mouseClick(chip._name_label, Qt.MouseButton.LeftButton)
        popup = chip.findChild(TaskDetailsPopup)
        assert popup.isVisible()
        QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=start)
        assert not popup.isVisible()
        move = QMouseEvent(
            QEvent.Type.MouseMove, QPointF(handle.mapFromGlobal(target)), QPointF(target),
            Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(handle, move)
        QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=handle.mapFromGlobal(target))
        QTest.qWait(160)
        assert next_chip.y() < chip.y()
        assert store.calendar.order_for(day) == [second.id, first.id]
        assert store.file_path.read_bytes() == original
        store.load()
        assert store.calendar.tasks_for_day(day, [first, second]) == [second, first]
        assert store.calendar.tasks_for_day(next_day, [first, second]) == [first, second]
        if sys.platform == "darwin":
            context = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(4, 4))
            edits = []
            next_chip.editRequested.connect(lambda: edits.append(True))
            QApplication.sendEvent(next_chip, context)
            assert edits == []
            QTest.mouseClick(next_chip._name_label, Qt.MouseButton.LeftButton)
            popup = next_chip.findChild(TaskDetailsPopup)
            assert [button.text() for button in popup.findChildren(QPushButton)] == ["编辑"]
            assert store.calendar.order_for(day) == [second.id, first.id]
    finally:
        cell.close()


def test_changing_legacy_category_writes_only_calendar_metadata(app, tmp_path):
    day = date(2026, 12, 15)
    store = TaskStore(tmp_path / "tasks.json")
    task = DatedTask.create("已有日程", Priority.RED, RecurrenceRule(RecurrenceType.ONCE, day), location="原地点")
    store.add_dated_task(task)
    store.save()
    original = store.file_path.read_bytes()
    store.calendar.set_category("blue", "Research", True)

    dialog = TaskDialog(store, existing_task=task, default_date=day)
    assert dialog._category_combo.currentText() == "Exams"
    dialog._category_combo.setCurrentIndex(dialog._category_combo.findData("blue"))
    dialog._on_save()
    store.load()
    assert store.file_path.read_bytes() == original
    assert store.calendar.category_for(task).name == "Research"
    store.calendar.set_category("blue", "Lab", False)
    edit = TaskDialog(store, existing_task=task, default_date=day)
    assert edit._category_combo.currentText() == "Lab（已停用）"
    assert store.calendar.category_for(task).color == "#599bf7"
    assert TaskDialog(store, default_date=day)._category_combo.findData("blue") == -1


def test_legacy_task_keeps_its_dates_on_detail_edit_and_can_switch_to_clicked_day(app, tmp_path):
    day = date(2026, 12, 7)
    store = TaskStore(file_path=tmp_path / "tasks.json")
    rule = RecurrenceRule(type=RecurrenceType.WEEKLY, weekdays=[1])
    task = DatedTask.create("每周任务", Priority.GREEN, rule)
    store.add_dated_task(task)
    edit = TaskDialog(store, default_date=day, existing_task=task)
    assert edit._recurrence_combo.currentIndex() == -1
    edit._location_edit.setText("会议室")
    edit._on_save()
    store.load()
    task = store.dated_tasks[task.id]
    assert task.location == "会议室"
    assert task.recurrence.occurs_on(date(2026, 12, 14))

    edit = TaskDialog(store, default_date=day, existing_task=task)
    edit._recurrence_combo.setCurrentIndex(edit._recurrence_combo.findData(RecurrenceType.ONCE))
    edit._on_save()
    assert task.recurrence == RecurrenceRule(type=RecurrenceType.ONCE, date=day)


def test_calendar_day_plus_opens_creation_for_its_date(app):
    day = date(2026, 12, 11)
    created = []
    cell = DayCellWidget(day, True, False, 100, created.append, lambda _day: None)
    cell.show()
    try:
        QTest.mouseClick(cell.findChild(QPushButton), Qt.MouseButton.LeftButton)
        assert created == [day]
    finally:
        cell.close()


def test_widget_settings_focuses_target_and_opens_configurable_dialog(app, tmp_path):
    store = WidgetConfigStore(file_path=tmp_path / "widgets.json")
    store.load()
    tab = WidgetsTab(store, lambda: None)
    opened = []
    tab._open_settings = lambda index: opened.append(store.items[index].type_id)

    tab.open_widget_settings("weather")

    assert tab._list.currentItem().data(Qt.ItemDataRole.UserRole) == "weather"
    assert opened == ["weather"]


def test_widget_without_extra_options_is_still_focused(app, tmp_path):
    store = WidgetConfigStore(file_path=tmp_path / "widgets.json")
    store.load()
    tab = WidgetsTab(store, lambda: None)
    opened = []
    tab._open_settings = lambda index: opened.append(store.items[index].type_id)

    tab.open_widget_settings("clock")

    assert tab._list.currentItem().data(Qt.ItemDataRole.UserRole) == "clock"
    assert opened == []


def test_disabling_all_widgets_expands_calendar_and_keeps_widget_settings(app, tmp_path, monkeypatch):
    monkeypatch.setenv("DESKTODO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(crypto, "load_gist_token", lambda: None)
    widget_store = WidgetConfigStore()
    widget_store.load()
    order = [item.type_id for item in widget_store.items]
    countdown_index = order.index("countdown")
    countdown_config = {"items": [{"title": "示例", "deadline": "2027-01-01"}]}
    widget_store.update_config(countdown_index, countdown_config)
    widget_store.update_config(order.index("weather"), {"location": "test"})
    widget_store.save()

    weather_started = Event()
    release_weather = Event()

    def fetch_forecast(_location):
        weather_started.set()
        release_weather.wait(timeout=5)
        return None

    monkeypatch.setattr(weather_widget, "get_current_weather", lambda _location: None)
    monkeypatch.setattr(weather_widget, "get_city_name", lambda _location: None)
    monkeypatch.setattr(weather_widget, "get_forecast", fetch_forecast)

    window = OverlayWindow(TaskStore())
    window.show()
    window.open_config_panel()
    tab = window._config_window.findChild(WidgetsTab)
    app.processEvents()
    initial_width = window._calendar.width()
    window.set_locked(False)

    try:
        assert weather_started.wait(timeout=1)
        QTest.mouseClick(tab._disable_all_button, Qt.MouseButton.LeftButton)
        app.processEvents()

        assert not window.has_widget_panel()
        assert window._calendar.geometry() == window.rect().marginsRemoved(window.layout().contentsMargins())
        assert window._calendar.width() > initial_width
        assert window._adjust_overlay._divider_at(QPoint(window.main_divider_x(), 20)) is None
        assert not tab._disable_all_button.isEnabled()
        reloaded = WidgetConfigStore()
        reloaded.load()
        assert not reloaded.enabled_items()
        assert [item.type_id for item in reloaded.items] == order
        assert reloaded.items[countdown_index].config == countdown_config

        clock_row = tab._list.itemWidget(tab._list.item(order.index("clock")))
        clock_toggle = next(button for button in clock_row.findChildren(QPushButton) if button.isCheckable())
        QTest.mouseClick(clock_toggle, Qt.MouseButton.LeftButton)
        app.processEvents()

        assert window.has_widget_panel()
        assert window._calendar.width() == initial_width
        assert tab._disable_all_button.isEnabled()
    finally:
        release_weather.set()
        QTest.qWait(30)
        window._config_window.close()
        window.close()


def test_component_panels_move_widgets_and_restore_independent_layout(app, tmp_path, monkeypatch):
    monkeypatch.setenv("DESKTODO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(crypto, "load_gist_token", lambda: None)
    names = iter(("左下课表", "倒计时与进度"))
    monkeypatch.setattr(QInputDialog, "getText", lambda *_args, **_kwargs: (next(names), True))
    opened = []
    monkeypatch.setattr(schedule_widgets, "open_course_resource", lambda target: (opened.append(target) or True, ""))
    schedule = ScheduleStore()
    term = Term.create("示例学期", date(2026, 9, 1), date(2026, 12, 18))
    course = CourseEntry.create(
        code="TEST101", weekdays=[1], start_time=time(10), end_time=time(11),
        color="#F2E6A7", course_resource="https://example.edu/syllabus",
    )
    term.add_course(course)
    schedule.add_term(term)
    schedule.save()
    store = WidgetConfigStore()
    store.load()
    for index in range(len(store.items)):
        store.set_enabled(index, False)
    store.save()

    window = OverlayWindow(TaskStore())
    window.show()
    window.open_config_panel()
    tab = window._config_window.findChild(WidgetsTab)
    app.processEvents()
    original = window.geometry()
    try:
        new_panel = next(button for button in tab.findChildren(QPushButton) if button.text() == "新建面板…")
        QTest.mouseClick(new_panel, Qt.MouseButton.LeftButton)
        panel_id = tab._panel_picker.currentData()
        accessory = window._component_panels[panel_id]
        menu = tab._add_component_button.menu()
        next(action for action in menu.actions() if action.text().startswith("课表")).trigger()
        app.processEvents()
        schedule_widget = accessory.findChild(ScheduleWidget)
        assert schedule_widget is not None
        schedule_widget._grid.courseClicked.emit(course.id, QRect())
        assert opened == [course.course_resource]
        assert not window.has_widget_panel()
        assert window.geometry() == original
        assert not accessory.findChildren(CalendarGrid)

        window.set_locked(False)
        assert not accessory.is_locked()
        accessory.move(30, 90)
        saved = accessory.geometry()
        window.set_locked(True)
        assert accessory.is_locked()
        window.hide()
        assert not accessory.isVisible()
        window.show()
        assert accessory.isVisible()

        schedule_widget.config_changed.emit({"time_format": "24h"})
        tab._panel_picker.setCurrentIndex(tab._panel_picker.findData(MAIN_PANEL_ID))
        assert not tab._disable_all_button.isEnabled()
        window.persist_all_geometry()
        reloaded = WidgetConfigStore()
        reloaded.load()
        assert reloaded.component_panels == {panel_id: "左下课表"}
        assert [item.type_id for item in reloaded.enabled_items(panel_id)] == ["schedule"]
        assert reloaded.enabled_items(panel_id)[0].config["time_format"] == "24h"

        restored_window = OverlayWindow(TaskStore())
        try:
            assert restored_window.geometry() == original
            assert restored_window._component_panels[panel_id].geometry() == saved
        finally:
            restored_window.close()

        tab._panel_picker.setCurrentIndex(tab._panel_picker.findData(panel_id))
        QTest.mouseClick(new_panel, Qt.MouseButton.LeftButton)
        second_panel_id = tab._panel_picker.currentData()
        for name in ("倒计时", "进度条"):
            menu = tab._add_component_button.menu()
            next(action for action in menu.actions() if action.text().startswith(name)).trigger()
        assert len(window._widget_store.enabled_items(second_panel_id)) == 2
        tab._disable_all_button.click()
        app.processEvents()
        assert not window._widget_store.enabled_items(second_panel_id)
        assert len(window._widget_store.enabled_items(panel_id)) == 1
        assert not window.has_widget_panel()
    finally:
        window._config_window.close()
        window.close()


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS desktop placement")
def test_macos_display_change_reuses_primary_layout_and_restores_saved_dual_layout(app, tmp_path, monkeypatch):
    class Display(QObject):
        geometryChanged = pyqtSignal(QRect)

        def __init__(self, geometry, scale):
            super().__init__()
            self.frame = geometry
            self.scale = scale

        def geometry(self):
            return self.frame

        def availableGeometry(self):
            return self.frame.adjusted(0, 45, 0, -75)

        def devicePixelRatio(self):
            return self.scale

    primary = Display(QRect(0, 0, 1512, 993), 2)
    external = Display(QRect(0, -1440, 2560, 1440), 1)
    screens = [primary]
    monkeypatch.setattr(QGuiApplication, "screens", staticmethod(lambda: screens))
    monkeypatch.setattr(QGuiApplication, "primaryScreen", staticmethod(lambda: primary))
    monkeypatch.setenv("DESKTODO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(crypto, "load_gist_token", lambda: None)
    widgets = WidgetConfigStore()
    widgets.load()
    for index in range(len(widgets.items)):
        widgets.set_enabled(index, False)
    panel_id = widgets.create_panel("课表")
    widgets.save()

    single = "1512x993@0,0:2.00"
    dual = single + "|2560x1440@0,-1440:1.00"
    calendar_geometry = (372, 62, 1127, 827)
    schedule_geometry = (16, 418, 340, 470)
    save_window_geometry(single, *calendar_geometry, 260, 0.61, True)
    save_component_panel_geometry(panel_id, single, list(schedule_geometry))
    window = OverlayWindow(TaskStore())
    panel = window._component_panels[panel_id]
    try:
        screens.append(external)
        window._queue_monitor_update()
        assert window._screen_change_timer.isActive()
        window._screen_change_timer.stop()
        window._screen_change_timer.timeout.emit()
        assert window._monitor_signature == dual
        assert window.geometry() == QRect(*calendar_geometry)
        assert panel.geometry() == QRect(*schedule_geometry)
        assert not window.geometry().intersects(panel.geometry())

        profiles, panel_profiles = list_desktop_layouts()
        profiles[dual] = {"x": 206, "y": 206, "width": 1100, "height": 700}
        panel_profiles[panel_id][dual] = [12, 466, 320, 440]
        atomic_write_json(get_window_state_file(), {"profiles": profiles, "component_panels": panel_profiles})
        screens.pop()
        window._on_monitor_signature_maybe_changed()
        screens.append(external)
        window._on_monitor_signature_maybe_changed()
        assert window.geometry() == QRect(*calendar_geometry)
        assert panel.geometry() == QRect(*schedule_geometry)

        external_calendar = (372, -1000, 1127, 827)
        external_geometry = (16, -600, 340, 470)
        save_window_geometry(dual, *external_calendar, 260, 0.61, True)
        save_component_panel_geometry(panel_id, dual, list(external_geometry))
        screens.pop()
        window._on_monitor_signature_maybe_changed()
        assert panel.geometry() == QRect(*schedule_geometry)
        screens.append(external)
        window._on_monitor_signature_maybe_changed()
        assert panel.geometry() == QRect(*schedule_geometry)
        assert window.geometry() == QRect(*calendar_geometry)

        external.frame.moveTo(-2560, 0)
        primary.geometryChanged.emit(primary.frame)
        assert window._screen_change_timer.isActive()
        window._screen_change_timer.stop()
        window._screen_change_timer.timeout.emit()
        assert window._monitor_signature == single + "|2560x1440@-2560,0:1.00"
        assert window.geometry() == QRect(*calendar_geometry)
        assert panel.geometry() == QRect(*schedule_geometry)
        _, panel_profiles = list_desktop_layouts()
        assert panel_profiles[panel_id][dual] == list(external_geometry)

        # The published 2.1 could save an overhanging Split View frame on exit.
        save_window_geometry(single, 0, 64, 1000, 929, 260, 0.61, True)
        screens.pop()
        window._on_monitor_signature_maybe_changed()
        assert primary.availableGeometry().contains(window.geometry())
        assert panel.geometry() == QRect(*schedule_geometry)
        assert not window.geometry().intersects(panel.geometry())
    finally:
        window.close()
        panel.deleteLater()
        app.sendPostedEvents(panel, QEvent.Type.DeferredDelete)
        window.deleteLater()
        app.sendPostedEvents(window, QEvent.Type.DeferredDelete)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS desktop placement")
def test_desktop_panel_adjusts_only_when_unlocked_and_stays_on_primary_display(app):
    class Panel(DesktopPanel):
        def persist_geometry(self):
            pass

    primary = QGuiApplication.primaryScreen().availableGeometry()
    panel = Panel()
    QVBoxLayout(panel).addWidget(QLabel("Desktop panel"))
    panel.setMinimumSize(200, 150)
    panel.setGeometry(primary.x() + 100, primary.y() + 100, 300, 220)
    panel.show()
    try:
        handle = panel._adjust_overlay
        original = panel.geometry()

        def drag(start: QPoint, delta: QPoint, *, lock_during_drag: bool = False) -> None:
            global_start = handle.mapToGlobal(start)
            for kind, local, point, buttons in (
                (QEvent.Type.MouseButtonPress, start, global_start, Qt.MouseButton.LeftButton),
                (QEvent.Type.MouseMove, start + delta, global_start + delta, Qt.MouseButton.LeftButton),
                (QEvent.Type.MouseButtonRelease, start + delta, global_start + delta, Qt.MouseButton.NoButton),
            ):
                button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
                event = QMouseEvent(kind, QPointF(local), QPointF(point), button, buttons, Qt.KeyboardModifier.NoModifier)
                QApplication.sendEvent(handle, event)
                if kind == QEvent.Type.MouseButtonPress and lock_during_drag:
                    panel.set_locked(True)

        drag(QPoint(100, 80), QPoint(-5000, -5000))
        drag(QPoint(panel.width() - 1, 50), QPoint(5000, 0))
        assert panel.geometry() == original

        panel.set_locked(False)
        drag(QPoint(100, 80), QPoint(-5000, -5000))
        assert panel.geometry().topLeft() == primary.topLeft()
        assert panel.size() == original.size()
        drag(QPoint(panel.width() - 1, panel.height() - 1), QPoint(5000, 5000))
        assert panel.geometry() == primary

        drag(QPoint(1, 50), QPoint(100, 0), lock_during_drag=True)
        assert panel.is_locked()
        assert panel.geometry() == primary
    finally:
        panel.close()
        panel.deleteLater()
        app.sendPostedEvents(panel, QEvent.Type.DeferredDelete)


def test_desktop_course_tooltip_and_named_resource_popup(app, tmp_path, monkeypatch):
    monkeypatch.setenv("DESKTODO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(crypto, "load_gist_token", lambda: None)
    example = CourseEntry.create(
        code="ECE 330 D", title="Circuits", instructor="Prof. Smith", location="Room 1",
        weekdays=[2, 4], start_time=time(11), end_time=time(12, 20), color="#F2E6A7",
        notes="A < B", course_resource="https://example.edu/syllabus",
    )
    editor = CourseEditDialog(example)
    first = editor._resource_table.item(0, 0)
    first.setText("Syllabus")
    editor._add_resource_row(CourseResource("作业网站", "https://example.edu/homework"))
    editor._add_resource_row()
    file_path = tmp_path / "slides.pdf"
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args: (str(file_path), ""))
    for column in (2, 3):
        button = editor._resource_table.cellWidget(2, column)
        assert not button.icon().isNull()
        assert editor._resource_table.columnWidth(column) > button.iconSize().width()
    editor._resource_table.cellWidget(2, 2).click()
    assert editor._resource_table.item(2, 1).text() == str(file_path)
    editor._resource_table.cellWidget(2, 3).click()
    course = CourseEntry.create(**editor.values())
    assert (course.code, course.section) == ("ECE330", "D")
    assert [link.name for link in course.resource_links()] == ["Syllabus", "作业网站"]

    store = ScheduleStore()
    term = Term.create("示例学期", date(2026, 9, 1), date(2026, 12, 18))
    term.add_course(course)
    store.add_term(term)
    store.save()
    widgets = WidgetConfigStore()
    widgets.load()
    panel_id = widgets.create_panel("课表")
    schedule = next(item for item in widgets.items if item.type_id == "schedule")
    schedule.panel_id = panel_id
    schedule.config["time_format"] = "24h"
    widgets.save()
    window = OverlayWindow(TaskStore())
    window.show()
    widget = window._component_panels[panel_id].findChild(ScheduleWidget)
    calls = []
    tips = []
    monkeypatch.setattr(schedule_widgets, "open_course_resource", lambda target: (calls.append(target) or True, ""))
    monkeypatch.setattr(QToolTip, "showText", lambda _point, text, *_args: tips.append(text))
    try:
        QTest.qWait(30)
        grid = widget._grid
        point = grid._course_hits[0][0].center().toPoint()
        QApplication.sendEvent(grid, QHelpEvent(QEvent.Type.ToolTip, point, grid.mapToGlobal(point)))
        for fragment in ("ECE330", "Circuits", "Section</b> D", "周二、周四", "11:00–12:20", "Room 1", "Prof. Smith", "A &lt; B"):
            assert fragment in tips[0]
        QTest.mouseClick(grid, Qt.MouseButton.LeftButton, pos=point)
        app.processEvents()
        popup = widget.findChild(CourseResourcePopup)
        assert popup is not None and popup.isVisible()
        assert not calls
        buttons = popup.findChildren(QPushButton)
        assert [button.text() for button in buttons] == ["Syllabus", "作业网站"]
        QTest.mouseClick(buttons[1], Qt.MouseButton.LeftButton)
        assert calls == ["https://example.edu/homework"]
    finally:
        window.close()
        editor.close()


def test_display_settings_saves_and_lists_all_panels_by_display_group(app, tmp_path, monkeypatch):
    monkeypatch.setenv("DESKTODO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(crypto, "load_gist_token", lambda: None)
    widgets = WidgetConfigStore()
    widgets.load()
    schedule_id = widgets.create_panel("课表")
    progress_id = widgets.create_panel("进度")
    widgets.save()
    history = "1920x1080@0,0:1.00"
    save_component_panel_geometry(schedule_id, history, [10, 20, 330, 430])

    window = OverlayWindow(TaskStore())
    window.show()
    window.open_config_panel()
    settings = window._config_window
    settings._nav_list.setCurrentRow(4)
    app.processEvents()
    page = settings._monitor_tab
    try:
        window._component_panels[schedule_id].setGeometry(12, 80, 340, 430)
        window._component_panels[progress_id].setGeometry(30, 90, 350, 250)
        QTest.mouseClick(page._save_layout_btn, Qt.MouseButton.LeftButton)
        app.processEvents()

        main, components = list_desktop_layouts()
        current = window._monitor_signature
        assert current in main
        assert components[schedule_id] == {history: [10, 20, 330, 430], current: [12, 80, 340, 430]}
        assert components[progress_id] == {current: [30, 90, 350, 250]}
        current_card = page._groups.itemAt(0).widget()
        labels = {label.text() for label in current_card.findChildren(QLabel)}
        assert {"当前显示器组合", "主面板 · 日历", "课表", "进度", "(12, 80)", "350 × 250"} <= labels
        previous_card = page._groups.itemAt(1).widget()
        previous_labels = {label.text() for label in previous_card.findChildren(QLabel)}
        assert {history, "课表", "330 × 430"} <= previous_labels
    finally:
        settings.close()
        window.close()


def test_calendar_mode_setting_is_separate_and_notifies_immediately(app):
    changed = []
    tab = UISettingsTab(
        230, lambda _alpha: None, 100, "", lambda _scale: None,
        current_calendar_interaction_mode=CALENDAR_INTERACTION_SCROLL,
        on_calendar_interaction_mode_changed=changed.append,
    )

    assert tab._scroll_mode_button.isChecked()
    assert not tab._click_mode_button.isChecked()

    tab._click_mode_button.click()

    assert changed == [CALENDAR_INTERACTION_CLICK]
    assert tab._click_mode_button.isChecked()


def test_calendar_scroll_sensitivity_setting_notifies_immediately(app):
    changed = []
    tab = UISettingsTab(
        230, lambda _alpha: None, 100, "", lambda _scale: None,
        current_calendar_interaction_mode=CALENDAR_INTERACTION_SCROLL,
        current_calendar_scroll_sensitivity=70,
        on_calendar_scroll_sensitivity_changed=changed.append,
    )

    tab._scroll_sensitivity_slider.setValue(45)

    assert changed == [45]
    assert tab._scroll_sensitivity_value.text() == "45%"


def test_settings_navigation_keeps_sync_actions_available_at_minimum_size(app, tmp_path, monkeypatch):
    class FakeSync(QObject):
        state_changed = pyqtSignal(str)

        def sync_now(self):
            self.state_changed.emit("上次同步成功")

    monkeypatch.setenv("DESKTODO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(crypto, "load_gist_token", lambda: "sample")
    monkeypatch.setattr(crypto, "load_gist_id", lambda: "old-id")
    saved = {}
    monkeypatch.setattr(crypto, "save_gist_id", lambda gist_id: saved.update(gist_id=gist_id))
    widget_store = WidgetConfigStore()
    widget_store.load()
    sync = FakeSync()
    window = ConfigWindow(widget_store, lambda: None, sync_manager=sync)
    window.resize(window.minimumSize())
    window.show()

    try:
        window._nav_list.setCurrentRow(1)
        app.processEvents()
        assert window._ui_settings_tab._click_mode_button.isVisible()
        window._nav_list.setCurrentRow(2)
        app.processEvents()
        page = window.findChild(SyncTab)
        assert page.isVisible()
        assert page._status_label.wordWrap()
        assert page._token_edit.echoMode() == page._token_edit.EchoMode.Password
        buttons = {button.text(): button for button in page.findChildren(QPushButton)}
        page._gist_id_edit.setText("existing-gist")
        QTest.mouseClick(buttons["保存 Gist ID"], Qt.MouseButton.LeftButton)
        QTest.mouseClick(buttons["立即同步"], Qt.MouseButton.LeftButton)
        assert saved == {"gist_id": "existing-gist"}
        assert page._status_label.text() == "上次同步成功"
    finally:
        window.close()


def test_scroll_month_section_contains_only_its_own_dates(calendar_widget, tmp_path):
    section = calendar_widget(
        ScrollMonthSection,
        2026,
        10,
        TaskStore(file_path=tmp_path / "tasks.json"),
        100,
        100,
        lambda _day: None,
        lambda _task, _day: None,
        lambda _event: None,
    )

    assert [cell._day for cell in section._day_cells] == [date(2026, 10, day) for day in range(1, 32)]


def test_calendar_grid_switches_without_replacing_click_mode(calendar_widget, tmp_path):
    calendar = calendar_widget(CalendarGrid, TaskStore(file_path=tmp_path / "tasks.json"))
    click_view = calendar._click_view

    calendar.set_interaction_mode(CALENDAR_INTERACTION_SCROLL)
    assert calendar.interaction_mode == CALENDAR_INTERACTION_SCROLL
    assert calendar._stack.currentWidget() is calendar._scroll_view

    calendar.set_interaction_mode(CALENDAR_INTERACTION_CLICK)
    assert calendar._stack.currentWidget() is click_view


def test_scroll_month_offsets_cross_year_boundaries():
    assert shifted_month(2026, 1, -1) == (2025, 12)
    assert shifted_month(2026, 12, 1) == (2027, 1)


def test_scroll_calendar_row_height_fits_platform_layout(app, calendar_widget, tmp_path):
    store = TaskStore(file_path=tmp_path / "tasks.json")
    click_view = calendar_widget(ClickCalendarView, store)
    scroll_view = calendar_widget(ScrollCalendarView, store)
    for view in (click_view, scroll_view):
        view.resize(1000, 900)
        view.show()
    for _ in range(10):
        app.processEvents()
    scroll_view._apply_row_height_from_viewport()

    if sys.platform == "darwin":
        section = scroll_view._sections[0]
        month_height = 6 * scroll_view._row_height + section.month_chrome_height(6)
        unused_height = scroll_view._scroll_area.viewport().height() - month_height
        assert 0 <= unused_height < 6
    else:
        click_row_height = click_view._day_cells[0].height()
        assert abs(scroll_view._row_height - click_row_height) <= 1
    assert all(cell.height() == scroll_view._row_height for cell in scroll_view._sections[0]._day_cells)


def test_scroll_calendar_keeps_constant_spacing_when_prepending(app, calendar_widget, tmp_path):
    scroll_view = calendar_widget(ScrollCalendarView, TaskStore(file_path=tmp_path / "tasks.json"))
    scroll_view.resize(1000, 900)
    scroll_view.show()
    for _ in range(10):
        app.processEvents()
    scroll_view.ensure_initial_position()
    old_first = scroll_view._sections[0]

    scroll_view._scroll_area.verticalScrollBar().setValue(0)
    scroll_view._start_prefetch("before")
    for _ in range(20):
        app.processEvents()

    spacing = scroll_view._content_layout.spacing()
    gaps = [
        current.y() - (previous.y() + previous.height())
        for previous, current in zip(scroll_view._sections, scroll_view._sections[1:])
    ]
    assert set(gaps) == {spacing}
    assert scroll_view._scroll_area.verticalScrollBar().value() == old_first.y()


def test_scroll_month_height_does_not_clip_last_row_border(app, calendar_widget, tmp_path):
    scroll_view = calendar_widget(ScrollCalendarView, TaskStore(file_path=tmp_path / "tasks.json"))
    scroll_view.resize(1000, 900)
    scroll_view.show()
    for _ in range(10):
        app.processEvents()
    scroll_view._apply_row_height_from_viewport()
    scroll_view._sync_content_height()

    assert all(section.height() >= section._layout.sizeHint().height() for section in scroll_view._sections)


def test_scroll_sensitivity_scales_wheel_distance(app, calendar_widget, tmp_path):
    class WheelEvent:
        def __init__(self):
            self.accepted = False

        def pixelDelta(self):
            return QPoint(0, -100)

        def angleDelta(self):
            return QPoint()

        def accept(self):
            self.accepted = True

    scroll_view = calendar_widget(ScrollCalendarView, TaskStore(file_path=tmp_path / "tasks.json"))
    scroll_view.resize(1000, 900)
    scroll_view.show()
    for _ in range(10):
        app.processEvents()
    bar = scroll_view._scroll_area.verticalScrollBar()
    bar.setValue(500)
    scroll_view.set_scroll_sensitivity(50)
    event = WheelEvent()

    scroll_view._scroll_by_wheel(event)

    assert bar.value() == 550
    assert event.accepted


def test_wheel_over_inner_task_area_always_scrolls_outer_calendar(app, calendar_widget, tmp_path):
    scroll_view = calendar_widget(ScrollCalendarView, TaskStore(file_path=tmp_path / "tasks.json"))
    scroll_view.resize(1000, 900)
    scroll_view.show()
    for _ in range(10):
        app.processEvents()
    scroll_view.ensure_initial_position()
    bar = scroll_view._scroll_area.verticalScrollBar()
    before = bar.value()
    target = scroll_view._sections[2]._day_cells[0].findChild(QScrollArea).viewport()
    local_position = QPointF(2, 2)
    event = QWheelEvent(
        local_position,
        QPointF(target.mapToGlobal(QPoint(2, 2))),
        QPoint(),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.ScrollUpdate,
        False,
    )

    QApplication.sendEvent(target, event)

    assert bar.value() > before
    assert event.isAccepted()


def test_scroll_calendar_resizes_in_place_and_keeps_centered_month(app, calendar_widget, tmp_path):
    scroll_view = calendar_widget(ScrollCalendarView, TaskStore(file_path=tmp_path / "tasks.json"))
    scroll_view.resize(1000, 700)
    scroll_view.show()
    for _ in range(10):
        app.processEvents()
    scroll_view.ensure_initial_position()
    target = scroll_view._sections[3]
    scroll_view._center_section(target)
    original_cell_ids = [id(cell) for section in scroll_view._sections for cell in section._day_cells]

    for height in (820, 560, 900):
        scroll_view.resize(1200, height)
        app.processEvents()
        assert scroll_view._centered_section().key == target.key
        assert all(section.height() == section._layout.sizeHint().height() for section in scroll_view._sections)

    resized_cell_ids = [id(cell) for section in scroll_view._sections for cell in section._day_cells]
    assert resized_cell_ids == original_cell_ids


def test_scroll_calendar_returns_to_current_month_after_inactivity(app, calendar_widget, tmp_path):
    class WheelEvent:
        def pixelDelta(self):
            return QPoint(0, -100)

        def angleDelta(self):
            return QPoint()

        def accept(self):
            pass

    scroll_view = calendar_widget(ScrollCalendarView, TaskStore(file_path=tmp_path / "tasks.json"))
    scroll_view.resize(1000, 900)
    scroll_view.show()
    for _ in range(10):
        app.processEvents()
    scroll_view.ensure_initial_position()
    scroll_view._center_section(scroll_view._sections[-2])

    assert scroll_view._return_to_current_timer.interval() == 15_000
    scroll_view._return_to_current_timer.setInterval(10)
    scroll_view._scroll_by_wheel(WheelEvent())

    assert scroll_view._return_to_current_timer.isActive()
    QTest.qWait(300)

    today = date.today()
    assert scroll_view._centered_section().key == (today.year, today.month)
