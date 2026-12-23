## Why
Buyer and seller negotiate in one thread until an offer is accepted and a deal is written (doc `docs/backend-module3.md` sections 1, 3, 5, 6, 8, 9, 10). Chat, left for later by Module 1, is built here.

## What Changes
- Tables: `threads`, `thread_members`, `messages` (bigint id), `thread_attachments`, `thread_events`, `blocks`, `offers`, `deals`, `idempotency_keys`, `outbox`; partial unique index on pending offers; RLS on all.
- Routes: threads list/get/create, messages list/send/delete, files and signed links, read, typing, mute, company block, offers send/counter/withdraw/accept, price history, deal get, negotiations summary.
- Contact guard (`phonenumbers`, email, links, app names) with masking and 30 day original retention for staff.
- Accept flow: row lock, `offer_hash`, `Idempotency-Key`, frozen `deals` row, `deal.agreed` outbox row.
- Jobs: `expire_offers`, `outbox_dispatch`, `cleanup_thread_events`.
- Error codes: `OFFER_PENDING_OWN`, `OFFER_CHANGED`, `OFFER_EXPIRED`, `NOT_RECEIVER`, `THREAD_CLOSED`, `BLOCKED`, `TOO_LATE`.

## Out of scope
Orders, payments, invoices, tracking, disputes (Module 4; "Orders" tab returns an empty list). Live delivery of events (change `add-samples-notifications-realtime`); until then `realtime.publish()` is a no-op with the final signature.
