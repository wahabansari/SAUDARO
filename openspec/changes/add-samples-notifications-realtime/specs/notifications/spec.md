## ADDED Requirements

### Requirement: One notify function
All Module 3 notices SHALL go through `notify()`, which checks preferences, writes the in-app row, pushes a live event when a stream is open and queues `email_outbox` per the kind table. No route sends email directly.

#### Scenario: Muted thread
- **WHEN** a thread is muted and a message arrives
- **THEN** no notification or email is created for that user

### Requirement: Safe email content
Emails SHALL contain no message text, prices, files or contact details, only a short line and one button to the site domain, a manage link and `List-Unsubscribe` (except security mail).

#### Scenario: Template scan
- **WHEN** every template is rendered with sample data
- **THEN** none contains the sample message text, price or phone number

### Requirement: Email worker
`send_emails` (every minute) SHALL take up to 100 queued rows with `FOR UPDATE SKIP LOCKED`, retry after 1, 5 and 30 minutes then mark `failed`; sending the same row twice is prevented. Quiet hours apply to email only.

#### Scenario: Provider error
- **WHEN** the provider fails once
- **THEN** the row stays queued with `attempts = 1` and a later `send_after`

### Requirement: Reminders and digests
Jobs `expiry_reminders` (hourly), `unread_email_check` (5 min, one email per thread after 10 unread minutes), `rfq_digest` (06:00 UTC) and `cleanup_*` SHALL be idempotent under advisory locks and alert after three consecutive failures.

#### Scenario: Reminder twice
- **WHEN** `expiry_reminders` runs twice
- **THEN** each RFQ or offer is reminded once

### Requirement: Notification routes
`GET /v1/notifications` (unread filter, cursor), `POST /v1/notifications/read` (`ids` or `all`), `GET /v1/me/unread` returning counts for the header; rows kept 90 days; a user reads only their own.

#### Scenario: Foreign id
- **WHEN** a user marks another user's notification read
- **THEN** it is ignored and nothing changes
