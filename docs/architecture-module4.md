# SAUDARO Backend Architecture: Module 4 (Orders, Payments and Disputes)

Dec 23, 2026 · @Muhammad Wahab Ansari

## 1. Scope

Module 4 turns an agreed deal into a tracked order: milestones, payment records, shipping documents, problem reports and the review that follows. **Saudaro never holds, moves or guarantees money.** The buyer pays the seller directly (bank transfer or letter of credit). The platform only records instructions, proof of payment, the seller’s confirmation and every state change. This matches the design boards, and the backend must never grow a feature that touches money.

**What the design covers**

| Design board | What the backend must do |
| --- | --- |
| Tracking (`ORD-2026-0192`) | Order, six milestones, tasks (“What you need to do”), shipment details, activity feed, document summary, payment summary |
| Payments (`ORD-0181`) | Payment plan from the payment terms (T/T 30/40/30, L/C at sight), unlock rule per step, proof upload, seller confirmation, audit trail |
| BankDetails | Seller’s payment methods and encrypted bank template, per order snapshot, change alert, extra checks before details are shown |
| OrderDocuments | 11 document slots in 3 phases, uploads, name mismatch checks, progress, “Download all as ZIP” |
| RaiseDispute | Draft and send a dispute, evidence, preferred outcome, deadlines, review by Saudaro staff |
| WriteReview | Four ratings, would order again, text, photos, publish; store reply |
| OvPaymentProof, OvPaymentReceived, OvCancelOrder, OvGoodsReceived | The four overlays: proof upload, confirm money, cancel order, confirm goods received |
| DealPassport (Module 2 page) | Supplies the numbers: deals completed, on time shipment, dispute rate, repeat buyers, reviews |

**Needs from Modules 1 to 3.** Login, companies, roles and the `audit_log` (Module 1); file buckets and signed links, store verification, the field encryption keys and the passport page (Module 2); the `deals` row and the `deal.agreed` outbox event, the thread, notifications and `email_outbox` (Module 3).

**What Module 4 gives to later modules.** Module 5 (invoicing and seller growth) reads orders and creates invoices that point to an order; the order page already shows an invoices box that stays hidden until Module 5 is on. Module 2’s passport reads `store_passport_stats` (section 3).

**Left out on purpose:** payment gateways, escrow, bank connections, currency conversion, automatic bank checks, OCR of documents, freight booking, carrier tracking feeds, SMS and WhatsApp. Every one of them costs money or adds a risk, and none is in the design.

**Design conflicts decided here (the design should be corrected)**

| In the design | Decision |
| --- | --- |
| Tracking page: “or through a licensed escrow partner if you choose protected payment” | Removed. No escrow. The sentence becomes “Saudaro records payment status. Funds move through your bank.” |
| Trade assurance page: “Funds are released or returned as agreed” | Rewritten to “The result is recorded. A refund is paid by the seller directly and confirmed by the buyer.” |
| BankDetails: “Ask for a code before I share details: a 6 digit code to your phone” | Replaced by “Ask me to confirm my password before details are shown” (Supabase re-authentication; no phone, no code) |
| Order numbers `ORD-0181` and `ORD-2026-0192` | One format: `ORD-YYYY-NNNN` (year and a growing number, never reused). Payment reference: `ORD-2026-0192-M2` |
| OvPaymentReceived has only Not yet and Yes | A third path “Different amount” is needed (partial payment). Listed as a design gap |
| Dispute “pauses the next payment” | Saudaro cannot pause money. The next payment step is shown as **On hold** and the pay button is replaced by a warning |

## 2. Architecture

Module 4 is four new Python packages inside the same FastAPI app. They follow the Module 1 layout: `router.py` (HTTP only), `service.py` (rules), `repo.py` (SQL), `schemas.py` (Pydantic), `events.py`. No new service, no queue and no new server.

**New code (`app/modules/`)**

| Package | Owns |
| --- | --- |
| `orders` | Orders, milestones, tasks, shipment, cancellation, goods received, activity feed, order passport numbers |
| `payments` | Company payment settings, per order instructions, payment plan, proofs, confirmations, refunds |
| `documents` | Document slots, uploads and versions, issue checks, ZIP download |
| `disputes` | Disputes, evidence, events, staff proposals, reviews and store replies, passport stats |

**How an order is born.** Module 3 writes a `deals` row and an outbox event `deal.agreed` in the same transaction as the accepted offer. A job (`outbox_dispatch`, already running) calls `orders.service.create_from_deal(deal_id)` inside one transaction:

1. Lock the deal row. If an order for this deal exists, stop (a repeat event does nothing).
2. Take the next number from `order_number_seq` and build `ORD-YYYY-NNNN`.
3. Copy the agreed terms (price, quantity, unit, currency, Incoterm, ports, payment terms, lead time) into `orders`. The order never reads the offer again; terms are frozen.
4. Build the six milestones, the payment plan from the payment terms, the document slots for the Incoterm and the destination, and the first tasks.
5. Add the first activity lines, notify both sides, and write `order.created` to the audit log.

If a step fails the whole transaction rolls back and the outbox event is retried (up to 10 times with growing delay, then moved to a dead letter list that staff see).

**Who changes what.** Every change is one of three kinds, and the service checks the kind before it writes.

| Kind | Examples | Rule |
| --- | --- | --- |
| Seller fact | Production percentage, booking number, shipped, upload commercial invoice, confirm money received | Only the seller company; roles owner, admin or sales (money confirmation: owner or admin) |
| Buyer fact | Upload payment proof, upload L/C copy, confirm shipping instructions, confirm goods received | Only the buyer company |
| Shared fact | Cancel order (before shipped), open a dispute, accept a dispute proposal, mutual documents | Either company; every change is shown to the other side |

**Order status and flags.** The order has one status (`confirmed`, `in_production`, `shipped`, `delivered`, `completed`, `cancelled`) and two flags that can be on at the same time: `dispute_open` and `payment_on_hold`. A flag never changes the status. The tracking page is built from the status, the six milestones and the flags.

**Reading data.** All lists use keyset paging with the signed cursor from Module 2. The order detail is one call that returns the order, milestones, tasks, shipment, a short document list, payment summary and the last 20 activity lines, so the page needs one request to draw. Deeper parts (all documents, all payments, full activity) have their own calls.

**Time.** Deadlines are stored as `timestamptz` in UTC and shown in the user’s time zone. “Working days” means Monday to Friday; Saudaro holidays are not modelled (a note in section 5).

**Real-time.** Module 3’s stream carries Module 4 events too: `order.updated`, `payment.updated`, `document.updated`, `dispute.updated`. They carry ids only, like every other event; the client fetches the item. No second connection.

**Money rules for the whole module**

1. Amounts are `numeric(14,2)` in the order currency. No floats anywhere, in Python (`Decimal`) or in JSON (strings).
2. A payment plan always adds up to the order value to the cent: every step except the last is rounded half up, the last step takes the remainder (this is why the design shows USD 31,479 + 41,970 + 31,477 = 104,926).
3. The server never converts currency. A proof in another currency is accepted as a record, and the seller confirms the amount that arrived in the order currency.
4. Nothing in this module sends or requests money; there is no payment provider API key anywhere in the system.

## 3. Data model

Module 4 adds 20 tables to the `app` schema. All have `id uuid`, `created_at`, `updated_at`, row level security forced, and money as `numeric(14,2)` with a currency code. Files are never in the database, only their storage key, size, type and SHA-256 hash. Fields marked *encrypted* use the AES-256-GCM field encryption from Module 1.

**Orders**

| Table | Key columns |
| --- | --- |
| `orders` | `number` (unique, `ORD-YYYY-NNNN`), `deal_id` (unique), `buyer_company_id`, `seller_company_id`, `store_id`, `rfq_id`, `thread_id`, `product_title`, `quantity`, `unit`, `unit_price`, `currency`, `total`, `incoterm`, `load_port`, `discharge_port`, `payment_terms`, `payment_method` (`tt`, `lc`, `other`), `status`, `dispute_open`, `payment_on_hold`, `delivered_at`, `completed_at`, `completed_by` (`buyer`, `auto`), `cancelled_at`, `cancelled_by` (`buyer`, `seller`), `cancel_reason`, `cancel_note`, `lead_time_days`, ship\_by, shipped\_at, related\_party, `terms_hash` |
| `order_milestones` | `order_id`, `code` (`confirmed`, `payment_gate`, `production`, `inspection`, `shipped`, `delivered`), `position`, `status` (`pending`, `current`, `done`, `skipped`), `due_at`, `done_at`, `done_by`, `progress` (0 to 100, production only), `note` |
| `order_events` | `order_id`, `kind`, `actor_company_id`, `actor_user_id` (null for system), `text_key`, `data` (jsonb, ids and numbers only), `created_at` (the activity feed; never edited) |
| `order_tasks` | `order_id`, `side` (`buyer`, `seller`), `kind` (`review_packing_list`, `book_inspection`, `confirm_shipping_instructions`, `upload_document`, `pay_milestone`, `confirm_payment`, `respond_dispute` and more), `ref_id`, `title_key`, `due_at`, `status` (`open`, `done`, `cancelled`) |
| `shipments` | `order_id` (unique), `booking_no`, `carrier`, `container_type`, `container_count`, `load_port_code`, `discharge_port_code`, `etd`, `eta`, `consignee_name`, `notify_party_name`, `shipping_instructions_confirmed_at`, `bl_number`, `tracking_url` (https only) |

