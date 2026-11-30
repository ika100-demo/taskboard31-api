# Architecture decision records

| ADR | Decision |
|---|---|
| [001](001-postgres-task-storage.md) | Tasks persist in Postgres via psycopg 3 with per-call connections; the service creates its schema itself (no migration tool yet) |
