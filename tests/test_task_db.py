"""Unit tests for the Postgres connection layer."""

from __future__ import annotations

import time

import psycopg
import pytest

from taskboard31_api.tasks.db import StorageUnavailable, connect, database_dsn


def test_dsn_normalizes_driver_suffix() -> None:
    env = {"DATABASE_URL": " postgresql+psycopg://u:p@h:5432/d "}
    assert database_dsn(env) == "postgresql://u:p@h:5432/d"


def test_dsn_keeps_plain_url() -> None:
    assert database_dsn({"DATABASE_URL": "postgresql://h/d"}) == "postgresql://h/d"


@pytest.mark.parametrize("env", [{}, {"DATABASE_URL": ""}, {"DATABASE_URL": "   "}])
def test_dsn_empty_when_unset_or_blank(env: dict[str, str]) -> None:
    assert database_dsn(env) == ""


def test_connect_runs_query(pg_dsn: str) -> None:
    with connect(pg_dsn, timeout_s=2) as conn:
        assert conn.execute("SELECT 1").fetchone() == (1,)


def test_connect_during_outage_raises_storage_unavailable(pg_dsn: str, pg_outage) -> None:  # type: ignore[no-untyped-def]
    pg_outage.stop()
    start = time.monotonic()
    with pytest.raises(StorageUnavailable):
        connect(pg_dsn, timeout_s=2)
    assert time.monotonic() - start < 3
    pg_outage.start()
    with connect(pg_dsn, timeout_s=2) as conn:
        assert conn.execute("SELECT 1").fetchone() == (1,)


def test_statement_timeout_is_applied(pg_dsn: str) -> None:
    # connect() sets statement_timeout; the cancelled statement is an OperationalError
    # that the store (t2) maps to StorageUnavailable.
    with connect(pg_dsn, timeout_s=1) as conn:
        start = time.monotonic()
        with pytest.raises(psycopg.errors.QueryCanceled):
            conn.execute("SELECT pg_sleep(3)")
        assert time.monotonic() - start < 2.5