**Payments**

| Table | Key columns |
| --- | --- |
| `company_payment_settings` | `company_id` (unique), `methods` (array of `tt`, `lc`, `other`), `usual_terms`, `storage_mode` (`per_deal` or `template`), `details_enc` (encrypted JSON: holder, bank, account or IBAN, SWIFT, currency, country), `details_version`, `details_changed_at`, `show_only_after_deal` (always true, not editable), `change_warning_hours` (default 48), `require_reauth` |
| `payment_instructions` | `order_id`, `version`, `details_enc` (encrypted snapshot), `reference` (`ORD-2026-0192-M2` style base), `shared_at`, `shared_by`, `buyer_ack_at` (buyer confirmed a changed account by phone), `superseded_at` |
| `payment_milestones` | `order_id`, `position`, `label`, `percent`, `amount`, `currency`, `trigger` (`on_order`, `after_inspection`, `against_documents`, `on_delivery`, `lc`), `status` (`locked`, `due`, `proof_sent`, `partial`, lc\_opened, `confirmed`, `on_hold`, `cancelled`), `due_at`, `unlocked_at`, `confirmed_amount`, `confirmed_at`, `confirmed_by`, `reference` |
| `payment_proofs` | `milestone_id`, `amount`, `currency`, `paid_on`, `bank_reference`, `file_key`, `file_sha256`, `status` (`pending`, `confirmed`, `not_received`, `different_amount`), `submitted_by`, `decided_by`, `decided_at`, `received_amount`, `seller_note` |
| `refunds` | `order_id`, `dispute_id` (nullable), `amount`, `currency`, `status` (`owed`, `sent`, `confirmed`, `disputed`), `proof_file_key`, `sent_on`, `bank_reference`, `confirmed_at` |

**Documents**

| Table | Key columns |
| --- | --- |
| `order_documents` | `order_id`, `code` (11 codes, section 5), `phase` (`before_shipping`, `at_shipping`, `at_arrival`), `provider` (`seller`, `buyer`, `both`, `inspector`, `shipping_line`, `authority`, `agent`), `required` (bool), `status` (`needed`, `draft`, `due_soon`, `waiting`, `done`), `due_at`, `current_file_id` |
| `order_document_files` | `document_id`, `version`, `file_key`, `file_sha256`, `size`, `mime`, `issue_date`, `reference_no`, `parties` (jsonb: consignee, shipper, notify), `hs_code`, `quantity`, `unit`, `is_draft`, `uploaded_by`, `signed_by_buyer_at`, `signed_by_seller_at` |
| `order_document_issues` | `order_id`, `document_id`, `rule` (`name_mismatch`, `hs_mismatch`, `quantity_mismatch`, `date_order`), `severity` (`warning`), `detail` (jsonb), `status` (`open`, `acknowledged`, `fixed`), `acknowledged_by` |

**Disputes and reviews**

| Table | Key columns |
| --- | --- |
| `disputes` | `number` (`DSP-YYYY-NNNN`), `order_id`, `raised_by_company_id`, `against_company_id`, `kind` (`not_shipped`, `quality`, `late`, `payment`, `documents`, `other`), `description`, `preferred_outcome` (`replacement`, `partial_refund`, `full_refund`, `more_time`), `amount_affected`, `currency`, `status` (`draft`, `open`, `responded`, `under_review`, `proposed`, `resolved`, `withdrawn`), `response_due_at`, `proposal_due_at`, `resolved_at`, `resolution` (`replacement`, `partial_refund`, `full_refund`, `more_time`, `no_action`, `agreed_between_parties`) |
| `dispute_evidence` | `dispute_id`, `side`, `file_key`, `file_sha256`, `name`, `kind` (`photo`, `report`, `document`, `thread_snapshot`), `note` |
| `dispute_events` | `dispute_id`, `kind` (`opened`, `store_replied`, `evidence_added`, `review_started`, `proposal_made`, `proposal_accepted`, `proposal_rejected`, `resolved`, `withdrawn`, `deadline_missed`), `actor_company_id`, `text`, `created_at` |
| `dispute_proposals` | `dispute_id`, `outcome`, `amount`, `currency`, `reason` (staff text), `proposed_by_staff_id`, `buyer_decision`, `seller_decision` (`pending`, `accepted`, `rejected`), `decide_by` |
| `reviews` | `order_id` (unique), `store_id`, `buyer_company_id`, `quality`, `as_described`, `communication`, `shipping_time` (1 to 5 each), `would_order_again` (`yes`, `maybe`, `no`), `title`, `body`, `photos` (array of file keys), `show_name` (bool), `status` (`draft`, `published`, `hidden_by_staff`) |
| `review_replies` | `review_id` (unique), `store_id`, `body`, `created_by`; no update path |
| `store_passport_stats` | `store_id` (unique), `deals_completed`, `on_time_pct`, `response_rate_pct`, `dispute_rate_pct`, `repeat_buyer_pct`, `deals_per_month` (jsonb, 12 values), `avg_quality`, `avg_as_described`, `avg_communication`, `avg_shipping`, `review_count`, `refreshed_at` |

**Sequences:** `order_number_seq` and `dispute_number_seq`, one per year (a new year restarts the counter; the number always carries the year, so it stays unique).

**Indexes that matter:** `orders(buyer_company_id, status, created_at desc)`, `orders(seller_company_id, status, created_at desc)`, `orders(deal_id)` unique, `order_milestones(order_id, position)`, `order_events(order_id, created_at desc)`, `order_tasks(side, status, due_at)` filtered on open, `payment_milestones(order_id, position)` and `(status, due_at)` filtered on `due`, `payment_proofs(milestone_id, status)`, `payment_proofs(file_sha256)` (duplicate receipt check), `order_documents(order_id, phase)`, `disputes(order_id)` and `(status, response_due_at)`, `reviews(store_id, status)`.

**Constraints that stop bad data.** `payment_milestones`: the sum of `amount` per order equals `orders.total` (checked by a constraint trigger when the plan is written) and `percent` sums to 100. One open dispute per order (partial unique index on `disputes(order_id)` where status is not `resolved` or `withdrawn`). One pending proof per milestone (partial unique index). `reviews`: one per order. `payment_instructions`: one row per order with `superseded_at` null. `check` on every rating (1 to 5) and on percentages (0 to 100).

**Row level security (forced).** An order row is visible only to the buyer company or the seller company, found through the signed in user’s membership. `payment_instructions`, `company_payment_settings` and `details_enc` are readable only by the seller company, plus the buyer company of that order for `payment_instructions` after `shared_at`. Reviews are public when `published`, and the store reads its own drafts never. `store_passport_stats` is public read, written only by the job. Staff read through a separate staff role that is logged on every read of money or evidence.

## 4. Order, payment and dispute lifecycle

*Diagram: A dispute puts the next payment step on hold; nothing here moves money (order, payment step and dispute states · 3 lanes)*

Order status\
Payment step (one per instalment)\
Dispute\
Confirmed\
In production\
Shipped\
Delivered\
Completed\
Cancelled\
cancel, before shipped\
Completed: buyer confirms, or 7 days after delivery with no dispute\
Locked\
Due\
Proof sent\
Confirmed\
On hold\
Partial\
not received\
less received\
dispute opened\
Seller confirms the amount that arrived\
Draft\
Open\
Responded\
Under review\
Proposed\
Resolved\
Withdrawn\
raiser withdraws\
Review and proposal are done by Saudaro staff

Three small state machines run side by side. An order moves through six statuses; each payment step has its own life; a dispute has its own. The only links between them are the two flags: an open dispute sets `dispute_open` on the order and puts the next unpaid step on hold.

**Order milestones (what the tracking page shows)**

