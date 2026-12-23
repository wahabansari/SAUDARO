# SAUDARO Backend Architecture: Module 6 (Tools, Guides and Help)

Dec 23, 2026 · @Muhammad Wahab Ansari

Design: https://claude.ai/artifact/NuAXsVciZQnz2uZfdn18SS (Module 6 boards). Earlier backend docs: Module 5 https://claude.ai/artifact/V1GjRnuU5YMu2dUkR5TWmw, Module 4 https://claude.ai/artifact/CFZW6oYyGL1nnYcbC4CLuP.

## 1. Scope and design conflicts

Module 6 is the public helper layer of Saudaro: two tools (HS code finder and landed cost calculator), the guides, the help centre with FAQs and contact support, and a few site wide parts (currency selector, cookie notice, error pages). It is mostly public, read only and cached. The only real writes are support tickets, guide feedback, saved estimates, preferences and consent. This doc is written for a junior developer: build every table, route, rule and test in it, in the order of section 11.

**Boards and the backend work they need**

| Board | Backend work |
| --- | --- |
| HSFinder, OvHSPicker | HS search, suggestions, code detail, duty by country, document notes |
| LandedCost | Calculate, prefill token for RFQ, saved estimates, exchange rates |
| IncotermsGuide | `incoterms` reference data (also used by the RFQ form and the calculator) |
| ShippingCustoms, CustomsDocuments, HowItWorks, TradeAssurance, SafetyDisputes | No tables. The page text stays in the frontend. Numbers that must match other modules come from site settings. Guide feedback is saved |
| Glossary | Glossary terms with search |
| FAQs | FAQ items by topic |
| HelpCenter | Help topics, articles, search |
| ContactSupport | Support tickets and attachments |
| Currency selector (header) | Exchange rates, saved display currency |
| OvCookies | Consent record |
| ErrorPage, NotFound | No route. The error `request_id` can be sent with a support ticket |

**Not in this module:** a staff admin screen (no board exists), live chat, AI answers, freight price data, legal advice, user written content, other languages than English.

**Design conflicts.** The design shows things that clash with earlier decisions or cannot be built honestly. The right column is what the backend builds. The design owner should update the boards.

| # | Design shows | Problem | Backend builds |
| --- | --- | --- | --- |
| 1 | “Save as proforma” on the landed cost page | A proforma is an invoice made from an order or an accepted quote (Module 5) | “Save estimate”: a private saved calculation. The button text changes |
| 2 | Freight “Estimated for 4 containers” | There is no freight price source and invented prices would mislead | Only the number of containers is estimated. The user types the freight |
| 3 | Example numbers: insurance 283, total 104,926 | 0.3% of 93,800 is 281.40, so the total is 104,924 | The API result is the truth. Section 5 shows the correct example. The frontend never hard codes numbers |
| 4 | Trade assurance step 4: “Funds are released or returned” | Saudaro never holds money (Module 4) | “The result is recorded and both sides follow it. The next milestone opens or stays closed” |
| 5 | “Protected payment” (How it works, Help centre topic) | Suggests Saudaro protects funds | “Payment with proof and confirmation” |
| 6 | Cookie notice: cookies “count visits” | Visits are counted without cookies (Module 5) | Notice text changes: cookies keep you signed in and remember your currency; visits are counted without cookies. “Accept all” only allows the currency cookie |
| 7 | Glossary lists Incoterm and Incoterms, L/C and letter of credit, Proforma and Pro forma as separate rows | Duplicates and “See ...” rows | One entry with aliases. The alias opens the same entry |
| 8 | HS result: “USD 0 in UK” | Duty is a percentage | Always a percentage per country, only for countries that have data |
| 9 | Duty row: “Last checked Dec 2026” | Must come from data, not text | `checked_on` of the tariff row |
| 10 | HS result rows show “Duty 5%” with no country | Which country? | The API takes a destination country. The page needs a small destination dropdown (missing control) |
| 11 | Landed cost field “Category: Rice & grains › Basmati rice” | HS code does not map to the marketplace category tree | A read only label from the HS group (for example “Rice and grains”). No link to the Module 2 categories |
| 12 | Dispute days (7, 5, 10) and verification days (3 to 5) written in guides | Must match Modules 2 and 4 | Read from site settings. Open question 1 in section 11 |
| 13 | “WhatsApp us” and support phone | No WhatsApp integration is planned | Plain links built from site settings |
| 14 | “Was this guide helpful?” with Yes and No | After No the text “Tell us what is missing” needs a field | A short comment box after No (missing state) |
| 15 | No board for saved estimates | Saving without a list is useless | A small list on the calculator page (missing board) |
| 16 | Incoterms note: “no Incoterms 2025 or 2026 ... expected as Incoterms 2030” | A fact about the ICC that the backend cannot check | Kept as editable content with `reviewed_on`. The owner confirms it before launch (open question 3) |

## 2. Decisions and stack additions

Module 6 adds no new service. It lives in the same FastAPI app, the same Postgres and the same Railway project. Everything is public except saved estimates, preferences and consent.

| # | Decision | Why |
| --- | --- | --- |
| 1 | New packages `reference` (incoterms, HS, tariffs, glossary, FAQ, help), `tools` (landed cost, exchange rates), `support` (tickets, attachments, feedback), `prefs` (preferences, consent) | Same layout as earlier modules |
| 2 | Public routes live under `/v1/public/*`. They read no cookie, need no login, are rate limited by IP and cached | Anyone can use the tools without an account |
| 3 | Reference content is kept as files in the repository (`content/` and `data/`) and copied into Postgres by a `content sync` command at every deploy | No CMS and no admin screen to build or secure. Every change is a pull request with history and review |
| 4 | The landed cost calculation is one pure function on the server. The browser only shows the answer | Same rule as invoices: no money maths in the browser |
| 5 | Money rules from Module 5 apply: `Decimal`, strings in JSON, half up rounding, JPY has 0 decimals | One rule for the whole product |
| 6 | Each step of the calculation uses the rounded value of the step before it | Printed numbers always add up and look like a customs form |
| 7 | Exchange rates: one snapshot per day from a free public rates source, saved in Postgres. Rates are for display and estimates only. Deals always use the deal currency | No paid service. Open question 2 |
| 8 | Search uses Postgres full text (`websearch_to_tsquery`) plus `pg_trgm` for typing mistakes | No Elasticsearch or Algolia |
| 9 | Help articles are written in Markdown, converted at sync time to a small set of safe blocks (JSON). The API never returns HTML | The frontend never uses `{@html}` |
| 10 | Tariff data is limited to the destinations in `tariff_countries`. A country without data can still be used if the user types duty and VAT | Honest coverage instead of guessed rates |
| 11 | Duty and VAT rates are advisory. Every result carries `checked_on`, `source_url` and a stale flag | Rates change. The user must see how old they are |
| 12 | Support tickets are saved and emailed to the support inbox. Staff answer by email. There is no ticket tool in version 1 | Keeps the module small. A staff screen can come later |
| 13 | One optional cookie: `sd_pref` (display currency). The consent choice is saved in the cookie `sd_consent` | Matches the cookie notice |
| 14 | Anonymous usage counts (tool runs, guide votes) use a daily hash of IP and browser, never a cookie, never stored raw | Same method as store visits in Module 5 |
| 15 | Retention: support tickets and attachments 24 months, feedback 24 months, search misses 180 days | Keeps personal data short lived |

**What is reused from earlier modules**

