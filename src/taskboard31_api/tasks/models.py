"""Request and response models for tasks."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from pydantic import BaseModel, Field, StrictStr, field_validator

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TaskCreate(BaseModel):
    title: StrictStr = Field(min_length=1, max_length=200)
    due_date: str | None = None

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("title must contain a non-whitespace character")
        return value

    @field_validator("title", mode="before")
    @classmethod
    def _title_storable(cls, value: Any) -> Any:
        # Runs before the core string check, which would report a lone
        # surrogate as string_unicode instead of value_error.
        if not isinstance(value, str):
            return value
        if "\x00" in value:
            raise ValueError("title must not contain a NUL character")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("title must be valid Unicode text") from exc
        return value

    @field_validator("due_date", mode="before")
    @classmethod
    def _due_date_valid(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("due_date must be a string in YYYY-MM-DD format")
        if not _DATE_RE.match(value):
            raise ValueError("due_date must match YYYY-MM-DD")
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("due_date is not a valid calendar date") from exc
        return value


class Task(BaseModel):
    id: str
    title: str
    due_date: str | None
