# Verification — 002 Keep tasks in Postgres

**Result:** pass
**Commit:** 9821f27 · **Base:** cd574d6 · **Trace:** 5/5 criteria named by tests (`tests/test_tasks_postgres.py`)

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_tasks_postgres.py::test_tasks_survive_restart` | `src/taskboard31_api/tasks/store.py:23` (`ORDER BY seq`), `store.py:50-58` (insert, returns stored values), `store.py:60-74` (list), `src/taskboard31_api/tasks/db.py:16-24` (identity `seq`) | 12 tasks, mixed `due_date`/null; after a fresh `TaskStore` on the same DSN the list equals the create responses exactly (`id`, `title`, `due_date`, order); a second restart keeps them and appends new tasks after. Restart is modelled as a new store object on the same database, which is all a new process holds (the store keeps no state besides the DSN and schema flag). |
| AC-002.2 | met | `test_empty_database_creates_table_and_is_ready`, `test_empty_database_tasks_before_ready` | `store.py:32-48` (lazy `ensure_schema`, advisory lock + `CREATE TABLE IF NOT EXISTS`), `src/taskboard31_api/main.py:33-40` (lifespan bootstrap), `main.py:80-88` (`/ready`) | Tests assert the table is absent first, then `/ready` 200, `GET /tasks` 200 `[]`, and the table exists afterwards (both orders of first call). |
| AC-002.3 | met | `test_list_during_outage_is_503` | `src/taskboard31_api/tasks/router.py:21-23,36-41`, `db.py:42-51` (`OperationalError` -> `StorageUnavailable`, 5 s connect/statement timeout) | Seeds a task, stops Postgres, asserts `503`, body exactly `{"detail": "Database unavailable"}`, JSON content type; after restart the seeded task is still listed. |
| AC-002.4 | met | `test_create_during_outage_is_503_and_not_stored`, `test_invalid_create_during_outage_is_422` | `router.py:26-33`, `store.py:50-58` | Valid create during outage: `503` with exact body; after recovery `GET /tasks` is 200 and lacks the title. Validation still answers 422 before the database. |
| AC-002.5 | met | `test_ready_503_health_200_then_recovers` | `main.py:80-88` (`/ready` -> `ping`, 2 s timeout `db.py:12`), `main.py:74-77` (`/health` untouched), `store.py:76-82` | `/ready` 503 + `/health` 200 `{"status":"ok"}` during outage; after `start()` on the same app and store object `/ready` 200 `{"status":"ready"}`, `POST` 201 and `GET` returns exactly that task. Per-call connections make reconnect automatic. |

## Non-goals

The spec lists no non-goals. No template-owned layout or unrelated endpoints changed; `/health`, `/ping`, `/metrics` are unchanged. ✔

## Deviations from the plan

- `tests/test_tasks.py` changed but is in no task's `files`: AC-001.7 test removed (criterion superseded by AC-002.1 in spec 001, changelog entry present) and the `fresh` fixture relies on the autouse `task_db`; acceptable. Its fallback branch (`TaskStore()` with `type: ignore[call-arg]`) is dead code now that `task_db` always exists; harmless, could be removed.
- `devbox.lock`, `contract/001-persistent-tasks-in-postgres-with-web-ui.json`, `docs/adr/001-postgres-task-storage.md`, `docs/adr/README.md`, `docs/backlog.md`, spec 001 `spec.md`, and the spec/plan/design files changed outside task `files`: spec workflow and lock artifacts; acceptable.
- All three tasks (t1, t2, t3) are `done: true`.

## Contract

Matches the spec's contract: `GET`/`POST /tasks` 503 body `{"detail": "Database unavailable"}`; 422 shape unchanged (spec 001 handler, `main.py:52-61`); `/ready` 200/503, `/health` 200; API-to-Postgres 5 s connect and statement timeout (`db.py:11,42-51`), readiness 2 s (`db.py:12`, `store.py:77-79`); order by stored sequence, not id. t3 additionally rejects NUL and lone-surrogate titles with 422 at `title` (`models.py`), a narrowing that keeps every validated title storable; consistent with the contract's 422 rule. ✔

## Mutation check (report only)

7 of 20 mutants of the changed code were caught by the acceptance tests (35 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard31_api/main.py:58 and → or`
- `src/taskboard31_api/main.py:58 Eq → NotEq`
- `src/taskboard31_api/main.py:58 In → NotIn`
- `src/taskboard31_api/tasks/db.py:11 5 → 6`
- `src/taskboard31_api/tasks/db.py:12 2 → 3`
- `src/taskboard31_api/tasks/db.py:34 not dropped`
- `src/taskboard31_api/tasks/db.py:37 and → or`
- `src/taskboard31_api/tasks/db.py:38 return value → None`
- `src/taskboard31_api/tasks/db.py:48 1000 → 1001`
- `src/taskboard31_api/tasks/models.py:30 not dropped`
- `src/taskboard31_api/tasks/models.py:31 return value → None`
- `src/taskboard31_api/tasks/store.py:86 return value → None`
- `src/taskboard31_api/tasks/store.py:44 True → False`
