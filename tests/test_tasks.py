"""Acceptance tests for spec 001: create and list tasks in memory."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

# Every test starts with an empty database: the autouse ``task_db`` fixture
# (spec 002, tests/conftest.py) drops the tasks table. ``fresh`` is the shared
# ``client`` fixture under the name spec 001 used.


@pytest.fixture()
def fresh(client: TestClient, request: pytest.FixtureRequest) -> TestClient:
    """The client of a service that holds no tasks (isolated by ``task_db``)."""
    if "task_db" not in request.fixturenames:
        # Until the Postgres seam exists (plan t1/t2) the old in-memory store
        # needs an explicit reset; with ``task_db`` this branch never runs.
        from taskboard31_api.main import app
        from taskboard31_api.tasks.store import TaskStore

        app.state.task_store = TaskStore()  # type: ignore[call-arg]
    return client


def _error_fields(response) -> list[str]:  # type: ignore[no-untyped-def]
    return [e["loc"][-1] for e in response.json()["detail"]]


def test_create_task_with_due_date(fresh: TestClient) -> None:  # AC-001.1
    r = fresh.post("/tasks", json={"title": "Buy milk", "due_date": "2026-12-24"})
    assert r.status_code == 201
    body = r.json()
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2026-12-24"


@pytest.mark.parametrize(
    "payload",
    [{"title": "Call Anna"}, {"title": "Call Anna", "due_date": None}],
)
def test_create_task_without_due_date(fresh: TestClient, payload: dict) -> None:  # AC-001.2
    r = fresh.post("/tasks", json=payload)
    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "Call Anna"
    assert "due_date" in body and body["due_date"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"due_date": "2026-12-24"},
        {"title": 5},
        {"title": None},
        {"title": ["a"]},
        {"title": ""},
        {"title": "   "},
        {"title": "\t\n "},
        {"title": "x" * 201},
    ],
)
def test_invalid_title_rejected(fresh: TestClient, payload: dict) -> None:  # AC-001.3
    r = fresh.post("/tasks", json=payload)
    assert r.status_code == 422
    assert "title" in _error_fields(r)
    listing = fresh.get("/tasks")
    assert listing.status_code == 200
    assert listing.json() == []


def test_title_of_200_chars_accepted(fresh: TestClient) -> None:  # AC-001.3
    r = fresh.post("/tasks", json={"title": "x" * 200})
    assert r.status_code == 201


@pytest.mark.parametrize("due", ["tomorrow", "2026-02-30", "2026-12-24T10:00:00Z"])
def test_invalid_due_date_rejected(fresh: TestClient, due: str) -> None:  # AC-001.4
    r = fresh.post("/tasks", json={"title": "Pay rent", "due_date": due})
    assert r.status_code == 422
    assert "due_date" in _error_fields(r)
    assert fresh.get("/tasks").json() == []


def test_list_returns_creation_order(fresh: TestClient) -> None:  # AC-001.5
    created = []
    for title, due in [("A", "2026-01-01"), ("B", None), ("C", "2027-05-06")]:
        r = fresh.post("/tasks", json={"title": title, "due_date": due})
        assert r.status_code == 201
        created.append(r.json())
    r = fresh.get("/tasks")
    assert r.status_code == 200
    listed = r.json()
    assert [t["title"] for t in listed] == ["A", "B", "C"]
    assert listed == created


def test_list_empty_when_nothing_created(fresh: TestClient) -> None:  # AC-001.6
    r = fresh.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []


# AC-001.7 (restart loses tasks) is replaced by the restart test, see
# tests/test_tasks_postgres.py.


def test_same_title_tasks_have_distinct_ids(fresh: TestClient) -> None:  # AC-001.8
    a = fresh.post("/tasks", json={"title": "Water plants"})
    b = fresh.post("/tasks", json={"title": "Water plants"})
    assert a.status_code == b.status_code == 201
    listed = fresh.get("/tasks").json()
    assert [t["title"] for t in listed] == ["Water plants", "Water plants"]
    assert listed[0]["id"] != listed[1]["id"]
