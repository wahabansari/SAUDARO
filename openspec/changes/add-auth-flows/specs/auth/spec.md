## ADDED Requirements

### Requirement: Sign up without revealing accounts
`POST /v1/auth/signup` SHALL answer 202 with a fixed message whether or not the email already exists.

#### Scenario: Existing email
- **WHEN** someone signs up with an email that has an account
- **THEN** the answer is identical to a new sign up

### Requirement: Password rule
Passwords SHALL be 12 to 128 characters, with no forced symbols, and rejected if found in a known breach list.

#### Scenario: Short password
- **WHEN** a 8-character password is sent on sign up, reset or change
- **THEN** the answer is 422 `VALIDATION_FAILED` naming the password field

### Requirement: Login
`POST /v1/auth/login` SHALL give the same 401 `AUTH_INVALID_CREDENTIALS` for a wrong email and a wrong password, and 403 `AUTH_EMAIL_NOT_VERIFIED` only after the password was correct.

#### Scenario: Unknown email
- **WHEN** an unknown email and a known email with a wrong password are tried
- **THEN** both answers are the same

### Requirement: Login lock
5 wrong passwords for one email in 15 minutes SHALL lock that email for 15 minutes, and 20 attempts from one IP in 15 minutes SHALL block that IP, with `AUTH_RATE_LIMITED` and `retry_after`.

#### Scenario: Sixth try
- **WHEN** a sixth attempt follows five wrong ones
- **THEN** the answer is 429 even if the password is now correct

### Requirement: Single-use refresh
Each refresh token SHALL work once; reuse SHALL end the whole session.

#### Scenario: Reused refresh token
- **WHEN** an already-used refresh token is sent
- **THEN** the answer is 401 `AUTH_SESSION_ENDED`

### Requirement: Password change ends other sessions
Changing or resetting a password SHALL sign out all other sessions, and reset SHALL send the owner a notice email.

#### Scenario: Reset
- **WHEN** a password is reset with a valid link
- **THEN** other sessions stop working and a notice is emailed
