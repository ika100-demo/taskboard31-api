---
spec_id: 002-keep-tasks-in-postgres
shape: service-python
spec_hash: 53e5965f6f97
summary: Postgres-backed TaskStore (psycopg 3, per-call connections, self-created schema), 503 on outage, /ready checks the database
tasks:
  - id: t1
    title: Add the Postgres driver, connection module and a throwaway test database
    files: [pyproject.toml, uv.lock, devbox.json, src/taskboard31_api/tasks/db.py, tests/test_task_db.py, tests/conftest.py, docs/env-vars.md]
    covers: [AC-002.3, AC-002.5]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t3
    title: Reject titles Postgres cannot store (NUL, lone surrogates)
    files: [src/taskboard31_api/tasks/models.py, tests/test_task_models.py]
    covers: [AC-002.1]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Back TaskStore with Postgres and wire it into the app, router and /ready
    files: [src/taskboard31_api/tasks/store.py, src/taskboard31_api/tasks/router.py, src/taskboard31_api/tasks/__init__.py, src/taskboard31_api/main.py, tests/conftest.py, tests/test_task_store.py]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 002 Keep tasks in Postgres

Design, contract and test seam: [design.md](design.md).

## t1 — Add the Postgres driver, connection module and a throwaway test database

**Files:** pyproject.toml, uv.lock, devbox.json, src/taskboard31_api/tasks/db.py, tests/test_task_db.py, tests/conftest.py, docs/env-vars.md
**Covers:** AC-002.3, AC-002.5
**Goal:** the connection layer with its timeouts and its error mapping, plus a real Postgres for every test session, without touching the running app yet.

**Implementation notes:**
- `pyproject.toml`: add the runtime dependency `psycopg[binary]>=3.2` and the dev dependency `pytest-postgresql>=6`. Refresh `uv.lock` through the devbox init hook (`devbox shell` / `devbox run …` runs `uv sync`). Never call `uv add`.
- `devbox.json`: add the package `postgresql@16` to `packages`, to provide `pg_ctl`/`initdb`. Leave the recipes untouched (updates overwrite them).
- `tasks/db.py`: `StorageUnavailable`, `TASK_TIMEOUT_S = 5`, `READY_TIMEOUT_S = 2`, `database_dsn(env)`, `connect(dsn, *, timeout_s)` and the `SCHEMA_SQL`/advisory-lock constant, exactly as in design.md.
- `connect()` maps `psycopg.OperationalError` to `StorageUnavailable` (`raise … from exc`) and sets `connect_timeout` and `options=-c statement_timeout=<ms>`.
- `tests/conftest.py`: keep `client`. Add a session fixture `pg_proc` (`pytest_postgresql.factories.postgresql_proc`, random port, executable from `shutil.which("pg_ctl")`, failing with a clear message when it is missing). Use a short `unixsocketdir` such as `tempfile.gettempdir()`, because macOS limits socket paths to 104 bytes.
- Also in `tests/conftest.py`: a session fixture `pg_dsn` (a URI to the `postgres` database) and a function fixture `pg_outage` with `.stop()`/`.start()` that always restarts at teardown. Check that data survives stop/start. If the executor re-initializes the data dir on start, run `pg_ctl stop`/`start` against its data dir instead.
- `tests/test_task_db.py` (unit): `database_dsn` normalizes `postgresql+psycopg://` and returns `""` when the variable is unset or blank. `connect` to `pg_dsn` runs `SELECT 1`. `connect` with `pg_outage.stop()` raises `StorageUnavailable` within the timeout. A `pg_sleep` longer than the statement timeout raises `StorageUnavailable` (use `timeout_s=1` to keep the test fast).
- `docs/env-vars.md`: add a "Database" section for `DATABASE_URL` and the `PG*` fallback.

**Done when:** `tests/test_task_db.py` passes, all existing tests still pass, and `devbox run quality` is green.

