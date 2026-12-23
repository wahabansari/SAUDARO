# SAUDARO API

Backend for the SAUDARO B2B import/export marketplace. **Phase 1** only: sign up and sign in, profile, company, team and notification settings. FastAPI in front of Supabase (Auth + Postgres), hosted on Railway. The full design is in [docs/architecture-phase1.md](docs/architecture-phase1.md).

## Develop

```powershell
uv sync                      # Python 3.12, locked dependencies
copy .env.example .env       # then fill in the TEST Supabase project
uv run uvicorn saudaro_api.main:create_app --factory --reload
```

Checks (CI runs the same):

```powershell
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
```

## Module 2: Marketplace and Trust (stores, products, search, verification)

About 70 routes. The full design is in [docs/architecture-module2.md](docs/architecture-module2.md).

One-time set-up (needs a go-ahead because it changes your Supabase project):

```powershell
uv run alembic upgrade head                 # adds the 25 marketplace tables (migration 0003; run as the migrator)
uv run python scripts/migrate.py            # same, but easier: shows what is pending, applies it, lists the tables (add --dry-run to only look)
uv run python scripts/setup_storage.py      # creates the 3 buckets: public-media, private-docs, kyc-docs
uv run python scripts/seed_marketplace.py   # development only: 50 stores, 400 products (--wipe removes them)
```

Ways to try it:

1. **Swagger**: start the API (`api` in `.claude/launch.json`, or `uv run uvicorn saudaro_api.main:create_app --factory`) and open http://localhost:8000/docs. Public routes need no login. For the rest, log in with `POST /v1/auth/login`, copy `access_token`, press **Authorize** and paste it.
2. **curl**: `curl "http://localhost:8000/v1/products?q=rice&facets=1"`.
3. **Tests**: `uv run pytest tests/test_m2_*.py` (needs `docker compose up -d` for the test database).

Scheduled jobs (run daily/weekly from the host's scheduler; each is safe to run twice):
`python -m saudaro_api.jobs.expiry`, `python -m saudaro_api.jobs.stats`, `python -m saudaro_api.jobs.cleanup`.

Staff: set `is_staff = true` on a profile in the SQL editor (the API can never set it) and set `STAFF_HOST`.

## Spec-driven workflow (OpenSpec)

Behavior lives in `openspec/specs/` (what is built). New work is a change in `openspec/changes/` with a proposal, delta specs and tasks.

1. `/openspec-propose "idea"` creates a change (or pick one already listed: `openspec list`).
2. `/openspec-apply-change` builds it task by task, tests first.
3. `/openspec-archive-change` folds the delta into `openspec/specs/`.

Planned Phase 1 changes, in build order: `add-database-and-audit`, `add-auth-flows`, `add-profile-company-team`, `add-notifications-fx-and-deploy`.

## Rules that never bend

Only FastAPI is reachable from outside. The company id comes from the membership row, never the request. Other companies' data answers 404. No Redis, queue or OTP. No secret, token or password in git or logs.
