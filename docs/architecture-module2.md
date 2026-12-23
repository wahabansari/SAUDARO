# SAUDARO Backend Architecture: Module 2 (Marketplace and Trust)

Dec 23, 2026 · @Muhammad Wahab Ansari

## 1. Scope

Module 2 adds everything behind the marketplace and trust pages: categories, stores, products, search, public store records (the deal passport), supplier comparison and seller verification. It sits on the Module 1 service (same FastAPI app, same Supabase project, same login, same rules) and adds no new service.

**What the pages need from the backend**

| Page | Backend work |
| --- | --- |
| Home | Featured products, categories with counts, public totals |
| Catalog and category pages | Search, filters with counts, sorting, paging, market summary per category and country |
| Product detail | Product with price tiers, specs, documents with access levels, reviews, questions and answers, store summary |
| Stores and store profile | Store directory, store page, store products, certificates, reviews, save and report |
| Deal passport | Public trade record of a store, built from completed deals only |
| Compare suppliers | Side-by-side comparison of up to 4 stores or products |
| Verification | Seller application, document upload, staff review, levels, expiry checks |

**Also built here, because the pages above are empty without it**

- The seller side: create and publish a store, create and publish products, upload images and documents. Its screens come with the seller tools in a later module; the API is needed now.
- A small staff side: review verification applications, handle reports, hide content. No staff screens are designed yet (see section 10).
- The read side of reviews and deal records. They are written by the RFQ, chat and order modules later; until then they are empty, and the pages show an honest “no completed deals yet”.

**Left out of Module 2:** chat, RFQs and quotations, samples, orders, payments, disputes, invoices, and writing reviews. The design shows a few things that need data from those modules (reply time, on-time shipment, “online now”, “trade assurance eligible”); each is returned as empty until its module exists, and the page hides it rather than showing a made-up number.

## 2. Architecture additions

Module 2 adds no new server, no Redis and no search engine. It adds modules inside the existing FastAPI app, one new Storage bucket layout and Postgres full-text search. Everything else stays as in the Module 1 doc.

**New code modules (under `app/modules/`)**

| Module | Owns |
| --- | --- |
| `catalog` | Categories, products, price tiers, specs, product images, product documents |
| `stores` | Store page, store certificates, saved stores, store reports |
| `search` | Query building, filters, facet counts, sort, keyset paging |
| `verification` | Applications, verification documents, levels, expiry checks, staff review |
| `reviews` | Read side of reviews, rating summaries (writing comes with orders) |
| `passport` | Store trade record: counters, rolling 12 months, recent deals |
| `compare` | Compare sets (up to 4) and the comparison payload |
| `media` | Upload checks, image re-encoding, signed links |
| `staff` | Staff-only endpoints (review queue, takedown, reports) |

**Where each kind of data lives**

| Data | Place | Why |
| --- | --- | --- |
| Products, stores, reviews, counters | Postgres, schema `app` | One source of truth, joins and transactions |
| Public product and store images | Supabase Storage bucket `public-media` (re-encoded WebP, random names) | Safe to show to everyone, cacheable |
| Certificates and trade documents | Storage bucket `private-docs` (no public link) | Only served through short signed links after an access check |
| Verification papers (registration, tax, bank letter) | Storage bucket `kyc-docs`, encrypted before upload | Most sensitive files; staff and the owner only |
| Search index | Postgres columns and indexes (`tsvector`, `pg_trgm`) | Enough for the first tens of thousands of products, no extra service |
| Counters and rolling stats | Postgres table refreshed by a Railway cron job | No Redis needed |

**Search stays in Postgres on purpose.** At this stage a separate search engine is cost and one more place where data can leak. The search module hides the engine behind one function, so it can be swapped later without touching the API.

**Who can see what**

Three kinds of caller reach Module 2 endpoints, and every route declares which one it accepts.

| Caller | Sees |
| --- | --- |
| Guest (no login) | Catalog, product basics, price range, store name and badge, public passport. No document files, no contact details, no exact tier prices beyond what the design shows to guests |
| Signed-in user | Everything a guest sees, plus full price tiers, saving stores, compare sets, asking questions. Documents marked verified-importers-only need a verified company (Level 1 or higher) |
| Store member (owner, admin, sales) | Their own store’s drafts, hidden items, verification files, private reports |
| Staff | Review queue, takedowns, reports. A separate `staff` flag on the profile, never settable through the public API |

Requests from the website still go through the SvelteKit server (the BFF from Module 1), which adds the cookie session. Guest pages are fetched by the SvelteKit server without a token, so the public API can be cached for 60 seconds at the edge without ever mixing guest and signed-in answers.

## 3. Data model

