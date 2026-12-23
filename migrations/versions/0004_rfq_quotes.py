"""Module 3, part 1: RFQs, matching, questions, quotations (doc `backend-module3.md` sections 3, 4 and 6).

The API role reads and writes these tables through the routes only; every route filters by the company taken from the
membership row. Appends-only tables (events, versions) have no UPDATE or DELETE for the API role.
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "rfqs",
    "rfq_attachments",
    "rfq_invites",
    "rfq_matches",
    "rfq_questions",
    "rfq_events",
    "quotations",
    "quotation_versions",
]
INSERT_ONLY_FOR_API = ["rfq_events", "quotation_versions"]
CURRENCIES = "'USD','EUR','GBP','AED','PKR','INR','CNY','JPY'"
INCOTERMS = "'EXW','FCA','CPT','CIP','DAP','DPU','DDP','FAS','FOB','CFR','CIF'"

STATEMENTS = [
    # One counter per year: RFQ-2026-00418. The number is assigned at publish, so drafts burn none.
    """CREATE TABLE app.rfq_counters (
      year integer PRIMARY KEY,
      last_value integer NOT NULL DEFAULT 0
    )""",
    """CREATE FUNCTION app.next_rfq_number() RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, pg_temp AS $$
    DECLARE y integer := extract(year FROM now() AT TIME ZONE 'UTC')::integer; n integer;
    BEGIN
      INSERT INTO app.rfq_counters (year, last_value) VALUES (y, 1)
      ON CONFLICT (year) DO UPDATE SET last_value = app.rfq_counters.last_value + 1
      RETURNING last_value INTO n;
      RETURN 'RFQ-' || y || '-' || lpad(n::text, 5, '0');
    END $$""",
    f"""CREATE TABLE app.rfqs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      number text UNIQUE,
      buyer_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      created_by uuid NOT NULL,
      status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','open','closed','expired','awarded','cancelled')),
      product_name text CHECK (char_length(product_name) BETWEEN 3 AND 140),
      category_id uuid REFERENCES app.categories(id),
      hs_code text CHECK (hs_code ~ '^[0-9.]{{4,12}}$'),
      specs text CHECK (char_length(specs) <= 3000),
      quantity numeric(15,3) CHECK (quantity > 0),
      unit text CHECK (char_length(unit) BETWEEN 1 AND 20),
      target_price numeric(14,2) CHECK (target_price > 0),
      target_currency text CHECK (target_currency IN ({CURRENCIES})),
      target_visible boolean NOT NULL DEFAULT false,
      quotes_due_at timestamptz,
      delivery_by date,
      sample_pref text NOT NULL DEFAULT 'none' CHECK (sample_pref IN ('none','free','paid_ok')),
      incoterm text CHECK (incoterm IN ({INCOTERMS})),
      payment_terms text CHECK (char_length(payment_terms) <= 200),
      dest_country text CHECK (dest_country ~ '^[A-Z]{{2}}$'),
      dest_port text CHECK (char_length(dest_port) <= 100),
      packaging text[] NOT NULL DEFAULT '{{}}',
      visibility text NOT NULL DEFAULT 'verified' CHECK (visibility IN ('verified','invited','private_link')),
      link_hash text UNIQUE,
      required_cert_ids uuid[] NOT NULL DEFAULT '{{}}' CHECK (cardinality(required_cert_ids) <= 6),
      supplier_country text CHECK (supplier_country ~ '^[A-Z]{{2}}$'),
      min_supplier_years smallint CHECK (min_supplier_years BETWEEN 0 AND 50),
      billing_name text CHECK (char_length(billing_name) <= 140),
      tax_no_enc bytea,
      billing_address text CHECK (char_length(billing_address) <= 400),
      invoice_currency text CHECK (invoice_currency IN ({CURRENCIES})),
      invoice_prefs jsonb NOT NULL DEFAULT '{{}}',
      published_at timestamptz,
      closed_at timestamptz,
      awarded_quote_id uuid,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      CHECK (status = 'draft' OR number IS NOT NULL)
    )""",
    "CREATE INDEX ix_rfqs_board ON app.rfqs (status, category_id, published_at DESC)",
    "CREATE INDEX ix_rfqs_buyer ON app.rfqs (buyer_company_id, status, created_at DESC)",
    "CREATE INDEX ix_rfqs_due ON app.rfqs (quotes_due_at) WHERE status = 'open'",
    """CREATE TABLE app.rfq_attachments (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      rfq_id uuid NOT NULL REFERENCES app.rfqs(id) ON DELETE CASCADE,
      file_path text NOT NULL,
      name text CHECK (char_length(name) <= 200),
      mime text NOT NULL,
      size_bytes integer NOT NULL CHECK (size_bytes BETWEEN 1 AND 20971520),
      sha256 text NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_rfq_attachments_rfq ON app.rfq_attachments (rfq_id)",
    """CREATE TABLE app.rfq_invites (
      rfq_id uuid NOT NULL REFERENCES app.rfqs(id) ON DELETE CASCADE,
      store_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      invited_by uuid NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (rfq_id, store_company_id)
    )""",
    """CREATE TABLE app.rfq_matches (
      rfq_id uuid NOT NULL REFERENCES app.rfqs(id) ON DELETE CASCADE,
      store_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      score numeric(6,2) NOT NULL DEFAULT 0,
      notified_at timestamptz,
      PRIMARY KEY (rfq_id, store_company_id)
    )""",
    "CREATE INDEX ix_rfq_matches_store ON app.rfq_matches (store_company_id, notified_at DESC)",
    """CREATE TABLE app.rfq_questions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      rfq_id uuid NOT NULL REFERENCES app.rfqs(id) ON DELETE CASCADE,
      store_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      question text NOT NULL CHECK (char_length(question) BETWEEN 3 AND 500),
      answer text CHECK (char_length(answer) <= 1000),
      answered_by uuid,
      answered_at timestamptz,
      is_public boolean NOT NULL DEFAULT false,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_rfq_questions_rfq ON app.rfq_questions (rfq_id, created_at)",
    """CREATE TABLE app.rfq_events (
      id bigserial PRIMARY KEY,
      rfq_id uuid NOT NULL REFERENCES app.rfqs(id) ON DELETE CASCADE,
      kind text NOT NULL CHECK (kind IN
        ('posted','matched','edited','quote_received','quote_revised','extended','closed','expired','awarded','cancelled')),
      actor_company_id uuid,
      detail jsonb NOT NULL DEFAULT '{}',
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_rfq_events_rfq ON app.rfq_events (rfq_id, id)",
    f"""CREATE TABLE app.quotations (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      rfq_id uuid NOT NULL REFERENCES app.rfqs(id) ON DELETE CASCADE,
      seller_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      created_by uuid NOT NULL,
      product_id uuid REFERENCES app.products(id) ON DELETE SET NULL,
      status text NOT NULL DEFAULT 'sent'
        CHECK (status IN ('sent','revised','declined','withdrawn','accepted','expired')),
      version integer NOT NULL DEFAULT 1,
      price numeric(14,2) NOT NULL CHECK (price > 0),
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      qty_available numeric(15,3) NOT NULL CHECK (qty_available > 0),
      unit text NOT NULL CHECK (char_length(unit) BETWEEN 1 AND 20),
      incoterm text NOT NULL CHECK (incoterm IN ({INCOTERMS})),
      port text CHECK (char_length(port) <= 100),
      payment_terms text CHECK (char_length(payment_terms) <= 200),
      lead_time_days integer CHECK (lead_time_days BETWEEN 0 AND 730),
      moq numeric(15,3) CHECK (moq > 0),
      sample_policy text NOT NULL DEFAULT 'none' CHECK (sample_policy IN ('free','paid','none')),
      valid_until timestamptz NOT NULL,
      note text CHECK (char_length(note) <= 1000),
      file_path text,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    # One live quotation per store per RFQ; a withdrawn or expired one frees the slot.
    "CREATE UNIQUE INDEX ux_quotation_live ON app.quotations (rfq_id, seller_company_id) "
    "WHERE status IN ('sent','revised','accepted')",
    "CREATE INDEX ix_quotations_rfq ON app.quotations (rfq_id, status)",
    "CREATE INDEX ix_quotations_seller ON app.quotations (seller_company_id, created_at DESC)",
    """CREATE TABLE app.quotation_versions (
      quotation_id uuid NOT NULL REFERENCES app.quotations(id) ON DELETE CASCADE,
      version integer NOT NULL,
      price numeric(14,2) NOT NULL,
      currency text NOT NULL,
      qty_available numeric(15,3) NOT NULL,
      payment_terms text,
      lead_time_days integer,
      valid_until timestamptz NOT NULL,
      changed_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (quotation_id, version)
    )""",
    "ALTER TABLE app.rfqs ADD CONSTRAINT fk_rfqs_awarded FOREIGN KEY (awarded_quote_id) "
    "REFERENCES app.quotations(id) ON DELETE SET NULL",
]

RLS = f"""
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[{",".join(f"'{t}'" for t in NEW_TABLES)}] LOOP
    EXECUTE format('ALTER TABLE app.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE app.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY migrator_all ON app.%I FOR ALL TO saudaro_migrator USING (true) WITH CHECK (true)', t);
    IF t = ANY (ARRAY[{",".join(f"'{t}'" for t in INSERT_ONLY_FOR_API)}]) THEN
      EXECUTE format('CREATE POLICY app_read ON app.%I FOR SELECT TO saudaro_app USING (true)', t);
      EXECUTE format('CREATE POLICY app_add ON app.%I FOR INSERT TO saudaro_app WITH CHECK (true)', t);
      EXECUTE format('GRANT SELECT, INSERT ON app.%I TO saudaro_app', t);
    ELSE
      EXECUTE format('CREATE POLICY app_all ON app.%I FOR ALL TO saudaro_app USING (true) WITH CHECK (true)', t);
      EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON app.%I TO saudaro_app', t);
    END IF;
  END LOOP;
END $$
"""

LOCKS = [
    # The counter is reachable only through app.next_rfq_number().
    "ALTER TABLE app.rfq_counters ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE app.rfq_counters FORCE ROW LEVEL SECURITY",
    "CREATE POLICY migrator_all ON app.rfq_counters FOR ALL TO saudaro_migrator USING (true) WITH CHECK (true)",
    "GRANT USAGE, SELECT ON SEQUENCE app.rfq_events_id_seq TO saudaro_app",
    "REVOKE ALL ON FUNCTION app.next_rfq_number() FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION app.next_rfq_number() TO saudaro_app",
    # The number comes from the function only; the API role may not write it directly or change who owns an RFQ.
    "REVOKE INSERT, UPDATE ON app.rfqs FROM saudaro_app",
    "GRANT INSERT (id, buyer_company_id, created_by, status, product_name, category_id, hs_code, specs, quantity, unit, "
    "target_price, target_currency, target_visible, quotes_due_at, delivery_by, sample_pref, incoterm, payment_terms, "
    "dest_country, dest_port, packaging, visibility, link_hash, required_cert_ids, supplier_country, "
    "min_supplier_years, billing_name, tax_no_enc, billing_address, invoice_currency, invoice_prefs) "
    "ON app.rfqs TO saudaro_app",
    "GRANT UPDATE (number, status, product_name, category_id, hs_code, specs, quantity, unit, target_price, "
    "target_currency, target_visible, quotes_due_at, delivery_by, sample_pref, incoterm, payment_terms, dest_country, "
    "dest_port, packaging, visibility, link_hash, required_cert_ids, supplier_country, min_supplier_years, "
    "billing_name, tax_no_enc, billing_address, invoice_currency, invoice_prefs, published_at, closed_at, "
    "awarded_quote_id, updated_at) ON app.rfqs TO saudaro_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)
    op.execute(RLS)
    for statement in LOCKS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("ALTER TABLE app.rfqs DROP CONSTRAINT IF EXISTS fk_rfqs_awarded")
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS app.{table} CASCADE")
    op.execute("DROP TABLE IF EXISTS app.rfq_counters")
    op.execute("DROP FUNCTION IF EXISTS app.next_rfq_number()")
