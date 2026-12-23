"""Schema app, eight tables, row level security and grants (doc sections 3 and 5)."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = [
    "profiles",
    "companies",
    "company_members",
    "invitations",
    "notification_preferences",
    "audit_log",
    "rate_limits",
    "fx_rates",
]

UP = """
CREATE SCHEMA IF NOT EXISTS app;
REVOKE ALL ON SCHEMA app FROM PUBLIC;
GRANT USAGE ON SCHEMA app TO saudaro_app;

CREATE TABLE app.profiles (
  id uuid PRIMARY KEY,
  full_name text NOT NULL CHECK (char_length(full_name) BETWEEN 1 AND 120),
  job_title text CHECK (char_length(job_title) <= 120),
  phone text CHECK (phone ~ '^[0-9+ ]{7,20}$'),
  avatar_path text CHECK (char_length(avatar_path) <= 300),
  display_currency text NOT NULL DEFAULT 'USD' CHECK (display_currency IN ('USD','EUR','GBP','AED','PKR','INR','CNY','JPY')),
  language text NOT NULL DEFAULT 'en' CHECK (char_length(language) BETWEEN 2 AND 10),
  time_zone text NOT NULL DEFAULT 'UTC' CHECK (char_length(time_zone) BETWEEN 1 AND 64),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app.companies (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  legal_name text NOT NULL CHECK (char_length(legal_name) BETWEEN 2 AND 200),
  kind text NOT NULL CHECK (kind IN ('importer','exporter','both')),
  country text NOT NULL CHECK (country ~ '^[A-Z]{2}$'),
  city text CHECK (char_length(city) <= 100),
  address text CHECK (char_length(address) <= 300),
  website text CHECK (char_length(website) <= 300 AND website ~ '^https?://'),
  registration_no_enc bytea,
  registration_no_last4 text CHECK (char_length(registration_no_last4) <= 4),
  tax_no_enc bytea,
  tax_no_last4 text CHECK (char_length(tax_no_last4) <= 4),
  status text NOT NULL DEFAULT 'unverified' CHECK (status IN ('unverified','in_review','verified')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app.company_members (
  company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
  user_id uuid NOT NULL,
  role text NOT NULL CHECK (role IN ('owner','admin','sales','viewer')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','removed')),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (company_id, user_id)
);
-- One active company per user in Phase 1.
CREATE UNIQUE INDEX ux_company_members_one_active ON app.company_members (user_id) WHERE status = 'active';

CREATE TABLE app.invitations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
  email text NOT NULL CHECK (char_length(email) <= 254 AND email = lower(email)),
  role text NOT NULL CHECK (role IN ('admin','sales','viewer')),
  token_hash text NOT NULL UNIQUE CHECK (token_hash ~ '^[0-9a-f]{64}$'),
  invited_by uuid NOT NULL,
  expires_at timestamptz NOT NULL,
  accepted_at timestamptz,
  revoked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_invitations_company ON app.invitations (company_id, created_at DESC);

CREATE TABLE app.notification_preferences (
  user_id uuid NOT NULL,
  event_key text NOT NULL CHECK (char_length(event_key) BETWEEN 1 AND 60),
  email_enabled boolean NOT NULL,
  PRIMARY KEY (user_id, event_key)
);

CREATE TABLE app.audit_log (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  at timestamptz NOT NULL DEFAULT now(),
  actor_user_id uuid,
  company_id uuid,
  action text NOT NULL CHECK (char_length(action) BETWEEN 1 AND 80),
  ip inet,
  request_id text CHECK (char_length(request_id) <= 64),
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX ix_audit_log_at ON app.audit_log (at DESC);

CREATE TABLE app.rate_limits (
  key text NOT NULL CHECK (char_length(key) <= 200),
  window_start timestamptz NOT NULL,
  count integer NOT NULL DEFAULT 0,
  locked_until timestamptz,
  PRIMARY KEY (key, window_start)
);

CREATE TABLE app.fx_rates (
  quote text PRIMARY KEY CHECK (quote IN ('USD','EUR','GBP','AED','PKR','INR','CNY','JPY')),
  rate numeric(24,10) NOT NULL CHECK (rate > 0),
  as_of timestamptz NOT NULL,
  source text NOT NULL CHECK (char_length(source) <= 60)
);

-- Row level security is forced on every table. Only the two named database users have a policy: Supabase's public
-- roles (anon, authenticated) get none, so the Data API cannot read anything even if it were switched on.
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['profiles','companies','company_members','invitations','notification_preferences','audit_log','rate_limits','fx_rates'] LOOP
    EXECUTE format('ALTER TABLE app.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE app.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY migrator_all ON app.%I FOR ALL TO saudaro_migrator USING (true) WITH CHECK (true)', t);
    IF t <> 'audit_log' THEN
      EXECUTE format('CREATE POLICY app_all ON app.%I FOR ALL TO saudaro_app USING (true) WITH CHECK (true)', t);
      EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON app.%I TO saudaro_app', t);
    END IF;
  END LOOP;
END $$;

-- The audit log is append-only for the API: it may add rows and nothing else (not even read them).
CREATE POLICY app_insert ON app.audit_log FOR INSERT TO saudaro_app WITH CHECK (true);
GRANT INSERT ON app.audit_log TO saudaro_app;
"""


def _statements(script: str) -> list[str]:
    """asyncpg runs one statement per call, so the script is cut after each `;` that ends a line.

    The DO block holds `;` of its own, so it is cut out whole first and put back in order.
    """
    start = script.index("DO $$")
    end = script.index("END $$;", start) + len("END $$;")
    parts = _cut(script[:start]) + [script[start:end]] + _cut(script[end:])
    return parts


def _cut(chunk: str) -> list[str]:
    lines = [ln for ln in chunk.split("\n") if not ln.strip().startswith("--")]
    return [p.strip() for p in "\n".join(lines).split(";\n") if p.strip()]


def upgrade() -> None:
    for statement in _statements(UP):
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP SCHEMA app CASCADE")