Module 2 adds 23 tables (22 below and \`product\_history\` in section 10) to the `app` schema. All follow the Module 1 rules: UUID primary keys, `created_at` and `updated_at`, row level security forced, and the app role gets only the grants it needs. A store is not a new table: it is the Module 1 `companies` row with `kind` exporter or both, plus a `store_profiles` row.

**Catalog**

| Table | Key columns | Rules |
| --- | --- | --- |
| `categories` | id, parent\_id, slug, name, sort\_order, is\_active | Two levels (category, subcategory). Slug unique. Edited by staff only. Product counts are computed, not stored |
| `products` | id, company\_id, category\_id, slug, title (max 140), summary (max 300), description (max 5000), status (draft, published, hidden, removed), moq\_qty, moq\_unit, incoterms\[\], loading\_port, hs\_code, lead\_time\_min\_days, lead\_time\_max\_days, packing\_text, price\_currency, price\_min, price\_max, price\_negotiable, samples\_available, accepts\_lc, origin\_country, search\_vector, published\_at, view\_count | `company_id` comes from the seller’s membership. `price_min <= price_max`. Only `published` rows are public. `slug` is unique per store |
| `product_price_tiers` | product\_id, min\_qty, max\_qty (null = open), unit\_price | Up to 6 tiers, ranges must not overlap, price must fall as quantity rises |
| `product_specs` | product\_id, label (max 60), value (max 200), sort\_order | Up to 30 rows, plain text only (the grain length, moisture, purity rows in the design) |
| `product_images` | id, product\_id, storage\_path, width, height, sort\_order, alt\_text | Up to 8 images, one marked first. Files are re-encoded WebP in `public-media` |
| `product_certifications` | product\_id, certification\_id | Link to the shared list below. Shown as a badge only when a matching checked certificate exists on the store |
| `certification_types` | id, code (halal, haccp, iso22000, globalgap, organic, brcgs, ce, other), name | Fixed list, edited by staff |
| `product_faqs` | id, product\_id, question, answer, answered\_by, is\_public | Seller written answers. Buyer questions arrive through chat in Module 3 |
| `product_documents` | id, product\_id, kind (invoice sample, packing list, certificate, origin, lab report), file\_path, size\_bytes, access (public, verified\_importers), valid\_to, checked\_by\_staff, checked\_at | Files live in `private-docs`. `access` decides who gets a signed link |

**Stores and trust**

| Table | Key columns | Rules |
| --- | --- | --- |
| `store_profiles` | company\_id (primary key), slug, display\_name, about (max 3000), cover\_path, logo\_path, city, country, main\_products, export\_markets\[\], year\_established, employees\_band, status (draft, published, suspended), published\_at | One per exporter company. Published only when the company has Level 1 or higher |
| `store_certificates` | id, company\_id, certification\_type\_id, number, issuer, valid\_from, valid\_to, file\_path, status (pending, checked, rejected, expired), checked\_at | A badge shows only for `checked` and not expired. A nightly job sets `expired` |
| `verification_applications` | id, company\_id, target\_level (2 or 3), status (draft, submitted, in\_review, needs\_changes, approved, rejected, withdrawn), submitted\_at, reviewed\_by, reviewed\_at, decision\_note, next\_check\_at | One open application per company. History is kept |
| `verification_documents` | id, application\_id, kind (registration, tax, bank\_letter, export\_licence, import\_licence, factory\_audit, supplier\_contract, warehouse\_proof), file\_path (encrypted), mime, size\_bytes, status (uploaded, accepted, rejected), reject\_reason | Files in `kyc-docs`. Each rejected paper carries a reason, as the Verification page promises |
| `verification_events` | id, company\_id, level\_from, level\_to, reason, actor\_id, created\_at | Append only. Feeds the verification timeline on the passport |

The company row keeps a `verification_level` (0 to 3) and `verified_until` date, copied from the last approved event, so listing queries need no join.

**Public record and engagement**

| Table | Key columns | Rules |
| --- | --- | --- |
| `store_stats` | company\_id, window\_end, deals\_completed, on\_time\_rate, response\_rate, dispute\_rate, repeat\_buyer\_rate, avg\_reply\_hours, rating\_avg, rating\_count, export\_markets\_count | Rebuilt nightly from deal records. Empty (null) until Module 3 and 4 write deals. Never edited by hand |
| `deal_records` | id, seller\_company\_id, buyer\_country, buyer\_label, product\_title, value\_band, delivery\_result (on\_time, late, pending), outcome (completed, resolved, cancelled), completed\_at | Written only by the orders module when a deal is delivered and paid. Buyer name is never stored here, only country and a label such as “Dubai buyer” |
| `reviews` | id, deal\_record\_id (unique), seller\_company\_id, product\_id, reviewer\_company\_id, rating\_overall, rating\_quality, rating\_as\_described, rating\_communication, rating\_shipping, body (max 1500), status (visible, hidden), created\_at | One review per completed deal, so reviews cannot be bought. Reading is built now, writing in Module 4 |
| `saved_stores` | user\_id, company\_id, created\_at | Primary key on both. Max 200 per user |
| `saved_products` | user\_id, product\_id, created\_at | Max 500 per user |
| `compare_sets` | id, user\_id, created\_at | One active set per user |
| `compare_items` | compare\_set\_id, company\_id, product\_id (nullable), position | Max 4 per set. A guest compare lives in the browser and is sent as a list of ids |
| `reports` | id, reporter\_id, target\_type (product, store, review), target\_id, reason, note, status (open, actioned, dismissed) | One open report per reporter and target |

**Search support:** a GIN index on `products.search_vector`, a trigram index on `title` and on the store `display_name`, and btree indexes on `(status, category_id, published_at)`, `(status, price_min)` and `(company_id, status)`. Extensions needed: `pg_trgm`, `unaccent`.

**Rules that apply to the whole model**

- Deleting a product sets `status = removed` and keeps the row for 90 days, so old links and reports still resolve.
- A product is public only when `products.status = published`, the store is `published`, and the company is not suspended. This is one SQL view, `app.v_public_products`; no public query reads the base table.
- Money is stored as `numeric(14,2)` with a currency code, never as a float. Display conversion uses the Module 1 `fx_rates` table and is done on the website, not stored.
- Text fields are stored as plain text. Any HTML is stripped on write (section 9).

## 4. Search, filters, sorting and paging

One endpoint, `GET /v1/products`, serves the catalog, category pages, the store product tab and the filter drawer. The same query builder serves `GET /v1/stores`. Every filter is optional, validated and turned into a parameterised SQL clause; no filter text is ever pasted into SQL.

**Filters (as shown in the Catalog and the filter drawer)**

| Query parameter | Type and limits | Meaning |
| --- | --- | --- |
| `q` | text, 2 to 80 characters | Free text over title, summary, category, store name |
| `category` | category slug | Category or subcategory (a category includes its children) |
| `origin` | 2-letter country code, up to 5 | Origin country |
| `incoterm` | list from the 11 Incoterms 2020 codes | FOB, CIF, CFR, FCA, EXW, DAP, DDP and the rest. The UI groups CFR and CIF, DAP and DDP |
| `price_min`, `price_max`, `currency` | numbers 0 to 1,000,000,000 and a supported currency | Compared after converting the stored price to the chosen currency with the latest `fx_rates` |
| `moq_min`, `moq_max`, `moq_unit` | numbers and a unit | Minimum order quantity range, units are compared only within the same unit |
| `cert` | list from `certification_types`, up to 6 | Product has every listed certificate (checked and valid) |
| `verified` | boolean | Store level 2 or higher |
| `level` | 1, 2 or 3 | Store at least this level |
| `samples` | boolean | Samples available |
| `negotiable` | boolean | Price negotiable |
| `lc` | boolean | Accepts L/C |
| `lead_days_max` | 15, 30, 45 | Lead time at most that many days |
| `years_min` | 0 to 50 | Years on Saudaro |
| `supplier_type` | manufacturer, trading, other | From the company business type |
| `sort` | relevant, newest, price\_asc, price\_desc, moq\_asc, verified | Default `relevant` with `q`, otherwise `newest` |
| `cursor`, `limit` | opaque text, 1 to 48 (default 24) | Keyset paging |

An unknown parameter or an out-of-range value returns `VALIDATION_FAILED` with the field named. The filters that the design shows as chips (“Halal”, “Verified only”) are sent as the same parameters.

**How a text search is ranked**

1. The text is normalised (lowercase, `unaccent`) and split into words; up to 8 words are used.
2. `products.search_vector` is built by a trigger from title (weight A), category and store name (B), summary and specs (C), description (D).
3. The query uses `websearch_to_tsquery`, so quotes and minus signs from users cannot break it.
4. If fewer than 5 rows match, a second pass uses trigram similarity on the title (`similarity > 0.3`), which handles typos such as “basmatti”.
5. Rank = text rank, plus a small boost for verification level and a small boost for newer listings. A store cannot buy rank, and nothing in the formula is self-reported.

**Filter counts.** The drawer and sidebar show how many results each option has (“Basmati rice 132”). Counts are returned in `facets` when `facets=1` is sent on the first page only, computed with the other filters applied, and capped at 10,000 so a count query never runs long. Category counts on Home and the category tree come from a cached table refreshed every 10 minutes, not live counts.

**Paging.** Keyset paging, not page numbers: the cursor is a signed, base64 token holding the sort key and the last row id, valid for 30 minutes. This stays fast on page 500 and cannot be used to skip around the data. Guests may read at most 5 pages per query; signed-in users 50 (section 9, scraping).

**The market summary on a category page** (typical price, MOQ, ports, lead time, number of verified exporters) is the 10th to 90th percentile of the published products in that category and origin, refreshed with the counts. It is hidden when fewer than 5 products exist, so one seller cannot be read out of an average.

**What a result card returns:** id, slug, title, first image (thumbnail path), category name, store name and slug, store country, verification level, MOQ with unit, lead time days, first Incoterm, loading port, price min and max with currency, negotiable flag. Nothing else, so list responses stay small (about 700 bytes a card).

## 5. Verification

Verification is a reviewed workflow with a staff decision on every paper. A store’s level is changed only by a staff approval or by an expiry job, never by the store itself.

*Diagram: A badge is granted only after staff accept every paper, and it lapses (verification states · 7 states, 2 loops)*

Application states for Level 2 and Level 3. Level 1 is automatic when the email is confirmed.\
Draft\
Submitted\
In review\
Approved\
Needs changes\
Rejected\
Re-check due\
submit\
opened\
approve\
fixable\
failed\
resubmit\
next check date\
paper expires or check missed: badge removed, re-apply

A rejected application stays on file, and the store may apply again at no cost, as the Verification page states.

**Levels**

| Level | Name | How it is reached | Shown on the store |
| --- | --- | --- | --- |
| 0 | None | Account exists | Nothing. The store cannot publish products |
| 1 | Registered | Email confirmed and company name recorded (Module 1) | “Registered”, store can publish |
| 2 | Verified | Staff accept registration, tax number, bank letter, certificates | “Verified” badge, `verified_until` date |
| 3 | Verified+ | Level 2 plus a facility visit or third-party audit report | “Verified+” badge, renewed every 12 months |

**Papers required (from the Verification page)**

| Store type | Required for Level 2 | Optional for Level 3 |
| --- | --- | --- |
| Manufacturer | Registration, tax number, product certificates, bank letter | Factory audit report |
| Trading company | Registration, tax number, export licence, bank letter | Supplier contracts |
| Importer | Registration, tax number, import licence if required | Warehouse proof |

**Review rules**

1. The application can be submitted only when every required paper for the store type is uploaded and passes the file checks (section 7).
2. Staff open one paper at a time through a short signed link (60 seconds). Every open is written to the audit log.
3. Each paper is accepted or rejected with a reason from a fixed list (expired, name does not match, unreadable, bank letter for another company, wrong type, other with a note). The store sees the reason for each rejected paper.
4. A second staff member must approve Level 3 and any application the first reviewer marks as high risk. The reviewer cannot be the same person who prepared the application.
5. Approval writes a `verification_events` row, sets `companies.verification_level` and `verified_until`, and sends the store an email and an in-app notification.
6. The registration number and tax number, once accepted, are copied into the Module 1 encrypted company fields. Staff see them in full, nobody else does.

**Expiry and re-checks (Railway cron, daily at 02:00 UTC)**

- 30 days and 7 days before a certificate or the 12-month date ends, the owner gets a reminder email.
- On the date, an expired certificate is marked `expired` and its badge disappears from products at once. A store with no valid certificate for its required papers drops to Level 1 and a `verification_events` row records why.
- The job is idempotent: running it twice on the same day changes nothing the second time.

**What the badge does not promise.** The API never calls a store “guaranteed”. The response carries `level`, `verified_until` and the list of checked papers by name only, never the files, so the page can show “Documents reviewed” without implying more.

## 6. API reference

All routes live under `/v1`, return JSON, and use the Module 1 error envelope and error codes. Module 2 adds the codes at the end of this section. “Guest” means no token needed; “User” needs a signed-in session; “Store” needs a store role (owner, admin or sales as stated); “Staff” needs the staff flag.

**Public browsing (Guest)**

| Method and URL | Query or body | Returns | Errors |
| --- | --- | --- | --- |
| `GET /v1/categories` | none | Category tree with product counts (cached 10 min) | none |
| `GET /v1/categories/{slug}` | none | Category, children, market summary (typical price, MOQ, ports, lead time, verified exporters) | 404 |
| `GET /v1/home` | none | Featured products (max 12), top categories (max 8), public totals (stores, countries, open RFQs, median time to first quote) | none |
| `GET /v1/products` | filters in section 4 | `{items[], facets?, next_cursor}` | 422 |
| `GET /v1/products/{store_slug}/{product_slug}` | none | Full product: title, summary, description, specs, tiers (guests get the first tier only), images, trade details (MOQ, Incoterms, HS code, lead time, packing), certifications, document list with `access` and `locked` flags (no file links), FAQ, rating summary, store card, related products (max 8) | 404 |
| `GET /v1/stores` | `q`, `category`, `country`, `level`, `sort` (relevant, newest, years, rating), `cursor`, `limit` | Store cards: name, slug, city, country, main products, level, years on Saudaro, response rate, on-time rate | 422 |
| `GET /v1/stores/{slug}` | none | Store header, stats, about, certificates (name, validity, checked flag), export markets, level, `verified_until`, counts of products and reviews | 404 |
| `GET /v1/stores/{slug}/products` | `q`, `group`, `sort`, `cursor` | Same card shape as the catalog, inside one store | 404, 422 |
| `GET /v1/stores/{slug}/reviews` | `cursor`, `limit` | Rating breakdown (5 to 1) and reviews: first name and initial, country, month, text | 404 |
| `GET /v1/stores/{slug}/passport` | none | Deal passport: counters (deals completed, on-time, response, dispute rate, repeat buyers), deals per month for 12 months, last 10 deals (country, product, value band, delivery, outcome), category ratings, verification timeline, passport number | 404 |
| `GET /v1/verification/levels` | none | Level names, what each means, papers by store type (the Verification page reads this so the text never drifts) | none |

Buyer names never appear in any public response. Review authors are shown as the design shows them: initial and surname, country and month.

**Signed-in actions (User)**

| Method and URL | Body | Returns | Errors |
| --- | --- | --- | --- |
| `GET /v1/products/{store_slug}/{product_slug}/tiers` | none | All price tiers | 401, 404 |
| `GET /v1/products/{store_slug}/{product_slug}/documents/{id}/link` | none | `{url, expires_in: 60}`, a signed link to one document | 401, 403 `DOCUMENT_RESTRICTED`, 404 |
| `PUT /v1/me/saved-stores/{store_id}` and `DELETE` | none | 204 | 401, 404, 409 `SAVE_LIMIT_REACHED` |
| `GET /v1/me/saved-stores` | `cursor` | Saved store cards | 401 |
| `PUT /v1/me/saved-products/{product_id}` and `DELETE` | none | 204 | 401, 404, 409 `SAVE_LIMIT_REACHED` |
| `GET /v1/me/saved-products` | `cursor` | Saved product cards | 401 |
| `GET /v1/compare` | `ids` (up to 4, signed in or not) | Side-by-side payload for stores or products (below) | 422 `COMPARE_LIMIT` |
| `PUT /v1/me/compare` | `{store_ids[]}` up to 4 | The saved compare set | 401, 422 `COMPARE_LIMIT` |
| `POST /v1/reports` | `{target_type, target_id, reason, note?}` | 201 `{id}` | 401, 404, 409 `ALREADY_REPORTED`, 429 |
| `POST /v1/stores/{slug}/views` and `POST /v1/products/{id}/views` | none | 204. Counted once per session per item, ignored for bots | 404 |

**The compare payload.** For each store (max 4): name, slug, city, level, years on Saudaro, orders completed, response rate, on-time rate, certificates, and, when a product is named, unit price with Incoterm, MOQ, lead time, loading port, sample policy and payment terms from the product record. A value the store has not provided is returned as `null` and shown as “Not provided”, never guessed. The payload carries `indicative: true`, matching the page note that prices are indicative until a formal quotation.

**Seller side (Store)**

| Method and URL | Role | Body or query | Returns | Errors |
| --- | --- | --- | --- | --- |
| `POST /v1/store` | owner | `{display_name, slug?, country, city, about?, main_products?}` | 201 store profile (draft) | 409 `SLUG_TAKEN`, 403 |
| `GET /v1/store` | any member | none | Own store with draft state and checklist of what is missing to publish | 404 |
| `PATCH /v1/store` | owner, admin | any editable store field | Updated store | 422, 403 |
| `POST /v1/store/publish` and `/unpublish` | owner, admin | none | Store with new status | 409 `STORE_NOT_READY`, 403 |
| `GET /v1/store/products` | any member | `status`, `q`, `cursor` | Own products including drafts | none |
| `POST /v1/store/products` | owner, admin, sales | product fields, tiers, specs | 201 draft product | 422, 409 `PRODUCT_LIMIT_REACHED` |
| `GET /v1/store/products/{id}` | any member | none | Full product with all states | 404 |
| `PATCH /v1/store/products/{id}` | owner, admin, sales | changed fields | Updated product | 404, 422 |
| `PUT /v1/store/products/{id}/tiers` | owner, admin, sales | `{tiers[]}` replaces all | Saved tiers | 422 `TIERS_INVALID` |
| `PUT /v1/store/products/{id}/specs` | owner, admin, sales | `{specs[]}` replaces all | Saved specs | 422 |
| `POST /v1/store/products/{id}/publish` and `/unpublish` | owner, admin, sales | none | Product with new status | 409 `PRODUCT_NOT_READY`, 409 `STORE_NOT_PUBLISHED` |
| `DELETE /v1/store/products/{id}` | owner, admin | none | 204 (sets `removed`) | 404 |
| `POST /v1/store/products/{id}/images` | owner, admin, sales | multipart `file`, `alt_text?` | 201 image | 413, 415 `FILE_TYPE_NOT_ALLOWED`, 409 `IMAGE_LIMIT_REACHED` |
| `PATCH /v1/store/products/{id}/images/order` | owner, admin, sales | `{ids[]}` | Reordered list | 422 |
| `DELETE /v1/store/products/{id}/images/{image_id}` | owner, admin, sales | none | 204 | 404 |
| `POST /v1/store/products/{id}/documents` | owner, admin, sales | multipart `file`, `kind`, `access`, `valid_to?` | 201 document (status pending check) | 413, 415 |
| `DELETE /v1/store/products/{id}/documents/{doc_id}` | owner, admin | none | 204 | 404 |
| `POST /v1/store/certificates` | owner, admin | multipart `file`, `type`, `number`, `issuer`, `valid_from`, `valid_to` | 201 certificate (pending) | 413, 415, 422 |
| `DELETE /v1/store/certificates/{id}` | owner, admin | none | 204 | 404 |
| `POST /v1/store/cover` and `/logo` | owner, admin | multipart `file` | 200 store with new image path | 413, 415 |
| `GET /v1/store/stats` | any member | none | Views, saves, compare adds, last 30 days (private to the store) | none |

**Verification (Store)**

| Method and URL | Role | Body | Returns | Errors |
| --- | --- | --- | --- | --- |
| `GET /v1/store/verification` | any member | none | Current level, `verified_until`, open application with each paper’s status and reject reason, list of papers still missing | none |
| `POST /v1/store/verification/applications` | owner | `{target_level: 2 or 3}` | 201 draft application | 409 `APPLICATION_OPEN`, 409 `LEVEL_ALREADY_HELD` |
| `POST /v1/store/verification/applications/{id}/documents` | owner | multipart `file`, `kind` | 201 document | 413, 415, 409 `APPLICATION_LOCKED` |
| `DELETE /v1/store/verification/applications/{id}/documents/{doc_id}` | owner | none | 204 | 409 `APPLICATION_LOCKED` |
| `POST /v1/store/verification/applications/{id}/submit` | owner | none | Application, status submitted | 422 `PAPERS_MISSING` (lists them), 409 |
| `POST /v1/store/verification/applications/{id}/withdraw` | owner | none | Application, status withdrawn | 409 |

**Staff**

| Method and URL | Body | Returns | Errors |
| --- | --- | --- | --- |
| `GET /v1/staff/verification/queue` | `status`, `cursor` | Applications, oldest first, with the store and the age in days | 403 |
| `GET /v1/staff/verification/applications/{id}` | none | Application, papers, company data (numbers decrypted for this call and audit logged) | 403, 404 |
| `GET /v1/staff/verification/documents/{id}/link` | none | 60 second signed link, audit logged | 403, 404 |
| `POST /v1/staff/verification/documents/{id}/decision` | `{decision: accept or reject, reason_code?, note?}` | Paper | 403, 422 |
| `POST /v1/staff/verification/applications/{id}/decision` | `{decision: approve, needs_changes, reject, note}` | Application and new level | 409 `PAPERS_PENDING`, 409 `SECOND_REVIEWER_REQUIRED`, 403 |
| `POST /v1/staff/stores/{id}/suspend` and `/restore` | `{reason}` | Store | 403, 404 |
| `POST /v1/staff/products/{id}/takedown` and `/restore` | `{reason}` | Product | 403, 404 |
| `GET /v1/staff/reports` and `POST /v1/staff/reports/{id}/resolve` | `{action, note}` | Report list and result | 403, 404 |

Staff routes live on a separate router, require the staff flag checked from the database on every call (not from the token), and are rejected when called from the public hostname. Staff use them through a protected internal address until a staff screen exists.

**Example: product detail response (shortened)**

```json
{
  "id": "0b0c...",
  "slug": "basmati-rice-1121-steam",
  "title": "Basmati Rice 1121 Steam",
  "category": {"slug": "basmati-rice", "name": "Basmati rice"},
  "price": {"currency": "USD", "min": "1060.00", "max": "1180.00", "unit": "MT", "negotiable": true},
  "tiers": [{"min_qty": 25, "max_qty": 99, "unit_price": "1180.00"}],
  "tiers_locked": true,
  "trade": {"moq": {"qty": 25, "unit": "MT"}, "incoterms": ["FOB"], "port": "Karachi", "hs_code": "1006.30", "lead_time_days": [12, 18]},
  "documents": [{"id": "...", "kind": "halal_certificate", "valid_to": "2027-03-31", "access": "verified_importers", "locked": true}],
  "rating": {"avg": 4.8, "count": 23},
  "store": {"slug": "al-noor-foods", "name": "Al Noor Foods", "level": 2}
}
```

For a guest, `tiers` holds one entry and `tiers_locked` is true; this is what the sign-in gate on the product page reads.

**New error codes**

| Code | HTTP | Meaning |
| --- | --- | --- |
| `DOCUMENT_RESTRICTED` | 403 | Document is for verified importers and the caller is not one |
| `FILE_TYPE_NOT_ALLOWED` | 415 | Content check failed (section 7) |
| `FILE_TOO_LARGE` | 413 | Over the limit for that kind of file |
| `SLUG_TAKEN` | 409 | Store or product slug already used |
| `STORE_NOT_READY` | 409 | Missing required fields to publish a store (the list is in `field_errors`) |
| `STORE_NOT_PUBLISHED` | 409 | Product publish needs a published store |
| `PRODUCT_NOT_READY` | 409 | Missing title, category, MOQ, price or an image |
| `TIERS_INVALID` | 422 | Overlapping ranges, rising prices or more than 6 tiers |
| `PRODUCT_LIMIT_REACHED`, `IMAGE_LIMIT_REACHED`, `SAVE_LIMIT_REACHED` | 409 | A cap in section 10 was reached |
| `COMPARE_LIMIT` | 422 | More than 4 items |
| `ALREADY_REPORTED` | 409 | One open report per user and target |
| `APPLICATION_OPEN`, `APPLICATION_LOCKED`, `LEVEL_ALREADY_HELD` | 409 | Wrong application state |
| `PAPERS_MISSING`, `PAPERS_PENDING` | 422, 409 | Required papers not uploaded, or not all decided |
| `SECOND_REVIEWER_REQUIRED` | 409 | Level 3 and high risk approvals need a different reviewer |

## 7. Files, images and documents

Every upload goes through the API; the browser never talks to Supabase Storage. The API checks the file, stores it under a random name, and records it in Postgres. Nothing a user uploads is ever served under the name or type they gave it.

**Three buckets, three rules**

| Bucket | Holds | Who can read | How it is served |
| --- | --- | --- | --- |
| `public-media` | Product images, store logo and cover | Everyone | Public URL of a random path, cached by the browser for 1 year (path changes when the file changes) |
| `private-docs` | Product documents, store certificates | Per document `access`: public (signed-in), verified importers, store members | Only through `GET .../link`, a 60 second signed URL created after the access check |
| `kyc-docs` | Verification papers | The owning store’s members and staff | Staff: 60 second signed link. Owner: the same, only while the application is a draft. Files are encrypted before upload (below) |

Buckets are private by default except `public-media`. The service key that can touch Storage lives only on the FastAPI server.

**Upload limits and allowed types**

| Kind | Allowed (checked by content, not by name) | Max size | Per item cap |
| --- | --- | --- | --- |
| Product image | JPEG, PNG, WebP | 8 MB, 6000 px on the long side | 8 per product |
| Store logo | JPEG, PNG, WebP | 2 MB | 1 |
| Store cover | JPEG, PNG, WebP | 5 MB | 1 |
| Product document, certificate | PDF, JPEG, PNG | 10 MB | 12 per product, 20 certificates per store |
| Verification paper | PDF, JPEG, PNG | 10 MB | 3 files per paper kind, 25 per application |

**Steps for every upload (in this order, stop at the first failure)**

1. Check the caller’s role and the item cap before reading the body.
2. Read the body in chunks with a hard size limit (reject with 413 as soon as the limit is passed, not after the whole file is in memory).
3. Detect the real type from the first bytes with `filetype` (magic numbers). The `Content-Type` header and the file name are ignored. A mismatch with the allowed list returns 415 `FILE_TYPE_NOT_ALLOWED`.
4. Images: open with Pillow, check dimensions, strip all metadata (EXIF, GPS), correct rotation, then re-encode to WebP. Sizes made: 1200 px, 600 px and 240 px on the long side. The original file is discarded. A file Pillow cannot decode is rejected.
5. PDFs: check the header and the end marker, reject files with embedded JavaScript, launch actions or encryption (`pikepdf` opens the file and inspects it, nothing is rendered or executed). Page count at most 30.
6. Compute the SHA-256 of the stored bytes. A duplicate paper in the same application is rejected as a repeat.
7. Store under `{bucket}/{company_id}/{uuid4}.{ext}`. The uuid is random, so paths cannot be guessed, and the original file name is saved only as display text (cleaned, 120 characters).
8. Insert the database row. If the insert fails, the stored file is deleted. A cleanup job also removes any stored file without a row after 24 hours.

There is no malware scanning engine on the free setup. The controls above (type by content, re-encoded images, PDFs inspected and never opened in the server, files served only as downloads with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`) remove the usual risks. A scan step (ClamAV on a small Railway service) is the first thing to add when volume grows, and the upload code has one function, `scan(bytes)`, where it plugs in.

