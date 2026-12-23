# SAUDARO Backend Architecture: Module 3 (RFQ, Negotiation and Samples)

Dec 23, 2026 · @Muhammad Wahab Ansari

## 1. Scope

Module 3 is where buying starts: a buyer posts an RFQ, matching stores send quotations, and both sides negotiate in one thread until a price is accepted. It also carries sample requests and the notifications that tie these together. It is added to the same FastAPI service, the same Supabase project and the same rules as Modules 1 and 2. Chat, which Module 1 left for later, is built here, with no Redis and no new paid service.

**What the design needs from the backend**

| Page or overlay | Backend work |
| --- | --- |
| Post RFQ (5 steps) | Save draft, validate, publish, attach files, preview how many stores match, billing and invoice preferences |
| Your RFQs | List with counts (open, quotes received, awaiting your reply, draft), filters by status |
| RFQ detail | Quotes list with sort and tags, compare, Q&A, activity log, edit, extend deadline, close |
| RFQ board (public) | Open RFQs without buyer contact details, category filter, public totals |
| Send a quotation (overlay) | Seller quote with price, quantity, Incoterm, validity, PDF |
| Chats (negotiation) | Thread list with tabs (All, Unread, Offers, Orders), messages, offers, counter offers, accept, files, typing, online state, read state, mute, report, block |
| Counter offer and Accept offer (overlays) | Offer rules, 48 hour validity, accept creating the deal |
| Active negotiations | Summary across threads |
| Request a sample | Free and paid samples, delivery details, status until shipped |
| Notifications | In-app list, counts, email copies by preference |

**Needs from earlier modules.** Login, companies, members and roles (Module 1); products, stores, verification level, certificates, categories (Module 2). A user must have a confirmed email and a company to post an RFQ or quote; a seller needs a published store.

**What Module 3 hands to Module 4.** When an offer is accepted, Module 3 writes a `deals` row holding a frozen copy of the agreed terms and fires one internal event `deal.agreed`. Module 4 turns that into an order, proforma invoice and payment steps. Module 3 stops at the agreement; it moves no money and creates no invoice.

**Left out of Module 3:** orders, payments, invoices, shipment tracking, disputes, writing reviews, trade assurance claims. Buttons for them in the thread (“Invoice”, “Orders” tab) return empty lists until Module 4.

**One rule above all others:** nothing in a thread, quotation or RFQ can change a price, status or counterparty except through the routes in section 6, and each of those checks who is asking, whose side they are on, and whether the current state allows the change.

## 2. Architecture additions

Module 3 adds modules to the existing FastAPI app, one real-time channel built on Postgres, and one storage bucket. It adds no message broker, no Redis and no second server.

**New code modules (under `app/modules/`)**

| Module | Owns |
| --- | --- |
| `rfq` | RFQs, attachments, invites, matching, Q&A, status changes, the public RFQ board |
| `quotes` | Quotations and their versions |
| `threads` | Threads, participants, messages, read state, mute, block |
| `offers` | Offers, counter offers, accept, expiry, the deal snapshot |
| `samples` | Sample requests and their status |
| `notify` | In-app notifications, email outbox, preferences check |
| `realtime` | Event stream (SSE), Postgres LISTEN and NOTIFY, typing and presence |
| `contactguard` | Detection and masking of phone numbers, emails and links in text |

**Real-time delivery without Redis.** Messages are written to Postgres first. Delivery to open screens uses Server-Sent Events (one-way stream from server to browser) plus normal POST calls for sending.

1. The sender calls `POST /v1/threads/{id}/messages` with a client generated id. The API checks the rules, writes the row and, in the same transaction, calls `pg_notify('sd_events', ...)` with only ids (type, thread id, message id, the two company ids). The payload never holds message text.
2. Every API instance keeps one dedicated database connection that runs `LISTEN sd_events`. When a notification arrives, the instance looks at which signed-in users it holds streams for and sends each of them a small event, “message.new thread=... id=...”.
3. The browser receives the event on its open stream `GET /v1/stream`, then fetches the message (or applies the data if the event carries it for small items such as read receipts).
4. If the stream drops, the browser reconnects with `Last-Event-ID`. The server replays every thread event newer than that id from the `messages` and `thread_events` tables, so nothing is lost while a phone is asleep.
5. If a user has no open stream, the notify module sends an in-app notification and, by preference, an email (section 7).

Why this is enough: one Railway instance handles a few thousand open streams; if the service ever runs on several instances, Postgres LISTEN and NOTIFY already reaches all of them. A broker is added only if message volume outgrows this, and the `realtime` module is the single place that would change.

**Stream rules:** one stream per browser tab, at most 3 per user; the server closes a stream when the user’s access token would expire (15 minutes) with a `reauth` event, and the website reconnects with a fresh token; a heartbeat comment every 20 seconds keeps proxies from closing the connection; an instance accepts at most 2,000 streams and answers 503 with `Retry-After` beyond that.

**Typing and online state are not stored.** “Typing” is a short-lived event (`pg_notify`, expires after 5 seconds, sent at most once every 3 seconds per user and thread). “Online” uses a `last_seen_at` column updated at most once a minute while a stream is open; a user counts as online for 2 minutes after the last heartbeat. Only the other company in a shared thread can see it, and a user can turn it off in settings.

**Where each kind of data lives**

| Data | Place | Why |
| --- | --- | --- |
| RFQs, quotations, offers, messages, samples, deals | Postgres, schema `app` | One source of truth with transactions and row locks |
| RFQ and chat attachments | Storage bucket `deal-files` (private, re-checked, random names) | Only the two parties and staff may read |
| Quotation PDFs | Same bucket | Same rules |
| Events for open screens | Postgres NOTIFY, replay from tables | No extra service |
| Email queue | Table `email_outbox`, sent by a Railway cron worker | No queue service; retries are simple rows |
| Rate limit counters | `rate_limits` from Module 1 | Same as before |

**Who can see what**

| Caller | Sees |
| --- | --- |
| Guest | The RFQ board: product, quantity, destination, Incoterm, quote count, closing date. No buyer name, no company, no attachments, no prices if the buyer kept the target private |
| Signed-in store (seller) | RFQs that match its store or that it was invited to, plus the board. The buyer company name and attachments appear only after the store has sent a quotation |
| Buyer company members | Their own RFQs, every quotation on them, all their threads |
| Seller company members | Their own quotations and threads |
| Staff | Threads only when a report is open on them, with each access written to the audit log |

A thread is visible only to members of its two companies. A third company, even one that quoted on the same RFQ, can never see it, and other sellers never see how many or which prices competitors quoted (a buyer sees all quotes; a seller sees only the count).

## 3. Data model

