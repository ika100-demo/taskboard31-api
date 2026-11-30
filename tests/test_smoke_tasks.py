"""Smoke tests for spec 001 (AC-001.1, AC-001.2, AC-001.6): base URL only."""

from __future__ import annotations

import json
import urllib.request
import uuid

import pytest


def _post(base: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        base + "/tasks",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.status, json.load(response)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_with_due_date(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    status, body = _post(smoke_base_url, {"title": title, "due_date": "2026-12-24"})
    assert status == 201
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == title
    assert body["due_date"] == "2026-12-24"


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_without_due_date(smoke_base_url: str) -> None:  # AC-001.2
    title = f"smoke-{uuid.uuid4()}"
    status, body = _post(smoke_base_url, {"title": title})
    assert status == 201
    assert body["title"] == title
    assert body["due_date"] is None


@pytest.mark.smoke
def test_smoke_list_tasks_is_json_array(smoke_base_url: str) -> None:  # AC-001.6
    with urllib.request.urlopen(smoke_base_url + "/tasks", timeout=10) as response:
        assert response.status == 200
        assert isinstance(json.load(response), list)
