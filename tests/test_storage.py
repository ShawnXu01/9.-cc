"""Phase 1 自检：验证 deskcal.core.storage 的读写、软删除、墓碑清理逻辑。"""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from deskcal.core.models import DatedTask, FloatingTask, Priority, RecurrenceRule, RecurrenceType
from deskcal.core import storage
from deskcal.core.storage import TaskStore


def test_macos_install_keeps_project_data_and_uses_application_support_elsewhere(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delenv("DESKTODO_DATA_DIR", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")

    project = tmp_path / "DeskToDo"
    source_dir = project / "macos-port"
    source_dir.mkdir(parents=True)
    (source_dir / "environment.macos.yml").touch()
    bundle_executable = "DeskToDo.app/Contents/MacOS/DeskToDo"
    monkeypatch.setattr(sys, "executable", str(project / bundle_executable))
    assert storage.get_data_dir() == project / "data"

    applications = tmp_path / "Applications"
    applications.mkdir()
    monkeypatch.setattr(sys, "executable", str(applications / bundle_executable))
    assert storage.get_data_dir() == tmp_path / "home/Library/Application Support/DeskToDo"
    assert not (applications / "data").exists()


@pytest.fixture
def tmp_store(tmp_path):
    return TaskStore(file_path=tmp_path / "tasks.json")


def _make_dated_task(name="任务", priority=Priority.RED, day=date(2026, 6, 20)):
    rule = RecurrenceRule(type=RecurrenceType.ONCE, date=day)
    return DatedTask.create(name, priority, rule)


def test_save_and_load_round_trip(tmp_store):
    dated = _make_dated_task()
    floating = FloatingTask.create("浮动任务", Priority.GREEN)
    tmp_store.add_dated_task(dated)
    tmp_store.add_floating_task(floating)
    tmp_store.save()

    assert tmp_store.file_path.exists()

    reloaded = TaskStore(file_path=tmp_store.file_path)
    reloaded.load()
    assert dated.id in reloaded.dated_tasks
    assert floating.id in reloaded.floating_tasks
    assert reloaded.dated_tasks[dated.id].name == "任务"
    assert reloaded.floating_tasks[floating.id].priority is Priority.GREEN


def test_load_missing_file_results_in_empty_store(tmp_store):
    tmp_store.load()
    assert tmp_store.dated_tasks == {}
    assert tmp_store.floating_tasks == {}


def test_atomic_write_leaves_no_temp_files(tmp_store):
    tmp_store.add_floating_task(FloatingTask.create("x", Priority.WHITE))
    tmp_store.save()
    leftovers = list(tmp_store.file_path.parent.glob(".tmp_*"))
    assert leftovers == []


def test_soft_delete_excludes_from_active_iteration(tmp_store):
    dated = _make_dated_task()
    floating = FloatingTask.create("浮动", Priority.ORANGE)
    tmp_store.add_dated_task(dated)
    tmp_store.add_floating_task(floating)

    tmp_store.soft_delete(dated.id)

    assert list(tmp_store.iter_active_dated_tasks()) == []
    assert list(tmp_store.iter_active_floating_tasks()) == [floating]


def test_soft_delete_missing_task_raises(tmp_store):
    with pytest.raises(KeyError):
        tmp_store.soft_delete("不存在的id")


def test_purge_old_tombstones_only_removes_expired(tmp_store):
    old_task = _make_dated_task(name="老墓碑")
    old_task.soft_delete()
    old_task.deleted_at = datetime.now() - timedelta(days=100)

    recent_task = _make_dated_task(name="新墓碑")
    recent_task.soft_delete()  # 刚删除，未过期

    tmp_store.add_dated_task(old_task)
    tmp_store.add_dated_task(recent_task)

    purged = tmp_store.purge_old_tombstones(retention_days=90)

    assert purged == 1
    assert old_task.id not in tmp_store.dated_tasks
    assert recent_task.id in tmp_store.dated_tasks


def test_get_task_finds_in_either_collection(tmp_store):
    dated = _make_dated_task()
    floating = FloatingTask.create("浮动", Priority.GREEN)
    tmp_store.add_dated_task(dated)
    tmp_store.add_floating_task(floating)

    assert tmp_store.get_task(dated.id) is dated
    assert tmp_store.get_task(floating.id) is floating
    assert tmp_store.get_task("不存在") is None


def test_window_geometry_saves_new_left_split_fields(tmp_path, monkeypatch):
    state_file = tmp_path / "window_state.json"
    monkeypatch.setattr(storage, "get_window_state_file", lambda: state_file)

    storage.save_window_geometry("monitor", 10, 20, 1100, 700, 420, 0.58, True)

    profile = storage.load_window_geometry("monitor")
    assert profile["left_area_width"] == 420
    assert profile["left_top_ratio"] == 0.58
    assert profile["left_split_manual"] is True
    assert "widget_area_width" not in profile
    assert "sidebar_width" not in profile


def test_calendar_font_scale_is_saved_per_screen_without_changing_layout(tmp_path, monkeypatch):
    state_file = tmp_path / "window_state.json"
    monkeypatch.setattr(storage, "get_window_state_file", lambda: state_file)
    storage.save_window_geometry("monitor", 10, 20, 1100, 700, 420, 0.58, True)

    storage.save_calendar_font_scale("internal-screen", 115)
    storage.save_calendar_font_scale("external-screen", 150)

    assert storage.load_calendar_font_scale("internal-screen") == 115
    assert storage.load_calendar_font_scale("external-screen") == 150
    assert storage.load_calendar_font_scale("unknown-screen") == storage.DEFAULT_CALENDAR_FONT_SCALE
    assert storage.load_window_geometry("monitor")["width"] == 1100


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (20, storage.MIN_CALENDAR_FONT_SCALE),
        (120.6, 121),
        (999, storage.MAX_CALENDAR_FONT_SCALE),
        (True, storage.DEFAULT_CALENDAR_FONT_SCALE),
        ("large", storage.DEFAULT_CALENDAR_FONT_SCALE),
    ],
)
def test_calendar_font_scale_is_normalized(value, expected):
    assert storage.normalize_calendar_font_scale(value) == expected


