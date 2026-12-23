## ADDED Requirements

### Requirement: Exchange rates
`GET /v1/fx-rates` SHALL be public and return rates and `as_of` for exactly USD, EUR, GBP, AED, PKR, INR, CNY and JPY, refreshed once a day.

#### Scenario: Read rates
- **WHEN** a client calls `GET /v1/fx-rates`
- **THEN** the answer lists the eight currencies and the time they were fetched