| Milestone | Done when | Who marks it |
| --- | --- | --- |
| Confirmed | The order is created from the deal | System |
| Payment gate (“L/C opened”, or “Advance paid”) | The first payment step is confirmed, or the L/C is confirmed as opened. Skipped when the terms have no advance and no L/C | System |
| Production | The seller sets production to 100% | Seller |
| Inspection | The inspection report is uploaded and passed. Skipped when no inspection is agreed | Seller or buyer |
| Shipped | The seller records the shipment and uploads the bill of lading copy | Seller |
| Delivered | The seller or the buyer marks arrival, or the buyer confirms goods received | Either side |

The status follows the milestones: `confirmed` until production starts (progress above 0), `in_production` until Shipped, then `shipped`, `delivered`, and `completed`. Milestones are not strictly one after another: production can start before the payment gate is done, because that is the seller’s own risk. Only two guards exist: `shipped` needs production done and inspection done or skipped, and `delivered` needs `shipped`.

**Order status changes**

| From | To | Who and when |
| --- | --- | --- |
| `confirmed`, `in_production` | `cancelled` | Buyer or seller, before `shipped`, with a reason. Section 5 has the refund rule |
| `in_production` | `shipped` | Seller. If a before shipment payment is not confirmed yet, the call needs `ack_unpaid: true`, and the buyer is told |
| `shipped` | `delivered` | Seller, buyer, or the buyer’s confirmation |
| `delivered` | `completed` | Buyer presses “Yes, all good”, or the job `auto_complete_orders` runs 7 days after delivery with no open dispute |
| `completed`, `cancelled` | none | Final. Only a dispute on a cancelled order for a payment problem is allowed (30 days) |

**Payment step states**

| From | To | Event |
| --- | --- | --- |
| `locked` | `due` | The unlock rule for its trigger is met (section 5) |
| `due` | `proof_sent` | Buyer uploads proof, or for an L/C the L/C copy |
| `proof_sent` | `confirmed` | Seller confirms the full amount arrived |
| `proof_sent` | `partial` | Seller confirms a smaller amount; the step stays open for the rest |
| `proof_sent` | `due` | Seller says “not received”; the buyer can send new proof |
| `proof_sent` | `lc_opened` | L/C only: the seller confirms the L/C copy; this completes the payment gate |
| `lc_opened` | `confirmed` | L/C only: the seller confirms the bank paid against documents |
| `due`, `proof_sent`, `partial` | `on_hold` | A dispute is opened on the order |
| `on_hold` | `due`, `proof_sent` or `partial` | The dispute is resolved or withdrawn; the step returns to the state it left |
| any open state | `cancelled` | The order is cancelled |

**Dispute states**

| From | To | Event |
| --- | --- | --- |
| `draft` | `open` | Raiser sends it; the other side is told the same day; reply due in 5 working days |
| `open` | `responded` | The other side replies with its statement and evidence |
| `open` | `under_review` | The reply time ended with no reply (job `dispute_deadlines`), or either side asks for review after talking in the thread |
| `responded` | `under_review` | A party asks for review, or 3 working days pass with no agreement |
| `under_review` | `proposed` | Staff writes a proposal, due within 10 working days of both replies |
| `proposed` | `resolved` | Both sides accept, or one accepts and the other does not answer in 5 working days |
| `proposed` | `under_review` | A side rejects; staff can revise once, then closes with `no_action` |
| `open`, `responded` | `resolved` | The parties agree in the thread and the raiser marks it agreed (`agreed_between_parties`) |
| `draft`, `open`, `responded` | `withdrawn` | The raiser withdraws |

## 5. Business rules

**5.1 Payment plan from the payment terms**

The payment terms come from a fixed catalogue in code (`payments/terms.py`), the same codes Module 3 offers in the RFQ and offer forms. A build test fails if a code exists in Module 3 and not here. Free text terms are not allowed.

| Terms code | Steps (percent and unlock trigger) |
| --- | --- |
| `TT_100_ADVANCE` | 100 on order |
| `TT_50_50` | 50 on order, 50 against documents |
| `TT_30_70` | 30 on order, 70 against documents |
| `TT_30_40_30` | 30 on order, 40 after inspection, 30 against documents |
| `TT_AFTER_DELIVERY` | 100 on delivery |
| `LC_AT_SIGHT` | 100 by L/C (opened, then paid against documents) |
| `OTHER` | 100 on order; the agreed text is kept on the order and the seller can split it in the deal thread |

Amounts: every step except the last is `round_half_up(total × percent / 100, 2)`; the last is the total minus the others. Step labels, percentages and amounts are frozen at order creation.

**5.2 When a payment step opens**

| Trigger | Opens (`locked` to `due`) when | Due date |
| --- | --- | --- |
| `on_order` | The order is created | 5 days after creation |
| `after_inspection` | The inspection milestone is done (or production is done when inspection is skipped) | The inspection due date |
| `against_documents` | The bill of lading copy is uploaded and not a draft | 7 days after the upload |
| `on_delivery` | The delivered milestone is done | 7 days after delivery |
| `lc` | The order is created | 14 days after creation (the L/C must be opened) |

A step that is `locked` shows its unlock rule in words and has no pay button. A step on hold shows “On hold: a dispute is open”. Overdue steps are flagged by the job `payment_reminders` and shown as “Overdue” to both sides; nothing else happens automatically, because the platform does not touch money.

**5.3 Seller payment details and sharing**

| Rule | Detail |
| --- | --- |
| Fields | Account holder, bank name, IBAN or account number, SWIFT or BIC, account currency, bank country. All required. Stored as one encrypted JSON value |
| Holder name check | Must equal the verified company name after trimming spaces, ignoring case and punctuation (not company suffixes). Otherwise `HOLDER_NAME_MISMATCH` |
| Storage choice | `template`: saved encrypted on the profile and copied into each new order. `per_deal`: nothing is saved on the profile; the seller fills the same form on the order’s payments page and it is saved only as that order’s snapshot |
| Never in chat | Payment details are shared only through the payment details form, never as a chat message. After a deal the chat still shows a reminder |
| Who sees them | Only the buyer company of an accepted order, and only after `shared_at`. Never on the store, in RFQ replies or in search |
| Display and copy | The page shows holder and bank in full and the IBAN masked (first two and last four characters). Each Copy button calls the reveal endpoint, which returns the full value for that one click, is rate limited to 20 a hour per user and is written to the audit log. The client never keeps the value |
| Extra check before showing | If `require_reauth` is on, saving, sharing and revealing need a password check in the last 10 minutes (`POST /v1/me/reauth`, which asks Supabase to confirm the password). No phone, no code |
| Changing details | Changes to the profile template apply to new orders only. For an open order the seller uses “Update details for this order”: a new snapshot version is made, the old one is marked superseded, and the buyer sees “Bank details changed, confirm by phone before paying” for 48 hours. The buyer must tick “I confirmed the change by phone” (`buyer_ack_at`) before the new details appear on the pay form |
| Reference | Each step has a reference `ORD-2026-0192-M2` (order number and step position) that the buyer writes on the transfer |

**5.4 Proof of payment**

| Rule | Detail |
| --- | --- |
| Who and when | Buyer company, roles owner, admin or sales, only when the step is `due` or `partial` and no dispute holds it |
| Fields | Amount (above 0), currency, payment date (not in the future, not before the order date), bank reference (up to 60 characters, optional), receipt file (PDF, JPG or PNG, up to 10 MB) |
| Duplicate checks | The same file hash on another order is refused (`PROOF_REUSED`) and flagged for staff. The same hash on the same order is accepted with a warning. A second pending proof for the same step is refused until the first is withdrawn |
| After sending | The step becomes `proof_sent`, the seller gets a task and an email, the buyer sees “Seller confirms: usually in 1 day” |
| Seller decision | Owner or admin of the seller company chooses one: **Money received** (full amount, step `confirmed`), **Different amount** (the real amount received in the order currency; step `partial` when lower, `confirmed` with a note when equal or higher), or **Not received** (note required, step back to `due`) |
| After confirmation | The next step is checked and opened if its trigger is met; tasks and notifications are updated; the audit log records who confirmed which amount |
| L/C | The buyer sends the L/C copy as the proof (kind `lc_copy`, with the L/C number as the bank reference). The seller confirms it as opened (`lc_opened`, completing the payment gate). Later the seller confirms the bank paid (`confirmed`) |

**5.5 Documents**

The 11 base slots are created at order time. Optional slots are added by rule and are not counted in the progress number until required.