Module 3 adds 20 tables to the `app` schema. Same rules as before: UUID keys (messages use a bigint sequence for fast ordering and replay), `created_at` and `updated_at`, row level security forced, company taken from the caller’s membership, money as `numeric(14,2)` with a currency code.

**RFQs**

| Table | Key columns | Rules |
| --- | --- | --- |
| `rfqs` | id, number (RFQ-2026-00418, from a yearly sequence), buyer\_company\_id, created\_by, status (draft, open, closed, expired, awarded, cancelled), product\_name, category\_id, hs\_code, specs (max 3000), quantity, unit, target\_price, target\_currency, target\_visible, quotes\_due\_at, delivery\_by, sample\_pref (none, free, paid\_ok), incoterm, payment\_terms, dest\_country, dest\_port, packaging\[\], visibility (verified, invited, private\_link), link\_hash, required\_cert\_ids\[\], supplier\_country, min\_supplier\_years, billing\_name, tax\_no (encrypted), billing\_address, invoice\_currency, invoice\_prefs (jsonb), published\_at, closed\_at, awarded\_quote\_id | `quotes_due_at` is in the future at publish and at most 60 days away. `delivery_by` is after `quotes_due_at`. Only `open` RFQs accept quotes. The private link is a random token whose SHA-256 is stored, the token itself is shown once |
| `rfq_attachments` | id, rfq\_id, file\_path, name, mime, size, sha256 | Up to 8 per RFQ, 20 MB each |
| `rfq_invites` | rfq\_id, store\_company\_id, invited\_by | For visibility `invited`, up to 50 stores |
| `rfq_matches` | rfq\_id, store\_company\_id, score, notified\_at | Written at publish by the matcher (section 4). One row per store |
| `rfq_questions` | id, rfq\_id, store\_company\_id, question (max 500), answer (max 1000), answered\_by, answered\_at, is\_public | Seller asks, buyer answers. The Q&A tab shows public answers to the buyer and the asker |
| `rfq_events` | id, rfq\_id, kind, actor\_company\_id, detail (jsonb), created\_at | Append only. Feeds the Activity list on the RFQ page (posted, visible to N stores, quote received, quote revised, deadline extended, closed) |

**Quotations**

| Table | Key columns | Rules |
| --- | --- | --- |
| `quotations` | id, rfq\_id, seller\_company\_id, product\_id (nullable), status (sent, revised, declined, withdrawn, accepted, expired), version, price, currency, qty\_available, unit, incoterm, port, payment\_terms, lead\_time\_days, moq, sample\_policy (free, paid, none), valid\_until, note (max 1000), file\_path | One live quotation per store per RFQ. A revision keeps the row, bumps `version` and writes the old values to the table below |
| `quotation_versions` | quotation\_id, version, price, currency, qty\_available, payment\_terms, lead\_time\_days, valid\_until, changed\_at | Append only. The buyer sees “revised price to USD 905” from this |

**Threads and messages**

| Table | Key columns | Rules |
| --- | --- | --- |
| `threads` | id, kind (rfq, product, sample), rfq\_id, quotation\_id, product\_id, buyer\_company\_id, seller\_company\_id, status (open, deal, closed), last\_message\_id, last\_message\_at, deal\_id | One thread per buyer, seller and RFQ (or product). Unique on those three. A guest or a third company cannot be added |
| `thread_members` | thread\_id, user\_id, company\_id, last\_read\_message\_id, muted, last\_seen\_at | Created when a user first opens or sends in the thread. Unread count = messages after `last_read_message_id` from the other side |
| `messages` | id (bigint), thread\_id, sender\_user\_id, sender\_company\_id, client\_id (uuid), type (text, offer, file, system, sample), body (max 2000), offer\_id, attachment\_id, masked (bool), created\_at, hidden\_at | Unique on (thread\_id, client\_id) so a retry never duplicates. A message is never edited. “Delete” sets `hidden_at` for the sender within 5 minutes and leaves a “message removed” line |
| `thread_attachments` | id, thread\_id, uploader\_user\_id, file\_path, name, mime, size, sha256 | Up to 100 per thread |
| `thread_events` | id (bigint), thread\_id, kind (read, offer\_status, member\_joined), data (jsonb), created\_at | Only for replay of non-message events after a dropped stream. Rows older than 7 days are deleted by a nightly job |
| `blocks` | blocker\_company\_id, blocked\_company\_id, created\_at | Blocking stops new threads and new messages in both directions. Old thread history stays for the record |

**Offers and deals**

| Table | Key columns | Rules |
| --- | --- | --- |
| `offers` | id, thread\_id, from\_company\_id, parent\_offer\_id, price, currency, qty, unit, incoterm, port, payment\_terms, lead\_time\_days, valid\_until, note, status (pending, accepted, countered, expired, withdrawn) | At most one `pending` offer per thread (partial unique index). Counter offer ends the parent as `countered`. Validity 48 hours by default, between 1 hour and 14 days |
| `deals` | id, thread\_id, rfq\_id, quotation\_id, offer\_id, buyer\_company\_id, seller\_company\_id, product\_title, qty, unit, price, currency, incoterm, port, payment\_terms, lead\_time\_days, total, agreed\_at, status (agreed, handed\_over, cancelled) | Written once when an offer is accepted; terms are copied, never edited. Module 4 reads it |

**Samples**

| Table | Key columns | Rules |
| --- | --- | --- |
| `sample_requests` | id, thread\_id, product\_id, type (free, paid), qty, unit, test\_purpose, courier\_mode (store\_arranges\_buyer\_pays, buyer\_arranges, store\_pays), fee\_amount, fee\_currency, note, status (draft, requested, accepted, declined, shipped, delivered, cancelled), courier, tracking\_no, shipped\_at, delivered\_at | Delivery contact (name, phone, address) is in `sample_delivery`, encrypted |
| `sample_delivery` | sample\_request\_id, company\_name, contact\_name, phone\_enc, address\_enc, city, country | Fields are AES-GCM encrypted with the Module 1 keyring. Readable by the seller only after they accept the request, and by staff on a report |

**Notifications**

| Table | Key columns | Rules |
| --- | --- | --- |
| `notifications` | id, user\_id, company\_id, kind, title, body\_short, link, data (jsonb), read\_at, created\_at | Kinds listed in section 7. Kept 90 days |
| `email_outbox` | id, user\_id, template, data (jsonb), status (queued, sent, failed), attempts, send\_after, sent\_at | Worker sends in batches; three tries with growing delay |

`reports` (Module 2) gains target types `thread` and `message`.

