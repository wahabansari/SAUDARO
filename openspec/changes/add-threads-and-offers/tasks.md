## 1. Database
- [ ] 1.1 Migration 0005: thread, message, offer, deal, idempotency, outbox tables, partial unique index, RLS; RLS tests with three companies
## 2. Threads and messages
- [ ] 2.1 Contact guard with unit tests (phones from several countries, emails, links, spelled app names)
- [ ] 2.2 Threads create/list/get, send (client_id), list with cursors, read state, delete within 5 minutes
- [ ] 2.3 Files with signed links, mute, block, reports for thread and message; rate limits
## 3. Offers and deals
- [ ] 3.1 Send, counter, withdraw, expire job, price history
- [ ] 3.2 Accept (lock, hash, idempotency), deal snapshot, outbox row, `outbox_dispatch` job
- [ ] 3.3 `GET /v1/negotiations`, `GET /v1/deals/{id}`
## 4. Verification
- [ ] 4.1 Concurrency tests: two accepts, accept vs counter, two sends with one client_id
- [ ] 4.2 hypothesis offer-invariant test
- [ ] 4.3 Id-guessing tests on every route; no message text in logs
- [ ] 4.4 ruff, mypy, pytest, regenerate OpenAPI