| Part | Used for |
| --- | --- |
| Error envelope and `request_id` | All errors here |
| Postgres `rate_limits` | All public limits |
| Field encryption (`FIELD_ENC_KEYS`) | Support ticket email and name |
| Upload pipeline (private bucket, type check by content, signed links) | Support attachments |
| Email outbox | Ticket mail to support and the confirmation to the sender |
| Railway cron | Rates refresh and clean up jobs |
| Money helpers from Module 5 (`money.py`) | Calculator rounding and formatting |
| `idempotency_keys` | Ticket creation (header `Idempotency-Key`) |

**New extensions and settings.** Postgres extensions `pg_trgm` and `unaccent` (both available on Supabase). New environment variables: `FX_SOURCE_URL`, `SUPPORT_INBOX_EMAIL`, `ANON_HASH_KEY` (reuse the Module 5 key if it exists), `CONTENT_DIR` (default `content`).

## 3. Data model

All tables live in the private schema `app`, have forced row level security and no policy for the Supabase `anon` role (the API is the only door, as in Module 1). Ids are `uuid` unless a text code is the natural key. Every table has `created_at timestamptz default now()` unless noted. Module 6 adds 29 tables in five groups. Write them as one Alembic migration per group.

**A. Settings, rates, preferences**

| Table | Columns | Notes |
| --- | --- | --- |
| `site_settings` | `key` text primary key, `value` jsonb, `updated_at` | Public keys are listed in section 6 (`/v1/public/site-config`). Examples: `support_whatsapp`, `support_email`, `support_phone`, `support_hours_text`, `reply_time_text`, `dispute_open_days`, `dispute_reply_days`, `dispute_review_days`, `verification_review_days_min`, `verification_review_days_max`, `incoterms_edition`, `incoterms_note`, `hs_edition`, `guides_reviewed_on` |
| `fx_rates` | `day` date, `currency` char(3), `per_usd` numeric(20,10), `source` text, `fetched_at`, primary key (`day`, `currency`) | One row per currency per day. USD itself is not stored |
| `user_preferences` | `user_id` uuid primary key, `display_currency` char(3) null, `updated_at` | If Module 1 already has a preferences table, add the column there instead |
| `user_consents` | `id`, `user_id`, `version` int, `choice` text check (`essential`, `all`) | Audit of cookie choices for signed in users. No IP |

**B. Reference data (filled by `content sync`, read only for the API)**

| Table | Columns | Notes |
| --- | --- | --- |
| `incoterms` | `code` text primary key, `name`, `edition` text, `group_letter` char(1), `sea_only` bool, `summary`, `good_for`, `risk_passes`, `stages` jsonb, `calc_rule` jsonb, `sort` int | 11 rows for Incoterms 2020. `stages` has the 8 stage letters with `seller` or `buyer`. `calc_rule` is defined in section 4 |
| `hs_groups` | `slug` text primary key, `label`, `chapters` text\[\], `sort` | The filter chips: rice-grains, textiles, leather, surgical, spices, fruit-nuts, seafood, stone |
| `hs_codes` | `code6` char(6) primary key, `chapter` char(2), `heading` char(4), `description` text, `plain_words` text null, `examples` text\[\], `keywords` text\[\], `group_slug` text null, `edition` text, `search` tsvector (generated) | About 5,600 rows for HS 2022. `plain_words` is written by staff only for common codes. Index: GIN on `search`, GIN trigram on `description`, btree `text_pattern_ops` on `code6` |
| `hs_aliases` | `id`, `term` text, `code6` char(6) references `hs_codes`, `weight` smallint | Everyday words such as basmati, sella, jeans. GIN trigram on `term` |
| `hs_notes` | `id`, `scope_code` text (2, 4 or 6 digits), `country_code` char(2) null, `kind` text check (`document`, `check`), `text`, `sort` | “Usually needed” and “Often checked” lines. Null country means all countries |
| `tariff_countries` | `country_code` char(2) primary key, `name`, `currency` char(3), `valuation_basis` text check (`CIF`, `FOB`), `tax_label` text (`VAT`, `GST`, `Sales tax`), `tax_rate` numeric(6,3), `tax_base` text default `customs_plus_duty`, `checked_on` date, `source_url`, `active` bool | One row per supported destination. Seed with UAE, Saudi Arabia, United Kingdom, United States. Values are checked by staff before launch |
| `tariff_rates` | `country_code`, `code6` char(6), `duty_pct` numeric(6,3), `rate_note` text null, `source_url`, `checked_on` date, primary key (`country_code`, `code6`) | Percent of customs value. A code with different national rates uses the most common one and `rate_note` says “varies by national line”. Specific duties (per kg) are not supported: the row is missing and the answer says “ask your customs agent” |
| `ports` | `unlocode` text primary key, `name`, `country_code` char(2), `is_sea` bool, `is_air` bool | About 150 main ports and airports from UN/LOCODE. Used by the calculator and ports lists |
| `container_types` | `code` text primary key, `label`, `payload_t` numeric(6,2), `inside_length_m` numeric(4,1) | 20 ft standard 25, 40 ft standard 26, 40 ft high cube 26, 20 ft reefer 21 (from the shipping guide) |
| `units` | `code` text primary key, `label`, `kind` text check (`weight`, `count`, `length`, `area`, `volume`), `to_tonne` numeric(20,10) null | MT, kg, lb and so on. `to_tonne` is set only for weight units, to estimate containers |

One more table in group B: `hs_parents` (`code` text primary key with 2 or 4 digits, `level` text check (`chapter`, `heading`), `title`). It holds the chapter and heading names used to explain a code (Chapter 10 Cereals, Heading 1006 Rice). With it the module has 29 tables.

**C. Guide content**

| Table | Columns | Notes |
| --- | --- | --- |
| `glossary_terms` | `slug` text primary key, `term`, `definition`, `letter` char(1), `aliases` text\[\], `related` text\[\], `status` text, `search` tsvector | One row per concept. Aliases cover L/C and letter of credit |
| `faq_items` | `id`, `topic` text check (`buyers`, `sellers`, `payments`, `shipping`), `question`, `answer`, `sort`, `status`, `search` tsvector | Answers are plain text with optional links as blocks (section 4) |
| `help_topics` | `slug` text primary key, `title`, `blurb`, `sort`, `audience` text | The 8 topics on the help centre board |
| `help_articles` | `slug` text primary key, `topic_slug` references `help_topics`, `title`, `summary`, `blocks` jsonb, `audience` text check (`buyer`, `seller`, `both`), `related` text\[\], `sort`, `status` text check (`draft`, `published`, `retired`), `reviewed_on` date, `content_hash` text, `search` tsvector | `blocks` is the safe block list of section 4 |
| `help_search_misses` | `norm_query` text primary key, `count` int, `last_seen` date | Only searches with zero results and 3 or more characters. No user data |
| `content_sync_runs` | `id`, `kind` text, `started_at`, `finished_at`, `added` int, `changed` int, `removed` int, `status` text, `error` text null | One row per file type per run. Also used for tariff imports |

**D. Tools**

| Table | Columns | Notes |
| --- | --- | --- |
| `calc_prefills` | `token_hash` bytea primary key, `payload` jsonb, `expires_at`, `used_at` null | 22 character token, hash stored, valid 60 minutes, one use. Carries only product, HS code, quantity, unit, incoterm, destination, price and currency |
| `landed_cost_estimates` | `id`, `user_id`, `company_id`, `name` text, `inputs` jsonb, `result` jsonb, `fx_day` date, `tariff_checked_on` date null | Max 50 per company. `result` is the saved answer so old numbers never change |
| `tool_usage_daily` | `day` date, `tool` text, `runs` int, `visitors` int, primary key (`day`, `tool`) | Counts only |
| `tool_seen` | `day` date, `tool` text, `visitor_hash` bytea, primary key (`day`, `tool`, `visitor_hash`) | Deleted after 2 days |

