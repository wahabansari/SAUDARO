## Why
Everything after this needs a database with tenant isolation, an audit trail and rate-limit counters (doc sections 3, 5, 9, 10 step 1-2).

## What Changes
- Alembic setup, private schema `app`, runtime user `saudaro_app` and a separate migrator user.
- Tables: profiles, companies, company_members, invitations, notification_preferences, audit_log, rate_limits, fx_rates.
- Row Level Security forced on every table, no policy for Supabase public roles; `saudaro_app` can only INSERT into audit_log.
- Async SQLAlchemy session with one transaction per request; audit-log writer; Postgres-backed rate limiter.

## Out of scope
Auth flows, endpoints and email sending.
