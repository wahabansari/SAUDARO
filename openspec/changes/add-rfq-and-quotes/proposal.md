## Why
Buying starts with an RFQ: a buyer posts it, matching stores quote, the buyer compares (doc `docs/backend-module3.md` sections 1, 3, 4, 6, 9, 10).

## What Changes
- Tables: `rfqs`, `rfq_attachments`, `rfq_invites`, `rfq_matches`, `rfq_questions`, `rfq_events`, `quotations`, `quotation_versions`, yearly RFQ number sequence, row level security.
- Buyer routes: create/list/get/patch RFQ, attachments, match-preview, publish, invites, extend, close, cancel, quotes list, compare, Q&A answer, request-details.
- Public and seller routes: `GET /v1/board`, `/v1/board/{number}`, `/v1/rfqs/for-me`, `/v1/rfqs/link/{token}`, ask question, send/revise/withdraw quotation, quotation PDF.
- Matcher (category, visibility, requirements, score) and the `expire_rfqs` job.
- Error codes: `RFQ_INCOMPLETE`, `RFQ_NOT_OPEN`, `RFQ_LOCKED_FIELD`, `NOT_MATCHED`, `NO_STORE`, `QUOTE_EXISTS`, `QUOTE_OUT_OF_RANGE`, `ATTACHMENT_LIMIT`.

## Out of scope
Threads, messages, offers and deals (change `add-threads-and-offers`), samples, notification delivery and the stream (change `add-samples-notifications-realtime`). Until those land, quote creation calls a `ThreadPort` and `notify()` stub with the final signatures.
