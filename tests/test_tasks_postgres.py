"""Acceptance tests for spec 002: keep tasks in Postgres.

The Postgres fixtures (``pg_dsn``, ``pg_outage``, autouse ``task_db``) come from
tests/conftest.py (plan t1/t2). They are reached lazily, so a missing seam is a
failing test, not a collection error.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard31_api.main import app

UNAVAILABLE = {"detail": "Database unavailable"}


def _seam(request: pytest.FixtureRequest, name: str) -> Any:
    try:
        return request.getfixturevalue(name)
    except pytest.FixtureLookupError:
        pytest.fail(f"test seam fixture {name!r} is missing (design.md 'Test seam')")


def _restart(dsn: str) -> None:
    """A fresh store on the same database: what a restarted process holds."""
    from taskboard31_api.tasks.store import TaskStore

    app.state.task_store = TaskStore(dsn)


def test_tasks_survive_restart(  # AC-002.1
    client: TestClient, request: pytest.FixtureRequest
) -> None:
    dsn = _seam(request, "pg_dsn")
    created = []
    for i in range(12):
        due = f"2026-01-{i + 1:02d}" if i % 2 == 0 else None
        r = client.post("/tasks", json={"title": f"Task {i:02d}", "due_date": due})
        assert r.status_code == 201
        created.append(r.json())
    _restart(dsn)
    r = client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == created
    assert [t["title"] for t in r.json()] == [f"Task {i:02d}" for i in range(12)]
    # a second restart keeps them as well, and new tasks go after the old ones
    _restart(dsn)
    new = client.post("/tasks", json={"title": "Fourth"}).json()
    assert client.get("/tasks").json() == [*created, new]


def test_empty_database_creates_table_and_is_ready(  # AC-002.2
    client: TestClient, request: pytest.FixtureRequest
) -> None:
    dsn = _seam(request, "pg_dsn")
    import psycopg

    with psycopg.connect(dsn) as conn:
        before = conn.execute("SELECT to_regclass('public.tasks') IS NULL").fetchone()
    assert before is not None and before[0] is True  # empty database
    _restart(dsn)
    assert client.get("/ready").status_code == 200
    r = client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []
    with psycopg.connect(dsn) as conn:
        row = conn.execute("SELECT to_regclass('public.tasks')").fetchone()
    assert row is not None and row[0] is not None


def test_empty_database_tasks_before_ready(  # AC-002.2
    client: TestClient, request: pytest.FixtureRequest
) -> None:
    """The table is also created when the first call is GET /tasks."""
    dsn = _seam(request, "pg_dsn")
    import psycopg

    with psycopg.connect(dsn) as conn:
        before = conn.execute("SELECT to_regclass('public.tasks') IS NULL").fetchone()
    assert before is not None and before[0] is True  # empty database
    _restart(dsn)
    r = client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []
    with psycopg.connect(dsn) as conn:
        after = conn.execute("SELECT to_regclass('public.tasks')").fetchone()
    assert after is not None and after[0] is not None
    assert client.get("/ready").status_code == 200


def test_list_during_outage_is_503(  # AC-002.3
    client: TestClient, request: pytest.FixtureRequest
) -> None:
    outage = _seam(request, "pg_outage")
    assert client.post("/tasks", json={"title": "Stored"}).status_code == 201
    outage.stop()
    r = client.get("/tasks")
    assert r.status_code == 503
    assert r.json() == UNAVAILABLE
    assert r.headers["content-type"].startswith("application/json")
    outage.start()
    assert [t["title"] for t in client.get("/tasks").json()] == ["Stored"]


def test_create_during_outage_is_503_and_not_stored(  # AC-002.4
    client: TestClient, request: pytest.FixtureRequest
) -> None:
    outage = _seam(request, "pg_outage")
    title = f"lost-{uuid.uuid4().hex}"
    outage.stop()
    r = client.post("/tasks", json={"title": title, "due_date": "2026-12-24"})
    assert r.status_code == 503
    assert r.json() == UNAVAILABLE
    outage.start()
    listing = client.get("/tasks")
    assert listing.status_code == 200
    assert title not in [t["title"] for t in listing.json()]


def test_invalid_create_during_outage_is_422(  # AC-002.4
    client: TestClient, request: pytest.FixtureRequest
) -> None:
    outage = _seam(request, "pg_outage")
    outage.stop()
    r = client.post("/tasks", json={"title": ""})
    assert r.status_code == 422
    outage.start()


def test_ready_503_health_200_then_recovers(  # AC-002.5
    client: TestClient, request: pytest.FixtureRequest
) -> None:
    outage = _seam(request, "pg_outage")
    outage.stop()
    ready = client.get("/ready")
    assert ready.status_code == 503
    assert ready.json() == UNAVAILABLE
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    outage.start()
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}
    # same app, same store object: no restart
    created = client.post("/tasks", json={"title": "After outage"})
    assert created.status_code == 201
    listing = client.get("/tasks")
    assert listing.status_code == 200
    assert listing.json() == [created.json()]
