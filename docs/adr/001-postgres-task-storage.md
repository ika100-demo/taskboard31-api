# ADR-001: Postgres task storage

**Status:** Proposed (2026-11-30)

## Context

Spec 002 keeps tasks across restarts and new versions, so the in-memory store of spec 001 cannot stay. The system provides Postgres (`DATABASE_URL` / `PG*`). The service has one table and two statements, and no migration tool yet.

## Decision

Tasks persist in Postgres via psycopg 3 with per-call connections; the service creates its schema itself (no migration tool yet)

- Plain SQL with `psycopg[binary]`, no ORM: one table and two statements do not justify SQLAlchemy.
- One short-lived connection per call, no pool, so the next request after an outage reconnects at once and tests stay deterministic.
- `CREATE TABLE IF NOT EXISTS` under an advisory lock, at startup (best-effort) and lazily on first use, so a service that started during an outage recovers without a restart.
- Creation order comes from a stored identity column `seq`, never from `id`.

## Consequences

- Easier: restart and rollout keep tasks. An outage gives `503`, never `200 []`.
- Harder: each call pays a connect (milliseconds in-cluster). Add a pool in a later spec if latency requires one.
- A later schema change needs a migration tool (alembic); until then the schema lives in `tasks/db.py`.
- Tests need a real Postgres (`pg_ctl` from the devbox package `postgresql`).
