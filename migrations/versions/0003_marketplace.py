"""Module 2: marketplace and trust (doc sections 3, 5 and 9).

Tables, search support, the public view, row level security and the database-level locks on the columns a store must
never write (verification level, stats, reviews, the staff flag).
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "categories",
    "certification_types",
    "store_profiles",
    "products",
    "product_price_tiers",
    "product_specs",
    "product_images",
    "product_certifications",
    "product_faqs",
    "product_documents",
    "product_history",
    "store_certificates",
    "verification_applications",
    "verification_documents",
    "verification_events",
    "store_stats",
    "deal_records",
    "reviews",
    "saved_stores",
    "saved_products",
    "compare_sets",
    "compare_items",
    "reports",
    "store_daily_stats",
    "expiry_reminders",
]
# Tables the API may only read (written by the orders module, a job or a database function).
READ_ONLY_FOR_API = ["store_stats", "deal_records", "reviews"]
# Append only for the API.
INSERT_ONLY_FOR_API = ["verification_events", "product_history"]

CURRENCIES = "'USD','EUR','GBP','AED','PKR','INR','CNY','JPY'"
VERIFICATION_KINDS = (
    "'registration','tax','bank_letter','export_licence','import_licence','factory_audit',"
    "'supplier_contract','warehouse_proof'"
)

STATEMENTS = [
    # --- extensions live in the app schema so no other schema needs to be opened to the runtime user ---
    "CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA app",
    "CREATE EXTENSION IF NOT EXISTS unaccent WITH SCHEMA app",
    # --- changes to Module 1 tables ---
    "ALTER TABLE app.companies ADD COLUMN verification_level smallint NOT NULL DEFAULT 0 "
    "CHECK (verification_level BETWEEN 0 AND 3)",
    "ALTER TABLE app.companies ADD COLUMN verified_until date",
    "ALTER TABLE app.companies ADD COLUMN business_type text CHECK (business_type IN ('manufacturer','trading','other'))",
    "ALTER TABLE app.companies ADD COLUMN registration_no_hash text",
    "CREATE UNIQUE INDEX ux_companies_registration_hash ON app.companies (registration_no_hash) "
    "WHERE registration_no_hash IS NOT NULL",
    "ALTER TABLE app.profiles ADD COLUMN is_staff boolean NOT NULL DEFAULT false",
    # --- catalog ---
    """CREATE TABLE app.categories (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      parent_id uuid REFERENCES app.categories(id),
      slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9-]{2,80}$'),
      name text NOT NULL CHECK (char_length(name) BETWEEN 2 AND 80),
      sort_order integer NOT NULL DEFAULT 0,
      is_active boolean NOT NULL DEFAULT true,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE app.certification_types (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      code text NOT NULL UNIQUE CHECK (code IN ('halal','haccp','iso22000','globalgap','organic','brcgs','ce','other')),
      name text NOT NULL CHECK (char_length(name) BETWEEN 2 AND 80)
    )""",
    """INSERT INTO app.certification_types (code, name) VALUES
      ('halal','Halal'),('haccp','HACCP'),('iso22000','ISO 22000'),('globalgap','GLOBALG.A.P.'),
      ('organic','Organic'),('brcgs','BRCGS'),('ce','CE'),('other','Other')""",
    """CREATE TABLE app.store_profiles (
      company_id uuid PRIMARY KEY REFERENCES app.companies(id) ON DELETE CASCADE,
      slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9-]{2,60}$'),
      display_name text NOT NULL CHECK (char_length(display_name) BETWEEN 2 AND 80),
      about text CHECK (char_length(about) <= 3000),
      cover_path text CHECK (char_length(cover_path) <= 300),
      logo_path text CHECK (char_length(logo_path) <= 300),
      city text CHECK (char_length(city) <= 100),
      country text NOT NULL CHECK (country ~ '^[A-Z]{2}$'),
      main_products text CHECK (char_length(main_products) <= 300),
      export_markets text[] NOT NULL DEFAULT '{}',
      year_established smallint CHECK (year_established BETWEEN 1800 AND 2100),
      employees_band text CHECK (employees_band IN ('1-10','11-50','51-200','201-500','501-1000','1000+')),
      status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published','suspended')),
      published_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_store_profiles_status ON app.store_profiles (status, country)",
    "CREATE INDEX ix_store_profiles_name_trgm ON app.store_profiles USING gin (display_name app.gin_trgm_ops)",
    f"""CREATE TABLE app.products (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      category_id uuid REFERENCES app.categories(id),
      slug text NOT NULL CHECK (slug ~ '^[a-z0-9-]{{1,100}}$'),
      title text NOT NULL CHECK (char_length(title) BETWEEN 5 AND 140),
      summary text CHECK (char_length(summary) <= 300),
      description text CHECK (char_length(description) <= 5000),
      status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published','hidden','removed')),
      moq_qty numeric(14,2) CHECK (moq_qty > 0),
      moq_unit text CHECK (char_length(moq_unit) BETWEEN 1 AND 20),
      incoterms text[] NOT NULL DEFAULT '{{}}',
      loading_port text CHECK (char_length(loading_port) <= 100),
      hs_code text CHECK (hs_code ~ '^[0-9.]{{4,12}}$'),
      lead_time_min_days smallint CHECK (lead_time_min_days BETWEEN 0 AND 730),
      lead_time_max_days smallint CHECK (lead_time_max_days BETWEEN 0 AND 730),
      packing_text text CHECK (char_length(packing_text) <= 300),
      price_currency text NOT NULL DEFAULT 'USD' CHECK (price_currency IN ({CURRENCIES})),
      price_min numeric(14,2) CHECK (price_min >= 0),
      price_max numeric(14,2) CHECK (price_max >= 0),
      price_negotiable boolean NOT NULL DEFAULT false,
      price_on_request boolean NOT NULL DEFAULT false,
      samples_available boolean NOT NULL DEFAULT false,
      accepts_lc boolean NOT NULL DEFAULT false,
      origin_country text CHECK (origin_country ~ '^[A-Z]{{2}}$'),
      search_vector tsvector,
      published_at timestamptz,
      removed_at timestamptz,
      view_count integer NOT NULL DEFAULT 0,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (company_id, slug),
      CHECK (price_min IS NULL OR price_max IS NULL OR price_min <= price_max),
      CHECK (lead_time_min_days IS NULL OR lead_time_max_days IS NULL OR lead_time_min_days <= lead_time_max_days)
    )""",
    "CREATE INDEX ix_products_search ON app.products USING gin (search_vector)",
    "CREATE INDEX ix_products_title_trgm ON app.products USING gin (title app.gin_trgm_ops)",
    "CREATE INDEX ix_products_pub_cat ON app.products (status, category_id, published_at DESC)",
    "CREATE INDEX ix_products_pub_price ON app.products (status, price_min)",
    "CREATE INDEX ix_products_company ON app.products (company_id, status)",
    "CREATE INDEX ix_products_published ON app.products (published_at DESC, id) WHERE status = 'published'",
    """CREATE TABLE app.product_price_tiers (
      product_id uuid NOT NULL REFERENCES app.products(id) ON DELETE CASCADE,
      min_qty bigint NOT NULL CHECK (min_qty >= 1),
      max_qty bigint CHECK (max_qty >= min_qty),
      unit_price numeric(14,2) NOT NULL CHECK (unit_price >= 0),
      PRIMARY KEY (product_id, min_qty)
    )""",
    """CREATE TABLE app.product_specs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      product_id uuid NOT NULL REFERENCES app.products(id) ON DELETE CASCADE,
      label text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 60),
      value text NOT NULL CHECK (char_length(value) BETWEEN 1 AND 200),
      sort_order integer NOT NULL DEFAULT 0
    )""",
    "CREATE INDEX ix_product_specs_product ON app.product_specs (product_id, sort_order)",
    """CREATE TABLE app.product_images (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      product_id uuid NOT NULL REFERENCES app.products(id) ON DELETE CASCADE,
      storage_path text NOT NULL CHECK (char_length(storage_path) <= 300),
      width integer NOT NULL,
      height integer NOT NULL,
      sort_order integer NOT NULL DEFAULT 0,
      alt_text text CHECK (char_length(alt_text) <= 150),
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_product_images_product ON app.product_images (product_id, sort_order)",
    """CREATE TABLE app.product_certifications (
      product_id uuid NOT NULL REFERENCES app.products(id) ON DELETE CASCADE,
      certification_type_id uuid NOT NULL REFERENCES app.certification_types(id),
      PRIMARY KEY (product_id, certification_type_id)
    )""",
    """CREATE TABLE app.product_faqs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      product_id uuid NOT NULL REFERENCES app.products(id) ON DELETE CASCADE,
      question text NOT NULL CHECK (char_length(question) BETWEEN 1 AND 200),
      answer text NOT NULL CHECK (char_length(answer) BETWEEN 1 AND 800),
      answered_by uuid,
      is_public boolean NOT NULL DEFAULT true,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE app.product_documents (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      product_id uuid NOT NULL REFERENCES app.products(id) ON DELETE CASCADE,
      kind text NOT NULL CHECK (kind IN ('invoice_sample','packing_list','certificate','origin','lab_report')),
      file_path text NOT NULL CHECK (char_length(file_path) <= 300),
      original_name text CHECK (char_length(original_name) <= 120),
      mime text NOT NULL,
      size_bytes integer NOT NULL,
      access text NOT NULL CHECK (access IN ('public','verified_importers')),
      valid_to date,
      checked_by_staff boolean NOT NULL DEFAULT false,
      checked_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_product_documents_product ON app.product_documents (product_id)",
    """CREATE TABLE app.product_history (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      product_id uuid NOT NULL REFERENCES app.products(id) ON DELETE CASCADE,
      changed_by uuid,
      field text NOT NULL CHECK (char_length(field) <= 40),
      old_value text,
      new_value text,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_product_history_product ON app.product_history (product_id, created_at DESC)",
    # --- trust ---
    """CREATE TABLE app.store_certificates (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      certification_type_id uuid NOT NULL REFERENCES app.certification_types(id),
      number text NOT NULL CHECK (char_length(number) BETWEEN 1 AND 80),
      issuer text NOT NULL CHECK (char_length(issuer) BETWEEN 1 AND 120),
      valid_from date NOT NULL,
      valid_to date NOT NULL,
      file_path text NOT NULL CHECK (char_length(file_path) <= 300),
      original_name text CHECK (char_length(original_name) <= 120),
      mime text NOT NULL,
      size_bytes integer NOT NULL,
      status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','checked','rejected','expired')),
      checked_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      CHECK (valid_to >= valid_from)
    )""",
    "CREATE INDEX ix_store_certificates_company ON app.store_certificates (company_id, status)",
    """CREATE TABLE app.verification_applications (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      target_level smallint NOT NULL CHECK (target_level IN (2,3)),
      status text NOT NULL DEFAULT 'draft' CHECK (status IN
        ('draft','submitted','in_review','needs_changes','approved','rejected','withdrawn')),
      prepared_by uuid NOT NULL,
      submitted_at timestamptz,
      reviewed_by uuid,
      reviewed_at timestamptz,
      high_risk boolean NOT NULL DEFAULT false,
      first_approved_by uuid,
      decision_note text CHECK (char_length(decision_note) <= 1000),
      next_check_at date,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE UNIQUE INDEX ux_verification_one_open ON app.verification_applications (company_id) "
    "WHERE status IN ('draft','submitted','in_review','needs_changes')",
    "CREATE INDEX ix_verification_queue ON app.verification_applications (status, submitted_at)",
    f"""CREATE TABLE app.verification_documents (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      application_id uuid NOT NULL REFERENCES app.verification_applications(id) ON DELETE CASCADE,
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      kind text NOT NULL CHECK (kind IN ({VERIFICATION_KINDS})),
      file_path text NOT NULL CHECK (char_length(file_path) <= 300),
      wrapped_key bytea NOT NULL,
      sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{{64}}$'),
      original_name text CHECK (char_length(original_name) <= 120),
      mime text NOT NULL,
      size_bytes integer NOT NULL,
      status text NOT NULL DEFAULT 'uploaded' CHECK (status IN ('uploaded','accepted','rejected')),
      reject_reason text CHECK (reject_reason IN
        ('expired','name_mismatch','unreadable','bank_letter_other_company','wrong_type','other')),
      reject_note text CHECK (char_length(reject_note) <= 1000),
      decided_by uuid,
      decided_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (application_id, sha256)
    )""",
    "CREATE INDEX ix_verification_documents_app ON app.verification_documents (application_id)",
    """CREATE TABLE app.verification_events (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      application_id uuid,
      level_from smallint NOT NULL,
      level_to smallint NOT NULL,
      reason text NOT NULL CHECK (char_length(reason) <= 300),
      actor_id uuid,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_verification_events_company ON app.verification_events (company_id, created_at)",
    # --- public record and engagement ---
    """CREATE TABLE app.store_stats (
      company_id uuid PRIMARY KEY REFERENCES app.companies(id) ON DELETE CASCADE,
      window_end date NOT NULL,
      deals_completed integer,
      on_time_rate numeric(5,4),
      response_rate numeric(5,4),
      dispute_rate numeric(5,4),
      repeat_buyer_rate numeric(5,4),
      avg_reply_hours numeric(8,2),
      rating_avg numeric(3,2),
      rating_count integer,
      export_markets_count integer
    )""",
    """CREATE TABLE app.deal_records (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      seller_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      buyer_country text NOT NULL CHECK (buyer_country ~ '^[A-Z]{2}$'),
      buyer_label text NOT NULL CHECK (char_length(buyer_label) <= 60),
      product_title text NOT NULL CHECK (char_length(product_title) <= 140),
      value_band text NOT NULL CHECK (char_length(value_band) <= 30),
      delivery_result text NOT NULL CHECK (delivery_result IN ('on_time','late','pending')),
      outcome text NOT NULL CHECK (outcome IN ('completed','resolved','cancelled')),
      completed_at timestamptz NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_deal_records_seller ON app.deal_records (seller_company_id, completed_at DESC)",
    """CREATE TABLE app.reviews (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      deal_record_id uuid NOT NULL UNIQUE REFERENCES app.deal_records(id) ON DELETE CASCADE,
      seller_company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      product_id uuid REFERENCES app.products(id) ON DELETE SET NULL,
      reviewer_company_id uuid REFERENCES app.companies(id) ON DELETE SET NULL,
      reviewer_label text CHECK (char_length(reviewer_label) <= 60),
      rating_overall smallint NOT NULL CHECK (rating_overall BETWEEN 1 AND 5),
      rating_quality smallint CHECK (rating_quality BETWEEN 1 AND 5),
      rating_as_described smallint CHECK (rating_as_described BETWEEN 1 AND 5),
      rating_communication smallint CHECK (rating_communication BETWEEN 1 AND 5),
      rating_shipping smallint CHECK (rating_shipping BETWEEN 1 AND 5),
      body text CHECK (char_length(body) <= 1500),
      status text NOT NULL DEFAULT 'visible' CHECK (status IN ('visible','hidden')),
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_reviews_seller ON app.reviews (seller_company_id, status, created_at DESC)",
    """CREATE TABLE app.saved_stores (
      user_id uuid NOT NULL,
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (user_id, company_id)
    )""",
    """CREATE TABLE app.saved_products (
      user_id uuid NOT NULL,
      product_id uuid NOT NULL REFERENCES app.products(id) ON DELETE CASCADE,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (user_id, product_id)
    )""",
    """CREATE TABLE app.compare_sets (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      user_id uuid NOT NULL UNIQUE,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE app.compare_items (
      compare_set_id uuid NOT NULL REFERENCES app.compare_sets(id) ON DELETE CASCADE,
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      product_id uuid REFERENCES app.products(id) ON DELETE CASCADE,
      position smallint NOT NULL CHECK (position BETWEEN 0 AND 3),
      PRIMARY KEY (compare_set_id, company_id)
    )""",
    """CREATE TABLE app.reports (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      reporter_id uuid NOT NULL,
      target_type text NOT NULL CHECK (target_type IN ('product','store','review')),
      target_id uuid NOT NULL,
      reason text NOT NULL CHECK (reason IN ('spam','fake','offensive','wrong_info','ip_violation','other')),
      note text CHECK (char_length(note) <= 500),
      status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','actioned','dismissed')),
      resolved_by uuid,
      resolved_note text CHECK (char_length(resolved_note) <= 1000),
      resolved_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE UNIQUE INDEX ux_reports_one_open ON app.reports (reporter_id, target_type, target_id) WHERE status = 'open'",
    "CREATE INDEX ix_reports_status ON app.reports (status, created_at)",
    """CREATE TABLE app.store_daily_stats (
      company_id uuid NOT NULL REFERENCES app.companies(id) ON DELETE CASCADE,
      day date NOT NULL,
      views integer NOT NULL DEFAULT 0,
      saves integer NOT NULL DEFAULT 0,
      compare_adds integer NOT NULL DEFAULT 0,
      PRIMARY KEY (company_id, day)
    )""",
    """CREATE TABLE app.expiry_reminders (
      subject_id uuid NOT NULL,
      days_before smallint NOT NULL,
      expiry_date date NOT NULL,
      sent_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (subject_id, days_before, expiry_date)
    )""",
    # --- search vector: rebuilt by a trigger when the words behind it change ---
    """CREATE FUNCTION app.build_product_search() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE cat text; store text; specs text;
    BEGIN
      SELECT name INTO cat FROM app.categories WHERE id = NEW.category_id;
      SELECT display_name INTO store FROM app.store_profiles WHERE company_id = NEW.company_id;
      SELECT string_agg(label || ' ' || value, ' ') INTO specs FROM app.product_specs WHERE product_id = NEW.id;
      NEW.search_vector :=
        setweight(to_tsvector('simple', app.unaccent(coalesce(NEW.title, ''))), 'A') ||
        setweight(to_tsvector('simple', app.unaccent(
          coalesce(cat, '') || ' ' || coalesce(store, '') || ' ' || coalesce(NEW.hs_code, ''))), 'B') ||
        setweight(to_tsvector('simple', app.unaccent(coalesce(NEW.summary, '') || ' ' || coalesce(specs, ''))), 'C') ||
        setweight(to_tsvector('simple', app.unaccent(coalesce(NEW.description, ''))), 'D');
      RETURN NEW;
    END $$""",
    "CREATE TRIGGER trg_products_search BEFORE INSERT OR UPDATE ON app.products "
    "FOR EACH ROW EXECUTE FUNCTION app.build_product_search()",
    """CREATE FUNCTION app.touch_products_of() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_TABLE_NAME = 'product_specs' THEN
        UPDATE app.products SET updated_at = updated_at WHERE id = COALESCE(NEW.product_id, OLD.product_id);
      ELSIF TG_TABLE_NAME = 'store_profiles' THEN
        IF TG_OP = 'INSERT' OR NEW.display_name IS DISTINCT FROM OLD.display_name THEN
          UPDATE app.products SET updated_at = updated_at WHERE company_id = NEW.company_id;
        END IF;
      ELSIF TG_TABLE_NAME = 'categories' THEN
        IF NEW.name IS DISTINCT FROM OLD.name THEN
          UPDATE app.products SET updated_at = updated_at WHERE category_id = NEW.id;
        END IF;
      END IF;
      RETURN NULL;
    END $$""",
    "CREATE TRIGGER trg_specs_search AFTER INSERT OR UPDATE OR DELETE ON app.product_specs "
    "FOR EACH ROW EXECUTE FUNCTION app.touch_products_of()",
    "CREATE TRIGGER trg_store_name_search AFTER INSERT OR UPDATE ON app.store_profiles "
    "FOR EACH ROW EXECUTE FUNCTION app.touch_products_of()",
    "CREATE TRIGGER trg_category_name_search AFTER UPDATE ON app.categories "
    "FOR EACH ROW EXECUTE FUNCTION app.touch_products_of()",
    # --- the public views: no public query reads the base tables ---
    """CREATE VIEW app.v_public_products WITH (security_invoker = true) AS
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
    WHERE p.status = 'published'""",
    """CREATE VIEW app.v_public_stores WITH (security_invoker = true) AS
    SELECT sp.company_id, sp.slug, sp.display_name, sp.city, sp.country, sp.main_products, sp.about,
      sp.logo_path, sp.cover_path, sp.export_markets, sp.year_established, sp.employees_band, sp.published_at,
      co.verification_level AS level, co.verified_until, co.business_type AS supplier_type,
      co.created_at AS member_since,
      (SELECT count(*) FROM app.products pr WHERE pr.company_id = sp.company_id AND pr.status = 'published')
        AS product_count
    FROM app.store_profiles sp
    JOIN app.companies co ON co.id = sp.company_id AND co.verification_level >= 1
    WHERE sp.status = 'published'""",
    # --- functions that are the only way to write the trusted columns ---
    """CREATE FUNCTION app.set_company_level(p_company uuid, p_level integer, p_until date) RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path = app, pg_temp AS $$
      UPDATE app.companies SET verification_level = p_level, verified_until = p_until,
        status = CASE WHEN p_level >= 2 THEN 'verified' ELSE 'unverified' END, updated_at = now()
      WHERE id = p_company
    $$""",
    """CREATE FUNCTION app.set_review_status(p_review uuid, p_status text) RETURNS void
    LANGUAGE sql SECURITY DEFINER SET search_path = app, pg_temp AS $$
      UPDATE app.reviews SET status = p_status WHERE id = p_review AND p_status IN ('visible','hidden')
    $$""",
    """CREATE FUNCTION app.rebuild_store_stats() RETURNS integer LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = app, pg_temp AS $$
    DECLARE n integer;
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
      GROUP BY d.seller_company_id
      ON CONFLICT (company_id) DO UPDATE SET window_end = EXCLUDED.window_end,
        deals_completed = EXCLUDED.deals_completed, on_time_rate = EXCLUDED.on_time_rate,
        dispute_rate = EXCLUDED.dispute_rate, rating_avg = EXCLUDED.rating_avg,
        rating_count = EXCLUDED.rating_count, export_markets_count = EXCLUDED.export_markets_count;
      GET DIAGNOSTICS n = ROW_COUNT;
      RETURN n;
    END $$""",
    "REVOKE ALL ON FUNCTION app.set_company_level(uuid, integer, date) FROM PUBLIC",
    "REVOKE ALL ON FUNCTION app.set_review_status(uuid, text) FROM PUBLIC",
    "REVOKE ALL ON FUNCTION app.rebuild_store_stats() FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION app.set_company_level(uuid, integer, date) TO saudaro_app",
    "GRANT EXECUTE ON FUNCTION app.set_review_status(uuid, text) TO saudaro_app",
    "GRANT EXECUTE ON FUNCTION app.rebuild_store_stats() TO saudaro_app",
    "GRANT SELECT ON app.v_public_products, app.v_public_stores TO saudaro_app",
]

# Row level security and grants, applied in a loop so no table is forgotten.
RLS = f"""
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[{",".join(f"'{t}'" for t in NEW_TABLES)}] LOOP
    EXECUTE format('ALTER TABLE app.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE app.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY migrator_all ON app.%I FOR ALL TO saudaro_migrator USING (true) WITH CHECK (true)', t);
    IF t = ANY (ARRAY[{",".join(f"'{t}'" for t in READ_ONLY_FOR_API)}]) THEN
      EXECUTE format('CREATE POLICY app_read ON app.%I FOR SELECT TO saudaro_app USING (true)', t);
      EXECUTE format('GRANT SELECT ON app.%I TO saudaro_app', t);
    ELSIF t = ANY (ARRAY[{",".join(f"'{t}'" for t in INSERT_ONLY_FOR_API)}]) THEN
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

# Column-level locks: the API role cannot write the trusted columns, even by mistake.
COMPANY_WRITABLE = (
    "id, legal_name, kind, country, city, address, website, registration_no_enc, registration_no_last4, "
    "tax_no_enc, tax_no_last4, status, created_at, updated_at, business_type, registration_no_hash"
)
PROFILE_WRITABLE = (
    "id, full_name, job_title, phone, avatar_path, display_currency, language, time_zone, created_at, updated_at, email"
)
LOCKS = [
    "REVOKE INSERT, UPDATE ON app.companies FROM saudaro_app",
    f"GRANT INSERT ({COMPANY_WRITABLE}) ON app.companies TO saudaro_app",
    f"GRANT UPDATE ({COMPANY_WRITABLE}) ON app.companies TO saudaro_app",
    "REVOKE INSERT, UPDATE ON app.profiles FROM saudaro_app",
    f"GRANT INSERT ({PROFILE_WRITABLE}) ON app.profiles TO saudaro_app",
    f"GRANT UPDATE ({PROFILE_WRITABLE}) ON app.profiles TO saudaro_app",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)
    op.execute(RLS)
    for statement in LOCKS:
        op.execute(statement)


def downgrade() -> None:
    for view in ("v_public_stores", "v_public_products"):
        op.execute(f"DROP VIEW IF EXISTS app.{view}")
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS app.{table} CASCADE")
    for fn in (
        "app.set_company_level(uuid, integer, date)",
        "app.set_review_status(uuid, text)",
        "app.rebuild_store_stats()",
        "app.build_product_search()",
        "app.touch_products_of()",
    ):
        op.execute(f"DROP FUNCTION IF EXISTS {fn}")
    for column in ("verification_level", "verified_until", "business_type", "registration_no_hash"):
        op.execute(f"ALTER TABLE app.companies DROP COLUMN IF EXISTS {column}")
    op.execute("ALTER TABLE app.profiles DROP COLUMN IF EXISTS is_staff")
    op.execute("DROP EXTENSION IF EXISTS unaccent")
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
