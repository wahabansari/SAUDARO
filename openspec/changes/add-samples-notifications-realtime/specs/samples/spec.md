## ADDED Requirements

### Requirement: Request a sample
`POST /v1/samples` SHALL need a buyer with role sales, admin or owner and a product that offers samples (else 409 `SAMPLE_NOT_OFFERED`), quantity within the store maximum, a sample card message in a (reused or new) thread, 10 requests a day per buyer and 3 open per store.

#### Scenario: Product without samples
- **WHEN** a sample is requested for such a product
- **THEN** the answer is 409 `SAMPLE_NOT_OFFERED`

### Requirement: Delivery details are private
Delivery contact, phone and address SHALL be AES-256-GCM encrypted with AAD (table, column, row id), shown to the seller only after accept, hidden again 90 days after delivery, and never in logs, events, emails or notifications.

#### Scenario: Before accept
- **WHEN** the seller reads a requested sample
- **THEN** the delivery block is absent, and after accept it is present

### Requirement: Status flow
Statuses draft, requested, accepted/declined, shipped, delivered, cancelled move only by `accept`, `decline`, `ship` (courier and tracking), `delivered` (buyer), `cancel`; wrong order gives 409, wrong side 403, and each change updates the thread card and notifies the other company.

#### Scenario: Ship before accept
- **WHEN** the seller ships a requested sample
- **THEN** the answer is 409
