## ADDED Requirements

### Requirement: RFQ drafts
`POST /v1/rfqs` SHALL create a draft from any subset of fields; drafts are visible only to the buyer company. Create, edit, publish, extend, close need role sales, admin or owner; viewers read only. A company needs kind importer or both and a confirmed email.

#### Scenario: Partial draft
- **WHEN** a sales member posts only `product_name`
- **THEN** the answer is 201 with a draft RFQ and no number

#### Scenario: Viewer or foreign company
- **WHEN** a viewer creates a draft, or another company reads the id
- **THEN** the answers are 403 and 404

### Requirement: Publish validation
`POST /v1/rfqs/{id}/publish` SHALL check required fields, `quotes_due_at` in the future and at most 60 days away, `delivery_by` after it and at most 2 years ahead, at most 50 open RFQs per company, and then set status `open`, assign `RFQ-YYYY-NNNNN` from a yearly sequence, run the matcher and queue notifications in one transaction.

#### Scenario: Incomplete
- **WHEN** quantity and destination are missing
- **THEN** the answer is 422 `RFQ_INCOMPLETE` with `field_errors` naming both

#### Scenario: Private link shown once
- **WHEN** a `private_link` RFQ is published
- **THEN** the token is in the response once, only its SHA-256 is stored, and the RFQ is not matched or listed

### Requirement: Edit rules after quotes
With no quotation any field may change; once a quotation exists only deadline, delivery date, specs text and attachments may change, each edit writes an `rfq_events` row and notifies quoting stores.

#### Scenario: Price locked
- **WHEN** the buyer changes `incoterm` after a quote arrived
- **THEN** the answer is 409 `RFQ_LOCKED_FIELD`

### Requirement: Extend, close, cancel, expire
Extend needs a later date within 60 days of publish and status `open`; close needs `open` and keeps threads open; cancel only a draft or an `open` RFQ with no quotation; an RFQ with a quotation is never deleted. Job `expire_rfqs` (10 minutes, advisory lock) sets `expired` and marks live quotations `expired`.

#### Scenario: Extend a closed RFQ
- **WHEN** extend is called on a closed RFQ
- **THEN** the answer is 409 `RFQ_NOT_OPEN`

#### Scenario: Job runs twice
- **WHEN** `expire_rfqs` runs twice in a row
- **THEN** the second run changes nothing

### Requirement: Attachments
Up to 8 files, 20 MB each, PDF, JPG, PNG or XLSX, checked like Module 2 uploads (content type from bytes, PDF inspection, XLSX opened read only with macros refused), random names, download through 60 second signed links.

#### Scenario: Ninth file
- **WHEN** a ninth attachment is uploaded
- **THEN** the answer is 409 `ATTACHMENT_LIMIT`

#### Scenario: Macro workbook
- **WHEN** an XLSX with macros is uploaded
- **THEN** the answer is 415

### Requirement: Matcher and preview
Matching SHALL take published stores of non-suspended companies with a product in the category or a child, filter by visibility (`verified` = Level 2+, `invited` = invited only, `private_link` = nobody), supplier country, checked unexpired certificates and minimum years, score for ordering only (never payment), and store `rfq_matches`. `POST /v1/rfqs/match-preview` SHALL return only `{count}`, at most 30 an hour per user.

#### Scenario: No store names
- **WHEN** match-preview is called
- **THEN** the body contains only a count

#### Scenario: Daily cap
- **WHEN** a store is matched to a 21st RFQ in a day
- **THEN** it gets no per-RFQ notification and is added to the daily digest

### Requirement: Public board
`GET /v1/board` SHALL work for guests and return only open public RFQs with number, product, quantity, destination, Incoterm, quote count and closing date, plus totals; no buyer name, company, attachments, or a target price the buyer kept private. Guests are limited to 60 requests a minute per IP and 5 pages per query.

#### Scenario: Guest field list
- **WHEN** a guest lists the board
- **THEN** every item has exactly the public field list

#### Scenario: Full RFQ for a seller
- **WHEN** a store that has not quoted opens `/v1/board/{number}`
- **THEN** buyer name and attachments are absent; after it quotes they appear

### Requirement: Questions and answers
A matched or invited store may ask up to 10 questions a day (500 characters) on an open RFQ; only the buyer answers (1,000 characters, public or private). A public answer is shown to the buyer and the asking store.

#### Scenario: Question on a closed RFQ
- **WHEN** a store asks on a closed RFQ
- **THEN** the answer is 409 `RFQ_NOT_OPEN`

### Requirement: Visibility
An RFQ is readable by its buyer company, stores in `rfq_matches` or `rfq_invites`, and stores holding a quotation; everyone else gets 404, including RFQ numbers that exist. Sellers see only the quote count.

#### Scenario: Competing store
- **WHEN** a third store requests `/v1/rfqs/{id}/quotes`
- **THEN** the answer is 404