**Indexes that matter:** `messages(thread_id, id desc)`, `threads(buyer_company_id, last_message_at desc)` and the same for the seller side, `rfqs(status, category_id, published_at desc)`, `rfq_matches(store_company_id, notified_at desc)`, `quotations(rfq_id, status)`, `notifications(user_id, read_at, created_at desc)`, and the partial unique index on `offers(thread_id) WHERE status = 'pending'`.

**Row level security.** A thread, message, offer or attachment row is readable only when the caller’s company id equals one of the two company ids on the thread. An RFQ is readable by its buyer company, by stores in `rfq_matches` or `rfq_invites`, and by stores holding a quotation on it. These rules are repeated in the database, so a bug in a route cannot expose another company’s data.

## 4. RFQ and quotation lifecycle

Two small state machines drive everything in Module 3. Every change goes through one function per transition, inside one database transaction, with a row lock on the RFQ or thread, so two people clicking at once cannot both win.

*Diagram: Only an accepted offer creates a deal (RFQ and offer states · two lanes)*

RFQ (buyer side)\
Offer (either side, one at a time per thread)\
Draft\
Open\
Awarded · deal created\
Closed · buyer closes\
Expired · deadline passes\
Pending · valid 48 hours\
Accepted\
Deal agreed · goes to orders\
Countered · new Pending\
Expired · time runs out\
publish\
accept\
accept\
copied

An offer withdrawn by its sender also ends the offer, and a closed or expired RFQ stops new quotations but keeps its threads open for the stores that already quoted.

**RFQ rules**

| Change | Who | Allowed when | What happens |
| --- | --- | --- | --- |
| Save draft | Buyer member | Any time before publish | Every field may be incomplete; nothing is visible to sellers |
| Publish | Buyer owner, admin, sales | All required fields valid, email confirmed, company has a name | Status `open`, number assigned, matcher runs, notifications queued, event `rfq.published` |
| Edit | Buyer | `open` and no quotation yet: any field. With quotations: only deadline, delivery date, specs text and attachments | Every edit after the first quote is written to `rfq_events` and each quoting store gets a notification |
| Extend deadline | Buyer | `open`, new date later than the old one and within 60 days of publish | Event and notifications |
| Close | Buyer | `open` | Status `closed`; threads stay open |
| Expire | Job (every 10 minutes) | `quotes_due_at` has passed | Status `expired`; buyer notified |
| Award | System | An offer on the RFQ’s threads is accepted | Status `awarded`, `awarded_quote_id` set; other threads stay open until the buyer closes them, the buyer is shown “Close other quotes?” |
| Cancel | Buyer | Draft, or `open` with no quotations | Status `cancelled`, hidden from the board |

**Matching (runs once at publish, and again when the buyer widens the requirements)**

1. Start from stores with status `published`, company not suspended, at least one published product.
2. Keep stores with a product in the RFQ’s category or a child category.
3. If visibility is `verified`, keep Level 2 and above. If `invited`, only the invited stores. If `private_link`, nobody is matched; only people with the link can see and quote.
4. Apply the buyer’s requirements: supplier country, required certificates (each must be a `checked`, not expired certificate on the store), minimum years on Saudaro.
5. Score (for ordering only): category match, certificate match, verification level, response rate; never payment.
6. Write `rfq_matches` and queue one notification per matched store (a store receives at most 20 new-RFQ notifications a day; the rest go into a daily digest).

The step 4 form shows “About 18 matching verified stores will be notified”; this uses the same function through `POST /v1/rfqs/match-preview`, which returns only a count (never store names), so a buyer cannot read the seller list.

**Quotation rules**

| Change | Who | Allowed when | What happens |
| --- | --- | --- | --- |
| Send | Seller owner, admin, sales | RFQ `open`, seller store is a match or invited (or has the private link), no live quotation by this store | Quotation `sent`, a thread is created or reused, a system message “Quotation sent” and an offer message with the price appear in the thread, the buyer is notified |
| Revise | Same seller | Quotation `sent` or `revised`, RFQ `open` | Version +1, old values saved, offer message “revised price”, buyer notified |
| Withdraw | Same seller | Not accepted | Status `withdrawn`, thread stays |
| Expire | Job | `valid_until` passed | Status `expired` |
| Accept | Buyer | Quotation live, RFQ `open` | Same as accepting the offer made from this quotation (section 5) |

Price, quantity and Incoterm on a quotation are checked against the RFQ: the currency must be a supported one, quantity above zero and not above 100 times the RFQ quantity, and the Incoterm one of the 11 codes. A price far from the target is allowed (the buyer decides), but a quotation more than 50 times above or below the target is blocked as likely mistyped with `QUOTE_OUT_OF_RANGE`, and the seller can resend after confirming.

## 5. Negotiation thread

The thread is the one place where a buyer and a seller talk, send offers and share files. It keeps the full record of the deal, which is why messages are never edited. Each thread belongs to exactly two companies; every user of those companies can read it, and each user has their own read state.

**Message types**

| Type | Shown as | Created by | Notes |
| --- | --- | --- | --- |
| `text` | Chat bubble | Any member of either company | Up to 2,000 characters, plain text, tags stripped, passes the contact guard |
| `offer` | Offer card with Accept and Counter buttons while pending | Offers module only | The card reads its numbers from the `offers` row, never from the message body |
| `file` | File card with name, type and size, download button | Upload route | Up to 20 MB, checked like all uploads (backend doc Module 2, section 7) |
| `system` | Centred grey line | Server | “Quotation sent”, “Offer accepted”, “Sample shipped”, “Deadline extended” |
| `sample` | Sample card with status | Samples module only | Updates in place as the status changes |

**Sending a message (rules in order)**

1. The caller is a member of one of the two companies and the thread is not closed.
2. Neither company has blocked the other.
3. The text is cleaned (tags removed, spaces trimmed, 1 to 2,000 characters) and passes the contact guard (below).
4. The `client_id` was not used before in this thread. If it was, the original message is returned with 200, so a retry after a dropped connection never creates a copy.
5. The row is written, `threads.last_message_id` is updated, and the event is sent (section 2). All of this is one transaction.

**Contact guard.** The platform record is the product, so contact details are held back until a deal exists.

- Before a deal is agreed, the guard looks for email addresses, phone numbers (found with `phonenumbers`, which understands formats from every country), links, and words such as “whatsapp”, “wechat” or “telegram” followed by digits.
- A message that contains them is stored with those parts replaced by “\[contact hidden until the deal is agreed\]”, `masked` is set, and the sender gets a warning in the response so the website can show “Keep contact details on Saudaro until the deal is agreed”. The original text is kept only for staff, for abuse review, and is deleted after 30 days.
- After the first accepted offer (thread status `deal`) the guard is relaxed for phone numbers and emails between the two parties, because they need them to arrange shipping; links to other sites stay masked.
- Detection is a helper, not a promise. It is turned on and off per environment and its patterns are reviewed monthly.