**E. Support and feedback**

| Table | Columns | Notes |
| --- | --- | --- |
| `support_tickets` | `id`, `ref` text unique (`SUP-2026-000123`), `user_id` null, `company_id` null, `name_enc` bytea, `email_enc` bytea, `email_hash` bytea, `topic` text, `linked_kind` text null (`order`, `rfq`, `other`), `linked_ref` text null, `linked_id` uuid null, `error_ref` text null, `message` text, `status` text check (`new`, `answered`, `closed`), `ip_hash` bytea, `email_sent_at` null | `email_hash` is an HMAC used only for rate limits. `linked_id` is set only when the signed in user may see that record |
| `support_attachments` | `id`, `ticket_id` null, `storage_key`, `original_name`, `mime`, `size_bytes`, `sha256`, `uploader_hash` bytea, `expires_at` null | A file not attached to a ticket within 1 hour is deleted |
| `content_feedback` | `id`, `page_key` text, `vote` text check (`yes`, `no`), `comment` text null, `user_id` null, `visitor_hash` bytea | `page_key` is a known key such as `guide:incoterms` or `help:post-first-rfq` |
| `feedback_seen` | `day` date, `page_key`, `visitor_hash`, primary key (`day`, `page_key`, `visitor_hash`) | One vote per visitor per page per day. Deleted after 2 days |

**Key SQL (copy exactly)**

```sql
ALTER TABLE app.hs_codes ADD COLUMN search tsvector GENERATED ALWAYS AS (
  setweight(to_tsvector('english', app.f_unaccent(coalesce(description,''))), 'A') ||
  setweight(to_tsvector('english', app.f_unaccent(coalesce(plain_words,''))), 'B') ||
  setweight(to_tsvector('simple', app.f_unaccent(array_to_string(keywords,' '))), 'B')
) STORED;
CREATE INDEX hs_codes_search_idx ON app.hs_codes USING gin (search);
CREATE INDEX hs_codes_desc_trgm ON app.hs_codes USING gin (description gin_trgm_ops);
CREATE INDEX hs_aliases_term_trgm ON app.hs_aliases USING gin (term gin_trgm_ops);
CREATE INDEX hs_codes_code_prefix ON app.hs_codes (code6 text_pattern_ops);
ALTER TABLE app.tariff_rates ADD CONSTRAINT duty_range CHECK (duty_pct >= 0 AND duty_pct <= 200);
CREATE SEQUENCE app.support_ref_seq;
```

`unaccent` is not immutable, so wrap it in an immutable SQL function `app.f_unaccent(text)` and use that in the generated column (a normal Postgres rule: generated columns need immutable functions).

## 4. Rules and states

### 4.1 Landed cost rules

The calculator is one function `calculate_landed_cost(inputs, reference_data, fx_snapshot)` in `tools/landed_cost.py`. It has no database writes and no randomness, so tests can run it with fixed data. All amounts are `Decimal`. Every step is rounded half up to the minor unit of the currency (JPY 0 decimals, others 2) and the next step uses the rounded value.

**Who pays what, by Incoterm.** Stored in `incoterms.calc_rule` as `freight_by`, `insurance_by`, `import_taxes_by`, `local_charges`.

| Term | Freight | Insurance | Duty and tax | Local charges field |
| --- | --- | --- | --- | --- |
| EXW, FCA, FAS, FOB | buyer | buyer | buyer | allowed |
| CFR, CPT | seller | buyer | buyer | allowed |
| CIF, CIP | seller | seller | buyer | allowed |
| DAP, DPU | seller | seller | buyer | allowed (clearance only) |
| DDP | seller | seller | seller | not used, forced to 0 |

A line paid by the seller is already inside the unit price. If the user sends a value for it, the server ignores it and adds the warning `LINE_INCLUDED_IN_PRICE`.

**Steps**

1. `goods` = quantity × unit price, rounded.
2. `freight` = typed freight if the buyer pays it, else 0. Typed freight is `per_container × containers` when the user uses containers, else one total.
3. `insurance` = rate × (goods + freight) when the buyer pays it, else 0. Default rate 0.3 percent, allowed 0 to 5.
4. `customs_value` depends on the valuation basis of the destination:
   - Basis CIF (UAE, Saudi Arabia, United Kingdom): goods + freight + insurance (only the parts the buyer pays; the seller paid parts are already in goods).
   - Basis FOB (United States): goods minus `included_transport` (the freight and insurance already inside the price, typed by the user). If the term is a seller freight term and the user left it empty, use goods and add the warning `FOB_BASIS_ESTIMATE`.
5. `duty` = customs value × duty rate. 0 for DDP.
6. `tax` = (customs value + duty) × tax rate. 0 for DDP.
7. `local` = typed local charges (0 for DDP).
8. `total` = goods + freight + insurance + duty + tax + local, as the sum of the rounded lines.
9. `per_unit` = total ÷ quantity, to the currency decimals. `markup_pct` = (total − goods) ÷ goods × 100, one decimal. Both are only for the “Compare with your quotes” box.

```latex
\text{customs value (CIF)} = \text{goods} + \text{freight}_{buyer} + \text{insurance}_{buyer}
\qquad
\text{duty} = \text{customs value} \times \frac{d}{100}
\qquad
\text{tax} = (\text{customs value} + \text{duty}) \times \frac{t}{100}
```

**Rates.** Duty and tax come from `tariff_rates` and `tariff_countries` for the destination country of the destination port. The user may override both (“You can change them”). An override adds `DUTY_OVERRIDDEN` or `TAX_OVERRIDDEN` and is never saved as reference data. If no row exists and no override is sent, the request fails with `RATES_REQUIRED` and a field error on the missing rate.

**Currencies.** Price, freight, local charges and the answer can use different currencies from the list USD, EUR, GBP, AED, PKR, INR, CNY, JPY. Compute in the price currency, then convert each final line to `show_in` with one rate snapshot (`amount / per_usd[from] × per_usd[to]`), round each converted line, and sum the rounded lines. The answer returns `fx_day`. If the newest rate is older than 3 days, add `FX_STALE`. If tariff data is older than 180 days, add `RATES_STALE`.

**Containers.** If the unit has `to_tonne` and a container type is chosen, containers = ceil(quantity × `to_tonne` ÷ `payload_t`). For other units the user types the number. This is only a helper for the freight field.

**Worked example (this is the golden test).** 100 MT basmati rice, USD 900 per MT, FOB Karachi to Jebel Ali, 4 containers, freight USD 3,800, insurance 0.3 percent, local charges USD 1,200, UAE duty 5 percent, tax 5 percent.

| Line | Calculation | USD |
| --- | --- | --- |
| Goods | 100 × 900 | 90,000 |
| Freight | typed | 3,800 |
| Insurance | 0.3% of 93,800 = 281.40 | 281 |
| Customs value | 90,000 + 3,800 + 281 | 94,081 |
| Duty | 5% of 94,081 = 4,704.05 | 4,704 |
| Tax | 5% of 98,785 = 4,939.25 | 4,939 |
| Local charges | typed | 1,200 |
| Total | sum of the lines | 104,924 |

Per MT 1,049.24. Markup over the supplier price 16.6 percent.

### 4.2 HS search rules

