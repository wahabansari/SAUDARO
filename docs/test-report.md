# SAUDARO test report (checklist run of 23 Dec 2026)

Checklist: `docs/test-checklist.md` (320 tests). Environment: local Postgres in Docker (`saudaro_test`), the API with in-memory stand-ins for Supabase Auth, storage and email (nothing left this machine, the real Supabase was not touched), the SvelteKit dev server, and the built-in browser. Sample data: `scripts/seed_marketplace.py` (50 stores, 400 products) plus one buyer, one seller, one RFQ, one deal and one order made by hand.

## What was run

| Check | Result |
| --- | --- |
| Frontend: svelte-check | 0 errors (279 old style warnings, not from this work) |
| Frontend: vitest | 59 of 59 pass |
| Frontend: production build | passes |
| Backend: ruff, ruff format, mypy | clean |
| Backend: full pytest | see the end of this file |
| Landed cost golden case (UI and API) | exact: insurance 281, duty 4,704, tax 4,939, total 104,924.00, per unit 1,049.24, markup 16.6% |
| All 11 Incoterms through the calculator API | follow the rule table (CFR/CPT: freight included, CIF/CIP/DAP/DPU: freight and insurance included, DDP: everything after the goods price is 0) |
| Bad calculator input (negative, letters, huge, duty 300, price 0) | 422 field errors, no crash |
| HS finder, glossary, incoterms guide, FAQ, help, contact, error page | render with server data, no console errors |
| Support ticket | reference `SUP-2026-000001` style, same Idempotency-Key gives the same ticket, honeypot is dropped quietly, 429 with `retry_after` after the limit |
| Sign up, email link, sign in, account | works; the verify link is removed from the address after it is read |
| Calculator save estimate, open panel, RFQ prefill (signed in) | works; prefilled RFQ shows product, HS code, quantity, Incoterm, destination |
| Deal to order | order total 90,500.00 = 100 x 905 as quoted; advance 30% = 27,150.00 and balance 70% = 63,350.00; the bank holder name must equal the verified company name (refused otherwise); shipping is refused until the final bill of lading is uploaded |
| Mobile 375 px | header, calculator, incoterms guide, HS finder have no horizontal scroll after the header fix |

## Defects found and fixed in this run

| # | Severity | Where | What was wrong | Fix |
| --- | --- | --- | --- | --- |
| 1 | S2 | Calculator | The default unit was `MT`, which the API does not know (`tonne`), so the unit box was empty and a request would have been refused | Default unit is now `tonne` (`lib/m6/landed.ts`) |
| 2 | S3 | Sign in | After sign in the user was not returned to tools, orders, invoices, disputes, plans (the allow-list had only Module 1 to 3 pages), so "save, sign in, come back to the same calculation" failed | `lib/server/next.ts` allow-list extended, test added |
| 3 | S2 | All signed-in pages | When the API no longer accepted the session (revoked, member removed) private pages showed a 500 error page | `mine()` now clears the session and redirects to sign in (`lib/server/guard.ts`) |
| 4 | S3 | Feedback (backend) | The comment sent after a No vote was thrown away, although the backend doc says it updates the day's row | `support_core.save_feedback` adds the comment once; test `test_a_no_vote_takes_its_comment_in_a_second_call` |
| 5 | S2 | Error page and contact | The API's request ids are UUIDs but the contact form and ticket schema accepted only `req_...`, so the error page link `/contact?topic=bug&error=...` never carried the id (journey F1) | Both sides now accept UUID and `req_` ids |
| 6 | S3 | Header on phones | At 375 px the right side of the header (Account, menu) was cut off on every page | Smaller gaps, no currency code, no chat icon under 480 px (`Header.svelte`) |

## Open items (not fixed)

| # | Severity | Item |
| --- | --- | --- |
| A | S3 | Sign up: a server error on a step 1 field (for example an email the server refuses) is not shown while the user is on step 2, the form just does nothing. It should jump back to step 1 |
| B | Must | `/terms` and `/privacy` are linked from sign up but the pages do not exist (checklist 13.2 legal pages) |
| C | Must | There is no staff back office in the frontend (verification, disputes, tickets, reports are API only) |
| D | S4 | Order activity list shows raw event names such as "order production" |
| E | S4 | Save and reset dialogs have tight spacing; the HS finder destination dropdown defaults to Saudi Arabia |
| F | Info | HS, tariff and FX data is sample data; the FX job did not run locally, so the first calculator run showed "exchange rates are more than 3 days old" until sample rates were inserted |
| G | Not run | Playwright, axe, Lighthouse, load tests, TLS and header scans, real email delivery, cron jobs on Railway, backup restore, antivirus, and the 16 checklist journeys B to F with several browsers. These need staging or tools that are not set up |

## Checklist coverage honesty note

The checklist has 320 lines. This run proves the Module 6 pages and tools end to end, the sign up and sign in flow, the deal to order to payment flow, and the whole backend through the automated suite. Most Module 2 to 5 screens (seller dashboard, invoices PDF, disputes, bulk upload, reviews, team roles) were covered by the backend tests and by looking at the buyer side pages only; they were not clicked through one by one in the browser, and sections 10 to 12 are mostly out of reach on a laptop.

## Full backend pytest

821 passed, 0 failed, coverage 91% (14 min). It includes the new test for the No-vote comment.
