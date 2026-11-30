---
spec_id: 002-keep-tasks-in-postgres
title: Keep tasks in Postgres
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard31-gitops:001-persistent-tasks-in-postgres-with-web-ui
---

# 002 — Keep tasks in Postgres

## Problem

The taskboard31 Task API keeps tasks in memory only, so every restart or new version of the API wipes the board, and nobody can rely on it for real work. The only way to see or add tasks today is to call the API by hand; the website exists but shows no tasks. Keeping tasks in a Postgres database and giving people a page to see and create tasks makes the taskboard usable for the first time.

## System context

Slice of the system plan `001-persistent-tasks-in-postgres-with-web-ui` in `ika100-demo/taskboard31-gitops` for `taskboard31-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given tasks created through `POST /tasks` of the Task API, when the API restarts or a new API version is deployed, then `GET /tasks` still returns `200` with every one of those tasks, each with the same `id`, `title` and `due_date`, in creation order (oldest first).
- **AC-001.2** Given the Task API cannot reach its database, when a client sends `GET /tasks` or `POST /tasks`, then the response is `503` with a JSON error body, no task is created, and the API's readiness check reports not ready until the database is reachable again.

### Contract

Provider: `taskboard31-api`. Consumer: `taskboard31-web`, at `API_URL` (in-cluster, `http://taskboard31-api`). JSON in and out, `Content-Type: application/json`. No authentication (A9, API spec A10). The task contract is the one of `taskboard31-api` spec 001 (`docs/specs/001-create-and-list-tasks-in-memory/design.md`), unchanged except for the new `503`.

### `GET /tasks`

- `200` — JSON array of tasks, oldest first by creation, all tasks, no pagination. Empty board: `[]`.
  Task: `{"id": "<opaque non-empty string>", "title": "<string, as sent>", "due_date": "YYYY-MM-DD" | null}`; all three keys always present.
- `503` — database unreachable: `{"detail": "Database unavailable"}`. Never `200 []` during an outage.

### `POST /tasks`

Request body:

| Field | Type | Rule |
|---|---|---|
| `title` | string, required | 1 to 200 characters (Unicode code points), at least one non-whitespace character; stored and returned exactly as sent (never trimmed) |
| `due_date` | string or `null`, optional | calendar date `YYYY-MM-DD` (no time); absent and `null` both mean no due date; past dates accepted |
| other fields | — | ignored |

Responses:

- `201` — the created task, same shape as a list item.
- `422` — invalid input, nothing stored. Body (FastAPI format): `{"detail": [{"loc": ["body", "<field>"], "msg": "<text>", "type": "<rule>"}]}`; one entry per invalid field. The field is the last element of `loc` (`title` or `due_date`); a consumer also accepts `loc` given as a plain string field name.
- `503` — database unreachable: `{"detail": "Database unavailable"}`; nothing stored.

### Health

`/health` (liveness) answers `200` whenever the process runs. `/ready` answers `200` when the database is reachable and `503` when it is not; the website does not call either.

### Rules

```yaml
rules:
  - id: title-required
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    provider: taskboard31-api
    consumers: [taskboard31-web]
  - id: title-min
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    provider: taskboard31-api
    consumers: [taskboard31-web]
  - id: title-max
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    provider: taskboard31-api
    consumers: [taskboard31-web]
```

Rules no tool checks: a title of only whitespace is invalid (the website shows "Title is required"; the API answers `422` at `title`). Lengths count Unicode code points on both sides (the website counts with `[...title].length`, not `title.length`). `due_date` is a `YYYY-MM-DD` calendar date or `null`; the website's date input produces only that form or empty (sent as `null`). The website's own messages for its checks are "Title is required" (missing, empty, whitespace-only) and "Title must be at most 200 characters".

### Errors

```yaml
errors:
  status: 422
  body:
    list: detail
    field: loc
    rule: type
    message: msg
  unlisted:
    message: "The task could not be saved. Please try again."
```

On a `422` from `POST /tasks` the website shows each entry's `msg` at the field its `loc` names and keeps the entered values. Any other create response than `201` or `422` (including `503`, any `5xx`, a body that is not the documented JSON, a network error or a timeout) is treated as unlisted: the page shows the form message "The task could not be saved. Please try again." and keeps the values. For `GET /tasks`, anything other than `200` with a JSON array (including `503`, a network error or a timeout) makes the page show "Tasks could not be loaded. Please try again later." in place of the list; the page itself still renders with `200`.

### Timeouts

- Website to API, `GET /tasks` and `POST /tasks`: 5 s per request, no retry (a retried create could store the task twice). On timeout or connection failure the website behaves as for an unlisted response (messages above).
- API to Postgres: 5 s to connect and 5 s per statement. On timeout or connection failure the task endpoints answer `503` `{"detail": "Database unavailable"}` and `/ready` answers `503` until a connection succeeds again; the API reconnects by itself, without a restart.
- Readiness probe: `/ready` checks the database with a timeout below the probe timeout (at most 2 s), so a slow database marks the pod not ready instead of hanging the probe.

### Contract rules

Copy: `contract/001-persistent-tasks-in-postgres-with-web-ui.json`, from plan `001-persistent-tasks-in-postgres-with-web-ui` at `ika100-demo/taskboard31-gitops@53d5d91`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Role |
|---|---|---|---|---|---|---|
| title-max | POST /tasks | title | max_length | 200 | 422 | provider |
| title-min | POST /tasks | title | min_length | 1 | 422 | provider |
| title-required | POST /tasks | title | required | True | 422 | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `type`, `msg`; responses the contract does not list: show "The task could not be saved. Please try again.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`

### Notes for this repo

Storage swap only: the `POST /tasks` / `GET /tasks` contract of spec 001 (fields, 422 body, ordering, ids) stays as it is.
The connection comes from `DATABASE_URL` (set by the system's `uses: [postgres]`, PG* variables also present).
Creation order must survive a restart: order by a stored creation sequence, not by the id.
Each database call is bounded by a 5 s timeout (see Timeouts).

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given tasks created through `POST /tasks`, when the service restarts against the same database (or a new version starts against it), then `GET /tasks` returns `200` with every one of those tasks, each with the same `id`, `title` and `due_date` the create response returned, oldest first (system AC-001.1) (replaces AC-001.7)
- **AC-002.2** Given `DATABASE_URL` points at an empty Postgres database, when the service starts, then it creates the tasks table itself, `/ready` answers `200` and `GET /tasks` returns `200` with `[]` (system AC-001.1)
- **AC-002.3** Given the database is unreachable, when a client sends `GET /tasks`, then the response is `503` with the JSON body `{"detail": "Database unavailable"}` and never `200` with an empty array (system AC-001.2)
- **AC-002.4** Given the database is unreachable, when a client sends a valid `POST /tasks`, then the response is `503` with the JSON body `{"detail": "Database unavailable"}`, and once the database is reachable again `GET /tasks` does not contain that task (system AC-001.2)
- **AC-002.5** Given the database is unreachable, when `/ready` is requested, then it answers `503` (not ready) while `/health` still answers `200`; once the database is reachable again, `/ready` answers `200` and `GET /tasks` and `POST /tasks` work without a restart (system AC-001.2)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-11-30 created from the system plan, with its criteria (spec 147)
- 2026-11-30 approved
- 2026-11-30 building
- 2026-11-30 done