**Reading and unread.** `POST /v1/threads/{id}/read` with the id of the last seen message sets `last_read_message_id` for that user, and sends a `thread.read` event so the other side can show a tick. The thread list shows the unread count (messages from the other company after that id). A message counts as read by the other company when any member of that company has read it.

**Ordering and paging.** Messages are ordered by their bigint id. The first request returns the newest 30; scrolling up asks for `before=<id>`; the stream and replay use `after=<id>`. No page numbers.

**Offers**

| Rule | Detail |
| --- | --- |
| What an offer holds | Price, currency, quantity, unit, Incoterm, port, payment terms, lead time in days, validity, short note. The numbers shown in the card and the deal come from this row only |
| Who can send | Either company in the thread, only when there is no pending offer, or when replying to the pending offer from the other side (a counter) |
| First offer | A quotation creates the first offer in its thread. In a product thread (no RFQ) the buyer may start with an offer too |
| Counter | Allowed only on a pending offer from the other company. The parent becomes `countered` and the new offer becomes `pending`, both in one transaction |
| Validity | Default 48 hours from creation. A job marks offers `expired` every 5 minutes. An expired offer cannot be accepted or countered; either side sends a new one |
| Withdraw | The sender may withdraw their own pending offer |
| Accept | The other company accepts the pending, unexpired offer. The caller must be an owner, admin or sales member |
| Fields a counter may change | Price, quantity, Incoterm, port, payment terms, lead time, validity, note. The product and the RFQ cannot change |

**Accepting an offer.**

1. The request carries an `Idempotency-Key`, and a hash of the numbers the user saw (`offer_hash`), so “Accept USD 905” can only accept exactly that offer. If the offer changed in the meantime the server answers 409 `OFFER_CHANGED` and the screen reloads the new offer.
2. The thread row is locked. The offer must be `pending` and not expired, and the caller must be on the receiving side.
3. The offer becomes `accepted`; a `deals` row is written with a frozen copy of the terms and the total (price times quantity, rounded to 2 decimals on the server); the thread becomes `deal`; the quotation becomes `accepted`; the RFQ becomes `awarded` if it came from an RFQ.
4. A system message “Offer accepted: USD 905 / MT, 100 MT” is added and both companies are notified.
5. One internal event `deal.agreed` is queued for Module 4, in the same transaction (an outbox row), so a crash cannot lose it or send it twice.

The “Accept offer” overlay says “You and the seller can still agree changes in the chat before payment starts”; that means further offers can be made in a `deal` thread. A new accepted offer after the first updates the same deal only while Module 4 has not started payment (Module 4 sets `deals.status = handed_over` and from then on terms are locked).

**Mute, block, report**

- Mute: per user, stops notifications from the thread, does not change delivery.
- Block: per company. The blocked company can still read the old thread but cannot send; new threads and quotations from them are refused with `BLOCKED`.
- Report: `POST /v1/reports` with `target_type` thread or message. Staff can then read the thread; each read is audit logged. The reporter and the reported company are not told who else was notified.

**Samples in the thread.** A sample request creates (or reuses) a thread of kind `sample` or the existing RFQ thread, adds a sample card message, and follows the status: requested, accepted (the seller sees the delivery details only now), shipped (tracking number added), delivered, declined. The “Turn the sample thread into an order” button is an offer from the buyer with the sample thread as its source.

## 6. API reference

All routes are under `/v1`, return JSON, use the standard error envelope, and need a signed-in user unless marked Guest. Calls that create something accept an `Idempotency-Key` header (a UUID); sending the same key again within 24 hours returns the first result. Company comes from the membership, never from the request. A resource of another company returns 404.

**RFQs: buyer**

| Method and URL | Body or query | Returns | Errors |
| --- | --- | --- | --- |
| `POST /v1/rfqs` | Any subset of RFQ fields (draft) | 201 draft RFQ with id | 422, 403 |
| `GET /v1/rfqs` | `status` (all, open, quotes\_received, draft, closed), `q`, `cursor` | List with counts per status, quote count, closing date, status | 422 |
| `GET /v1/rfqs/{id}` | none | RFQ with all fields, attachments, quote count, activity events | 404 |
| `PATCH /v1/rfqs/{id}` | Changed fields | Updated RFQ | 404, 409 `RFQ_LOCKED_FIELD`, 422 |
| `POST /v1/rfqs/{id}/attachments` | multipart `file` | 201 attachment | 413, 415, 409 `ATTACHMENT_LIMIT` |
| `DELETE /v1/rfqs/{id}/attachments/{aid}` | none | 204 | 404 |
| `POST /v1/rfqs/match-preview` | Draft fields that affect matching | `{count}` only | 422 |
| `POST /v1/rfqs/{id}/publish` | none | RFQ with status open and number, plus the private link once if visibility is private\_link | 422 `RFQ_INCOMPLETE` (lists fields), 409 |
| `POST /v1/rfqs/{id}/invites` | `{store_ids[]}` up to 50 | Invites | 422, 404 |
| `POST /v1/rfqs/{id}/extend` | `{quotes_due_at}` | RFQ | 409 `RFQ_NOT_OPEN`, 422 |
| `POST /v1/rfqs/{id}/close` and `/cancel` | none | RFQ | 409 |
| `GET /v1/rfqs/{id}/quotes` | `sort` (price, lead\_time, rating, newest), `verified`, `cursor` | Quotes with store card (name, city, rating, level), price, Incoterm, lead time, payment terms, MOQ, sample policy, tags computed on the server (lowest price, fastest, top rated) | 404 |
| `GET /v1/rfqs/{id}/compare` | `quote_ids` up to 5 | Side-by-side payload: terms, certificates, documents, response and on-time rates | 422, 404 |
| `GET /v1/rfqs/{id}/questions` | none | Q&A | 404 |
| `POST /v1/rfqs/{id}/questions/{qid}/answer` | `{answer, is_public}` | Question | 404, 409 |
| `POST /v1/rfqs/{id}/request-details` | `{quote_ids[], message}` | 204, a message in each thread | 404, 422 |

**RFQ board and seller side**

