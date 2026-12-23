## 1. Profile
- [x] 1.1 GET/PATCH /v1/me with output models that list fields one by one
- [ ] 1.2 Add Pillow back (removed from the skeleton while pip-audit reported CVE-2026-137940 with no fix) once a fixed release exists, then POST /v1/me/avatar (type check, pixel cap, WebP 512, private bucket)
## 2. Company
- [x] 2.1 AES-GCM encrypt/decrypt with key versions and row-bound AAD
- [x] 2.2 GET/PUT /v1/company and POST /v1/company/reveal-numbers (audited)
## 3. Team
- [x] 3.1 Members list, role change, removal with last-owner rule
- [x] 3.2 Invitations create/list/cancel/accept with email via the provider API
## 4. Verification
- [x] 4.1 Every URL tested for wrong company (404), wrong role (403) and no token (401)
