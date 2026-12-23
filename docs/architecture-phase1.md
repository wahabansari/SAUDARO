# SAUDARO Backend Architecture: Phase 1

Text export of the design document https://claude.ai/artifact/N8yn8dQtvMrasgCr5UXb7f (tables are flattened; the Doc is the source of truth for layout).
# SAUDARO Backend Architecture: Phase 1
 · 

## 1. Scope
Phase 1 builds only sign up, sign in and the account screens that already exist in the design, using email and password with JWT. This document covers the backend only: services, data, APIs, security and flows. Nothing else is built until this part is safe and working.
In Phase 1
- Sign up with email and password, verify email by a link

- Sign in, stay signed in, sign out

- Forgot password and reset password by a link

- Change password (Account screen)

- Profile: name, job title, phone number, photo, display currency

- Company profile: legal name, country, type, address, website, tax and registration number

- Team: invite members by email, roles, remove a member

- Notification settings (email on or off per event)

- Public helpers: exchange rates for the currency selector, a health check

Not in Phase 1
- No OTP, no phone verification, no two-factor login, no social login

- No chat, RFQs, products, orders, payments or invoices

- No admin or staff tools

- No Redis, no job queue, no extra services


## 2. Architecture and stack
Module 1 is one FastAPI service that sits in front of Supabase. Any client (the web app now, a mobile app later) is just a caller of the /v1 API over HTTPS; nothing in this document depends on how the client is built.
Part
Choice
Job in Module 1

API
Python, FastAPI, Pydantic
Every URL, every business rule, all input checks

Database
Postgres on Supabase, private schema app
Profiles, companies, team, audit log, rate limits, exchange rates

Login
Supabase Auth
Stores users and password hashes, issues JWTs, sends verify and reset emails

Email sender
Resend or Brevo
Supabase sends login emails through its SMTP; FastAPI sends invitation and notice emails through the provider API

File storage
Supabase Storage, private bucket
Profile photos

Hosting
Railway: one FastAPI service and one daily scheduled job
Runs the API and refreshes exchange rates. Secrets live in Railway variables

Supabase Auth is used only for login. App tables stay in our own schema and are reached only by FastAPI. The Supabase Data API is switched off, so nothing can read the database except through our API.

### How one request travels
- The client sends an HTTPS request to /v1/... with the header Authorization: Bearer <access token>. Public URLs need no token.

- FastAPI gives the request an id, adds security headers, checks the CORS origin and cuts off bodies over 1 MB.

- The rate limit for this URL and caller is checked in app.rate_limits.

- The JWT is verified: signature, expiry, issuer, audience.

- The user’s company and role are loaded from company_members.

- The role is checked against what this URL allows.

- The body is validated; unknown fields are rejected.

- The action runs in one database transaction, always filtered by the company id.

- A security-relevant action writes its audit row in the same transaction.

- The answer is sent in the standard format; any error uses the error envelope in section 6.

The client talks only to the API. The API alone talks to Supabase Auth, Postgres, Storage and the email sender; a daily job refreshes exchange rates.

## 3. Data security
Every request passes the same five gates, and the database refuses anything that gets past them by mistake. No other door into the data exists.
- One entry point. Only FastAPI is reachable from outside. The database, Supabase Auth admin functions and storage are reached only by FastAPI.

- Who are you. FastAPI checks the JWT on every request: signature, expiry, issuer and audience. No valid token, no data.

- Which company. The company is read from the user’s membership row, never from anything the client sends. Every query adds that company filter.

- What may you do. The role (owner, admin, sales, viewer) is checked before the action runs.

- Database last line. Row Level Security is on for every table with no policy for the public Supabase roles, the Data API is off, and FastAPI connects with a limited database user that cannot change the audit log.

Rules that apply everywhere
- Tokens travel only in the Authorization header over HTTPS, never in URLs or logs. The access token lives 15 minutes, so a stolen one is useful only briefly.

- Passwords exist only inside Supabase Auth as hashes. Our tables never hold them.

- Tax and registration numbers are encrypted before saving and shown masked (last 4 characters).

- Secrets (service key, database password, encryption key) live only in Railway variables, never in code or logs.

- Logs never contain passwords, tokens or full tax numbers.

- Login, password reset and invitation answers are identical whether or not an email exists, so nobody can test who has an account.

- Failed logins, password changes and role changes are written to an append-only audit log.

- Use separate Supabase projects for testing and for real data. Turn on two-factor login on the Supabase, Railway and GitHub accounts of everyone on the team.


## 4. Login: email, password and JWT
Supabase Auth stores passwords and issues the JWT. FastAPI sits in front of it, so there is one place for limits, checks and the audit log. The client never calls Supabase directly. No OTP, phone code or second factor is used in Module 1.

