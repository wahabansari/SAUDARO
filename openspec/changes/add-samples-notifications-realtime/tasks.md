## 1. Notifications
- [ ] 1.1 Migration 0006: notifications, email_outbox, sample tables; `notify()` with preferences and quiet hours
- [ ] 1.2 Jinja2 templates per kind, template scan test, worker with tenacity and SKIP LOCKED
- [ ] 1.3 Routes: list, read, me/unread; jobs: reminders, unread email, digest, cleanups
## 2. Real-time
- [ ] 2.1 LISTEN connection, per-user queues, `/v1/stream` with heartbeat, limits, reauth
- [ ] 2.2 Replay by Last-Event-ID, typing, presence
- [ ] 2.3 locust test: 2,000 streams, 50 messages a second
## 3. Samples
- [ ] 3.1 Create, list, get, accept/decline, ship, delivered, cancel; encrypted delivery, 90 day hide
## 4. Verification
- [ ] 4.1 No event, email or log holds text, price, file or contact data
- [ ] 4.2 ruff, mypy, pytest, pip-audit, bandit; OpenAPI regenerated; backup restore test
