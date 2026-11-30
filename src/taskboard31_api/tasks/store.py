"""Postgres-backed task store."""

from __future__ import annotations

import threading
import uuid
from datetime import date

import psycopg

from .db import (
    READY_TIMEOUT_S,
    SCHEMA_LOCK_SQL,
    SCHEMA_SQL,
    TASK_TIMEOUT_S,
    StorageUnavailable,
    connect,
    database_dsn,
)
from .models import Task, TaskCreate

_INSERT_SQL = "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)"
_LIST_SQL = "SELECT id, title, due_date FROM tasks ORDER BY seq"


class TaskStore:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._schema_ready = False
        self._schema_lock = threading.Lock()

    def _ensure_schema(self, timeout_s: int) -> None:
        if self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            try:
                with connect(self._dsn, timeout_s=timeout_s) as conn:
                    conn.execute(SCHEMA_LOCK_SQL)
                    conn.execute(SCHEMA_SQL)
            except psycopg.OperationalError as exc:
                raise StorageUnavailable(str(exc)) from exc
            self._schema_ready = True

    def ensure_schema(self) -> None:
        """Create the tasks table when missing; raises StorageUnavailable."""
        self._ensure_schema(TASK_TIMEOUT_S)

    def add(self, data: TaskCreate) -> Task:
        self._ensure_schema(TASK_TIMEOUT_S)
        task_id = uuid.uuid4().hex
        try:
            with connect(self._dsn, timeout_s=TASK_TIMEOUT_S) as conn:
                conn.execute(_INSERT_SQL, (task_id, data.title, data.due_date))
        except psycopg.OperationalError as exc:
            raise StorageUnavailable(str(exc)) from exc
        return Task(id=task_id, title=data.title, due_date=data.due_date)

    def list(self) -> list[Task]:
        self._ensure_schema(TASK_TIMEOUT_S)
        try:
            with connect(self._dsn, timeout_s=TASK_TIMEOUT_S) as conn:
                rows = conn.execute(_LIST_SQL).fetchall()
        except psycopg.OperationalError as exc:
            raise StorageUnavailable(str(exc)) from exc
        return [
            Task(
                id=row[0],
                title=row[1],
                due_date=row[2].isoformat() if isinstance(row[2], date) else None,
            )
            for row in rows
        ]

    def ping(self) -> None:
        self._ensure_schema(READY_TIMEOUT_S)
        try:
            with connect(self._dsn, timeout_s=READY_TIMEOUT_S) as conn:
                conn.execute("SELECT 1")
        except psycopg.OperationalError as exc:
            raise StorageUnavailable(str(exc)) from exc


def build_task_store() -> TaskStore:
    return TaskStore(database_dsn())