| Slot | Phase | Provider | Uploaded by | Required when |
| --- | --- | --- | --- | --- |
| `proforma_invoice` | Before shipping | Seller | Seller | Always. Both sides record an acceptance |
| `purchase_contract` | Before shipping | Both | Either | Always. Both sides record an acceptance |
| `letter_of_credit` | Before shipping | Buyer’s bank | Buyer | Payment method is L/C |
| `pre_shipment_inspection` | Before shipping | Inspector | Either | Inspection is agreed |
| `commercial_invoice` | At shipping | Seller | Seller | Always |
| `packing_list` | At shipping | Seller | Seller | Always (a draft is allowed first) |
| `bill_of_lading` | At shipping | Shipping line | Seller | Always for sea freight |
| `certificate_of_origin` | At shipping | Chamber of commerce | Seller | Always |
| `phytosanitary_certificate` | At shipping | Plant protection department | Seller | Product category is plant or food |
| `delivery_order` | At arrival | Shipping line | Either | Incoterm is a C or D term |
| `import_customs_declaration` | At arrival | Buyer’s agent | Buyer | Always |
| `halal_certificate` (optional slot) | At shipping | Certifier | Seller | Product is marked halal |

Slot status: `needed` (due, nothing uploaded), `draft` (a draft file exists), `due_soon` (due within 3 days, computed), `waiting` (its trigger has not happened, such as “After sailing”), `done` (a final file exists). Acceptance on the proforma and the contract is a click by each side; it stores who, when and the file hash. It is a record, not a legal e-signature.

**Issue checks (no OCR).** The uploader types the key fields from the document: parties (consignee, shipper, notify), HS code, quantity and unit, issue date. The service compares them across documents and with the order:

| Rule | Compares | Result |
| --- | --- | --- |
| `name_mismatch` | Consignee on packing list, commercial invoice, bill of lading, L/C and the buyer’s legal company name. Text is lowered, accents removed, punctuation and extra spaces ignored; company suffixes are **not** removed, so “Khan Foods Trading” and “Khan Foods Trading LLC” differ | Warning with both values and a similarity percentage (computed with `rapidfuzz`) |
| `hs_mismatch` | HS code on each document with the order’s HS code (first 6 digits) | Warning |
| `quantity_mismatch` | Quantity with the order quantity, tolerance 0.5% | Warning |
| `date_order` | Invoice date is not after the bill of lading date; inspection date is not after the bill of lading date; bill of lading date is not in the future | Warning |

Issues never block by themselves, because a clearing agent decides what is acceptable. Uploading the bill of lading while a `name_mismatch` is open needs `ack_issues: true`, and the acknowledgement is logged. Issues are shown to both sides and marked `fixed` automatically when a new version removes the difference. Downloading everything: `GET /v1/orders/{id}/documents.zip` streams the latest file of each slot plus an `index.csv`, up to 500 MB, with sanitised file names.

**5.6 Tasks (“What you need to do”)**

| Task | For | Created when | Closed when |
| --- | --- | --- | --- |
| Pay the next step | Buyer | A step becomes `due` | Proof sent |
| Confirm the payment | Seller | Proof sent | Seller decides |
| Review the packing list draft | Buyer | A draft packing list is uploaded | Buyer accepts or comments |
| Book third party inspection | Buyer | Inspection is agreed and production is above 50% | Buyer records the inspector and date |
| Confirm shipping instructions | Buyer | Production above 80% | Buyer confirms consignee and notify party (names must match the L/C) |
| Upload a document | Seller or buyer | The slot is due within 7 days | Final file uploaded |
| Respond to a dispute | Other side | Dispute opened | Reply sent |
| Confirm refund received | Buyer | Refund is marked sent | Buyer confirms |

A task with no action for 3 days sends one reminder; a task past its due date is shown as overdue.

**5.7 Cancelling an order**

1. Either company can cancel while the status is `confirmed` or `in_production`, with a reason (a fixed list, such as “The seller cannot ship in time”, “We cannot pay”, “Terms changed”, “Other”) and an optional note up to 500 characters. Roles owner or admin.
2. Cancelling is blocked while a dispute is open (`DISPUTE_OPEN`), and after `shipped` (a dispute is the route).
3. All open milestones and steps become `cancelled`; the deal in Module 3 is marked `cancelled`; the thread gets a system line.
4. If any payment is confirmed, a `refunds` row is made for the confirmed total with status `owed`. The seller records the refund with its bank reference and proof (`sent`); the buyer confirms (`confirmed`) or says it has not arrived (`disputed`, which notifies staff). Saudaro does not send the refund.
5. The cancellation and who cancelled are recorded for the passport (“Cancelled by store” counts against the store).

**5.8 Goods received**

The buyer presses “Yes, all good”: allowed from `shipped` on, blocked while a dispute is open. It sets `delivered` if needed, then `completed` (`completed_by: buyer`), opens any `on_delivery` step, and makes the review available when every active step is confirmed. If it is not pressed, `auto_complete_orders` completes the order 7 days after `delivered_at` when no dispute is open (`completed_by: auto`).

**5.9 Disputes**

| Rule | Detail |
| --- | --- |
| Who and when | Either company, roles owner, admin or sales, while the order is not `completed` or `cancelled`. On a cancelled order only kind `payment`, within 30 days. The buyer’s form has all six kinds; the seller’s form allows Payment problem and Something else (a design gap) |
| One at a time | One open dispute per order; a second is refused (`DISPUTE_EXISTS`) |
| Fields | Kind, description (20 to 3000 characters), up to 20 evidence files per side (10 MB, PDF, JPG, PNG, DOCX, XLSX), preferred outcome, amount affected (not above the order total) |
| Thread snapshot | At sending, the system adds the thread’s messages, offers and payment records for the order as a read only evidence file (JSON, hashed), so nothing can be deleted afterwards |
| Effects | `dispute_open` is set; the next unpaid step goes `on_hold`; goods received, cancel and auto complete are blocked; both sides are notified the same day |
| Deadlines | The other side replies within 5 working days; reminders on working day 3 and 1; a missed reply moves the dispute to `under_review` with a `deadline_missed` event. Staff proposal within 10 working days of both replies. A party that does not answer a proposal in 5 working days counts as not objecting |
| Staff work | Staff reads the record through the staff API (section 6), can ask either side for more evidence (a dispute event and an email), and writes a proposal: outcome, amount, reason |
| Resolution | `replacement` and `more_time` create a seller task; `partial_refund` and `full_refund` create a `refunds` row for the amount; `no_action` and `agreed_between_parties` only close it. The order flags clear, held steps return to their earlier state, and the auto complete clock restarts at 3 days if the goods were delivered |
| What it is not | Staff never moves, holds or releases money, and the screens say a dispute does not replace legal remedies |

**5.10 Reviews and the passport**

| Rule | Detail |
| --- | --- |
| Who and when | The buyer company (owner, admin or sales) on its own order, once, when the order is `completed` and every active payment step is `confirmed`, within 60 days after completion |
| Fields | Four ratings of 1 to 5 (quality, as described, communication, shipping time), would order again (yes, maybe, no), title up to 80 characters, text 20 to 2000 characters, up to 4 photos (JPG or PNG, 5 MB), show company name or “Verified buyer” |
| Content rules | No emails, phone numbers or links (the Module 3 contact guard patterns run and reject with `REVIEW_CONTACT_INFO`); no dispute details (a hint only) |
| Editing | The buyer can edit for 24 hours after publishing, then it is locked; only staff can hide it (`hidden_by_staff`, with a reason in the audit log) |
| Store reply | One reply per review, 5 to 1000 characters, owner or admin of the store; it cannot be edited or deleted by the store |
| Passport numbers | Refreshed by the job `refresh_passport_stats` each night and on every order completion for that store |

| Passport number | Formula |
| --- | --- |
| Deals completed | Count of the store’s `completed` orders, all time |
| On time shipment | Orders shipped in the last 12 months with `shipped_at` not later than `ship_by` plus 2 days, divided by all orders shipped in the same period. `ship_by` is order creation plus lead time, fixed at creation and never edited |
| Response rate | Threads that got a first reply from the store within 6 hours of the buyer’s first message, over 12 months (from Module 3 messages) |
| Dispute rate | Disputes raised against the store that reached `open`, over orders created in the last 12 months |
| Repeat buyers | Buyers with two or more completed orders with the store, divided by buyers with one or more, over 12 months |
| Ratings | Averages of published reviews |
| Recent deals list | The last 10 completed or cancelled orders: buyer country (never the buyer name), product, value band in the order currency (such as “USD 50k to 100k”), delivery (on time, days late), outcome (Completed, Resolved, Cancelled by store) |

A number is `null` until the store has 5 completed orders, so the page shows “Not enough deals yet” and never a misleading figure. Badges and numbers cannot be edited by anyone; only completed, platform recorded orders count.

