"""Shared pytest fixtures."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_postgresql import factories

from taskboard31_api.main import app

_PG_CTL = shutil.which("pg_ctl")

pg_proc = factories.postgresql_proc(
    executable=_PG_CTL,
    port=-1,  # a random free port
    unixsocketdir=tempfile.gettempdir(),  # short path: macOS limits sockets to 104 bytes
)


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)


@pytest.fixture(scope="session")
def pg_dsn(request: pytest.FixtureRequest) -> str:
    """A ``postgresql://`` URI to the ``postgres`` database of the throwaway cluster."""
    if _PG_CTL is None:
        pytest.fail("pg_ctl not found on PATH: add the devbox package postgresql@16")
    proc: Any = request.getfixturevalue("pg_proc")
    return f"postgresql://{proc.user}@{proc.host}:{proc.port}/postgres"


class PgOutage:
    """Stops and restarts the throwaway cluster (same port, same data directory)."""

    def __init__(self, proc: Any) -> None:
        self._proc = proc
        self.stopped = False

    def stop(self) -> None:
        self._proc.stop()
        self.stopped = True

    def start(self) -> None:
        self._proc.start()
        self.stopped = False


@pytest.fixture()
def pg_outage(pg_dsn: str, request: pytest.FixtureRequest) -> Iterator[PgOutage]:
    """Take the database down inside a test; it is always back up afterwards."""
    outage = PgOutage(request.getfixturevalue("pg_proc"))
    try:
        yield outage
    finally:
        if outage.stopped:
            outage.start()