**Encryption of verification papers.** Before upload, the API encrypts each file with AES-256-GCM using a per-file data key. The data key is encrypted with the active key from `FIELD_ENC_KEYS` (the same keyring as Module 1) and saved in the row with the key version. A copy of the bucket on its own is therefore unreadable. Staff downloads are decrypted in the API and streamed, never stored decrypted. Files up to 10 MB fit in memory, so no temporary files are written to disk.

**Signed links**

- Created by the API with the Storage signing call, lifetime 60 seconds for every document and paper view.
- The link is returned in the JSON body, never in a redirect, and never logged. The request that creates it is logged with the user, document id and result.
- The website opens it in a new tab. A link used after it expires returns the Storage error; the page asks for a new one.

**Deleting.** Deleting a row deletes its file in the same request. Verification papers of a rejected or withdrawn application are deleted 180 days after the decision; accepted papers are kept while the store exists and for 12 months after the store is closed, then deleted. Both periods are settings, not code.

## 8. Libraries and how to use them

Module 1 libraries stay (FastAPI, Pydantic v2, SQLAlchemy 2 async with asyncpg, Alembic, httpx, PyJWT, structlog, pytest, ruff, mypy, uv). Module 2 adds the following. Each is free, widely used and maintained.

| Library | Used for | How it is used here |
| --- | --- | --- |
| `Pillow` | Image checks and re-encoding | `Image.open`, `ImageOps.exif_transpose`, drop metadata by saving a fresh image, `thumbnail((1200, 1200))`, save as WebP quality 82. Set `Image.MAX_IMAGE_PIXELS = 36_000_000` to stop decompression bombs |
| `filetype` | Detect the real file type from magic bytes | `filetype.guess(first_8kb)` before anything else touches the file |
| `pikepdf` | Inspect PDFs safely | Open, count pages, look for `/JavaScript`, `/Launch`, `/OpenAction` and encryption. Never render |
| `python-multipart` | Read multipart uploads (already needed for Module 1 avatars) | Used through FastAPI `UploadFile`, with a chunked reader that enforces the size cap |
| `cryptography` | Encrypt verification papers | `AESGCM` with a fresh 12 byte nonce per file, key id and nonce stored with the row |
| `nh3` | Clean text that may hold HTML | `nh3.clean(text, tags=set())` strips every tag from descriptions, FAQ answers, reviews, about text |
| `python-slugify` | Store and product slugs | `slugify(title, max_length=80)`, then a numeric suffix if taken |
| `pycountry` | Country and port codes | Check `origin` and `export_markets` against ISO 3166 codes |
| `orjson` | Faster JSON for big lists | FastAPI `ORJSONResponse` as default response class |
| `cachetools` | Small in-process cache (TTL) | Category tree, `verification/levels`, home totals (60 seconds to 10 minutes). One Railway instance at first, so no shared cache is needed |
| `fastapi-pagination` is not used |  | Keyset paging is written by hand (about 40 lines) because the cursor must be signed |
| `itsdangerous` | Signed cursor tokens | `URLSafeTimedSerializer(secret).dumps({sort_key, id})` and `loads(..., max_age=1800)` |
| `APScheduler` is not used |  | Scheduled work runs as Railway cron services calling `python -m app.jobs.<name>` so a crashed web process never skips a job |
| `Faker` (dev only) | Seed data | `scripts/seed_marketplace.py` makes 20 categories, 50 stores, 400 products for local and staging |
| `locust` or `k6` (dev only) | Load test | A 5 minute test of `GET /v1/products` with 50 users before launch |