| Method and URL | Body or query | Returns | Errors |
| --- | --- | --- | --- |
| `GET /v1/board` | Guest. `category`, `country`, `incoterm`, `cursor` | Open RFQs, public fields only (number, product, quantity, destination, Incoterm, quote count, closing date) and public totals (open today, countries asking, total requested value band, median time to first quote) | 422 |
| `GET /v1/board/{number}` | Guest sees public fields. Seller with a store sees the full RFQ | RFQ, with buyer name and attachments only once the store has quoted | 404 |
| `GET /v1/rfqs/for-me` | `status` (new, quoted, all), `cursor` | RFQs matched to or inviting the caller’s store | 403 `NO_STORE` |
| `GET /v1/rfqs/link/{token}` | none | RFQ for a private link | 404 |
| `POST /v1/rfqs/{id}/questions` | `{question}` | 201 question | 409 `RFQ_NOT_OPEN`, 429 |
| `POST /v1/rfqs/{id}/quotes` | `{price, currency, qty_available, unit, incoterm, port, payment_terms, lead_time_days, moq, sample_policy, valid_until, note, product_id?}` | 201 quotation, thread id | 409 `QUOTE_EXISTS`, 409 `RFQ_NOT_OPEN`, 403 `NOT_MATCHED`, 422 `QUOTE_OUT_OF_RANGE` |
| `POST /v1/quotes/{id}/file` | multipart PDF up to 10 MB | Quotation with file | 413, 415 |
| `PATCH /v1/quotes/{id}` | Changed fields | Quotation with new version | 404, 409 |
| `POST /v1/quotes/{id}/withdraw` | none | Quotation | 409 |

**Threads and messages**

| Method and URL | Body or query | Returns | Errors |
| --- | --- | --- | --- |
| `GET /v1/threads` | `tab` (all, unread, offers, orders), `q`, `cursor` | Threads: other company, last message preview, time, unread count, pending offer summary, RFQ number | 422 |
| `GET /v1/threads/{id}` | none | Thread header, deal info panel data (last price, terms, validity, price history, documents), online state of the other side | 404 |
| `POST /v1/threads` | `{product_id}` or `{store_id, rfq_id}` | The existing or a new thread | 403 `BLOCKED`, 404 |
| `GET /v1/threads/{id}/messages` | `before`, `after`, `limit` (1 to 50) | Messages in order, with offer data embedded for offer messages | 404 |
| `POST /v1/threads/{id}/messages` | `{client_id, type: text, body}` | 201 message (and `masked_warning: true` if the guard changed it) | 403 `BLOCKED`, 409 `THREAD_CLOSED`, 422, 429 |
| `POST /v1/threads/{id}/files` | multipart `file`, `client_id` | 201 file message | 413, 415, 409 `ATTACHMENT_LIMIT` |
| `GET /v1/threads/{id}/files/{fid}/link` | none | `{url, expires_in: 60}` | 404 |
| `DELETE /v1/threads/{id}/messages/{mid}` | none | 204 (own message within 5 minutes) | 403, 409 `TOO_LATE` |
| `POST /v1/threads/{id}/read` | `{last_message_id}` | 204 | 404 |
| `POST /v1/threads/{id}/typing` | none | 204 (at most one per 3 seconds) | 429 |
| `PUT /v1/threads/{id}/mute` and `DELETE` | none | 204 | 404 |
| `PUT /v1/companies/{id}/block` and `DELETE` | none | 204 | 404 |

**Offers**

| Method and URL | Body | Returns | Errors |
| --- | --- | --- | --- |
| `POST /v1/threads/{id}/offers` | `{price, currency, qty, unit, incoterm, port, payment_terms, lead_time_days, valid_hours, note}` | 201 offer message. When a pending offer from the other side exists it is a counter | 409 `OFFER_PENDING_OWN`, 409 `THREAD_CLOSED`, 422 |
| `POST /v1/offers/{id}/accept` | `{offer_hash}` and `Idempotency-Key` | Deal | 409 `OFFER_CHANGED`, 409 `OFFER_EXPIRED`, 403 `NOT_RECEIVER`, 404 |
| `POST /v1/offers/{id}/withdraw` | none | Offer | 403, 409 |
| `GET /v1/threads/{id}/offers` | none | Price history for the deal panel | 404 |
| `GET /v1/deals/{id}` | none | Deal terms and status | 404 |
| `GET /v1/negotiations` | none | Active negotiations: counts (active, awaiting your reply), best offer per product, rows for the table | none |

**Samples**

| Method and URL | Body | Returns | Errors |
| --- | --- | --- | --- |
| `POST /v1/samples` | `{product_id, type, qty, unit, test_purpose, courier_mode, delivery: {company, contact, phone, address, city, country}, note, draft?}` | 201 sample request and its thread id | 422, 409 `SAMPLE_NOT_OFFERED`, 429 |
| `GET /v1/samples` | `status`, `cursor` | Own requests (buyer) or received requests (seller) | none |
| `GET /v1/samples/{id}` | none | Request. Seller sees delivery details only after accepting | 404 |
| `POST /v1/samples/{id}/accept` and `/decline` | `{reason?}` | Request | 403, 409 |
| `POST /v1/samples/{id}/ship` | `{courier, tracking_no}` | Request | 403, 409 |
| `POST /v1/samples/{id}/delivered` | none | Request (buyer confirms) | 403, 409 |
| `POST /v1/samples/{id}/cancel` | none | Request | 403, 409 |

**Real-time and notifications**

| Method and URL | Body or query | Returns | Errors |
| --- | --- | --- | --- |
| `GET /v1/stream` | `Last-Event-ID` header | Server-Sent Events: `message.new`, `offer.updated`, `thread.read`, `typing`, `presence`, `notification.new`, `rfq.quote_received`, `reauth` | 401, 503 |
| `GET /v1/notifications` | `unread`, `cursor` | List and unread count | none |
| `POST /v1/notifications/read` | `{ids[]}` or `{all: true}` | 204 | none |
| `GET /v1/me/unread` | none | `{notifications, threads, rfqs_awaiting}` for the header badges | none |

**New error codes**

| Code | HTTP | Meaning |
| --- | --- | --- |
| `RFQ_INCOMPLETE` | 422 | Required fields missing at publish; `field_errors` names them |
| `RFQ_NOT_OPEN` | 409 | The RFQ is not open for this change |
| `RFQ_LOCKED_FIELD` | 409 | The field cannot change after quotations arrived |
| `NOT_MATCHED` | 403 | The store is not matched to or invited to this RFQ |
| `NO_STORE` | 403 | The company has no published store |
| `QUOTE_EXISTS` | 409 | The store already has a live quotation (revise it instead) |
| `QUOTE_OUT_OF_RANGE` | 422 | Price or quantity far outside the RFQ; resend with `confirm: true` |
| `OFFER_PENDING_OWN` | 409 | The caller already has a pending offer |
| `OFFER_CHANGED`, `OFFER_EXPIRED` | 409 | The offer is not what the user saw, or its time ran out |
| `NOT_RECEIVER` | 403 | Only the receiving company can accept |
| `THREAD_CLOSED` | 409 | The thread no longer accepts messages |
| `BLOCKED` | 403 | One company blocked the other |
| `TOO_LATE` | 409 | The five minute delete window has passed |
| `ATTACHMENT_LIMIT` | 409 | Too many files on the RFQ or thread |
| `SAMPLE_NOT_OFFERED` | 409 | The product does not offer samples |

