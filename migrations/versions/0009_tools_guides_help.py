"""Module 6: tools, guides and help (docs/backend-module6.md section 3).

Reference tables are filled by `python -m saudaro_api.cli content sync`, never by the web API (read only for it).
Differences from the doc, all on purpose: the existing `fx_rates` table stays the latest snapshot and `fx_history`
keeps one row per day for the sanity checks; the display currency stays on `profiles` (Module 1), so there is no
`user_preferences` table.
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

# Tables the web API may write. Everything else is read only for it.
WRITABLE = [
    "user_consents", "calc_prefills", "landed_cost_estimates", "tool_usage_daily", "tool_seen",
    "support_tickets", "support_attachments", "content_feedback", "feedback_seen", "help_search_misses",
]  # fmt: skip
READ_ONLY = [
    "site_settings", "fx_history", "incoterms", "hs_groups", "hs_parents", "hs_codes", "hs_aliases", "hs_notes",
    "tariff_countries", "tariff_rates", "ports", "container_types", "units", "glossary_terms", "faq_items",
    "help_topics", "help_articles", "content_sync_runs",
]  # fmt: skip
NEW_TABLES = READ_ONLY + WRITABLE
CURRENCIES = "'USD','EUR','GBP','AED','PKR','INR','CNY','JPY'"
TS = "timestamptz NOT NULL DEFAULT now()"

STATEMENTS = [
    """CREATE OR REPLACE FUNCTION app.f_unaccent(text) RETURNS text
       LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
       AS $$ SELECT app.unaccent('app.unaccent'::regdictionary, $1) $$""",
    """CREATE OR REPLACE FUNCTION app.f_join(text[]) RETURNS text
       LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT AS $$ SELECT array_to_string($1, ' ') $$""",
    # ------------------------------------------------------------------ A. settings and rates
    "CREATE TABLE app.site_settings (key text PRIMARY KEY, value jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())",
    f"""CREATE TABLE app.fx_history (
      day date NOT NULL, currency char(3) NOT NULL CHECK (currency IN ({CURRENCIES})),
      per_usd numeric(20,10) NOT NULL CHECK (per_usd > 0), source text NOT NULL, fetched_at {TS},
      PRIMARY KEY (day, currency))""",
    f"""CREATE TABLE app.user_consents (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES app.profiles(id) ON DELETE CASCADE,
      version integer NOT NULL, choice text NOT NULL CHECK (choice IN ('essential','all')), created_at {TS})""",
    "CREATE INDEX ix_user_consents_user ON app.user_consents (user_id, created_at DESC)",
    # ------------------------------------------------------------------ B. reference data
    """CREATE TABLE app.incoterms (
      code text PRIMARY KEY, name text NOT NULL, edition text NOT NULL, group_letter char(1) NOT NULL,
      sea_only boolean NOT NULL DEFAULT false, summary text NOT NULL, good_for text NOT NULL, risk_passes text NOT NULL,
      stages jsonb NOT NULL, calc_rule jsonb NOT NULL, sort integer NOT NULL)""",
    "CREATE TABLE app.hs_groups (slug text PRIMARY KEY, label text NOT NULL, chapters text[] NOT NULL, sort integer NOT NULL)",
    "CREATE TABLE app.hs_parents (code text PRIMARY KEY CHECK (code ~ '^[0-9]{2}([0-9]{2})?$'), level text NOT NULL CHECK (level IN ('chapter','heading')), title text NOT NULL)",
    """CREATE TABLE app.hs_codes (
      code6 text PRIMARY KEY CHECK (code6 ~ '^[0-9]{6}$'), chapter text NOT NULL, heading text NOT NULL,
      description text NOT NULL, plain_words text CHECK (char_length(plain_words) <= 240),
      examples text[] NOT NULL DEFAULT '{}', keywords text[] NOT NULL DEFAULT '{}', group_slug text REFERENCES app.hs_groups(slug),
      edition text NOT NULL, content_hash text)""",
    """ALTER TABLE app.hs_codes ADD COLUMN search tsvector GENERATED ALWAYS AS (
      setweight(to_tsvector('english', app.f_unaccent(coalesce(description,''))), 'A') ||
      setweight(to_tsvector('english', app.f_unaccent(coalesce(plain_words,''))), 'B') ||
      setweight(to_tsvector('simple', app.f_unaccent(app.f_join(keywords))), 'B')) STORED""",
    "CREATE INDEX hs_codes_search_idx ON app.hs_codes USING gin (search)",
    "CREATE INDEX hs_codes_desc_trgm ON app.hs_codes USING gin (description app.gin_trgm_ops)",
    "CREATE INDEX hs_codes_code_prefix ON app.hs_codes (code6 text_pattern_ops)",
    """CREATE TABLE app.hs_aliases (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), term text NOT NULL, code6 text NOT NULL REFERENCES app.hs_codes(code6) ON DELETE CASCADE,
      weight smallint NOT NULL DEFAULT 1, UNIQUE (term, code6))""",
    "CREATE INDEX hs_aliases_term_trgm ON app.hs_aliases USING gin (term app.gin_trgm_ops)",
    """CREATE TABLE app.hs_notes (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), scope_code text NOT NULL CHECK (scope_code ~ '^[0-9]{2}([0-9]{2}([0-9]{2})?)?$'),
      country_code char(2), kind text NOT NULL CHECK (kind IN ('document','check')), text text NOT NULL, sort integer NOT NULL DEFAULT 0)""",
    "CREATE INDEX ix_hs_notes_scope ON app.hs_notes (scope_code)",
    """CREATE TABLE app.tariff_countries (
      country_code char(2) PRIMARY KEY, name text NOT NULL, currency char(3) NOT NULL,
      valuation_basis text NOT NULL CHECK (valuation_basis IN ('CIF','FOB')), tax_label text NOT NULL,
      tax_rate numeric(6,3) NOT NULL CHECK (tax_rate BETWEEN 0 AND 100), tax_base text NOT NULL DEFAULT 'customs_plus_duty',
      checked_on date NOT NULL, source_url text NOT NULL, active boolean NOT NULL DEFAULT true)""",
    """CREATE TABLE app.tariff_rates (
      country_code char(2) NOT NULL REFERENCES app.tariff_countries(country_code) ON DELETE CASCADE,
      code6 text NOT NULL REFERENCES app.hs_codes(code6) ON DELETE CASCADE,
      duty_pct numeric(6,3) NOT NULL CONSTRAINT duty_range CHECK (duty_pct >= 0 AND duty_pct <= 200),
      rate_note text, source_url text NOT NULL, checked_on date NOT NULL, PRIMARY KEY (country_code, code6))""",
    "CREATE TABLE app.ports (unlocode text PRIMARY KEY, name text NOT NULL, country_code char(2) NOT NULL, is_sea boolean NOT NULL DEFAULT true, is_air boolean NOT NULL DEFAULT false)",
    "CREATE INDEX ports_name_trgm ON app.ports USING gin (name app.gin_trgm_ops)",
    "CREATE TABLE app.container_types (code text PRIMARY KEY, label text NOT NULL, payload_t numeric(6,2) NOT NULL, inside_length_m numeric(4,1) NOT NULL)",
    """CREATE TABLE app.units (
      code text PRIMARY KEY, label text NOT NULL, kind text NOT NULL CHECK (kind IN ('weight','count','length','area','volume')),
      to_tonne numeric(20,10))""",
    # ------------------------------------------------------------------ C. guide content
    """CREATE TABLE app.glossary_terms (
      slug text PRIMARY KEY, term text NOT NULL, definition text NOT NULL, letter char(1) NOT NULL,
      aliases text[] NOT NULL DEFAULT '{}', related text[] NOT NULL DEFAULT '{}',
      status text NOT NULL DEFAULT 'published' CHECK (status IN ('draft','published','retired')), content_hash text, updated_at timestamptz NOT NULL DEFAULT now())""",
    """ALTER TABLE app.glossary_terms ADD COLUMN search tsvector GENERATED ALWAYS AS (
      setweight(to_tsvector('english', app.f_unaccent(term || ' ' || app.f_join(aliases))), 'A') ||
      setweight(to_tsvector('english', app.f_unaccent(definition)), 'C')) STORED""",
    "CREATE INDEX glossary_search_idx ON app.glossary_terms USING gin (search)",
    """CREATE TABLE app.faq_items (
      id text PRIMARY KEY, topic text NOT NULL CHECK (topic IN ('buyers','sellers','payments','shipping')),
      question text NOT NULL, answer text NOT NULL, sort integer NOT NULL DEFAULT 0,
      status text NOT NULL DEFAULT 'published' CHECK (status IN ('draft','published','retired')), content_hash text, updated_at timestamptz NOT NULL DEFAULT now())""",
    """ALTER TABLE app.faq_items ADD COLUMN search tsvector GENERATED ALWAYS AS (
      setweight(to_tsvector('english', app.f_unaccent(question)), 'A') ||
      setweight(to_tsvector('english', app.f_unaccent(answer)), 'C')) STORED""",
    "CREATE INDEX faq_search_idx ON app.faq_items USING gin (search)",
    "CREATE TABLE app.help_topics (slug text PRIMARY KEY, title text NOT NULL, blurb text NOT NULL, sort integer NOT NULL DEFAULT 0, audience text NOT NULL DEFAULT 'both')",
    """CREATE TABLE app.help_articles (
      slug text PRIMARY KEY CHECK (slug ~ '^[a-z0-9-]{3,80}$'), topic_slug text NOT NULL REFERENCES app.help_topics(slug),
      title text NOT NULL, summary text NOT NULL, blocks jsonb NOT NULL, audience text NOT NULL DEFAULT 'both' CHECK (audience IN ('buyer','seller','both')),
      related text[] NOT NULL DEFAULT '{}', sort integer NOT NULL DEFAULT 0,
      status text NOT NULL DEFAULT 'published' CHECK (status IN ('draft','published','retired')),
      reviewed_on date, content_hash text NOT NULL, body_text text NOT NULL DEFAULT '', updated_at timestamptz NOT NULL DEFAULT now())""",
    """ALTER TABLE app.help_articles ADD COLUMN search tsvector GENERATED ALWAYS AS (
      setweight(to_tsvector('english', app.f_unaccent(title)), 'A') ||
      setweight(to_tsvector('english', app.f_unaccent(summary)), 'B') ||
      setweight(to_tsvector('english', app.f_unaccent(body_text)), 'C')) STORED""",
    "CREATE INDEX help_articles_search_idx ON app.help_articles USING gin (search)",
    "CREATE TABLE app.help_search_misses (norm_query text PRIMARY KEY, count integer NOT NULL DEFAULT 1, last_seen date NOT NULL DEFAULT current_date)",
    f"""CREATE TABLE app.content_sync_runs (
      id bigserial PRIMARY KEY, kind text NOT NULL, started_at {TS}, finished_at timestamptz,
      added integer NOT NULL DEFAULT 0, changed integer NOT NULL DEFAULT 0, removed integer NOT NULL DEFAULT 0,
      status text NOT NULL DEFAULT 'running', error text, files_hash text)""",
    # ------------------------------------------------------------------ D. tools
    f"""CREATE TABLE app.calc_prefills (
      token_hash bytea PRIMARY KEY, payload jsonb NOT NULL, expires_at timestamptz NOT NULL, used_at timestamptz, created_at {TS})""",
    f"""CREATE TABLE app.landed_cost_estimates (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES app.profiles(id) ON DELETE CASCADE,
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE, name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80),
      inputs jsonb NOT NULL, result jsonb NOT NULL, fx_day date, tariff_checked_on date, created_at {TS})""",
    "CREATE INDEX ix_estimates_company ON app.landed_cost_estimates (company_id, created_at DESC)",
    "CREATE TABLE app.tool_usage_daily (day date NOT NULL, tool text NOT NULL, runs integer NOT NULL DEFAULT 0, visitors integer NOT NULL DEFAULT 0, PRIMARY KEY (day, tool))",
    "CREATE TABLE app.tool_seen (day date NOT NULL, tool text NOT NULL, visitor_hash bytea NOT NULL, PRIMARY KEY (day, tool, visitor_hash))",
    # ------------------------------------------------------------------ E. support and feedback
    "CREATE SEQUENCE app.support_ref_seq",
    f"""CREATE TABLE app.support_tickets (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), ref text NOT NULL UNIQUE,
      user_id uuid REFERENCES app.profiles(id) ON DELETE SET NULL, company_id uuid REFERENCES app.companies(id) ON DELETE SET NULL,
      name_enc bytea NOT NULL, email_enc bytea NOT NULL, email_hash bytea NOT NULL,
      topic text NOT NULL CHECK (topic IN ('account','rfq','order','payment','verification','invoice','bug','other')),
      linked_kind text CHECK (linked_kind IN ('order','rfq','other')), linked_ref text, linked_id uuid, error_ref text,
      message text NOT NULL, status text NOT NULL DEFAULT 'new' CHECK (status IN ('new','answered','closed')),
      ip_hash bytea NOT NULL, idem_hash bytea UNIQUE, email_sent_at timestamptz, created_at {TS})""",
    "CREATE INDEX ix_tickets_email_hash ON app.support_tickets (email_hash, created_at)",
    "CREATE INDEX ix_tickets_created ON app.support_tickets (created_at)",
    f"""CREATE TABLE app.support_attachments (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), ticket_id uuid REFERENCES app.support_tickets(id) ON DELETE CASCADE,
      storage_key text NOT NULL, original_name text NOT NULL, mime text NOT NULL, size_bytes integer NOT NULL, sha256 text NOT NULL,
      uploader_hash bytea NOT NULL, expires_at timestamptz, created_at {TS})""",
    "CREATE INDEX ix_support_att_ticket ON app.support_attachments (ticket_id)",
    f"""CREATE TABLE app.content_feedback (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), page_key text NOT NULL, vote text NOT NULL CHECK (vote IN ('yes','no')),
      comment text CHECK (char_length(comment) <= 500), user_id uuid REFERENCES app.profiles(id) ON DELETE SET NULL,
      visitor_hash bytea NOT NULL, day date NOT NULL DEFAULT current_date, created_at {TS}, UNIQUE (day, page_key, visitor_hash))""",
    "CREATE TABLE app.feedback_seen (day date NOT NULL, page_key text NOT NULL, visitor_hash bytea NOT NULL, PRIMARY KEY (day, page_key, visitor_hash))",
]

RLS = f"""
DO $$
DECLARE t text; ro text[] := ARRAY[{",".join(f"'{t}'" for t in READ_ONLY)}];
BEGIN
  FOREACH t IN ARRAY ARRAY[{",".join(f"'{t}'" for t in NEW_TABLES)}] LOOP
    EXECUTE format('ALTER TABLE app.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE app.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY migrator_all ON app.%I FOR ALL TO saudaro_migrator USING (true) WITH CHECK (true)', t);
    EXECUTE format('CREATE POLICY app_all ON app.%I FOR ALL TO saudaro_app USING (true) WITH CHECK (true)', t);
    IF t = ANY (ro) THEN
      EXECUTE format('GRANT SELECT ON app.%I TO saudaro_app', t);
    ELSE
      EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON app.%I TO saudaro_app', t);
    END IF;
  END LOOP;
