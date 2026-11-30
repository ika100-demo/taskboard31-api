# Design — 002 Keep tasks in Postgres

## Decisions

- **Storage swap behind the existing `TaskStore` seam.** Endpoints keep calling `add()` and `list()` (spec 001 design); `TaskStore` now takes a DSN and talks to Postgres. The in-memory store is removed, with no fallback: a silent in-memory fallback would answer `200 []` during an outage, which AC-002.3 forbids.
- **Driver: psycopg 3 (`psycopg[binary]`), plain SQL, no ORM.** Two statements and one table do not justify SQLAlchemy. The decision outlives this feature, so it needs an ADR (see the report: this agent could not run `cplat adr add`).
- **One short-lived connection per call, no pool.** Each `add`/`list`/`ping` opens a connection with `connect_timeout` and a server-side `statement_timeout`, then closes it. Recovery after an outage is immediate and deterministic (AC-002.5): the next request simply connects. A pool (psycopg_pool) reconnects with exponential backoff, which delays recovery and makes it nondeterministic in tests. In-cluster connects take milliseconds, which is fine at this load. Add a pool in a later spec if latency requires one.
- **Connection string:** `DATABASE_URL` (set by the system's `uses: [postgres]`). A SQLAlchemy-style scheme `postgresql+<driver>://` is normalized to `postgresql://`. When `DATABASE_URL` is unset or empty, the DSN is `""`, so libpq falls back to the `PG*` variables, which the system also sets. With neither set, every call fails, so `/ready` answers `503` and the task endpoints answer `503`. The service still starts and `/health` answers `200`.
- **Timeouts (system "Timeouts"):** task calls use `connect_timeout=5` and `options="-c statement_timeout=5000"`. `/ready` uses `connect_timeout=2` and `statement_timeout=2000`, so a readiness check never takes longer than about 2 s, which stays below the probe timeout.
- **Error mapping:** in the store, any `psycopg.OperationalError` raises the domain exception `StorageUnavailable`. This covers connection refused, DNS failure, connect timeout, `QueryCanceled` (statement timeout) and admin shutdown. The router turns `StorageUnavailable` into `HTTPException(503, "Database unavailable")`, which gives the body `{"detail": "Database unavailable"}` (AC-002.3, AC-002.4). Other database errors stay `500`, because they are bugs, not outages. The log event is `storage_unavailable` with `error=<exception class name>`. The DSN and the title are never logged.
- **Schema is created by the service, without a migration tool** (AC-002.2). `ensure_schema()` runs `CREATE TABLE IF NOT EXISTS` inside a transaction that first takes `pg_advisory_xact_lock(3102002)`, so replicas that start at the same moment do not race on the catalog. It runs:
  - best-effort in the app's lifespan startup, logging `schema_not_ready` and continuing when the database is down;
  - lazily, once per `TaskStore`, before the first successful `add`/`list`/`ping`, guarded by a `threading.Lock` and a flag.

  So a service that started during an outage creates the table as soon as the database comes back, without a restart. A migration tool (alembic) waits until a schema change needs one.
- **Order:** rows are ordered by a stored identity column `seq`, never by `id` (spec note), so creation order survives restarts (AC-002.1).
- **Ids stay app-generated `uuid.uuid4().hex`.** The spec 001 contract is unchanged.
- **`due_date` is stored as `DATE` and returned as `date.isoformat()`.** Validation (spec 001) already restricts it to `YYYY-MM-DD` calendar dates, so the round trip returns exactly the string that was sent.
- **Titles Postgres cannot store are rejected with `422` at `title`.** These are titles containing U+0000 (Postgres `text` cannot hold NUL) or a lone UTF-16 surrogate (it cannot be encoded as UTF-8; even the in-memory service failed on it with a `500` when serializing the response). Without this rule, such a title would surface as a `500`. It narrows "stored exactly as sent" only for strings that cannot be stored at all. No contract boundary value or website input produces them.
- **Tests use a real Postgres** started per test session by `pytest-postgresql` (`postgresql_proc`, a throwaway cluster in a temp dir), with the `pg_ctl` binary from the devbox package `postgresql`. This needs no Docker, so it works the same on laptops, GitHub-hosted runners and self-hosted runners (which ship devbox). A fake database would not test the timeouts, the reconnection or the schema bootstrap that the criteria are about.
- No gitops change. The system plan's gitops part already wires `DATABASE_URL`/`PG*` (spec "Provided by the system"). Port and probe paths are unchanged, and `/ready` keeps its path but now reflects the database.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard31_api/tasks/db.py` | `database_dsn()`, `connect()`, `StorageUnavailable`, schema SQL | new |
| `src/taskboard31_api/tasks/store.py` | `TaskStore(dsn)`: Postgres-backed `add`, `list`, `ping`, `ensure_schema` | changed (replaces in-memory) |
| `src/taskboard31_api/tasks/router.py` | maps `StorageUnavailable` to `503` | changed |
| `src/taskboard31_api/tasks/models.py` | title also rejects NUL and lone surrogates | changed |
| `src/taskboard31_api/tasks/__init__.py` | also re-exports `StorageUnavailable`, `build_task_store` | changed |
| `src/taskboard31_api/main.py` | builds the store from env, lifespan schema bootstrap, `/ready` pings the database | changed |
| `tests/conftest.py` | session Postgres, per-test wiring and an outage switch (see "Test seam") | changed |

Signatures:

```python
# tasks/db.py
class StorageUnavailable(Exception): ...          # database unreachable or timed out

TASK_TIMEOUT_S = 5
READY_TIMEOUT_S = 2

def database_dsn(env: Mapping[str, str] = os.environ) -> str: ...
    # DATABASE_URL stripped; "postgresql+psycopg://..." -> "postgresql://..."; unset/empty -> ""

def connect(dsn: str, *, timeout_s: int) -> psycopg.Connection[tuple[Any, ...]]: ...
    # psycopg.connect(dsn, connect_timeout=timeout_s,
    #                 options=f"-c statement_timeout={timeout_s * 1000}")
    # psycopg.OperationalError -> StorageUnavailable (raise ... from exc)

# tasks/store.py
class TaskStore:
    def __init__(self, dsn: str) -> None: ...      # never connects in __init__
    def ensure_schema(self) -> None: ...           # idempotent; raises StorageUnavailable
    def add(self, data: TaskCreate) -> Task: ...   # INSERT ... RETURNING; raises StorageUnavailable
    def list(self) -> list[Task]: ...              # ORDER BY seq; raises StorageUnavailable
    def ping(self) -> None: ...                    # READY_TIMEOUT_S, SELECT 1 (+ lazy schema); raises StorageUnavailable

def build_task_store() -> TaskStore: ...           # TaskStore(database_dsn())

# main.py
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]: ...  # best-effort store.ensure_schema()
app.state.task_store = build_task_store()          # at import, as in 001
```

`OperationalError` raised during statement execution (not only at connect) is mapped too. The store wraps each whole `with connect(...)` block.

## Contract

The task contract of spec 001 (`docs/specs/001-create-and-list-tasks-in-memory/design.md`) stays as it is, with these additions:

### `GET /tasks`

- `200` JSON array of `{"id", "title", "due_date"}`, oldest first by stored creation sequence, including tasks created before a restart or before a new version started (AC-002.1). Empty table, or a database without the table: `[]` (AC-002.2).
- `503` `{"detail": "Database unavailable"}`, `Content-Type: application/json`, when the database cannot be reached within 5 s to connect or 5 s per statement. Never `200 []` during an outage (AC-002.3).

### `POST /tasks`

- `201` and `422`: as in spec 001.
- `422` also when `title` contains U+0000 or a lone surrogate: `loc` `["body", "title"]`, `type` `value_error`.
- `503` `{"detail": "Database unavailable"}` when the database is unreachable. Nothing is stored (AC-002.4). Validation runs first, so an invalid body answers `422` even during an outage.

### Health

- `/health`: `200` `{"status": "ok"}` always, and it never touches the database (AC-002.5).
- `/ready`: `200` `{"status": "ready"}` when a connection plus `SELECT 1` succeeds within 2 s. Otherwise `503` `{"detail": "Database unavailable"}`. Each request checks again, so `/ready` turns `200` as soon as the database is back (AC-002.2, AC-002.5).

### Configuration

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | unset, so libpq uses `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` | Postgres connection URI (`postgresql://` or `postgres://`; a `+driver` suffix is dropped) |

## Data

```sql
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- creation order (AC-002.1)
    id         TEXT        NOT NULL UNIQUE,                      -- uuid4().hex
    title      TEXT        NOT NULL,                             -- as sent, never trimmed
    due_date   DATE        NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

- Insert: `INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)`, committed before the `201` is returned.
- List: `SELECT id, title, due_date FROM tasks ORDER BY seq`.
- All SQL is constant text with bound parameters, never string-formatted.

## Test seam (for acceptance tests)

Tests run in process with `TestClient(app)` (without `with`, so the lifespan does not run; the lazy `ensure_schema` covers that). `tests/conftest.py` (plan t1/t2) provides:

| Fixture | Scope | What it gives |
|---|---|---|
| `pg_proc` | session | the `pytest-postgresql` executor of a throwaway cluster |
| `pg_dsn` | session | `str`, a `postgresql://` URI to the cluster's `postgres` database |
| `task_db` | function, **autouse** | drops table `tasks` (an empty database, as in AC-002.2), sets `app.state.task_store = TaskStore(pg_dsn)`, makes sure the cluster is running again at teardown |
| `pg_outage` | function | an object with `.stop()` (cluster down, so connections are refused) and `.start()` (the same cluster with the same data dir, so data survives); it always restarts at teardown |

- **Restart** (AC-002.1): `app.state.task_store = TaskStore(pg_dsn)`, a fresh object on the same database. That is exactly what a restarted process or a new version holds. Alternatively, use `build_task_store()` with `monkeypatch.setenv("DATABASE_URL", pg_dsn)`.
- **Empty database** (AC-002.2): the autouse fixture already dropped the table. `GET /ready` and then `GET /tasks` must answer `200` and `[]`, and the table must then exist (check with `psycopg.connect(pg_dsn)`).
- **Outage** (AC-002.3–5): call `pg_outage.stop()`, send the requests, call `pg_outage.start()`, then send the same requests on the same `app` and the same store object (no restart).
- Spec 001's `tests/test_tasks.py` must be revised by the testers. Its `fresh` fixture builds `TaskStore()` without a DSN; drop it in favour of the autouse `task_db`. Its AC-001.7 test is replaced by AC-002.1.
- Smoke tests are unchanged. They create only `smoke-<uuid>` tasks, which now persist in dev; that is acceptable under the smoke rules.
