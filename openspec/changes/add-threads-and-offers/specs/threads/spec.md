## ADDED Requirements

### Requirement: Thread privacy
A thread SHALL belong to exactly two companies and be readable only by their members; any other id or caller gets 404, even a company that quoted on the same RFQ. Staff read a thread only with an open report, each read audit logged with a reason.

#### Scenario: Third company
- **WHEN** a competing seller requests thread, messages, files or offers of another pair
- **THEN** every answer is 404 and the database policy also returns no rows

### Requirement: Create or reuse
`POST /v1/threads` with `{product_id}` or `{store_id, rfq_id}` SHALL return the existing thread for that buyer, seller and RFQ or product, or create one; blocked pairs get 403 `BLOCKED`; suspended companies cannot create.

#### Scenario: Same pair twice
- **WHEN** the same buyer opens the same product thread twice
- **THEN** both calls return one thread id

### Requirement: Send a message
Sending SHALL require a member with role sales, admin or owner of one of the two companies, an open thread, no block, text cleaned (HTML removed, 1 to 2,000 characters), and a `client_id` unique per thread. The row, `last_message_id` and the event are one transaction. A repeated `client_id` returns the first message with 200.

#### Scenario: Retry
- **WHEN** the same `client_id` is posted twice
- **THEN** one message exists and both answers carry its id

#### Scenario: Closed thread
- **WHEN** a message is sent to a closed thread
- **THEN** the answer is 409 `THREAD_CLOSED`

#### Scenario: Viewer
- **WHEN** a viewer sends
- **THEN** the answer is 403

### Requirement: Contact guard
Before a deal exists, emails, phone numbers (found by `phonenumbers` using the sender's country), links and "whatsapp/wechat/telegram" followed by digits SHALL be replaced by "[contact hidden until the deal is agreed]", `masked` set, the response carries `masked_warning: true`, and the original is kept for staff 30 days. After a deal, phone numbers and emails between the two parties pass; links stay masked.

#### Scenario: Phone in text
- **WHEN** "call me on +92 300 1234567" is sent before a deal
- **THEN** the stored body hides the number and the response has `masked_warning: true`

#### Scenario: After the deal
- **WHEN** the thread status is `deal` and a phone number is sent
- **THEN** it is stored unchanged, but a URL is still masked

### Requirement: Messages are not edited
Messages SHALL never be edited. The sender may hide their own message within 5 minutes (`hidden_at`, a "message removed" line); later 409 `TOO_LATE`, someone else's 403.

#### Scenario: Delete after six minutes
- **WHEN** the sender deletes a 6-minute-old message
- **THEN** the answer is 409 `TOO_LATE`

### Requirement: Paging and read state
Messages order by bigint id: newest 30 first, `before=<id>` upward, `after=<id>` for replay, limit 1 to 50, signed cursors. `POST /v1/threads/{id}/read` sets the user's `last_read_message_id` (never moving back) and the list shows unread counts of the other company's messages.

#### Scenario: Read goes forward only
- **WHEN** an older id is posted after a newer one
- **THEN** the stored value stays at the newer id

### Requirement: Files
Thread files SHALL be up to 20 MB, at most 100 per thread, 30 uploads an hour per user, same checks as Module 2, served via `GET /v1/threads/{id}/files/{fid}/link` as 60 second signed links after the thread check.

#### Scenario: Foreign file id
- **WHEN** a member of another thread requests the link
- **THEN** the answer is 404 and no link is made

### Requirement: Mute, block, report
Mute is per user and silences notifications only. Block is per company (admin or owner): the blocked side cannot send or start threads (`BLOCKED`) but can read history. Reports accept target types `thread` and `message`.

#### Scenario: Blocked sender
- **WHEN** a blocked company posts a message
- **THEN** the answer is 403 `BLOCKED`

### Requirement: Message limits
30 messages a minute and 600 an hour per user; 10 a minute per thread for a user with no earlier reply from the other side; typing events one per 3 seconds per thread.

#### Scenario: Cold flood
- **WHEN** an unanswered user sends 11 messages in a minute to one thread
- **THEN** the 11th is 429
