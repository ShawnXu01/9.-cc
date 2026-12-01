"""Calendar categories and per-day ordering, stored separately from task content."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Iterable

from deskcal.core.models import DatedTask, Priority


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    color: str
    enabled: bool = True


PRESET_CATEGORIES = (
    Category("red", "Exams", "#e53935"),
    Category("orange", "School", "#fb8c00"),
    Category("green", "Trip", "#43a047"),
    Category("white", "General", "#ffffff"),
    Category("blue", "Research", "#599bf7", False),
    Category("purple", "Projects", "#a78bfa", False),
    Category("teal", "Personal", "#35c9b3", False),
    Category("pink", "Social", "#ee83ae", False),
    Category("yellow", "Errands", "#e8c467", False),
)

DEFAULT_CATEGORY = "white"
_PRESETS = {category.id: category for category in PRESET_CATEGORIES}
_LEGACY_CATEGORIES = {priority: priority.name.lower() for priority in Priority}
_LEGACY_PRIORITIES = {category: priority for priority, category in _LEGACY_CATEGORIES.items()}
_FIELDS = ("categories", "assignments", "day_orders")


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def merge_calendar_metadata(local: dict, remote: dict) -> dict:
    """Merge independently by category, task ID, or date. Empty day orders are resets."""
    result = {}
    for field in _FIELDS:
        records = dict(local.get(field, {}))
        for key, incoming in remote.get(field, {}).items():
            current = records.get(key)
            if current is None or incoming["updated_at"] > current["updated_at"]:
                records[key] = incoming
        if records:
            result[field] = records
    return result


class CalendarMetadata:
    def __init__(self, payload: dict | None = None):
        self._payload = payload or {}

    def to_dict(self) -> dict:
        return self._payload

    def _records(self, field: str) -> dict:
        return self._payload.get(field, {})

    def _update(self, field: str, key: str, **values) -> bool:
        current = self._records(field).get(key)
        if current is not None and all(current.get(name) == value for name, value in values.items()):
            return False
        # Copy on write so snapshots can be passed safely to the sync worker.
        records = {**self._records(field), key: {**values, "updated_at": _stamp()}}
        self._payload = {**self._payload, field: records}
        return True

    def category(self, category_id: str) -> Category:
        preset = _PRESETS[category_id]
        record = self._records("categories").get(category_id)
        if record is None:
            return preset
        return Category(preset.id, record["name"], preset.color, record["enabled"])

    def categories(self) -> list[Category]:
        return [self.category(preset.id) for preset in PRESET_CATEGORIES]

    def set_category(self, category_id: str, name: str, enabled: bool) -> bool:
        current = self.category(category_id)
        name = name.strip()
        if not name:
            raise ValueError("类别名称不能为空")
        if (name, enabled) == (current.name, current.enabled):
            return False
        return self._update("categories", category_id, name=name, enabled=enabled)

    def category_for(self, task: DatedTask) -> Category:
        assignment = self._records("assignments").get(task.id, {})
        category_id = assignment.get("category_id")
        if category_id not in _PRESETS:
            category_id = _LEGACY_CATEGORIES[task.priority]
        return self.category(category_id)

    def assign(self, task: DatedTask, category_id: str) -> bool:
        if self.category_for(task).id == category_id:
            return False
        self.category(category_id)
        return self._update("assignments", task.id, category_id=category_id)

    @staticmethod
    def compatible_priority(category_id: str) -> Priority:
        return _LEGACY_PRIORITIES.get(category_id, Priority.WHITE)

    def order_for(self, day: date) -> list[str]:
        return self._records("day_orders").get(day.isoformat(), {}).get("task_ids", [])

    def set_order(self, day: date, task_ids: list[str]) -> bool:
        ordered = list(dict.fromkeys(task_ids))
        if ordered == self.order_for(day):
            return False
        return self._update("day_orders", day.isoformat(), task_ids=ordered)

    def tasks_for_day(self, day: date, tasks: Iterable[DatedTask]) -> list[DatedTask]:
        ranks = {task_id: index for index, task_id in enumerate(self.order_for(day))}
        by_category = {category.id: index for index, category in enumerate(PRESET_CATEGORIES)}

        def sort_key(task: DatedTask) -> tuple[int, int, str, str]:
            return (
                ranks.get(task.id, len(ranks)), by_category[self.category_for(task).id],
                task.created_at.isoformat(), task.id,
            )

        return sorted((task for task in tasks if task.recurrence.occurs_on(day)), key=sort_key)
