## Why
Signed-in users need their profile, company and team (doc sections 4-7, 10 step 4).

## What Changes
- /v1/me (GET, PATCH), photo upload re-encoded to a 512 px WebP in a private bucket, signed links valid one hour.
- /v1/company (GET, PUT), reveal-numbers (owner/admin, audited); tax and registration numbers encrypted with versioned AES-256-GCM keys and shown masked.
- Members: list, change role (owner), remove (owner/admin; sessions end; last owner protected).
- Invitations: create (20/company/day), list, cancel, accept (hash-only tokens, 7 days, never creates an owner).
- One shared role check; new URLs deny by default.

## Out of scope
Notification settings, fx rates, admin or staff tools.
