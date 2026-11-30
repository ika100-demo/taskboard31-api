"""Unit tests for task request validation."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from taskboard31_api.tasks.models import TaskCreate


def _fields(exc: ValidationError) -> set[Any]:
    return {err["loc"][-1] for err in exc.errors()}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": 5},
        {"title": None},
        {"title": ""},
        {"title": "   "},
        {"title": "\t\n"},
        {"title": "x" * 201},
    ],
)
def test_invalid_title(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as info:
        TaskCreate(**payload)
    assert "title" in _fields(info.value)


@pytest.mark.parametrize(
    "due",
    ["tomorrow", "2026-02-30", "2026-12-24T10:00:00Z", 20261224, 1.5, "2026-1-5"],
)
def test_invalid_due_date(due: Any) -> None:
    with pytest.raises(ValidationError) as info:
        TaskCreate(title="ok", due_date=due)
    assert "due_date" in _fields(info.value)


def test_valid_values_unchanged() -> None:
    data = TaskCreate(title="  padded  ", due_date="2026-12-24")
    assert data.title == "  padded  "
    assert data.due_date == "2026-12-24"


def test_title_max_length_accepted() -> None:
    assert len(TaskCreate(title="x" * 200).title) == 200


@pytest.mark.parametrize("title", ["a\x00b", "a\ud800b", "\udfff"])
def test_title_unstorable_rejected(title: str) -> None:
    with pytest.raises(ValidationError) as info:
        TaskCreate(title=title)
    errors = info.value.errors()
    assert [(e["loc"], e["type"]) for e in errors] == [(("title",), "value_error")]


@pytest.mark.parametrize("title", ["party \U0001f389", "日本語", "日" * 200])
def test_title_non_ascii_accepted(title: str) -> None:
    assert TaskCreate(title=title).title == title


def test_due_date_optional() -> None:
    assert TaskCreate(title="a").due_date is None
    assert TaskCreate(title="a", due_date=None).due_date is None


def test_unknown_fields_ignored() -> None:
    data = TaskCreate.model_validate({"title": "a", "extra": 1})
    assert not hasattr(data, "extra")
