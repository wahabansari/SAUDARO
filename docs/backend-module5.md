# SAUDARO Backend Architecture: Module 5 (Invoicing and Seller Growth)

Dec 23, 2026 · @Muhammad Wahab Ansari

Design: [SAUDARO Website Pages](https://claude.ai/artifact/NuAXsVciZQnz2uZfdn18SS) · Module 4 backend: [Orders, Payments and Disputes](https://claude.ai/artifact/CFZW6oYyGL1nnYcbC4CLuP) · Module 3 backend: [RFQ and negotiation](https://claude.ai/artifact/4e3DateantCDB4wREZvB4B)

## 1. Scope, design check and conflicts

Module 5 gives sellers the tools to run and grow their business on Saudaro: invoices under their own company name, plans with limits, bulk product upload, a shareable store, and a buyer referral programme. This is the backend only: tables, rules, routes, jobs, libraries, security and tests. It builds on Modules 1 to 4 (same stack, same error envelope, same `Idempotency-Key`, same role names) and does not repeat them.

**Design pages covered (8 boards plus 3 overlays)**

| Page | Route in the app | What the backend must provide |
| --- | --- | --- |
| Invoices | `/invoices` | List, counts, filters, money paid this month |
| InvoiceBuilder | `/invoices/new` | Draft, prefill from order, totals, branding, preview, send |
| InvoiceView | `/invoices/[id]` | One invoice, timeline, PDF, resend, duplicate, mark paid |
| OvSendInvoice | overlay | Send confirmation (number, total, due date, PDF copy) |
| ForExporters | `/sell` | Public page; reads plan prices and live seller facts |
| Pricing | `/pricing` | Plans, limits, comparison table, plan request |
| ShareStore, OvShareStore | `/seller/share` | Link, QR, share card, quote button, email signature, 30 day numbers |
| BulkUpload | `/seller/bulk-upload` | Template, file check, row fixes, publish |
| Referral | `/seller/invite` | Invite link, invitations, rewards, history import |
| OvInviteTeam | overlay (Module 1) | Only the seat limit check is new here |
| OvDeleteProduct | overlay (Module 2) | Product delete stays in Module 2; this module adds bulk effects only |

Payments between buyer and seller still never pass through Saudaro. Invoices are documents that record what was agreed; they do not move money and they do not hold bank access.

**Where the design and the agreed rules disagree**

These were found while reading the boards. Each row says what the backend does and what the design owner should change.

| # | Design says | Problem | Backend does | Design change |
| --- | --- | --- | --- | --- |
| 1 | The invoice shows the full IBAN and SWIFT, and “Email with PDF” attaches it | A PDF is forwarded and stored in mail for years; this bypasses the masked IBAN, the reveal limit and the 48 hour change warning of Module 4 | Invoice PDF shows beneficiary, bank name, SWIFT and the IBAN masked to the last 4; full details stay on the order’s Payments page | Bank block shows “IBAN ending 0000. Full details are on the order page” |
| 2 | “Share link” and “WhatsApp link” send options | Share links to people outside Saudaro expose the invoice | Only members of the client company get the invoice (in-app and a sign in link by email). The WhatsApp option opens a prepared message with the sign in link only | Rename “Share link” to “Copy link (sign in needed)” |
| 3 | Number `PI-2026-0192` is shown on a draft; `INV-2026-0042` appears in the send overlay while the list shows `INV-2026-0188` | Numbers must not have gaps, and one doc can only have one number | The number is assigned at the moment of sending, per company, type and year | Draft shows “Number is assigned when you send”; the overlay shows the real number after send |
| 4 | Invoices list adds USD 128k as “Paid this month” | Amounts in different currencies cannot be added | The summary returns totals per currency | Show the main currency and a small “+2 more” link |
| 5 | “Mark as paid” button on every sent invoice | An order’s payments are confirmed only by the seller on the Payments page (Module 4) | For invoices linked to an order, paid status follows the order’s confirmed payment steps and the button is hidden. For others the seller records the date and amount; it is audited | Hide the button on order invoices; add a small “Paid status follows the order” note |
| 6 | Plan Pro lists “WhatsApp alerts” | There is no WhatsApp API in this build | Not built. Alerts go by email and in-app | Remove the row from Pricing and the plan cards |
| 7 | Bulk upload accepts “Picture links” | The server would fetch outside URLs (server side request forgery risk) | Picture links are read as text and not fetched; photos are added in the product editor | Remove the Picture links column, or label it “Added later” |
| 8 | Bulk upload of 54 rows (51 ready) | A Starter plan allows 10 listings | The publish step checks the plan and answers with how many can go live | Show “Your plan allows 10 listings. Upgrade or choose which to publish” |
| 9 | Referral: “Upload old invoices and bills of lading. We add verified deals to your passport” | Self reported history would raise the deal passport numbers (Module 4 formulas) | Imported history is checked by staff and shown as a separate line “Earlier trade, checked by Saudaro”; it never changes the passport counts | Change the sentence to match |
| 10 | Plans cost USD 9 and USD 15 a month, “Choose plan” | Saudaro has no payment gateway and does not move money | Choosing a plan creates a request; staff confirm payment received by bank transfer to Saudaro and then activate it | Button reads “Request this plan”; add one line on how payment works |
| 11 | Share card shows “214 deals, 96% on time” | These numbers must come from the passport rules (no number under 5 deals) | Share card uses the same passport service and hides numbers under 5 deals | None |
| 12 | Quote button needs `widget.js` | A third party script on seller sites can be abused and can break their pages | Only a plain link button is offered; `widget.js` is a tiny static file that styles the link and sets no cookies | Remove the word “script” from the helper text |

**Out of scope for this module.** Online card or gateway payments for plans, WhatsApp messages, tax filing, e-invoicing standards of a country (for example ZATCA or FBR), accounting exports, and any staff web screens (staff use API calls, as in Module 4).

## 2. Decisions and principles

The module stays inside the agreed stack: FastAPI, Postgres on Supabase with forced row level security, Supabase Auth for email and password and JWT, Railway for hosting and cron, no Redis. Nothing new is bought. Five packages are added to the modular monolith: `invoicing`, `plans`, `imports`, `growth` (referral and history) and `sharing`.

**Decisions**

| Topic | Decision | Why |
| --- | --- | --- |
| Who can be invoiced | Only a Saudaro company with an order or an accepted quotation | Keeps every invoice tied to a real deal, so no fake invoices and no outside email address ever holds seller data |
| Source of truth | Amounts, parties and terms are copied from the order (or quotation) when the draft is created, then edited by the seller; the server recomputes every total | The browser never does money maths (same rule as Module 4) |
| Immutability | After sending, an invoice cannot be edited. Changes are a credit note plus a new invoice. The sent PDF and a JSON snapshot are stored and hashed | Trust and audit; the buyer sees exactly what was agreed |
| Numbering | `PI-2026-0001`, `INV-2026-0001`, `CN-2026-0001`: one counter per company, type and year, assigned at send, no gaps | Auditors and customs expect an unbroken sequence |
| Money | `Decimal` in Python, `numeric(20,4)` in Postgres, strings in JSON, rounding half up to the currency decimals (JPY 0), the rounding rule is applied to each line and then summed | Same as Module 4 |
| PDF | Generated on the server with WeasyPrint from sandboxed HTML templates; stored once, privately; opened through a 60 second signed link | Branding in three templates, Arabic and Latin text shaping, no browser needed |
| Verification page | A QR on the invoice opens a public page that shows only: number, issuer name and verified badge, currency and total, issue date, status | Lets a customs officer or bank check authenticity without seeing the client or the bank |
| Plan billing | Plans are entitlements. Payment is manual in this version: the seller requests a plan, pays Saudaro by bank transfer, staff confirm and activate. All sellers start on Starter | No gateway, no investment; Saudaro still holds no customer money for deals |
| Limits | One `entitlements` service answers “may this company do X now” and counts usage atomically; other modules call it, never read plan tables | One place to change a limit |
| Search priority | Pro and Business add a small boost in Module 2 search; it can never lift a store above verification level or a hidden flag | Avoids paying for trust |
| Bulk upload | Files are parsed in a worker with strict size, row and zip limits; nothing is fetched from a link; rows are checked, then published in one transaction per batch of 50 | Safe against file bombs and server side request forgery |
| Referral rewards | Counted when the invited company is verified by staff (Module 2), not at signup; reversible if that company is suspended within 90 days | Stops fake accounts |
| Email to people outside Saudaro | Referral invitations only; at most 20 a day per company, an opt out link in every mail, and a suppression list | Protects Saudaro’s sending reputation and the law on unsolicited mail |
| Store visit numbers | Counted without cookies and without storing IP addresses (a daily hash that cannot be reversed) | Privacy by design |
| WhatsApp | Prepared message links only (`wa.me`); nothing is sent by Saudaro | No API, no cost, no phone numbers stored |

**Principles carried from earlier modules.** FastAPI is the only door to the database. The company always comes from the signed in user’s membership, never from the request. Another company’s data is a `404`. Every write is audited. Every money or document route needs an `Idempotency-Key`. Secrets and bank values are never logged. Files are private and opened through short signed links.

## 3. Data model

24 new tables in the private schema `app`. All have `company_id` (or reach it through a parent), row level security forced, `created_at`, `updated_at`, and are written only by the API role. Ids are `uuid`. Money columns are `numeric(20,4)`. Enums are Postgres `text` with a `CHECK`. Other modules are read through their services, never by SQL.

**Invoicing (8 tables)**

| Table | Main columns | Notes |
| --- | --- | --- |
| `invoices` | id, company\_id (issuer), client\_company\_id, order\_id null, quote\_id null, doc\_type (proforma, commercial, credit\_note), number null, status, currency, issue\_date, valid\_until, due\_date, incoterm, incoterm\_place, payment\_terms\_code, port\_of\_loading, lead\_time\_days, bill\_to\_name, bill\_to\_address, bill\_to\_tax\_no (encrypted), freight, insurance, discount, subtotal, total, total\_words, terms\_text, message\_text, template (classic, modern, minimal), accent\_color, show\_qr, show\_signature, signatory\_name, parent\_invoice\_id null, snapshot (jsonb), pdf\_path, pdf\_sha256, verify\_token\_hash, sent\_at, first\_viewed\_at, accepted\_at, accepted\_by, paid\_at, void\_at, void\_reason, remind\_before\_days, version, created\_by | One of order\_id or quote\_id is required. `number` is unique per company and is set only at send. `version` is for optimistic locking |
| `invoice_items` | invoice\_id, position, description, hs\_code, quantity, unit, unit\_price, amount | `amount` is computed by the server; position starts at 1 |
| `invoice_recipients` | invoice\_id, user\_id, email, kind (member, extra), delivered\_at, bounced\_at | Members of the client company; extra addresses are limited (section 10) |
| `invoice_events` | invoice\_id, kind (created, sent, resent, viewed, accepted, paid, reminded, voided, credit\_note), actor\_user\_id, meta, at | Drives the timeline on InvoiceView |
| `invoice_sequences` | company\_id, doc\_type, year, last\_no | Primary key on all three; updated with `UPDATE ... RETURNING` inside the send transaction |
| `company_invoice_settings` | company\_id, default\_template, accent\_color, default\_terms, default\_message, default\_due\_days, signatory\_name, signatory\_title, show\_qr, show\_signature | One row per company |
| `brand_assets` | company\_id, kind (logo, signature, stamp), storage\_path, sha256, width, height, bytes | One row per company and kind; images are re-encoded (section 8) |
| `invoice_reminders` | invoice\_id, remind\_at, sent\_at null | Created at send when the seller asks for a reminder |

**Plans and limits (5 tables)**

| Table | Main columns | Notes |
| --- | --- | --- |
| `plans` | code (starter, pro, business), name, price\_usd\_month, limits (jsonb), features (jsonb), search\_boost, sort\_order, active | Seeded by migration; `limits` holds listings, quotes\_month, invoices\_month, team\_seats, null = unlimited |
| `plan_grants` | id, company\_id, plan\_code, source (launch, purchase, referral, staff), starts\_at, ends\_at null, reference, note, created\_by | A company’s plan is the best active grant; no grant means Starter |
| `plan_requests` | id, company\_id, plan\_code, status (requested, awaiting\_payment, activated, rejected, cancelled), requested\_by, contact\_note, staff\_note, decided\_by, decided\_at | One open request per company |
| `usage_counters` | company\_id, key (quotes, invoices), period\_start, used | Primary key on all three; monthly, UTC |
| `plan_events` | company\_id, kind (grant\_added, grant\_ended, limit\_blocked, downgrade\_grace\_started), meta, at | Audit and support |

**Bulk upload (2 tables)**

| Table | Main columns | Notes |
| --- | --- | --- |
| `import_jobs` | id, company\_id, created\_by, status (uploaded, parsing, ready, publishing, done, failed, expired), original\_name, file\_path, file\_sha256, total\_rows, ok\_rows, error\_rows, published\_rows, fail\_reason, expires\_at | Files and rows are deleted 14 days after the last change |
| `import_rows` | job\_id, row\_no, raw (jsonb), parsed (jsonb), status (ok, error, published, skipped), errors (jsonb list of field, code), hs\_suggestion, product\_id null | Primary key (job\_id, row\_no); `raw` holds trimmed text exactly as read |

**Growth (6 tables)**

| Table | Main columns | Notes |
| --- | --- | --- |
| `referral_codes` | company\_id, code (unique), created\_at | Code is random, 12 characters |
| `invitations` | id, company\_id, created\_by, channel (email, whatsapp, link), email\_enc, email\_hash, status (invited, joined, verified, first\_deal, expired, cancelled), invited\_company\_id null, sent\_at, joined\_at, verified\_at, first\_deal\_at, reminder\_count | `email_hash` is an HMAC used for duplicates and opt outs; the readable address is encrypted |
| `referral_rewards` | id, company\_id, milestone (3, 10, 25), reward\_type (pro\_month, pro\_6\_months, business\_year, featured\_week, partner\_badge), status (earned, applied, reversed), grant\_id null, earned\_at | One row per milestone per company |
| `email_suppressions` | email\_hash, reason (opt\_out, bounce, complaint), at | Checked before every invitation mail |
| `history_claims` | id, company\_id, counterparty\_name, counterparty\_country, counterparty\_email\_enc, goods\_summary, year, status (submitted, in\_review, confirmed, rejected), reviewed\_by, reviewed\_at, reject\_reason | Counted only as “Earlier trade, checked by Saudaro” |
| `history_files` | claim\_id, file\_token\_ref, storage\_path, sha256, kind (invoice, bill\_of\_lading, other) | Private storage; staff read through signed links |

**Store sharing (3 tables)**

| Table | Main columns | Notes |
| --- | --- | --- |
| `store_share_settings` | store\_id, share\_title, share\_text, button\_text, button\_color (brand, dark, light) | Defaults come from the store profile (Module 2) |
| `store_visit_daily` | store\_id, day, source (direct, whatsapp, linkedin, email, facebook, qr, widget, other), views | Primary key on all; upsert counter |
| `visit_seen` | day\_hash, store\_id, day | Unlogged table that makes the daily count unique per visitor; rows older than 2 days are deleted |

**Changes to tables of other modules (done through their services)**

| Module | Change |
| --- | --- |
| Module 1 `companies` or signup | Optional `referred_by_code` saved at signup (valid code only); team invite checks `team_seats` |
| Module 2 `products` | Optional `import_job_id` for traceability; listing count and `paused_by_plan` flag (section 4) |
| Module 3 quote send | Calls `entitlements.consume('quotes')` |
| Module 4 `order_documents` | A sent proforma or commercial invoice fills its document slot as a new version; client acceptance of a proforma is the same action as the invoice acceptance |

**Indexes that matter.** `invoices (company_id, status, issue_date desc)`, `invoices (client_company_id, status)`, `invoices (company_id, doc_type, number)` unique where number is not null, `invoices (order_id)`, `invoices (verify_token_hash)` unique, `invoice_events (invoice_id, at)`, `plan_grants (company_id, ends_at)`, `import_rows (job_id, status)`, `invitations (company_id, status)`, `invitations (email_hash, company_id)`, `store_visit_daily (store_id, day)`.

## 4. Rules and states

These rules are enforced by the server. The frontend only shows what the API allows (every invoice answer carries an `allowed_actions` list).

*Diagram: An invoice is editable only as a draft and ends as paid, expired or void (invoice lifecycle · 8 states)*

Draft no number yet\
Sent number assigned\
Viewed client opened it\
Accepted proforma only\
Expired proforma only\
Overdue commercial only\
Paid closed\
Void owner or admin\
send\
opened\
accepts\
order paid\
paid\
past due date\
valid date passed\
void\
Only a draft can be edited. A sent invoice is read only.\
Owner or admin can void from Sent, Viewed, Accepted or Overdue. A paid invoice is corrected with a credit note.

Proforma invoices can be accepted or can expire; commercial invoices can become overdue; both end as paid or void.

**Invoice types**

| Type | Needs | Statuses it can have | Notes |
| --- | --- | --- | --- |
| `proforma` | `valid_until` between the issue date and 90 days later | draft, sent, viewed, accepted, expired, paid, void | Acceptance by the client is the same click as the proforma acceptance in the order documents (Module 4) |
| `commercial` | `due_date` on or after the issue date | draft, sent, viewed, overdue, paid, void | Becomes `overdue` at the end of the due date in the company time zone |
| `credit_note` | `parent_invoice_id` (a sent commercial or proforma of the same company), a reason | draft, sent, viewed | Total at most the parent total minus earlier credit notes that are not void; printed as a negative |

**Totals (computed only by the server)**

| Step | Rule |
| --- | --- |
| Line amount | quantity times unit price, rounded half up to the currency decimals (2, JPY 0) |
| Subtotal | Sum of line amounts |
| Freight and insurance | Entered only when the Incoterm does not include them. Not included: EXW, FCA, FAS, FOB. Freight included: CFR, CPT. Freight and insurance included: CIF, CIP, DAP, DPU, DDP. Included parts are stored as 0 and printed “Included” |
| Discount | An amount from 0 up to the subtotal; no percentages |
| Total | Subtotal plus freight plus insurance minus discount; must be above 0 (credit notes: above 0 and within the creditable amount) |
| Total in words | English words with the currency name, made by the server (`num2words`) |
| Tax | Not calculated in this version. The tax or VAT number is printed as given |
| Currency | One of USD, EUR, GBP, AED, PKR, INR, CNY, JPY; must equal the order currency, otherwise `CURRENCY_MISMATCH` |
| Agreed total | If the total differs from the order total, the seller must send `ack_total_differs` and a reason of 5 to 300 characters; the client sees the difference and the reason |

**Prefill.** A new draft copies from the order (or accepted quotation): client company, billing name, address and tax number (the buyer’s `invoice_prefs` from the RFQ), items, quantity, unit and price, Incoterm and place, payment terms, port of loading, lead time, HS code. The seller can edit text and quantities but cannot add an item with a price when the agreed order has none for that product (`ITEM_NOT_IN_ORDER`) unless the seller is the owner or admin.

**Order and payment links (Module 4)**

| Event | Effect on invoices |
| --- | --- |
| Invoice sent for an order | The PDF is added to the matching document slot (proforma or commercial invoice) as a new version; the order page shows an invoice card |
| Client accepts a proforma | `accepted_at` and `accepted_by` are set; the order document acceptance is recorded once |
| All payment steps of the order confirmed (`payment.updated`) | The latest non void commercial invoice of the order, or else the proforma, becomes `paid` with that date |
| Order cancelled | Drafts of that order are deleted; sent invoices become `void` with reason “order cancelled”; both sides are notified |
| Dispute opened | Nothing changes; invoices stay as they are |

**Roles (company roles from Module 1)**

| Action | Owner | Admin | Sales | Viewer |
| --- | --- | --- | --- | --- |
| Read invoices of the company | Yes | Yes | Yes | Yes |
| Create, edit, delete drafts, send, resend, duplicate | Yes | Yes | Yes | No |
| Void, credit note, mark paid (standalone), brand assets, invoice settings | Yes | Yes | No | No |
| Accept a proforma as the client | Yes | Yes | No | No |
| Request a plan | Yes | No | No | No |
| Bulk upload: upload and fix | Yes | Yes | Yes | No |
| Bulk upload: publish, delete job | Yes | Yes | No | No |
| Referral: see and invite | Yes | Yes | No | No |
| Share store: see | Yes | Yes | Yes | Yes |
| Share store: change card text and button | Yes | Yes | No | No |
| Export CSV (Business) | Yes | Yes | No | No |

**Plans and limits**

| Limit or feature | Starter | Pro | Business |
| --- | --- | --- | --- |
| Listings (active products) | 10 | 100 | Unlimited |
| Quotes sent per month | 5 | Unlimited | Unlimited |
| Invoices sent per month | 3 | Unlimited | Unlimited |
| Team seats (members plus open invitations) | 1 | 2 | 5 |
| Invoice branding | Classic template, Saudaro look | Logo, accent colour, all three templates, signature | Also stamp, custom footer text, no “Generated with Saudaro” line |
| Search priority | None | Small boost | Small boost |
| Reports and CSV exports | No | No | Yes |
| Support | Email | Email and chat | Priority (a flag staff see) |

- Counted per UTC calendar month: sent proforma and commercial invoices, and sent quotes. Drafts, resends and credit notes are free. Voiding does not give the count back.
- Counting is atomic: `INSERT ... ON CONFLICT DO UPDATE SET used = used + 1 WHERE used < limit`. If no row is changed the answer is `PLAN_LIMIT` with the limit, the current use and the date it resets.
- A company’s plan is the best active grant. The default grant at launch is Starter for everyone. A grant that ends starts a 14 day grace period.
- After the grace period: products above the limit (newest first) get `paused_by_plan` and leave search (the seller can choose which to keep, and an upgrade restores them); members stay but new invitations are blocked; new PDFs use Starter branding while sent PDFs never change.

**Bulk upload rules**

| Column | Rule |
| --- | --- |
| Product name | Required, 3 to 140 characters |
| Category | Required, a name or id from the Module 2 category list (added to the design) |
| HS code | Optional; if given, 6 to 10 digits with optional dots, otherwise `HS_INVALID`. If empty, a suggestion is stored and shown; the row stays valid |
| Price | Required, a plain number above 0 and up to 9,999,999.99; `$`, commas and text give `PRICE_NOT_NUMBER`; always USD |
| Unit | Required, one of MT, kg, piece, carton (any letter case) |
| MOQ | Optional, above 0, same unit; default 1 |
| Incoterm | Required, one of the 11 Incoterms 2020 codes |
| Picture links | Ignored (design change 7) |
| Duplicate | Same name, unit and Incoterm as an existing product or an earlier row gives `DUPLICATE`; the row is skipped unless the seller fixes it |

Publishing creates products through the Module 2 service (same moderation, same slug rules). Unverified sellers get drafts; verified sellers get active listings up to the plan limit.

**Referral and growth rules**

| Rule | Detail |
| --- | --- |
| Counted invitee | A company that signed up with the inviter’s code or the invited email, and was verified by staff |
| Not counted | Same tax number, same phone number, or same company email domain (not a free mail domain) as the inviter; a company that is not live after 90 days; a suspended company |
| Milestones | 3 verified: 1 month Pro. 10 verified: 6 months Pro and a featured store week. 25 verified: Business for 12 months and a partner badge |
| Stacking | A new reward grant starts when the previous referral grant ends |
| Reversal | If an invitee is suspended within 90 days after verification and the count falls below a milestone reached in that window, the reward is `reversed` and its unused time ends |
| Invitations | At most 20 emails a day and 10 per call; 200 open invitations; the same address once per 30 days per company; no mail to a suppressed address; an address that already belongs to a Saudaro user is skipped and the answer looks the same |
| Past trade | Claims need a counterparty name, country and email; staff check the files and may email the counterparty to confirm; confirmed claims appear as “Earlier trade, checked by Saudaro” and never change the passport counts |

**Store sharing rules.** Only a live, verified store has a public link. The share card uses passport numbers only when the passport shows them (5 deals or more). The tip “3 times more RFQs” has no data behind it and must be removed from the design unless it is measured. Visit sources come from the `src` value on the link: `wa`, `li`, `em`, `fb`, `qr`, `w` (quote button); anything else is `other`.

## 5. Flows

Each flow lists what the server does, in order. Steps in one database transaction are marked (tx). If any step fails the whole flow stops and nothing is half done.

**5.1 Create and edit a draft**

1. `POST /v1/invoices` with `order_id` or `quote_id` and `doc_type`. The server checks the user’s role, that the order belongs to the company as seller, and that the order is not cancelled.
2. Fields are prefilled from the order (section 4), settings and branding defaults are added, totals are calculated, and the draft is saved with `version = 1`. No number is given.
3. Each `PATCH /v1/invoices/{id}` sends the changed fields and the `version` it was based on. A different current version gives `VERSION_CONFLICT` with the newest copy.
4. While the seller types, the browser asks `POST /v1/invoices/calculate` for totals and words (nothing is saved). The preview is drawn from that answer.

**5.2 Send an invoice (the most important flow)**

1. `POST /v1/invoices/{id}/send` with recipients, channels, message and reminder days, and an `Idempotency-Key`.
2. Check: status is `draft`; role; the plan limit (`entitlements.consume('invoices')` for proforma and commercial); every required field; totals recomputed and equal to the saved ones; order not cancelled; no open `ITEM_NOT_IN_ORDER`; recipients belong to the client company (extra addresses within limit).
3. (tx) Lock the invoice row; assign the number from `invoice_sequences`; set `sent_at`, `status = sent`; write the `snapshot` (all fields, items, company profile, bank block with masked IBAN, branding choices, plan at the time); create `invoice_recipients`, `invoice_events` (sent) and a reminder row if asked.
4. Render the PDF from the snapshot in the PDF worker (section 8), compute `pdf_sha256`, store it in private storage as `invoices/{company}/{id}.pdf`, and save the path. If rendering fails or takes over 20 seconds the whole transaction is rolled back and the plan count is returned.
5. If the invoice belongs to an order and is a proforma or commercial invoice, call the Module 4 documents service to add the PDF as a new version in its slot.
6. Create in-app notifications for the recipients, then queue the email job (`outbox`). The email holds the invoice number, issuer name, total and a sign in link. The PDF is attached only when the seller chose “Also email a PDF copy”.
7. Answer with the invoice (now with its number) and `allowed_actions`.

**5.3 Client opens, accepts and pays**

1. A user of the client company opens `GET /v1/invoices/{id}`. The first time only, `first_viewed_at` is set, status moves from `sent` to `viewed`, a timeline entry is written and the seller is notified.
2. For a proforma the client owner or admin calls `POST /v1/invoices/{id}/accept`. The server records who and when, moves the status to `accepted`, calls the Module 4 acceptance for the document slot once, and notifies the seller.
3. For an order invoice, payment confirmations come from Module 4 (section 4). For other invoices the seller calls `mark-paid` with the date and amount received, which is audited.

**5.4 Void and credit note**

1. Void: owner or admin sends a reason (5 to 300 characters). Status becomes `void`; the verification page shows “Void”; the client is notified. A paid invoice cannot be voided (`INVOICE_PAID`).
2. Credit note: `POST /v1/invoices/{id}/credit-note` creates a draft with `parent_invoice_id`, the reason and the amounts. It is sent like any invoice (own number `CN-...`, not counted in the plan limit) and the parent shows “Credited USD x”.

**5.5 Public verification**

1. The QR holds `https://<host>/verify/<token>`, a random 22 character token. Only its SHA-256 is stored.
2. `GET /v1/public/invoice-verify/{token}` returns number, issuer name, verified badge, currency, total, issue date and status, and nothing else. Not found, void and unknown tokens all answer in the same time and shape rules (section 9). Limited to 30 requests a minute per IP.

**5.6 Plan request and activation (manual billing)**

1. The owner calls `POST /v1/plan-requests` with the plan and an optional note. One open request per company.
2. Staff see the request, mail the bank details of Saudaro out of band, and set it to `awaiting_payment`.
3. After the transfer arrives, staff call `POST /v1/staff/plan-grants` with `source = purchase`, start and end dates. The request becomes `activated` and the seller is notified. Every step is audited.

**5.7 Bulk upload**

1. The browser uploads the file with the Module 2 upload route and gets a `file_token`. `POST /v1/product-imports` takes the token.
2. The API checks type, size and zip structure (section 8), creates the job as `parsing` and hands it to the worker; the answer is `202` with the job id.
3. The worker reads the first sheet in read only mode, checks the header against the template, trims every cell, stops at 500 rows, validates each row (section 4), asks `hs.suggest` for empty HS codes, finds duplicates, and writes `import_rows`. The job becomes `ready` with counts.
4. The browser polls `GET /v1/product-imports/{id}` every 2 seconds until `ready` (or listens to `import.updated` on the stream).
5. The seller fixes rows with `PATCH .../rows/{n}` (only the fields of that row; it is validated again at once).
6. `POST .../publish` with `rows: "all_ok"` or a list of row numbers (owner or admin, `Idempotency-Key`). The server checks the listing limit, then creates the products in batches of 50, one transaction each, through the Module 2 product service. A batch that fails leaves earlier batches published and marks its rows `error` with the reason; the answer lists published and failed counts.
7. The file and rows are kept 14 days for the error report and then deleted by the nightly job.

**5.8 Referral and reward**

1. A seller opens the Referral page. The server creates the code on first use.
2. Invitations by email are created, deduplicated, checked against suppressions and queued. Invitations by WhatsApp or link create no row until someone signs up with the code.
3. Signup (Module 1) accepts `ref`. A valid code stores `referred_by_code` and creates or updates an `invitations` row as `joined`.
4. When staff verify the new company (Module 2 event `company.verified`), the row becomes `verified`; the rules in section 4 decide if it counts.
5. `growth.evaluate_rewards(company)` counts valid verified invitees. For each milestone reached and not yet earned it (tx) inserts `referral_rewards`, creates a `plan_grants` row (source `referral`), and notifies the seller. When a company is suspended, the same function runs for its inviter and reverses rewards where needed.
6. First deal done: the first completed order between the two companies (Module 4 `order.completed`) sets `first_deal`.

**5.9 Share store and visit counting**

1. `GET /v1/stores/me/share` builds the link `https://<host>/s/<slug>?src=...`, the card text, the button snippet and the signature (all escaped), and the last 30 days of numbers.
2. When a visitor opens a public store page, the frontend server sends `POST /v1/public/stores/{slug}/view` with `src` and its own forwarded address. The API makes `day_hash = HMAC(daily_key, ip + user_agent)`, inserts into `visit_seen` and, only if that row is new, increments `store_visit_daily`. Neither the address nor the user agent is stored.
3. Bots (known user agent words) and the store’s own members are not counted.

**5.10 Past trade claim**

1. The seller creates a claim with counterparty details and uploads up to 10 files (PDF, JPG, PNG, 10 MB each).
2. Staff review through `GET/PATCH /v1/staff/history-claims`. They may email the counterparty a confirmation link (one time, 14 days).
3. Confirmed claims appear on the store as “Earlier trade, checked by Saudaro” with the year and goods type, not the counterparty name unless the counterparty agreed.

## 6. API reference

All routes live under `/v1`, speak JSON (UTF-8), need a valid access token unless marked Public, and answer errors in the Module 1 envelope. Lists use keyset paging: `?limit=20` (1 to 50) and `?cursor=...`, and answer `{items, next_cursor}`. **IK** = needs an `Idempotency-Key` header (a UUID; the same key and body within 24 hours gives the same answer, the same key with a different body gives `IDEMPOTENCY_CONFLICT`). Money is always a string. Dates are `YYYY-MM-DD`; moments are ISO 8601 in UTC. Unknown JSON fields are refused (`extra = forbid`).

**6.1 Invoices**

| Route | Who | What it does |
| --- | --- | --- |
| `GET /v1/invoices` | All roles | List of the company’s issued invoices. Filters: `status`, `doc_type`, `q` (number or client name), `from`, `to`, `order_id`. Each row: id, number, doc\_type, status, client name, order number, issue\_date, due or valid date, currency, total |
| `GET /v1/invoices/summary` | All roles | Counts per status for the tabs, and `paid_this_month` as a list per currency |
| `GET /v1/invoices/received` | All roles | Invoices addressed to the company (as client), same row shape |
| `GET /v1/invoices/eligible-orders` | Owner, admin, sales | Orders and accepted quotations that can be invoiced, with a `has_invoice` flag, for step 1 of the builder |
| `POST /v1/invoices` | Owner, admin, sales | Creates a prefilled draft. Body: `order_id` or `quote_id`, `doc_type`. Answers the full invoice |
| `GET /v1/invoices/{id}` | Issuer and client members | One invoice with items, recipients, timeline, `allowed_actions`, `side` (issuer or client). A first read by the client sets viewed |
| `PATCH /v1/invoices/{id}` | Owner, admin, sales | Draft only. Changed fields plus `version`. Items are replaced with the `items` array in the same call |
| `POST /v1/invoices/calculate` | Owner, admin, sales | Stateless. Body: currency, incoterm, items, freight, insurance, discount. Answer: amounts, subtotal, total, total\_words, which charges are included. Limit 60 a minute |
| `GET /v1/invoices/{id}/preview.pdf` | Owner, admin, sales | Draft only. PDF with a DRAFT watermark and `Cache-Control: no-store`. Limit 10 a minute |
| `POST /v1/invoices/{id}/send` | Owner, admin, sales (IK) | Section 5.2. Body below |
| `POST /v1/invoices/{id}/resend` | Owner, admin, sales (IK) | Sends the stored PDF and notification again to chosen recipients. Max 3 resends a day per invoice |
| `POST /v1/invoices/{id}/pdf-link` | Issuer and client members | Answer `{url, expires_in: 60}`; the file is the stored PDF; each call is audited |
| `POST /v1/invoices/{id}/duplicate` | Owner, admin, sales | New draft with the same content, dates reset, number empty |
| `POST /v1/invoices/{id}/accept` | Client owner or admin | Proforma only; no body |
| `POST /v1/invoices/{id}/mark-paid` | Owner, admin (IK) | Body: `paid_on`, `amount` (string), `note`. Refused for order invoices (`PAID_VIA_ORDER`) |
| `POST /v1/invoices/{id}/void` | Owner, admin | Body: `reason` |
| `POST /v1/invoices/{id}/credit-note` | Owner, admin (IK) | Body: `reason`, `items` or `amount`. Answers a draft credit note |
| `DELETE /v1/invoices/{id}` | Owner, admin, sales | Draft only; hard delete with an audit line |
| `GET /v1/invoices/{id}/events` | Issuer and client members | The timeline |
| `GET /v1/invoice-settings` and `PUT /v1/invoice-settings` | Read all; write owner, admin | Default template, colour, terms, message, due days, signatory, QR and signature switches. Branding beyond the plan is refused (`PLAN_FEATURE`) |
| `PUT /v1/brand-assets/{kind}` and `DELETE /v1/brand-assets/{kind}` | Owner, admin | `kind` is logo, signature or stamp. Body: `file_token` from the upload route |
| `GET /v1/public/invoice-verify/{token}` | Public | Section 5.5 |

A sent invoice answers `409 INVOICE_LOCKED` to any edit.

Create a draft:

```json
POST /v1/invoices
{ "order_id": "6c1f...", "doc_type": "proforma" }

201 {
  "id": "b7a0...", "number": null, "doc_type": "proforma", "status": "draft", "version": 1,
  "currency": "USD", "issue_date": "2026-12-03", "valid_until": "2026-12-17",
  "client": { "company_id": "e2d9...", "name": "Khan Foods Trading LLC" },
  "bill_to": { "name": "Khan Foods Trading LLC", "address": "Office 12, Al Quoz, Dubai, UAE", "tax_no": "TRN 100XXXXXXXX" },
  "incoterm": "CIF", "incoterm_place": "Jebel Ali", "payment_terms_code": "LC_AT_SIGHT",
  "items": [ { "position": 1, "description": "Basmati rice 1121 steam, 25 kg PP bags", "hs_code": "1006.30",
               "quantity": "100", "unit": "MT", "unit_price": "905.00", "amount": "90500.00" } ],
  "freight": "0.00", "insurance": "0.00", "discount": "0.00",
  "included_charges": ["freight", "insurance"],
  "subtotal": "90500.00", "total": "90500.00", "total_words": "Ninety thousand five hundred US dollars only",
  "template": "classic", "allowed_actions": ["edit", "send", "delete", "preview"]
}
```

Send it:

```json
POST /v1/invoices/b7a0.../send        (Idempotency-Key: 0f4e...)
{
  "recipient_user_ids": ["u_41..."],
  "extra_emails": [],
  "channels": { "in_app": true, "email": true, "email_pdf": true },
  "message": "Dear Ahmed, please find the proforma invoice for 100 MT Basmati 1121.",
  "remind_before_days": 3,
  "ack_total_differs": false
}

200 { "id": "b7a0...", "number": "PI-2026-0007", "status": "sent", "sent_at": "2026-12-03T10:12:41Z" }
```

Main errors for this group: `INVOICE_LOCKED`, `VERSION_CONFLICT`, `ORDER_NOT_INVOICEABLE`, `CURRENCY_MISMATCH`, `TOTAL_DIFFERS_FROM_ORDER`, `ITEM_NOT_IN_ORDER`, `PLAN_LIMIT`, `RECIPIENT_NOT_ALLOWED`, `PAID_VIA_ORDER`, `INVOICE_PAID`, `CREDIT_TOO_HIGH`, `PDF_FAILED` (section 11).

**6.2 Plans and limits**

| Route | Who | What it does |
| --- | --- | --- |
| `GET /v1/public/plans` | Public | The plans with price, limits and features for the Pricing and ForExporters pages. Cached 5 minutes |
| `GET /v1/me/plan` | All roles | Current plan, source and end date, usage this month (quotes, invoices), listings used, seats used, next reset date, open request, active grants |
| `POST /v1/plan-requests` | Owner (IK) | Body: `plan_code`, `note` up to 500. One open request |
| `DELETE /v1/plan-requests/{id}` | Owner | Cancel an open request |
| `GET /v1/staff/plan-requests` | Staff | Open requests with company and verification state |
| `PATCH /v1/staff/plan-requests/{id}` | Staff | Set `awaiting_payment`, `rejected` with a note |
| `POST /v1/staff/plan-grants` | Staff (IK) | Body: `company_id`, `plan_code`, `starts_at`, `ends_at`, `source`, `note`. Audited |
| `DELETE /v1/staff/plan-grants/{id}` | Staff | Ends a grant now |

Internal service (not an HTTP route): `entitlements.check(company_id, key)` answers allowed or not with the limit and use; `entitlements.consume(company_id, key)` counts one use atomically; `entitlements.plan_of(company_id)` returns the plan code and features. Modules 1, 2 and 3 call these three functions only.

**6.3 Bulk upload**

| Route | Who | What it does |
| --- | --- | --- |
| `GET /v1/product-imports/template.xlsx` and `template.csv` | Owner, admin, sales | The template with example rows marked, drop downs for unit, Incoterm and category, and a version cell. Generated with the category list of the day |
| `POST /v1/product-imports` | Owner, admin, sales (IK) | Body: `file_token`. Answers `202` with the job |
| `GET /v1/product-imports/{id}` | Same company | Job status and counts |
| `GET /v1/product-imports/{id}/rows` | Same company | Rows with `status`, `parsed`, `errors`, `hs_suggestion`; filter `status`, paging |
| `PATCH /v1/product-imports/{id}/rows/{row_no}` | Owner, admin, sales | Changed fields of one row; answers the checked row |
| `POST /v1/product-imports/{id}/rows/{row_no}/skip` | Owner, admin, sales | Leaves the row out of publishing |
| `POST /v1/product-imports/{id}/publish` | Owner, admin (IK) | Body: `rows` is `all_ok` or a list of row numbers (up to 500) |
| `GET /v1/product-imports/{id}/errors.csv` | Same company | Rows that need fixing, with a reason column; cells starting with `=`, `+`, `-` or `@` are prefixed with a quote |
| `DELETE /v1/product-imports/{id}` | Owner, admin | Deletes the job, file and rows now |

Row answer:

```json
{ "row_no": 5, "status": "error",
  "parsed": { "name": "IRRI-6 White 50 kg", "hs_code": "1006.30", "price": null, "unit": "MT", "incoterm": "CIF" },
  "errors": [ { "field": "price", "code": "PRICE_NOT_NUMBER", "message": "Use a number without $ or commas" } ],
  "hs_suggestion": null }
```

**6.4 Referral and past trade**

| Route | Who | What it does |
| --- | --- | --- |
| `GET /v1/referral` | Owner, admin | Code, link, numbers (invited, joined, verified, first deal), rewards with progress, next milestone, invitations (first page) |
| `POST /v1/referral/invitations` | Owner, admin (IK) | Body: `emails` (1 to 10). Answer: `{queued, skipped}` as counts only (no reason per address, to avoid revealing who is on Saudaro) |
| `GET /v1/referral/invitations` | Owner, admin | List with status; the invited email is shown masked (`a***@khanfoods.com`) |
| `POST /v1/referral/invitations/{id}/resend` | Owner, admin | One resend per invitation after 7 days |
| `DELETE /v1/referral/invitations/{id}` | Owner, admin | Cancels an invitation that is not yet joined |
| `GET /v1/referral/share-text` | Owner, admin | The prepared message and the `wa.me` link for WhatsApp |
| `GET /v1/public/referral/{code}` | Public | `{valid, store_name}` for the signup page banner. Limit 30 a minute per IP |
| `GET /v1/public/email-optout/{token}` and `POST` | Public | Confirms and adds the address to `email_suppressions`. The token is a signed, 60 day value |
| `POST /v1/history-claims` | Owner, admin (IK) | Counterparty and goods details |
| `POST /v1/history-claims/{id}/files` | Owner, admin | Body: `file_token`, `kind`; up to 10 files |
| `GET /v1/history-claims` | Owner, admin | Claims and status |
| `DELETE /v1/history-claims/{id}` | Owner, admin | Only while `submitted` |
| `GET /v1/staff/history-claims` and `PATCH .../{id}` | Staff | Review, confirm or reject with a reason |
| `GET /v1/public/history-claims/confirm/{token}` and `POST` | Public | The counterparty confirms or denies |

**6.5 Share store**

| Route | Who | What it does |
| --- | --- | --- |
| `GET /v1/stores/me/share` | All roles | Link, share card (title, text, cover URL, numbers), button snippet with chosen text and colour, email signature HTML and plain text, QR links, stats for the last 30 days |
| `PUT /v1/stores/me/share` | Owner, admin | `share_title` (up to 70), `share_text` (up to 160), `button_text` (up to 30), `button_color` (brand, dark, light) |
| `GET /v1/stores/me/share/qr.svg` and `qr.png` | All roles | QR of the store link with `src=qr`. PNG size 1024. Generated on demand, `Cache-Control: private, max-age=3600` |
| `GET /v1/stores/me/share/stats?days=30` | All roles | `days` is 7, 30 or 90. Views, views per source, RFQs received, quotes won |
| `POST /v1/public/stores/{slug}/view` | Public (called by the frontend server) | Section 5.9; always answers `204` |
| `GET /v1/public/stores/{slug}/share-card` | Public | Title, text and cover for the page’s Open Graph tags |

**6.6 Exports (Business plan)**

| Route | Who | What it does |
| --- | --- | --- |
| `GET /v1/exports/invoices.csv` | Owner, admin | Streams the company’s invoices for `from` and `to` (up to 366 days, up to 50,000 rows); money as plain decimals; text cells starting with `=`, `+`, `-` or `@` get a leading quote; audited; 5 a hour |
| `GET /v1/exports/orders.csv` | Owner, admin | Same for orders |

Without the plan the answer is `403 PLAN_FEATURE`.

## 7. Jobs and events

The same pattern as Module 4: Railway cron calls `POST /internal/jobs/{name}` with a secret header; each job takes an advisory lock so two runs never overlap, writes a line to `job_runs`, and is safe to run twice. Long work (PDF, import parsing, email) runs from the `outbox` table by a worker loop with retries (1 minute, 5 minutes, 30 minutes, then `failed` and an alert).

**Scheduled jobs**

| Job | When (UTC) | What it does |
| --- | --- | --- |
| `invoices.mark_overdue` | Hourly | Commercial invoices `sent` or `viewed` whose due date has ended in the company time zone become `overdue`; notifies both sides once |
| `invoices.expire_proformas` | Hourly | Proformas `sent`, `viewed` and not accepted after `valid_until` become `expired` |
| `invoices.send_reminders` | Every 15 minutes | Sends due rows of `invoice_reminders` to the client members; skips invoices that are paid, void or accepted |
| `plans.expire_grants` | Hourly | Ends grants past `ends_at`, starts the 14 day grace, writes `plan_events` |
| `plans.apply_downgrade` | Daily 01:00 | After grace: pauses listings above the limit and marks `paused_by_plan` |
| `plans.expiry_notice` | Daily 06:00 | Warns the owner 7 and 1 days before a paid grant ends |
| `usage.cleanup` | Monthly | Deletes counters older than 13 months |
| `imports.cleanup` | Daily 02:00 | Deletes files and rows of jobs 14 days after the last change; marks stuck `parsing` jobs (over 15 minutes) as `failed` |
| `growth.expire_invitations` | Daily 03:00 | Invitations still `invited` after 60 days become `expired` |
| `growth.recheck_rewards` | Daily 03:30 | Re-runs `evaluate_rewards` for companies with changed invitees (suspensions) |
| `growth.digest` | Weekly, Monday | One email to sellers whose invitees changed state (no email if nothing changed) |
| `visits.cleanup` | Daily 00:10 | Deletes `visit_seen` rows older than 2 days and rotates nothing else (the daily key is derived, not stored) |
| `storage.orphans` | Weekly | Deletes uploaded files never attached to anything after 48 hours |

**Events this module emits (on the stream and the outbox)**

| Event | When | Receivers |
| --- | --- | --- |
| `invoice.sent` | After section 5.2 | Client members (in-app, email), Module 4 documents |
| `invoice.updated` | Viewed, accepted, paid, overdue, expired, void | Both companies (stream) |
| `import.updated` | Job status or counts change | The uploader’s company |
| `plan.updated` | Grant, request or limit change | The company (the header badge and Pricing page refresh) |
| `referral.updated` | Invitee changes state or reward earned | The inviting company |

**Events this module listens to**

| Event | From | Action |
| --- | --- | --- |
| `deal.agreed`, `order.created` | Modules 3 and 4 | Makes the order appear in the “eligible orders” list; nothing else |
| `payment.updated` (all steps confirmed) | Module 4 | Marks the order’s invoice paid |
| `order.cancelled` | Module 4 | Deletes drafts, voids sent invoices |
| `order.completed` | Module 4 | Sets `first_deal` on the invitation |
| `company.verified`, `company.suspended` | Modules 1 and 2 | Referral counting and rewards |
| `company.deleted` | Module 1 | Deletes brand assets, settings, imports and invitations; invoices are kept (anonymised issuer) for the legal retention period set in Module 1 |

**Idempotency of jobs.** Every update that a job makes has a `WHERE status = ...` guard, so running twice changes nothing the second time. Notifications carry a unique key (`invoice_id + kind + date`) so a retry never sends two.

## 8. Libraries and how to use them

All are free and open source. Pin exact versions in `requirements.lock` and let `pip-audit` run in the build (Module 1 rule).

| Library | Used for | How to use it, and the rule that keeps it safe |
| --- | --- | --- |
| `weasyprint` | Invoice PDF from HTML and CSS | Render in a separate process (`ProcessPoolExecutor`, 2 workers, 20 second timeout, 512 MB memory limit). Always pass a custom `url_fetcher` that refuses every URL and serves only assets handed in memory (logo, signature, QR, fonts). Pass `base_url=None`. Set PDF metadata (title is the invoice number, producer “Saudaro”) |
| `jinja2` | The three invoice templates | `SandboxedEnvironment` with `autoescape=True`, templates loaded from the repo only, no user supplied template text, no safe filter and no raw HTML from users. Dates and money are formatted before they reach the template |
| `babel` | Money, dates and number text | `format_decimal` with the currency decimals; fixed locale `en` for PDFs in this version |
| `num2words` | Total in words | English; a map from currency code to name and minor unit (“US dollars”, “cents”); JPY has no minor unit |
| `segno` | QR codes (SVG for PDF, PNG for download) | Error correction level M; the payload is only the verification URL or the store link, never data |
| `pillow` | Logo, signature and stamp checks | Open with `Image.open`, `verify()`, reopen, limit pixels (`MAX_IMAGE_PIXELS = 12_000_000`), accept PNG and JPEG only, strip EXIF, convert to RGB or RGBA, shrink to 1200 px on the long side, re-save as PNG. SVG is never accepted |
| `openpyxl` | Reading `.xlsx` for bulk upload; writing the template | Read with `read_only=True, data_only=True`; never load macros (`.xlsm` refused); the template uses `DataValidation` lists and a locked header row |
| `csv` (standard library) | Reading `.csv` | UTF-8 or UTF-8 with BOM only; delimiter comma or semicolon found by `csv.Sniffer` on the first 4 KB; field size limit 2000 |
| `defusedxml` | Safety for XML inside `.xlsx` | `openpyxl` uses it when installed; also check the zip (below) before opening |
| `python-magic` | File type by content | Compare to the allowed list; the file name and the declared type are never trusted |
| `rapidfuzz` | Duplicate names in bulk upload; HS suggestion helper | `fuzz.token_set_ratio` above 92 flags a probable duplicate |
| `text-unidecode` | Name comparison without accents | Used before `rapidfuzz` |
| `cryptography` | Field encryption (tax numbers, invited emails) | Same AES-256-GCM helper and `FIELD_ENC_KEYS` as Module 1; `email_hash` is `HMAC-SHA256` with its own key `HASH_KEY` |
| `email-validator` | Invitation and recipient emails | `check_deliverability=False` (no DNS at request time); lower case, one address per field |
| `disposable-email-domains` | Blocks throw away addresses on referral invitations | Checked on invite and on signup with a code |
| `secrets` (standard library) | Codes and tokens | `token_urlsafe(16)` for verification and confirm tokens, `token_urlsafe(9)` for referral codes; store only SHA-256 of tokens |
| `itsdangerous` | Opt out links | Signed token with a 60 day age check |
| `slowapi` or the Module 1 `rate_limits` table | Limits | Use the Postgres table from Module 1 so limits hold across several instances |

**Installed on the server image.** The Railway service uses a `Dockerfile` (not the default builder): `python:3.12-slim`, then `apt-get install -y libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b fonts-noto-core fonts-noto-ui-core fontconfig`, then the Inter font files copied into `/app/fonts`. The Noto fonts give Arabic and other scripts in names and addresses. The image runs as a non root user with a read only file system except `/tmp`.

**Safe fetcher for WeasyPrint**

```python
from weasyprint import HTML, default_url_fetcher

def make_fetcher(assets: dict[str, tuple[bytes, str]]):
    def fetch(url, *a, **kw):
        if url in assets:                         # only names we passed in, like asset:logo
            data, mime = assets[url]
            return {"string": data, "mime_type": mime}
        raise ValueError("blocked")               # no network, no files
    return fetch

pdf = HTML(string=html, base_url=None, url_fetcher=make_fetcher(assets)).write_pdf()
```

**Plan counter (atomic)**

```sql
INSERT INTO app.usage_counters (company_id, key, period_start, used)
VALUES ($1, $2, date_trunc('month', now() AT TIME ZONE 'UTC')::date, 1)
ON CONFLICT (company_id, key, period_start)
DO UPDATE SET used = app.usage_counters.used + 1
WHERE app.usage_counters.used < $3          -- $3 is the plan limit
RETURNING used;                             -- no row returned means the limit is reached
```

For an unlimited plan the limit is not passed and the insert is skipped.

**Zip and file checks before opening an `.xlsx`.** File at most 5 MB. Open it as a zip: at most 200 entries, total uncompressed size at most 40 MB, no entry whose compression ratio is above 100, no path with `..` or a leading `/`, no `vbaProject.bin`, no external links part. Anything else gives `IMPORT_FILE_INVALID`.

## 9. Security and data protection

Security is the first requirement of this module: invoices hold names, addresses, tax numbers and bank references, and the growth tools talk to people who are not yet users. The rules below add to Modules 1 to 4 and never weaken them.

**Access control**

| Risk | Control |
| --- | --- |
| Reading another company’s invoice, import, claim or share data | Row level security on every table (forced), plus every query filters by the company from the membership. An invoice is visible only to its issuer and its client company; everyone else gets `404`. Ids are random UUIDs, never counters |
| A buyer editing or deleting an invoice | The client side can only read, accept and download; every write route checks `company_id = issuer` |
| Changing numbers or amounts after sending | The row is locked by status; the database trigger `invoices_immutable` refuses an update of money, party or item columns when `status <> 'draft'`, and items are insert only after send |
| Forged totals | The server recomputes totals on every save and at send; client supplied totals are ignored |
| Skipping the plan limit | The limit is checked and counted in the same transaction as the send, import publish or quote send |
| Role escalation | Role comes from the membership row on each request, not from the token |
| Staff routes | Separate role claim, an allow list of staff accounts, every call audited with before and after |

**Documents and files**

| Risk | Control |
| --- | --- |
| A leaked PDF link | PDFs and files are in private buckets; links are signed for 60 seconds, bound to the user, and each issue is written to `audit_log` |
| Bank details in a PDF | Only the masked IBAN is printed (design change 1). Full details exist only on the order Payments page with reveal limits |
| PDF template injection | Jinja2 sandbox, autoescape, no user template text; user text goes into the page only as escaped text |
| WeasyPrint reading local files or the network | Custom `url_fetcher` that refuses everything except in-memory assets (section 8); the worker runs without network access to the internal network and without the service keys in its environment |
| Image and file bombs | File type by content, size limits (section 10), pixel limit, zip limits, parse timeouts; the worker has a memory and time limit and is killed on breach |
| Spreadsheet formula injection | Values are stored as text; in every CSV or XLSX the server produces, a cell starting with `=`, `+`, `-` or `@` gets a leading quote |
| Malware | Uploads are never executed or opened by a browser on Saudaro origin; downloads send `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff` and a fixed safe file name |
| Stored XSS in names or descriptions | Output is JSON only; the frontend never uses `{@html}`; HTML mail and PDFs escape every value; the signature and button snippets are escaped for HTML and for an attribute |

**Public and unauthenticated routes**

| Route | Risk | Control |
| --- | --- | --- |
| Invoice verification | Guessing tokens, learning private data | 22 character random token (128 bit), only a hash stored, 30 requests a minute per IP, fixed response size, returns the minimum fields; a void invoice shows “Void” and the same fields |
| Referral code check | Enumerating stores | Returns only `valid` and the store name; 30 a minute per IP; code is random, not derived from the name |
| Store view beacon | Inflating numbers, tracking people | One count per visitor per day, a daily hash with a secret key, no address or user agent stored, bot filter, own members skipped, 120 requests a minute per IP |
| Opt out and confirm links | Replay or forging | Signed, expiring tokens; the action is idempotent |

**Email to third parties (referral)**

| Risk | Control |
| --- | --- |
| Spam, reputation, law | 20 a day per company, 10 per call, once per address per 30 days, opt out link in every mail, suppression list checked first, bounces and complaints added to the list, no marketing text beyond the fixed template |
| Account enumeration | The answer to an invitation never says whether the address already has an account |
| Storing contact data | Invited emails are encrypted and masked in lists; WhatsApp numbers are never stored (the link is built in the browser) |
| Fake accounts for rewards | Rules in section 4, staff verification before counting, reversal within 90 days, an audit trail of every reward |

**Secrets, data and privacy**

| Topic | Rule |
| --- | --- |
| Encryption | Tax numbers, invited emails and counterparty emails use the AES-256-GCM helper with rotating keys; PDFs and uploads are encrypted at rest by the storage provider |
| Logs | No bank values, tax numbers, emails, file names or invoice text in logs; invoice ids and numbers are fine |
| Audit | Create, send, resend, void, credit note, mark paid, PDF link, plan grant, reward, import publish, export and staff actions all write `audit_log` with user, company, request id and result |
| Retention | Sent invoices: kept as long as the company exists plus the legal retention period from Module 1; import files: 14 days; history files: 2 years after review; visit data: counters only; `visit_seen`: 2 days |
| Data subject rights | Export and deletion requests (Module 1 process) include invoices as issuer data; invoices where the company is the client stay for the issuer’s records with the client details kept as required by law |
| Rate limits | Create and edit drafts 120 a minute per user; send 20 an hour per company; `calculate` 60 a minute; exports 5 an hour; bulk upload 5 jobs an hour |
| Headers | `Cache-Control: no-store` on invoice, PDF link and import answers; CORS only for the app origin; the public routes send no cookies |
| Dependencies | `pip-audit` and Dependabot in CI; WeasyPrint and Pillow are updated within 7 days of a security release |

## 10. Input limits and validation

Validation uses Pydantic v2 models with `extra = forbid` and strict types. Text is trimmed, Unicode normalised (NFC), stripped of control characters (except new lines in long text) and checked by length in characters. These limits are enforced by the API and the database (`CHECK` constraints), and the frontend copies them from the OpenAPI file.

**Invoice fields**

| Field | Rule |
| --- | --- |
| `doc_type` | proforma, commercial or credit\_note |
| `issue_date` | Today or earlier up to 30 days back; not in the future; not before the order date |
| `valid_until` (proforma) | Issue date to 90 days later |
| `due_date` (commercial) | Issue date to 365 days later |
| `currency` | USD, EUR, GBP, AED, PKR, INR, CNY, JPY; equal to the order |
| `bill_to_name` | 2 to 140 characters |
| `bill_to_address` | 5 to 400 characters, up to 6 lines |
| `bill_to_tax_no` | Optional, 3 to 40 characters, letters, digits, space and `- . /` |
| `incoterm` and `incoterm_place` | One of the 11 codes; place 2 to 80 characters (required for every code except none) |
| `payment_terms_code` | One of the Module 4 catalogue codes |
| `port_of_loading` | 2 to 80 characters |
| `lead_time_days` | Whole number 1 to 365 |
| `items` | 1 to 50 lines |
| Item `description` | 3 to 300 characters |
| Item `hs_code` | Optional, 6 to 10 digits with optional dots |
| Item `quantity` | Above 0, up to 9,999,999.9999, at most 4 decimals |
| Item `unit` | MT, kg, piece, carton, litre, set, pair, m, m2, m3 |
| Item `unit_price` | Above 0, up to 9,999,999.9999, at most 4 decimals |
| `freight`, `insurance`, `discount` | 0 or more, at most the currency decimals; discount at most the subtotal |
| `terms_text` | Up to 1200 characters |
| `message` (send) | Up to 1000 characters; no links except the invoice link the server adds |
| `recipient_user_ids` | 1 to 5 members of the client company |
| `extra_emails` | 0 to 2 valid addresses, not the issuer’s own domain, not on the suppression list |
| `remind_before_days` | 1 to 14, only for proforma with a valid date or commercial with a due date |
| `reason` (void, credit note) | 5 to 300 characters |
| Credit note amount | Above 0, up to what is left on the parent |
| `mark-paid` amount | Above 0, up to the total; `paid_on` not in the future, not before the issue date |
| `accent_color` | One of 8 preset colours (hex from a fixed list), no free text |
| `signatory_name`, `signatory_title` | 2 to 80 characters each |
| Logo, signature, stamp | PNG or JPEG, up to 1 MB, up to 4000 pixels on the long side, re-encoded to at most 1200 pixels |
| `version` | Integer, must equal the stored one |

**Bulk upload**

| Field | Rule |
| --- | --- |
| File | `.xlsx` or `.csv`, up to 5 MB, 500 data rows, up to 12 columns, first sheet only |
| Cell text | Up to 300 characters (name up to 140); longer is an error on that row, not a failed file |
| Header | Must match the template names after trimming and lower casing; unknown columns are ignored with a warning; missing required columns fail the file (`IMPORT_HEADER_INVALID`) |
| Row fix `PATCH` | Only the template fields; same rules as upload |
| Publish rows | Up to 500 numbers; each must be `ok` |
| Jobs | At most 3 open jobs per company; 5 uploads an hour |

**Plans, referral, sharing**

| Field | Rule |
| --- | --- |
| `plan_code` | starter, pro or business; a request for the current plan is refused |
| Plan request `note` | Up to 500 characters |
| `emails` (invitation) | 1 to 10 per call, each valid, up to 254 characters |
| Open invitations | At most 200 per company |
| Claim `counterparty_name` | 2 to 140 characters |
| Claim `goods_summary` | 5 to 300 characters |
| Claim `year` | 2000 up to the current year |
| Claim files | Up to 10, PDF, JPG or PNG, 10 MB each |
| `share_title` | Up to 70 characters |
| `share_text` | Up to 160 characters |
| `button_text` | 2 to 30 characters |
| `button_color` | brand, dark or light |
| `src` (visit source) | wa, li, em, fb, qr, w; anything else is `other` |
| `days` (stats) | 7, 30 or 90 |
| CSV export range | From and to up to 366 days apart |

**Where validation runs.** Format and length in the Pydantic model; rules that need other data (order total, plan limit, ownership, duplicates, creditable amount) in the service layer inside the transaction; the final guard in the database (`CHECK`, unique and foreign keys). A failed rule always returns the field name in `field_errors` so the form can show it next to the field.

## 11. Errors, testing and build order

**Error codes added by this module** (the envelope is the Module 1 one: `error.code`, `message`, `field_errors`, `request_id`)

| Code | HTTP | When |
| --- | --- | --- |
| `INVOICE_LOCKED` | 409 | Edit or delete of a sent invoice |
| `VERSION_CONFLICT` | 409 | Draft changed by someone else; the answer holds the newest copy |
| `ORDER_NOT_INVOICEABLE` | 409 | Order cancelled, or not owned by the company as seller |
| `CURRENCY_MISMATCH` | 422 | Currency differs from the order |
| `TOTAL_DIFFERS_FROM_ORDER` | 422 | Total differs and `ack_total_differs` or the reason is missing |
| `ITEM_NOT_IN_ORDER` | 422 | A priced item that the order does not contain |
| `RECIPIENT_NOT_ALLOWED` | 422 | A recipient is not a member of the client company, or an extra address is blocked |
| `PLAN_LIMIT` | 402 | Monthly or total limit reached; the body has `limit`, `used`, `resets_on` |
| `PLAN_FEATURE` | 403 | The feature is not in the plan (branding, export) |
| `PAID_VIA_ORDER` | 409 | Mark paid on an invoice that follows the order |
| `INVOICE_PAID` | 409 | Void or edit of a paid invoice |
| `CREDIT_TOO_HIGH` | 422 | Credit note above what is left |
| `PDF_FAILED` | 503 | PDF could not be made in time; nothing was sent and no count was used |
| `ASSET_INVALID` | 422 | Logo, signature or stamp failed the image checks |
| `IMPORT_FILE_INVALID` | 422 | Wrong type, too large, bad zip, unreadable |
| `IMPORT_HEADER_INVALID` | 422 | Header does not match the template |
| `IMPORT_TOO_MANY_ROWS` | 422 | More than 500 rows |
| `IMPORT_NOT_READY` | 409 | Publish or fix before the job is `ready` |
| `LISTING_LIMIT` | 402 | Publishing would pass the plan listings; the body says how many can go |
| `ROW_NOT_OK` | 422 | Publish of a row that is not `ok` |
| `SEAT_LIMIT` | 402 | A team invitation would pass the plan seats |
| `INVITE_RATE` | 429 | More than 20 invitation emails today |
| `INVITE_DUPLICATE` | 200 | Never shown as an error; the address is counted as skipped |
| `PLAN_REQUEST_EXISTS` | 409 | A request is already open |
| `STORE_NOT_LIVE` | 409 | Share tools before the store is verified and live |
| `CLAIM_BAD_STATE` | 409 | Edit or delete of a claim that is under review |
| `EXPORT_RANGE` | 422 | Range over 366 days or over 50,000 rows |

The general codes (`VALIDATION_ERROR`, `NOT_FOUND`, `FORBIDDEN`, `RATE_LIMITED`, `IDEMPOTENCY_CONFLICT`, `REAUTH_REQUIRED`) work as before.

**Testing plan**

| Level | What to test |
| --- | --- |
| Unit | Totals and rounding for every currency (JPY zero decimals, 4 decimal unit prices, large amounts); Incoterm charge rules; total in words for each currency; number assignment; plan counter at the limit; bulk row rules (each code in section 4); formula prefix in CSV; masked email format; HMAC email hash |
| Database | Row level security for every table with two companies; `invoices_immutable` trigger refuses edits after send; unique numbers under 50 parallel sends; counter never passes the limit under 50 parallel sends; sequence has no gaps after a failed send |
| API | Every route in section 6 for each role (owner, admin, sales, viewer, client side, other company, staff, anonymous); idempotent replay of send, publish, plan request; version conflict; each error code above |
| Integration | Send updates the Module 4 document slot; client accept updates the order document; all payments confirmed marks the invoice paid; order cancel voids invoices; company verified creates referral reward; suspended company reverses it |
| PDF | Render each template with long names, Arabic text, a 50 line invoice, a logo, no logo; check page count, fonts embedded, the QR decodes to the verify URL, `pdf_sha256` stored; a template with a hostile logo path or `<img src=file:///etc/passwd>` in a text field is rendered as text and fetches nothing |
| Import | Real files: 54 rows with 3 errors; 500 rows; 501 rows; renamed `.exe`; zip bomb; `.xlsm`; formulas and `=HYPERLINK` cells; semicolon CSV; BOM; wrong header; duplicate names |
| Security | Token guessing on verify (all 404, same timing); invitation answer identical for existing and new emails; visit beacon stores no address (check the tables); PDF link expires in 60 seconds; logs contain no bank values or emails after a full run |
| Load | 20 parallel PDF sends finish under 60 seconds with 2 workers; an import of 500 rows parses in under 10 seconds; `GET /v1/invoices` stays under 100 ms with 10,000 invoices |
| Contract | The OpenAPI file is generated and compared in CI so the frontend types never drift |

**Build order (each step is its own pull request)**

1. Migrations, row level security, immutable trigger, enums, seeds for `plans`; `entitlements` service and its tests.
2. Invoice drafts: prefill, items, totals, `calculate`, settings, brand assets.
3. PDF worker, templates, QR, verification page, preview.
4. Send, resend, number sequences, notifications, outbox mail, Module 4 document link.
5. Client side: received list, viewed, accept, PDF link, timeline; paid and cancel events from Module 4; void and credit notes; reminders and overdue jobs.
6. Plans: public plans, `me/plan`, requests, staff grants; hook the limits into Modules 1, 2 and 3; downgrade jobs.
7. Bulk upload: template, parser worker, rows, fixes, publish, cleanup.
8. Store sharing: share data, QR, visit counting, stats, share card.
9. Referral: codes, invitations, mail, opt out, rewards, reversal; past trade claims and staff review.
10. CSV exports, audit review, load test, security test, documentation of every route in OpenAPI.

**Definition of done**

1. All routes in section 6 exist in the OpenAPI file with examples and error codes.
2. All tests above pass in CI, including the security and PDF cases.
3. No route can read or change another company’s data (checked by the two company test for every table).
4. Every design conflict in section 1 has an answer from the design owner and the backend matches it.
5. A restored backup brings back invoices, PDFs, numbers and plan data with no gaps in the number sequences.

**Open questions for the owner.** (a) Name and bank details that sellers pay for Pro and Business, and who in the team confirms transfers. (b) The time zone stored on each company profile (the overdue job needs it; the default is UTC). (c) Whether Saudaro wants to print a legal notice line on invoices (for example “Generated by Saudaro; Saudaro is not a party to this sale”); it is easy to add to the footer.