## 6. API reference

All routes are under `/v1`, need a signed in user (unless noted), return JSON, use the Module 1 error envelope, and take the company from the user’s membership, never from the request. Money is a string (`"41970.00"`). Files are sent first through the Module 2 upload call (`POST /v1/uploads`, which returns a `file_token`), then the token is used here, so these calls stay small JSON. Calls marked **IK** need an `Idempotency-Key` header; a repeat with the same key and body returns the first result. Lists use `limit` (default 20, max 50) and a signed `cursor`.

**Orders**

| Method and path | Who | What it does |
| --- | --- | --- |
| `GET /v1/orders` | Both | List. Filters: `role` (`buyer`, `seller`), `status`, `needs_action` (true), `q` (number or product). Returns rows and tab counts |
| `GET /v1/orders/{id}` | Both | Full detail in one call: order, milestones, tasks, shipment, document summary, payment summary, last 20 activity lines, flags and `server_time` |
| `GET /v1/orders/{id}/activity` | Both | Older activity, keyset paged |
| `GET /v1/me/tasks` | Both | Open tasks across all orders, for the header and dashboard |
| `PATCH /v1/orders/{id}/production` | Seller | Body `progress` (0 to 100), `note`. Sets the production milestone; 100 completes it |
| `PUT /v1/orders/{id}/shipment` | Seller | Booking number, carrier, container, ports codes, ETD, ETA, tracking URL (https only) |
| `POST /v1/orders/{id}/inspection` | Buyer or seller | Inspector name, date, place; creates or updates the inspection milestone; `result` (`passed`, `failed`) when done |
| `POST /v1/orders/{id}/shipping-instructions` | Buyer | Consignee and notify party names; closes the task |
| `POST /v1/orders/{id}/ship` | Seller | **IK**. Marks shipped. Body `ack_unpaid`, `ack_issues` (both optional). Needs the bill of lading slot to have a final file |
| `POST /v1/orders/{id}/delivered` | Both | **IK**. Marks arrival |
| `POST /v1/orders/{id}/goods-received` | Buyer | **IK**. “Yes, all good”; completes the order |
| `POST /v1/orders/{id}/cancel` | Both | **IK**. Body `reason` (code), `note`. Before `shipped` only |

Example, `GET /v1/orders/{id}` (shortened):

```json
{
  "order": {
    "id": "b7c1…", "number": "ORD-2026-0192", "status": "in_production",
    "dispute_open": false, "payment_on_hold": false,
    "product_title": "Basmati rice 1121", "quantity": "100", "unit": "MT",
    "unit_price": "905.00", "currency": "USD", "total": "90500.00",
    "incoterm": "CIF", "payment_terms": "LC_AT_SIGHT",
    "my_side": "buyer", "counterparty": { "store_name": "Al Noor Rice Mills", "city": "Lahore", "country": "PK" }
  },
  "milestones": [ { "code": "confirmed", "status": "done", "done_at": "2026-12-03T09:12:00Z" },
                  { "code": "production", "status": "current", "progress": 45, "due_at": "2026-12-24T00:00:00Z" } ],
  "tasks": [ { "kind": "review_packing_list", "side": "buyer", "due_at": null } ],
  "documents": { "done": 2, "total": 8 },
  "payments": { "total": "90500.00", "confirmed": "0.00", "next_step_id": "5d2e…" },
  "activity": [ { "kind": "document.uploaded", "actor_side": "seller", "at": "2026-12-23T05:20:00Z" } ],
  "server_time": "2026-12-23T10:40:12Z"
}
```

**Payments**

| Method and path | Who | What it does |
| --- | --- | --- |
| `GET /v1/payment-settings` | Seller | Methods, usual terms, storage mode, safety switches, and the details **masked** |
| `PUT /v1/payment-settings` | Seller owner or admin | Saves them. Details are validated and encrypted. May need a recent `reauth` |
| `POST /v1/me/reauth` | Any | Body `password`. Asks Supabase to confirm it; returns `reauth_until` (10 minutes). The password is never stored or logged |
| `GET /v1/orders/{id}/payments` | Both | The plan (steps with status, amount, due date, reference), the summary, the activity table, and the instructions card (masked; a flag if changed in the last 48 hours) |
| `POST /v1/orders/{id}/payment-instructions` | Seller | **IK**. Shares details for the order: `use_template: true`, or the details object (per deal mode). A repeat creates a new version |
| `POST /v1/orders/{id}/payment-instructions/ack` | Buyer | Records “I confirmed the change by phone” |
| `POST /v1/orders/{id}/payment-instructions/reveal` | Buyer, seller | Body `field`. Returns one full value for one copy click. 20 an hour |
| `POST /v1/payment-steps/{id}/proofs` | Buyer | **IK**. Body `amount`, `currency`, `paid_on`, `bank_reference`, `file_token`, `kind` (`transfer`, `lc_copy`) |
| `DELETE /v1/payment-proofs/{id}` | Buyer | Withdraws a pending proof |
| `POST /v1/payment-proofs/{id}/decision` | Seller owner or admin | **IK**. Body `decision` (`received`, `different_amount`, `not_received`), `received_amount`, `note` |
| `POST /v1/payment-steps/{id}/lc-paid` | Seller owner or admin | **IK**. Confirms the bank paid an L/C step; body `received_amount` |
| `GET /v1/payment-proofs/{id}/link` | Both | Signed link to the receipt, 60 seconds |
| `GET /v1/orders/{id}/refunds` | Both | Refunds of the order |
| `POST /v1/refunds/{id}/sent` | Seller | **IK**. `sent_on`, `bank_reference`, `file_token` |
| `POST /v1/refunds/{id}/confirm` | Buyer | **IK**. Refund arrived |
| `POST /v1/refunds/{id}/dispute` | Buyer | Refund did not arrive; `note`; notifies staff |

Example, the buyer sends proof (`POST /v1/payment-steps/{id}/proofs`), then the seller decides:

```json
{ "amount": "41970.00", "currency": "USD", "paid_on": "2026-12-26",
  "bank_reference": "TRX-88213", "file_token": "ft_8f2…", "kind": "transfer" }

{ "decision": "different_amount", "received_amount": "41900.00",
  "note": "Bank fee of 70 deducted" }
```

**Documents**

| Method and path | Who | What it does |
| --- | --- | --- |
| `GET /v1/orders/{id}/documents` | Both | All slots by phase with status, who uploads, due dates, progress (`3` of `11`), open issues, and the customs checklist text for the destination |
| `POST /v1/orders/{id}/documents/{code}/files` | Allowed side for the slot | **IK**. `file_token`, `is_draft`, `issue_date`, `reference_no`, `parties`, `hs_code`, `quantity`, `unit`, `ack_issues` |
| `POST /v1/order-documents/{id}/accept` | Both | Records the side’s acceptance (proforma and contract) |
| `GET /v1/order-document-files/{id}/link` | Both | Signed link, 60 seconds |
| `POST /v1/order-document-issues/{id}/acknowledge` | Both | Marks a warning as seen |
| `GET /v1/orders/{id}/documents.zip` | Both | Streams the ZIP; `ZIP_TOO_LARGE` above 500 MB |

**Disputes**

| Method and path | Who | What it does |
| --- | --- | --- |
| `POST /v1/orders/{id}/disputes` | Both | **IK**. Creates a draft; with `send: true` it also sends |
| `PATCH /v1/disputes/{id}` | Raiser | Edits a draft (kind, description, outcome, amount) |
| `POST /v1/disputes/{id}/send` | Raiser | **IK**. Sends; checks the rules in section 5.9 |
| `POST /v1/disputes/{id}/evidence` | Both | `file_token`, `kind`, `note`; up to 20 per side |
| `DELETE /v1/disputes/{id}/evidence/{eid}` | Owner of the file | Draft only |
| `POST /v1/disputes/{id}/reply` | Other side | **IK**. `text`, evidence |
| `POST /v1/disputes/{id}/request-review` | Both | Moves it to staff review |
| `POST /v1/disputes/{id}/proposal/decision` | Both | **IK**. `accept` or `reject` |
| `POST /v1/disputes/{id}/agree` | Raiser | Closes it as agreed between the parties |
| `POST /v1/disputes/{id}/withdraw` | Raiser | Closes it as withdrawn |
| `GET /v1/disputes`, `GET /v1/disputes/{id}` | Both | List and detail with the event timeline, evidence and the proposal |

**Reviews and passport**