### Tokens
Token
Lifetime
How it is sent

Access token (JWT)
15 minutes
Authorization: Bearer header on every signed-in request

Refresh token
7 days, single use, replaced at every refresh
Only in the body of /v1/auth/refresh and /v1/auth/logout

Email link token
1 hour, single use
Inside the emailed link; the client passes its token_hash to the verify or reset URL

FastAPI verifies each JWT against Supabase’s public signing keys (signature, expiry, issuer, audience authenticated). It holds no secret that could create a token. If a refresh token is used twice, Supabase ends that whole session.

### Password rule
At least 12 characters, at most 128. No forced symbols. Rejected if it appears in a known breach list (checked with a range query, so the password never leaves our server). Same rule on sign up, reset and change.

### Flows
Flow
Steps

Sign up
POST /v1/auth/signup with role, name, company, email, password. The API checks the password rule, creates the Supabase user, then a profile, a company and an owner membership in one transaction (if that fails, the new user is deleted). Supabase emails a verify link. The answer is always the same, even if the email already exists

Verify email
The link carries a token_hash. The client sends it to /v1/auth/verify-email; the API confirms it with Supabase and returns a session. A person should press a confirm step first so email scanners cannot use up the link

Sign in
POST /v1/auth/login. Wrong email and wrong password give the same error. Unverified email is reported only after the password was correct. Every failure is audited

Stay signed in
The client calls /v1/auth/refresh before the 15 minutes end, or after AUTH_TOKEN_EXPIRED. The old refresh token stops working. Reuse of an old one ends the whole session

Sign out
/v1/auth/logout ends this device, or every device when asked

Forgot password
/v1/auth/forgot-password always answers the same. Maximum 3 emails per address per hour

Reset password
The link carries a token_hash. New password goes to /v1/auth/reset-password. All other sessions are signed out and the owner gets a notice email

Change password
Signed-in user sends current and new password. All other sessions are signed out

Edit profile or company
The API checks the role, validates, saves, and audits. Tax and registration numbers are encrypted before saving

Invite a teammate
Owner or admin posts email and role to /v1/company/invitations. The API stores only the hash of a random token and emails the link. Valid 7 days. Maximum 20 per company per day

Accept an invitation
POST /v1/invitations/accept with the token. The API checks hash, expiry and that it was not used or cancelled, then creates the membership and marks it accepted. A new person also sends name and password; the invitation proves the email, so no second verify email. Someone who already belongs to a company gets CONFLICT

Remove a member
Owner or admin deletes the member. Their sessions are ended at once. The last owner cannot be removed

Login protection: 5 wrong passwords for one email in 15 minutes locks that email for 15 minutes, and 20 attempts from one IP in 15 minutes blocks that IP. The lock is stored in our own Postgres table, so Redis is not needed.

## 5. Database tables
Eight tables, all in a private schema named app. Supabase keeps users and password hashes in its own auth schema. Ids are uuid, times are UTC, text lengths are limited in both the API and the database.
Table
Holds
Key columns

profiles
One row per user, same id as the Supabase user
full_name, job_title, phone, avatar_path, display_currency, language, time_zone

companies
The business account
legal_name, kind (importer, exporter, both), country, city, address, website, registration_no and tax_no (encrypted, plus last 4), status (unverified, in_review, verified)

company_members
Who belongs to which company
company_id, user_id, role (owner, admin, sales, viewer), status

invitations
Pending team invites
company_id, email, role, token_hash, expires_at (7 days), accepted_at, revoked_at

notification_preferences
Email on or off per event
user_id, event_key, email_enabled

audit_log
Append-only record of security events
at, actor_user_id, company_id, action, ip, request_id, metadata

rate_limits
Counters for login lock and request limits
key, window_start, count

fx_rates
Exchange rates for the currency selector
quote, rate, as_of, source

Rules:
- One active company membership per user in Phase 1. A company always keeps at least one owner.

- An invitation can never create an owner. Only the SHA-256 hash of the invite token is stored.

- Registration and tax numbers use AES-256-GCM encryption with the key in a Railway variable. The full number is shown only to owners and admins, on request, and each reveal is logged.

- Currencies allowed: USD, EUR, GBP, AED, PKR, INR, CNY, JPY.

- Profile photos are re-encoded by the API (JPEG, PNG or WebP up to 2 MB, saved as a 512 px WebP) before they go to a private bucket. Reads use links that expire in one hour.

- Exchange rates refresh once a day from one rates provider that covers PKR; pick it when building.


