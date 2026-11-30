"""Unit tests for the in-memory task store."""

from __future__ import annotations

from taskboard31_api.tasks.models import TaskCreate
from taskboard31_api.tasks.store import TaskStore


def test_fresh_store_is_empty() -> None:
    assert TaskStore().list() == []


def test_add_returns_task_with_id_and_null_due_date() -> None:
    task = TaskStore().add(TaskCreate(title="a"))
    assert task.id
    assert task.title == "a"
    assert task.due_date is None
    assert task.model_dump()["due_date"] is None


def test_title_stored_unchanged() -> None:
    store = TaskStore()
    store.add(TaskCreate(title="  spaced  ", due_date="2026-12-24"))
    stored = store.list()[0]
    assert stored.title == "  spaced  "
    assert stored.due_date == "2026-12-24"


def test_insertion_order() -> None:
    store = TaskStore()
    for title in ("one", "two", "three"):
        store.add(TaskCreate(title=title))
    assert [t.title for t in store.list()] == ["one", "two", "three"]


def test_equal_titles_get_distinct_ids() -> None:
    store = TaskStore()
    a = store.add(TaskCreate(title="same"))
    b = store.add(TaskCreate(title="same"))
    assert a.id != b.id
    assert len(store.list()) == 2


def test_list_returns_copy() -> None:
    store = TaskStore()
    store.add(TaskCreate(title="a"))
    store.list().clear()
    assert len(store.list()) == 1