def test_calendar_interaction_mode_defaults_to_click_and_persists_scroll(tmp_path, monkeypatch):
    appearance_file = tmp_path / "appearance.json"
    monkeypatch.setattr(storage, "get_appearance_file", lambda: appearance_file)

    assert storage.load_calendar_interaction_mode() == storage.CALENDAR_INTERACTION_CLICK

    storage.save_calendar_interaction_mode(storage.CALENDAR_INTERACTION_SCROLL)

    assert storage.load_calendar_interaction_mode() == storage.CALENDAR_INTERACTION_SCROLL
    assert storage.load_appearance()["calendar_interaction_mode"] == storage.CALENDAR_INTERACTION_SCROLL


def test_invalid_calendar_interaction_mode_falls_back_to_click():
    assert storage.normalize_calendar_interaction_mode("unknown") == storage.CALENDAR_INTERACTION_CLICK
    assert storage.normalize_calendar_interaction_mode(None) == storage.CALENDAR_INTERACTION_CLICK


def test_calendar_scroll_sensitivity_is_normalized_and_persisted(tmp_path, monkeypatch):
    appearance_file = tmp_path / "appearance.json"
    monkeypatch.setattr(storage, "get_appearance_file", lambda: appearance_file)

    assert storage.load_calendar_scroll_sensitivity() == storage.DEFAULT_CALENDAR_SCROLL_SENSITIVITY
    assert storage.normalize_calendar_scroll_sensitivity(5) == storage.MIN_CALENDAR_SCROLL_SENSITIVITY
    assert storage.normalize_calendar_scroll_sensitivity(500) == storage.MAX_CALENDAR_SCROLL_SENSITIVITY

    storage.save_calendar_scroll_sensitivity(55)

    assert storage.load_calendar_scroll_sensitivity() == 55
    assert storage.load_appearance()["calendar_scroll_sensitivity"] == 55


def test_main_tour_version_is_independent_and_persisted(tmp_path, monkeypatch):
    appearance_file = tmp_path / "appearance.json"
    monkeypatch.setattr(storage, "get_appearance_file", lambda: appearance_file)

    assert storage.get_main_tour_completed_version() == 0

    storage.mark_main_tour_completed(1)

    assert storage.get_main_tour_completed_version() == 1
    assert storage.load_appearance()["main_tour_completed_version"] == 1


def test_main_tour_rejects_invalid_version():
    with pytest.raises(ValueError):
        storage.mark_main_tour_completed(0)
