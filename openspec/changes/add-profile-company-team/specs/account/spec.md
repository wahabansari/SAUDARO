## ADDED Requirements

### Requirement: Company comes from the membership
The company SHALL always be read from the signed-in user's membership row and never from the request; another company's data SHALL answer 404.

#### Scenario: Other company's id
- **WHEN** a user of company A requests a company B resource
- **THEN** the answer is 404, the same as for missing data

### Requirement: Roles
Owner, admin, sales and viewer SHALL be checked in one shared function; viewers and sales SHALL get 403 on edit URLs; admins SHALL NOT remove or change an owner; the last owner SHALL NOT be removed or demoted.

#### Scenario: Viewer edits company
- **WHEN** a viewer calls `PUT /v1/company`
- **THEN** the answer is 403 `FORBIDDEN`

### Requirement: Sensitive numbers
Registration and tax numbers SHALL be stored encrypted, shown masked (last 4), and revealed in full only to owners and admins with an audit row.

#### Scenario: Reveal
- **WHEN** an admin calls `POST /v1/company/reveal-numbers`
- **THEN** full numbers are returned and an audit row is written

### Requirement: Invitations
Invitations SHALL store only the SHA-256 hash of the token, expire after 7 days, never grant the owner role, and answer 410 `INVITE_EXPIRED` when expired, used or cancelled.

#### Scenario: Used invitation
- **WHEN** an accepted invitation token is used again
- **THEN** the answer is 410 `INVITE_EXPIRED`