## t3 — Reject titles Postgres cannot store (NUL, lone surrogates)

**Files:** src/taskboard31_api/tasks/models.py, tests/test_task_models.py
**Covers:** AC-002.1
**Goal:** every title that passes validation can be stored and returned unchanged by Postgres, so a create never fails with a `500` after validation.

**Implementation notes:**
- Extend the existing `title` validator. Raise `ValueError` (so `type` is `value_error`, `loc` `["body","title"]`) when the value contains `"\x00"` or cannot be encoded as UTF-8 (`value.encode("utf-8")` raises `UnicodeEncodeError` on a lone surrogate).
- Do not trim, normalize or change any other rule. Lengths still count code points.
- Unit tests: `"a\x00b"` and `"a\ud800b"` are rejected at `title`. Ordinary non-ASCII titles (emoji, CJK, 200 code points) are still accepted.

**Done when:** `tests/test_task_models.py` passes and `devbox run quality` is green.

## t2 — Back TaskStore with Postgres and wire it into the app, router and /ready

**Files:** src/taskboard31_api/tasks/store.py, src/taskboard31_api/tasks/router.py, src/taskboard31_api/tasks/__init__.py, src/taskboard31_api/main.py, tests/conftest.py, tests/test_task_store.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5
**Goal:** the API stores and lists tasks in Postgres, answers `503 {"detail": "Database unavailable"}` during an outage, reports readiness from the database, and recovers without a restart.

**Implementation notes:**
- `store.py`: replace the in-memory list with `TaskStore(dsn)` (`add`, `list`, `ping`, `ensure_schema`) and `build_task_store()`, as in design.md. Use a new connection per call through `db.connect`, with `TASK_TIMEOUT_S` for `add`/`list` and `READY_TIMEOUT_S` for `ping`. Wrap each whole connection block so that `OperationalError` raised mid-statement also becomes `StorageUnavailable`.
- Lazy schema: a `_schema_ready` flag plus a `threading.Lock`. `ensure_schema()` runs `pg_advisory_xact_lock` + `CREATE TABLE IF NOT EXISTS` in one transaction, and `add`/`list`/`ping` call it first until it succeeds once.
- `add`: generate `uuid.uuid4().hex`, insert, commit, and return a `Task` built from the stored values. `list`: `ORDER BY seq`, `due_date.isoformat()` or `None`.
- `router.py`: catch `StorageUnavailable` in both endpoints, log `storage_unavailable` (error class only), and raise `HTTPException(status_code=503, detail="Database unavailable")`. Keep the endpoints sync.
- `main.py`: set `app.state.task_store = build_task_store()` at import. Add a `lifespan` that calls `ensure_schema()` and logs `schema_not_ready` on `StorageUnavailable` instead of failing.
- `main.py`, `/ready`: call `store.ping()`. Return `200 {"status":"ready"}`, or on `StorageUnavailable` return `JSONResponse(503, {"detail": "Database unavailable"})`. `/health` stays untouched and never touches the database.
- `__init__.py`: also re-export `StorageUnavailable` and `build_task_store`, and update the docstring (no longer "in-memory").
- `tests/conftest.py`: add the autouse function fixture `task_db`. It drops `tasks` if it exists, sets `app.state.task_store = TaskStore(pg_dsn)`, and makes sure `pg_proc` is running at teardown. With it, `test_health.py` and `test_contract.py` run against the real database.
- `tests/test_task_store.py`: rewrite it against `pg_dsn`. Cover a fresh database listing `[]` and creating the table, insertion order across two `TaskStore` objects on the same DSN, a title stored unchanged (spaces, unicode), distinct ids for equal titles, and `add`/`list`/`ping` raising `StorageUnavailable` under `pg_outage` and working again after `.start()` on the same object.

**Done when:** the acceptance tests for AC-002.1 to AC-002.5 pass, along with the revised spec 001 acceptance tests, the contract check and all other tests, and `devbox run ci` is green.