| Method and path | Who | What it does |
| --- | --- | --- |
| `GET /v1/orders/{id}/review` | Buyer | Eligibility with the reason when not eligible, and the draft |
| `PUT /v1/orders/{id}/review` | Buyer | Saves a draft |
| `POST /v1/orders/{id}/review/publish` | Buyer | **IK**. Publishes |
| `PATCH /v1/reviews/{id}` | Buyer | Edit within 24 hours |
| `POST /v1/reviews/{id}/reply` | Store owner or admin | One reply |
| `POST /v1/reviews/{id}/report` | Any signed in | Reason; goes to staff |
| `GET /v1/stores/{slug}/reviews` | Public | Published reviews, keyset paged |
| `GET /v1/stores/{slug}/passport` | Public | The Module 2 route; now reads `store_passport_stats` and the recent deals list |

**Staff API (no staff screens are designed yet; role `staff`, every call audit logged)**

| Method and path | What it does |
| --- | --- |
| `GET /v1/staff/disputes` | Queue by status and deadline |
| `GET /v1/staff/disputes/{id}` | The whole record: order, payments (masked details), documents, thread snapshot, evidence (signed links, 60 seconds) |
| `POST /v1/staff/disputes/{id}/start-review` | Moves to `under_review` |
| `POST /v1/staff/disputes/{id}/request-evidence` | Asks a side for more; email and event |
| `POST /v1/staff/disputes/{id}/proposal` | Outcome, amount, reason, decide by date |
| `POST /v1/staff/disputes/{id}/close` | `no_action` close with a reason |
| `POST /v1/staff/reviews/{id}/hide` | Hides a review with a reason |
| `GET /v1/staff/outbox/dead` | Failed order creation events, to retry by hand |

**Live events (on the Module 3 stream)**

| Event | Sent to | Client action |
| --- | --- | --- |
| `order.updated` | Both companies | Refetch the order |
| `payment.updated` | Both | Refetch the payments page and refunds |
| `document.updated` | Both | Refetch the documents |
| `dispute.updated` | Both | Refetch the dispute and the order flags |

**New error codes**

| Code | HTTP | Meaning |
| --- | --- | --- |
| `ORDER_BAD_STATE` | 409 | The action is not allowed in the order’s status |
| `DISPUTE_OPEN` | 409 | Blocked while a dispute is open |
| `DISPUTE_EXISTS` | 409 | The order already has an open dispute |
| `DISPUTE_NOT_ALLOWED` | 409 | Outside the allowed time or kind |
| `STEP_NOT_DUE` | 409 | The payment step is not open yet |
| `STEP_ON_HOLD` | 409 | The step is on hold for a dispute |
| `PROOF_PENDING` | 409 | A proof is already waiting for the seller |
| `PROOF_REUSED` | 422 | The same receipt was used on another order |
| `PROOF_DATE_INVALID` | 422 | Date in the future or before the order |
| `HOLDER_NAME_MISMATCH` | 422 | Account holder differs from the company name |
| `REAUTH_REQUIRED` | 403 | Confirm the password first |
| `INSTRUCTIONS_NOT_SHARED` | 409 | The seller has not shared payment details |
| `ACK_REQUIRED` | 409 | The buyer must confirm the changed details |
| `UNPAID_STEP` | 409 | A before shipment step is unpaid; resend with `ack_unpaid` |
| `ISSUES_OPEN` | 409 | Open document issues; resend with `ack_issues` |
| `MILESTONE_ORDER` | 409 | Production or inspection is not done |
| `DOC_SIDE_NOT_ALLOWED` | 403 | This side cannot upload this slot |
| `REFUND_BAD_STATE` | 409 | The refund is not in the right state |
| `REVIEW_NOT_ELIGIBLE` | 409 | Order not completed and fully paid, or the 60 days passed |
| `REVIEW_EXISTS` | 409 | One review per order |
| `REVIEW_LOCKED` | 409 | The 24 hour edit time ended |
| `REVIEW_CONTACT_INFO` | 422 | Contact details or links in the text |
| `REPLY_EXISTS` | 409 | The store already replied |
| `ZIP_TOO_LARGE` | 413 | More than 500 MB of documents |

The existing codes (`UNAUTHENTICATED`, `FORBIDDEN`, `NOT_FOUND`, `VALIDATION_FAILED`, `RATE_LIMITED`, `IDEMPOTENCY_CONFLICT`) apply unchanged. An order that belongs to another company always answers `NOT_FOUND`.

## 7. Notifications, emails and background jobs

Module 4 uses the Module 3 function `notify(user_or_company, kind, data, email=bool)`. It writes the in-app notification, and an `email_outbox` row when email is on and the user has not turned it off. Channels are in-app and email only. Notification data carries ids and short keys, never amounts or bank details; the text is built from the current order when it is shown.

| Event | To | In-app | Email | Opens |
| --- | --- | --- | --- | --- |
| Order created | Both | Yes | Yes | Order page |
| Production complete, inspection done | Buyer | Yes | No | Order page |
| Shipped, delivered | Buyer | Yes | Yes | Tracking |
| Payment step due, 3 days before the due date, and overdue | Buyer | Yes | Yes | Payments page |
| Payment details shared | Buyer | Yes | Yes | Payments page |
| Payment details changed | Buyer | Yes | Yes, with the line “Saudaro never changes bank details by message. Confirm by phone” | Payments page |
| Proof sent | Seller | Yes | Yes | Payments page |
| Payment confirmed, different amount, not received | Buyer | Yes | Yes | Payments page |
| Document uploaded, issue found | Other side, both | Yes | No | Documents |
| Task reminder (3 days with no action) | Task owner | Yes | Yes (one) | The task’s page |
| Order cancelled | Other side | Yes | Yes | Order page |
| Refund owed, sent, confirmed, not arrived | The side that must act | Yes | Yes | Order page |
| Dispute opened | Other side | Yes | Yes | Dispute |
| Dispute reply due in 3 days and 1 day | Other side | Yes | Yes | Dispute |
| Dispute proposal, resolution | Both | Yes | Yes | Dispute |
| Review published, store replied | Store, buyer | Yes | Yes (store only) | Review |
| Order completed | Both | Yes | No | Order page |

**Email rules**

- Emails never contain bank details, receipts, dispute text or document contents. They hold a short sentence and one button to a Saudaro page; the page needs a login.
- Every link is built from the configured site address, never from data.
- Sending, retries and the daily limit per user are the Module 3 `send_emails` job; the same rate limits apply.
- Security emails (details changed, details shared) ignore the user’s email switch for marketing, but follow the normal notification setting for “important” emails, which cannot be turned off.

**Background jobs (Railway cron, same app, one run at a time per job through an advisory lock)**

| Job | When | What it does |
| --- | --- | --- |
| `outbox_dispatch` (Module 3) | Every minute | Also handles `deal.agreed` and creates orders |
| `auto_complete_orders` | Hourly | Completes `delivered` orders 7 days after delivery with no open dispute |
| `payment_reminders` | Daily 06:00 UTC | Sends due soon and overdue notices; marks overdue |
| `task_reminders` | Daily 06:30 UTC | One reminder for tasks 3 days old; marks overdue tasks |
| `document_due` | Daily 07:00 UTC | Sets `due_soon`, opens tasks for slots due in 7 days |
| `dispute_deadlines` | Hourly | Reminders, missed reply handling, proposal deadlines, silent acceptance of proposals |
| `refresh_passport_stats` | Nightly 02:00 UTC and after each completion | Recomputes `store_passport_stats` for changed stores only |
| `refund_reminders` | Daily 07:30 UTC | Reminds sellers about refunds owed for 3 days or more, and staff about refunds owed for 14 days |
| `cleanup_drafts` | Daily 03:00 UTC | Deletes dispute and review drafts and unused proof drafts older than 90 days, and their files |
| `dead_letter_alert` | Hourly | Emails staff when an order creation event has failed 10 times |

Each job is idempotent: running it twice changes nothing the second time. Each writes a log line with its name, count and time, and the audit log records every automatic state change with actor `system`.

## 8. Libraries and code patterns

Modules 1 to 3 already bring FastAPI, Pydantic v2, SQLAlchemy 2 with asyncpg and Alembic, `cryptography`, `itsdangerous`, Pillow, `phonenumbers`, httpx, structlog, Resend or Brevo with Jinja2, and pytest. Module 4 adds three small libraries and uses the standard library for the rest.

