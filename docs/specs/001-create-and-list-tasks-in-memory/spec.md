---
spec_id: 001-create-and-list-tasks-in-memory
title: Create and list tasks in memory
status: done
priority: P1
shape: service-python
---

# 001 — Create and list tasks in memory

## Problem

The Task API has no tasks yet: it answers health, readiness and metrics, and nothing else. Clients of the taskboard (a web front end, scripts) need to record a task with a title and, if they want, a due date, and to see all tasks back. Keeping the tasks in memory gives the first usable API without a database; durability comes later.

## Stories

As a taskboard user, I want to create a task with a title and an optional due date, so that I can write down what I have to do and by when.

As a taskboard user, I want to list all tasks, so that I can see what is on the board.

## Acceptance criteria

- **AC-001.1** Given a running service, when a client sends `POST /tasks` with JSON `{"title": "Buy milk", "due_date": "2026-12-24"}`, then the response is `201` with a JSON body holding a non-empty string `id`, `"title": "Buy milk"` and `"due_date": "2026-12-24"`. (smoke)
- **AC-001.2** Given a running service, when a client sends `POST /tasks` with JSON `{"title": "Call Anna"}` (no `due_date`) or with `"due_date": null`, then the response is `201` and the body holds `"due_date": null`. (smoke)
- **AC-001.3** Given a running service, when a client sends `POST /tasks` whose `title` is missing, not a string, empty, only whitespace or longer than 200 characters, then the response is `422` with a JSON error naming the field `title`, and a following `GET /tasks` does not contain such a task.
- **AC-001.4** Given a running service, when a client sends `POST /tasks` whose `due_date` is present but not a calendar date in the form `YYYY-MM-DD` (for example `"tomorrow"`, `"2026-02-30"` or `"2026-12-24T10:00:00Z"`), then the response is `422` with a JSON error naming the field `due_date`, and no task is created.
- **AC-001.5** Given tasks created in the order A, B, C, when a client sends `GET /tasks`, then the response is `200` with a JSON array holding A, B and C in that order, each with the same `id`, `title` and `due_date` the create response returned.
- **AC-001.6** Given a service on which no task was created, when a client sends `GET /tasks`, then the response is `200` with an array that contains no tasks; on a shared deployed instance the response is `200` with a JSON array. (smoke)
- ~~**AC-001.7**~~ superseded by AC-002.1 on 2026-11-30: Given a service holding tasks, when the service restarts, then `GET /tasks` returns `200` with an empty array, because tasks are kept in memory only.
- **AC-001.8** Given two tasks created with the same title, when a client lists tasks, then both appear, each with its own distinct `id`.

## Non-goals

- Durable storage: tasks are lost on restart (AC-001.7).
- Reading, updating, completing or deleting a single task.
- Filtering, sorting options, search or pagination of the list.
- Users, ownership or authentication of callers: the API is open, with no authentication in any environment; authentication is a later spec (answered 2026-11-30).
- Consistency across several replicas of the service.

## Assumptions

- **A1** The resource lives at `/tasks`; create is `POST /tasks`, list is `GET /tasks`, JSON in and out (other option: a versioned prefix such as `/v1/tasks`; affects AC-001.1, AC-001.2, AC-001.5).
- **A2** The due date is a calendar date `YYYY-MM-DD` without a time; past dates are accepted (other option: an ISO date-time, or rejecting past dates; affects AC-001.1, AC-001.4).
- **A3** A title has 1 to 200 characters and at least one non-whitespace character; it is stored and returned exactly as sent (other option: trimmed, or a different limit; affects AC-001.3).
- **A4** Invalid input answers `422` with a JSON error naming the offending field (other option: `400`; affects AC-001.3, AC-001.4).
- **A5** The `id` is an opaque, server-generated string unique within the running instance (other option: a sequential integer; affects AC-001.1, AC-001.8).
- **A6** The list is ordered oldest first, by creation, and returns all tasks without pagination (other option: newest first, or paged; affects AC-001.5).
- **A7** Unknown fields in the create body are ignored (other option: rejected with `422`; affects AC-001.1).
- **A8** The service runs as one replica; with several, each replica would hold its own tasks (other option: shared storage, a later spec; affects AC-001.5, AC-001.7).
- **A9** No limit on the number of stored tasks in this spec (other option: a cap such as 10,000 tasks answering `507` beyond it; affects new criterion).
- **A10** `POST /tasks` and `GET /tasks` need no authentication in any environment; authentication is a later spec (other option: a shared API key, or reachable only inside the cluster; affects AC-001.1, AC-001.5) (decided by the user 2026-11-30).

## Open questions

- ~~Without authentication, anyone who can reach the service in any environment can create and read all tasks. Is an open, unauthenticated API acceptable for this spec? (suggested: yes, open in every environment, authentication is a later spec; alternatives: require a shared API key read from an environment variable; or expose the service only inside the cluster; affects AC-001.1, AC-001.5, new criterion)~~ Answered 2026-11-30: open, auth later; folded into A10 and Non-goals.

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-11-30 created
- 2026-11-30 priority P1 proposed: P1: normal bug or feature
- 2026-11-30 amended: authentication question answered (open, auth later); recorded as A10 and a non-goal, criteria unchanged
- 2026-11-30 approved
- 2026-11-30 building
- 2026-11-30 done
- 2026-11-30 AC-001.7 superseded by AC-002.1
