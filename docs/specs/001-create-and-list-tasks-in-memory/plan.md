---
spec_id: 001-create-and-list-tasks-in-memory
shape: service-python
spec_hash: 7efd30a849f9
summary: In-memory task store with POST /tasks and GET /tasks
tasks:
  - id: t1
    title: Add task models and in-memory TaskStore
    files: [src/taskboard31_api/tasks/__init__.py, src/taskboard31_api/tasks/models.py, src/taskboard31_api/tasks/store.py, tests/test_task_models.py, tests/test_task_store.py]
    covers: [AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.7, AC-001.8]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Expose POST /tasks and GET /tasks and wire the store into the app
    files: [src/taskboard31_api/tasks/router.py, src/taskboard31_api/tasks/__init__.py, src/taskboard31_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7, AC-001.8]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 001 Create and list tasks in memory

Design and contract: [design.md](design.md).

## t1 — Add task models and in-memory TaskStore

**Files:** src/taskboard31_api/tasks/__init__.py, src/taskboard31_api/tasks/models.py, src/taskboard31_api/tasks/store.py, tests/test_task_models.py, tests/test_task_store.py
**Covers:** AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.7, AC-001.8
**Goal:** the validated request model, the response model and a thread-safe, insertion-ordered in-memory store, unit-tested without HTTP.

**Implementation notes:**
- `models.py`: `TaskCreate` with `title: StrictStr` (`min_length=1`, `max_length=200`) and a `field_validator` rejecting strings without a non-whitespace character; never trim.
- `due_date: str | None = None` with a `field_validator(mode="before")`: `None` passes; non-strings fail; strings must match `^\d{4}-\d{2}-\d{2}$` and `date.fromisoformat` must succeed; return the string unchanged. Do not use pydantic's `date` type (accepts timestamps and zero-time date-times).
- `Task`: `id: str`, `title: str`, `due_date: str | None` (always serialized, `null` when unset).
- Keep pydantic's default `extra="ignore"` (A7).
- `store.py`: `TaskStore` with `_tasks: list[Task]`, `_lock: threading.Lock`; `add(data) -> Task` assigns `uuid.uuid4().hex`; `list() -> list[Task]` returns a copy, oldest first.
- `__init__.py`: re-export `TaskCreate`, `Task`, `TaskStore`.
- Unit tests: each invalid title/due_date case from AC-001.3/AC-001.4 raises `ValidationError` with `loc` ending in the field; ordering, distinct ids for equal titles, a fresh store is empty.

**Done when:** `tests/test_task_models.py` and `tests/test_task_store.py` pass and `devbox run quality` is green.

## t2 — Expose POST /tasks and GET /tasks and wire the store into the app

**Files:** src/taskboard31_api/tasks/router.py, src/taskboard31_api/tasks/__init__.py, src/taskboard31_api/main.py
**Covers:** AC-001.1 … AC-001.8
**Goal:** the HTTP contract from design.md, backed by one `TaskStore` on `app.state`.

**Implementation notes:**
- `router.py`: `router = APIRouter()`; `get_task_store(request: Request) -> TaskStore` returns `request.app.state.task_store`.
- `POST /tasks`: body `TaskCreate`, `status_code=201`, `response_model=Task`, returns `store.add(body)`.
- `GET /tasks`: `response_model=list[Task]`, returns `store.list()`.
- Sync (`def`) endpoints; the store's lock covers the thread pool.
- Rely on FastAPI's built-in 422 handler; add no custom exception handler.
- `main.py`: `app.state.task_store = TaskStore()` right after `app` is created; `app.include_router(router)`.
- `__init__.py`: also re-export `router`.
- Log task creation with structlog (`task_created`, `task_id`), never the title.

**Done when:** all acceptance tests for AC-001.1 to AC-001.8 pass (in-process and the smoke-marked ones against `TestClient`), existing tests still pass, and `devbox run ci` is green.