No library in this table runs untrusted code or talks to a third party. Pin every version in `uv.lock` and let `pip-audit` run in CI, as in Module 1.

**Postgres features used (no library needed)**

- `pg_trgm` and `unaccent` extensions, GIN indexes for search.
- A trigger that rebuilds `search_vector` when title, summary, specs or category change: `setweight(to_tsvector('simple', unaccent(title)), 'A') || ...`. The `simple` configuration is used because trade terms are in many languages and stemming would hurt matches like product codes and HS numbers.
- Partial indexes such as `WHERE status = 'published'` so the public query touches only public rows.
- A materialised view `mv_category_counts` refreshed concurrently by the 10 minute cron job.
- `percentile_cont(0.1)` and `(0.9)` for the category market summary.
- Row level security on every table, as in Module 1. The public view `v_public_products` is `security_invoker` so it cannot be used to read around the rules.

**Pattern: one query builder, no string building**

```python
from sqlalchemy import select, func, and_


def build_product_query(f: ProductFilters, viewer: Viewer):
    p = PublicProduct  # maps to app.v_public_products
    q = select(p)
    conds = []
    if f.category_ids:
        conds.append(p.category_id.in_(f.category_ids))
    if f.verified:
        conds.append(p.store_level >= 2)
    if f.incoterms:
        conds.append(p.incoterms.overlap(f.incoterms))
    if f.q:
        tsq = func.websearch_to_tsquery("simple", func.unaccent(f.q))
        conds.append(p.search_vector.op("@@")(tsq))
    q = q.where(and_(*conds))
    return apply_sort_and_cursor(q, f.sort, f.cursor)
```

