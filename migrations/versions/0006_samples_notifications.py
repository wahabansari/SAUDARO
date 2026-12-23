"""Module 3, part 3: sample requests, notifications and the email outbox (doc sections 3, 5, 7)."""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

NEW_TABLES = ["sample_requests", "sample_delivery", "notifications", "email_outbox", "reminders_sent"]
CURRENCIES = "'USD','EUR','GBP','AED','PKR','INR','CNY','JPY'"

STATEMENTS = [
    f"""CREATE TABLE app.sample_requests (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      thread_id uuid NOT NULL REFERENCES app.threads(id) ON DELETE CASCADE,
      product_id uuid REFERENCES app.products(id) ON DELETE SET NULL,
      buyer_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      seller_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      created_by uuid NOT NULL,
      type text NOT NULL CHECK (type IN ('free','paid')),
      qty numeric(15,3) NOT NULL CHECK (qty > 0),
      unit text NOT NULL CHECK (char_length(unit) BETWEEN 1 AND 20),
      test_purpose text CHECK (char_length(test_purpose) <= 500),
      courier_mode text NOT NULL CHECK (courier_mode IN ('store_arranges_buyer_pays','buyer_arranges','store_pays')),
      fee_amount numeric(14,2) CHECK (fee_amount >= 0),
      fee_currency text CHECK (fee_currency IN ({CURRENCIES})),
      note text CHECK (char_length(note) <= 500),
      status text NOT NULL DEFAULT 'requested'
        CHECK (status IN ('draft','requested','accepted','declined','shipped','delivered','cancelled')),
      decline_reason text CHECK (char_length(decline_reason) <= 300),
      courier text CHECK (char_length(courier) <= 80),
      tracking_no text CHECK (char_length(tracking_no) <= 80),
      shipped_at timestamptz,
      delivered_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_samples_buyer ON app.sample_requests (buyer_company_id, created_at DESC)",
    "CREATE INDEX ix_samples_seller ON app.sample_requests (seller_company_id, created_at DESC)",
    """CREATE TABLE app.sample_delivery (
      sample_request_id uuid PRIMARY KEY REFERENCES app.sample_requests(id) ON DELETE CASCADE,
      company_name text CHECK (char_length(company_name) <= 140),
      contact_name text CHECK (char_length(contact_name) <= 100),
      phone_enc bytea,
      address_enc bytea,
      city text CHECK (char_length(city) <= 100),
      country text CHECK (country ~ '^[A-Z]{2}$')
    )""",
    "ALTER TABLE app.messages ADD CONSTRAINT fk_messages_sample FOREIGN KEY (sample_id) "
    "REFERENCES app.sample_requests(id) ON DELETE SET NULL",
    """CREATE TABLE app.notifications (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      user_id uuid NOT NULL,
      company_id uuid REFERENCES app.companies(id) ON DELETE CASCADE,
      kind text NOT NULL,
      title text NOT NULL CHECK (char_length(title) <= 200),
      body_short text CHECK (char_length(body_short) <= 200),
      link text CHECK (char_length(link) <= 200),
      data jsonb NOT NULL DEFAULT '{}',
      read_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_notifications_user ON app.notifications (user_id, read_at, created_at DESC)",
    """CREATE TABLE app.email_outbox (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      user_id uuid NOT NULL,
      template text NOT NULL,
      data jsonb NOT NULL DEFAULT '{}',
      status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sending','sent','failed','digest')),
      attempts integer NOT NULL DEFAULT 0,
      send_after timestamptz NOT NULL DEFAULT now(),
      sent_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_email_outbox_due ON app.email_outbox (send_after) WHERE status = 'queued'",
    "CREATE INDEX ix_email_outbox_user ON app.email_outbox (user_id, template, created_at DESC)",
    # One row per reminder already sent, so the hourly job never sends the same one twice.
    """CREATE TABLE app.reminders_sent (
      kind text NOT NULL,
      ref uuid NOT NULL,
      sent_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (kind, ref)
    )""",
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
    op.execute("ALTER TABLE app.messages DROP CONSTRAINT IF EXISTS fk_messages_sample")
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS app.{table} CASCADE")