END $$
"""

LOCKS = [
    "GRANT USAGE, SELECT ON SEQUENCE app.support_ref_seq TO saudaro_app",
    # The daily rates job runs as the API role (like fx_rates in Module 2) and keeps one row per day for the checks.
    "GRANT INSERT, UPDATE ON app.fx_history TO saudaro_app",
    "GRANT EXECUTE ON FUNCTION app.f_unaccent(text), app.f_join(text[]) TO saudaro_app",
    # `content sync`, the CLI and the tariff jobs write the reference tables as the API role, so they are given the
    # write grant too. Web routes never write them: no router imports these models for writing (a test checks this).
    "GRANT INSERT, UPDATE, DELETE ON app.site_settings, app.incoterms, app.hs_groups, app.hs_parents, app.hs_codes, "
    "app.hs_aliases, app.hs_notes, app.tariff_countries, app.tariff_rates, app.ports, app.container_types, app.units, "
    "app.glossary_terms, app.faq_items, app.help_topics, app.help_articles, app.content_sync_runs TO saudaro_app",
    "GRANT USAGE, SELECT ON SEQUENCE app.content_sync_runs_id_seq TO saudaro_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)
    op.execute(RLS)
    for statement in LOCKS:
        op.execute(statement)


def downgrade() -> None:
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS app.{table} CASCADE")
    op.execute("DROP SEQUENCE IF EXISTS app.support_ref_seq")
    op.execute("DROP FUNCTION IF EXISTS app.f_join(text[])")
    op.execute("DROP FUNCTION IF EXISTS app.f_unaccent(text)")