## 7. Notifications, email and background jobs

One function, `notify(user_ids, kind, data)`, is the only way Module 3 tells people about things. It checks the person’s preferences (Module 1 `notification_preferences`), writes the in-app row, sends a live event if a stream is open, and adds an `email_outbox` row when the preference and the kind call for an email. Nothing sends email directly from a route.

**Notification kinds**

| Kind | To | Email by default | Text on the card |
| --- | --- | --- | --- |
| `rfq.matched` | Matched store members (owner, admin, sales) | Yes, capped at 20 a day then a digest | “New RFQ: Basmati rice 1121, 100 MT” |
| `rfq.invited` | Invited store | Yes | “You were invited to quote” |
| `rfq.quote_received` | Buyer members | Yes | “New quotation from Al Noor Rice Mills” |
| `rfq.quote_revised` | Buyer members | No | “Al Noor Rice Mills revised price to USD 905” |
| `rfq.edited`, `rfq.extended`, `rfq.closed` | Stores that quoted | No | “The buyer changed the deadline” |
| `rfq.expiring` | Buyer | Yes, 24 hours before | “Your RFQ closes tomorrow” |
| `rfq.expired` | Buyer | Yes | “Your RFQ closed with 5 quotations” |
| `rfq.question` and `rfq.answer` | Buyer and asking store | No | “A store asked a question” |
| `thread.message` | Other company’s members who are not online | Yes, after 10 minutes unread, one email per thread | “New message from Al Noor Rice Mills” |
| `offer.received` | Other company | Yes | “Offer: USD 905 / MT” |
| `offer.expiring` | Receiver | Yes, 6 hours before | “The offer ends today” |
| `offer.accepted` | Both companies | Yes | “Offer accepted, deal created” |
| `sample.requested`, `sample.accepted`, `sample.declined`, `sample.shipped`, `sample.delivered` | The other company | Yes | “Sample shipped, tracking added” |

The notification page in Module 1 shows channels called WhatsApp, SMS and quiet hours; Module 3 supports in-app and email only (WhatsApp and SMS were removed from scope with the phone verification decision). Quiet hours apply to email only, in the user’s time zone.

**Email rules**

- Sent through Resend or Brevo with a Jinja2 template per kind; every email is short, has one button that opens the page, and never includes message text, prices of other companies, attachments or contact details. It says “New message from Al Noor Rice Mills” and nothing more.
- A “Manage notifications” link and a one click unsubscribe header (`List-Unsubscribe`) are in every email except security mail.
- The worker (Railway cron, every minute) takes up to 100 queued rows, sends them, marks them `sent`, and retries failures after 1, 5 and 30 minutes before marking `failed`. Sending the same row twice is prevented by a status update under a row lock.

**Background jobs (Railway cron, each is idempotent)**

| Job | Schedule | What it does |
| --- | --- | --- |
| `expire_rfqs` | Every 10 minutes | `open` RFQs past `quotes_due_at` become `expired`; sends `rfq.expired`, marks quotations `expired` |
| `expire_offers` | Every 5 minutes | Pending offers past `valid_until` become `expired`; adds a system message |
| `expiry_reminders` | Hourly | Sends `rfq.expiring` and `offer.expiring` once per item |
| `send_emails` | Every minute | Email worker above |
| `unread_email_check` | Every 5 minutes | Finds threads with an unread message older than 10 minutes and queues one email |
| `rfq_digest` | Daily 06:00 UTC | One email per store with the RFQs that did not fit the daily cap |
| `cleanup_thread_events` | Nightly | Deletes `thread_events` older than 7 days and masked original text older than 30 days |
| `cleanup_orphan_files` | Nightly | Removes stored files without a row after 24 hours |
| `outbox_dispatch` | Every minute | Hands `deal.agreed` outbox rows to Module 4 handlers once |

Each job takes a Postgres advisory lock by its name, so two overlapping runs cannot work on the same rows. Each logs the number of rows it changed; a job that fails three times in a row sends an alert to the engineering email.

## 8. Libraries and how to use them

Modules 1 and 2 libraries stay. Module 3 adds only what the new work needs.

| Library | Used for | How it is used here |
| --- | --- | --- |
| `sse-starlette` | The event stream | `EventSourceResponse(generator)` returns `GET /v1/stream`; the generator yields events with `id`, `event` and `data`, and sends a heartbeat every 20 seconds |
| `asyncpg` (already present) | LISTEN and NOTIFY | One dedicated connection per instance: `await conn.add_listener('sd_events', handler)`. The handler pushes into per-user `asyncio.Queue` objects (bounded, 100 items; a slow client that fills its queue is disconnected and replays on reconnect) |
| `phonenumbers` | Find phone numbers in free text | `PhoneNumberMatcher(text, region)` with the sender’s country as the default region; each match is replaced by the hidden text |
| `nh3` (from Module 2) | Strip HTML from message, quote and RFQ text | `nh3.clean(text, tags=set())` then trim and collapse spaces |
| `filetype` and `pikepdf` (Module 2) | Upload checks for PDF, JPG, PNG | Same steps as Module 2, section 7 |
| `openpyxl` | Check XLSX attachments safely | Open in read-only mode with `keep_vba=False` to confirm the file is a valid workbook with no macros; nothing is evaluated or converted |
| `secrets` (standard library) | Private RFQ link tokens | `secrets.token_urlsafe(32)`, only the SHA-256 is stored |
| `Jinja2` and Resend or Brevo client (Module 1) | Email templates and sending | One template per notification kind, plain text and HTML |
| `zoneinfo` (standard library) | Quiet hours and deadlines in the user’s time zone | All times are stored in UTC and converted on display |
| `pycountry` (Module 2) | Country and port checks | Destination country codes |
| `tenacity` | Retries for email sending | `@retry(wait=wait_exponential(...), stop=stop_after_attempt(3))` around the provider call, outside any database transaction |
| `itsdangerous` (Module 2) | Signed cursors | Thread and message cursors |
| `hypothesis` (dev) | Property tests for offers | Random sequences of send, counter, accept and expire must never leave two pending offers or an accepted offer with a changed price |
| `locust` (dev) | Load test of the stream | 2,000 open streams and 50 messages a second |

**Postgres features used**

