"""Phase 6 自检：验证 merge_payloads 的时间戳覆盖合并逻辑，不依赖网络/PyQt6。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from deskcal.core.sync import merge_payloads


def _task(task_id, updated_at, name="t"):
    return {
        "id": task_id,
        "name": name,
        "updated_at": updated_at,
        "priority": 1,
        "recurrence": {"type": "once", "date": "2026-06-20", "start": None, "end": None, "weekdays": None, "dates": None},
        "created_at": "2026-06-01T00:00:00",
        "completed_dates": [],
        "deleted_at": None,
        "source": "local",
    }


def test_local_only_task_is_kept():
    local = {"dated_tasks": [_task("a", "2026-06-18T10:00:00")], "floating_tasks": []}
    remote = {"dated_tasks": [], "floating_tasks": []}
    merged = merge_payloads(local, remote)
    assert [t["id"] for t in merged["dated_tasks"]] == ["a"]


def test_remote_only_task_is_added():
    local = {"dated_tasks": [], "floating_tasks": []}
    remote = {"dated_tasks": [_task("b", "2026-06-18T10:00:00")], "floating_tasks": []}
    merged = merge_payloads(local, remote)
    assert [t["id"] for t in merged["dated_tasks"]] == ["b"]


def test_newer_remote_overwrites_older_local():
    local = {"dated_tasks": [_task("a", "2026-06-18T08:00:00", name="旧版本")], "floating_tasks": []}
    remote = {"dated_tasks": [_task("a", "2026-06-18T12:00:00", name="新版本")], "floating_tasks": []}
    merged = merge_payloads(local, remote)
    assert merged["dated_tasks"][0]["name"] == "新版本"


def test_older_remote_does_not_overwrite_newer_local():
    local = {"dated_tasks": [_task("a", "2026-06-18T12:00:00", name="本地新")], "floating_tasks": []}
    remote = {"dated_tasks": [_task("a", "2026-06-18T08:00:00", name="远端旧")], "floating_tasks": []}
    merged = merge_payloads(local, remote)
    assert merged["dated_tasks"][0]["name"] == "本地新"


def test_deletion_with_newer_timestamp_wins_over_edit():
    edited = _task("a", "2026-06-18T08:00:00", name="被编辑")
    deleted = _task("a", "2026-06-18T12:00:00", name="被编辑")
    deleted["deleted_at"] = "2026-06-18T12:00:00"

    local = {"dated_tasks": [deleted], "floating_tasks": []}
    remote = {"dated_tasks": [edited], "floating_tasks": []}
    merged = merge_payloads(local, remote)
    assert merged["dated_tasks"][0]["deleted_at"] is not None


def test_floating_tasks_merged_independently_of_dated_tasks():
    local = {"dated_tasks": [], "floating_tasks": [_task("f1", "2026-06-18T10:00:00")]}
    remote = {"dated_tasks": [_task("d1", "2026-06-18T10:00:00")], "floating_tasks": []}
    merged = merge_payloads(local, remote)
    assert [t["id"] for t in merged["floating_tasks"]] == ["f1"]
    assert [t["id"] for t in merged["dated_tasks"]] == ["d1"]


def test_old_client_update_preserves_details_and_new_client_can_clear_them():
    details = dict(start_time="08:30", end_time="11:00", location="教室", notes="带证件")
    local = {**_task("a", "2026-06-18T08:00:00"), **details}
    remote = _task("a", "2026-06-18T12:00:00", name="新标题")
    merged, = merge_payloads({"dated_tasks": [local]}, {"dated_tasks": [remote]})["dated_tasks"]
    assert merged == {**remote, **details}

    cleared = {**remote, "start_time": None, "end_time": None, "location": "", "notes": ""}
    merged, = merge_payloads({"dated_tasks": [local]}, {"dated_tasks": [cleared]})["dated_tasks"]
    assert merged == cleared


def test_calendar_changes_merge_by_day_and_reset_persists():
    old = "2026-12-01T10:00:00.000000+00:00"
    new = "2026-12-01T11:00:00.000000+00:00"
    local = {
        "day_orders": {"2026-12-03": {"task_ids": ["b", "a"], "updated_at": old}},
        "categories": {"red": {"name": "Exams", "enabled": False, "updated_at": new}},
    }
    remote = {
        "day_orders": {
            "2026-12-03": {"task_ids": [], "updated_at": new},
            "2026-12-04": {"task_ids": ["a", "b"], "updated_at": old},
        },
        "assignments": {"a": {"category_id": "blue", "updated_at": old}},
    }
    merged = merge_payloads({"calendar_metadata": local}, {"calendar_metadata": remote})["calendar_metadata"]
    assert merged == {**local, **remote}
    assert merge_payloads({"calendar_metadata": merged}, {})["calendar_metadata"] == merged


def test_gist_metadata_only_update_leaves_existing_task_file_out_of_patch(monkeypatch):
    import json
    from types import SimpleNamespace
    from deskcal.core.sync import gist_provider

    provider = gist_provider.GistSyncProvider("fake-token")
    provider._gist_id = "fake-gist"
    tasks = {"dated_tasks": [_task("a", "2026-06-18T08:00:00")], "floating_tasks": []}
    metadata = {"assignments": {"a": {"category_id": "blue", "updated_at": "2026-06-18T08:00:00+00:00"}}}
    patches = []
    monkeypatch.setattr(
        gist_provider.requests, "patch",
        lambda *args, **kwargs: patches.append(kwargs["json"]) or SimpleNamespace(raise_for_status=lambda: None),
    )
    provider.push_changes({**tasks, "calendar_metadata": metadata}, tasks)
    assert list(patches[0]["files"]) == [gist_provider.CALENDAR_FILENAME]
    assert json.loads(patches[0]["files"][gist_provider.CALENDAR_FILENAME]["content"]) == metadata
    files = {
        gist_provider.GIST_FILENAME: {"content": json.dumps(tasks)},
        **patches[0]["files"],
    }
    monkeypatch.setattr(
        gist_provider.requests, "get",
        lambda *args, **kwargs: SimpleNamespace(json=lambda: {"files": files}, raise_for_status=lambda: None),
    )
    assert provider.pull() == {**tasks, "calendar_metadata": metadata}
