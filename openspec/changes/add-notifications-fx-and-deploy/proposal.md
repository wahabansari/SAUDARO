## Why
Finish Phase 1: notification settings, currency rates, tests and deployment (doc section 10 steps 5-6).

## What Changes
- GET/PUT /v1/me/notification-preferences.
- Daily Railway cron script that upserts `fx_rates` for USD, EUR, GBP, AED, PKR, INR, CNY, JPY; public GET /v1/fx-rates.
- Dockerfile (minimal, non-root), CI (ruff, mypy, pytest, pip-audit, bandit, gitleaks), Railway deployment with secrets in variables.

## Out of scope
Anything not listed in Phase 1 (RFQs, products, orders, payments).