- `pg_notify` inside the same transaction as the write, so a rolled back write never sends an event.
- Partial unique index for one pending offer per thread.
- `SELECT ... FOR UPDATE` on the thread row for send, counter and accept; `FOR UPDATE SKIP LOCKED` in the email worker.
- A yearly sequence for RFQ numbers: `nextval('rfq_seq_2026')` formatted as `RFQ-2026-00418`, created by a migration each December.
- Advisory locks by job name.
- Generated column `total = price * qty` is not used for deals; the total is calculated once on the server and stored, so rounding cannot differ later.

**Pattern: accept an offer**

```python
async def accept_offer(db, caller, offer_id, offer_hash, idem_key):
    async with db.begin():
        offer = await db.get(Offer, offer_id)
        thread = await db.execute(
            select(Thread).where(Thread.id == offer.thread_id).with_for_update()
        )
        thread = thread.scalar_one()
        require_member(caller, thread)
        if offer.from_company_id == caller.company_id:
            raise ApiError('NOT_RECEIVER', 403)
        if offer.status != 'pending':
            raise ApiError('OFFER_CHANGED', 409)
        if offer.valid_until <= now():
            raise ApiError('OFFER_EXPIRED', 409)
        if offer_hash != offer.terms_hash():
            raise ApiError('OFFER_CHANGED', 409)
        offer.status = 'accepted'
        deal = make_deal(thread, offer)  # copies terms, computes total
        thread.status = 'deal'
        await add_system_message(db, thread, 'Offer accepted')
        await add_outbox(db, 'deal.agreed', deal.id)
        await notify_both(db, thread, 'offer.accepted')
        await audit(db, caller, 'offer.accepted', offer.id)
    return deal
```

The route calls this once per `Idempotency-Key`; a repeat returns the stored deal.

## 9. Security and data protection

Module 3 holds the most private data on the platform: prices, terms, private conversations, delivery addresses and files. A leak here costs a company its negotiating position, so each risk below has its own control and its own test.

| Threat | Control |
| --- | --- |
| Reading another company’s thread, offer, quote or file | Company from membership; every query filters by the two company ids on the thread; foreign ids return 404; row level security repeats the rule; files are served only through 60 second signed links created after the same check |
| A competing seller learns other sellers’ prices | Sellers see only the count of quotations. The quotes list route is buyer only. Public RFQ pages never show quotation data |
| Sellers or buyers move the deal off the platform | Contact guard before a deal exists (section 5); buyer contact details are hidden from sellers until they quote and never include phone or email; the website keeps the “keep payments and documents on Saudaro” reminder |
| Tampering with price after agreement | Offers are never edited. The deal copies terms once and is read only. Accept needs `offer_hash`, so the user accepts exactly the numbers shown. Server calculates totals |
| Double accept, double submit, replays | Row lock on the thread, partial unique index on pending offers, `Idempotency-Key`, unique `client_id` per message |
| Race: offer changes while a user is accepting | `OFFER_CHANGED` 409 and the screen reloads the offer |
| Spam RFQs and spam quotes | Limits in section 10; new companies (first 7 days) may post 3 RFQs and 10 quotations a day; a buyer whose RFQs are reported three times by different stores is paused for review; a seller reported for off-platform contact three times is flagged |
| Harassment | Block per company, report, mute; staff can read a reported thread (audit logged) and suspend a company; messages cannot contain HTML or links before a deal |
| Private link guessed or leaked | 256-bit random token, only its hash stored, the RFQ page with the link is not indexed and not listed on the board; the buyer can rotate the link (the old one stops working) |
| Malicious files | Same pipeline as Module 2 (content type check, size, PDF inspection, XLSX opened read only and macros refused, random names, download only, `nosniff`) |
| Delivery addresses and phones for samples | AES-256-GCM with AAD (table, column, row id), shown to the seller only after the request is accepted, hidden again 90 days after delivery, never in logs, emails or notifications |
| Stream hijack | The stream needs the same session as other routes; each event is checked against the user’s companies before it is sent; a user can only receive events of threads they belong to; stream ends when the access token ends |
| Leaking data through events | Events carry ids and types only, never text, prices or names |
| Enumeration of RFQ numbers | Numbers are shown, but the board route returns only public fields; the full RFQ needs a match, an invite, the link or ownership, otherwise 404 |
| Data left behind | Hidden messages keep text for staff for 30 days, then the text is blanked; closed accounts keep deals for 7 years for legal record in an archive table without messages; the archive window is a setting |
| Staff misuse | Thread access only with an open report; every access in the audit log with the reason; no export; second person approval to read threads older than 90 days |
| Email phishing and leaks | Emails never contain text, prices or files; all links go to the website’s own domain; SPF, DKIM and DMARC are set on the sending domain |

**What is logged (audit log, append only):** `rfq.published`, `rfq.closed`, `quote.sent`, `quote.revised`, `offer.sent`, `offer.countered`, `offer.accepted`, `deal.created`, `thread.read_by_staff`, `file.link_created`, `sample.accepted`, `sample.delivery_viewed`, `company.blocked`, `report.created`. Message text is never written to logs.

**Rate limits (Postgres `rate_limits`)**

| Action | Limit |
| --- | --- |
| Create RFQ | 10 a day per company (3 in the first 7 days) |
| Publish RFQ | 10 a day per company |
| Send quotation | 50 a day per store (10 in the first 7 days) |
| Messages | 30 a minute and 600 an hour per user; 10 a minute per thread for a user with no earlier reply from the other side |
| Offers and counters | 20 an hour per thread |
| File uploads | 30 an hour per user |
| Questions on RFQs | 10 a day per store |
| Typing events | 1 every 3 seconds per thread |
| Stream connections | 3 per user, 10 reconnects a minute per user |
| Match preview | 30 an hour per user |
| Board (guest) | 60 requests a minute per IP, 5 pages per query |
| Sample requests | 10 a day per buyer, 3 open to the same store |

**Known risks that remain**

- A determined pair of parties can swap contact details in spelled-out or disguised forms (“nine eight three...”). The guard reduces casual leakage; it cannot stop a determined user. Trade assurance in Module 4 is what makes staying on the platform worth it.
- A seller can send a quotation that looks fine and is not honoured; the deal passport and reviews are the answer, and verification level is shown on every quote.
- Without a malware scanner, attachments are download only; scanning is the first upgrade (same plug point as Module 2).

## 10. Limits, roles and boundaries

**Input limits**

