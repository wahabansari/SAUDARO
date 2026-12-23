# SAUDARO Frontend Architecture: Module 5 (Invoicing and Seller Growth)

Dec 23, 2026 · @Muhammad Wahab Ansari

Design: [SAUDARO Website Pages](https://claude.ai/artifact/NuAXsVciZQnz2uZfdn18SS) · Module 5 backend: [Invoicing and Seller Growth](https://claude.ai/artifact/V1GjRnuU5YMu2dUkR5TWmw) · Earlier frontend docs: [Module 2](https://claude.ai/artifact/Bc2vSxLivq9foYfiNmYJQJ), [Module 3](https://claude.ai/artifact/JFffsy8UZkaz1KRkfzvNwh), [Module 4](https://claude.ai/artifact/1vgQ1XogQdE3Hz6Mx8r5KN)

## 1. Scope and how to read this doc

This doc tells a junior developer how to build the seller tools of SAUDARO in the browser: invoices, plans and pricing, bulk product upload, store sharing and the buyer referral programme. It follows the design artifact page by page and the Module 5 backend doc route by route. Where the design breaks a rule, the rule wins and the change is listed in section 3.

**How to use it**

1. Read sections 1 to 4 once. They are the rules for the whole module.
2. Build in the order of section 13. Each step has its own pull request.
3. Before each page, read its part in section 8, the forms in section 7 and the error rows in section 9.
4. Before each pull request, tick the checklist in section 13.

**Words used in this doc**

| Word | Meaning |
| --- | --- |
| Issuer | The seller company that makes an invoice |
| Client | The buyer company that receives it |
| Draft | An invoice not yet sent; the only editable state |
| Number | `PI-`, `INV-` or `CN-` plus year and four digits; given by the server at send |
| Entitlement | What the company’s plan allows (limits and features) |
| Job | A bulk upload that the server is checking or publishing |
| BFF | The SvelteKit server routes that call the API with httpOnly cookies (Module 1) |
| IK | The `Idempotency-Key` header |

**Routes of this module**

| Route | Who sees it | Design board |
| --- | --- | --- |
| `/invoices` | Sellers (tab Issued) and buyers (tab Received) | Invoices |
| `/invoices/new` | Seller owner, admin, sales | InvoiceBuilder |
| `/invoices/[id]` | Issuer and client members | InvoiceView |
| `/verify/[token]` | Anyone, no sign in | Missing board |
| `/pricing` and `/sell` | Anyone | Pricing, ForExporters |
| `/account/plan` | Seller members | Missing board |
| `/seller/share` | Seller members | ShareStore, OvShareStore |
| `/seller/bulk-upload` | Seller members | BulkUpload |
| `/seller/invite` | Seller owner and admin | Referral |

**Boards missing in the design (build them in the same style as the design system; the design owner will confirm)**

| Missing board | What it needs |
| --- | --- |
| Received invoices and client view of InvoiceView | Accept proforma button, download, no seller buttons |
| Public verification page | Number, issuer name, verified badge, total, date, status, and a clear “Void” or “Not found” state |
| Plan and usage page | Current plan, usage bars (invoices, quotes, listings, seats), reset date, request button, request status |
| Plan limit dialog | “Your plan allows 3 invoices a month” with a request button |
| Overlays | Void invoice, credit note, mark paid, accept proforma, plan request, history claim, resend invoice |
| Bulk upload states | Uploading, checking (progress), failed file, publishing, done with report |
| Verification page link on the invoice | A small “Verify” link under the QR |

**Out of scope.** Online payment of plans, WhatsApp sending, tax calculation, accounting export formats, and staff screens (staff use API calls).

**Golden rules (never break these)**

1. The server decides. Totals, words, numbers, limits and allowed actions come from the API; the browser never adds amounts or counts usage.
2. A sent invoice is read only. Show no edit control for it, ever.
3. No bank values in the browser for this module: the invoice shows the masked IBAN as the server sends it.
4. Every send, publish, accept, void and request button sends an `Idempotency-Key` and is disabled while the call runs.
5. Never fetch or show a link that a user typed (no preview of picture links, no iframes).
6. All user text is shown as plain text; never use `{@html}`.
7. Every page has loading, empty, error and normal states, and works from 360 px wide.

## 2. Stack: what is reused and what is new

No new framework. Everything from Modules 1 to 4 is reused; Module 5 adds almost no packages.

**Reused (do not install again, do not re-implement)**

| Area | What | Where |
| --- | --- | --- |
| Framework | SvelteKit 2, Svelte 5 runes, TypeScript strict, adapter-node | Module 1 |
| Components | Bits UI wrapped in `lib/ui` (Dialog, bottom sheet, Tabs, Select, Combobox, Tooltip, Toast, Switch, RadioGroup, Popover) | Module 1 |
| Icons, font, tokens | `phosphor-svelte` duotone, Inter, CSS tokens (`--brand`, `--ease-out`, `--t-fast`, `--t-base`, `--t-open`, `--t-close`) | Module 1 |
| Data | `@tanstack/svelte-query`, `openapi-typescript`, `openapi-fetch` | Module 1 |
| Forms | `sveltekit-superforms`, Zod, `libphonenumber-js` | Module 1 |
| Files | `FileUpload` component with `file_token` flow, `useIdempotencyKey`, `formatMoney`, `serverTime`, `ReauthDialog` | Modules 2 and 4 |
| Live updates | `LiveConnection` and `lib/live/handlers.ts` | Module 3 |
| Tests | Vitest, Testing Library, MSW, Playwright, axe | Module 1 |

**New in this module**

| Item | Use | Rule |
| --- | --- | --- |
| `InvoicePaper` component | The live preview of an invoice in three templates | Pure HTML and CSS from the API data; no layout library. The server PDF is the final truth |
| `QuotaMeter` component | Usage bars on the plan page and limit banners | CSS only (a `progress` element) |
| `CopyField` component | Copy a link or snippet | `navigator.clipboard.writeText` with a fallback message |
| `useEntitlements()` | Reads `['me','plan']` and answers `can('branding.logo')` and `remaining('invoices')` | Only for showing and hiding; the server still checks |
| `ImportTable` component | Rows of a bulk upload with inline fixing | Server paging of 50 rows; no client side spreadsheet parsing |
| Optional `@tanstack/svelte-virtual` | Not needed (50 rows per page) | Do not add |
| QR | No browser library | The server draws the QR (`qr.svg`, `qr.png`); show it with `<img>` |
| PDF viewer | No library | The PDF opens in a new browser tab from a short signed link; no `iframe` or `embed` |
| Spreadsheet reading | None in the browser | The file goes to the server |
| Colour picker | None | Eight preset swatches from the API |

**Rules for this module’s code**

1. Use the generated API client only; no hand written URLs.
2. Use `Intl.NumberFormat` with the currency for money text (JPY has 0 decimals) and keep amounts as strings.
3. Dates from the API are shown with `Intl.DateTimeFormat`; due and valid dates are plain calendar dates and are never shifted by a time zone.
4. Store nothing about invoices, bank values, imports or invitations in `localStorage`, `sessionStorage` or IndexedDB. The only allowed local data: the invoice builder draft id in the URL and the “seen the plan tip” flag.

## 3. Design fidelity and required design changes

Build each screen to look the same as the design: same spacing, type sizes, colours, radius and icons from the Module 1 design system. Use the tokens; never copy colours or sizes from the design file by hand.

**Design element to component**

| Design element | Component | Notes |
| --- | --- | --- |
| Invoices page header with “Create invoice” | `PageHeader` with a primary button | Button is hidden for viewer and shows a lock tooltip when the plan limit is reached |
| Five stat tiles (Drafts, Sent, Viewed, Overdue, Paid this month) | `StatTile` x5 | Numbers from `/v1/invoices/summary`; each tile filters the table when clicked |
| Status tabs (All, Drafts, Sent, Paid, Overdue) | `Tabs` | Tab and filter live in the URL |
| Invoice table | `InvoiceTable` | Cards on phones; row is a link to the invoice |
| Status chip | `StatusChip` | Text always visible; colours: Draft grey, Sent blue, Viewed blue, Accepted green, Paid green, Overdue amber, Expired grey, Void grey |
| Builder step bar (Choose order, Review details, Send) | `Stepper` | Three steps; the current step is announced |
| Cards 1 to 6 (details, client, items, charges, template, send) | `FormCard` | One card per section with a number badge, an error count and a collapse on phones |
| Item table with add item | `ItemsEditor` | Up to 50 rows; row actions on a menu on phones |
| Template picker (Classic, Modern, Minimal) | `TemplatePicker` | Locked options show a plan badge and open the plan limit dialog |
| Live preview paper | `InvoicePaper` | Sticky beside the form on desktop, a bottom tab “Preview” on phones |
| Send overlay | `SendInvoiceDialog` (OvSendInvoice) | Shows the number only after success |
| Invoice view with status timeline | `InvoiceTimeline` | From `/events`; newest at the bottom, as in the design |
| Pricing cards and comparison table | `PlanCard`, `PlanTable` | From `/v1/public/plans`; never typed in the code |
| ShareStore cards | `ShareLinkCard`, `SharePreviewCard`, `QuoteButtonCard`, `SignatureCard`, `QrCard`, `StatsRow` | All values from `/v1/stores/me/share` |
| BulkUpload steps (Download template, Upload file, Check and fix, Publish) | `Stepper` plus `ImportTable` | Step 3 shows rows as in the design |
| Referral cards | `InviteLinkCard`, `InviteForm`, `RewardLadder`, `InvitationList`, `HistoryCard` | Reward ladder bars are CSS |

**Where the design must change (the backend doc, section 1, has the full list; these are the ones that change what you build)**

| # | Design says | Build this instead | Reason |
| --- | --- | --- | --- |
| 1 | Full IBAN and SWIFT in the invoice paper | Beneficiary, bank name, SWIFT and “IBAN ending 0000. Full details are on the order page” | Bank safety |
| 2 | “Share link”, “WhatsApp link” | “Copy link (sign in needed)” and a prepared WhatsApp message that holds only the sign in link | Only the client company may open it |
| 3 | A number shown on a draft | “Number is assigned when you send” | No gaps in numbers |
| 4 | “Paid this month USD 128k” | The main currency and a “+2 more” popover | Currencies cannot be added |
| 5 | “Mark as paid” on every sent invoice | Hide it for order invoices and show “Paid status follows the order” | Module 4 rule |
| 6 | “WhatsApp alerts” on Pro | Remove | Not built |
| 7 | Picture links column in the bulk upload help | Remove, or write “Add photos later in the product editor” | Links are never fetched |
| 8 | “Publish 51 products” always | Show how many the plan allows; if fewer, “Publish 10 products” and an upgrade note | Listing limit |
| 9 | “Add verified deals to your passport” | “Earlier trade, checked by Saudaro” (shown separately) | Passport stays honest |
| 10 | “Choose plan” | “Request this plan” and one line on how payment works | No gateway |
| 11 | “3 times more RFQs” tip | Remove | No data |
| 12 | Template “Add signature and stamp” for all | Show a plan badge on stamp (Business) and signature (Pro) | Plan limits |
| 13 | Bulk upload row 4 “HS code missing” | “HS code suggested: 1006.30” with an Accept link; the row is valid | HS code is optional |
| 14 | Bulk upload has no category column | Add a required Category column to the table and the help text | Products need a category |
| 15 | A number on the Send overlay (“INV-2026-0042”) | “The number is given when you press send” | Same as 3 |

When you find another difference, do not decide alone: write it in the pull request under “Design differences” and ask the design owner.

## 4. Motion and component behaviour

Motion uses the Module 1 tokens: `--t-fast` 120 ms, `--t-base` 180 ms, `--t-open` 260 ms, `--t-close` 180 ms, `--ease-out`, `--ease-in`, `--ease-move`. Animate only `opacity` and `transform`. With `prefers-reduced-motion` keep opacity changes and remove movement. Nothing moves for more than 260 ms.

**Invoices and builder**

| Element | Behaviour |
| --- | --- |
| Stat tiles | Number changes with a 120 ms fade; clicking a tile sets the tab (150 ms underline slide) |
| Table rows | Skeleton rows while loading (same height as real rows); a row changed by a live event gets a 600 ms soft highlight and `animate:flip` 200 ms when it moves |
| Stepper | Active step ring grows 120 ms; the form card changes with a 180 ms fade and 8 px slide up; focus goes to the card heading |
| Form card errors | A card with errors shows a red count badge; opening the card with a problem uses a 180 ms height transition |
| Items editor | New row fades in 180 ms; removing a row collapses its height 180 ms; a focus ring stays on the next field |
| Totals box | Values change with a 120 ms fade; while the server calculates, the numbers dim (opacity 0.6) and a small spinner shows; no layout jump (fixed width, `tabular-nums`) |
| Template picker | Selecting a template cross fades the preview paper 180 ms; locked templates shake 120 ms once and open the plan dialog |
| Live preview | The paper updates after the totals answer, never on each key press; a thin “Updating” bar sits on its top edge |
| Send dialog | Opens 260 ms (scale 0.98 to 1 plus fade; bottom sheet slide on phones), closes 180 ms; while sending the buttons keep their width and show a spinner; on success a check icon draws 260 ms and the number appears |
| Status timeline | A new entry fades in 180 ms from the top of the new row |
| PDF actions | The Download button shows a spinner while the signed link is requested, then the tab opens |

**Pricing, plan and limits**

| Element | Behaviour |
| --- | --- |
| Plan cards | Hover lifts 2 px (120 ms) on pointer devices only; the current plan has a filled badge |
| Comparison table | The sticky header appears with a 120 ms fade after scrolling past the cards |
| Usage bars | Width animates 260 ms when data loads; turn amber at 80 percent and red at 100 percent (text also says “3 of 3 used”) |
| Limit dialog | Same dialog behaviour as the send dialog |

**Share store**

| Element | Behaviour |
| --- | --- |
| Copy buttons | Press shows “Copied” for 1.5 seconds with a 120 ms fade; a polite live region announces it |
| Preview card | Changing the title or text updates the preview after 250 ms of no typing |
| Button colour | Choosing a colour changes the preview button with a 120 ms colour fade |
| Stats | Numbers count in from the previous value in 260 ms only when they change (not on first load) |

**Bulk upload**

| Element | Behaviour |
| --- | --- |
| Drop zone | Border and background change in 120 ms when a file is over it; also works by click and keyboard |
| Upload and checking | A determinate bar for the upload, then an indeterminate bar with “Checking rows” while the job is `parsing` |
| Row result | Rows appear in groups of 50; an error row has a red left border and its message under the field |
| Fixing a row | The row shows a spinner in its Check cell; on success the cell fades to OK 180 ms and the counts update |
| Publish | A progress bar by batch (“Published 100 of 160”); the final screen fades in 260 ms with a report |

**Referral**

| Element | Behaviour |
| --- | --- |
| Reward ladder | Progress fills 260 ms when loaded and when a number changes; a reached milestone shows a check |
| Invitation list | New rows fade in; a status change animates the chip colour 180 ms |
| Invite form | Added email chips appear with a 120 ms scale in; invalid addresses shake once and show text |

**Rules for all components**

1. A button that starts a server call is disabled and shows a spinner at once, keeps its width, and re-enables only when the call ends.
2. Success is shown with a toast (4 seconds) and, where a page changes, with the new state on the page; failures stay on screen until closed.
3. Dialogs use the shared Bits UI dialog: focus trap, Escape closes (unless a call is running), focus returns to the opener.
4. Loading shows skeletons of the real layout, never a spinner that moves the page.
5. Never animate layout properties (`height` only inside the shared collapse helper); never animate on first paint.

## 5. Invoice builder flow

*Diagram: The browser edits; the server calculates, numbers and sends (invoice builder · order to sent)*

1\. Choose order Orders and quotes you can invoice\
Draft is created Server fills it from the order\
2\. Review details Seller edits; draft saved with version\
3\. Send dialog Recipients, message, reminder\
Invoice sent Number, PDF and order document\
Server calculate Browser does no maths\
Problem answer Dialog stays open\
after a 400 ms pause\
totals and words\
fails\
fix, send again\
Two tabs editing one draft get a version conflict message, never a silent overwrite.

The builder is the hardest screen of the module. The picture shows who does what: the seller edits, the server does every calculation and gives the number, and a failed send never loses the form.

**Step by step**

1. Page opens at `/invoices/new`. With `?order=<id>` (the link from the order page) it skips step 1. With `?draft=<id>` it loads that draft and starts at step 2.
2. Step 1 loads `GET /v1/invoices/eligible-orders` and shows radio cards (order number, client, product, total, “Has invoice” badge). The seller also picks Proforma or Commercial. Credit notes start only from an invoice page, never here.
3. “Continue” calls `POST /v1/invoices` (IK) and puts the new `draft` id in the URL with `replaceState`. If the order already has a draft, the API returns it and the page says “You already have a draft for this order. We opened it”.
4. Step 2 shows the six form cards beside the live preview. Every change updates the form state only.
5. After 400 ms without typing, the page sends the current items, currency, Incoterm, freight, insurance and discount to `POST /v1/invoices/calculate`. The answer fills the totals box, the words line, which charges are “Included” and the preview. Only the newest request counts: cancel the older one with an `AbortController`.
6. The draft is saved with `PATCH` (with `version`) when the user presses “Save draft”, moves to the next step, or stops typing for 5 seconds. The answer’s new `version` is kept. A `VERSION_CONFLICT` opens the conflict dialog (section 9).
7. “Send to client” is enabled when the form has no field errors. It first runs a save, then opens the send dialog.
8. The send dialog shows recipients (client members as checkboxes, with up to two extra emails), the message, the “Also email a PDF copy” switch and the reminder switch. The button “Send invoice” calls `POST .../send` (IK). The key is created when the dialog opens and reused for retries.
9. On success the dialog shows the real number and total, then “View invoice” goes to `/invoices/[id]`. The builder state is discarded.
10. On failure the dialog stays open with the message and the draft is untouched (section 9 has each code).

**State shape (one object, in the builder page)**

| Field | Type | Note |
| --- | --- | --- |
| `draftId` | string or null | Mirrors the URL |
| `version` | number | Last version from the server |
| `form` | object | Superforms data; strings for money |
| `calc` | object or null | Last answer of `calculate` |
| `calcState` | idle, running, error | For the dim state and the retry link |
| `dirty` | boolean | Unsaved changes; drives the leave warning |
| `saving` | boolean | Blocks a second save |

**Live preview rules**

1. `InvoicePaper` receives `form` and `calc`; it never computes. If `calc` is missing it shows the last good numbers dimmed.
2. The paper shows the bank block exactly as the server sends it in the draft (`bank_block` with masked IBAN) and the text “Number is assigned when you send” where the number goes.
3. “Preview PDF” calls `GET /v1/invoices/{id}/preview.pdf` after a save, turns the answer into a blob link and opens it in a new tab. This is the exact file layout; the paper is only a close copy.
4. Template and accent changes are local to the paper until saved.
5. On phones the preview is a second tab (“Form” and “Preview”) above the form, and the sticky bottom bar holds Save draft and Send.

## 6. Data layer

Calls go through the generated `openapi-fetch` client from files in `lib/api/invoices.ts`, `plans.ts`, `imports.ts`, `growth.ts` and `sharing.ts`. Components use query and mutation hooks only. Every key starts with the signed in company id; on sign out call `queryClient.clear()`.

**Query keys**

| Data | Key (after the company id) | Stale time | Notes |
| --- | --- | --- | --- |
| Issued invoices | `['invoices', 'issued', {status, type, q, from, to}]` | 30 s | `useInfiniteQuery`, keyset paging of 20 |
| Received invoices | `['invoices', 'received', {status, q}]` | 30 s | Same shape |
| Summary tiles | `['invoices', 'summary']` | 30 s | Counts and paid this month by currency |
| One invoice | `['invoice', id]` | 15 s | `gcTime` 5 minutes; includes `allowed_actions` and `side` |
| Invoice events | `['invoice', id, 'events']` | 15 s |  |
| Eligible orders | `['invoices', 'eligible']` | 0 | Refetched each time step 1 opens |
| Invoice settings | `['invoice-settings']` | 5 min | Branding defaults |
| Plans (public) | `['plans']` | 5 min | Also loaded on the server for `/pricing` |
| My plan and usage | `['me', 'plan']` | 30 s | Read by `useEntitlements()` everywhere |
| Share data | `['store', 'share']` | 60 s | Link, card, snippets, stats |
| Share stats | `['store', 'share', 'stats', days]` | 60 s |  |
| Import job | `['import', id]` | 0 | Polled while `parsing` or `publishing` |
| Import rows | `['import', id, 'rows', {status}]` | 0 | `useInfiniteQuery` of 50; `gcTime: 0` |
| Referral | `['referral']` | 30 s | Code, numbers, rewards, first invitations |
| Invitations | `['referral', 'invitations']` | 30 s | Infinite |
| History claims | `['history-claims']` | 60 s |  |

**Rules for queries**

1. Retry reads twice on network errors and `5xx`, never on `4xx`.
2. Refetch on window focus for the invoice, import and plan queries.
3. `['me','plan']` is loaded once in the app layout and kept fresh by the `plan.updated` event.
4. Server render only the public pages (`/pricing`, `/sell`, `/verify/[token]`); all other pages fetch in the browser through the BFF.
5. Never copy server data into your own stores; derive with `$derived`.

**Mutations (none is optimistic for money, status or numbers)**

| Action | Call | After success |
| --- | --- | --- |
| Create draft | `POST /v1/invoices` (**IK**) | Set `['invoice', id]`; go to the builder step 2 |
| Save draft | `PATCH /v1/invoices/{id}` | Set `['invoice', id]` with the answer; keep `version` |
| Calculate | `POST /v1/invoices/calculate` | Return the answer to the builder only (no cache) |
| Send, resend | `POST .../send`, `.../resend` (**IK**) | Set the invoice; invalidate lists, summary, `['me','plan']` |
| Accept proforma | `POST .../accept` | Invalidate the invoice and lists |
| Mark paid, void | `POST .../mark-paid` (**IK**), `.../void` | Invalidate the invoice, lists, summary |
| Credit note | `POST .../credit-note` (**IK**) | Go to the new draft in the builder |
| Duplicate, delete draft | `POST .../duplicate`, `DELETE` | Invalidate lists, summary |
| PDF link | `POST .../pdf-link` | Open the URL at once; do not cache it |
| Save settings, brand asset | `PUT /v1/invoice-settings`, `PUT /v1/brand-assets/{kind}` | Invalidate settings |
| Plan request | `POST /v1/plan-requests` (**IK**) | Invalidate `['me','plan']` |
| Save share texts | `PUT /v1/stores/me/share` | Set `['store','share']` |
| Start import | `POST /v1/product-imports` (**IK**) | Set `['import', id]` and begin polling |
| Fix, skip a row | `PATCH .../rows/{n}`, `POST .../skip` | Replace the row in the cache; refetch the job for counts |
| Publish import | `POST .../publish` (**IK**) | Invalidate the job and rows; invalidate products and `['me','plan']` |
| Invite by email | `POST /v1/referral/invitations` (**IK**) | Invalidate referral and invitations |
| Resend, cancel invitation | `POST .../resend`, `DELETE` | Invalidate invitations |
| History claim and files | `POST /v1/history-claims` (**IK**), `.../files` | Invalidate claims |

**Polling and live events.** The import job is polled with `refetchInterval` of 2 seconds only while the status is `parsing` or `publishing` and the tab is visible; it stops by itself afterwards. Handlers in `lib/live/handlers.ts` are added for the new events (they carry ids only):

| Event | Do |
| --- | --- |
| `invoice.updated` | Invalidate `['invoice', id]`, `['invoices']` and the summary; if that invoice is open in the builder or send dialog, show a toast and refresh |
| `import.updated` | Invalidate `['import', id]` and its rows |
| `plan.updated` | Invalidate `['me','plan']` and `['plans']` |
| `referral.updated` | Invalidate `['referral']` and invitations |

Handlers batch invalidations in one animation frame and are safe to run twice.

**Idempotency keys.** Use `useIdempotencyKey()` from Module 4: it creates a key when a dialog or form opens, keeps it for every retry of the same action, and makes a new one after a success or when the content changes after a `4xx`.

**Money.** Amounts stay strings. `formatMoney(amount, currency)` is the only place that makes money text. The browser never adds, multiplies or compares amounts.

**Errors.** One helper turns the API envelope into a field error, a page banner or a toast (the table in section 9 says which). For `5xx` add a “Copy error code” link with the `request_id`.

## 7. Forms and validation

Every form uses `sveltekit-superforms` with a Zod schema in `lib/schemas/`. The limits are the same as the backend doc, section 10. The server is the final judge; its `field_errors` show under the matching field and the first one gets focus.

**Rules for all forms**

1. Validate a field on blur and the whole form on submit; show an error only after the field was touched or a submit was tried.
2. Trim text, show a counter for long text (“412 / 1200”), and never block typing at the limit by silent cut; show the counter in red instead.
3. Do not disable the submit button because the form is invalid; disable it only while sending. A press shows the errors and scrolls to the first.
4. Amount and quantity inputs use `inputmode="decimal"`, accept a comma or a point, send a string, and allow only the decimals the API allows (quantity and unit price 4, other amounts the currency decimals, JPY 0).
5. Warn before leaving a form with unsaved changes (builder and settings). Never back up a form to local storage.
6. Every submit that changes data sends an `Idempotency-Key`.

**Invoice builder cards**

| Card | Field | Rule in the browser |
| --- | --- | --- |
| 1 Invoice details | Type | Proforma, Commercial (locked after the draft exists) |
| 1 | Issue date | Today or up to 30 days back, not in the future |
| 1 | Valid until (proforma) | Issue date to 90 days later |
| 1 | Due date (commercial) | Issue date to 365 days later |
| 1 | Order | Read only; shows the order number |
| 1 | Invoice number | Read only text “Assigned when you send” |
| 2 Client | Client company | Read only from the order |
| 2 | Billing name | 2 to 140 characters |
| 2 | Billing address | 5 to 400 characters, up to 6 lines |
| 2 | Tax or VAT number | Optional, 3 to 40 characters, letters, digits, space and `- . /`; the server does not check country formats |
| 2 | Client email | Read only; recipients are chosen in the send dialog |
| 3 Items | Description | 3 to 300 characters |
| 3 | HS code | Optional, 6 to 10 digits with optional dots |
| 3 | Quantity | Above 0, at most 4 decimals |
| 3 | Unit | From the list (MT, kg, piece, carton, litre, set, pair, m, m2, m3) |
| 3 | Unit price | Above 0, at most 4 decimals, with the currency code beside it |
| 3 | Rows | 1 to 50; the last row cannot be removed |
| 4 Charges and terms | Incoterm | Select of the 11 codes; place text 2 to 80 characters |
| 4 | Freight, insurance | Enabled only when `calc.included_charges` does not list them; otherwise shows “Included” |
| 4 | Discount | 0 or more; the server says if it is above the subtotal |
| 4 | Payment terms | Select of the Module 4 catalogue |
| 4 | Port of loading, lead time | 2 to 80 characters; whole days 1 to 365 |
| 4 | Terms text | Up to 1200 characters |
| 4 | Currency | Read only (equal to the order) |
| 4 | Total differs | When the server says the total differs from the order, a notice with a required reason (5 to 300 characters) and a tick “I confirm the total” appears |
| 5 Template | Template | Classic, Modern, Minimal; locked ones follow the plan |
| 5 | Accent colour | Eight swatches from the API; locked by plan |
| 5 | Logo, signature, stamp | Image upload (PNG or JPEG, 1 MB); previews the cleaned image the server returns |
| 5 | Switches | Show QR code, Add signature and stamp (signatory name 2 to 80 characters) |

**Send dialog**

| Field | Rule |
| --- | --- |
| Recipients | 1 to 5 client members (checkboxes; the main contact is ticked) |
| Extra emails | 0 to 2, valid addresses; chips; the message “They receive the PDF only and cannot sign in” |
| Channels | In app is always on; Email is on by default; “Also email a PDF copy” off by default |
| Message | Up to 1000 characters; links are refused (the server adds the invoice link) |
| Reminder | Switch plus days (1 to 14), shown only when a valid or due date exists |

**Other invoice forms (dialogs)**

| Dialog | Fields |
| --- | --- |
| Void | Reason 5 to 300 characters; red confirm button “Void invoice”; text “The client will be told” |
| Credit note | Reason 5 to 300 characters; amount or items (above 0, at most the creditable amount that the invoice answer shows) |
| Mark paid (not for order invoices) | Paid on (not in the future, not before the issue date), amount received (above 0), note up to 300 characters |
| Accept proforma (client) | A checkbox “I accept this proforma on behalf of my company” and the button “Accept” |
| Resend | Choose recipients; text “At most 3 resends a day” |

**Account and plan forms**

| Form | Fields |
| --- | --- |
| Invoice settings | Default template, colour, terms (1200), message (1000), due days (1 to 365), signatory name and title (80 each) |
| Plan request (owner) | Plan (not the current one), note up to 500 characters |
| Share texts | Title up to 70, text up to 160, button text 2 to 30, button colour brand, dark or light; counters and a live preview |

**Bulk upload**

| Part | Rule |
| --- | --- |
| File choice | `.xlsx` or `.csv`, up to 5 MB; checked in the browser by extension and size only (the server decides on content) |
| Row fix | Same fields and rules as the template (section 4 of the backend doc): name 3 to 140, category required, HS code 6 to 10 digits, price a plain number above 0, unit MT, kg, piece or carton, MOQ above 0, Incoterm of the 11 |
| Publish | Choose “All ready rows” or pick rows with checkboxes; the button text shows the real count the plan allows |

**Referral and history**

| Form | Fields |
| --- | --- |
| Invite by email | 1 to 10 email chips (paste a list separated by comma, space or new line); invalid ones are marked, valid ones counted; the button says “Send 4 invitations” |
| WhatsApp | Phone field is only for the person; the page opens the prepared link and stores nothing |
| History claim | Counterparty name 2 to 140, country, counterparty email, goods summary 5 to 300, year 2000 to now, files up to 10 (PDF, JPG, PNG, 10 MB each) |

## 8. Page by page

For each page: what loads, what the user can do, and the states. Every page has four states: **loading** (skeleton), **empty** (a message and one clear action), **error** (message, “Try again”, `request_id` for `5xx`) and **normal**. Buttons come from `allowed_actions`; never decide from status alone.

**8.1 `/invoices` (Invoices)**

- Loads: summary and the first page of the list. A segmented control switches Issued and Received (`?view=`); a company that only buys sees Received only.
- Tiles: Drafts, Sent, Viewed, Overdue, Paid this month. “Paid this month” shows the main currency and, when there are more, a “+2 more” popover with the rest.
- Tabs: All, Drafts, Sent, Paid, Overdue (`?status=`). A search box filters by number or client (300 ms pause, `?q=`).
- Row: number (or “Draft”), client, order, issued, due or valid until, amount with currency, status chip, and a link “View”. A draft row opens the builder.
- “Create invoice” opens `/invoices/new`. For a viewer it is hidden. When the plan limit is reached it stays, with a small “3 of 3 used” note, and opens the plan limit dialog on press.
- Empty: “No invoices yet. Create one from an order” with a button. Empty tab: “Nothing here”.
- Live: a changed invoice updates in place and moves to its right place.

**8.2 `/invoices/new` (Builder)**

- Section 5 has the full flow. Page parts: header with title and the buttons Save draft and Send to client; the step bar; the form cards 1 to 6 on the left; the live preview on the right; the totals box at the end of card 4 and under the preview.
- Leaving with unsaved changes asks “Save this draft first?” with Save, Leave, Stay.
- An order that cannot be invoiced (`ORDER_NOT_INVOICEABLE`) shows a page message with a link back.

**8.3 `/invoices/[id]` (InvoiceView), issuer side**

- Loads: the invoice (items, bank block, recipients, `allowed_actions`) and the events.
- Header: number, status chip, and buttons by `allowed_actions`: Duplicate, Download PDF, Resend, Mark paid (not for order invoices), and a menu with Void and Create credit note.
- Left: `InvoicePaper` showing the stored invoice exactly (from the snapshot); under the QR a small “Verify” link to the public page.
- Right: the status timeline (Created, Sent, Viewed, Accepted, Paid with dates; later steps shown as “Waiting”), “Sent to” list with the channels used, and the reminder switch (read only after send; it shows the date).
- Banners: Overdue (amber, with days late), Voided (grey, reason), Credited (“Credited USD 2,000 by CN-2026-0003” with a link), “Paid status follows the order” for order invoices, “Total differs from the order” (with the reason the seller gave).
- Download PDF: calls `pdf-link`, opens the URL in a new tab at once; a blocked pop up shows a message with a “Open PDF” link.

**8.4 `/invoices/[id]` (InvoiceView), client side**

- Same paper and timeline. Header buttons: Download PDF and, for a proforma that is sent or viewed, “Accept proforma” (owner or admin; others see a tooltip “Ask an admin”).
- Opening the page the first time marks the invoice as viewed on the server; the page does not call anything extra.
- A note says “Pay as agreed in the order. Saudaro does not take payments” with a link to the order’s Payments page.
- Void and expired invoices show a clear banner and hide Accept.

**8.5 `/verify/[token]` (public verification)**

- Server rendered, no sign in, `noindex`. Shows: a green “Verified invoice” panel with number, issuer name and verified badge, currency and total, issue date and status. A void invoice shows a grey “Void” panel with the same facts. Unknown token: “We could not find this invoice” (the same page for every failure).
- It shows nothing about the client or the bank, and has a link “What is this?” to the help page.

**8.6 `/pricing` and `/sell` (public)**

- Server rendered from `/v1/public/plans`. Cards: Starter, Pro (“Most popular”), Business, with the limits as lines. The comparison table has the rows listings, quotes, invoices, branding, search priority, team seats, reports, support.
- Buttons: for a signed out visitor “Create account”; for a seller on a lower plan “Request this plan” (opens the plan dialog); for the current plan a disabled “Current plan”.
- One line under the cards: “Plans are paid by bank transfer to Saudaro. We activate your plan after we receive it.”
- `/sell` shows the content of ForExporters; its pricing line reads the plan data too.

**8.7 `/account/plan` (missing board)**

- Cards: Current plan (name, source such as “Referral reward, ends 12 Feb”, grace notice if any), Usage (invoices this month, quotes this month, listings, team seats, each with `QuotaMeter` and the reset date), Request status (if open: “Requested, waiting for payment” with Cancel), and a button “Request a different plan” (owner only).
- After a plan ends, a banner explains the 14 day grace period and what will be paused.

**8.8 `/seller/share` (ShareStore)**

- Loads `/v1/stores/me/share`. A store that is not live shows “Share tools open after verification” with a link to Verification.
- Cards: Store link (Copy, WhatsApp, LinkedIn, Email, Facebook buttons; each opens a prepared link in a new tab with `noopener`), Preview when shared (editable title and text for owner and admin, cover image from the store profile), Quote button (snippet with button text and colour, live preview, Copy), Email signature (preview, Copy signature as HTML and as plain text), QR code (image from `qr.svg`, buttons Download PNG and Download SVG), Last 30 days (Visits, From WhatsApp, RFQs received, Quotes won; a small switch for 7, 30 and 90 days).
- OvShareStore is the same card in a dialog (opened from the store menu): link, Copy, Download QR, WhatsApp, Email, LinkedIn, Done.

**8.9 `/seller/bulk-upload` (BulkUpload)**

- Step 1 Download template (Excel or CSV). Step 2 Upload file (drop zone). Step 3 Check and fix. Step 4 Publish. The URL holds `?job=<id>` so a refresh returns to the same job.
- Step 3 header: file name and “54 rows. 51 ready. 3 need fixing”. Table columns: Row, Product, Category, HS code, Price, Unit, Incoterm, Check. A cell with a problem is editable in place (Enter saves, Escape cancels). The Check cell shows OK, a message, or “HS code suggested” with an Accept link.
- Buttons: Publish N products, Fix in browser (focus the first error), Upload a new file (asks to confirm; the old job is deleted), Download errors (CSV).
- The “What each column means” help and Tips stay on the right as in the design.
- Step 4 shows batch progress, then a report: published, skipped, failed (with reasons) and a link to “My products”. A plan limit answer shows “Your plan allows 10 listings. 10 were published. Request Pro to publish the rest”.

**8.10 `/seller/invite` (Referral)**

- Loads `/v1/referral`. Cards: Your link (Copy, Share on WhatsApp), Invite by email (chips and button), Rewards (ladder 3, 10, 25 with progress and a text “2 more verified buyers to unlock 1 month of Pro”), Past trade (Upload files opens the history claim dialog; claims list with status), Your invitations (list with masked email, channel, date and status chip Invited, Joined, Verified, First deal done), Your numbers (Invited, Joined, Verified, First deal done), Rules.
- The invite answer shows only “4 invitations sent” or “3 sent, 1 skipped” (the server never says why), and a “Resend” or “Cancel” link on rows according to status.
- Past trade claims show the status and, when confirmed, the line “Earlier trade, checked by Saudaro”.

## 9. Edge cases and error handling

Build every row. A junior developer should tick each one off in the pull request.

**Error codes and what the user sees**

| Code | Where | Message and behaviour |
| --- | --- | --- |
| `INVOICE_LOCKED` | Edit of a sent invoice | Toast “This invoice was already sent and cannot be changed”; refetch the invoice; offer “Create credit note” |
| `VERSION_CONFLICT` | Save draft | Dialog “This draft changed in another tab or by a teammate” with Reload (uses the newest copy in the answer) and Keep mine (resends with the new version after the user confirms) |
| `ORDER_NOT_INVOICEABLE` | Create draft | Page message “This order cannot be invoiced” with a link back |
| `CURRENCY_MISMATCH` | Save | Banner on card 4 “Currency must match the order” |
| `TOTAL_DIFFERS_FROM_ORDER` | Send | Opens card 4 with the reason field and the tick box |
| `ITEM_NOT_IN_ORDER` | Save | Error on that item row “This item is not in the order. Ask an admin” |
| `RECIPIENT_NOT_ALLOWED` | Send | Error under Recipients or the extra email (“This address cannot be used”) |
| `PLAN_LIMIT` | Send, publish, quote, upload | Plan limit dialog: what is limited, “3 of 3 used”, reset date, and a “Request a plan” button; the form stays |
| `PLAN_FEATURE` | Template, colour, stamp, export | Same dialog with the feature name; the control goes back to its allowed value |
| `PAID_VIA_ORDER` | Mark paid | Toast “Payment follows the order. Confirm it on the Payments page” with a link |
| `INVOICE_PAID` | Void | Toast “A paid invoice cannot be voided. Create a credit note” |
| `CREDIT_TOO_HIGH` | Credit note | Error under the amount with the creditable amount from the invoice |
| `PDF_FAILED` | Send, preview | “We could not make the PDF. Nothing was sent. Try again”; the send count is not used |
| `ASSET_INVALID` | Logo, signature | Under the file: “Use a PNG or JPEG up to 1 MB” |
| `IMPORT_FILE_INVALID` | Upload | Failed state of step 2 with the reason and “Choose another file” |
| `IMPORT_HEADER_INVALID` | Upload | “The first row must match the template. Download the template again” |
| `IMPORT_TOO_MANY_ROWS` | Upload | “Up to 500 rows at a time. Split the file” |
| `IMPORT_NOT_READY` | Publish | Toast and refetch the job |
| `LISTING_LIMIT` | Publish | Section 8.9 message; the dialog offers “Publish the first N” or “Request a plan” |
| `ROW_NOT_OK` | Publish | Refetch rows; the row shows its problem |
| `SEAT_LIMIT` | Team invite (Module 1 overlay) | Plan limit dialog with seats |
| `INVITE_RATE` | Invite | “You reached today’s limit of 20 invitations. Try tomorrow” |
| `PLAN_REQUEST_EXISTS` | Plan request | Show the open request instead |
| `STORE_NOT_LIVE` | Share | The not live state of 8.8 |
| `CLAIM_BAD_STATE` | History claim | Toast “This claim is under review” |
| `EXPORT_RANGE` | Export | Error under the dates |
| `VALIDATION_ERROR` | Forms | Map `field_errors` to fields; first one gets focus |
| `FORBIDDEN` | Any | “Your role cannot do this” (the button should be hidden; log a client error) |
| `NOT_FOUND` | Pages | Standard not found page; no hint that the record exists |
| `RATE_LIMITED` | Any | Toast with the wait time from `Retry-After` |
| `IDEMPOTENCY_CONFLICT` | Any | Refetch and show “Already done” if the state matches |

**Roles on screen**

| Control | Owner | Admin | Sales | Viewer |
| --- | --- | --- | --- | --- |
| Create, edit, send, duplicate invoice | Yes | Yes | Yes | Hidden |
| Void, credit note, mark paid, branding, settings | Yes | Yes | Hidden | Hidden |
| Accept proforma (client) | Yes | Yes | Tooltip “Ask an admin” | Hidden |
| Request a plan | Yes | Hidden, shows “Ask the owner” | Hidden | Hidden |
| Bulk upload and fix | Yes | Yes | Yes | Hidden |
| Bulk publish and delete job | Yes | Yes | Tooltip “Ask an admin” | Hidden |
| Referral page | Yes | Yes | Not in menu | Not in menu |
| Share page (see) | Yes | Yes | Yes | Yes |
| Share texts (edit) | Yes | Yes | Read only | Read only |

Hiding is for comfort only; the API decides.

**Edge cases to handle**

| Situation | What to do |
| --- | --- |
| Two tabs edit one draft | Version conflict dialog (above) |
| Draft deleted by a teammate | `NOT_FOUND` on save: dialog “This draft no longer exists” with a link to the list |
| Order cancelled while the builder is open | Live event or `ORDER_NOT_INVOICEABLE`: banner and the draft is read only |
| Calculate fails (network) | Numbers dim, a “Could not calculate. Try again” link; Send stays disabled until a good answer |
| Calculate answers slower than a newer one | Ignore the old answer (abort and compare request ids) |
| Send pressed twice | Same key; the second press is blocked by the disabled button |
| Send succeeds but the answer is lost (network) | Retry with the same key; the server returns the same result |
| PDF opens blocked by the browser | Show a link “Open PDF” that the user clicks |
| Very long names or addresses | The paper wraps and clips at 6 lines with a “+” note; the real PDF shows all text up to the limits |
| Arabic or other scripts | Use `dir="auto"` on text cells; the paper and tables keep numbers left to right |
| JPY and other currencies | Use `Intl` with the currency; inputs follow the same decimals |
| Dates | Calendar dates are plain strings; never convert them with a time zone |
| Plan changes while the page is open | `plan.updated` refreshes `useEntitlements()`; locked controls unlock without a reload |
| Bulk upload: leaving during checking | The job keeps running; coming back to `?job=` shows the state |
| Bulk upload: job expired (14 days) | “This upload expired. Upload the file again” |
| Bulk upload: pasting a list of images or links | Not supported; the column is ignored |
| Import row fixed twice quickly | Abort the first request; show the answer of the last |
| Referral: an address already on Saudaro | The server still says “sent”; nothing special is shown |
| Referral: reward earned while the page is open | `referral.updated` refreshes the ladder with a short highlight |
| Share: clipboard blocked | Show the text in a selectable box with “Select all” |
| Share: store becomes not live | The page switches to the not live state |
| Offline | Money and send actions are blocked with “You are offline. Connect to continue”; lists show the last data with an offline bar |
| Old tab after a new release | The version prompt from Module 1; do not refresh while a form has changes |

## 10. Routing, guards, notifications and SEO

**Routes and guards**

| Route | File | Guard |
| --- | --- | --- |
| `/invoices` | `routes/(app)/invoices/+page.svelte` | Signed in, company selected |
| `/invoices/new` | `.../invoices/new/+page.svelte` | Owner, admin, sales of a seller company |
| `/invoices/[id]` | `.../invoices/[id]/+page.svelte` | Member of the issuer or the client company |
| `/verify/[token]` | `routes/(public)/verify/[token]/+page.server.ts` | None; server rendered |
| `/pricing`, `/sell` | `routes/(public)/...` | None; server rendered |
| `/account/plan` | `routes/(app)/account/plan/+page.svelte` | Any member of a seller company |
| `/seller/share` | `routes/(app)/seller/share/+page.svelte` | Any member; not live state handled on the page |
| `/seller/bulk-upload` | `routes/(app)/seller/bulk-upload/+page.svelte` | Owner, admin, sales |
| `/seller/invite` | `routes/(app)/seller/invite/+page.svelte` | Owner, admin |

Guards run in the group `+layout.server.ts` and in each page `load`. Another company’s invoice returns the not found page; a role problem returns the forbidden page. The API repeats every check.

**Rules**

1. `return_to`: when the session ends, sign in gets `?return_to=` with the path only (it must start with a single `/` and match a known route). After sign in the user returns, and a builder draft opens with its `?draft=` id.
2. Deep links: email and bell links are `/invoices/[id]` and `/seller/invite`. An unknown or foreign id shows the not found page.
3. Filters and tabs live in the URL (`status`, `view`, `q`, `job`, `days`). Filter changes use `replaceState`, tab changes use `pushState`.
4. A page opened with no company selected shows the company prompt from Module 1.
5. Menus: “Invoices” appears in the seller menu and for buyers as “Invoices received” when at least one invoice was received; “Seller tools” holds Share, Bulk upload and Invite; “Plan” sits in the account menu with a small badge when a limit is near (80 percent).
6. Links from other modules: the order page gets a “Create invoice” button and an invoice card (the Module 4 box that was hidden), and the product page menu links to Bulk upload.

**Notifications (bell and toasts)**

| Event | Bell text for the client | Bell text for the issuer |
| --- | --- | --- |
| Invoice sent | “New proforma from Al Noor Rice Mills” or “New invoice ...” | none |
| Invoice viewed | none | “Khan Foods viewed PI-2026-0007” |
| Proforma accepted | none | “Proforma accepted” |
| Invoice paid, overdue, expired | “Marked paid” or “Overdue” or “Expired” | Same events for their own invoices |
| Invoice void or credit note | “Invoice voided” or “Credit note received” | none |
| Reminder before the date | “Invoice expires in 3 days” | none |
| Import ready or failed | none | “Your upload is ready to check” or “Your upload failed” |
| Plan activated, ending, grace | none | “Pro plan is active”, “Your plan ends in 7 days”, “Some listings will be paused” |
| Referral | none | “A buyer you invited joined”, “verified”, “Reward unlocked” |

Notifications hold no amounts, bank values or file names. A toast appears only for actions the user did or for the page they are looking at; other events only update the bell.

**Tab title and focus.** Set the title to “PI-2026-0007 · Invoices · Saudaro” (or “New invoice · Saudaro” for drafts). After a route change, move focus to the page `h1`.

**SEO and sharing.** Pages in `(app)` send `noindex,nofollow` and `Cache-Control: no-store` when they hold invoice data. `/verify/[token]` is `noindex` and has no Open Graph tags. `/pricing` and `/sell` are indexable with a clear title, description and Open Graph card, and use the plan data for structured text (no invented prices in code). The public store page needs the share card tags: the store page server load calls `/v1/public/stores/{slug}/share-card` and writes `og:title`, `og:description` and `og:image`; it also sends the visit beacon with `src` once per page load (from the server load, not from the browser).

## 11. Responsive behaviour

Breakpoints are the Module 1 ones: phone up to 560 px, tablet 561 to 820, small laptop 821 to 1024, desktop above. Build phone first. Test at 360, 390, 768, 1024 and 1440 px wide and with text zoom at 200 percent.

| Area | Phone | Tablet | Desktop |
| --- | --- | --- | --- |
| Invoices tiles | Two columns, the fifth tile full width | Three columns | One row of five |
| Invoice list | Cards: number and status, client, amount, due date | Table without the Order column | Full table |
| Tabs | Scroll sideways with an edge fade | Same | All visible |
| Builder layout | One column; tabs “Form” and “Preview”; sticky bottom bar with Save draft and Send | One column with a preview card under the form | Form left, sticky preview right (420 px) |
| Items editor | Each item is a card with stacked fields | Table with 5 columns | Full table |
| Send dialog | Bottom sheet up to 90 percent height, scrolls inside | Centered 560 px dialog | Centered 560 px dialog |
| Invoice view | Paper on top (scaled to fit, tap to zoom), timeline below | Paper and timeline stacked | Paper left, timeline right (320 px) |
| Pricing cards | Stacked; comparison table scrolls sideways with a sticky first column | Three cards in a row | Three cards and a full table |
| Plan page | One column | Two columns | Two columns |
| Share cards | One column; QR and buttons full width | Two columns | Two columns |
| Bulk upload table | Each row is a card with the problem on top; fix opens a bottom sheet | Table with horizontal scroll | Full table |
| Referral | One column; reward ladder vertical | Two columns | Two columns |

**Rules**

1. No horizontal scroll at 360 px except the tab strip and the pricing table.
2. Touch targets at least 44 by 44 px, spacing between buttons at least 8 px.
3. Inputs use 16 px font so iOS does not zoom; use `inputmode`, `autocomplete` and `enterkeyhint`.
4. Bottom sheets stay above the keyboard: use `visualViewport` to keep the primary button visible while typing.
5. Use `100dvh`, never `100vh`; respect `env(safe-area-inset-bottom)` for fixed bars.
6. The invoice paper is drawn at a fixed design width (794 px, like A4) and scaled with CSS `transform: scale()` to the available width; text inside never reflows, so the preview matches the PDF.
7. Long values (numbers, references) wrap with `overflow-wrap: anywhere`; numbers keep `tabular-nums`.
8. Hover only adds comfort; tooltips also open on focus and tap.
9. The file choice on phones uses the system sheet (camera, files); do not force the camera.

## 12. Accessibility, performance and security

**Accessibility (WCAG 2.2 AA)**

| Part | Requirement |
| --- | --- |
| Status chips | Text always present; colour never alone |
| Stepper | An ordered list; the current step has `aria-current="step"`; each step reads “Step 2 of 3, Review details” |
| Form cards | Each card is a `section` with a heading; the error count is in the accessible name (“Client, 2 errors”) |
| Forms | Visible labels, errors linked with `aria-describedby`, an error summary at the top after a failed submit with links to each field |
| Items editor | A real table on desktop with column headers; “Remove item 2” as the accessible name of each remove button; adding a row moves focus to its first field |
| Totals box | `aria-live="polite"` announces “Total USD 90,500.00” after a calculation; not on each key press |
| Preview paper | An image of a document is not enough: the paper is real text; mark it `role="document"` with a label “Invoice preview” and hide it from the tab order |
| Dialogs | Bits UI Dialog: focus trap, Escape, focus returns; title linked with `aria-labelledby` |
| Template and plan cards | Radio inputs inside labels; locked options say “Pro plan needed” in text |
| Usage bars | A `progress` element with a text value (“3 of 3 used”) |
| Bulk table | A real table; each cell with a problem has its message linked by `aria-describedby`; editing in place works with the keyboard (Enter, Escape, Tab) |
| Upload | The drop zone is also a button; progress as `role="progressbar"`; results in a live region |
| Copy buttons | Name includes the item (“Copy store link”); a polite live region says “Copied” |
| Live updates | Status changes are announced politely and never steal focus |
| Motion | `prefers-reduced-motion` removes movement (section 4) |
| Contrast | Text 4.5 to 1, large text and icons 3 to 1, checked in light and dark themes; the accent colour swatches show a check mark on the chosen one |

Every pull request runs `axe` on each changed page in Playwright (phone and desktop) and must show no serious violation.

**Performance**

| Topic | Rule |
| --- | --- |
| Bundle | Builder, bulk upload, share and referral are separate route chunks; nothing of the builder loads on the invoice list |
| First load | Invoice list under 120 KB of JavaScript for this module (gzip); LCP under 2.5 s on a mid phone on 4G; `/pricing` is server rendered and under 90 KB |
| Typing | The builder never recalculates on each key press: 400 ms pause, abort older requests; the paper updates only after the answer |
| Lists | Paging of 20 (invoices) and 50 (import rows); no rendering of more than 100 rows at a time |
| Preview | `InvoicePaper` is one component with no images other than logo, signature, stamp and the QR (`loading="eager"`, size attributes set) |
| Layout shift | Skeletons have the final size; CLS under 0.05 |
| Prefetch | Hovering an invoice row prefetches `['invoice', id]` |
| Events | Handlers batch invalidations in one animation frame |
| Uploads | One file at a time per input; cancel works at any moment |

**Security (client side)**

1. No invoice data, bank values, import rows, invited emails or tokens in `localStorage`, `sessionStorage`, IndexedDB, cookies readable by JavaScript, error reports or analytics. Analytics events are limited to “invoice sent”, “import published”, “plan requested” and “invite sent” with counts only.
2. Never use `{@html}`. All user text (names, addresses, descriptions, messages, reasons, share texts) is shown as text. The email signature and the quote button snippets are built by the server and shown inside a `<pre>`; the live preview of the button renders only a styled `<a>` made with Svelte, not the raw snippet.
3. Links the user typed (tracking or others) are never opened or previewed. Links made by the server are `https` and open with `rel="noopener noreferrer"`.
4. The PDF opens only from a fresh signed link in a new tab; no `iframe`, no `embed`, no blob kept longer than one minute (revoke the object URL after use).
5. Image uploads for logo, signature and stamp show the cleaned image from the server, not the local file.
6. Copy actions run only on a real user click.
7. The public verification page never shows anything but the fields the API gives.
8. The Content Security Policy from Module 1 stays; this module adds no inline scripts and no new hosts. The quote button on seller sites is a plain link; do not build any script for it.
9. Trust nothing the browser could change: role, company id, side, plan and allowed actions come from the server on every load; the server checks again on each call.
10. The error reporter strips URLs to the path and never sends form values.

## 13. Project structure, build order, testing and checklists

**Folders added by this module**

| Path | Content |
| --- | --- |
| `src/routes/(app)/invoices/` | List, new, view |
| `src/routes/(app)/account/plan/` | Plan and usage |
| `src/routes/(app)/seller/` | `share`, `bulk-upload`, `invite` |
| `src/routes/(public)/` | `pricing`, `sell`, `verify/[token]` |
| `src/lib/components/invoices/` | `InvoiceTable`, `StatTile`, `InvoicePaper`, `ItemsEditor`, `TemplatePicker`, `TotalsBox`, `SendInvoiceDialog`, `InvoiceTimeline`, `VoidDialog`, `CreditNoteDialog`, `MarkPaidDialog`, `AcceptDialog` |
| `src/lib/components/plans/` | `PlanCard`, `PlanTable`, `QuotaMeter`, `PlanLimitDialog`, `PlanRequestDialog` |
| `src/lib/components/sharing/` | `ShareLinkCard`, `SharePreviewCard`, `QuoteButtonCard`, `SignatureCard`, `QrCard`, `StatsRow`, `CopyField` |
| `src/lib/components/imports/` | `DropZone`, `ImportTable`, `ImportProgress`, `PublishReport` |
| `src/lib/components/growth/` | `InviteForm`, `RewardLadder`, `InvitationList`, `HistoryClaimDialog` |
| `src/lib/api/` | `invoices.ts`, `plans.ts`, `imports.ts`, `growth.ts`, `sharing.ts` |
| `src/lib/schemas/` | One Zod file per form in section 7 |
| `src/lib/hooks/` | `useEntitlements.ts`, `useBuilder.ts` (state and calculate logic of section 5) |
| `src/lib/live/handlers.ts` | The four new event handlers |
| `tests/` | Unit, component and Playwright tests |

**Build order (each step is its own pull request)**

1. Hooks and helpers: `useEntitlements`, `useBuilder`, status labels and chip colours, error mapping for every code in section 9, MSW mocks for all routes.
2. Invoices list and summary tiles (issued and received), empty and error states.
3. Builder: step 1, draft creation, form cards, items editor, calculate, `InvoicePaper`, save and conflict handling.
4. Send dialog, PDF preview and download, success state, plan limit dialog.
5. Invoice view for both sides: timeline, accept, void, credit note, mark paid, resend, duplicate, banners.
6. Public pages: `/verify/[token]`, `/pricing`, `/sell`; plan page and plan request.
7. Branding and invoice settings (logo, signature, stamp, colours, templates with plan locks).
8. Share page: cards, QR, snippets, signature, stats; public store page tags and visit beacon.
9. Bulk upload: drop zone, job polling, import table with in place fixing, publish and report.
10. Referral page and history claims; menu items; bell texts; live handlers.
11. Responsive and accessibility pass, performance pass, security checklist, full end to end.

**Testing plan**

| Level | What to test |
| --- | --- |
| Unit (Vitest) | `formatMoney` for each currency (JPY zero decimals), amount input parsing (comma and point), status label mapping, error mapping, builder state transitions, calculate race handling (older answer ignored), email chip parsing, `useEntitlements` answers |
| Component (Testing Library and MSW) | Every form rule in section 7 with a passing and a failing value; builder cards show error counts; totals box dims during calculate; send dialog keeps its key on retry; plan limit dialog from `PLAN_LIMIT`; role hiding for viewer and sales; four page states for each page; import table in place fix and focus |
| Accessibility (axe) | Each page at phone and desktop widths, with dialogs open |
| End to end (Playwright) | The flows below on a phone and a desktop viewport |
| Security | After the full invoice flow, assert that no invoice values appear in storage, in the cache dump, in logs or in URLs other than the id |

**End to end flows**

1. Seller creates a proforma from an order, edits an item, sees totals change, saves, sends to two members, and sees the real number.
2. Client opens the proforma (status becomes viewed for the seller), accepts it, and the seller sees Accepted.
3. Seller reaches the plan limit on the fourth invoice, sees the plan limit dialog, requests Pro, and sees the request status.
4. Two tabs edit one draft; the second gets the conflict dialog and chooses Reload.
5. Seller voids an unpaid invoice with a reason; client sees the Void banner.
6. Order is paid in Module 4; the order invoice turns Paid without any button.
7. Seller makes a credit note for part of a commercial invoice and sends it.
8. Public verification page: a valid token, a void invoice and an unknown token.
9. Share page: copy link, download QR, edit the card text, see the stats; a not live store sees the locked state.
10. Bulk upload: file with 54 rows and 3 problems; fix in place; publish; plan limit message on Starter.
11. Bulk upload: wrong header, 501 rows and a renamed file each show the right failure.
12. Referral: invite 4 emails (one invalid), see counts, resend, cancel; reward ladder updates after a live event.
13. Viewer and sales roles cannot see or use the restricted controls.
14. Session ends during the builder; sign in again returns to the same draft.

**Pull request checklist**

- Pages have the four states and work from 360 px to 1440 px.
- Every form follows section 7 and sends an idempotency key where needed.
- No money maths, no optimistic update, no invoice data in storage.
- Locked controls use `useEntitlements` and still show a clear reason.
- Roles and error codes from section 9 are handled; unknown errors show the generic message with the `request_id`.
- Motion follows section 4 and respects reduced motion.
- `axe`, unit, component and the related end to end flow pass; TypeScript strict has no errors; no `any`.
- Screenshots of phone and desktop are in the pull request, with a “Design differences” note.

**Definition of done for the module**

1. All 14 end to end flows pass in CI on Chromium, Firefox and WebKit.
2. No serious `axe` issue; Lighthouse accessibility 95 or more on every page.
3. The design owner checked each page against the design artifact and every difference is listed in section 3.
4. The security test above passes.
5. All routes of the Module 5 backend doc that the screens need are used through the generated client; there are no hand written URLs.

**Common mistakes to avoid**

| Mistake | Do this instead |
| --- | --- |
| Adding amounts or computing totals in the browser | Call `calculate` and show its answer |
| Showing a number on a draft | Show “Assigned when you send” |
| Recalculating on every key press | 400 ms pause and abort older requests |
| Letting the send button be clicked twice | Disable while sending and reuse the key |
| Editing a sent invoice in place | Show read only; offer credit note and a new invoice |
| Hiding plan limits only after the server refuses | Use `useEntitlements` to lock early, and still handle `PLAN_LIMIT` |
| Reading bulk upload files in the browser | Send the file to the server |
| Fetching or previewing picture links | Do not; the column is ignored |
| Using `{@html}` for snippets or texts | Show text in `<pre>` and build previews with components |
| Storing invoice or import data in local storage | Keep it in memory and the query cache only |
| Opening the PDF in an `iframe` | Open the signed link in a new tab |
| Copying design text that shows full IBAN or “3 times more RFQs” | Use the corrected wording from section 3 |
