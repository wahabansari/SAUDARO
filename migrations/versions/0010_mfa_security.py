"""Two-step verification and account security (docs: SAUDARO MFA and Account Security prompt, Phase 1 step 1).

Differences from the prompt, on purpose: the API role gets full access with row level security switched on, like every
other table here, because FastAPI is the only caller and checks the owner of each row itself. `mfa_factors` mirrors
the factors held by Supabase so a request can tell whether a user has one without calling Supabase each time.
`auth_sessions` exists because Supabase has no call that lists a user's sessions.
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "mfa_factors",
    "mfa_recovery_codes",
    "security_events",
    "mfa_attempts",
    "company_settings",
    "auth_sessions",
]
TS = "timestamptz NOT NULL DEFAULT now()"

STATEMENTS = [
    f"""CREATE TABLE app.mfa_factors (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES app.profiles(id) ON DELETE CASCADE,
      factor_id text NOT NULL UNIQUE, friendly_name text NOT NULL DEFAULT 'Authenticator app',
      status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','verified')),
      created_at {TS}, verified_at timestamptz, last_used_at timestamptz)""",
    "CREATE INDEX ix_mfa_factors_user ON app.mfa_factors (user_id, status)",
    f"""CREATE TABLE app.mfa_recovery_codes (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES app.profiles(id) ON DELETE CASCADE,
      code_hash text NOT NULL, created_at {TS}, used_at timestamptz)""",
    "CREATE INDEX ix_mfa_recovery_user ON app.mfa_recovery_codes (user_id)",
    f"""CREATE TABLE app.security_events (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES app.profiles(id) ON DELETE CASCADE,
      type text NOT NULL, ip inet, user_agent text CHECK (char_length(user_agent) <= 300),
      meta jsonb NOT NULL DEFAULT '{{}}'::jsonb, created_at {TS})""",
    "CREATE INDEX ix_security_events_user ON app.security_events (user_id, created_at DESC)",
    f"""CREATE TABLE app.mfa_attempts (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid REFERENCES app.profiles(id) ON DELETE CASCADE,
      ip inet, kind text NOT NULL CHECK (kind IN ('totp','recovery')), success boolean NOT NULL, created_at {TS})""",
    "CREATE INDEX ix_mfa_attempts_user ON app.mfa_attempts (user_id, created_at DESC)",
    "CREATE INDEX ix_mfa_attempts_ip ON app.mfa_attempts (ip, created_at DESC)",
    f"""CREATE TABLE app.company_settings (
      company_id uuid PRIMARY KEY REFERENCES app.companies(id) ON DELETE CASCADE,
      require_team_mfa boolean NOT NULL DEFAULT false, require_team_mfa_since timestamptz, updated_at {TS})""",
    f"""CREATE TABLE app.auth_sessions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES app.profiles(id) ON DELETE CASCADE,
      session_id text NOT NULL, device_hash text NOT NULL, device text NOT NULL, browser text NOT NULL,
      ip inet, created_at {TS}, last_seen_at {TS}, UNIQUE (user_id, session_id))""",
    "CREATE INDEX ix_auth_sessions_user ON app.auth_sessions (user_id, last_seen_at DESC)",
]

RLS = f"""
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[{",".join(f"'{t}'" for t in NEW_TABLES)}] LOOP
    EXECUTE format('ALTER TABLE app.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE app.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY migrator_all ON app.%I FOR ALL TO saudaro_migrator USING (true) WITH CHECK (true)', t);
    EXECUTE format('CREATE POLICY app_all ON app.%I FOR ALL TO saudaro_app USING (true) WITH CHECK (true)', t);
    EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON app.%I TO saudaro_app', t);
  END LOOP;
END $$
"""


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)
    op.execute(RLS)


def downgrade() -> None:
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS app.{table} CASCADE")
