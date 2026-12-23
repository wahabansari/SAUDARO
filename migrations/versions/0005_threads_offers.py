"""Module 3, part 2: threads, messages, offers, deals, blocks, idempotency keys and the outbox (doc sections 3, 5, 6)."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "threads",
    "thread_members",
    "messages",
    "thread_attachments",
    "thread_events",
    "blocks",
    "offers",
    "deals",
    "idempotency_keys",
    "outbox",
]
CURRENCIES = "'USD','EUR','GBP','AED','PKR','INR','CNY','JPY'"
INCOTERMS = "'EXW','FCA','CPT','CIP','DAP','DPU','DDP','FAS','FOB','CFR','CIF'"

STATEMENTS = [
    """CREATE TABLE app.threads (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      kind text NOT NULL CHECK (kind IN ('rfq','product','sample')),
      rfq_id uuid REFERENCES app.rfqs(id) ON DELETE SET NULL,
      quotation_id uuid REFERENCES app.quotations(id) ON DELETE SET NULL,
      product_id uuid REFERENCES app.products(id) ON DELETE SET NULL,
      buyer_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      seller_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','deal','closed')),
      last_message_id bigint,
      last_message_at timestamptz,
      deal_id uuid,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      CHECK (buyer_company_id <> seller_company_id)
    )""",
    "CREATE UNIQUE INDEX ux_thread_rfq ON app.threads (buyer_company_id, seller_company_id, rfq_id) "
    "WHERE rfq_id IS NOT NULL",
    "CREATE UNIQUE INDEX ux_thread_product ON app.threads (buyer_company_id, seller_company_id, product_id) "
    "WHERE rfq_id IS NULL AND product_id IS NOT NULL",
    "CREATE INDEX ix_threads_buyer ON app.threads (buyer_company_id, last_message_at DESC NULLS LAST)",
    "CREATE INDEX ix_threads_seller ON app.threads (seller_company_id, last_message_at DESC NULLS LAST)",
    """CREATE TABLE app.thread_members (
      thread_id uuid NOT NULL REFERENCES app.threads(id) ON DELETE CASCADE,
      user_id uuid NOT NULL,
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      last_read_message_id bigint NOT NULL DEFAULT 0,
      emailed_message_id bigint NOT NULL DEFAULT 0,
      muted boolean NOT NULL DEFAULT false,
      last_seen_at timestamptz,
      PRIMARY KEY (thread_id, user_id)
    )""",
    "CREATE INDEX ix_thread_members_user ON app.thread_members (user_id)",
    f"""CREATE TABLE app.offers (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      thread_id uuid NOT NULL REFERENCES app.threads(id) ON DELETE CASCADE,
      from_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      created_by uuid NOT NULL,
      parent_offer_id uuid REFERENCES app.offers(id) ON DELETE SET NULL,
      quotation_id uuid REFERENCES app.quotations(id) ON DELETE SET NULL,
      price numeric(14,2) NOT NULL CHECK (price > 0),
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      qty numeric(15,3) NOT NULL CHECK (qty > 0),
      unit text NOT NULL CHECK (char_length(unit) BETWEEN 1 AND 20),
      incoterm text NOT NULL CHECK (incoterm IN ({INCOTERMS})),
      port text CHECK (char_length(port) <= 100),
      payment_terms text CHECK (char_length(payment_terms) <= 200),
      lead_time_days integer CHECK (lead_time_days BETWEEN 0 AND 730),
      valid_until timestamptz NOT NULL,
      note text CHECK (char_length(note) <= 500),
      status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','countered','expired','withdrawn')),
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE UNIQUE INDEX ux_offer_pending ON app.offers (thread_id) WHERE status = 'pending'",
    "CREATE INDEX ix_offers_thread ON app.offers (thread_id, created_at)",
    "CREATE INDEX ix_offers_due ON app.offers (valid_until) WHERE status = 'pending'",
    """CREATE TABLE app.messages (
      id bigserial PRIMARY KEY,
      ref uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
      thread_id uuid NOT NULL REFERENCES app.threads(id) ON DELETE CASCADE,
      sender_user_id uuid,
      sender_company_id uuid REFERENCES app.companies(id) ON DELETE CASCADE,
      client_id uuid,
      type text NOT NULL CHECK (type IN ('text','offer','file','system','sample')),
      body text CHECK (char_length(body) <= 2000),
      original_body text CHECK (char_length(original_body) <= 2000),
      offer_id uuid REFERENCES app.offers(id) ON DELETE SET NULL,
      attachment_id uuid,
      sample_id uuid,
      masked boolean NOT NULL DEFAULT false,
      created_at timestamptz NOT NULL DEFAULT now(),
      hidden_at timestamptz
    )""",
    "CREATE UNIQUE INDEX ux_message_client ON app.messages (thread_id, client_id) WHERE client_id IS NOT NULL",
    "CREATE INDEX ix_messages_thread ON app.messages (thread_id, id DESC)",
    "CREATE INDEX ix_messages_masked ON app.messages (created_at) WHERE original_body IS NOT NULL",
    """CREATE TABLE app.thread_attachments (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      thread_id uuid NOT NULL REFERENCES app.threads(id) ON DELETE CASCADE,
      uploader_user_id uuid NOT NULL,
      file_path text NOT NULL,
      name text CHECK (char_length(name) <= 200),
      mime text NOT NULL,
      size_bytes integer NOT NULL CHECK (size_bytes BETWEEN 1 AND 20971520),
      sha256 text NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_thread_attachments_thread ON app.thread_attachments (thread_id)",
    # Every event for an open screen (new message, offer change, read tick) is a row here. Its id is the stream's
    # Last-Event-ID, so a reconnect replays exactly what was missed. Rows older than 7 days are deleted nightly.
    """CREATE TABLE app.thread_events (
      id bigserial PRIMARY KEY,
      thread_id uuid NOT NULL REFERENCES app.threads(id) ON DELETE CASCADE,
      kind text NOT NULL CHECK (kind IN ('message','read','offer','sample','member_joined')),
      data jsonb NOT NULL DEFAULT '{}',
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_thread_events_created ON app.thread_events (created_at)",
    """CREATE TABLE app.blocks (
      blocker_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      blocked_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (blocker_company_id, blocked_company_id),
      CHECK (blocker_company_id <> blocked_company_id)
    )""",
    f"""CREATE TABLE app.deals (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      thread_id uuid NOT NULL UNIQUE REFERENCES app.threads(id) ON DELETE CASCADE,
      rfq_id uuid REFERENCES app.rfqs(id) ON DELETE SET NULL,
      quotation_id uuid REFERENCES app.quotations(id) ON DELETE SET NULL,
      offer_id uuid NOT NULL REFERENCES app.offers(id),
      buyer_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      seller_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      product_title text,
      qty numeric(15,3) NOT NULL,
      unit text NOT NULL,
      price numeric(14,2) NOT NULL,
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      incoterm text NOT NULL,
      port text,
      payment_terms text,
      lead_time_days integer,
      total numeric(16,2) NOT NULL,
      agreed_at timestamptz NOT NULL DEFAULT now(),
      status text NOT NULL DEFAULT 'agreed' CHECK (status IN ('agreed','handed_over','cancelled'))
    )""",
    "CREATE INDEX ix_deals_buyer ON app.deals (buyer_company_id, agreed_at DESC)",
    "CREATE INDEX ix_deals_seller ON app.deals (seller_company_id, agreed_at DESC)",
    "ALTER TABLE app.threads ADD CONSTRAINT fk_threads_deal FOREIGN KEY (deal_id) REFERENCES app.deals(id) "
    "ON DELETE SET NULL",
    """CREATE TABLE app.idempotency_keys (
      user_id uuid NOT NULL,
      key uuid NOT NULL,
      route text NOT NULL,
      status_code integer NOT NULL,
      response jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (user_id, key)
    )""",
    "CREATE INDEX ix_idempotency_created ON app.idempotency_keys (created_at)",
    """CREATE TABLE app.outbox (
      id bigserial PRIMARY KEY,
      kind text NOT NULL,
      payload jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      dispatched_at timestamptz
    )""",
    "CREATE INDEX ix_outbox_pending ON app.outbox (id) WHERE dispatched_at IS NULL",
    # The reports table learns two more target kinds. A message is reported by its public `ref`.
    "ALTER TABLE app.reports DROP CONSTRAINT reports_target_type_check",
    "ALTER TABLE app.reports ADD CONSTRAINT reports_target_type_check "
    "CHECK (target_type IN ('product','store','review','thread','message'))",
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
    "GRANT USAGE, SELECT ON SEQUENCE app.messages_id_seq, app.thread_events_id_seq, app.outbox_id_seq TO saudaro_app",
    # A message is never edited: only the "removed" mark and the staff copy of masked text may change.
    "REVOKE UPDATE ON app.messages FROM saudaro_app",
    "GRANT UPDATE (hidden_at, original_body) ON app.messages TO saudaro_app",
    # An offer's numbers are frozen at creation; only its status moves.
    "REVOKE UPDATE ON app.offers FROM saudaro_app",
    "GRANT UPDATE (status, updated_at) ON app.offers TO saudaro_app",
    "REVOKE UPDATE ON app.thread_events FROM saudaro_app",
    "REVOKE DELETE ON app.messages, app.offers FROM saudaro_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)
    op.execute(RLS)
    for statement in LOCKS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("ALTER TABLE app.reports DROP CONSTRAINT IF EXISTS reports_target_type_check")
    op.execute(
        "ALTER TABLE app.reports ADD CONSTRAINT reports_target_type_check "
        "CHECK (target_type IN ('product','store','review'))"
    )
    op.execute("ALTER TABLE app.threads DROP CONSTRAINT IF EXISTS fk_threads_deal")
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS app.{table} CASCADE")
