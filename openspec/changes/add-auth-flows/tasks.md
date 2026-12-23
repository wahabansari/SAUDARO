## 1. Foundations
- [x] 1.1 Supabase Auth client (signup, password login, refresh, logout, recover, verify)
- [x] 1.2 Password policy + breach check with tests
## 2. Endpoints
- [x] 2.1 POST /v1/auth/signup (same 202 for existing emails)
- [x] 2.2 POST /v1/auth/verify-email, /resend-verification
- [x] 2.3 POST /v1/auth/login with lock and audit; 403 only after a correct password
- [x] 2.4 POST /v1/auth/refresh, /logout (device or all)
- [x] 2.5 POST /v1/auth/forgot-password, /reset-password, /change-password (other sessions end)
## 3. Verification
- [x] 3.1 Tests: wrong email and wrong password give the same error, locks, rate limits, no secrets in logs