## 6. API list
All URLs start with /v1, speak JSON and are served over HTTPS only. “Auth” means a valid JWT is required. Every response carries a request_id that also appears in the audit log.

### Public (no login)
Method and URL
Sends
Returns
Errors

POST /v1/auth/signup
role, full_name, company_name, country, email, password, accepted_terms
202 with a fixed message
422 validation, 429 limit

POST /v1/auth/verify-email
token_hash
200 with session and user summary
400 link invalid or expired

POST /v1/auth/resend-verification
email
202 fixed message
429 limit

POST /v1/auth/login
email, password
200 with session and user summary
401 wrong email or password, 403 email not verified, 429 locked

POST /v1/auth/refresh
refresh token
200 with a new session
401 session ended

POST /v1/auth/forgot-password
email
202 fixed message
429 limit

POST /v1/auth/reset-password
token_hash, new_password
200 with a new session
400 link invalid, 422 weak password

GET /v1/fx-rates
none
rates for the 8 currencies, as_of
none

GET /v1/health
none
status ok
none

POST /v1/invitations/accept
token, plus signup fields if no account yet
200
410 expired or used


### Signed in (Auth)
Method and URL
Who
Sends
Returns

POST /v1/auth/logout
any
scope: this device or all
204

POST /v1/auth/change-password
any
current_password, new_password
204

GET /v1/me
any
none
profile, company summary, role

PATCH /v1/me
any
name, job title, phone, display currency, language, time zone
updated profile

POST /v1/me/avatar
any
image file up to 2 MB
avatar link

GET /v1/me/notification-preferences
any
none
list of events with on or off

PUT /v1/me/notification-preferences
any
list of events with on or off
saved list

GET /v1/company
any member
none
company with masked numbers

PUT /v1/company
owner, admin
company fields
updated company

POST /v1/company/reveal-numbers
owner, admin
none
full registration and tax numbers, logged

GET /v1/company/members
any member
none
member list

PATCH /v1/company/members/{user_id}
owner
role
updated member

DELETE /v1/company/members/{user_id}
owner, admin
none
204

POST /v1/company/invitations
owner, admin
email, role
201, invite emailed

GET /v1/company/invitations
owner, admin
none
open invitations

DELETE /v1/company/invitations/{id}
owner, admin
none
204


### Error format
Every error has the same shape:
Code
HTTP
Meaning

VALIDATION_FAILED
422
A field is wrong; field_errors names each field

AUTH_INVALID_CREDENTIALS
401
Wrong email or password

AUTH_EMAIL_NOT_VERIFIED
403
Password correct, email not confirmed

AUTH_TOKEN_EXPIRED
401
Access token ended; refresh and retry

AUTH_SESSION_ENDED
401
Refresh failed; sign in again

AUTH_LINK_INVALID
400
Email link expired or already used

AUTH_RATE_LIMITED
429
Too many tries; retry_after seconds included

FORBIDDEN
403
Role does not allow this action

NOT_FOUND
404
Not found, or belongs to another company (same answer for both)

CONFLICT
409
For example, removing the last owner

INVITE_EXPIRED
410
Invitation expired, used or cancelled

INTERNAL_ERROR
500
Our fault; only the request_id is shown, details stay in logs


## 7. Limits and boundaries
Input limits (checked by the API and the database)
Field
Limit

Email
up to 254 characters, valid format, stored in lower case

Password
12 to 128 characters

Full name, job title
1 to 120 characters

Company legal name
2 to 200 characters

Phone
7 to 20 characters: digits, plus, spaces

Website
http or https address, up to 300 characters

Request body
up to 1 MB; the photo upload up to 2 MB

Unknown fields in a request
Rejected, not ignored

Rate limits
Action
Limit

Login
5 wrong tries per email and 20 per IP in 15 minutes

Sign up
5 per IP per hour

Forgot password and resend verification
3 per email per hour

Invitations
20 per company per day

Signed-in requests
120 per minute per user

Who can do what
Action
Owner
Admin
Sales
Viewer

See company and team
Yes
Yes
Yes
Yes

Edit company profile
Yes
Yes
No
No

Reveal tax and registration numbers
Yes
Yes
No
No

Invite or remove members
Yes
Yes
No
No

Change roles
Yes
No
No
No

Edit own profile and settings
Yes
Yes
Yes
Yes

Hard boundaries
- The company is always taken from the signed-in user’s membership, never from the request.

- Another company’s data answers 404, the same as data that does not exist.

- An admin cannot remove or change an owner. The last owner cannot be removed or demoted.

- CORS allows only the web app address set in the APP_BASE_URL variable. Security headers are on every response (HSTS, no framing, no content sniffing).

