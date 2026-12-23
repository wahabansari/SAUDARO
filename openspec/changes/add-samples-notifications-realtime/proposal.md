## Why
Sample requests, in-app and email notifications and live delivery complete Module 3 (doc `docs/backend-module3.md` sections 2, 5, 7, 8, 9).

## What Changes
- `sample_requests`, `sample_delivery` (AES-GCM, Module 1 keyring), `notifications`, `email_outbox`; routes for samples, notifications, `GET /v1/me/unread`.
- `notify(user_ids, kind, data)` as the only way to tell people; preferences and quiet hours (email only); email worker with retries; digest and reminder jobs.
- `GET /v1/stream` (SSE via `sse-starlette`) on Postgres LISTEN/NOTIFY with per-user bounded queues, `Last-Event-ID` replay, typing, presence, `reauth`.

## Out of scope
WhatsApp and SMS channels, Redis or any broker, malware scanning.
