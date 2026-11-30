# Design — 001 Create and list tasks in memory

## Decisions

- Tasks live in a `TaskStore` object (a list guarded by a `threading.Lock`) held on `app.state.task_store`, created when `main` is imported. Endpoints reach it through a FastAPI dependency `get_task_store(request)`. One object per process gives AC-001.7 (restart empties it) and A8 (each replica its own tasks); the lock is needed because FastAPI runs sync endpoints in a thread pool.
- The store is the swap point for durable storage later: endpoints only call `add()` and `list()`; no ADR now, because in-memory storage is explicitly temporary (spec non-goal) and the persistence choice belongs to the later spec.
- Validation errors use FastAPI's built-in `422` body (`{"detail": [{"loc": [...], "msg": ..., "type": ...}]}`) instead of a new problem+json format: it already names the field in `loc` (A4, AC-001.3, AC-001.4) and extends the existing app's pattern.
- `title` is a `StrictStr` (no coercion of numbers or booleans), `max_length=200`, plus a validator rejecting strings with no non-whitespace character; it is stored unchanged, never trimmed (A3).
- `due_date` is validated as a string, not as pydantic `date`: pydantic's lax `date` accepts Unix timestamps and `...T00:00:00Z` date-times, which A2/AC-001.4 forbid. Rule: `null`/absent → `None`; otherwise must be a string matching `^\d{4}-\d{2}-\d{2}$` **and** parse with `datetime.date.fromisoformat` (rejects `2026-02-30`). Stored and returned as the same `YYYY-MM-DD` string. Past dates are accepted (A2).
- `id` is `uuid.uuid4().hex` (32 lowercase hex chars), opaque to callers (A5, AC-001.8).
- Unknown body fields are ignored (pydantic default `extra="ignore"`, A7).
- No new dependency, no new environment variable, no gitops change: the port and probes are unchanged.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard31_api/tasks/__init__.py` | re-exports `TaskCreate`, `Task`, `TaskStore`, `router` once present | new |
| `src/taskboard31_api/tasks/models.py` | `TaskCreate` (request, validation) and `Task` (response) pydantic models | new |
| `src/taskboard31_api/tasks/store.py` | `TaskStore`: thread-safe, insertion-ordered in-memory list | new |
| `src/taskboard31_api/tasks/router.py` | `APIRouter` with `POST /tasks`, `GET /tasks`, `get_task_store` dependency | new |
| `src/taskboard31_api/main.py` | sets `app.state.task_store = TaskStore()`, includes the router | changed |

Signatures:

```python
class TaskCreate(BaseModel):          # request body
    title: StrictStr                  # 1..200 chars, >=1 non-whitespace char
    due_date: str | None = None       # YYYY-MM-DD calendar date or null

class Task(BaseModel):                # response item
    id: str
    title: str
    due_date: str | None

class TaskStore:
    def add(self, data: TaskCreate) -> Task: ...   # assigns uuid4().hex id, appends
    def list(self) -> list[Task]: ...              # copy, oldest first

def get_task_store(request: Request) -> TaskStore:  # returns request.app.state.task_store
```

## Contract

No authentication on either endpoint (A10). JSON in and out.

### `POST /tasks`

Request body (JSON object):

| Field | Type | Rule |
|---|---|---|
| `title` | string, required | 1–200 characters, at least one non-whitespace character; stored exactly as sent |
| `due_date` | string or `null`, optional | calendar date `YYYY-MM-DD`; absent and `null` both mean no due date |
| any other field | — | ignored |

Responses:

- `201` `{"id": "<32 hex chars>", "title": "<as sent>", "due_date": "YYYY-MM-DD" | null}` — the body always holds all three keys (AC-001.1, AC-001.2).
- `422` validation error, FastAPI format, `Content-Type: application/json`:
  ```json
  {"detail": [{"loc": ["body", "title"], "msg": "...", "type": "...", "input": ...}]}
  ```
  `loc[-1]` names the offending field: `"title"` for missing / not a string / empty / whitespace-only / over 200 chars (AC-001.3); `"due_date"` for anything not a `YYYY-MM-DD` calendar date, e.g. `"tomorrow"`, `"2026-02-30"`, `"2026-12-24T10:00:00Z"`, a number (AC-001.4). When both fields are invalid, `detail` holds an entry for each. A body that is not a JSON object (malformed JSON, an array) also answers `422` with `loc` starting `["body"]`. No task is stored on any `422`.

### `GET /tasks`

- `200` JSON array of `Task` objects (`{"id", "title", "due_date"}`), oldest first by creation, all tasks, no pagination (AC-001.5, AC-001.6, AC-001.8). Empty store → `[]`. Values equal those returned by the create response.

### Test seam (for acceptance tests)

- In-process tests use `TestClient(app)` from `taskboard31_api.main`. The store is process-wide, so a test that needs an empty service (AC-001.6) or a restart (AC-001.7) replaces it: `app.state.task_store = TaskStore()` (import from `taskboard31_api.tasks.store`). A fresh `TaskStore()` is exactly what a restarted process holds.
- Smoke tests run against a shared instance: they assert only on tasks they created (`smoke-<uuid>` titles) and, for the list, on `200` + JSON array (AC-001.6).

## Data

In memory only: `TaskStore._tasks: list[Task]` plus `_lock: threading.Lock`. No migration, no persistence, no cap on size (A9).