- Errors shown to callers never reveal stack traces, table names or whether an email has an account.


## 8. Technology and libraries
Everything is Python 3.12 or newer, managed with uv (lock file committed, versions pinned). Versions and exact function names must be checked against each library’s current documentation when building.

### Libraries and how to use them
Need
Library
How to use it

Web framework
FastAPI with Uvicorn
One APIRouter per area (auth, me, company, members, invitations, fx). Run behind Railway’s proxy and trust forwarded IP headers only from that proxy. Turn off /docs and /openapi.json in production

Validation
Pydantic v2
Separate input and output models per URL. Inputs use extra="forbid" and length limits. Outputs list only the fields to return, so token_hash or *_enc columns can never leak

Settings
pydantic-settings
Read all secrets from environment variables at startup; use SecretStr; refuse to start if one is missing

Database
SQLAlchemy 2.0 (async) with asyncpg, migrations with Alembic
Parameterised queries only, never string-built SQL. One transaction per request. Use the Supabase pooler in session mode; if transaction mode is chosen, turn off asyncpg’s prepared-statement cache

Login service calls
httpx
Call the Supabase Auth REST endpoints directly (sign up, password login, refresh, logout, recover, verify). A shared Supabase client object keeps one session in memory, which is unsafe for many users at once

JWT check
PyJWT with cryptography
Verify with Supabase’s public keys (see code below). Allow only the named algorithms

Field encryption
cryptography (AES-GCM)
See code below

Password breach check
httpx to the Haveibeenpwned range API
Send only the first 5 characters of the password’s SHA-1, with the padding header on. If the service is down, allow the password but log it; the length rule still applies

Email validation
email-validator (used by Pydantic)
Lower-case emails before saving or comparing

Emails we send
Resend or Brevo API, with Jinja2 templates
Autoescape on. Plain templates for invitation, password changed and new member notices

Photo upload
python-multipart and Pillow
Read at most 2 MB, check the real image type, set a maximum pixel count, re-save as WebP at 512 × 512

Storage calls
httpx to Supabase Storage with the service key
Private bucket; hand out signed links that last one hour

Logging
structlog (JSON)
Add the request id to every line; a processor removes keys named password, token, authorization, secret, number

Daily job
A Railway cron service running a Python script
Fetches rates and upserts fx_rates. No Celery, no queue

Tests
pytest, pytest-asyncio, httpx AsyncClient
Run against a test Supabase project or a local Postgres. Cover wrong-company, wrong-role, expired-token and rate-limit cases for every URL

Code safety
ruff, mypy, pip-audit, bandit, gitleaks
Run in CI on every push. A failure blocks the merge


### Checking the JWT
 dict:
    key = jwks.get_signing_key_from_jwt(token).key
    return jwt.decode(
        token, key,
        algorithms=["ES256", "RS256"],          # never "none", never HS256 here
        audience="authenticated",
        issuer=f"{SUPABASE_URL}/auth/v1",
        options={"require": ["exp", "sub", "aud", "iss"]},
        leeway=10,
    )]]>The key fetch is a blocking call, so run this function in FastAPI’s thread pool. Any error becomes AUTH_TOKEN_EXPIRED (if only the expiry failed) or a plain 401.

### Encrypting tax and registration numbers
 bytes:
    nonce = os.urandom(12)
    return bytes([version]) + nonce + AESGCM(key).encrypt(nonce, value.encode(), aad)

def decrypt(blob: bytes, keys: dict[int, bytes], aad: bytes) -> str:
    version, nonce, data = blob[0], blob[1:13], blob[13:]
    return AESGCM(keys[version]).decrypt(nonce, data, aad).decode()]]>Use a 32-byte key per version, kept in the FIELD_ENC_KEYS Railway variable. The aad is the table, column and row id (for example companies:tax_no:<company id>), so a stored value copied to another row fails to decrypt. To rotate: add a new version, write new values with it, and run a script that re-encrypts old rows.

### Invitation tokens

### Headers on every response
A small middleware adds Strict-Transport-Security: max-age=31536000; includeSubDomains, X-Content-Type-Options: nosniff, Referrer-Policy: no-referrer, Content-Security-Policy: default-src 'none'; frame-ancestors 'none', and Cache-Control: no-store on every auth and account answer.

## 9. Security hardening
The rule is that no single mistake should expose data: each layer below assumes the one before it has failed.

### Controls by layer
Layer
Controls

Network
HTTPS only, HSTS on. The database connection requires SSL. The client never receives the Supabase address or keys, so Supabase is reachable only by someone who already knows them. Trust X-Forwarded-For only from Railway’s proxy, or rate limits can be dodged by faking it

