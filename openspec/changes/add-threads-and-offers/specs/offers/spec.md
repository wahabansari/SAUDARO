## ADDED Requirements

### Requirement: One pending offer
A thread SHALL have at most one `pending` offer, enforced by a partial unique index. Either company may send an offer when none is pending; `POST /v1/threads/{id}/offers` while the other side's offer is pending is a counter, which sets the parent `countered` and the new one `pending` in one transaction. Own pending offer gives 409 `OFFER_PENDING_OWN`.

#### Scenario: Two counters at once
- **WHEN** two counters arrive for one pending offer
- **THEN** exactly one succeeds and one pending offer remains

### Requirement: Offer terms and validity
An offer holds price, currency, qty, unit, incoterm, port, payment terms, lead time, validity (1 hour to 14 days, default 48), note up to 500 characters; counters may change those but not the product or RFQ. The card reads numbers from the `offers` row only. Job `expire_offers` runs every 5 minutes and adds a system message.

#### Scenario: Expired offer
- **WHEN** accept or counter targets an expired offer
- **THEN** the answer is 409 `OFFER_EXPIRED`

### Requirement: First offers
A quotation SHALL create the first offer of its thread; in a product thread the buyer may start with an offer.

#### Scenario: Quote creates offer
- **WHEN** a store sends a quotation
- **THEN** the thread has a pending offer and a system message "Quotation sent"

### Requirement: Accept exactly what was shown
`POST /v1/offers/{id}/accept` SHALL need role admin or owner on the receiving company, an `Idempotency-Key`, and `offer_hash` of the terms. Inside one transaction with the thread row locked it sets `accepted`, writes `deals` with frozen terms and a server-computed total (price times qty, 2 decimals), sets the thread `deal`, quotation `accepted`, RFQ `awarded`, adds the system message, notifies both and writes a `deal.agreed` outbox row.

#### Scenario: Offer changed
- **WHEN** the hash does not match the pending offer
- **THEN** the answer is 409 `OFFER_CHANGED` and no deal exists

#### Scenario: Sender accepts own offer
- **WHEN** the sending company accepts
- **THEN** the answer is 403 `NOT_RECEIVER`

#### Scenario: Sales member accepts
- **WHEN** a sales member accepts
- **THEN** the answer is 403

#### Scenario: Double accept
- **WHEN** two accepts arrive at once, or the same key twice
- **THEN** one deal exists and both answers return it

### Requirement: Deal is read only
A deal's terms SHALL never be edited. Later accepted offers update the same deal only while `status = agreed`; once Module 4 sets `handed_over` the terms lock. `GET /v1/deals/{id}` is for the two companies only.

#### Scenario: Locked deal
- **WHEN** an offer is accepted after `handed_over`
- **THEN** the deal terms do not change

### Requirement: Withdraw, history, negotiations
The sender may withdraw a pending offer. `GET /v1/threads/{id}/offers` returns price history; `GET /v1/negotiations` returns counts (active, awaiting reply), best offer per product and table rows.

#### Scenario: Withdraw by receiver
- **WHEN** the receiving company withdraws
- **THEN** the answer is 403

### Requirement: Offer invariants
For any random sequence of send, counter, withdraw, expire and accept there SHALL never be two pending offers or an accepted offer whose price changed (hypothesis property test).

#### Scenario: Random sequences
- **WHEN** 500 generated sequences run
- **THEN** the invariants hold in all