Every value reaches the database as a bound parameter. The filter model (`ProductFilters`) is a Pydantic class with limits, so a bad value is a 422 before any query is made.

**Pattern: guest and signed-in answers from one function**

```python
def product_detail(row, viewer: Viewer) -> ProductOut:
    out = ProductOut.model_validate(row)
    if not viewer.is_authenticated:
        out.tiers = out.tiers[:1]
        out.tiers_locked = True
    for d in out.documents:
        d.locked = not viewer.can_open(d.access)
    return out
```

The rule lives in one place and is covered by a test, so no route can forget it.

## 9. Security and data protection

Module 1 protects accounts. Module 2 makes data public on purpose, so the risk moves: what a stranger can collect, what a seller can fake, and what a document leak would cost. Each risk below has a control and a test.

**Threats and controls**

| Threat | Control |
| --- | --- |
| Someone copies the whole catalog or the list of stores and contacts | Per-IP and per-user rate limits (below), page depth limits, signed cursors, list cards carry only public fields, no contact details or emails anywhere in public responses, no sequential ids (UUIDs and slugs), no “export” endpoint |
| Reading another store’s drafts, documents or papers | Company comes from the membership, never from the request. Every store route filters by that company id. Another company’s id returns 404. Row level security repeats the rule in the database |
| Seller changes someone else’s product by guessing an id | Update queries include `WHERE id = :id AND company_id = :company`. Zero rows changed returns 404 |
| Fake or paid reviews | Reviews exist only for a completed, paid deal (`deal_record_id` unique). There is no write route in Module 2. Sellers cannot edit, hide or delete a review; only staff can hide one, with a reason, and the action is audited |
| Fake badges or inflated numbers | Level, `verified_until` and all stats are written only by staff routes or jobs. No store route has a field for them, and the database role used by store routes cannot update those columns |
| A seller uploads a malicious file | Section 7: type by content, images re-encoded, PDFs inspected, random names, download-only serving |
| Stored script in text (cross-site scripting) | All text is stored with tags stripped (`nh3`). The website shows text through Svelte escaping, never `{@html}` for user text. Security headers from Module 1 still apply, including a strict Content Security Policy |
| Leak of certificates or papers | Private buckets, 60 second signed links, access check before each link, papers encrypted before upload, every link creation audit logged |
| Staff misuse | Staff flag read from the database on each call, a separate router, second reviewer for Level 3, every staff action in the audit log with the reason, no bulk download of papers |
| Impersonating a real company to get a badge | Papers must match the company name and registration number; the bank letter must carry the same name; the reviewer checks and records it. The registration number is unique across stores (a second store with the same number is blocked and flagged) |
| Price or MOQ manipulation to win rank | Rank uses only level, text relevance and recency. There is no paid placement. Price edits are written to `product_history` (price, MOQ, time) and shown to staff if a price changes more than 5 times in a day |
| Spam products | New stores can publish at most 20 products in their first 7 days; titles are checked for duplicates inside the store; reports feed a staff queue |
| Injection in search | Bound parameters only; `websearch_to_tsquery` accepts any text without error; filter lists are checked against fixed enums |
| Enumeration of private statuses | A draft, hidden or removed item returns the same 404 as an item that never existed |

