"""Module 5: invoicing, plans, bulk upload, referral and store sharing (docs/backend-module5.md section 3).

Invoices are documents only. Nothing here moves or holds money. A sent invoice is frozen by a trigger.
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "invoices", "invoice_items", "invoice_recipients", "invoice_events", "invoice_sequences",
    "company_invoice_settings", "brand_assets", "invoice_reminders",
    "plans", "plan_grants", "plan_requests", "usage_counters", "plan_events",
    "import_jobs", "import_rows",
    "referral_codes", "referral_invitations", "referral_rewards", "email_suppressions", "history_claims", "history_files",
    "store_share_settings", "store_visit_daily", "visit_seen",
]  # fmt: skip
CURRENCIES = "'USD','EUR','GBP','AED','PKR','INR','CNY','JPY'"
INCOTERMS = "'EXW','FCA','FAS','FOB','CFR','CIF','CPT','CIP','DAP','DPU','DDP'"
COMPANY = "uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE"
TS = "timestamptz NOT NULL DEFAULT now()"
MONEY = "numeric(20,4)"

STATEMENTS = [
    # ------------------------------------------------------------------ invoicing
    f"""CREATE TABLE app.invoices (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id {COMPANY},
      client_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE RESTRICT,
      order_id uuid REFERENCES app.orders(id) ON DELETE SET NULL,
      quote_id uuid REFERENCES app.quotations(id) ON DELETE SET NULL,
      doc_type text NOT NULL CHECK (doc_type IN ('proforma','commercial','credit_note')),
      number text,
      status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','sent','viewed','accepted','expired','overdue','paid','void')),
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      issue_date date NOT NULL, valid_until date, due_date date,
      incoterm text CHECK (incoterm IN ({INCOTERMS})), incoterm_place text,
      payment_terms_code text, port_of_loading text,
      lead_time_days integer CHECK (lead_time_days BETWEEN 1 AND 365),
      bill_to_name text NOT NULL, bill_to_address text NOT NULL, bill_to_tax_no_enc bytea,
      freight {MONEY} NOT NULL DEFAULT 0 CHECK (freight >= 0),
      insurance {MONEY} NOT NULL DEFAULT 0 CHECK (insurance >= 0),
      discount {MONEY} NOT NULL DEFAULT 0 CHECK (discount >= 0),
      subtotal {MONEY} NOT NULL DEFAULT 0, total {MONEY} NOT NULL DEFAULT 0 CHECK (total >= 0),
      total_words text,
      terms_text text CHECK (char_length(terms_text) <= 1200),
      message_text text,
      template text NOT NULL DEFAULT 'classic' CHECK (template IN ('classic','modern','minimal')),
      accent_color text, show_qr boolean NOT NULL DEFAULT true, show_signature boolean NOT NULL DEFAULT false,
      signatory_name text,
      parent_invoice_id uuid REFERENCES app.invoices(id) ON DELETE RESTRICT,
      credit_reason text, total_differs_reason text,
      snapshot jsonb, pdf_path text, pdf_sha256 text, verify_token_hash text,
      sent_at timestamptz, first_viewed_at timestamptz, accepted_at timestamptz, accepted_by uuid,
      paid_at timestamptz, paid_amount {MONEY}, paid_note text, void_at timestamptz, void_reason text,
      remind_before_days integer CHECK (remind_before_days BETWEEN 1 AND 14),
      resend_count integer NOT NULL DEFAULT 0, last_resend_day date,
      version integer NOT NULL DEFAULT 1,
      created_by uuid NOT NULL,
      created_at {TS}, updated_at {TS},
      CHECK (order_id IS NOT NULL OR quote_id IS NOT NULL),
      CHECK (doc_type <> 'credit_note' OR parent_invoice_id IS NOT NULL),
      CHECK (status = 'draft' OR number IS NOT NULL)
    )""",
    "CREATE INDEX ix_invoices_issuer ON app.invoices (company_id, status, issue_date DESC)",
    "CREATE INDEX ix_invoices_client ON app.invoices (client_company_id, status)",
    "CREATE UNIQUE INDEX ux_invoices_number ON app.invoices (company_id, doc_type, number) WHERE number IS NOT NULL",
    "CREATE INDEX ix_invoices_order ON app.invoices (order_id)",
    "CREATE UNIQUE INDEX ux_invoices_verify ON app.invoices (verify_token_hash) WHERE verify_token_hash IS NOT NULL",
    f"""CREATE TABLE app.invoice_items (
      invoice_id uuid NOT NULL REFERENCES app.invoices(id) ON DELETE CASCADE,
      position integer NOT NULL CHECK (position >= 1),
      description text NOT NULL, hs_code text,
      quantity numeric(15,4) NOT NULL CHECK (quantity > 0), unit text NOT NULL,
      unit_price {MONEY} NOT NULL CHECK (unit_price > 0), amount {MONEY} NOT NULL,
      PRIMARY KEY (invoice_id, position)
    )""",
    """CREATE TABLE app.invoice_recipients (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      invoice_id uuid NOT NULL REFERENCES app.invoices(id) ON DELETE CASCADE,
      user_id uuid, email text NOT NULL, kind text NOT NULL CHECK (kind IN ('member','extra')),
      delivered_at timestamptz, bounced_at timestamptz
    )""",
    "CREATE INDEX ix_invoice_recipients_invoice ON app.invoice_recipients (invoice_id)",
    """CREATE TABLE app.invoice_events (
      id bigserial PRIMARY KEY,
      invoice_id uuid NOT NULL REFERENCES app.invoices(id) ON DELETE CASCADE,
      kind text NOT NULL CHECK (kind IN ('created','sent','resent','viewed','accepted','paid','reminded','voided',
        'credit_note','expired','overdue')),
      actor_user_id uuid, meta jsonb NOT NULL DEFAULT '{}', at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_invoice_events_invoice ON app.invoice_events (invoice_id, at)",
    """CREATE TABLE app.invoice_sequences (
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      doc_type text NOT NULL CHECK (doc_type IN ('proforma','commercial','credit_note')),
      year integer NOT NULL, last_no integer NOT NULL DEFAULT 0,
      PRIMARY KEY (company_id, doc_type, year)
    )""",
    f"""CREATE TABLE app.company_invoice_settings (
      company_id uuid PRIMARY KEY REFERENCES app.companies(id) ON DELETE CASCADE,
      default_template text NOT NULL DEFAULT 'classic' CHECK (default_template IN ('classic','modern','minimal')),
      accent_color text, default_terms text CHECK (char_length(default_terms) <= 1200),
      default_message text CHECK (char_length(default_message) <= 1000),
      default_due_days integer NOT NULL DEFAULT 30 CHECK (default_due_days BETWEEN 1 AND 365),
      signatory_name text, signatory_title text, footer_text text,
      show_qr boolean NOT NULL DEFAULT true, show_signature boolean NOT NULL DEFAULT false,
      updated_at {TS}
    )""",
    f"""CREATE TABLE app.brand_assets (
      company_id {COMPANY},
      kind text NOT NULL CHECK (kind IN ('logo','signature','stamp')),
      storage_path text NOT NULL, sha256 text NOT NULL,
      width integer NOT NULL, height integer NOT NULL, bytes integer NOT NULL,
      updated_at {TS},
      PRIMARY KEY (company_id, kind)
    )""",
    """CREATE TABLE app.invoice_reminders (
      invoice_id uuid NOT NULL REFERENCES app.invoices(id) ON DELETE CASCADE,
      remind_at timestamptz NOT NULL, sent_at timestamptz,
      PRIMARY KEY (invoice_id, remind_at)
    )""",
    # ------------------------------------------------------------------ plans and limits
    """CREATE TABLE app.plans (
      code text PRIMARY KEY CHECK (code IN ('starter','pro','business')),
      name text NOT NULL, price_usd_month numeric(10,2) NOT NULL DEFAULT 0,
      limits jsonb NOT NULL DEFAULT '{}', features jsonb NOT NULL DEFAULT '{}',
      search_boost integer NOT NULL DEFAULT 0, sort_order integer NOT NULL DEFAULT 0,
      active boolean NOT NULL DEFAULT true
    )""",
    f"""CREATE TABLE app.plan_grants (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id {COMPANY},
      plan_code text NOT NULL REFERENCES app.plans(code),
      source text NOT NULL CHECK (source IN ('launch','purchase','referral','staff')),
      starts_at timestamptz NOT NULL DEFAULT now(), ends_at timestamptz,
      reference text, note text, created_by uuid, created_at {TS}
    )""",
    "CREATE INDEX ix_plan_grants_company ON app.plan_grants (company_id, ends_at)",
    f"""CREATE TABLE app.plan_requests (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id {COMPANY},
      plan_code text NOT NULL REFERENCES app.plans(code),
      status text NOT NULL DEFAULT 'requested'
        CHECK (status IN ('requested','awaiting_payment','activated','rejected','cancelled')),
      requested_by uuid NOT NULL, contact_note text, staff_note text, decided_by uuid, decided_at timestamptz,
      created_at {TS}, updated_at {TS}
    )""",
    "CREATE UNIQUE INDEX ux_plan_requests_open ON app.plan_requests (company_id) "
    "WHERE status IN ('requested','awaiting_payment')",
    f"""CREATE TABLE app.usage_counters (
      company_id {COMPANY},
      key text NOT NULL CHECK (key IN ('quotes','invoices')),
      period_start date NOT NULL, used integer NOT NULL DEFAULT 0,
      PRIMARY KEY (company_id, key, period_start)
    )""",
    f"""CREATE TABLE app.plan_events (
      id bigserial PRIMARY KEY,
      company_id {COMPANY},
      kind text NOT NULL CHECK (kind IN ('grant_added','grant_ended','limit_blocked','downgrade_grace_started',
        'downgrade_applied','request_created','request_decided')),
      meta jsonb NOT NULL DEFAULT '{{}}', at timestamptz NOT NULL DEFAULT now()
    )""",
    # ------------------------------------------------------------------ bulk upload
    f"""CREATE TABLE app.import_jobs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id {COMPANY},
      created_by uuid NOT NULL,
      status text NOT NULL DEFAULT 'uploaded'
        CHECK (status IN ('uploaded','parsing','ready','publishing','done','failed','expired')),
      original_name text, file_path text, file_sha256 text,
      total_rows integer NOT NULL DEFAULT 0, ok_rows integer NOT NULL DEFAULT 0,
      error_rows integer NOT NULL DEFAULT 0, published_rows integer NOT NULL DEFAULT 0,
      fail_reason text, expires_at timestamptz,
      created_at {TS}, updated_at {TS}
    )""",
    "CREATE INDEX ix_import_jobs_company ON app.import_jobs (company_id, status)",
    """CREATE TABLE app.import_rows (
      job_id uuid NOT NULL REFERENCES app.import_jobs(id) ON DELETE CASCADE,
      row_no integer NOT NULL,
      raw jsonb NOT NULL DEFAULT '{}', parsed jsonb NOT NULL DEFAULT '{}',
      status text NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','error','published','skipped')),
      errors jsonb NOT NULL DEFAULT '[]', hs_suggestion text, product_id uuid,
      PRIMARY KEY (job_id, row_no)
    )""",
    "CREATE INDEX ix_import_rows_status ON app.import_rows (job_id, status)",
    # ------------------------------------------------------------------ growth
    f"""CREATE TABLE app.referral_codes (
      company_id uuid PRIMARY KEY REFERENCES app.companies(id) ON DELETE CASCADE,
      code text NOT NULL UNIQUE, created_at {TS}
    )""",
    f"""CREATE TABLE app.referral_invitations (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id {COMPANY},
      created_by uuid NOT NULL,
      channel text NOT NULL CHECK (channel IN ('email','whatsapp','link')),
      email_enc bytea, email_hash text,
      status text NOT NULL DEFAULT 'invited'
        CHECK (status IN ('invited','joined','verified','first_deal','expired','cancelled')),
      invited_company_id uuid REFERENCES app.companies(id) ON DELETE SET NULL,
      counted boolean NOT NULL DEFAULT false,
      sent_at timestamptz, joined_at timestamptz, verified_at timestamptz, first_deal_at timestamptz,
      reminder_count integer NOT NULL DEFAULT 0, last_reminder_at timestamptz,
      created_at {TS}
    )""",
    "CREATE INDEX ix_referral_invitations_company ON app.referral_invitations (company_id, status)",
    "CREATE INDEX ix_referral_invitations_hash ON app.referral_invitations (email_hash, company_id)",
    "CREATE INDEX ix_referral_invitations_invited ON app.referral_invitations (invited_company_id)",
    f"""CREATE TABLE app.referral_rewards (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id {COMPANY},
      milestone integer NOT NULL CHECK (milestone IN (3,10,25)),
      reward_type text NOT NULL CHECK (reward_type IN ('pro_month','pro_6_months','business_year','featured_week',
        'partner_badge')),
      status text NOT NULL DEFAULT 'earned' CHECK (status IN ('earned','applied','reversed')),
      grant_id uuid REFERENCES app.plan_grants(id) ON DELETE SET NULL,
      earned_at {TS},
      UNIQUE (company_id, milestone, reward_type)
    )""",
    """CREATE TABLE app.email_suppressions (
      email_hash text PRIMARY KEY, reason text NOT NULL CHECK (reason IN ('opt_out','bounce','complaint')),
      at timestamptz NOT NULL DEFAULT now()
    )""",
    f"""CREATE TABLE app.history_claims (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id {COMPANY},
      counterparty_name text NOT NULL, counterparty_country text NOT NULL, counterparty_email_enc bytea,
      goods_summary text NOT NULL, year integer NOT NULL CHECK (year >= 2000),
      status text NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted','in_review','confirmed','rejected')),
      confirm_token_hash text, confirm_expires_at timestamptz, counterparty_answer text,
      reviewed_by uuid, reviewed_at timestamptz, reject_reason text,
      created_by uuid NOT NULL, created_at {TS}, updated_at {TS}
    )""",
    "CREATE UNIQUE INDEX ux_history_confirm ON app.history_claims (confirm_token_hash) "
    "WHERE confirm_token_hash IS NOT NULL",
    """CREATE TABLE app.history_files (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      claim_id uuid NOT NULL REFERENCES app.history_claims(id) ON DELETE CASCADE,
      storage_path text NOT NULL, sha256 text NOT NULL, size integer NOT NULL,
      kind text NOT NULL CHECK (kind IN ('invoice','bill_of_lading','other')),
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    # ------------------------------------------------------------------ store sharing
    f"""CREATE TABLE app.store_share_settings (
      store_id uuid PRIMARY KEY REFERENCES app.companies(id) ON DELETE CASCADE,
      share_title text CHECK (char_length(share_title) <= 70),
      share_text text CHECK (char_length(share_text) <= 160),
      button_text text CHECK (char_length(button_text) BETWEEN 2 AND 30),
      button_color text NOT NULL DEFAULT 'brand' CHECK (button_color IN ('brand','dark','light')),
      updated_at {TS}
    )""",
    """CREATE TABLE app.store_visit_daily (
      store_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      day date NOT NULL,
      source text NOT NULL CHECK (source IN ('direct','whatsapp','linkedin','email','facebook','qr','widget','other')),
      views integer NOT NULL DEFAULT 0,
      PRIMARY KEY (store_id, day, source)
    )""",
    "CREATE INDEX ix_store_visit_daily ON app.store_visit_daily (store_id, day)",
    """CREATE UNLOGGED TABLE app.visit_seen (
      day_hash text NOT NULL, store_id uuid NOT NULL, day date NOT NULL,
      PRIMARY KEY (day_hash, store_id, day)
    )""",
    # ------------------------------------------------------------------ changes to earlier tables
    "ALTER TABLE app.products ADD COLUMN import_job_id uuid",
    "ALTER TABLE app.products ADD COLUMN paused_by_plan boolean NOT NULL DEFAULT false",
    "ALTER TABLE app.companies ADD COLUMN referred_by_code text",
    # ------------------------------------------------------------------ products paused by a plan leave the public views
    """CREATE OR REPLACE VIEW app.v_public_products WITH (security_invoker = true) AS
    SELECT p.id, p.slug, p.title, p.summary, p.category_id, c.slug AS category_slug, c.name AS category_name,
      c.parent_id AS category_parent_id, p.company_id, sp.slug AS store_slug, sp.display_name AS store_name,
      sp.country AS store_country, co.verification_level AS store_level, co.business_type AS supplier_type,
      co.created_at AS store_since, p.moq_qty, p.moq_unit, p.incoterms, p.loading_port, p.hs_code,
      p.lead_time_min_days, p.lead_time_max_days, p.price_currency, p.price_min, p.price_max, p.price_negotiable,
      p.price_on_request, p.samples_available, p.accepts_lc, p.origin_country, p.search_vector, p.published_at,
      p.view_count,
      (SELECT pi.storage_path FROM app.product_images pi WHERE pi.product_id = p.id
         ORDER BY pi.sort_order, pi.created_at LIMIT 1) AS image_path
    FROM app.products p
    JOIN app.store_profiles sp ON sp.company_id = p.company_id AND sp.status = 'published'
    JOIN app.companies co ON co.id = p.company_id AND co.verification_level >= 1
    JOIN app.categories c ON c.id = p.category_id
    WHERE p.status = 'published' AND NOT p.paused_by_plan""",
    """CREATE OR REPLACE VIEW app.v_public_stores WITH (security_invoker = true) AS
    SELECT sp.company_id, sp.slug, sp.display_name, sp.city, sp.country, sp.main_products, sp.about,
      sp.logo_path, sp.cover_path, sp.export_markets, sp.year_established, sp.employees_band, sp.published_at,
      co.verification_level AS level, co.verified_until, co.business_type AS supplier_type,
      co.created_at AS member_since,
      (SELECT count(*) FROM app.products pr WHERE pr.company_id = sp.company_id AND pr.status = 'published' AND NOT pr.paused_by_plan)
        AS product_count
    FROM app.store_profiles sp
    JOIN app.companies co ON co.id = sp.company_id AND co.verification_level >= 1
    WHERE sp.status = 'published'""",
    # ------------------------------------------------------------------ seeds
    """INSERT INTO app.plans (code, name, price_usd_month, limits, features, search_boost, sort_order) VALUES
     ('starter','Starter',0,
       '{"listings"\\:10,"quotes_month"\\:5,"invoices_month"\\:3,"team_seats"\\:1}',
       '{"templates"\\:["classic"],"logo"\\:false,"accent"\\:false,"signature"\\:false,"stamp"\\:false,"footer"\\:false,
         "powered_by"\\:true,"exports"\\:false,"support"\\:"email"}', 0, 1),
     ('pro','Pro',9,
       '{"listings"\\:100,"quotes_month"\\:null,"invoices_month"\\:null,"team_seats"\\:2}',
       '{"templates"\\:["classic","modern","minimal"],"logo"\\:true,"accent"\\:true,"signature"\\:true,"stamp"\\:false,
         "footer"\\:false,"powered_by"\\:true,"exports"\\:false,"support"\\:"email_chat"}', 1, 2),
     ('business','Business',15,
       '{"listings"\\:null,"quotes_month"\\:null,"invoices_month"\\:null,"team_seats"\\:5}',
       '{"templates"\\:["classic","modern","minimal"],"logo"\\:true,"accent"\\:true,"signature"\\:true,"stamp"\\:true,
         "footer"\\:true,"powered_by"\\:false,"exports"\\:true,"support"\\:"priority"}', 1, 3)""",
    # ------------------------------------------------------------------ the sent invoice is frozen
    """CREATE FUNCTION app.invoices_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP = 'DELETE' THEN
        IF OLD.status <> 'draft' THEN RAISE EXCEPTION 'a sent invoice cannot be deleted'; END IF;
        RETURN OLD;
      END IF;
      IF OLD.status <> 'draft' AND (
           NEW.company_id IS DISTINCT FROM OLD.company_id OR NEW.client_company_id IS DISTINCT FROM OLD.client_company_id
        OR NEW.doc_type IS DISTINCT FROM OLD.doc_type OR NEW.number IS DISTINCT FROM OLD.number
        OR NEW.currency IS DISTINCT FROM OLD.currency OR NEW.issue_date IS DISTINCT FROM OLD.issue_date
        OR NEW.freight IS DISTINCT FROM OLD.freight OR NEW.insurance IS DISTINCT FROM OLD.insurance
        OR NEW.discount IS DISTINCT FROM OLD.discount OR NEW.subtotal IS DISTINCT FROM OLD.subtotal
        OR NEW.total IS DISTINCT FROM OLD.total OR NEW.bill_to_name IS DISTINCT FROM OLD.bill_to_name
        OR NEW.bill_to_address IS DISTINCT FROM OLD.bill_to_address
        OR NEW.snapshot IS DISTINCT FROM OLD.snapshot OR NEW.order_id IS DISTINCT FROM OLD.order_id
        OR NEW.parent_invoice_id IS DISTINCT FROM OLD.parent_invoice_id) THEN
        RAISE EXCEPTION 'a sent invoice cannot be changed';
      END IF;
      RETURN NEW;
    END $$""",
    "CREATE TRIGGER trg_invoices_immutable BEFORE UPDATE OR DELETE ON app.invoices "
    "FOR EACH ROW EXECUTE FUNCTION app.invoices_immutable()",
    """CREATE FUNCTION app.invoice_items_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE st text; inv uuid;
    BEGIN
      inv := CASE WHEN TG_OP = 'INSERT' THEN NEW.invoice_id ELSE OLD.invoice_id END;
      SELECT status INTO st FROM app.invoices WHERE id = inv;
      IF st IS NOT NULL AND st <> 'draft' THEN RAISE EXCEPTION 'the items of a sent invoice cannot be changed'; END IF;
      RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
    END $$""",
    "CREATE TRIGGER trg_invoice_items_frozen BEFORE INSERT OR UPDATE OR DELETE ON app.invoice_items "
    "FOR EACH ROW EXECUTE FUNCTION app.invoice_items_frozen()",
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

LOCKS = [
    # The API role writes companies column by column (migration 0003); the new column joins that list.
    "GRANT INSERT (referred_by_code), UPDATE (referred_by_code) ON app.companies TO saudaro_app",
    "GRANT USAGE, SELECT ON SEQUENCE app.invoice_events_id_seq, app.plan_events_id_seq TO saudaro_app",
    # Append only: the timeline of an invoice and the plan history are never edited or removed.
    "REVOKE UPDATE, DELETE ON app.invoice_events FROM saudaro_app",
    "REVOKE UPDATE, DELETE ON app.plan_events FROM saudaro_app",
    # The plans are changed by migrations and staff tooling, never by the web API.
    "REVOKE INSERT, UPDATE, DELETE ON app.plans FROM saudaro_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)
    op.execute(RLS)
    for statement in LOCKS:
        op.execute(statement)


def downgrade() -> None:
    for statement in STATEMENTS:
        if "CREATE OR REPLACE VIEW" in statement:
            op.execute(statement.replace(" AND NOT p.paused_by_plan", "").replace(" AND NOT pr.paused_by_plan", ""))
    op.execute("ALTER TABLE app.companies DROP COLUMN IF EXISTS referred_by_code")
    op.execute("ALTER TABLE app.products DROP COLUMN IF EXISTS paused_by_plan")
    op.execute("ALTER TABLE app.products DROP COLUMN IF EXISTS import_job_id")
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS app.{table} CASCADE")
    op.execute("DROP FUNCTION IF EXISTS app.invoice_items_frozen()")
    op.execute("DROP FUNCTION IF EXISTS app.invoices_immutable()")