1. Normalise the text: trim, lower case, remove accents, collapse spaces, keep letters, digits and dots. Length 2 to 80, else `SEARCH_QUERY_INVALID`.
2. If the text has only digits and dots (2 to 6 digits once dots are removed), search by code prefix: `1006`, `1006.3` and `100630` all work. Sort by code.
3. Otherwise score each code as: alias match (exact word 3, prefix 2) + full text rank + trigram similarity of the description above 0.3. Sort by score, then code. The first result for “basmati rice” must be 1006.30 (golden test).
4. Filters: `group` (one slug from `hs_groups`) and `country` (adds duty). `limit` default 10, maximum 25. The answer says `total` (counted up to 100).
5. The code detail answer adds the three part reading of the code (chapter, heading, subheading) from `hs_parents`, the document and check notes (most specific scope wins, country notes added to general notes), and the duty per supported country.
6. HS code in the answer is always a 6 digit string with a dot added by the frontend. The API accepts `100630`, `1006.30`, `1006 30`.

### 4.3 Content rules

- Content has the status `draft`, `published` or `retired`. Only `published` is public. A retired help article answers 404 and leaves the search.
- `content sync` is idempotent: it compares `content_hash`, writes only changes, and records one row per file type in `content_sync_runs`. Rows that are missing from the files are listed in the report and removed only with `--prune`.
- A help article is Markdown with a front matter block (slug, topic, title, summary, audience, related, reviewed\_on). The sync converts it to `blocks`. The block types are `heading` (level 2 or 3), `paragraph`, `list` (ordered or not), `callout` (tone info, tip or warning), `table`. Inline parts are `text`, `strong`, `em`, `link`. Anything else (raw HTML, images, scripts, iframes) fails the sync.
- A link is allowed only if it is a site path found in `content/links.yml` or an `https` address whose host is in the same file. External links are marked `external: true`.
- Glossary and FAQ answers are plain text with the same inline parts.
- A sync that fails validation changes nothing (one transaction per file type).

### 4.4 Other states and limits

| Object | Rule |
| --- | --- |
| Support ticket | `new` when created, `answered` and `closed` set by staff with `python -m app.cli support set-status SUP-2026-000123 answered`. No other path |
| Support attachment | Unattached files expire after 1 hour. A ticket has at most 5 files |
| Prefill token | One use, 60 minutes. A used or expired token answers 410 `PREFILL_EXPIRED` |
| Saved estimate | Belongs to the company. Any seller or buyer member who can create RFQs can save and read. Only the creator or an admin can delete. At most 50 per company, then `ESTIMATE_LIMIT` |
| Consent | Version 1. When the notice text changes, the version rises and the frontend asks again |
| Display currency | One of the 8 currencies. Saved only for signed in users |
| Feedback | One vote per visitor per page per day (a repeat changes nothing and answers success) |

## 5. Flows step by step

### 5.1 HS code finder

1. The user types words (“basmati rice”). The frontend calls `GET /v1/public/hs/search?q=basmati rice&country=AE`.
2. The server checks the rate limit (120 per minute per IP), normalises the text and searches (rule 4.2). The answer has up to 10 rows with `code`, `description`, `plain_words`, `examples`, `group` and `duty` for the chosen country.
3. The user picks a row. The frontend calls `GET /v1/public/hs/100630?country=AE`. The answer has the three part reading of the code, plain words, duty for every supported country, the document and check notes.
4. “Use in landed cost” opens the calculator with `?hs=100630`. “Use in a new RFQ” calls `POST /v1/public/tools/prefills` with the HS code and opens the RFQ page with the returned token.
5. The HS picker overlay on the calculator uses `GET /v1/public/hs/suggest?q=` (top 5, short rows).
6. The server adds one count to `tool_usage_daily` for the tool `hs_finder`.

### 5.2 Landed cost calculator

The page needs no sign in. The server does all the maths. The diagram shows the order of the steps and which reference data each step reads.

*Diagram: Every step is rounded before the next one starts (landed cost calculation · 11 steps, 2 reference tables)*

Inputs · price, qty, terms\
Incoterm rule · who pays what\
Goods · qty × unit price\
Freight · then insurance\
Customs value · CIF or FOB basis\
Duty · rate × value\
Tax · on value plus duty\
Local charges · 0 for DDP\
Total · sum of the lines\
Show currency · converts each line\
Exchange rates · one snapshot a day\
Tariff table · duty and tax rates\
Dashed boxes are reference data read by the calculation.

1. The page loads `GET /v1/public/tools/landed-cost/options`: Incoterms with their rule, units, container types, currencies, destination countries and the date of the newest rates. One call, cached for 1 hour.
2. The user picks a product, an HS code (finder or overlay), quantity, unit, price and currency, the Incoterm, ports, container, freight, insurance rate, local charges and the display currency. Ports come from `GET /v1/public/ports?q=`.
3. After a 400 ms pause the frontend sends `POST /v1/public/tools/landed-cost/calculate` with all inputs. The server validates them, loads the rule of the Incoterm, the tariff row and the rate snapshot, runs the steps of rule 4.1 and answers with the lines, the total, the markup and the warnings.
4. The user may type another duty or tax rate. The frontend sends it as `duty_pct` or `tax_pct`. The answer then carries the warning `DUTY_OVERRIDDEN` or `TAX_OVERRIDDEN`.
5. “Save estimate” calls `POST /v1/me/landed-cost-estimates` with the inputs and a name. The server calculates again from the inputs (it never trusts numbers sent by the browser), stores inputs and result, and answers with the estimate. Over 50 saved estimates the answer is `ESTIMATE_LIMIT`.
6. “Post an RFQ with these numbers” calls `POST /v1/public/tools/prefills`. The server saves product, HS code, quantity, unit, Incoterm, destination and target price in `calc_prefills` and answers with a token valid for 60 minutes. A visitor who is not signed in goes through the sign in gate and comes back to `/rfqs/new?prefill=<token>`.
7. The RFQ page (Module 2) calls `GET /v1/prefills/{token}` (sign in required) and fills the form. When the RFQ is created with `prefill_token`, the Module 2 code calls `consume_prefill(token)` from this module inside the same transaction.

### 5.3 Help search and articles

1. The help centre page loads `GET /v1/public/help/topics` (topics with their article titles in order).
2. A search calls `GET /v1/public/help/search?q=letter of credit`. The server searches articles, FAQs and glossary together and answers with typed hits (`kind` is `article`, `faq` or `term`), a short snippet made by `ts_headline` with plain markers (no HTML), and the path to open.
3. A search with no hits adds one count to `help_search_misses`. Staff read it with `python -m app.cli help misses` to decide which article to write.
4. An article opens with `GET /v1/public/help/articles/{slug}`. The answer has `blocks`, `related` articles, `reviewed_on` and the topic.

### 5.4 Contact support

1. The user opens the form. If signed in, the frontend fills name and email from the profile and may fill `linked_ref` from the page the user came from.
2. Each file is sent alone to `POST /v1/public/support/attachments` (multipart). The server checks type, size and content, stores it in the private bucket and answers with `attachment_id`.
3. The form sends `POST /v1/public/support/tickets` with `Idempotency-Key`. The server validates, checks the limits of section 9, links the order or RFQ number to a record only if the signed in user is a member of that record’s company, saves the ticket, attaches the files and creates the reference.
4. Two emails go to the outbox: one to `SUPPORT_INBOX_EMAIL` with the data and signed file links (valid 7 days), and one confirmation to the sender with the reference only. The confirmation never repeats the message text.
5. The answer is `{ref, reply_time_text}`. Staff answer from the support mailbox with Reply-To set to the sender.

### 5.5 Feedback, currency and consent

