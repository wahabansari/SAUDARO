## ADDED Requirements

### Requirement: Send a quotation
`POST /v1/rfqs/{id}/quotes` SHALL need a published store, role sales/admin/owner, an `open` RFQ and a match, invite or private link; it creates one live quotation per store, creates or reuses the thread, and notifies the buyer.

#### Scenario: Not matched
- **WHEN** an unmatched store quotes
- **THEN** the answer is 403 `NOT_MATCHED`

#### Scenario: Company without a store
- **WHEN** a buyer-only company quotes
- **THEN** the answer is 403 `NO_STORE`

#### Scenario: Second quote
- **WHEN** a store with a live quotation sends another
- **THEN** the answer is 409 `QUOTE_EXISTS`

### Requirement: Quotation validation
Currency SHALL be supported, quantity above 0 and at most 100 times the RFQ quantity, Incoterm one of the 11 codes, validity 1 hour to 90 days, note at most 1,000 characters (HTML stripped). A price more than 50 times above or below the target SHALL return 422 `QUOTE_OUT_OF_RANGE` unless `confirm: true`.

#### Scenario: Mistyped price
- **WHEN** a price of 90000 is sent against a target of 900
- **THEN** the answer is 422 `QUOTE_OUT_OF_RANGE`, and resending with `confirm: true` succeeds

### Requirement: Revise and withdraw
`PATCH /v1/quotes/{id}` on a `sent` or `revised` quotation of an `open` RFQ SHALL bump `version` and copy the old values to `quotation_versions`; withdraw sets `withdrawn` and keeps the thread; an accepted quotation cannot be withdrawn. Job sets `expired` after `valid_until`.

#### Scenario: Revision history
- **WHEN** the price is revised twice
- **THEN** version is 3 and two version rows exist

### Requirement: Buyer-only quote list and compare
`GET /v1/rfqs/{id}/quotes` SHALL be for the buyer only, sortable by price, lead_time, rating, newest, filterable by `verified`, with server-computed tags (lowest price, fastest, top rated). `GET /v1/rfqs/{id}/compare` SHALL take up to 5 `quote_ids` and return terms, certificates, documents and response and on-time rates.

#### Scenario: Seller reads list
- **WHEN** a quoting store calls the list route
- **THEN** the answer is 404

#### Scenario: Six ids
- **WHEN** compare gets six ids
- **THEN** the answer is 422

### Requirement: Quotation PDF
`POST /v1/quotes/{id}/file` SHALL accept a PDF up to 10 MB, inspected like Module 2, stored privately and served only through signed links to the two companies.

#### Scenario: Wrong type
- **WHEN** a PNG renamed `.pdf` is uploaded
- **THEN** the answer is 415

### Requirement: Rate limits
Quotations: 50 a day per store, 10 a day in the first 7 days. RFQs: 10 created and 10 published a day per company, 3 created a day in the first 7 days.

#### Scenario: New store limit
- **WHEN** a 3-day-old store sends its 11th quotation in a day
- **THEN** the answer is 429 with `retry_after`
