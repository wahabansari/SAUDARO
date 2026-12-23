## 1. Database
- [x] 1.1 Migration 0004: rfq and quotation tables, indexes, RFQ number sequence, RLS, tests that a third company reads nothing
- [x] 1.2 Models and schemas (Pydantic, extra=forbid), new error codes
## 2. RFQ
- [x] 2.1 Draft create/list/get/patch with role checks and edit rules
- [x] 2.2 Attachments with upload pipeline and signed links
- [x] 2.3 Publish validation (`RFQ_INCOMPLETE` field errors), number, events, private link
- [x] 2.4 Extend, close, cancel; `expire_rfqs` job with advisory lock
## 3. Matching and board
- [x] 3.1 Matcher and `match-preview` (count only, 30 an hour)
- [x] 3.2 `board`, `board/{number}`, `rfqs/for-me`, `rfqs/link/{token}`; guest field-list test
## 4. Quotes
- [x] 4.1 Send, revise, withdraw, versions, range check with `confirm`
- [x] 4.2 Quote PDF upload; buyer quotes list with tags; compare (max 5)
- [x] 4.3 RFQ Q&A (request-details moved to the threads change)
## 5. Verification
- [ ] 5.1 Tests: every route 401/403/404/409/422/429, two publishes at once, guest board fields, competitor price hidden (still open: two publishes at the same time, a DB-level third-company-reads-nothing test)
- [x] 5.2 ruff, mypy, pytest, regenerate OpenAPI
