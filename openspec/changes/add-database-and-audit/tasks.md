## 1. Database
- [x] 1.1 Alembic config and first migration creating schema `app` and the eight tables with length checks
- [x] 1.2 Roles `saudaro_app` and migrator; FORCE RLS; audit_log append-only grants
- [x] 1.3 Tests against a local Postgres: app role cannot UPDATE/DELETE audit_log or alter schema
## 2. Services
- [x] 2.1 Async session dependency, one transaction per request
- [x] 2.2 `audit.write(...)` inside the same transaction
- [x] 2.3 Rate limiter on `app.rate_limits` (login lock, IP limits) with tests
