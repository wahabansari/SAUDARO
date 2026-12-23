## ADDED Requirements

### Requirement: Tenant isolation at the database
Every table in schema `app` SHALL have Row Level Security forced and no policy for Supabase public roles; the API user SHALL be unable to change the schema.

#### Scenario: Audit log is append-only
- **WHEN** the API database user tries to UPDATE or DELETE an `audit_log` row
- **THEN** the database refuses it

### Requirement: Postgres rate limits
Login locks and request limits SHALL be counted in `app.rate_limits`, with no Redis.

#### Scenario: Window counting
- **WHEN** a key reaches its limit inside the window
- **THEN** further tries are refused until the window ends
