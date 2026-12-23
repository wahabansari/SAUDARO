# platform Specification

## Purpose
The cross-cutting behavior every URL gets: request ids, security headers, size limit, CORS, the error envelope, token verification and safe logging. Implemented in `src/saudaro_api`.

## Requirements

### Requirement: Request identity
Every response SHALL carry the request id in the `X-Request-ID` header, and the same id SHALL appear on every log line of that request.

#### Scenario: Health check
- **WHEN** a client calls `GET /v1/health`
- **THEN** the answer is 200 with `status: ok` and a `request_id` equal to the `X-Request-ID` header

### Requirement: Health check for monitors
`/v1/health` SHALL answer both GET and HEAD, and the API SHALL NOT redirect trailing-slash URLs.

#### Scenario: Monitor and slash
- **WHEN** a monitor sends `HEAD /v1/health`, or a client calls `/v1/health/`
- **THEN** the HEAD answer is 200 and the slash URL answers 404 with no redirect

### Requirement: Security headers
Every response SHALL include HSTS, `nosniff`, `Referrer-Policy: no-referrer` and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`.

#### Scenario: Header present on errors
- **WHEN** a client requests an unknown URL
- **THEN** the 404 answer carries the same security headers

### Requirement: Standard error envelope
Every error SHALL have the shape `{error:{code,message,request_id}}`, with `field_errors` for validation and no stack trace, table name or input value.

#### Scenario: Unknown URL
- **WHEN** a client requests an unknown URL
- **THEN** the answer is 404 with exactly `code`, `message` and `request_id`, and `Cache-Control: no-store`

### Requirement: Body size cap
The API SHALL refuse request bodies above 1 MB with `PAYLOAD_TOO_LARGE` (413).

#### Scenario: Oversized body
- **WHEN** a client sends more than 1,000,000 bytes
- **THEN** the answer is 413 with code `PAYLOAD_TOO_LARGE`

#### Scenario: Streamed body without Content-Length
- **WHEN** a client streams more than 1,000,000 bytes in chunks
- **THEN** the answer is still 413 (never 400) and is not cacheable

### Requirement: CORS
The API SHALL allow cross-origin calls only from the origin in `APP_BASE_URL`.

#### Scenario: Foreign origin
- **WHEN** a preflight request comes from another origin
- **THEN** no `Access-Control-Allow-Origin` header is returned

### Requirement: Interactive docs off in production
`/docs` and `/openapi.json` SHALL NOT be served when `ENVIRONMENT=production`.

#### Scenario: Production docs
- **WHEN** the app runs in production and a client requests `/docs`
- **THEN** the answer is 404

### Requirement: Access token check
Signed-in URLs SHALL verify the Bearer JWT against Supabase's public keys using only ES256 and RS256, with issuer, audience `authenticated`, `exp`, `sub` and a 10 second leeway.

#### Scenario: Missing, expired or forged token
- **WHEN** the token is missing, signed by another key, or has the wrong audience or issuer
- **THEN** the answer is 401 `AUTH_SESSION_ENDED`
- **AND WHEN** it is only expired, the code is `AUTH_TOKEN_EXPIRED`

### Requirement: Safe logging
Log processors SHALL redact keys containing password, token, authorization, secret, number, key or cookie.

#### Scenario: Secret in a log field
- **WHEN** a log call includes `password="x"`
- **THEN** the written line shows `[redacted]`