**Rate limits (Postgres `rate_limits` table from Module 1)**

| Action | Guest (per IP) | Signed in (per user) |
| --- | --- | --- |
| `GET /v1/products`, `/v1/stores` | 60 per minute, 5 pages per query, 300 items per hour | 120 per minute, 50 pages per query |
| Product and store detail | 60 per minute | 240 per minute |
| Document link | not allowed | 30 per hour |
| `POST /v1/reports` | not allowed | 10 per day |
| Uploads | not allowed | 60 per hour per store |
| View counters | 120 per hour | 240 per hour |

A client that crosses a limit gets 429 `AUTH_RATE_LIMITED` with `Retry-After`. Repeated 429s from one IP in an hour add a 15 minute block. Known search engine bots are allowed on the public pages through the SvelteKit server; the API itself is private on the Railway network, so only the website and staff address can call it.

**What guests must not learn.** Not returned to guests: price tiers after the first, document files, the store’s registration number, bank details, email, phone, street address, exact buyer countries per deal. A test calls every public route without a token and compares the response against a list of allowed field names; a new field must be added to the list on purpose.

**Personal data in Module 2.** Public data is business data. Personal data appears only in reviews (a name shown as initial and surname) and in verification papers. Reviewer names can be hidden by the reviewer. Papers are deleted on the schedule in section 7. A store owner can request deletion; the request is handled by staff, and public records of completed deals are kept without buyer identity.