1. “Was this guide helpful?”: `POST /v1/public/feedback` with `page_key` and `vote`. After a No the frontend may send a second call with the same key and a `comment` up to 500 characters; the server updates the day’s row for that visitor.
2. The currency selector reads `GET /v1/public/fx-rates`. A signed in user who picks a default calls `PUT /v1/me/preferences`.
3. The cookie notice sets the `sd_consent` cookie in the frontend server (not in this API). A signed in user also calls `PUT /v1/me/consent`.

### 5.6 Deploy and scheduled work

1. The Railway release command runs `python -m app.cli content sync`. It reads `content/` and `data/`, validates, writes changes in one transaction per file type and stops the release if validation fails.
2. A cron at 06:10 UTC runs `fx refresh`. See section 7 for all jobs.

## 6. API reference

All routes use the error envelope of Module 1 and send `X-Request-Id`. Public routes need no login, read no cookie and are limited per IP with the Postgres `rate_limits` table. Money is always a string with the decimals of its currency. HS codes are 6 digit strings without a dot. Lists use `limit` and `cursor` only where noted.

**Public routes (no login)**

| Method and path | Purpose | Input | Limit and cache |
| --- | --- | --- | --- |
| `GET /v1/public/site-config` | Support contacts, support hours text, reply time text, dispute and verification days, Incoterms and HS editions, guides reviewed date, cookie notice version | none | 300 per minute. Cache 5 minutes |
| `GET /v1/public/fx-rates` | Latest rates per USD for the 8 currencies, `day`, `stale` flag | none | 300 per minute. Cache 1 hour |
| `GET /v1/public/incoterms` | The 11 terms with stages, plain text, good for, risk text, rule | none | Cache 1 hour |
| `GET /v1/public/glossary` | Terms, grouped by letter | `letter`, `q` | Cache 1 hour |
| `GET /v1/public/glossary/{slug}` | One term (aliases resolve to the main slug and answer 200 with `canonical_slug`) | none | Cache 1 hour |
| `GET /v1/public/faqs` | FAQ items | `topic` (buyers, sellers, payments, shipping) | Cache 1 hour |
| `GET /v1/public/help/topics` | Topics with article titles | none | Cache 1 hour |
| `GET /v1/public/help/articles/{slug}` | One article with blocks | none | Cache 1 hour |
| `GET /v1/public/help/search` | Search over articles, FAQs and terms | `q` (2 to 80 characters) | 120 per minute |
| `GET /v1/public/hs/groups` | The filter chips | none | Cache 1 day |
| `GET /v1/public/hs/search` | Search HS codes | `q`, `group`, `country`, `limit` | 120 per minute |
| `GET /v1/public/hs/suggest` | Top 5 short rows for the picker | `q` | 120 per minute |
| `GET /v1/public/hs/{code}` | Code detail | `country` (optional) | 300 per minute. Cache 1 hour |
| `GET /v1/public/tariffs/countries` | Supported destinations with tax label, rate, basis and checked date | none | Cache 1 day |
| `GET /v1/public/ports` | Search ports | `q`, `kind` (sea, air, any), `limit` up to 20 | 120 per minute |
| `GET /v1/public/tools/landed-cost/options` | Everything the calculator form needs | none | Cache 1 hour |
| `POST /v1/public/tools/landed-cost/calculate` | Run the calculation | body below | 60 per minute |
| `POST /v1/public/tools/prefills` | Make a one use token to prefill an RFQ | `kind` (`rfq`) and fields below | 20 per hour |
| `POST /v1/public/support/attachments` | Upload one file | multipart `file` | 20 per hour |
| `POST /v1/public/support/tickets` | Create a ticket | body below, header `Idempotency-Key` | 5 per hour per IP, 10 per day per email |
| `POST /v1/public/feedback` | Save a guide vote | `page_key`, `vote`, optional `comment` | 30 per hour |
| `GET /v1/public/content-index` | Paths and last changed dates of guides, help articles and terms, for the sitemap | none | Cache 1 hour |

**Routes that need a signed in user**

| Method and path | Purpose | Notes |
| --- | --- | --- |
| `GET /v1/prefills/{token}` | Read a prefill (does not use it) | 404 if unknown, 410 `PREFILL_EXPIRED` if used or expired |
| `GET /v1/me/preferences` and `PUT /v1/me/preferences` | Display currency | `{display_currency: "AED"}` or null |
| `PUT /v1/me/consent` | Save the cookie choice | `{version: 1, choice: "all"}` |
| `POST /v1/me/landed-cost-estimates` | Save an estimate | Role: owner, admin, sales. 201 |
| `GET /v1/me/landed-cost-estimates` | List the company’s estimates, newest first | `limit` up to 50 |
| `GET /v1/me/landed-cost-estimates/{id}` | One estimate with inputs and saved result | Foreign id answers 404 |
| `DELETE /v1/me/landed-cost-estimates/{id}` | Delete | Creator or admin |

The company comes from the membership, never from the request (Module 1 rule).

**Calculate: request**

```json
{
  "product_name": "Basmati rice 1121 steam",
  "hs_code": "100630",
  "quantity": "100",
  "unit": "MT",
  "unit_price": { "amount": "900", "currency": "USD" },
  "incoterm": "FOB",
  "origin_port": "PKKHI",
  "destination_port": "AEJEA",
  "container_type": "20ft",
  "containers": 4,
  "freight": { "amount": "3800", "currency": "USD", "mode": "total" },
  "insurance_pct": "0.3",
  "local_charges": { "amount": "1200", "currency": "USD" },
  "duty_pct": null,
  "tax_pct": null,
  "included_transport": null,
  "show_in": "USD"
}
```

Required: `quantity`, `unit`, `unit_price`, `incoterm`, `destination_port` (or `destination_country`), `show_in`. Everything else is optional. `freight.mode` is `total` or `per_container`. `hs_code` is optional when `duty_pct` is sent.

**Calculate: answer (200)**

```json
{
  "currency": "USD",
  "lines": [
    { "key": "goods", "amount": "90000.00" },
    { "key": "freight", "amount": "3800.00" },
    { "key": "insurance", "amount": "281.00", "rate_pct": "0.3" },
    { "key": "duty", "amount": "4704.00", "rate_pct": "5" },
    { "key": "tax", "amount": "4939.00", "rate_pct": "5", "label": "VAT" },
    { "key": "local", "amount": "1200.00" }
  ],
  "customs_value": { "amount": "94081.00", "basis": "CIF" },
  "total": "104924.00",
  "per_unit": "1049.24",
  "markup_pct": "16.6",
  "containers": 4,
  "rates": { "country": "AE", "source": "tariff", "checked_on": "2026-12-01", "stale": false },
  "fx": { "day": "2026-12-23", "converted": false },
  "warnings": [],
  "request_id": "req_8f2c1"
}
```

The labels (“Goods”, “Sea freight”) are written by the frontend from `key`. `warnings` holds codes: `LINE_INCLUDED_IN_PRICE`, `DUTY_OVERRIDDEN`, `TAX_OVERRIDDEN`, `FOB_BASIS_ESTIMATE`, `RATES_STALE`, `FX_STALE`. With a different `show_in`, every line is converted, `converted` is true and `rate_per_usd` for each currency used is returned in `fx.rates`.

**HS search: answer for `q=basmati rice&country=AE`**

```json
{
  "query": "basmati rice",
  "total": 5,
  "items": [
    {
      "code": "100630",
      "description": "Rice, semi-milled or wholly milled",
      "plain_words": "Rice that has had the husk and bran removed.",
      "examples": ["Basmati", "Sella", "IRRI-6 white rice"],
      "group": "rice-grains",
      "duty": { "country": "AE", "pct": "5", "checked_on": "2026-12-01" }
    }
  ]
}
```

