## ADDED Requirements

### Requirement: Stream
`GET /v1/stream` SHALL return Server-Sent Events with the same session as other routes, at most 3 streams per user and 2,000 per instance (503 with `Retry-After` beyond), a comment heartbeat every 20 seconds and a `reauth` event when the access token would expire.

#### Scenario: Fourth stream
- **WHEN** a user opens a fourth stream
- **THEN** the answer is 429

### Requirement: Postgres delivery
Writes SHALL call `pg_notify('sd_events', ids)` inside their transaction; each instance keeps one LISTEN connection and fans events to per-user bounded queues (100). Payloads hold ids and types only, and each event is checked against the user's companies before sending.

#### Scenario: Rolled back write
- **WHEN** a message transaction rolls back
- **THEN** no event is delivered

#### Scenario: Outsider
- **WHEN** a user outside a thread has a stream open
- **THEN** no event for that thread reaches them

### Requirement: Replay and slow clients
Reconnecting with `Last-Event-ID` SHALL replay missed message and `thread_events` rows in order; a client whose queue fills is disconnected and replays on reconnect without harming others.

#### Scenario: Dropped stream
- **WHEN** 5 messages arrive during a disconnect
- **THEN** reconnect delivers all 5 in order

### Requirement: Typing and presence
Typing is a 5-second event, at most one per 3 seconds per thread; `last_seen_at` updates at most once a minute, a user is online for 2 minutes after the last heartbeat, visible only to the other company in a shared thread and hideable in settings.

#### Scenario: Presence off
- **WHEN** a user turned presence off
- **THEN** the other company sees no online state
