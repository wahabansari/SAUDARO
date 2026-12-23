"""Module 4: orders, payments, documents, disputes, reviews (docs/architecture-module4.md section 3).

Saudaro never holds money: these tables record instructions, proofs, confirmations and state changes only.
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "number_counters",
    "orders",
    "order_milestones",
    "order_events",
    "order_tasks",
    "shipments",
    "company_payment_settings",
    "payment_instructions",
    "payment_milestones",
    "payment_proofs",
    "refunds",
    "order_documents",
    "order_document_files",
    "order_document_issues",
    "disputes",
    "dispute_evidence",
    "dispute_events",
    "dispute_proposals",
    "order_reviews",
    "review_replies",
    "user_reauth",
]
CURRENCIES = "'USD','EUR','GBP','AED','PKR','INR','CNY','JPY'"
COMPANY = "uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE"
TS = "timestamptz NOT NULL DEFAULT now()"

STATEMENTS = [
    """CREATE TABLE app.number_counters (
      kind text NOT NULL, year integer NOT NULL, last integer NOT NULL DEFAULT 0,
      PRIMARY KEY (kind, year)
    )""",
    f"""CREATE TABLE app.orders (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      number text NOT NULL UNIQUE,
      deal_id uuid NOT NULL UNIQUE REFERENCES app.deals(id),
      buyer_company_id {COMPANY},
      seller_company_id {COMPANY},
      store_id uuid REFERENCES app.companies(id) ON DELETE SET NULL,
      rfq_id uuid REFERENCES app.rfqs(id) ON DELETE SET NULL,
      thread_id uuid REFERENCES app.threads(id) ON DELETE SET NULL,
      product_title text NOT NULL,
      quantity numeric(15,3) NOT NULL CHECK (quantity > 0),
      unit text NOT NULL,
      unit_price numeric(14,2) NOT NULL CHECK (unit_price >= 0),
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      total numeric(14,2) NOT NULL CHECK (total >= 0),
      incoterm text NOT NULL,
      load_port text, discharge_port text, hs_code text,
      payment_terms text NOT NULL,
      payment_terms_text text,
      payment_method text NOT NULL CHECK (payment_method IN ('tt','lc','other')),
      status text NOT NULL DEFAULT 'confirmed'
        CHECK (status IN ('confirmed','in_production','shipped','delivered','completed','cancelled')),
      dispute_open boolean NOT NULL DEFAULT false,
      payment_on_hold boolean NOT NULL DEFAULT false,
      inspection_agreed boolean NOT NULL DEFAULT false,
      sea_freight boolean NOT NULL DEFAULT true,
      lead_time_days integer,
      ship_by timestamptz,
      shipped_at timestamptz, delivered_at timestamptz, completed_at timestamptz,
      auto_complete_at timestamptz,
      completed_by text CHECK (completed_by IN ('buyer','auto')),
      cancelled_at timestamptz,
      cancelled_by text CHECK (cancelled_by IN ('buyer','seller')),
      cancel_reason text, cancel_note text,
      related_party boolean NOT NULL DEFAULT false,
      terms_hash text NOT NULL,
      created_at {TS}, updated_at {TS}
    )""",
    "CREATE INDEX ix_orders_buyer ON app.orders (buyer_company_id, status, created_at DESC)",
    "CREATE INDEX ix_orders_seller ON app.orders (seller_company_id, status, created_at DESC)",
    """CREATE TABLE app.order_milestones (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      code text NOT NULL CHECK (code IN ('confirmed','payment_gate','production','inspection','shipped','delivered')),
      position integer NOT NULL,
      status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','current','done','skipped')),
      due_at timestamptz, done_at timestamptz, done_by uuid,
      progress integer CHECK (progress BETWEEN 0 AND 100),
      note text,
      result text CHECK (result IN ('passed','failed')),
      inspector text, inspection_date date, inspection_place text,
      UNIQUE (order_id, code)
    )""",
    "CREATE INDEX ix_order_milestones_order ON app.order_milestones (order_id, position)",
    """CREATE TABLE app.order_events (
      id bigserial PRIMARY KEY,
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      kind text NOT NULL,
      actor_company_id uuid REFERENCES app.companies(id) ON DELETE SET NULL,
      actor_user_id uuid,
      text_key text,
      data jsonb NOT NULL DEFAULT '{}',
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_order_events_order ON app.order_events (order_id, id DESC)",
    """CREATE TABLE app.order_tasks (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      side text NOT NULL CHECK (side IN ('buyer','seller')),
      kind text NOT NULL,
      ref_id uuid,
      title_key text NOT NULL,
      due_at timestamptz,
      status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','done','cancelled')),
      reminded_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_order_tasks_open ON app.order_tasks (side, due_at) WHERE status = 'open'",
    "CREATE INDEX ix_order_tasks_order ON app.order_tasks (order_id, status)",
    """CREATE TABLE app.shipments (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL UNIQUE REFERENCES app.orders(id) ON DELETE CASCADE,
      booking_no text, carrier text, container_type text, container_count integer CHECK (container_count > 0),
      load_port_code text, discharge_port_code text, etd date, eta date,
      consignee_name text, notify_party_name text, shipping_instructions_confirmed_at timestamptz,
      bl_number text, tracking_url text CHECK (tracking_url IS NULL OR tracking_url ~ '^https://'),
      created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    f"""CREATE TABLE app.company_payment_settings (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id uuid NOT NULL UNIQUE REFERENCES app.companies(id) ON DELETE CASCADE,
      methods text[] NOT NULL DEFAULT '{{}}',
      usual_terms text,
      storage_mode text NOT NULL DEFAULT 'per_deal' CHECK (storage_mode IN ('per_deal','template')),
      details_enc bytea,
      details_version integer NOT NULL DEFAULT 0,
      details_changed_at timestamptz,
      show_only_after_deal boolean NOT NULL DEFAULT true CHECK (show_only_after_deal),
      change_warning_hours integer NOT NULL DEFAULT 48 CHECK (change_warning_hours BETWEEN 1 AND 168),
      require_reauth boolean NOT NULL DEFAULT false,
      created_at {TS}, updated_at {TS}
    )""",
    """CREATE TABLE app.payment_instructions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      version integer NOT NULL,
      details_enc bytea NOT NULL,
      reference text NOT NULL,
      shared_at timestamptz NOT NULL DEFAULT now(),
      shared_by uuid NOT NULL,
      buyer_ack_at timestamptz, buyer_ack_by uuid,
      superseded_at timestamptz,
      UNIQUE (order_id, version)
    )""",
    "CREATE UNIQUE INDEX ux_instructions_live ON app.payment_instructions (order_id) WHERE superseded_at IS NULL",
    f"""CREATE TABLE app.payment_milestones (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      position integer NOT NULL,
      label text NOT NULL,
      percent integer NOT NULL CHECK (percent BETWEEN 0 AND 100),
      amount numeric(14,2) NOT NULL CHECK (amount >= 0),
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      trigger text NOT NULL CHECK (trigger IN ('on_order','after_inspection','against_documents','on_delivery','lc')),
      status text NOT NULL DEFAULT 'locked'
        CHECK (status IN ('locked','due','proof_sent','partial','lc_opened','confirmed','on_hold','cancelled')),
      held_from text,
      due_at timestamptz, unlocked_at timestamptz, overdue_notified_at timestamptz, due_soon_notified_at timestamptz,
      confirmed_amount numeric(14,2) NOT NULL DEFAULT 0 CHECK (confirmed_amount >= 0),
      confirmed_at timestamptz, confirmed_by uuid,
      reference text NOT NULL,
      UNIQUE (order_id, position)
    )""",
    "CREATE INDEX ix_payment_milestones_due ON app.payment_milestones (status, due_at) WHERE status = 'due'",
    # The plan always adds up to the order total, to the cent, and percentages to 100.
    """CREATE FUNCTION app.check_payment_plan() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE total_amount numeric; paid numeric; pct integer;
    BEGIN
      SELECT total INTO total_amount FROM app.orders WHERE id = NEW.order_id;
      SELECT COALESCE(sum(amount), 0), COALESCE(sum(percent), 0) INTO paid, pct
        FROM app.payment_milestones WHERE order_id = NEW.order_id;
      IF paid <> total_amount THEN RAISE EXCEPTION 'payment plan does not add up to the order total'; END IF;
      IF pct <> 100 THEN RAISE EXCEPTION 'payment plan percentages must add up to 100'; END IF;
      RETURN NULL;
    END $$""",
    "CREATE CONSTRAINT TRIGGER trg_payment_plan AFTER INSERT ON app.payment_milestones "
    "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION app.check_payment_plan()",
    f"""CREATE TABLE app.payment_proofs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      milestone_id uuid NOT NULL REFERENCES app.payment_milestones(id) ON DELETE CASCADE,
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      kind text NOT NULL DEFAULT 'transfer' CHECK (kind IN ('transfer','lc_copy')),
      amount numeric(14,2) NOT NULL CHECK (amount > 0),
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      paid_on date NOT NULL,
      bank_reference text,
      file_key text NOT NULL, file_sha256 text NOT NULL, file_name text, file_mime text,
      status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','confirmed','not_received','different_amount','withdrawn')),
      submitted_by uuid NOT NULL,
      decided_by uuid, decided_at timestamptz, received_amount numeric(14,2), seller_note text,
      created_at {TS}
    )""",
    "CREATE UNIQUE INDEX ux_proof_pending ON app.payment_proofs (milestone_id) WHERE status = 'pending'",
    "CREATE INDEX ix_proofs_hash ON app.payment_proofs (file_sha256)",
    f"""CREATE TABLE app.refunds (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      dispute_id uuid,
      amount numeric(14,2) NOT NULL CHECK (amount > 0),
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      status text NOT NULL DEFAULT 'owed' CHECK (status IN ('owed','sent','confirmed','disputed')),
      proof_file_key text, sent_on date, bank_reference text, sent_by uuid,
      confirmed_at timestamptz, reminded_at timestamptz,
      created_at {TS}, updated_at {TS}
    )""",
    "CREATE INDEX ix_refunds_order ON app.refunds (order_id)",
    """CREATE TABLE app.order_documents (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      code text NOT NULL,
      phase text NOT NULL CHECK (phase IN ('before_shipping','at_shipping','at_arrival')),
      provider text NOT NULL,
      uploader text NOT NULL CHECK (uploader IN ('seller','buyer','either')),
      required boolean NOT NULL DEFAULT true,
      status text NOT NULL DEFAULT 'needed' CHECK (status IN ('needed','draft','due_soon','waiting','done')),
      due_at timestamptz,
      current_file_id uuid,
      needs_acceptance boolean NOT NULL DEFAULT false,
      UNIQUE (order_id, code)
    )""",
    "CREATE INDEX ix_order_documents_order ON app.order_documents (order_id, phase)",
    """CREATE TABLE app.order_document_files (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      document_id uuid NOT NULL REFERENCES app.order_documents(id) ON DELETE CASCADE,
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      version integer NOT NULL,
      file_key text NOT NULL, file_sha256 text NOT NULL, size integer NOT NULL, mime text NOT NULL, file_name text,
      issue_date date, reference_no text, parties jsonb, hs_code text, quantity numeric(15,3), unit text,
      is_draft boolean NOT NULL DEFAULT false,
      uploaded_by uuid NOT NULL, uploaded_side text NOT NULL CHECK (uploaded_side IN ('buyer','seller')),
      signed_by_buyer_at timestamptz, signed_by_seller_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (document_id, version)
    )""",
    """CREATE TABLE app.order_document_issues (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      document_id uuid NOT NULL REFERENCES app.order_documents(id) ON DELETE CASCADE,
      rule text NOT NULL CHECK (rule IN ('name_mismatch','hs_mismatch','quantity_mismatch','date_order')),
      severity text NOT NULL DEFAULT 'warning' CHECK (severity = 'warning'),
      detail jsonb NOT NULL DEFAULT '{}',
      status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','acknowledged','fixed')),
      acknowledged_by uuid,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_doc_issues_order ON app.order_document_issues (order_id, status)",
    f"""CREATE TABLE app.disputes (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      number text NOT NULL UNIQUE,
      order_id uuid NOT NULL REFERENCES app.orders(id) ON DELETE CASCADE,
      raised_by_company_id {COMPANY},
      against_company_id {COMPANY},
      kind text NOT NULL CHECK (kind IN ('not_shipped','quality','late','payment','documents','other')),
      description text NOT NULL CHECK (char_length(description) <= 3000),
      preferred_outcome text NOT NULL CHECK (preferred_outcome IN ('replacement','partial_refund','full_refund','more_time')),
      amount_affected numeric(14,2) CHECK (amount_affected > 0),
      currency text NOT NULL CHECK (currency IN ({CURRENCIES})),
      status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','open','responded','under_review','proposed','resolved','withdrawn')),
      reply_text text, replied_at timestamptz,
      response_due_at timestamptz, review_due_at timestamptz, proposal_due_at timestamptz, proposal_revisions integer NOT NULL DEFAULT 0,
      reminded_3 boolean NOT NULL DEFAULT false, reminded_1 boolean NOT NULL DEFAULT false,
      sent_at timestamptz, resolved_at timestamptz,
      resolution text CHECK (resolution IN ('replacement','partial_refund','full_refund','more_time','no_action','agreed_between_parties')),
      resolution_note text,
      snapshot_key text, snapshot_sha256 text,
      created_at {TS}, updated_at {TS}
    )""",
    "CREATE UNIQUE INDEX ux_one_open_dispute ON app.disputes (order_id) WHERE status NOT IN ('resolved','withdrawn')",
    "CREATE INDEX ix_disputes_deadline ON app.disputes (status, response_due_at)",
    """CREATE TABLE app.dispute_evidence (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      dispute_id uuid NOT NULL REFERENCES app.disputes(id) ON DELETE CASCADE,
      side text NOT NULL CHECK (side IN ('buyer','seller','system','staff')),
      file_key text NOT NULL, file_sha256 text NOT NULL, name text, mime text,
      kind text NOT NULL CHECK (kind IN ('photo','report','document','thread_snapshot')),
      note text, uploaded_by uuid,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE app.dispute_events (
      id bigserial PRIMARY KEY,
      dispute_id uuid NOT NULL REFERENCES app.disputes(id) ON DELETE CASCADE,
      kind text NOT NULL CHECK (kind IN ('opened','store_replied','evidence_added','review_started','evidence_requested',
        'proposal_made','proposal_accepted','proposal_rejected','resolved','withdrawn','deadline_missed')),
      actor_company_id uuid REFERENCES app.companies(id) ON DELETE SET NULL,
      text text,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_dispute_events ON app.dispute_events (dispute_id, id)",
    f"""CREATE TABLE app.dispute_proposals (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      dispute_id uuid NOT NULL REFERENCES app.disputes(id) ON DELETE CASCADE,
      outcome text NOT NULL CHECK (outcome IN ('replacement','partial_refund','full_refund','more_time')),
      amount numeric(14,2), currency text CHECK (currency IN ({CURRENCIES})),
      reason text NOT NULL,
      proposed_by_staff_id uuid NOT NULL,
      buyer_decision text NOT NULL DEFAULT 'pending' CHECK (buyer_decision IN ('pending','accepted','rejected')),
      seller_decision text NOT NULL DEFAULT 'pending' CHECK (seller_decision IN ('pending','accepted','rejected')),
      decide_by timestamptz NOT NULL,
      superseded boolean NOT NULL DEFAULT false,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE app.order_reviews (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      order_id uuid NOT NULL UNIQUE REFERENCES app.orders(id) ON DELETE CASCADE,
      store_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      buyer_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      quality smallint CHECK (quality BETWEEN 1 AND 5),
      as_described smallint CHECK (as_described BETWEEN 1 AND 5),
      communication smallint CHECK (communication BETWEEN 1 AND 5),
      shipping_time smallint CHECK (shipping_time BETWEEN 1 AND 5),
      would_order_again text CHECK (would_order_again IN ('yes','maybe','no')),
      title text CHECK (char_length(title) <= 80), body text CHECK (char_length(body) <= 2000),
      photos text[] NOT NULL DEFAULT '{}',
      show_name boolean NOT NULL DEFAULT false,
      status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published','hidden_by_staff')),
      public_review_id uuid REFERENCES app.reviews(id) ON DELETE SET NULL,
      published_at timestamptz, hidden_reason text,
      created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE app.review_replies (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      review_id uuid NOT NULL UNIQUE REFERENCES app.reviews(id) ON DELETE CASCADE,
      store_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      body text NOT NULL CHECK (char_length(body) BETWEEN 5 AND 1000),
      created_by uuid NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE app.user_reauth (
      user_id uuid PRIMARY KEY, until timestamptz NOT NULL
    )""",
    # The public review projection learns where it came from, and a few columns the passport needs.
    # The outbox learns to retry with a growing delay and to park an event that keeps failing (dead letter).
    "ALTER TABLE app.outbox ADD COLUMN attempts integer NOT NULL DEFAULT 0, ADD COLUMN last_error text, "
    "ADD COLUMN next_attempt_at timestamptz, ADD COLUMN dead_at timestamptz",
    "ALTER TABLE app.reviews ADD COLUMN would_order_again text",
    "ALTER TABLE app.reviews ADD COLUMN title text",
    "ALTER TABLE app.deal_records ADD COLUMN order_id uuid UNIQUE REFERENCES app.orders(id) ON DELETE SET NULL",
    "ALTER TABLE app.deal_records ADD COLUMN days_late integer",
    "ALTER TABLE app.reports DROP CONSTRAINT reports_target_type_check",
    "ALTER TABLE app.reports ADD CONSTRAINT reports_target_type_check "
    "CHECK (target_type IN ('product','store','review','thread','message'))",
]

FUNCTIONS = [
    # The passport tables are read-only for the API. These functions are the only way in, and they read the
    # order itself, so the API cannot invent a deal, a delivery result or a review (doc section 9).
    """CREATE FUNCTION app.value_band(p_total numeric, p_currency text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
      SELECT p_currency || CASE
        WHEN p_total < 10000 THEN ' under 10k'
        WHEN p_total < 50000 THEN ' 10k to 50k'
        WHEN p_total < 100000 THEN ' 50k to 100k'
        WHEN p_total < 500000 THEN ' 100k to 500k'
        ELSE ' over 500k' END
    $$""",
    """CREATE FUNCTION app.refresh_store_stats(p_company uuid) RETURNS void LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = app, pg_temp AS $$
    DECLARE
      done integer; shipped_total integer; shipped_ok integer; threads_total integer; threads_fast integer;
      reply_hours numeric; created_12 integer; disputed integer; buyers_all integer; buyers_repeat integer;
      enough boolean; markets integer; r_avg numeric; r_count integer;
    BEGIN
      SELECT count(*) INTO done FROM app.orders WHERE seller_company_id = p_company AND status = 'completed'
        AND NOT related_party;
      enough := done >= 5;
      SELECT count(*), count(*) FILTER (WHERE shipped_at <= ship_by + interval '2 days')
        INTO shipped_total, shipped_ok FROM app.orders
        WHERE seller_company_id = p_company AND NOT related_party AND shipped_at >= now() - interval '12 months';
      SELECT count(*), count(*) FILTER (WHERE first_seller IS NOT NULL AND first_seller <= first_buyer + interval '6 hours'),
             avg(extract(epoch FROM (first_seller - first_buyer)) / 3600) FILTER (WHERE first_seller IS NOT NULL)
        INTO threads_total, threads_fast, reply_hours
        FROM (
          SELECT t.id,
            (SELECT min(m.created_at) FROM app.messages m WHERE m.thread_id = t.id AND m.type <> 'system'
               AND m.sender_company_id = t.buyer_company_id) AS first_buyer,
            (SELECT min(m.created_at) FROM app.messages m WHERE m.thread_id = t.id AND m.type <> 'system'
               AND m.sender_company_id = t.seller_company_id) AS first_seller
          FROM app.threads t WHERE t.seller_company_id = p_company AND t.created_at >= now() - interval '12 months'
        ) x WHERE first_buyer IS NOT NULL;
      SELECT count(*) INTO created_12 FROM app.orders WHERE seller_company_id = p_company AND NOT related_party
        AND created_at >= now() - interval '12 months';
      SELECT count(*) INTO disputed FROM app.disputes d JOIN app.orders o ON o.id = d.order_id
        WHERE d.against_company_id = p_company AND d.sent_at IS NOT NULL AND NOT o.related_party
        AND o.created_at >= now() - interval '12 months';
      SELECT count(*), count(*) FILTER (WHERE n >= 2) INTO buyers_all, buyers_repeat FROM (
        SELECT buyer_company_id, count(*) FILTER (WHERE status = 'completed') AS n FROM app.orders
        WHERE seller_company_id = p_company AND NOT related_party AND created_at >= now() - interval '12 months'
        GROUP BY buyer_company_id HAVING count(*) FILTER (WHERE status = 'completed') >= 1) b;
      SELECT count(DISTINCT buyer_country) INTO markets FROM app.deal_records
        WHERE seller_company_id = p_company AND outcome <> 'cancelled';
      SELECT round(avg(rating_overall)::numeric, 2), count(*) INTO r_avg, r_count FROM app.reviews
        WHERE seller_company_id = p_company AND status = 'visible';
      INSERT INTO app.store_stats AS s (company_id, window_end, deals_completed, on_time_rate, response_rate,
          dispute_rate, repeat_buyer_rate, avg_reply_hours, rating_avg, rating_count, export_markets_count)
      VALUES (p_company, current_date,
        CASE WHEN enough THEN done END,
        CASE WHEN enough THEN round(shipped_ok::numeric / NULLIF(shipped_total, 0), 4) END,
        CASE WHEN enough THEN round(threads_fast::numeric / NULLIF(threads_total, 0), 4) END,
        CASE WHEN enough THEN round(disputed::numeric / NULLIF(created_12, 0), 4) END,
        CASE WHEN enough THEN round(buyers_repeat::numeric / NULLIF(buyers_all, 0), 4) END,
        CASE WHEN enough THEN round(reply_hours, 2) END,
        r_avg, r_count, markets)
      ON CONFLICT (company_id) DO UPDATE SET window_end = EXCLUDED.window_end,
        deals_completed = EXCLUDED.deals_completed, on_time_rate = EXCLUDED.on_time_rate,
        response_rate = EXCLUDED.response_rate, dispute_rate = EXCLUDED.dispute_rate,
        repeat_buyer_rate = EXCLUDED.repeat_buyer_rate, avg_reply_hours = EXCLUDED.avg_reply_hours,
        rating_avg = EXCLUDED.rating_avg, rating_count = EXCLUDED.rating_count,
        export_markets_count = EXCLUDED.export_markets_count;
    END $$""",
    """CREATE FUNCTION app.record_order_outcome(p_order uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = app, pg_temp AS $$
    DECLARE rec uuid; seller uuid;
    BEGIN
      INSERT INTO app.deal_records (seller_company_id, buyer_country, buyer_label, product_title, value_band,
          delivery_result, outcome, completed_at, order_id, days_late)
      SELECT o.seller_company_id, c.country, 'Verified buyer', left(o.product_title, 140),
        app.value_band(o.total, o.currency),
        CASE WHEN o.shipped_at IS NULL THEN 'pending'
             WHEN o.shipped_at <= o.ship_by + interval '2 days' THEN 'on_time' ELSE 'late' END,
        CASE WHEN o.status = 'cancelled' THEN 'cancelled'
             WHEN EXISTS (SELECT 1 FROM app.disputes d WHERE d.order_id = o.id AND d.sent_at IS NOT NULL)
               THEN 'resolved' ELSE 'completed' END,
        COALESCE(o.completed_at, o.cancelled_at, now()), o.id,
        CASE WHEN o.shipped_at > o.ship_by THEN ceil(extract(epoch FROM (o.shipped_at - o.ship_by)) / 86400)::int END
      FROM app.orders o JOIN app.companies c ON c.id = o.buyer_company_id
      WHERE o.id = p_order AND NOT o.related_party
        AND (o.status = 'completed' OR (o.status = 'cancelled' AND o.cancelled_by = 'seller'))
      ON CONFLICT (order_id) DO UPDATE SET outcome = EXCLUDED.outcome, delivery_result = EXCLUDED.delivery_result,
        days_late = EXCLUDED.days_late
      RETURNING id, seller_company_id INTO rec, seller;
      IF seller IS NULL THEN SELECT seller_company_id INTO seller FROM app.orders WHERE id = p_order; END IF;
      PERFORM app.refresh_store_stats(seller);
      RETURN rec;
    END $$""",
    """CREATE FUNCTION app.publish_order_review(p_order uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = app, pg_temp AS $$
    DECLARE rec uuid; rid uuid;
    BEGIN
      rec := app.record_order_outcome(p_order);
      IF rec IS NULL THEN RETURN NULL; END IF;  -- a related-party order never reaches the public passport
      INSERT INTO app.reviews (deal_record_id, seller_company_id, product_id, reviewer_company_id, reviewer_label,
          rating_overall, rating_quality, rating_as_described, rating_communication, rating_shipping, body, title,
          would_order_again, status)
      SELECT rec, r.store_id, t.product_id,
        CASE WHEN r.show_name THEN r.buyer_company_id END,
        CASE WHEN r.show_name THEN left(c.legal_name, 60) ELSE 'Verified buyer' END,
        round((r.quality + r.as_described + r.communication + r.shipping_time) / 4.0)::int,
        r.quality, r.as_described, r.communication, r.shipping_time, r.body, r.title, r.would_order_again, 'visible'
      FROM app.order_reviews r JOIN app.orders o ON o.id = r.order_id JOIN app.companies c ON c.id = r.buyer_company_id
      LEFT JOIN app.threads t ON t.id = o.thread_id
      WHERE r.order_id = p_order AND r.status = 'published' AND o.status = 'completed'
      ON CONFLICT (deal_record_id) DO UPDATE SET rating_overall = EXCLUDED.rating_overall,
        rating_quality = EXCLUDED.rating_quality, rating_as_described = EXCLUDED.rating_as_described,
        rating_communication = EXCLUDED.rating_communication, rating_shipping = EXCLUDED.rating_shipping,
        body = EXCLUDED.body, title = EXCLUDED.title, would_order_again = EXCLUDED.would_order_again,
        reviewer_label = EXCLUDED.reviewer_label, reviewer_company_id = EXCLUDED.reviewer_company_id
      RETURNING id INTO rid;
      UPDATE app.order_reviews SET public_review_id = rid WHERE order_id = p_order;
      PERFORM app.refresh_store_stats((SELECT store_id FROM app.order_reviews WHERE order_id = p_order));
      RETURN rid;
    END $$""",
    # Nightly: the old formulas still serve stores that have seeded history but no orders; stores with orders use
    # the order-based numbers (null until 5 completed orders).
    """CREATE OR REPLACE FUNCTION app.rebuild_store_stats() RETURNS integer LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = app, pg_temp AS $$
    DECLARE n integer; c uuid; m integer := 0;
    BEGIN
      INSERT INTO app.store_stats AS s (company_id, window_end, deals_completed, on_time_rate, dispute_rate,
        rating_avg, rating_count, export_markets_count)
      SELECT d.seller_company_id, current_date,
        count(*) FILTER (WHERE d.outcome IN ('completed','resolved')),
        round((count(*) FILTER (WHERE d.delivery_result = 'on_time'))::numeric
          / NULLIF(count(*) FILTER (WHERE d.delivery_result IN ('on_time','late')), 0), 4),
        round((count(*) FILTER (WHERE d.outcome = 'resolved'))::numeric / NULLIF(count(*), 0), 4),
        (SELECT round(avg(r.rating_overall)::numeric, 2) FROM app.reviews r
           WHERE r.seller_company_id = d.seller_company_id AND r.status = 'visible'),
        (SELECT count(*) FROM app.reviews r WHERE r.seller_company_id = d.seller_company_id AND r.status = 'visible'),
        count(DISTINCT d.buyer_country)
      FROM app.deal_records d
      WHERE d.completed_at >= now() - interval '12 months' AND d.outcome <> 'cancelled'
        AND NOT EXISTS (SELECT 1 FROM app.orders o WHERE o.seller_company_id = d.seller_company_id)
      GROUP BY d.seller_company_id
      ON CONFLICT (company_id) DO UPDATE SET window_end = EXCLUDED.window_end,
        deals_completed = EXCLUDED.deals_completed, on_time_rate = EXCLUDED.on_time_rate,
        dispute_rate = EXCLUDED.dispute_rate, rating_avg = EXCLUDED.rating_avg,
        rating_count = EXCLUDED.rating_count, export_markets_count = EXCLUDED.export_markets_count;
      GET DIAGNOSTICS n = ROW_COUNT;
      FOR c IN SELECT DISTINCT seller_company_id FROM app.orders LOOP
        PERFORM app.refresh_store_stats(c);
        m := m + 1;
      END LOOP;
      RETURN n + m;
    END $$""",
    "REVOKE ALL ON FUNCTION app.refresh_store_stats(uuid), app.record_order_outcome(uuid), "
    "app.publish_order_review(uuid) FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION app.refresh_store_stats(uuid), app.record_order_outcome(uuid), "
    "app.publish_order_review(uuid) TO saudaro_app",
    "ALTER TABLE app.reviews DROP CONSTRAINT IF EXISTS reviews_body_check",
    "ALTER TABLE app.reviews ADD CONSTRAINT reviews_body_check CHECK (char_length(body) <= 2000)",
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
    "GRANT USAGE, SELECT ON SEQUENCE app.order_events_id_seq, app.dispute_events_id_seq TO saudaro_app",
    # Append only: the activity feed, dispute timeline and evidence are never edited or removed.
    "REVOKE UPDATE, DELETE ON app.order_events FROM saudaro_app",
    "REVOKE UPDATE, DELETE ON app.dispute_events FROM saudaro_app",
    "REVOKE UPDATE ON app.dispute_evidence FROM saudaro_app",  # a draft file may be removed; the code checks
    "REVOKE UPDATE, DELETE ON app.review_replies FROM saudaro_app",
    # A document version is frozen except for the two acceptance stamps.
    "REVOKE UPDATE ON app.order_document_files FROM saudaro_app",
    "GRANT UPDATE (signed_by_buyer_at, signed_by_seller_at) ON app.order_document_files TO saudaro_app",
    # A bank snapshot is never rewritten: a change is a new version.
    "REVOKE UPDATE ON app.payment_instructions FROM saudaro_app",
    "GRANT UPDATE (superseded_at, buyer_ack_at, buyer_ack_by) ON app.payment_instructions TO saudaro_app",
    # The terms of an order are frozen at creation.
    "REVOKE UPDATE (quantity, unit, unit_price, currency, total, incoterm, payment_terms, payment_method, deal_id, "
    "number, terms_hash, buyer_company_id, seller_company_id, product_title) ON app.orders FROM saudaro_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)
    op.execute(RLS)
    for statement in LOCKS:
        op.execute(statement)
    for statement in FUNCTIONS:
        op.execute(statement)


def downgrade() -> None:
    for fn in ("app.publish_order_review(uuid)", "app.record_order_outcome(uuid)", "app.refresh_store_stats(uuid)",
               "app.value_band(numeric, text)"):  # fmt: skip
        op.execute(f"DROP FUNCTION IF EXISTS {fn}")
    op.execute(
        "ALTER TABLE app.outbox DROP COLUMN IF EXISTS attempts, DROP COLUMN IF EXISTS last_error, "
        "DROP COLUMN IF EXISTS next_attempt_at, DROP COLUMN IF EXISTS dead_at"
    )
    op.execute("ALTER TABLE app.deal_records DROP COLUMN IF EXISTS days_late")
    op.execute("ALTER TABLE app.deal_records DROP COLUMN IF EXISTS order_id")
    op.execute("ALTER TABLE app.reviews DROP COLUMN IF EXISTS title")
    op.execute("ALTER TABLE app.reviews DROP COLUMN IF EXISTS would_order_again")
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS app.{table} CASCADE")
    op.execute("DROP FUNCTION IF EXISTS app.check_payment_plan()")