| Field | Limit |
| --- | --- |
| RFQ product name | 3 to 140 characters |
| RFQ specifications | 3,000 characters |
| RFQ quantity | Greater than 0, up to 12 digits and 3 decimals |
| Target price | Greater than 0, 2 decimals |
| Quotes due | Later than now, at most 60 days after publish |
| Delivery by | After the quotes due date, at most 2 years ahead |
| RFQ attachments | 8 files, 20 MB each, types PDF, JPG, PNG, XLSX |
| Invited stores | 50 |
| Required certificates | 6 |
| Quotation note | 1,000 characters; PDF up to 10 MB |
| Quotation validity | At least 1 hour and at most 90 days |
| Message text | 1 to 2,000 characters |
| Offer note | 500 characters |
| Offer validity | 1 hour to 14 days (default 48 hours) |
| Thread files | 100 per thread, 20 MB each |
| Question and answer on an RFQ | 500 and 1,000 characters |
| Sample quantity | Greater than 0 and up to the store’s maximum |
| Sample note | 500 characters |
| Open RFQs per company | 50 |
| Open threads per company | 2,000 |
| JSON request body | 256 KB (uploads follow their own limits) |

**Who can do what**

| Action | Viewer | Sales | Admin | Owner |
| --- | --- | --- | --- | --- |
| Read own company’s RFQs, quotes, threads | yes | yes | yes | yes |
| Create and edit RFQ drafts | no | yes | yes | yes |
| Publish, extend, close an RFQ | no | yes | yes | yes |
| Send and revise quotations | no | yes | yes | yes |
| Send messages and files | no | yes | yes | yes |
| Send and counter offers | no | yes | yes | yes |
| Accept an offer | no | no | yes | yes |
| Request and manage samples | no | yes | yes | yes |
| Mute a thread (own) | yes | yes | yes | yes |
| Block a company, report | no | no | yes | yes |
| Change invoice and billing data on an RFQ | no | no | yes | yes |

A store member can only act for a published store; a buyer needs a company of kind importer or both. Accepting an offer is limited to admin and owner because it starts a binding deal, even though sales members negotiate.

**Hard boundaries**

- Messages, offers, deals and quotations are never edited or deleted by users. The only exceptions are the sender’s own message within 5 minutes (hidden, not erased) and a withdrawn offer or quotation (status change).
- A deal’s terms never change after creation; further changes are a new offer and, before payment starts, an update to the same deal by an accepted offer.
- A buyer cannot see another buyer’s RFQ; a seller cannot see another seller’s quotation; no company can list the stores matched to an RFQ.
- An RFQ with a quotation cannot be deleted, only closed.
- No Module 3 route moves money, creates an invoice or ships goods.
- Contact details, delivery details and files are never sent in events, emails or logs.
- Public (guest) pages never receive a buyer name, an attachment or a price the buyer kept private.
- A suspended company cannot create RFQs, quotations, offers or messages, and its existing threads become read only for the other side to keep the record.

## 11. Build order, tests and definition of done

**Build order (each step is tested before the next starts)**

| Step | Work | Done when |
| --- | --- | --- |
| 1 | Migrations for all tables, indexes, RLS, RFQ number sequence, outbox, `notify()` and `email_outbox` | Fresh database builds; RLS tests pass |
| 2 | RFQ drafts, attachments, publish rules, edit and extend and close, expiry job | A buyer can draft and publish; invalid data refused with field errors |
| 3 | Matcher and `match-preview`, board for guests, `rfqs/for-me`, private link | Matching tests with seeded stores; guest board shows only public fields |
| 4 | Quotations: send, revise, withdraw, file, versions, Q&A | One live quotation per store; revisions keep history |
| 5 | Threads and messages: create, send, list, read state, mute, block, files, contact guard | Retry with the same `client_id` makes one message; masked text tests pass |
| 6 | Offers: send, counter, withdraw, expire, accept with lock and hash, deal and outbox | Property tests pass: never two pending offers; an accepted price never changes |
| 7 | Real-time stream: LISTEN and NOTIFY, per user queues, replay, typing, presence, reauth | 2,000 streams and 50 messages a second hold; dropped stream replays missed events |
| 8 | Notifications, email worker, digests, reminder jobs | Each kind creates one card and at most one email; unsubscribe works |
| 9 | Samples: request, accept, ship, delivered, encrypted delivery data | Delivery details hidden until accept; hidden again after 90 days |
| 10 | Compare endpoint for quotes, negotiations summary, unread badge counts | Numbers match the screens in the design |
| 11 | Reports and staff thread access, audit events, security pass, load test, backup restore test | Checklist below is green |

**Test plan**

| Kind | What is covered |
| --- | --- |
| Unit | RFQ and quote validators, state transitions, offer hash, total calculation and rounding, contact guard patterns, cursor handling, notification preference rules |
| Database | Row level security: a third company cannot read any thread, message, offer, quote or file; a seller cannot read another seller’s quote; partial unique index blocks a second pending offer |
| API | Every route: success, validation error, 401, 403, 404, 409, 429; guest board field list test |
| Concurrency | Two accepts at once, accept while a counter arrives, two sends with one `client_id`, two publishes; only one wins each time |
| Property | Random sequences of offer actions with `hypothesis` keep all invariants |
| Real-time | Event order, replay after disconnect, reauth at token expiry, a slow client is dropped without harming others, no event reaches a user outside the thread |
| Security | Id guessing across all routes, private link guessing, file link for a foreign thread, contact details in every email template, HTML and script in all text fields, SQL payloads in search and filters |
| Jobs | Each job twice in a row, overlapping runs blocked by the advisory lock, failed email retried |
| Load | 2,000 open streams, 50 messages a second, 200 users browsing the board; p95 under 300 ms for reads, under 500 ms for writes |
| Contract | OpenAPI file regenerated; the frontend client is built from it so a changed field breaks the website build |

**Definition of done for Module 3**

- [ ] Every route in section 6 exists, is in the OpenAPI file and has a test for each error code listed.
- [ ] A company cannot read or change anything that belongs to another company (tested on every route and in the database).
- [ ] No pending offer can exist twice, no accepted offer can change, and a deal is written exactly once per accepted offer.
- [ ] A sent message appears on the other side within 1 second on a normal connection and is never lost on reconnect.
- [ ] Contact guard, rate limits and block work and are covered by tests.
- [ ] Emails and events contain no message text, price, file or contact detail.
- [ ] All jobs run on Railway cron, are safe to run twice, and report failures.
- [ ] Delivery details are encrypted and visible only to the right company at the right time.
- [ ] `ruff`, `mypy`, `pip-audit`, `bandit` and `gitleaks` pass in CI.
- [ ] A backup restore was tested, including threads and files.

**Hand over to Module 4.** The `deal.agreed` outbox event and the read only `deals` row are the only link. Module 4 creates the order, proforma invoice, payment steps, tracking and disputes from them, and sets `deals.status = handed_over` so the terms lock. Nothing in Module 3 has to change when Module 4 is added.
