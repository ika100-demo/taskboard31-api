"""Unit tests for the Postgres-backed task store."""

from __future__ import annotations

import psycopg
import pytest

from taskboard31_api.tasks.db import StorageUnavailable
from taskboard31_api.tasks.models import TaskCreate
from taskboard31_api.tasks.store import TaskStore


def test_fresh_database_lists_empty_and_creates_table(pg_dsn: str) -> None:
    assert TaskStore(pg_dsn).list() == []
    with psycopg.connect(pg_dsn) as conn:
        row = conn.execute("SELECT to_regclass('public.tasks')").fetchone()
    assert row is not None
    assert row[0] == "tasks"


def test_add_returns_task_with_id_and_null_due_date(pg_dsn: str) -> None:
    task = TaskStore(pg_dsn).add(TaskCreate(title="a"))
    assert task.id
    assert task.title == "a"
    assert task.due_date is None


def test_title_stored_unchanged(pg_dsn: str) -> None:
    store = TaskStore(pg_dsn)
    store.add(TaskCreate(title="  spaced  ", due_date="2026-12-24"))
    stored = store.list()[0]
    assert stored.title == "  spaced  "
    assert stored.due_date == "2026-12-24"


def test_insertion_order_across_store_objects(pg_dsn: str) -> None:
    first, second = TaskStore(pg_dsn), TaskStore(pg_dsn)
    first.add(TaskCreate(title="one"))
    second.add(TaskCreate(title="two"))
    first.add(TaskCreate(title="three"))
    assert [t.title for t in second.list()] == ["one", "two", "three"]


def test_equal_titles_get_distinct_ids(pg_dsn: str) -> None:
    store = TaskStore(pg_dsn)
    a = store.add(TaskCreate(title="same"))
    b = store.add(TaskCreate(title="same"))
    assert a.id != b.id
    assert len(store.list()) == 2


def test_operations_raise_under_outage_and_recover(pg_dsn: str, pg_outage: object) -> None:
    store = TaskStore(pg_dsn)
    store.add(TaskCreate(title="kept"))
    pg_outage.stop()  # type: ignore[attr-defined]
    with pytest.raises(StorageUnavailable):
        store.add(TaskCreate(title="lost"))
    with pytest.raises(StorageUnavailable):
        store.list()
    with pytest.raises(StorageUnavailable):
        store.ping()
    pg_outage.start()  # type: ignore[attr-defined]
    store.ping()
    assert [t.title for t in store.list()] == ["kept"]
