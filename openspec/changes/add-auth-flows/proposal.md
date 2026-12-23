## Why
Users must be able to sign up, verify, sign in, stay signed in, sign out and recover their password (doc sections 4, 6, 10 step 3).

## What Changes
- Supabase Auth REST client over httpx (never the shared supabase-py client).
- Endpoints: signup, verify-email, resend-verification, login, refresh, logout, forgot-password, reset-password, change-password.
- Password rule 12-128 characters with a breach check (HIBP range API, fail open and log).
- Login lock (5 per email, 20 per IP per 15 min), sign-up limit, forgot/resend limit; identical answers for unknown and known emails.
- Audit events for every auth action; welcome profile + company + owner membership created in one transaction (user deleted if it fails).

## Out of scope
Profile, company, team, notification settings, OTP and social login.