**HS detail: answer for `GET /v1/public/hs/100630`**

```json
{
  "code": "100630",
  "parts": [
    { "level": "chapter", "code": "10", "title": "Cereals" },
    { "level": "heading", "code": "1006", "title": "Rice" },
    { "level": "subheading", "code": "100630", "title": "Rice, semi-milled or wholly milled" }
  ],
  "plain_words": "Rice that has had the husk and bran removed.",
  "duties": [ { "country": "AE", "pct": "5", "checked_on": "2026-12-01" } ],
  "documents": ["Phytosanitary certificate", "Certificate of origin", "Packing list"],
  "checks": ["Moisture", "Broken grain percent", "Pesticide residue"],
  "edition": "HS 2022",
  "national_digits_note": "The first 6 digits are the same in every country."
}
```

**Create ticket: request and answer**

```json
{
  "name": "Ayesha Khan",
  "email": "ayesha@example.com",
  "topic": "order",
  "linked_ref": "ORD-2026-0042",
  "error_ref": null,
  "message": "The bill of lading upload fails on my order.",
  "attachment_ids": ["0b1f6d4e-6d8a-4f1e-9a53-3a2b9c5f7d10"]
}
```

```json
{ "ref": "SUP-2026-000123", "reply_time_text": "We reply within one working day" }
```

Topics (version 1, the design must show these): `account`, `rfq`, `order`, `payment`, `verification`, `invoice`, `bug`, `other`. The status is 201.

**Save estimate: request and answer (201)**

```json
{ "name": "Rice to Jebel Ali", "inputs": { "...the same object as calculate...": true } }
```

```json
{
  "id": "6d0c1a9e-3f9b-4a53-8d1c-5b2e7f0a9c11",
  "name": "Rice to Jebel Ali",
  "inputs": { "...": true },
  "result": { "...the calculate answer...": true },
  "fx_day": "2026-12-23",
  "tariff_checked_on": "2026-12-01",
  "created_at": "2026-12-23T16:04:11Z"
}
```

**Feedback**

```json
{ "page_key": "guide:incoterms", "vote": "no", "comment": "Add an example for DPU." }
```

Answer `200 {"ok": true}`. Allowed `page_key` values are `guide:` plus a guide slug (incoterms, shipping-customs, customs-documents, glossary, how-it-works, trade-assurance, safety-disputes) or `help:` plus a published article slug. Anything else is a 422.

**Site config: answer**

```json
{
  "support": { "whatsapp": "+920000000000", "email": "support@example.com", "phone": "+920000000000", "hours_text": "Monday to Friday, 9am to 6pm PKT", "reply_time_text": "We reply within one working day" },
  "numbers": { "dispute_open_days": 7, "dispute_reply_days": 5, "dispute_review_days": 10, "verification_review_days_min": 3, "verification_review_days_max": 5 },
  "editions": { "incoterms": "2020", "hs": "2022" },
  "incoterms_note": "Incoterms 2020 is still the current edition.",
  "guides_reviewed_on": "2026-12-01",
  "cookie_notice_version": 1
}
```

The values above are examples. The real values are in `site_settings`.

## 7. Jobs, events and caching

**Scheduled jobs** (Railway cron, times in UTC; every job is safe to run twice)

| Job | When | What it does |
| --- | --- | --- |
| `fx refresh` | Every day 06:10 | Fetch rates from `FX_SOURCE_URL` (10 second timeout, 3 tries). Accept only if all 7 non USD currencies are present, every rate is above 0, each rate is within 15 percent of yesterday, and AED is within 1 percent of 3.6725 per USD. Write one row per currency for the day. If a check fails, keep yesterday’s rates and log an error. If the newest day is older than 3 days, email the staff address |
| `tariff stale check` | Every Monday 05:00 | Email staff the countries whose `checked_on` is older than 150 days |
| `cleanup hourly` | Every hour | Delete expired `calc_prefills` (1 day after expiry), delete unattached `support_attachments` older than 1 hour with their files |
| `cleanup daily` | Every day 02:30 | Delete `tool_seen` and `feedback_seen` older than 2 days, `help_search_misses` not seen for 180 days, `content_feedback` older than 24 months, tickets older than 24 months with their attachments and files |
| `content verify` | Every day 03:00 | Compare the hash of the files in the deployed image with the database. Email staff if they differ (a failed sync) |
| `content sync` | At every deploy (release command) | Described in section 5.6. Not a cron |

The jobs are Python commands: `python -m app.cli <name>`. Each writes one log line with counts and duration and never logs inputs or message text.

**Events.** Module 6 adds no stream events (`/v1/stream` is untouched). Everything here is public or per request, so nothing needs a live update. The estimate list is refetched after save or delete.

**Caching**

| Layer | Rule |
| --- | --- |
| In process | Reference data (Incoterms, groups, tariffs, countries, ports, units, containers, settings, newest rates) is held in a `TTLCache` for 5 minutes. A `content sync` or `fx refresh` run clears it on the next request after its end (the instance checks `content_sync_runs` and the newest `fx_rates.day` every minute) |
| HTTP | Public reference routes send `Cache-Control: public, max-age=<table in section 6>, stale-while-revalidate=3600` and a weak `ETag` made from the content hash. A matching `If-None-Match` answers 304 |
| Never cached | Calculate, prefills, support, feedback, anything under `/v1/me/` and `/v1/prefills/`: `Cache-Control: no-store` |
| Cookies | Public cached routes never set a cookie and never read one. This keeps them safe for a shared cache |
| Database | Search queries use the GIN indexes. Run `EXPLAIN` on the search routes in tests and fail if there is a sequential scan on `hs_codes` with more than 5,000 rows |

**Targets.** p95 under 150 ms for calculate and under 200 ms for HS search at 20 requests per second on one Railway instance. Public reference routes under 50 ms from memory. If the targets fail, add an index before adding a cache.

## 8. Libraries and data sources

Only a few new Python packages. Everything else is already in the project from earlier modules.

| Package or extension | Used for | Rule |
| --- | --- | --- |
| `markdown-it-py` | Parse help article Markdown into tokens, then into safe blocks | Create the parser with HTML turned off. Reject tokens that are not in the block list |
| `PyYAML` (`safe_load` only) | Read `faq.yml`, `glossary.yml`, `incoterms.yml`, `links.yml`, article front matter | Never `yaml.load` |
| `cachetools` | `TTLCache` for reference data | One cache object per data kind |
| `httpx` | Fetch exchange rates | Timeout 10 seconds. Follow no redirects to another host |
| `email-validator` | Validate support email (needed by Pydantic `EmailStr`) | `check_deliverability=False` so tests need no DNS |
| `python-multipart` | Attachment upload | Already used by Module 3 |
| Postgres `pg_trgm`, `unaccent` | Typing mistakes and accents in search | Enable in the first migration of this module |
| Python `decimal` | All money maths | No `float` anywhere in the calculator. A test fails the build if `float(` appears in `tools/` |

**Data to prepare before launch (not libraries)**