**Audit events added in Module 2:** `store.created`, `store.published`, `product.published`, `product.removed`, `document.link_created`, `verification.submitted`, `verification.paper_opened`, `verification.paper_decided`, `verification.level_changed`, `store.suspended`, `product.takedown`, `review.hidden`, `report.resolved`.

**Known risks that remain**

- A determined scraper using many IP addresses can still collect public listings slowly. The limits make this slow and expensive, not impossible. If it matters later, add a challenge on repeated deep paging.
- Verification checks documents; it cannot detect a forged paper that looks perfect. The badge text says so, and the Level 3 audit exists for this.
- Without a malware scanner, a harmful file that passes every check would still be served as a download only. Scanning is the first upgrade.

## 10. Limits, roles and boundaries

**Input limits**

| Field | Limit |
| --- | --- |
| Store display name | 2 to 80 characters, unique slug up to 60 |
| Store about text | 3,000 characters |
| Product title | 5 to 140 characters |
| Product summary and description | 300 and 5,000 characters |
| Product spec rows | 30 rows, label 60 and value 200 characters |
| Price tiers | 6 per product, quantities up to 10 digits, prices up to 12 digits and 2 decimals |
| FAQ entries | 12 per product, question 200 and answer 800 characters |
| Products per store | 200 (50 in the first 30 days) |
| Search text | 2 to 80 characters, 8 words |
| Saved stores, saved products | 200 and 500 per user |
| Compare set | 4 items |
| Report note | 500 characters |
| Verification note (staff) | 1,000 characters |
| Request body, JSON | 256 KB. Uploads follow section 7 |

