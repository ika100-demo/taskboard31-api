"""Postgres connection layer for the task store."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

import psycopg

TASK_TIMEOUT_S = 5
READY_TIMEOUT_S = 2

# Serializes concurrent schema creation across replicas (pg_advisory_xact_lock).
SCHEMA_LOCK_SQL = "SELECT pg_advisory_xact_lock(3102002)"
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         TEXT        NOT NULL UNIQUE,
    title      TEXT        NOT NULL,
    due_date   DATE        NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class StorageUnavailable(Exception):  # noqa: N818
    """The database cannot be reached or did not answer in time."""


def database_dsn(env: Mapping[str, str] = os.environ) -> str:
    """The connection string from DATABASE_URL; "" lets libpq use the PG* variables."""
    dsn = env.get("DATABASE_URL", "").strip()
    if not dsn:
        return ""
    scheme, sep, rest = dsn.partition("://")
    if sep and scheme.startswith("postgresql+"):
        return f"postgresql://{rest}"
    return dsn


def connect(dsn: str, *, timeout_s: int) -> psycopg.Connection[tuple[Any, ...]]:
    """Open a connection with connect and statement timeouts of ``timeout_s`` seconds."""
    try:
        return psycopg.connect(
            dsn,
            connect_timeout=timeout_s,
            options=f"-c statement_timeout={timeout_s * 1000}",
        )
    except psycopg.OperationalError as exc:
        raise StorageUnavailable(str(exc)) from exc