| Need | Choice | How it is used |
| --- | --- | --- |
| Money | Python `decimal.Decimal` and `numeric(14,2)` | Never `float`. A helper `money.py` holds the currency table (USD, EUR, GBP, AED, PKR, INR, CNY have 2 decimals; JPY has 0) and `quantize(amount, currency)` with `ROUND_HALF_UP`. Input with too many decimals is rejected, not rounded |
| Name matching | `rapidfuzz` | Similarity percentage for the “near match” text in issue warnings. The match itself is exact after normalising |
| Accent removal | `text-unidecode` | Part of the name normaliser (lower case, remove accents, remove punctuation, collapse spaces) |
| ZIP download | `zipstream-ng` | Streams the ZIP while reading files from storage, so memory stays flat even at 500 MB |
| File checks | Module 2 upload service | Size, type sniffing by content, image re-encoding, file hash. Module 4 only receives a `file_token` |
| Field encryption | `cryptography` (AES-256-GCM, from Module 1) | Bank details and delivery data; key id stored with each value so keys can rotate |
| Working days | Own function `add_working_days(start, n)` | Monday to Friday. Local public holidays are not modelled; this is written in the dispute screens as “working days” |
| Idempotency | Module 1 `idempotency_keys` table | Same helper as Module 3 |
| Rate limits | Module 1 `rate_limits` table | Reveal 20 an hour, proof upload 20 an hour, dispute send 5 a day |
| Locks | Postgres `SELECT ... FOR UPDATE` and advisory locks | Rows during decisions, jobs between runs |

Nothing else is needed: no payment SDK, no PDF library (invoices are Module 5), no OCR, no queue.

**Pattern 1: payment plan from terms (rounding to the cent)**

```python
from decimal import Decimal, ROUND_HALF_UP


def build_plan(total: Decimal, currency: str, steps: list[tuple[int, str, str]]):
    exp = Decimal(1).scaleb(-decimals(currency))  # 0.01, or 1 for JPY
    plan, used = [], Decimal(0)
    for i, (percent, trigger, label) in enumerate(steps):
        last = i == len(steps) - 1
        amount = total - used if last else (total * percent / 100).quantize(exp, ROUND_HALF_UP)
        used += amount
        plan.append(
            {
                "position": i + 1,
                "percent": percent,
                "trigger": trigger,
                "label": label,
                "amount": amount,
                "currency": currency,
            }
        )
    assert used == total and sum(s[0] for s in steps) == 100
    return plan
```

**Pattern 2: the seller confirms a payment (one transaction)**

```python
async def decide_proof(db, user, proof_id, decision, received_amount, note, key):
    async with db.begin():
        proof = await repo.lock_proof(db, proof_id)  # SELECT ... FOR UPDATE
        step = await repo.lock_step(db, proof.milestone_id)
        order = await repo.get_order(db, step.order_id)
        require_company(user, order.seller_company_id, roles={"owner", "admin"})
        if step.status == "on_hold":
            raise Conflict("STEP_ON_HOLD")
        if proof.status != "pending":
            raise Conflict("ORDER_BAD_STATE")

        if decision == "received":
            paid = step.amount - step.confirmed_amount
        elif decision == "different_amount":
            paid = quantize(received_amount, step.currency)  # must be above 0
        else:  # not_received
            require_note(note)
            await repo.set_proof(db, proof, "not_received", note)
            await repo.set_step(db, step, "due")
            return await events.emit(db, "payment.updated", order)

        total_paid = step.confirmed_amount + paid
        status = "confirmed" if total_paid >= step.amount else "partial"
        await repo.set_proof(db, proof, decision, note, received=paid)
        await repo.set_step(db, step, status, confirmed_amount=total_paid, by=user.id)
        await orders.on_payment_confirmed(db, order, step)  # opens next step, gate milestone, tasks
        await audit.write(db, user, "payment.confirmed", order.id, {"step": step.id, "amount": str(paid)})
        await events.emit(db, "payment.updated", order)
```

The route wraps this in the idempotency helper, so a repeat call with the same key returns the first answer and never confirms twice. Every other state change in the module follows the same shape: lock the row, check the person and the state, write the change, write the audit line, emit the event, all in one transaction.

## 9. Security, audit and data protection

This module holds the most sensitive data in the product: bank details, payment receipts and dispute evidence. The rule is that the platform stores records and never money, and every record is visible only to the people who need it.

| Threat | Control |
| --- | --- |
| Someone reads another company’s order | Row level security forced on every table; the company comes from the membership; foreign ids always return `NOT_FOUND`; tests try every route with a second company |
| Changed bank details fraud (the most common trade fraud) | Details only inside an accepted order; shown to the buyer only after `shared_at`; every change makes a new version, a 48 hour warning, a buyer acknowledgement before the new account appears, and an email that says details are never changed by message; the holder name must match the verified company; the chat is not a channel for details |
| Bank details stolen from the database | AES-256-GCM per value with a key id; keys in Railway variables only; the template and the snapshots are separate columns; backups hold only ciphertext |
| Bank details leaked on screen or in logs | IBAN shown masked; full value only through the reveal call (rate limited, logged without the value, never cached by the client); `Cache-Control: no-store` on every payments response; request and response bodies of these routes are excluded from logs |
| Stolen login used to see or change details | Optional password check (`require_reauth`) before save, share and reveal; short access tokens from Module 1; viewer and sales roles cannot reveal or change the seller template |
| Fake or edited receipt | The seller confirms only after checking its own bank statement (the overlay says so); the receipt hash is stored and a reused receipt is refused; confirmations need the seller’s owner or admin; the record keeps who confirmed what amount |
| Seller or buyer denies what happened | Activity, proofs, decisions, document versions and a hashed thread snapshot are append only; nothing is edited or deleted after the fact, only superseded |
| Fake deals to build a good passport | An order between companies that share a member user, an owner email domain, or the same bank account holder is marked `related_party` at creation and excluded from passport numbers and reviews |
| Review manipulation | Only the buyer of a completed and fully confirmed order, once, with contact details blocked; staff can hide and the reason is logged |
| Document and evidence uploads | Module 2 pipeline (type by content, size, image re-encoding, EXIF removal); files in private buckets; downloads by signed links valid 60 seconds, created only after the person is checked |
| ZIP abuse | Only participants; 500 MB cap; one ZIP at a time per user; streamed, never written to disk |
| Double submit and replays | `Idempotency-Key` on every money, state and publish call; row locks; unique indexes (one pending proof, one open dispute, one review) |
| Insider misuse | Staff role is separate; staff see masked bank details and signed links; every staff read of money or evidence is an audit line with the staff user and the reason field |
| Injection and scripts | Parameterised SQL only; all text is plain text and escaped by the clients; file names sanitised; tracking URLs must be https and are shown as text links with `rel` attributes |
| Abuse and floods | Rate limits table below |

**Rate limits (Postgres `rate_limits`)**

| Action | Limit |
| --- | --- |
| Reveal a payment detail | 20 an hour per user |
| Upload proof, document or evidence | 60 an hour per user |
| Confirm or reject a payment | 60 an hour per company |
| Send a dispute | 5 a day per company |
| Re-authentication attempts | 5 in 10 minutes per user, then a 15 minute pause |
| ZIP download | 5 an hour per user |
| Any other Module 4 route | The Module 1 default per user |

**What is logged (`audit_log`, append only):** `order.created`, `order.status_changed`, `order.cancelled`, `payment.instructions_shared`, `payment.instructions_changed`, `payment.revealed` (field name only), `payment.proof_sent`, `payment.confirmed`, `payment.not_received`, `refund.owed`, `refund.sent`, `refund.confirmed`, `document.uploaded`, `document.accepted`, `document.issue_acknowledged`, `dispute.opened`, `dispute.replied`, `dispute.proposal_made`, `dispute.proposal_decided`, `dispute.resolved`, `review.published`, `review.hidden`, `staff.read_record`. Each line has the actor, company, time, request id, and the ids and numbers involved; never a bank detail, receipt content or message text.

**Data retention**

| Data | Kept | After |
| --- | --- | --- |
| Orders, payment steps, proofs, refunds, activity | 7 years after completion | Files deleted; a summary row without names stays for the passport |
| Documents and their versions | 7 years | Same |
| Dispute record and evidence | 7 years | Same |
| Bank details template and snapshots | Template until the seller deletes it; snapshots 7 years with their order | Ciphertext deleted |
| Drafts (disputes, reviews) | 90 days | Deleted by `cleanup_drafts` |
| Reviews | While the store exists | Anonymised if the buyer account is closed |

When a company closes its account, personal fields are removed, but orders stay for the other side’s legal record; this is stated in the terms.

**Known risks that remain (written down on purpose)**

- A receipt can be forged; the platform cannot see a bank. The design says so, and the seller’s own bank statement is the proof.
- A seller can confirm money that never arrived, or refuse to confirm money that did. The dispute route and the record exist for this; nothing moves money automatically.
- Staff proposals are advice. If a side ignores a refund, Saudaro can only record it and reflect it in the passport.