The website enforces the same limits with Zod so users see the message before sending, but the backend limits are the real ones.

**Who can do what**

| Action | Guest | Viewer | Sales | Admin | Owner | Staff |
| --- | --- | --- | --- | --- | --- | --- |
| Browse catalog, stores, passport | yes | yes | yes | yes | yes | yes |
| See all price tiers, save, compare | no | yes | yes | yes | yes | yes |
| Open restricted documents | no | if company is Level 1+ | same | same | same | yes |
| See own store drafts and stats | no | yes | yes | yes | yes | yes |
| Create and edit products, upload images and documents | no | no | yes | yes | yes | no |
| Publish products | no | no | yes | yes | yes | no |
| Delete products | no | no | no | yes | yes | takedown only |
| Edit store profile, publish store | no | no | no | yes | yes | suspend only |
| Upload certificates | no | no | no | yes | yes | no |
| Start, submit and withdraw verification | no | no | no | no | yes | no |
| Decide verification, resolve reports | no | no | no | no | no | yes |

A user who belongs to an importer-only company (`kind = importer`) has no store routes at all; those calls return 403. A company of kind `both` has the buyer and the seller views under one account.

**Hard boundaries**

- A store cannot change its own level, dates, stats, ratings or review content, by any route.
- A store cannot see who viewed or saved its products, only counts.
- A product cannot be public unless its store is published and the company is at Level 1 or higher and not suspended.
- A published product must have a title, category, MOQ with unit, a price (or a flagged “price on request”), at least one image and an Incoterm.
- Prices are indicative. No Module 2 route creates a binding offer, order or payment.
- Documents marked “verified importers” are never reachable without a signed link created for that caller.
- Public responses never contain internal ids of staff, reviewers, or reporters.
- The staff API is not reachable from the public address.
- Removing a store hides all its products at once through the public view; it does not delete data until the retention period ends.

**Staff screens.** The design has no staff screens, so Module 2 ships staff as API plus a small internal page set (queue, paper viewer, decision form, report list) that is not part of the public website and sits behind staff login on a separate address. It is a one-week job in SvelteKit using the same components, and it is the only way the Verification page can ever produce a badge. It is listed in the build order so it is not forgotten.

**Product history table.** One extra table, `product_history` (product\_id, changed\_by, field, old\_value, new\_value, created\_at, append only), records price, MOQ and status changes. Staff read it; stores see nothing of it.

## 11. Build order, tests and definition of done

**Build order (each step ships and is tested before the next)**

| Step | Work | Done when |
| --- | --- | --- |
| 1 | Migrations for all tables, extensions, indexes, RLS policies, `v_public_products`, search trigger, seed script | Fresh database builds from zero; seed makes 400 products; RLS tests pass |
| 2 | Categories and certification types (read), `media` module (upload checks, Pillow, signed links) | Upload tests pass with good and hostile files |
| 3 | Store: create, edit, publish, cover and logo | A seller can build a store page; publish rules enforced |
| 4 | Products: create, edit, tiers, specs, images, documents, publish | A seller can list a product; invalid tiers and missing fields are refused |
| 5 | Public read: `categories`, `home`, `products` list and detail, `stores`, store products, with guest and signed-in views | Guest sees only allowed fields (field-list test); response under 150 ms at p95 on seed data |
| 6 | Search: text, typo pass, all filters, sorting, keyset paging, facets, market summary | Filter combination tests pass; EXPLAIN shows index use on the main queries |
| 7 | Saved items, compare, reports, view counters | Limits and duplicate rules tested |
| 8 | Verification: applications, papers, encryption, staff decisions, events, expiry job | Full flow works end to end including a lapse and a re-apply |
| 9 | Staff internal pages (queue, paper viewer, decision, reports) | Staff can approve a test store and the badge appears on the public pages |
| 10 | Passport and store stats read side, nightly stats job, rating summaries | Empty state returned correctly with no deals; filled state correct with seeded deals |
| 11 | Security pass, load test, backup restore test, release | Checklist below is all green |

**Test plan**

| Kind | What is covered |
| --- | --- |
| Unit | Filter model limits, tier rules, slug maker, cursor sign and expiry, guest versus signed-in shaping, file type detection, level calculation |
| Database | RLS: a store cannot read or write another store’s rows through any role; the app role cannot update level, stats or review columns; `v_public_products` hides drafts, hidden and suspended stores |
| API | Every route: success, validation error, 401, 403, 404, 409 and 429. Public routes called without a token against the allowed-field list |
| Upload | Wrong type with right extension, oversize body, image bomb, EXIF stripped, PDF with JavaScript, duplicate paper, interrupted upload leaves no file |
| Security | Cross-company id guessing on every store route, document link for a restricted file as guest and as unverified user, staff route from the public address, SQL and HTML payloads in every text field and in `q` |
| Search | Typo query finds the product, HS code and product code searches work, a category includes its children, price filter uses converted values, counts match the result total |
| Jobs | Expiry job twice in a row, stats job with and without deals, cleanup removes orphan files |
| Load | 50 users on search and detail for 5 minutes; no error, p95 under 300 ms |
| Contract | OpenAPI file is generated and the frontend client is built from it, so a changed field fails the website build |

**Definition of done for Module 2**

- [ ] All routes in section 6 exist, are in the OpenAPI file and have tests for every error listed.
- [ ] A guest cannot get any field outside the allowed list, any document file, or any contact detail.
- [ ] Another company’s data returns 404 on every store and verification route.
- [ ] Every upload path passes the hostile file tests, and no file is served inline.
- [ ] Verification papers are encrypted in storage, and every paper view is in the audit log.
- [ ] Level, stats and reviews cannot be changed by any store route (tested at database level).
- [ ] The expiry and stats jobs run on Railway cron and are safe to run twice.
- [ ] Search answers in under 300 ms at p95 with 10,000 seeded products.
- [ ] `ruff`, `mypy`, `pip-audit`, `bandit` and `gitleaks` pass in CI.
- [ ] A backup restore was tested on a copy of the database.

**What Module 3 will plug into.** The RFQ and chat modules read `products` and store profiles through the same models, write to `store_stats` inputs, and the orders module writes `deal_records` and `reviews`. Nothing in Module 2 needs to change for that; the passport and the reviews tab start filling on their own.