| Data | Content | Who and how |
| --- | --- | --- |
| HS 2022 list | About 5,600 six digit codes with descriptions, chapter and heading titles | Import from an openly licensed HS dataset. Check the licence and keep it in `data/LICENSES.md` before importing |
| Plain words and aliases | `plain_words`, examples and everyday terms for the codes that sellers on Saudaro use first (rice, textiles, leather, surgical, spices, fruit and nuts, seafood, stone). Start with about 300 codes | Owner and a customs agent write them. Reviewed by pull request |
| Tariffs | Duty rate per 6 digit code for UAE, Saudi Arabia, United Kingdom and United States, plus tax rate and valuation basis per country | Copied from each country’s official tariff. Every file lists `source_url` and `checked_on`. Open question 4 |
| Ports | About 150 sea ports and airports with UN/LOCODE | From the public UN/LOCODE list |
| Incoterms | 11 rows for Incoterms 2020 with the stage matrix of the design | Written once from the guide board |
| Help articles | About 30 articles for the 8 topics on the help centre board | Written by the owner as Markdown files |
| Glossary and FAQ | About 60 terms and the FAQ items of the design | Taken from the boards and merged (conflict 7) |

**Tried and left out**

| Option | Why not |
| --- | --- |
| Elasticsearch, Meilisearch, Algolia | An extra service and cost. Postgres full text is enough for 5,600 codes and about 100 articles |
| A headless CMS | An extra service with its own login. Files in the repository are reviewed and versioned |
| Paid exchange rate or tariff APIs | No budget. The calculator says that rates are estimates |
| Zendesk, Freshdesk | Cost and a second place for customer data |
| CAPTCHA services | Extra third party and privacy cost. Rate limits, a hidden field and a minimum fill time are used instead |

## 9. Security

The module is mostly public, so the main risks are abuse, spam, unsafe content and leaking the little personal data it holds (support tickets). The rules of Module 1 stay: the API is the only door to the database, forced row level security, company from membership, foreign data answers 404, no secrets in logs.

**Threats and defences**

| Threat | Defence |
| --- | --- |
| Spam tickets | Limits of 5 per hour per IP and 10 per day per email. A hidden field `website` that must be empty and a `form_started_at` time that must be at least 3 seconds old. If a bot check fails the API answers 201 with a fake reference and saves nothing, so bots learn nothing |
| The confirmation email used to annoy a third person | One confirmation per ticket, at most 3 per address per day, a fixed plain text template with the reference only, and a fixed subject (“We received your message SUP-2026-000123”). The user’s text is never put in a subject or echoed |
| Header injection | Name, email and `linked_ref` reject carriage return and line feed. The email library builds all headers |
| Malicious attachment | Allowed types: PDF, PNG, JPEG, WebP, DOCX, XLSX, TXT, CSV. Type is read from the file content, not the name. Reject executables, archives, SVG, HTML and files with macros. Random storage key, original name stored only as text, file never served from the app domain. Staff open it by a signed link that sends `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`. Antivirus scanning is not in version 1 (open question 5) |
| Script in content (XSS) | Content is files from reviewed pull requests, converted to blocks. Raw HTML, images and scripts fail the sync. The API returns JSON blocks and the frontend builds elements. Links must be on the allowlist |
| Injection in search | All SQL uses parameters. Search text goes only to `websearch_to_tsquery` and trigram operators. Wildcard characters in a `LIKE` text are escaped. No regular expression comes from the user |
| CPU abuse of the calculator | Strict input sizes (section 10), no loops over user data, limit of 60 per minute per IP |
| Fake votes | One vote per visitor per page per day (daily hash), limit of 30 per hour |
| Guessing a prefill token | 128 bit random token, only the hash is stored, 60 minutes, one use. Reading it needs a signed in user |
| Reading another company’s estimates | Company from membership. A foreign estimate id answers 404 |
| Scraping the tariff data | The data is public by design. The rate limits and the cache make bulk copying slow. Nothing private is in these tables |
| SSRF | The API fetches only `FX_SOURCE_URL` from the environment. It never fetches a URL given by a user or found in content |
| Personal data in logs | Never log email, name, message text, calculator inputs or file names. Log the ticket reference and `request_id` only |

**Rules to code**

1. Name and email of a ticket are encrypted with AES-256-GCM (`FIELD_ENC_KEYS`, as in Module 1). `email_hash` is `HMAC-SHA256(ANON_HASH_KEY, lower(email))` and is used only for the daily limit.
2. IP addresses are never stored. `ip_hash` and `visitor_hash` are `HMAC-SHA256(ANON_HASH_KEY, day + ip + user agent)`. They change every day and cannot be turned back into an address.
3. The ticket `message` is plain text in the table (support staff must read it). The form must tell the user: “Do not send passwords or full card numbers”. This is a small text addition to the design.
4. Staff tools are CLI commands on the Railway shell only. There is no staff route on the internet in this module.
5. The API never sets a cookie. The frontend server sets `sd_consent` and `sd_pref` (display currency, `Secure`, `SameSite=Lax`, 1 year, no identifier).
6. All JSON answers send `X-Content-Type-Options: nosniff`. There is no HTML answer in this module.
7. CORS: only the app origin, as in Module 1. The SvelteKit server calls these routes, so browsers rarely call them directly.
8. The calculator never stores inputs unless the user saves an estimate. Tool counts hold no inputs.
9. Estimates and tickets follow the retention in section 2. The 24 month delete job removes database rows and files together.
10. The code detail and the calculator answer always carry `checked_on`, so the page cannot show a duty rate without its date.

## 10. Input limits and validation

Use Pydantic v2 models with `extra='forbid'` (an unknown field is a `VALIDATION_ERROR`). Trim every text, normalise to Unicode NFC and remove control characters (a message may keep line breaks). Field errors use the path of the field, for example `unit_price.amount`, in `field_errors[]` of the envelope.

**Calculator and prefill**

| Field | Rule |
| --- | --- |
| `product_name` | Optional, up to 120 characters |
| `hs_code` | Optional. After removing dots and spaces it is exactly 6 digits and exists in `hs_codes` (else field error `HS_NOT_FOUND`) |
| `quantity` | Decimal above 0, up to 1,000,000,000, up to 4 decimals |
| `unit` | A code in `units` |
| Any amount | String matching `^\d{1,12}(\.\d{1,4})?$`. No sign, exponent, NaN or Infinity. Unit price above 0, other amounts 0 or more |
| Currency | One of USD, EUR, GBP, AED, PKR, INR, CNY, JPY |
| `incoterm` | One of the 11 codes |
| `origin_port`, `destination_port` | A code in `ports`. The destination is needed, or send `destination_country` (2 letters) with typed `duty_pct` and `tax_pct` |
| `container_type`, `containers` | A code in `container_types`. Whole number 1 to 10,000 |
| `freight.mode` | `total` or `per_container` (needs `containers`) |
| `insurance_pct` | 0 to 5, up to 3 decimals. Default 0.3 |
| `duty_pct` | 0 to 200, up to 3 decimals |
| `tax_pct` | 0 to 100, up to 3 decimals |
| `included_transport` | 0 up to the goods amount |
| `show_in` | A supported currency |

**Search, content and preferences**

| Field | Rule |
| --- | --- |
| `q` (HS, help, glossary) | 2 to 80 characters after normalising |
| `group` | A slug in `hs_groups` |
| `country` | A code in `tariff_countries` |
| `limit` | 1 to 25 (ports up to 20, estimates up to 50) |
| `display_currency` | A supported currency or null |
| Consent `version` and `choice` | Current version. `essential` or `all` |

**Support, feedback, estimates**

