# Verification — 001 Create and list tasks in memory

**Result:** pass
**Commit:** a7e12b8 · **Base:** e363b92 · **Trace:** 8/8 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_create_task_with_due_date`, `tests/test_smoke_tasks.py::test_smoke_create_task_with_due_date` | `src/taskboard31_api/tasks/router.py:20`, `src/taskboard31_api/tasks/store.py:16` | asserts 201, non-empty string `id`, exact `title` and `due_date` |
| AC-001.2 | met | `tests/test_tasks.py::test_create_task_without_due_date` (absent and `null`), `tests/test_smoke_tasks.py::test_smoke_create_task_without_due_date` | `src/taskboard31_api/tasks/models.py:16`, `src/taskboard31_api/tasks/models.py:29`, `src/taskboard31_api/tasks/models.py:44` | asserts 201 and key `due_date` present with `null` |
| AC-001.3 | met | `tests/test_tasks.py::test_invalid_title_rejected` (missing, non-string, empty, whitespace, 201 chars), `tests/test_tasks.py::test_title_of_200_chars_accepted` | `src/taskboard31_api/tasks/models.py:15`, `src/taskboard31_api/tasks/models.py:18` | asserts 422, `title` in `detail[].loc[-1]`, following `GET /tasks` is `[]` |
| AC-001.4 | met | `tests/test_tasks.py::test_invalid_due_date_rejected` (`tomorrow`, `2026-02-30`, `2026-12-24T10:00:00Z`) | `src/taskboard31_api/tasks/models.py:25` | asserts 422, `due_date` named, no task stored |
| AC-001.5 | met | `tests/test_tasks.py::test_list_returns_creation_order` | `src/taskboard31_api/tasks/router.py:27`, `src/taskboard31_api/tasks/store.py:22` | asserts 200, order A, B, C and list equal to the create responses |
| AC-001.6 | met | `tests/test_tasks.py::test_list_empty_when_nothing_created`, `tests/test_smoke_tasks.py::test_smoke_list_tasks_is_json_array` | `src/taskboard31_api/tasks/router.py:27` | in-process: 200 and `[]`; smoke: 200 and JSON array, as the criterion states for a shared instance |
| AC-001.7 | met | `tests/test_tasks.py::test_restart_loses_tasks` | `src/taskboard31_api/main.py:25`, `src/taskboard31_api/tasks/store.py:12` | restart simulated by a fresh `TaskStore()` (the test seam in design.md); the store is created at import only, with no persistence, so a real restart yields the same empty store |
| AC-001.8 | met | `tests/test_tasks.py::test_same_title_tasks_have_distinct_ids` | `src/taskboard31_api/tasks/store.py:17` | asserts both listed with distinct `id` (`uuid4().hex`) |

## Non-goals

No persistence, single-task read/update/delete, filtering, sorting options, pagination, authentication or cross-replica code was added. No template-owned files (CI, Dockerfile, devbox.json) changed. ✔

## Deviations from the plan

- `tests/test_tasks.py` and `tests/test_smoke_tasks.py` are in no task's `files`: the acceptance tests written from the criteria before the build; acceptable.
- `docs/specs/001-.../design.md`, `plan.md`, `spec.md` changed: spec workflow artifacts (status `building`); acceptable.
- Both tasks t1 and t2 have `done: true`. ✔

## Contract

Matches `design.md`: `POST /tasks` 201 with `id`/`title`/`due_date`, FastAPI 422 body with `loc[-1]` naming the field, `GET /tasks` 200 array oldest first; `title` is `StrictStr` 1–200 with a non-blank check and is never trimmed; `due_date` validated as a `YYYY-MM-DD` string plus `date.fromisoformat`; unknown fields ignored (pydantic default); `task_created` logged with `task_id` only. ✔

## Mutation check (report only)

14 of 14 mutants of the changed code were caught by the acceptance tests (100 %; spec 152, report only).