## 10. Limits, roles and hard boundaries

**Input limits (enforced by Pydantic and again by the database)**

| Field | Rule |
| --- | --- |
| Production progress | Integer 0 to 100; cannot go down by more than 100 in one call; going down needs a note |
| Production note, cancel note | Up to 500 characters |
| Cancel reason | One code from the fixed list |
| Booking number, bank reference, document reference | Up to 60 characters; letters, digits, space and `- _ / .` |
| Carrier, inspector, consignee, notify party | 2 to 120 characters |
| Port code | UN/LOCODE pattern, 5 letters |
| ETD and ETA | Valid dates; ETA not before ETD; ETD not more than 1 year ahead |
| Tracking URL | `https` only, up to 300 characters |
| Proof amount | Above 0; decimals by currency (2, or 0 for JPY); up to the step amount times 1.5 (a sanity limit) |
| Proof date | Not in the future and not before the order date |
| Received amount | Above 0 and up to the step amount times 1.5 |
| Seller decision note | 5 to 500 characters (required for not received) |
| Payment detail fields | Holder 2 to 140, bank 2 to 140, IBAN or account 5 to 34 characters (letters and digits, IBAN checksum checked for IBAN countries), SWIFT 8 or 11 characters |
| Files | Proof and refund proof: PDF, JPG, PNG, 10 MB. Documents: PDF, JPG, PNG, DOCX, XLSX, 15 MB. Evidence: same as documents, 10 MB. Review photos: JPG or PNG, 5 MB |
| Versions per document slot | 10 |
| Files per order | 300 |
| Dispute description | 20 to 3000 characters |
| Dispute evidence | 20 files per side |
| Dispute reply | 20 to 3000 characters |
| Amount affected | Above 0, up to the order total |
| Review title, text, photos | 5 to 80 characters, 20 to 2000 characters, up to 4 photos |
| Store reply | 5 to 1000 characters |
| List page size | Default 20, maximum 50 |

**Who can do what**

| Action | Owner | Admin | Sales | Viewer |
| --- | --- | --- | --- | --- |
| See orders, payments, documents, disputes (own company) | Yes | Yes | Yes | Yes |
| Update production, shipment, inspection, documents | Yes | Yes | Yes | No |
| Mark shipped, delivered | Yes | Yes | Yes | No |
| Upload proof (buyer) | Yes | Yes | Yes | No |
| Confirm or reject a payment, confirm a refund sent | Yes | Yes | No | No |
| Edit the payment template, share or reveal details | Yes | Yes | No | No |
| Confirm goods received | Yes | Yes | No | No |
| Cancel an order | Yes | Yes | No | No |
| Raise or reply to a dispute | Yes | Yes | Yes | No |
| Accept or reject a dispute proposal | Yes | Yes | No | No |
| Write a review (buyer), reply to a review (store) | Yes | Yes | Yes for the review, No for the reply | No |

These role rules are fixed in this version; a company cannot change them.

**Hard boundaries**

1. The system never initiates, holds, moves or releases money, and has no payment provider key. Every screen and email says so.
2. The platform never changes bank details by itself or by message, and a changed account never shows to a buyer before the buyer’s acknowledgement.
3. Terms, price, quantity and payment plan of an order are frozen when it is created; changing them is a new offer and a new order.
4. Nothing is deleted after the fact: records are superseded, hidden or closed, never removed, until retention ends.
5. Every state change has an actor, a time, a reason where one applies, and an audit line.
6. A company never sees another company’s bank template, receipts, dispute evidence or documents unless it is a party to that order.
7. Staff proposals and decisions are recorded as advice; the platform does not enforce them against anyone’s money.
8. No OTP, 2FA, phone code, payment gateway, escrow, automatic bank check or document OCR exists in this module.

## 11. Build order, test plan and definition of done

**Build order (one pull request per step)**

| Step | Build | Done when |
| --- | --- | --- |
| 1 | Migrations for the 20 tables, sequences, constraints, indexes and row level security; `money.py`, `terms.py`, name normaliser, working days | Migration up and down works; constraint tests pass |
| 2 | `create_from_deal`: order, milestones, payment plan, document slots, tasks; the `deal.agreed` handler | One deal makes exactly one order, even when the event repeats; a failure rolls back everything |
| 3 | Order reads: list, detail, activity, tasks, summary counts | Both companies see the order; a third company gets `NOT_FOUND` |
| 4 | Milestone writes: production, shipment, inspection, shipping instructions, ship, delivered | Guards and error codes from section 6 behave as written |
| 5 | Payment settings, encryption, reauth, snapshots, masked reads, reveal, change warning, buyer acknowledgement | No plaintext in the database or logs; reveal is rate limited and audited |
| 6 | Payment steps: unlock rules, proofs, decisions, partial and L/C paths, duplicates, holds | Every row of the state table in section 4 has a test |
| 7 | Documents: slots by rule, uploads, versions, acceptance, issue checks, ZIP | The mismatch example from the design (“Khan Foods Trading” and “... LLC”) raises `name_mismatch` |
| 8 | Cancel, goods received, refunds, auto complete | Refund rows match the confirmed total; auto complete respects open disputes |
| 9 | Disputes: draft, send, snapshot, evidence, reply, review, proposal, resolution, deadlines; the staff API | Holds and releases of payment steps work; deadlines use working days |
| 10 | Reviews, replies, reports; `store_passport_stats` and the Module 2 passport route | Numbers match a hand calculation on seed data; nulls under 5 deals |
| 11 | Notifications, emails, all cron jobs, events on the stream | Each job runs twice with no second effect |
| 12 | Security pass: second company tests on every route, rate limits, log review, encryption key rotation drill | Section 9 checklist all green |
| 13 | Load pass and the hand over to the frontend (OpenAPI file, seed data, error code list) | Targets below met |

**Test plan**

| Level | Tool | What it proves |
| --- | --- | --- |
| Unit | pytest | `build_plan` for every terms code and for JPY; rounding always sums to the total; name normaliser cases (suffix kept, accents, punctuation); working day maths across weekends; passport formulas on small data sets; state machines accept only the listed transitions |
| Service | pytest with a real Postgres | Each rule in section 5: unlock triggers, partial payments, not received loop, cancel with refund, dispute hold and release, review eligibility, related party exclusion |
| Security | pytest | A second company and a viewer role against every route (expect `NOT_FOUND` or `FORBIDDEN`); bank details never appear in a response without `reveal`; no secret in logs; encrypted values differ for the same input |
| Concurrency | pytest with parallel tasks | Two seller confirmations at once give one result; double click on proof, cancel and dispute send; two disputes at once; a deal event delivered twice |
| Contract | Schemathesis on the OpenAPI file | No 500 on random valid and invalid input; every error uses the envelope |
| Jobs | pytest with a fake clock | Each job idempotent; reminders sent once; deadlines move at the right working day |
| End to end | Playwright with the frontend | Deal to order, payment in three steps, documents with a mismatch, dispute and resolution, review and passport update |

**Targets.** The order detail call answers in 150 ms at the 95th percentile with 50 active orders per company; payment and document lists in 100 ms; the ZIP of 40 files starts streaming in under 1 second; the nightly passport job handles 1,000 stores in under 2 minutes.

**Definition of done for Module 4**

- [ ] Every route in section 6 exists, matches the OpenAPI file, and is covered by tests for success, validation, permission and state errors.
- [ ] Every state change in section 4 has an actor, an audit line and a stream event.
- [ ] Bank details are encrypted, masked, revealed only through the audited call, and absent from logs, emails and caches.
- [ ] A second company cannot read or change any order, payment, document, dispute or review that is not its own.
- [ ] A repeated deal event, a repeated request with the same `Idempotency-Key` and a double click never create a second order, proof, decision, refund or dispute.
- [ ] The payment plan always adds up to the order total, in every supported currency.
- [ ] Disputes put the next payment on hold and release it again; auto complete never runs during a dispute.
- [ ] The passport numbers are reproducible from the order record and hidden below 5 deals.
- [ ] All jobs in section 7 are scheduled on Railway, idempotent and logged.
- [ ] The design conflicts in section 1 are sent to the design owner as a change list.

**Hand over to the frontend and to Module 5.** The frontend gets the generated OpenAPI file, the error code list, and seed data with one order in each status, one L/C order, one disputed order and one refund. Module 5 gets read access to `orders` (number, parties, total, currency, Incoterm, payment terms) and the right to link an invoice to an order; the proforma invoice slot accepts a Module 5 invoice as its file when that module is on.