Identity
JWT checked on every request with a fixed algorithm list. Access token 15 minutes. Set Supabase’s JWT expiry to 900 seconds, refresh-token rotation on, and reuse detection on. Passwords: 12 or more characters, breach list, bcrypt hashes held by Supabase. Same message for unknown email and wrong password

Tenant isolation
Company id comes from the membership row only. IDs in URLs are random UUIDs, never counting numbers. Each query is filtered by company, and a test calls every URL with another company’s ids and expects 404

Roles
Checked in one shared function, not in each handler. New URLs deny by default until a role list is set

Input
Pydantic with extra="forbid", field lengths, body size cap of 1 MB, JSON only. Parameterised SQL only. Website values must be http or https and are never fetched by the server, so there is no request-forgery path

Output
Response models list fields one by one. Errors carry a code, a message and a request id, never a stack trace. Auth and account answers are sent with Cache-Control: no-store

Data at rest
Supabase encrypts its storage. On top of that, tax and registration numbers use AES-GCM with a key that is not in the database, so a stolen database copy alone does not reveal them. Only the last 4 characters are shown by default

Files
Photos are decoded and re-encoded, so hidden data and fake image files are removed. Private bucket, one-hour links, file name chosen by us

Abuse
Login lock, per-IP and per-user limits in Postgres, invitation cap per company, same answers for existing and new emails

Secrets
Only in Railway variables, one set per environment, never in git, logs or error messages. Service key and encryption key are readable by the API service only. gitleaks runs in CI and GitHub secret scanning is on

Database access
saudaro_app can read and write app tables, can only add to audit_log, and cannot change the schema. A separate migrator user runs migrations from CI. Row Level Security is forced on all tables

Supply chain
Locked, pinned dependencies. pip-audit and Dependabot weekly. Minimal Docker image that runs as a non-root user

People
Two-factor login on Supabase, Railway, GitHub, the email provider and the domain registrar for every team member. Nobody works with real data on a personal laptop without disk encryption


### Audit log events
Sign up, login success and failure, lock, logout, refresh reuse, password reset requested and completed, password changed, email verified, profile and company edits (field names only, not values), tax number reveal, invitation sent, accepted and cancelled, role change, member removal. Each row has time, user, company, IP, request id and action.

### Known risks and what we do about them
Risk
What we do

Supabase Auth’s own login URL is public by design, so someone who knows the project address and key could try passwords there and skip our lock
Keep the address and keys out of every client. Turn on Supabase’s own rate limits. Strong password rule and breach check reduce guessing. Supabase also offers CAPTCHA protection if attacks appear, to be added then, not now

Sign up by the same route could be used to create fake accounts
Same measures; also the 5-per-hour sign up limit on our URL, and unverified accounts cannot do anything until the email link is used

Stolen access token
Useful for 15 minutes only. Changing or resetting a password signs out all other sessions. A team member removed by an owner loses sessions at once

Mail scanner opens a verify or reset link
The link needs a person’s confirm step before it is used, and each token works once

Encryption key lost or leaked
Keys are versioned. Lost key: the numbers must be entered again. Leaked key: add a new version, re-encrypt, remove the old one

Supabase or Railway outage
The API returns 503 and no data is lost. Backups: turn on Supabase’s paid daily backups before real users arrive, and test one restore


### If something goes wrong
- Rotate the Supabase service key, database passwords and FIELD_ENC_KEYS, in that order.

- Rotate the Supabase JWT signing key, which signs every user out.

- Read the audit log for the time window and list affected companies.

- Tell the affected users, and fix the cause before turning the service back on.


## 10. Build order and checklist
- Create two Supabase projects (test and real). Turn off the Data API, create the private app schema and the limited database user, and set up the email sender with SPF, DKIM and DMARC.

- Create the FastAPI project: settings from environment variables, error format, request ids, JWT check, rate limit table, audit log.

- Build sign up, verify, login, refresh, logout, forgot and reset password, change password.

- Build /me, company, team, invitations and notification settings.

- Add the daily exchange-rate job and /v1/fx-rates.

- Write automated API tests for every URL, including wrong-company and wrong-role cases, then deploy to Railway with secrets in variables.

Done when
- A new user can sign up, confirm by email link, sign in, refresh, sign out and reset a password

- A wrong password and an unknown email give the same error

- A user from company A gets 404 on every company B URL

- A viewer gets 403 on every edit URL

- Every signed-in URL answers 401 without a valid token

- The database and Supabase Auth cannot be reached except through the API

- Passwords and tokens appear in no log

- Rate limits and the login lock work

- Test and real data are in separate Supabase projects, with backups on before real users arrive