| Field | Rule |
| --- | --- |
| `name` | 2 to 80 characters |
| `email` | Valid address, up to 254 characters. Stored lower case |
| `topic` | One of the 8 topics of section 6 |
| `linked_ref` | Optional, up to 40 characters, letters, digits, space, dash, slash and underscore. The server sets `linked_kind` to `order` for a reference that starts with the order prefix of Module 4, `rfq` for the RFQ prefix of Module 2, else `other` |
| `error_ref` | Optional. Pattern `^req_[A-Za-z0-9]{4,32}$` |
| `message` | 10 to 4,000 characters |
| `attachment_ids` | Up to 5. Each must be unattached, younger than 1 hour and uploaded by the same visitor hash |
| `website`, `form_started_at` | Bot checks of section 9 |
| Attachment file | Up to 10 MB each, 25 MB per ticket. Allowed types of section 9. Name up to 120 characters after cleaning |
| `page_key` | `guide:` plus a known slug or `help:` plus a published article slug |
| `vote`, `comment` | `yes` or `no`. Comment up to 500 characters and only with `no` |
| Estimate `name` | 1 to 80 characters. At most 50 estimates per company |

**Content files (checked by `content sync`)**

| Item | Rule |
| --- | --- |
| Article `slug` | `^[a-z0-9-]{3,80}$`, unique |
| Article `title` and `summary` | Up to 120 and 240 characters |
| Article body | Up to 20,000 characters, up to 200 blocks. A table has up to 12 columns and 60 rows |
| Glossary `term` and `definition` | Up to 80 and 400 characters. Each alias is unique over all terms |
| FAQ `question` and `answer` | Up to 160 and 1,200 characters |
| HS `plain_words` | Up to 240 characters |
| Tariff row | `duty_pct` 0 to 200, a known `code6`, a known country, `source_url` and `checked_on` present |
| Every link | On the allowlist of `links.yml` |

A file that breaks a rule stops the whole sync of that file type and prints the file, the row and the rule.

## 11. Errors, testing, build order and open questions

**Error codes.** Same envelope as Module 1. Codes from earlier modules (`VALIDATION_ERROR` 422, `UNAUTHENTICATED` 401, `FORBIDDEN` 403, `NOT_FOUND` 404, `RATE_LIMITED` 429 with `Retry-After`, `IDEMPOTENCY_CONFLICT` 409, `INTERNAL` 500) are used as they are. New codes:

| Code | HTTP | When |
| --- | --- | --- |
| `HS_NOT_FOUND` | 404 (detail route) or field error 422 (calculator) | The 6 digit code is not in `hs_codes` |
| `SEARCH_QUERY_INVALID` | 422 | Text shorter than 2 or longer than 80 characters after normalising |
| `RATES_REQUIRED` | 422 | No tariff row for the destination and code, and no typed `duty_pct` or `tax_pct`. Field errors name the missing rate |
| `FX_UNAVAILABLE` | 503 | No rates in the table at all (first deploy before the first refresh) or the requested currency is missing |
| `PREFILL_EXPIRED` | 410 | Token already used or older than 60 minutes |
| `ESTIMATE_LIMIT` | 409 | The company already has 50 saved estimates |
| `ATTACHMENT_INVALID` | 422 | Type, size or content check failed |
| `ATTACHMENT_LIMIT` | 422 | More than 5 files or more than 25 MB in one ticket |

Warnings are not errors. They travel in `warnings[]` of a calculate answer: `LINE_INCLUDED_IN_PRICE`, `DUTY_OVERRIDDEN`, `TAX_OVERRIDDEN`, `FOB_BASIS_ESTIMATE`, `RATES_STALE`, `FX_STALE`.

**Tests to write** (pytest, a real Postgres in CI, fixed rate and tariff fixtures)

| Area | Cases |
| --- | --- |
| Calculator (golden, 100 percent line coverage) | 1. The worked example of 4.1 gives exactly 104,924.00. 2. CIF: typed freight and insurance are ignored with `LINE_INCLUDED_IN_PRICE`. 3. DDP: duty, tax and local are 0. 4. CFR: insurance is added, freight is not. 5. United States basis FOB with and without `included_transport`. 6. JPY has 0 decimals and 0.5 rounds up. 7. Freight in EUR, price in USD, shown in AED: the total equals the sum of the rounded lines. 8. A typed duty gives the warning. A missing tariff gives `RATES_REQUIRED`. 9. Containers: 100 MT gives 4, 101 MT gives 5, piece units give null. 10. Old rates and old tariffs give the stale warnings. 11. A test fails if `float(` is used in `tools/` |
| HS search | “basmati rice” returns 100630 first. `1006.30`, `100630` and `1006 30` give the same code. “basmti rice” returns 100630 in the first 3. An alias such as “jeans” finds its code. Group and country filters work. A query with no result adds a miss row. `EXPLAIN` shows no sequential scan |
| Content sync | Running twice gives 0 changes the second time. HTML in an article fails. A link not on the allowlist fails. A duplicate glossary alias fails. A failed file changes nothing. Missing rows are only listed without `--prune` |
| Support | Happy path creates the ticket, 2 emails and the reference. A filled `website` field gives a fake success and saves nothing. The 6th ticket in an hour gives 429. A `.exe` renamed to `.pdf` is rejected. CR or LF in the name is rejected. An order reference of another company is not linked. A repeated `Idempotency-Key` returns the same reference. The 4th confirmation for one address in a day is not sent |
| Security | Public routes set no cookie. A foreign estimate id gives 404. A prefill works once. The log of a full ticket test holds no email or message text. Unknown fields in a body give 422 |
| Rates job | Missing currency, a 20 percent jump or a wrong AED value keeps the old rates and logs an error |
| Estimates | Save recalculates from inputs and ignores a result sent by the client. The 51st gives `ESTIMATE_LIMIT`. Only the creator or an admin deletes |

**Build order (one pull request each)**

1. Migrations of group A, `site_settings`, `/site-config`, preferences, consent, `fx_rates`, the `fx refresh` job and `/fx-rates`.
2. The `content sync` command with validation, then Incoterms, units, containers, ports, glossary and FAQ with their routes.
3. HS data import, `hs_parents`, groups, search, suggest, detail and notes.
4. Tariff import, `tariff_countries` and its route.
5. The calculator function and its golden tests first, then `/options`, `/calculate` and prefills.
6. Saved estimates, `GET /v1/prefills/{token}` and `consume_prefill` for Module 2.
7. Help topics, articles, search, misses and the content index.
8. Support attachments, tickets, emails and all limits.
9. Feedback and tool usage counts.
10. Cleanup jobs, retention, stale checks and `content verify`.
11. Hardening: rate limit table review, security tests, performance test, update of the OpenAPI file so the frontend client is generated from it.

**Definition of done**

- Every route of section 6 exists in the OpenAPI file with examples and error codes.
- All tests above pass in CI and the calculator has 100 percent line coverage.
- `content sync` runs on an empty database and builds a working site from the files.
- No public route sets a cookie. No log holds personal data.
- The design conflict table of section 1 was sent to the design owner.

**Open questions for the owner**

1. Dispute days (7 to open, 5 to reply, 10 to review) and verification days (3 to 5) are written in the guides. Do these match the rules built in Modules 2 and 4? If not, which side changes?
2. Exchange rates: the free source and its terms of use (attribution, daily limit, commercial use) must be confirmed before launch. If the terms do not fit, rates can be typed once a week by staff in `site_settings`.
3. Incoterms note: the guide says there is no newer edition than Incoterms 2020 and that the next one is expected as Incoterms 2030. Confirm this with the ICC site before launch and set `reviewed_on`.
4. Tariff data: which destinations at launch (version 1 assumes UAE, Saudi Arabia, United Kingdom, United States) and who updates the files and how often (every 6 months is assumed)?
5. Attachments: is a virus scan needed before staff open files? Without a scan, staff must open files from a safe computer only. A scan means one more service.
