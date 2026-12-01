"""任务创建/编辑弹窗。日历任务与浮动任务复用同一套弹窗，floating=True 时隐藏日期/周期区域。"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional, Union

from PyQt6.QtCore import QTime, QTimer
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from deskcal.core.calendar_metadata import DEFAULT_CATEGORY
from deskcal.core.models import DatedTask, FloatingTask, Priority, RecurrenceRule, RecurrenceType
from deskcal.core.storage import TaskStore
from deskcal.ui.dialogs.date_field import DateField
from deskcal.ui.dialogs.mini_calendar_picker import MiniCalendarPicker
from deskcal.utils.icons import app_icon

PRIORITY_COLORS = {
    Priority.RED: "#e53935",
    Priority.GREEN: "#43a047",
    Priority.ORANGE: "#fb8c00",
    Priority.WHITE: "#ffffff",
}

FLOATING_PRIORITY_ORDER = (Priority.WHITE, Priority.ORANGE, Priority.GREEN, Priority.RED)

RECURRENCE_LABELS = {
    RecurrenceType.ONCE: "单次",
    RecurrenceType.SPECIFIC_DATES: "指定多日",
}

LEGACY_RECURRENCE_LABELS = {
    RecurrenceType.DAILY_RANGE: "范围每天",
    RecurrenceType.WEEKLY: "范围内每周几",
}

# 弹窗不设自己的样式就会从父级（OverlayWindow）继承白字按钮样式，叠在系统默认白色对话框上
# 等于隐形——这里显式给暗色主题，顺便解决"看不到保存按钮"的问题。
DIALOG_QSS = """
QDialog { background-color: #202020; }
QLabel { color: #cccccc; background: transparent; }
QLineEdit, QComboBox, QDateEdit, QTimeEdit, QPlainTextEdit {
    background-color: #2c2c2c;
    color: #ffffff;
    border: 1px solid #444444;
    border-radius: 4px;
    padding: 4px 6px;
}
QTimeEdit:disabled { color: #888888; }
QCheckBox { color: #cccccc; }
QPushButton {
    background-color: #3a3a3a;
    color: #ffffff;
    border: none;
    border-radius: 4px;
    padding: 6px 14px;
}
QPushButton:hover { background-color: #4a4a4a; }
QPushButton:checked { background-color: #2196f3; }
"""


class TaskDialog(QDialog):
    """existing_task 为 None 时是新建；否则是编辑（沿用原 id，不会产生新任务）。"""

    def __init__(
        self,
        store: TaskStore,
        *,
        default_date: Optional[date] = None,
        existing_task: Optional[Union[DatedTask, FloatingTask]] = None,
        floating: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self._store = store
        self._existing_task = existing_task
        self._floating = floating or isinstance(existing_task, FloatingTask)
        self._default_date = default_date or date.today()
        self._specific_dates = [self._default_date]
        self._legacy_rule = (
            existing_task.recurrence
            if isinstance(existing_task, DatedTask) and existing_task.recurrence.type in LEGACY_RECURRENCE_LABELS
            else None
        )

        action = "编辑" if existing_task else "新建"
        item = "任务" if self._floating else "日程"
        self.setWindowTitle(f"{action}{item}")
        self.setWindowIcon(app_icon())
        self.setFixedWidth(320 if self._floating else 360)
        self.setStyleSheet(DIALOG_QSS)

        self._build_ui()
        self._load_existing()
        if not self._floating:
            self._initial_category = self._category_combo.currentData()
            self._initial_location = self._location_edit.text()
            self._initial_notes = self._notes_edit.toPlainText()
        self.adjustSize()

    # ---------- UI 构建 ----------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        layout.addWidget(QLabel("任务名称" if self._floating else "日程名称"))
        self._name_edit = QLineEdit()
        layout.addWidget(self._name_edit)

        if self._floating:
            self._build_priority_picker(layout)
        else:
            self._build_category_picker(layout)
            self._build_calendar_fields(layout)

        button_row = QHBoxLayout()
        if self._existing_task is not None:
            delete_btn = QPushButton("删除")
            delete_btn.clicked.connect(self._on_delete)
            button_row.addWidget(delete_btn)
        button_row.addStretch(1)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._on_save)
        button_row.addWidget(cancel_btn)
        button_row.addWidget(save_btn)
        layout.addLayout(button_row)

    def _build_priority_picker(self, layout: QVBoxLayout) -> None:
        layout.addWidget(QLabel("重要等级"))
        priority_row = QHBoxLayout()
        self._priority_group = QButtonGroup(self)
        self._priority_buttons: dict[Priority, QPushButton] = {}
        for priority in FLOATING_PRIORITY_ORDER:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setFixedSize(36, 24)
            color = PRIORITY_COLORS[priority]
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {color}; border: 1px solid #888; }}"
                f"QPushButton:checked {{ border: 2px solid #2196f3; }}"
            )
            self._priority_group.addButton(btn)
            self._priority_buttons[priority] = btn
            priority_row.addWidget(btn)
        self._priority_buttons[Priority.WHITE].setChecked(True)
        layout.addLayout(priority_row)

    def _build_category_picker(self, layout: QVBoxLayout) -> None:
        layout.addWidget(QLabel("类别"))
        self._category_combo = QComboBox()
        calendar = self._store.calendar
        existing_id = (
            calendar.category_for(self._existing_task).id if isinstance(self._existing_task, DatedTask) else None
        )
        enabled = [category for category in calendar.categories() if category.enabled]
        if not enabled:
            enabled = [calendar.category(DEFAULT_CATEGORY)]
        if existing_id is not None and all(category.id != existing_id for category in enabled):
            enabled.append(calendar.category(existing_id))
        for category in enabled:
            swatch = QPixmap(12, 12)
            swatch.fill(QColor(category.color))
            name = category.name if category.enabled else f"{category.name}（已停用）"
            self._category_combo.addItem(QIcon(swatch), name, category.id)
        preferred = self._category_combo.findData(existing_id or DEFAULT_CATEGORY)
        self._category_combo.setCurrentIndex(max(0, preferred))
        layout.addWidget(self._category_combo)

    def _build_calendar_fields(self, layout: QVBoxLayout) -> None:
        layout.addWidget(QLabel("日期"))
        self._recurrence_combo = QComboBox()
        for recurrence, label in RECURRENCE_LABELS.items():
            self._recurrence_combo.addItem(label, recurrence)
        layout.addWidget(self._recurrence_combo)

        self._once_date_edit = DateField()
        self._once_date_edit.setDate(self._default_date)
        layout.addWidget(self._once_date_edit)

        self._specific_widget = QWidget()
        specific_layout = QHBoxLayout(self._specific_widget)
        specific_layout.setContentsMargins(0, 0, 0, 0)
        self._specific_dates_label = QLabel()
        self._specific_dates_label.setWordWrap(True)
        pick_btn = QPushButton("选择日期")
        pick_btn.clicked.connect(self._open_mini_calendar)
        specific_layout.addWidget(self._specific_dates_label, 1)
        specific_layout.addWidget(pick_btn)
        layout.addWidget(self._specific_widget)
        self._update_specific_dates_label()

        self._legacy_hint = QLabel("保存时会沿用原日期规则。要改日期，请选择单次或指定多日。")
        self._legacy_hint.setWordWrap(True)
        layout.addWidget(self._legacy_hint)

        self._recurrence_combo.currentIndexChanged.connect(self._on_recurrence_changed)
        self._on_recurrence_changed()

        self._all_day_check = QCheckBox("全天")
        self._all_day_check.setChecked(True)
        layout.addWidget(self._all_day_check)

        self._time_fields = QWidget()
        time_row = QHBoxLayout(self._time_fields)
        time_row.setContentsMargins(0, 0, 0, 0)
        time_row.addWidget(QLabel("开始"))
        self._start_time_edit = QTimeEdit(QTime(9, 0))
        self._start_time_edit.setDisplayFormat("HH:mm")
        self._start_time_edit.setAccessibleName("开始时间")
        time_row.addWidget(self._start_time_edit, 1)
        self._has_end_time_check = QCheckBox("结束")
        time_row.addWidget(self._has_end_time_check)
        self._end_time_edit = QTimeEdit(QTime(10, 0))
        self._end_time_edit.setDisplayFormat("HH:mm")
        self._end_time_edit.setAccessibleName("结束时间")
        self._end_time_edit.setEnabled(False)
        self._has_end_time_check.toggled.connect(self._end_time_edit.setEnabled)
        time_row.addWidget(self._end_time_edit, 1)
        layout.addWidget(self._time_fields)
        self._time_fields.hide()
        self._all_day_check.toggled.connect(self._on_all_day_changed)

        layout.addWidget(QLabel("地点"))
        self._location_edit = QLineEdit()
        self._location_edit.setPlaceholderText("选填")
        self._location_edit.setAccessibleName("地点")
        layout.addWidget(self._location_edit)

        layout.addWidget(QLabel("备注"))
        self._notes_edit = QPlainTextEdit()
        self._notes_edit.setPlaceholderText("选填")
        self._notes_edit.setAccessibleName("备注")
        self._notes_edit.setFixedHeight(88)
        layout.addWidget(self._notes_edit)

    def _on_recurrence_changed(self) -> None:
        recurrence = self._recurrence_combo.currentData()
        self._once_date_edit.setVisible(recurrence is RecurrenceType.ONCE)
        self._specific_widget.setVisible(recurrence is RecurrenceType.SPECIFIC_DATES)
        self._legacy_hint.setVisible(self._legacy_rule is not None and recurrence is None)
        if self.isVisible():
            QTimer.singleShot(0, self.adjustSize)

    def _on_all_day_changed(self, checked: bool) -> None:
        self._time_fields.setVisible(not checked)
        if self.isVisible():
            QTimer.singleShot(0, self.adjustSize)

    def _open_mini_calendar(self) -> None:
        picker = MiniCalendarPicker(
            initial_dates=self._specific_dates,
            anchor_date=self._default_date,
            mode="multi",
            parent=self,
        )
        if picker.exec() == QDialog.DialogCode.Accepted:
            self._specific_dates = picker.selected_dates()
            self._update_specific_dates_label()

    def _update_specific_dates_label(self) -> None:
        if not self._specific_dates:
            self._specific_dates_label.setText("未选择日期")
        else:
            count = len(self._specific_dates)
            preview = "、".join(day.isoformat() for day in self._specific_dates[:2])
            self._specific_dates_label.setText(preview if count <= 2 else f"{preview} 等 {count} 天")

    # ---------- 数据加载 ----------
    def _load_existing(self) -> None:
        if self._existing_task is None:
            return

        self._name_edit.setText(self._existing_task.name)
        if isinstance(self._existing_task, FloatingTask):
            self._priority_buttons[self._existing_task.priority].setChecked(True)

        if isinstance(self._existing_task, DatedTask):
            task = self._existing_task
            rule = task.recurrence
            if self._legacy_rule is not None:
                label = LEGACY_RECURRENCE_LABELS[rule.type]
                self._recurrence_combo.setPlaceholderText(f"原周期（{label}）")
            self._recurrence_combo.setCurrentIndex(self._recurrence_combo.findData(rule.type))
            if rule.type is RecurrenceType.ONCE:
                self._once_date_edit.setDate(rule.date)
            elif rule.type is RecurrenceType.SPECIFIC_DATES:
                self._specific_dates = sorted(rule.dates)
                self._update_specific_dates_label()

            if task.start_time is not None:
                self._all_day_check.setChecked(False)
                self._start_time_edit.setTime(QTime(task.start_time.hour, task.start_time.minute))
            if task.end_time is not None:
                self._has_end_time_check.setChecked(True)
                self._end_time_edit.setTime(QTime(task.end_time.hour, task.end_time.minute))
            self._location_edit.setText(task.location)
            self._notes_edit.setPlainText(task.notes)

    # ---------- 保存/删除 ----------
    def _selected_priority(self) -> Priority:
        for priority, btn in self._priority_buttons.items():
            if btn.isChecked():
                return priority
        return Priority.WHITE

    def _build_recurrence_rule(self) -> Optional[RecurrenceRule]:
        rtype = self._recurrence_combo.currentData()
        if rtype is RecurrenceType.ONCE:
            return RecurrenceRule(type=rtype, date=self._once_date_edit.date())
        if rtype is RecurrenceType.SPECIFIC_DATES:
            if not self._specific_dates:
                QMessageBox.warning(self, "未选择", "请至少选择一个日期")
                return None
            return RecurrenceRule(type=rtype, dates=list(self._specific_dates))
        return self._legacy_rule

    def _on_save(self) -> None:
        name = self._name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "未填写", "请输入任务名称")
            return
        if self._existing_task is not None:
            current = self._store.get_task(self._existing_task.id)
            if current is None or current.to_dict() != self._existing_task.to_dict():
                QMessageBox.warning(self, "记录已更新", "同步已更新这条记录，请重新打开再编辑。")
                return
            self._existing_task = current

        if self._floating:
            priority = self._selected_priority()
            if isinstance(self._existing_task, FloatingTask):
                self._existing_task.name = name
                self._existing_task.priority = priority
                self._existing_task.updated_at = datetime.now()
            else:
                task = FloatingTask.create(name, priority)
                self._store.add_floating_task(task)
            self._store.save()
        else:
            rule = self._build_recurrence_rule()
            if rule is None:
                return
            start_time = end_time = None
            if not self._all_day_check.isChecked():
                start_time = self._start_time_edit.time().toPyTime()
                if self._has_end_time_check.isChecked():
                    end_time = self._end_time_edit.time().toPyTime()
                    if end_time <= start_time:
                        QMessageBox.warning(self, "时间错误", "结束时间必须晚于同一天的开始时间。")
                        return

            location = self._location_edit.text()
            notes = self._notes_edit.toPlainText()
            category_id = self._category_combo.currentData()
            calendar = self._store.calendar
            if isinstance(self._existing_task, DatedTask):
                task = self._existing_task
                values = {
                    "name": name if self._name_edit.text() != task.name else task.name,
                    "recurrence": rule,
                    "start_time": start_time,
                    "end_time": end_time,
                    "location": location.strip() if location != self._initial_location else task.location,
                    "notes": notes.strip() if notes != self._initial_notes else task.notes,
                }
                if any(getattr(task, field) != value for field, value in values.items()):
                    for field, value in values.items():
                        setattr(task, field, value)
                    task.updated_at = datetime.now()
                    self._store.save()
                if category_id != self._initial_category and calendar.assign(task, category_id):
                    self._store.save_calendar()
            else:
                task = DatedTask.create(
                    name, calendar.compatible_priority(category_id), rule,
                    start_time=start_time, end_time=end_time, location=location.strip(), notes=notes.strip(),
                )
                if calendar.assign(task, category_id):
                    self._store.save_calendar()
                self._store.add_dated_task(task)
                self._store.save()
        self.accept()

    def _on_delete(self) -> None:
        if self._existing_task is None:
            return
        confirm = QMessageBox.question(
            self,
            "确认删除",
            "确定要删除这条任务吗？此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self._store.soft_delete(self._existing_task.id)
            self._store.save()
            self.accept()
