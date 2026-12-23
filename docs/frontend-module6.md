# SAUDARO Frontend Architecture: Module 6 (Tools, Guides and Help)

Dec 23, 2026 · @Muhammad Wahab Ansari

Design: https://claude.ai/artifact/NuAXsVciZQnz2uZfdn18SS (Module 6 boards). Module 6 backend: https://claude.ai/artifact/Y7pnzU17u8H1aRuuCRGiBT. Earlier frontend docs: Module 5 https://claude.ai/artifact/RAQFYucXLaL9qeAaGP61QK, Module 4 https://claude.ai/artifact/1vgQ1XogQdE3Hz6Mx8r5KN.

## 1. Scope and how to read this doc

This doc tells a junior developer how to build every screen of Module 6: the HS code finder, the landed cost calculator, the guides (Incoterms, shipping and customs, customs documents, glossary, how it works, trade assurance, safety and disputes), FAQs, the help centre, contact support, the currency menu, the cookie notice and the two error pages. Read it with the backend doc open (routes, limits and error codes are defined there) and the design open (every board). Build in the order of section 13.

**How to use this doc.** Section 3 says what to copy from the design and which parts of the design you must change. Section 5 is the flow of the two tools. Section 6 is the data layer. Section 8 is page by page. Section 9 is the list of edge cases: tick every row in your pull request.

**Vocabulary**

| Word | Meaning |
| --- | --- |
| Public page | A page anyone can open without signing in. It is rendered on the server and can be indexed |
| Tool | The HS code finder or the landed cost calculator |
| Guide | A long reading page with a table of contents (Incoterms, shipping, documents, and so on) |
| Block | One piece of a help article from the API (heading, paragraph, list, callout, table) |
| Prefill token | A short lived code that carries calculator values to the RFQ form |
| Estimate | A saved calculator result of a signed in user |
| Checked date | The date the duty rate or exchange rate was last confirmed. It is always shown next to the number |

**Routes (proposed, the design has no addresses)**

| Route | Board |
| --- | --- |
| `/tools/hs-code-finder` | HSFinder |
| `/tools/landed-cost` | LandedCost (with the HS picker overlay) |
| `/guides/incoterms`, `/guides/shipping-customs`, `/guides/customs-documents`, `/guides/glossary` | IncotermsGuide, ShippingCustoms, CustomsDocuments, Glossary |
| `/how-it-works`, `/trade-assurance`, `/safety-disputes` | HowItWorks, TradeAssurance, SafetyDisputes |
| `/faqs` | FAQs |
| `/help`, `/help/topics/[topic]`, `/help/articles/[slug]` | HelpCenter (the topic and article pages have no board: see section 8) |
| `/contact` | ContactSupport |
| `+error.svelte` | ErrorPage, NotFound |

**Out of scope.** A staff screen, live chat, AI answers, other languages, printing styles, a saved estimates page of its own (they sit in a panel on the calculator).

**Golden rules**

1. Public pages are rendered on the server. A visitor and a search engine see the full text without running JavaScript.
2. No money maths in the browser. The calculator shows only what `POST /calculate` returns.
3. Never use `{@html}`. Help articles come as blocks and are drawn with Svelte components.
4. Every duty rate, tax rate and exchange rate is shown with its checked date. Never show a rate alone.
5. Never type numbers, dates or counts that the API owns (support hours, dispute days, editions). Read them from `site-config`.
6. Calculator inputs and results stay in memory. They are not put in the address, in storage or in analytics. The only thing in the address is the HS code (`?hs=`).
7. Every tool and guide says in plain words that it is an estimate or a general guide and not legal or customs advice.
8. Cookies: only what the notice allows (section 10).

## 2. Stack: what is reused and what is new

Module 6 adds no new library. It uses the stack of Module 1 and the shared parts built in Modules 2 to 5.

**Reused**

| Part | Use in this module |
| --- | --- |
| SvelteKit 2, Svelte 5, TypeScript strict, adapter-node | Server rendered public pages with `+page.server.ts` loads |
| Plain CSS tokens, breakpoints 560, 820, 1024, motion tokens | All styling. No new colours |
| Bits UI | Accordion (FAQs, help), Combobox (ports, HS picker), Dialog (HS picker, delete estimate), Tabs (FAQ topics), Popover and Menu (currency menu), Tooltip |
| phosphor-svelte duotone icons | Guide icons, help topic icons |
| `@tanstack/svelte-query` | Calculator, search, estimates, support (client side data) |
| openapi-typescript and openapi-fetch | Typed client generated from the backend OpenAPI file. No hand written URLs |
| sveltekit-superforms and Zod | Contact form and estimate name form |
| BFF with httpOnly cookies | Signed in calls (estimates, preferences, consent, prefill read) |
| `formatMoney` helper of Module 4 | All money text. Currency decimals follow the currency (JPY 0) |
| `useIdempotencyKey` of Module 4 | Ticket creation |
| Vitest, Testing Library, Playwright, axe, MSW | Tests |

**New shared parts built in this module**

| Part | Where | Purpose |
| --- | --- | --- |
| `GuideLayout` | `lib/components/guides/` | Title, lead, table of contents with scroll spy, content column, feedback bar, keep reading cards |
| `FeedbackBar` | `lib/components/guides/` | Was this guide helpful, Yes and No, comment box after No |
| `ArticleBlocks` | `lib/components/help/` | Draws the blocks of an article |
| `ToolShell` | `lib/components/tools/` | Header, estimate note, side column layout shared by both tools |
| `HsResultRow`, `CodeReader`, `DutyList` | `lib/components/tools/hs/` | HS finder parts |
| `CostBreakdown`, `QuoteCompare`, `IncotermPicker`, `PortCombobox`, `MoneyField`, `EstimatesPanel` | `lib/components/tools/landed/` | Calculator parts |
| `IncotermMatrix`, `StepList`, `SimpleTable` | `lib/components/guides/` | Guide content parts used by several guides |
| `CookieNotice`, `CurrencyMenu` | `lib/components/shell/` | Site wide parts in the header and footer |
| `SupportForm`, `FileDrop` | `lib/components/support/` | Contact page |
| `useSiteConfig`, `useFx` | `lib/hooks/` | Read site settings and rates (loaded once in the root layout) |

**Rules for the stack**

1. Public pages get their data in `+page.server.ts` with `fetch` from the SvelteKit event, so the HTML contains the content. Client side Svelte Query is used only for things that change after a click (search as you type, calculate, estimates).
2. Pass the SvelteKit `fetch` to the API client on the server so cookies are not forwarded to public routes.
3. Static guide text (the long explanations) lives in the Svelte files of the guide, not in the API. Anything the API owns is read from it.
4. Put each guide’s text in `src/lib/content/guides/<slug>.ts` as typed data (sections, table rows, steps), and draw it with the shared guide parts. This keeps the page files short and makes later edits safe.

## 3. Design fidelity and required design changes

Build what the design shows: same layout, spacing, type and colour tokens. Where the design clashes with the backend or earlier modules, use the right column below and write the difference in your pull request under “Design differences”. The design owner updates the boards.

**Design element to component**

| Design element | Component |
| --- | --- |
| Top bar, footer, resources menu | Existing shell (Module 1). Only the currency menu is changed (see below) |
| Chips “All, Rice and grains, Textiles ...” | `ChipGroup` (single choice, a real radio group) |
| Result card with code, name, plain words, duty and “Use this” | `HsResultRow` |
| “How to read 1006.30” with 3 parts | `CodeReader` |
| “Selected code” panel | `HsDetailPanel` with `DutyList` |
| Step cards “1 Product and price, 2 Shipping, 3 Duty and tax” | `ToolSection` (numbered card) |
| Result card “Total landed cost” and breakdown | `CostBreakdown` |
| “Compare with your quotes” box | `QuoteCompare` |
| Incoterm select with the explanation under it | `IncotermPicker` (Bits UI Select plus a text under it) |
| Port fields | `PortCombobox` (Bits UI Combobox) |
| Guide page with “On this page” | `GuideLayout` with `Toc` |
| Who pays for what table with blue and grey cells | `IncotermMatrix` |
| Numbered journey steps | `StepList` |
| Comparison tables | `SimpleTable` (real `table`, scrolls sideways on phones) |
| FAQ accordion with topic list | Bits UI `Accordion` and `Tabs` |
| Glossary A to Z | `LetterNav` and `GlossaryList` |
| Help centre tiles and topic lists | `HelpTile`, `TopicCard` |
| Contact form and three contact cards | `SupportForm`, `ContactCard` |
| Cookie bar | `CookieNotice` |
| Error and not found pages | `ErrorState` (one component, two texts) |

**Required design changes.** Each row has a reason in the backend doc (section 1 there).

| # | Design shows | Build this instead |
| --- | --- | --- |
| 1 | Button “Save as proforma” | “Save estimate” (needs sign in) and an estimates panel under the result |
| 2 | Freight note “Estimated for 4 containers” | Show “4 containers needed” from the API (container count only). Freight stays typed. Add a switch “Total or per container” |
| 3 | Example total “USD 104,926” and insurance “283” | Show the numbers the API returns. The correct example total is 104,924. Never copy numbers from the board into code |
| 4 | Trade assurance step 4 “Funds are released or returned” | “The result is recorded and both sides follow it. The next milestone opens or stays closed” |
| 5 | “Protected payment” in How it works, Money and safety, and the Payments help topic | “Payment with proof and confirmation” |
| 6 | Cookie text about counting visits | “We use cookies to keep you signed in and to remember your currency. We count visits without cookies. No advertising cookies.” Buttons keep their names |
| 7 | Glossary rows “Incoterm” and “Incoterms”, “L/C” and “letter of credit”, “Proforma” and “Pro forma” | One row per concept. The aliases are shown as “Also called” under the term |
| 8 | HS result “USD 0 in UK” | A percentage for each country, only for countries the API returns. Add a small destination dropdown above the results |
| 9 | “Category” field in the calculator | A read only label from the HS code group, hidden when empty |
| 10 | “Was this guide helpful?” Yes and No | After No, open a short comment box (up to 500 characters) and a Send button |
| 11 | Nothing for saved estimates | A panel “Your saved estimates” under the result: name, date, total, Open and Delete. Hidden for visitors, with a link to sign in |
| 12 | Support form without a warning | Add the line “Do not send passwords or full card numbers” under the message field. Topic list as in the backend doc |
| 13 | Help centre topic page and article page do not exist | Build them from the HelpCenter styles (section 8.9) |
| 14 | Phone, WhatsApp, email, hours and reply times typed in the boards | Read from `site-config`. Never type them in code |
| 15 | Dispute and verification days in guides | Read from `site-config` and put into the text |
| 16 | Worked example in the Incoterms guide | Keep as static text with the label “Example numbers, not a quote” |
| 17 | Guides without a review date | Add “Last reviewed {date}” under the lead, from `guides_reviewed_on` |
| 18 | Port fields as plain selects | A typed search combobox (the list has about 150 ports) |
| 19 | Incoterm colours blue and grey only | Add the letters S (seller) and B (buyer) inside the cells so colour is not the only signal |

## 4. Motion and component behaviour

Use only the motion tokens of Module 1: `--ease-out`, `--ease-in`, `--ease-move`, `--t-fast` 120 ms, `--t-base` 180 ms, `--t-open` 260 ms, `--t-close` 180 ms. Animate only `opacity` and `transform`, except accordion height. In `prefers-reduced-motion: reduce`, set every transition to none and show states at once.

**Rules for money**

1. Numbers never count up or roll. A changed amount is replaced at once and its row gets a background tint that fades in `--t-base`.
2. While a new calculation is loading, dim the numbers to 60 percent opacity and keep their space. Never show 0 as a placeholder.

**Behaviour table**

| Component | States and behaviour |
| --- | --- |
| `ChipGroup` | Selected chip has the accent border. Changing a chip sends a search with the new group. The result list fades out to 60 percent and back in `--t-fast` while loading |
| `HsResultRow` | Hover: border darkens. Selected: accent border and the label “Selected”. The button “Use this” on other rows selects the row |
| `HsDetailPanel` | When the selected code changes the panel fades and moves 4 px up in `--t-base` |
| `CodeReader` | Static. The three parts are always visible |
| `ToolSection` | No collapse. Errors show a red border and the error count in the heading |
| `IncotermPicker` | The explanation under it swaps with a fade in `--t-fast` |
| `PortCombobox` | Opens on focus or typing. Shows up to 20 matches with a spinner row while loading. Arrow keys move, Enter picks, Escape closes |
| `CostBreakdown` | Rows are fixed. The bar next to each row (if the design shows one) is drawn with CSS width from the API lines (line amount divided by total, in the browser only for the bar width, never shown as text). Total row is bold with the accent tint |
| `QuoteCompare` | Shown only when price and total exist. Text from the API markup |
| `EstimatesPanel` | A new item slides in from the top (`--t-base`). Delete asks in a Dialog first |
| `GuideLayout` and `Toc` | Scroll spy: the active item gets the accent marker; the marker moves in `--ease-move` `--t-base`. A click scrolls smoothly (`scroll-behavior` off when reduced motion) and moves focus to the section heading |
| `Accordion` (FAQ, help) | Open in `--t-open` with `--ease-out`, close in `--t-close` with `--ease-in`. Only one item open per group on phones, many on desktop. The question is a button with `aria-expanded` |
| `FeedbackBar` | After a click the buttons are replaced by “Thank you” (fade). After No the comment box opens in `--t-base`. Sending shows a spinner in the button |
| `CurrencyMenu` | Popover opens in `--t-fast`. The check mark moves to the new currency at once. Prices on the page change without a reload |
| `CookieNotice` | Slides up in `--t-open`, hides in `--t-close`. It does not cover the footer links on phones (the page gets bottom padding while it shows) |
| `SupportForm` | Submit button shows a spinner and is disabled. On success the form is replaced by the confirmation card (fade) |
| `FileDrop` | Dragging over turns the border to the accent. Each file shows a progress bar and a remove button |
| `Skeleton` | A soft shimmer. No shimmer under reduced motion |
| `Dialog` | Fade and scale from 0.98 in `--t-open`. Focus goes to the first field or the safe button, and returns to the trigger on close |
| Toasts | Slide in from the bottom right (bottom on phones), stay 5 seconds, errors stay until closed |

## 5. Calculator and HS finder flows step by step

### 5.1 Landed cost calculator

All logic sits in one hook `useLandedCost()` in `lib/hooks/useLandedCost.svelte.ts` (Svelte 5 runes). The page and its parts only read it.

**State shape**

| Field | Type | Notes |
| --- | --- | --- |
| `productName`, `hsCode` | string | `hsCode` is 6 digits without a dot. The field shows `1006.30` |
| `quantity`, `unit` | string, unit code | Strings, never numbers |
| `price`, `priceCurrency` | string, currency |  |
| `incoterm` | code | Default `FOB` |
| `originPort`, `destinationPort` | port object (code, name, country\_code) or null | Chosen from the combobox |
| `containerType`, `containers` | code, string |  |
| `freight`, `freightCurrency`, `freightMode` | string, currency, `total` or `per_container` | Currency follows the price currency until the user changes it |
| `insurancePct` | string | Starts at `0.3`, labelled “default” |
| `localCharges`, `localCurrency` | string, currency |  |
| `dutyPct`, `taxPct` | string or null | Null means “use the tariff”. A typed value is an override |
| `includedTransport` | string or null | Shown only when the answer says the destination uses the FOB basis |
| `showIn` | currency | Defaults to the saved display currency or the price currency |
| `status` | `idle`, `loading`, `ready`, `error` | From Svelte Query |
| `result` | API answer or null | Kept while a new request runs |

**Steps**

1. The route loads in `+page.server.ts`: `GET /tools/landed-cost/options`, and `GET /hs/{code}` if `?hs=` is present. The first HTML already has the form and the explanation text.
2. Defaults: unit `MT`, price currency `USD`, incoterm `FOB`, show in the saved display currency if signed in. Nothing else is guessed.
3. The Incoterm rule from `options` decides which fields are active. A term where the seller pays freight disables the freight field with the text “Included in the supplier price with {term}”. The same for insurance. For DDP the local charges, duty and tax rows are replaced by “Included in the supplier price”.
4. A `$derived` value `payload` is built from the state. It is `null` until the required fields pass the Zod schema of section 7 (quantity, unit, price, incoterm, destination port, show in).
5. When `payload` changes, wait 400 ms, then call `POST /tools/landed-cost/calculate` through Svelte Query with an `AbortSignal`. A newer payload cancels the older request. `placeholderData` keeps the old result on screen (dimmed) until the new one arrives.
6. On success show the total, the per unit price, the breakdown lines (labels come from a local map of `key` to text, section 8.2), the customs value line, and the checked dates. Show a text for every warning code (table in section 9).
7. The duty and tax inputs show the rate used as a placeholder (`rate_pct` of the lines). When the user types a value, it is sent as an override and the input gets a “Reset to tariff” link.
8. If the answer has `containers`, show “4 containers needed” under the container field and offer “Use this number” when the freight mode is `per_container`.
9. The box “Compare with your quotes” is shown when the answer has `per_unit` and `markup_pct`. Its text: “Your supplier price is {price} per {unit}. The real cost to you is {markup} percent higher once freight, duty and tax are added.” If the markup is 0 show nothing.
10. **Save estimate.** A visitor sees the sign in overlay (OvSignInGate) and stays on the page; the inputs stay in memory. A signed in user opens a small dialog for the name and sends `POST /me/landed-cost-estimates` with the same payload. On success the panel is refetched and a toast says “Estimate saved”.
11. **Open an estimate.** Fill the state from `inputs`, show the saved `result`, and show a banner “Saved on {date}. Rates from {fx day}.” with the button “Calculate again”. The first edit removes the banner and starts live calculation.
12. **Post an RFQ with these numbers.** Send `POST /tools/prefills` with product name, HS code, quantity, unit, incoterm, destination country, price and currency. On success go to `/rfqs/new?prefill={token}`. The RFQ page handles sign in.
13. **Reset** clears the state to the defaults of step 2 after a confirmation if more than 3 fields are filled.

The calculator never writes inputs to the address, storage or analytics. Closing the tab loses them (this is stated in the help text of the page).

### 5.2 HS code finder

The state lives in the address so a result can be shared: `?q=`, `?group=`, `?country=`, `?code=`. Only these four values. No other state is stored.

1. The route loads in `+page.server.ts`: the groups (`/hs/groups`), the supported countries (`/tariffs/countries`), and, when `q` is present, the first search. With `?code=` it also loads the detail. A shared link therefore opens with the same results.
2. Destination default: the country of the signed in company when it is supported, else the first country of the API list. The choice is kept in the address.
3. Typing in the search box waits 250 ms, needs at least 2 characters, and then calls `GET /hs/search`. Changing a chip or the destination calls it again. The address is updated with `replaceState`.
4. An empty box shows the chips and the text “Search a product in everyday words” with 3 example searches (rice, jeans, surgical scissors) as buttons.
5. The heading “5 matching codes” and “Showing results for ...” use `total` and the typed text.
6. Selecting a row sets `?code=` with `pushState` and loads `GET /hs/{code}`. The detail panel shows: the code reader (chapter, heading, subheading from `parts`), plain words, typical duty per country (list from `duties`, each with its checked date), documents usually needed, checks often done, and the buttons.
7. “Use in landed cost” goes to `/tools/landed-cost?hs={code}`. “Use in a new RFQ” calls `POST /tools/prefills` with the HS code and opens `/rfqs/new?prefill={token}`.
8. A code without plain words shows only the official description and the line “No plain explanation yet”.
9. The three “Why an HS code matters” cards and the questions at the bottom are static text.

### 5.3 HS picker overlay (inside the calculator)

1. Opens from the “Find HS code” link and from the field’s search icon. Focus goes to the search box.
2. Typing waits 250 ms and calls `GET /hs/suggest` (top 5). Rows show code and description. Arrow keys and Enter select.
3. “Use {code}” fills `hsCode`, closes the overlay, and loads the explanation “What this code means” with `GET /hs/{code}`.
4. If the destination is set, the explanation also shows the duty and its date.

## 6. Data layer

The client is generated from the backend OpenAPI file (`lib/api/client.ts`). Write one small file per area in `lib/api/` (`tools.ts`, `hs.ts`, `help.ts`, `support.ts`, `estimates.ts`, `site.ts`) that wraps the client and returns typed data or throws `ApiError` (with `code`, `message`, `fieldErrors`, `requestId`). No component calls `fetch` directly.

**Loaded on the server (`+page.server.ts` or `+layout.server.ts`)**

| Route | Calls | Notes |
| --- | --- | --- |
| Root layout | `GET /public/site-config`, `GET /public/fx-rates` | Cached in the SvelteKit server for 60 seconds. Also reads the cookies `sd_consent` and `sd_pref`, and the saved display currency of a signed in user |
| `/tools/hs-code-finder` | `/hs/groups`, `/tariffs/countries`, `/hs/search` if `q`, `/hs/{code}` if `code` | A bad code in the address shows the finder with a message, not an error page |
| `/tools/landed-cost` | `/tools/landed-cost/options`, `/hs/{code}` if `hs` |  |
| `/guides/incoterms` | `/public/incoterms` | The matrix and the 11 term cards come from the API. The explaining text is static |
| `/guides/glossary` | `/public/glossary` | Whole list (about 60 terms). The letter bar and search work in the browser on this list |
| Other guides | none | Only the root layout data (dispute days, review date) |
| `/faqs` | `/public/faqs` | All 4 topics at once |
| `/help` | `/public/help/topics` |  |
| `/help/topics/[topic]` | `/public/help/topics` | Filter in the server. Unknown topic is a 404 |
| `/help/articles/[slug]` | `/public/help/articles/{slug}` | A 404 from the API is a 404 page |
| `/contact` | none | Query values are checked in the page |

The HTML of these pages is sent with `Cache-Control: no-cache`. The API sends its own cache headers and the SvelteKit server respects them for server calls.

**Loaded in the browser (Svelte Query)**

| Key | Call | Rules |
| --- | --- | --- |
| `['hs','search',{q,group,country}]` | `GET /public/hs/search` | `staleTime` 5 minutes. `placeholderData` keeps the old list while loading |
| `['hs','suggest',q]` | `GET /public/hs/suggest` | `staleTime` 5 minutes |
| `['hs','detail',code,country]` | `GET /public/hs/{code}` | `staleTime` 1 hour |
| `['ports',kind,q]` | `GET /public/ports` | `staleTime` 1 hour |
| `['landed','calc',payloadHash]` | `POST /tools/landed-cost/calculate` | `staleTime` 0, `gcTime` 60 seconds, `retry` 1, an `AbortSignal` on every call. Not stored anywhere else |
| `['estimates']` | `GET /me/landed-cost-estimates` | Only when signed in. Refetch on window focus |
| `['help','search',q]` | `GET /public/help/search` | `staleTime` 5 minutes |

**Mutations**

| Action | Call | After success |
| --- | --- | --- |
| Save estimate | `POST /me/landed-cost-estimates` | Invalidate `['estimates']`, toast |
| Delete estimate | `DELETE /me/landed-cost-estimates/{id}` | Remove from the cache, toast |
| Make prefill | `POST /public/tools/prefills` | Navigate to the RFQ page with the token |
| Upload attachment | `POST /public/support/attachments` | Keep the `attachment_id` in the form state |
| Create ticket | `POST /public/support/tickets` (through the form action, with `Idempotency-Key`) | Show the confirmation card with the reference |
| Send feedback | `POST /public/feedback` | Show thank you |
| Save display currency | `PUT /me/preferences` | Update the layout data |
| Save consent | `PUT /me/consent` | None. Failure is silent (the cookie is the source for the page) |

**Rules**

1. Money is always a string. Use `formatMoney(amount, currency)` for text. Do not call `parseFloat` on amounts.
2. One exception: `convertForDisplay(amount, from, to)` in `lib/utils/fx.ts` converts marketplace prices for the currency menu. It uses the rates of `useFx()` and plain number maths, rounds to the currency decimals and always shows the text with a leading “about” sign. It is never used in the calculator, invoices, orders or payments.
3. Rates and tariffs always travel with their dates. Types in `lib/types/` keep `checked_on` and `day` as required fields so you cannot forget them.
4. Every call goes through the typed wrapper that maps errors: `field_errors` to form fields, `request_id` to the error text, `RATE_LIMITED` to a message with the wait time from `Retry-After`.
5. Public data is never mixed with signed in data in one query key. Estimates and preferences keys include the user id.
6. No server events in this module. Do not subscribe to the live stream here.
7. The SvelteKit server cache for site config and rates holds only these two answers. Do not cache anything else on the server.

## 7. Forms and validation

The rules repeat the backend (section 10 there). The browser checks for comfort; the server decides. Show an error only after the field was touched or the user pressed a button. Keep the order: label, input, hint, error.

### 7.1 Calculator (live, not a normal form)

Use Zod with `safeParse` inside a `$derived`. The schema lives in `lib/schemas/landedCost.ts`. The `MoneyField` input is a text input with `inputmode="decimal"`. It accepts digits and one separator (a comma becomes a dot), removes spaces, and blocks more than 12 integer digits or 4 decimals while typing. It never reformats the value while typing.

| Field | Rule | Message |
| --- | --- | --- |
| Product name | Optional, up to 120 characters | “Use up to 120 characters” |
| HS code | Optional. After removing dots and spaces exactly 6 digits | “An HS code has 6 digits, like 1006.30” |
| Quantity | Above 0, up to 1,000,000,000, up to 4 decimals | “Enter a quantity above 0” |
| Unit | Required, from the list | “Choose a unit” |
| Price per unit | Above 0, up to 12 digits and 4 decimals | “Enter a price above 0” |
| Incoterm | Required | “Choose a trade term” |
| Destination port | Required | “Choose where the goods arrive” |
| Origin port | Optional | none |
| Containers | Whole number 1 to 10,000 | “Enter a whole number” |
| Freight, local charges | 0 or more | “Enter 0 or more” |
| Insurance | 0 to 5 | “Use a number from 0 to 5” |
| Duty rate | 0 to 200 | “Use a number from 0 to 200” |
| VAT or tax rate | 0 to 100 | “Use a number from 0 to 100” |
| Included transport | 0 up to the goods amount | “This cannot be more than the goods” |

When the server returns field errors (path like `unit_price.amount`) show them under the matching input. Map each path to the input with a small table in `landedCost.ts`.

### 7.2 Search boxes (HS finder, picker, help, glossary)

| Rule | Detail |
| --- | --- |
| Length | 2 to 80 characters after trimming. Below 2 nothing is sent and the hint “Type at least 2 letters” shows |
| Characters | Any text. The input has `maxlength="80"` |
| Submit | Enter runs the search at once and skips the wait |
| Clear | A clear button empties the box and the address value |

### 7.3 Contact form

Built with sveltekit-superforms (server action `?/send`) and Zod in `lib/schemas/support.ts`.

| Field | Rule | Message |
| --- | --- | --- |
| Your name | 2 to 80 characters | “Enter your name” |
| Email | Valid address, up to 254 characters | “Enter a valid email address” |
| Topic | One of the 8 topics: Account, RFQ, Order, Payment, Verification, Invoice, Something is broken, Other | “Choose a topic” |
| Order or RFQ number | Optional, up to 40 characters, letters, digits, space, dash, slash, underscore | “Use letters and numbers only” |
| Message | 10 to 4,000 characters, with a counter after 3,500 | “Write at least 10 characters” |
| Attachments | Optional, up to 5 files, 10 MB each, 25 MB together. Types: PDF, PNG, JPEG, WebP, DOCX, XLSX, TXT, CSV | “This file type is not allowed”, “This file is larger than 10 MB”, “You can add up to 5 files” |
| Hidden field `website` | Must stay empty. Placed off screen with CSS, `aria-hidden`, `tabindex="-1"`, `autocomplete="off"` | none |
| Hidden `form_started_at` | Set once when the form is shown | none |
| Hidden `idempotency_key` | Made once per form view with `useIdempotencyKey` | none |

**Prefill from the address.** `/contact?topic=order&ref=ORD-2026-0042&error=req_8f2c1` fills the topic, the reference and the error reference. Each value is checked with the same rule and ignored if it fails. The error page link adds `error` with the request id. A signed in user also gets name and email filled (editable).

**Text under the message field:** “Do not send passwords or full card numbers.”

**Submit steps**

1. Files are uploaded one by one as soon as they are chosen (`POST /support/attachments`). Each shows a progress bar, a size and a remove button. Submit is disabled while an upload runs.
2. Press Send. The action posts the form with the attachment ids.
3. Success shows the confirmation card: “We received your message”, the reference (for example SUP-2026-000123) with a Copy button, and the reply time text from `site-config`. A second text says that a confirmation email was sent if the address is valid.
4. Failure: field errors go under their fields, other errors show a banner with the request id. Files stay attached so the user can press Send again (same idempotency key).

### 7.4 Small forms

| Form | Rule |
| --- | --- |
| Feedback comment | 1 to 500 characters. Send is disabled when empty |
| Estimate name | 1 to 80 characters. Default suggestion: product name and destination, for example “Rice to Jebel Ali” |
| Delete estimate | A confirm dialog with the name of the estimate |

## 8. Page by page

Every page has four states: **loading** (skeleton of the final size), **empty**, **error** (banner with `request_id` and a Try again button) and **ready**. A page opened with JavaScript off still shows its text, because the server renders it.

**Anatomy of a guide page** (used by 8.3 to 8.8)

| Part | Behaviour |
| --- | --- |
| Breadcrumb | Home, Guides, page name. Last item is plain text with `aria-current="page"` |
| Title and lead | One `h1`. The lead is one or two sentences |
| Review line | “Last reviewed {date}” from `guides_reviewed_on`, and “A simplified guide, not legal advice” |
| “On this page” | A list of anchors, one per `h2`. Desktop: sticky in the left column. Phone: a collapsed block above the text that opens with a button |
| Sections | Each `h2` has an id `s-1`, `s-2` and a number badge as in the design |
| Feedback bar | At the end of the content (section 4) |
| Keep reading | Three cards that link to other guides |
| Call to action | The coloured block at the end with one or two buttons |

### 8.1 HS code finder (`/tools/hs-code-finder`)

- **Top:** breadcrumb, title, lead, search box with button, destination dropdown (design addition), chips from `/hs/groups` with “All” first.
- **Results column:** heading “{total} matching codes” and “Showing results for "{q}"”. Each `HsResultRow`: code (`1006.30`), name, plain words or examples, the duty chip “Duty 5%” for the chosen destination (hidden when the API has no rate; then the chip says “Ask your customs agent”), and the button “Use this” or the label “Selected”.
- **Detail column:** `CodeReader`, then “Selected code” with plain words, “Typical duty” as a list “5% in UAE (checked 1 Dec 2026)” for each country, “Usually needed” and “Often checked” lists, buttons “Use in landed cost” and “Use in a new RFQ”.
- **Below:** the line “The first 6 digits are the same in every country ...” with the edition from `site-config` (`editions.hs`), the three cards “Why an HS code matters”, and the three common questions (Accordion).
- **States:** no search yet (examples), loading (3 skeleton rows), empty (“No codes found. Try a simpler word like rice or cotton”, with the group chips still active), error (banner). A code in the address that does not exist shows “We could not find that code” above the normal page.

### 8.2 Landed cost calculator (`/tools/landed-cost`)

- **Layout:** a form column with three numbered cards (Product and price, Shipping, Duty and tax) and a sticky result column on desktop. On phones the result is below the form with a sticky bottom bar that shows the total and a button “See breakdown”.
- **Card 1:** product name, HS code with “Find HS code” link, the read only group label, quantity, unit, price per unit with the currency select and “/ {unit}”.
- **Card 2:** Incoterm picker (code, name, and the explanation text under it from `summary`), container select, origin port, destination port, freight (amount, currency, total or per container), insurance percent with its hint “Of goods plus freight”, local charges (amount, currency).
- **Card 3:** duty rate and VAT rate (placeholders from the tariff, “Reset to tariff” when changed), valuation basis shown as text (“CIF” or “FOB” from the answer), “Show in” currency select.
- **Result card:** total in big type with the currency, “{per unit} per {unit} delivered to {destination port name}”, the compare box, the breakdown, the “How we calculated this” box, the date line “Duty rates checked {date}. Exchange rates of {day}”, buttons “Post an RFQ with these numbers” and “Save estimate”, and the line “Estimates only. Duty, tax and freight change. Confirm with your customs agent.”
- **Breakdown labels** (in `landedCost.ts`, keyed by line `key`): goods “Goods”, freight “Freight”, insurance “Insurance”, duty “Import duty”, tax uses the API `label` (“VAT”), local “Local charges”. The sub text under each is made from the API fields: “{rate} percent of customs value” and so on. Lines paid by the seller show “Included in the supplier price” and no amount.
- **Estimates panel:** below the result for signed in users (section 3, row 11). A visitor sees one line: “Sign in to save estimates”.
- **Static part:** “How it is calculated” and “Common questions” (Accordion) at the bottom.
- **States:** before the required fields are filled the result card shows “Fill in the quantity, price, term and destination to see the cost”. While loading the numbers dim. On an API error the card shows the message and a Try again button, the form keeps its values. `RATES_REQUIRED` highlights the duty and VAT fields with “We have no rate for this code. Enter it yourself”.

### 8.3 Incoterms guide (`/guides/incoterms`)

Sections: What an Incoterm is (with the version check callout from `incoterms_note` and `editions.incoterms`, and the relay race callout), Who pays for what, The 11 terms in plain words, How to choose, A worked example, Mistakes to avoid.

- The matrix (`IncotermMatrix`) shows the 7 terms of the design (EXW, FCA, FOB, CFR, CIF, DAP, DDP) as rows and the 8 stages as columns, with values from `GET /public/incoterms`. Each cell has the letter S or B, a colour and a `title`. The list of 7 codes is a constant in the guide content file.
- The 11 term cards come from the same call: code, name, summary, “Good for”, and a small “Risk passes: ...” line.
- “How to choose” has four static scenario cards with term pills. Each pill links to the card of that term (`#term-FOB`).
- The worked example is a static table with the label “Example numbers, not a quote”.
- Links at the end go to the calculator, shipping guide and documents guide.

### 8.4 Shipping and customs (`/guides/shipping-customs`)

Sections: Choosing how to ship (sea, air, road and rail table), Containers (table and the FCL or LCL callout), The journey in eight steps (`StepList`), Costs you will see (table), How long it takes (route table and a callout “Times change”), Customs at the border (text and the “Duty versus VAT” callout). All text is static. Tables use `SimpleTable`.

### 8.5 Customs documents (`/guides/customs-documents`)

Sections: Why documents matter, Common shipping documents (table), Inside a commercial invoice, Match every detail, Country notes.

- “Inside a commercial invoice” is the component `AnnotatedInvoice`: a drawn sample invoice (HTML and CSS, not an image) with numbered markers 1 to 7, and a legend list next to it. On phones the legend goes below. The sample data is static and labelled “Sample”.
- “Match every detail” has two lists side by side (why shipments get held, how to avoid it).
- Country notes is a table with four rows. A callout says “Rules change. Ask your customs agent for the current list” and “Not legal advice”.
- The end block links to the order page (“Open order documents”, `/orders`).

### 8.6 Trade glossary (`/guides/glossary`)

- A search box and a letter bar (A to Z). Letters with no term are disabled. The list is grouped by letter with sticky letter headings.
- Each term shows the term, “Also called {aliases}” if any, the definition, and “Related” links to other terms.
- Search runs in the browser on the loaded list (term, aliases, definition), waits 150 ms, and highlights matches. Empty state: “No terms match. Try the help centre” with a link.
- Each term has the id `term-{slug}`. The address `#term-fob` and `?term=lc` scroll to the term and focus it. An alias opens its main term.

### 8.7 How it works, Trade assurance, Safety and disputes

| Page | Content and data |
| --- | --- |
| `/how-it-works` | Importers tab and exporters tab as two sections, each with 5 step cards (title, text, “You do”, “You get”). A timeline table labelled “Example”. Four “Money and safety” cards. Buttons “Post an RFQ” and “Open a store”. Use the corrected texts of section 3 (rows 4 and 5). Verification time reads “{min} to {max} working days” from `site-config` |
| `/trade-assurance` | Three “What is covered” cards, the “Clear boundaries” table (Saudaro does, Saudaro does not), four payment steps, the callout “Why this is safer”, four steps “If something goes wrong” with “{dispute\_review\_days} working days”, the callout “Act early” with “{dispute\_open\_days} days”, and links to safer deals |
| `/safety-disputes` | Four trick cards (what it is, how to stay safe), the check list and the red flag list, four dispute steps with “{dispute\_reply\_days} working days” for the reply, the evidence table, the callout “Talk first” |

If `site-config` is not available, these pages replace each number with the words “a few” so the text still reads well. Never fall back to typed numbers.

### 8.8 FAQs (`/faqs`)

- Left column: topic list (Buyers, Sellers, Payments, Shipping and documents, Trade glossary) as anchor links with scroll spy. The last one links to the glossary page.
- Content: one `h2` per topic with a Bits UI Accordion of questions. Answers are plain text with the inline links of the API.
- A deep link `#payments` scrolls to the topic. `?q=` is not supported here.
- At the bottom the card “Did not find your answer?” with buttons to the help centre and contact page, and the reply time text from `site-config`.

### 8.9 Help centre

**Hub (`/help`).** Hero with title and search box (design addition if the board has none). “Start here” two tiles: “I want to buy” and “I want to sell” (they set `?for=buyer` or `?for=seller` and show only topics whose audience matches). Eight topic cards, each with its icon, up to 4 article links and “All articles”. The guides row (4 cards). The “Still need help?” card with the WhatsApp and Contact buttons from `site-config`.

**Search.** Typing in the hero box (2 characters or more, 250 ms) opens a result list under the box with up to 6 hits: a small label (Article, FAQ, Term), the title and the snippet. The snippet comes with match markers from the API (the characters `[[` and `]]`; confirm in the OpenAPI file). Split the text on them and draw matches in a `mark` element. Never insert HTML. Enter opens `/help?q=...` with the full list. No result: “No results. Try fewer words or contact support” and the Contact button.

**Topic page (`/help/topics/[topic]`).** Breadcrumb, topic title and blurb, a list of articles (title and summary), and a side list of the other topics.

**Article page (`/help/articles/[slug]`).** Breadcrumb, title, line with the topic and “Reviewed {date}”, the article drawn by `ArticleBlocks`, “Related articles”, the feedback bar (`page_key` is `help:{slug}`), and the contact card.

`ArticleBlocks` draws: `heading` (level 2 or 3 as `h2` or `h3` with an anchor id), `paragraph`, `list`, `callout` (info, tip, warning, each with an icon and a text label), `table` (`SimpleTable`). Inline parts: text, strong, em, link (an `a`; `external: true` adds `target="_blank"` and `rel="noopener noreferrer"` and a small icon). An unknown block type is skipped and reported to the error reporter.

### 8.10 Contact support (`/contact`)

- Form card on the left (section 7.3) and three contact cards on the right: WhatsApp (link `https://wa.me/{digits}`), Email (`mailto:`), Phone (`tel:`), each with its hours text, all from `site-config`. If a value is empty the card is hidden.
- After success the form card turns into the confirmation card. The right cards stay.
- States: loading (skeleton), submitting, success, error banner. Rate limit (`RATE_LIMITED`): “Too many messages. Try again in {minutes} minutes or use WhatsApp.”

### 8.11 Currency menu and cookie notice

**Currency menu** (in the header). A button with the current code. The popover lists the 8 currencies (code and name) with a check mark, the text “Rates are indicative. Deals, invoices and payments always use the currency agreed in the deal.” and, for visitors, the line “Sign in to save a default”. Choosing a currency: set the page state at once, set the cookie `sd_pref` only if consent is `all`, and call `PUT /me/preferences` if signed in. Prices on marketplace pages show the converted amount with “about” and the original currency beside it (a one line change in the Module 2 price component, which must read `useDisplayCurrency()`). The popover text shows the rates date from `fx.day`, and “Rates may be out of date” if the API says `stale`.

**Cookie notice.** Shown on the first visit and whenever the stored version differs from `cookie_notice_version`. Buttons “Only essential” and “Accept all”. Both write the cookie `sd_consent` (value `v1:essential` or `v1:all`, `Path=/`, `Secure`, `SameSite=Lax`, 1 year) through a small SvelteKit endpoint (`/api/consent`), then hide the notice. A signed in user also calls `PUT /me/consent`. The footer link “Cookies” reopens the notice. “Only essential” also deletes `sd_pref`.

### 8.12 Error and not found pages

`src/routes/+error.svelte` shows the same header and footer as the site.

| Status | Title and text | Buttons |
| --- | --- | --- |
| 404 | “Page not found. The page you are looking for may have moved or no longer exists.” | Go to home, Browse products |
| 403 | “You cannot open this page” | Go to home, Sign in |
| 429 | “Too many requests. Try again in a moment.” | Try again |
| 500 and others | “Something went wrong. We could not load this page. Try again, and if it keeps happening, contact support.” | Try again (reloads the data), Contact support (`/contact?topic=bug&error={request_id}`) |

Show the status number big, and the request id in small grey text when there is one. The page must work when the API is down: the root layout catches errors of `site-config` and rates, uses empty values, and hides the currency menu and the contact cards.

## 9. Edge cases and error handling

Build every row. A junior developer should tick each one off in the pull request.

**Error codes and what the user sees**

| Code | Where | Message and behaviour |
| --- | --- | --- |
| `VALIDATION_ERROR` | Any form | Show each `field_errors` message under its field. Focus the first one. Other text goes in a banner |
| `HS_NOT_FOUND` | HS detail, calculator | Finder: “We could not find that code”. Calculator: error under the HS field “This code is not in our list. Check the digits” |
| `SEARCH_QUERY_INVALID` | Search | Show the hint “Type at least 2 letters” and do not retry |
| `RATES_REQUIRED` | Calculator | Highlight duty and tax fields: “We have no rate for this code and country. Enter it yourself”. The rest of the form stays as it is |
| `FX_UNAVAILABLE` | Calculator, currency menu | Calculator: “Exchange rates are not available now. Try again later” (same currency calculations still work if all fields use one currency and `show_in` is the same: the server decides). Menu: hidden |
| `PREFILL_EXPIRED` | RFQ page (Module 2) | Not handled here. The calculator only creates the token |
| `ESTIMATE_LIMIT` | Save estimate | Dialog text: “You have 50 saved estimates. Delete one to save a new one” with a link to the panel |
| `ATTACHMENT_INVALID` | Contact form | Under that file: the server message, plus a remove button |
| `ATTACHMENT_LIMIT` | Contact form | “You can add up to 5 files and 25 MB” |
| `RATE_LIMITED` | Any call | Toast “Too many requests. Try again in {n} seconds” (from `Retry-After`). Search and calculator pause automatic calls until then |
| `UNAUTHENTICATED` | Save estimate, estimates panel, preferences | Open the sign in overlay and retry once after sign in |
| `FORBIDDEN` | Save estimate by a viewer | “Your role cannot save estimates. Ask an admin” (the button is already hidden, this is a safety net) |
| `NOT_FOUND` | Help article, estimate | Article: the 404 page with a link to the help hub. Estimate: remove it from the list and toast “This estimate no longer exists” |
| `IDEMPOTENCY_CONFLICT` | Ticket | Treat as success if the same key was used; show the stored reference |
| Network failure | Any call | Banner “You seem to be offline” and a Try again button. Keep the form values |
| `INTERNAL` | Any call | Generic message with the `request_id` |

**Calculator warning texts** (one line each, in a list under the total, `role="status"`)

| Warning | Text |
| --- | --- |
| `LINE_INCLUDED_IN_PRICE` | “{Freight or insurance} is already in the supplier price with {term}, so it is not added” |
| `DUTY_OVERRIDDEN` | “You are using your own duty rate” |
| `TAX_OVERRIDDEN` | “You are using your own tax rate” |
| `FOB_BASIS_ESTIMATE` | “{Country} values goods without freight. Enter the freight and insurance already in the price for a closer estimate” |
| `RATES_STALE` | “Duty rates were last checked on {date}. Confirm with your customs agent” |
| `FX_STALE` | “Exchange rates are more than 3 days old” |

**Who sees what**

| Control | Visitor | Viewer | Sales, admin, owner |
| --- | --- | --- | --- |
| Both tools, guides, help, FAQs, contact | Yes | Yes | Yes |
| Save estimate | Hidden, sign in line | Hidden | Yes |
| Estimates list and open | Hidden | Yes (read only) | Yes |
| Delete estimate | Hidden | Hidden | Creator or admin or owner |
| Currency default saved | Cookie only with consent | Yes | Yes |

Hiding is for comfort only. The API decides.

**Edge cases to handle**

| Situation | What to do |
| --- | --- |
| Typing fast in the calculator | Abort older requests. Show only the newest answer |
| Unit changed from MT to kg | Do not convert the price or quantity. Show the hint “Check your price per {unit}” |
| Price currency changed | Freight and local currency follow it until the user changed them |
| Seller pays freight (CIF) but a freight value is typed | Keep the value in the field, grey it, and show the included text. It is ignored |
| Totals with very large numbers | Use `font-variant-numeric: tabular-nums`, `overflow-wrap: anywhere`, and let the big number shrink with `clamp()` |
| JPY or other 0 decimal currency | `formatMoney` handles it. Inputs allow decimals only if the currency has them |
| Opening a saved estimate whose HS code was removed | Show the saved result. When the user edits, `HS_NOT_FOUND` shows under the field |
| The destination port has no country data | The API asks for rates (`RATES_REQUIRED`). Do not guess |
| Sign in expires while saving | Sign in overlay, then retry once |
| Clipboard blocked (copy reference) | Show the reference in a selectable box |
| A search answer arrives after the user typed something newer | Ignore it (query keys handle this) |
| `?code=` or `?hs=` is not 6 digits | Ignore the value |
| Glossary or FAQ deep link does not exist | Open the page at the top. No error |
| Help article was retired | The 404 page with a link to search |
| Visitor opens a guide without JavaScript | Text and tables are all in the HTML. Accordions are rendered as `details` elements and enhanced when JavaScript runs |
| Cookies are blocked | The notice shows again on each page load but only once per page view. The site still works |
| API is down on a guide page | The page still renders (guides are static), the dispute and review numbers show “a few”, the contact cards hide |
| Very long names or text in the contact form | Counter and limit. Never cut text silently |
| Names in Arabic or other scripts | Text fields use `dir="auto"` |
| Dates | Calendar dates are strings. Format them with `Intl.DateTimeFormat` using `timeZone: 'UTC'`, never with the local time zone |
| Two tabs | Each tab keeps its own calculator state. Nothing is shared |
| Print | Not supported in version 1. The browser print view must still show the text without the header bars |

## 10. Routing, SEO, sitemap and cookies

This module owns the public marketing and help pages, so search engines matter. Everything below is done in the SvelteKit server.

**Routes and indexing**

| Route | Indexed | Notes |
| --- | --- | --- |
| `/tools/hs-code-finder` | Yes (without query) | With `q`, `group`, `country` or `code` in the address send `noindex,follow` and a canonical link to the plain page |
| `/tools/landed-cost` | Yes (without query) | With `hs` send `noindex,follow` and the plain canonical |
| `/guides/*`, `/how-it-works`, `/trade-assurance`, `/safety-disputes`, `/faqs` | Yes | Unique title and description for each |
| `/help` | Yes | With `q` or `for` send `noindex,follow` |
| `/help/topics/[topic]`, `/help/articles/[slug]` | Yes | Article title and summary become the page title and description |
| `/contact` | Yes | With query values send `noindex` |
| Error pages | No | The status code already keeps them out |

**Page head.** Each page sets in `<svelte:head>`: `title` as “{Page} · Saudaro”, `meta description` (140 to 160 characters), canonical absolute address, Open Graph title, description and the default image. Keep titles and descriptions in the guide content files or the API data, not inside components.

**No structured data in version 1.** Do not add JSON-LD. This keeps the rule “never use `{@html}`” without an exception.

**Sitemap and robots**

1. `src/routes/sitemap.xml/+server.ts` builds the sitemap from a constant list of static routes and `GET /public/content-index` (help articles, topics, terms). Dates come from the index (`lastmod`). Cache for 1 hour. Maximum 5,000 addresses.
2. `src/routes/robots.txt/+server.ts` allows public pages, blocks the signed in areas and `/api/`, and links to the sitemap.
3. Glossary terms are anchors on one page. They are not listed as separate addresses.

**Navigation**

- The header “Resources” menu and the footer lists (from the design) link to these routes. The breadcrumb link “Guides” goes to `/help#guides` because there is no guides index board.
- The current page gets `aria-current="page"` in menus.
- Links from other modules: the RFQ form Incoterm help links to `/guides/incoterms#term-{code}`; the product and RFQ pages link to the HS finder; the order documents page links to `/guides/customs-documents`.

**Deep links.** `/guides/incoterms#term-FOB`, `/guides/glossary#term-fob`, `/guides/glossary?term=lc`, `/faqs#payments`, `/help/articles/{slug}#heading-id`. A deep link scrolls after the content is drawn and moves focus to the target heading.

**Cookies**

| Cookie | Set by | Content and rules |
| --- | --- | --- |
| `sd_session` and friends | Module 1 | Signed in session. Essential |
| `sd_consent` | Frontend server | `v1:essential` or `v1:all`. 1 year, `Secure`, `SameSite=Lax`, not httpOnly (the notice reads it) |
| `sd_pref` | Frontend server | The display currency code only. Set only when consent is `all`. 1 year |

No other cookie is allowed. The helper `hasConsent('all')` in `lib/utils/consent.ts` is the only way to check. Add a test that scans the response headers of every route and fails if an unknown cookie is set.

**Caching headers.** Page HTML: `Cache-Control: no-cache`. Static assets: the SvelteKit defaults (immutable, hashed names). The sitemap and robots: 1 hour.

**Analytics.** None in the browser in this module. Tool and guide counts are made by the API.

## 11. Responsive behaviour

Breakpoints are the Module 1 ones: phone up to 560 px, tablet 561 to 820, small laptop 821 to 1024, desktop above. Build phone first. Test at 360, 390, 768, 1024 and 1440 px wide and with text zoom at 200 percent.

| Area | Phone | Tablet | Desktop |
| --- | --- | --- | --- |
| Guide layout | One column. “On this page” is a collapsed block above the text | One column with the block open | Two columns: sticky contents (240 px) and the text (max 720 px) |
| Comparison tables | Scroll sideways inside their box with a fade at the edge and the first column sticky | Same if wider than the box | Full width |
| Incoterm matrix | Scrolls sideways. Row names (terms) stay sticky | Full | Full |
| Term cards (11) | One column | Two columns | Three columns |
| Step lists | Vertical with the number on the left | Same | Same (or two columns for 8 steps) |
| HS finder | One column: search, destination, chips (scroll sideways), results, then the detail as a bottom sheet that opens when a row is selected | Two columns 55 and 45 percent | Two columns, detail sticky |
| Calculator | One column. Result below the form. A sticky bottom bar shows the total and a button that scrolls to the breakdown | One column, result under the form | Form (60 percent) and sticky result (40 percent) |
| HS picker overlay | Full screen sheet | Centered dialog 560 px | Centered dialog 560 px |
| Estimates panel | Cards (name, date, total, buttons) | Table | Table |
| FAQ | Topic list becomes a horizontally scrolling chip row above the accordions | Left list 200 px | Left list 240 px |
| Glossary | Letter bar scrolls sideways and sticks under the header | Same | Letters in a sticky left column |
| Help hub | Topic cards in one column, guides row scrolls sideways | Two columns | Three or four columns |
| Contact | Form first, contact cards after it | Two columns | Form 60 percent, cards 40 percent |
| Currency menu | A bottom sheet | Popover | Popover |
| Cookie notice | Fixed to the bottom, full width, buttons stacked | Same | A bar with the buttons on the right |
| Error pages | Centered, buttons stacked | Centered | Centered |

**Rules**

1. No horizontal scroll at 360 px except inside tables, the chip rows and the letter bar.
2. Touch targets are at least 44 by 44 px with at least 8 px between them.
3. Inputs use a 16 px font so iOS does not zoom. Use `inputmode="decimal"` for amounts, `inputmode="search"` and `enterkeyhint="search"` for search boxes, `autocomplete="name"` and `autocomplete="email"` in the contact form.
4. Bottom sheets stay above the keyboard. Use `visualViewport` so the primary button stays visible while typing.
5. Use `100dvh`, never `100vh`. Fixed bars respect `env(safe-area-inset-bottom)`.
6. The sticky total bar on phones appears only after the result exists and hides when the keyboard is open.
7. Hover only adds comfort. Tooltips open on focus and tap too.
8. The contact file picker uses the system sheet. Do not force the camera.
9. Long text never relies on a fixed height. Use `min-height`.

## 12. Accessibility, performance and security

**Accessibility (WCAG 2.2 AA)**

| Part | Requirement |
| --- | --- |
| Headings | One `h1` per page, then `h2` and `h3` in order. Guide sections are `section` elements labelled by their heading |
| Table of contents | A `nav` with an accessible name “On this page”. The active item has `aria-current="true"` |
| Tables | Real `table` with `caption` (visually hidden if needed), `th` with `scope`. A scrolling box has `tabindex="0"` and a label |
| Incoterm matrix | Each cell has the text S or B (seller or buyer) and a hidden text such as “Seller pays”. Colour is never the only signal |
| Accordion | Button with `aria-expanded` and `aria-controls`. Works with Enter and Space |
| Chips (HS groups) | A radio group with a visible label “Product group” |
| Search boxes | A visible or hidden label. The results region has `aria-live="polite"` and says “{n} results” after the search |
| Combobox (ports, picker) | Bits UI roles: `combobox`, `listbox`, `option`. The state “Loading” and “No matches” are announced |
| Money fields | Label, hint and error linked by `aria-describedby`. Currency select next to the field has its own label |
| Calculator result | The total is in a region with `aria-live="polite"`, updated only when a new answer arrives (not on each key press). Warnings use `role="status"` |
| Dimmed numbers | Dimming is visual only. Add `aria-busy="true"` on the result while loading |
| Feedback bar | The buttons are a group with a label. The thank you text is a polite live region |
| Contact form | Error summary at the top after a failed submit with links to the fields. The honeypot field is hidden from screen readers |
| File drop | Also a button. Progress as `role="progressbar"`. Each file row has a remove button named “Remove {file name}” |
| Dialogs and sheets | Focus trap, Escape closes, focus returns to the trigger |
| Cookie notice | A region with a label. It does not trap focus and does not hide the page |
| Motion | `prefers-reduced-motion` removes movement (section 4) |
| Contrast | 4.5 to 1 for text, 3 to 1 for large text and icons, in light and dark themes |
| Callouts | Each has an icon and a text label (“Tip”, “Warning”), not only a colour |

Every pull request runs `axe` in Playwright on each changed page at phone and desktop widths and must show no serious violation.

**Performance**

| Topic | Rule |
| --- | --- |
| First load | Public pages send full HTML. LCP under 2.5 s on a mid phone with 4G. Guides under 90 KB of JavaScript (gzip) |
| Chunks | The calculator, the HS finder, the contact form and the help search are separate route chunks. The guides load no tool code |
| Typing | Debounce 250 ms for search, 400 ms for calculate. Abort old requests |
| Lists | The glossary (about 60 terms) and FAQs render all at once. Search results show up to 25 rows. No virtual list is needed |
| Images | Guides use CSS and icons, not pictures. Any image has width and height set |
| Layout shift | Skeletons have the final size. CLS under 0.05 |
| Fonts | Inter as in Module 1, preloaded once, `font-display: swap` |
| Prefetch | Hovering a help topic or article link preloads its data (`data-sveltekit-preload-data="hover"`) |
| Server | The root layout data (site config, rates) is cached in the SvelteKit server for 60 seconds so a page view does not call two APIs every time |

**Security (client side)**

1. Never use `{@html}`. Help text, FAQ answers, glossary text, snippets and messages are drawn as text or by block components. Search snippets are split on the API markers and drawn with `mark` elements.
2. Calculator inputs, results, estimates and ticket texts are not written to `localStorage`, `sessionStorage`, IndexedDB, readable cookies, the address (except the HS code), error reports or analytics.
3. Links from the API are drawn only if they start with `/` or `https://`. External links use `rel="noopener noreferrer"`. The error reporter drops any other link and the content block.
4. The WhatsApp, mail and phone links are built from `site-config` with strict patterns: digits and plus for numbers, a plain address for mail. If a value does not match, hide the card.
5. File uploads: the browser checks type and size only for comfort. Show the server’s answer as the truth. Never read a file’s content in the browser, never create an object URL for it, show only its name and size.
6. The contact form action sends only the fields of the form. The honeypot and time fields are part of the form. Never log the form values.
7. The `/api/consent` endpoint accepts only `essential` or `all` and sets only `sd_consent`. It checks the `Origin` header.
8. The Content Security Policy from Module 1 is unchanged. This module adds no inline scripts, no new hosts and no third party scripts (no analytics, no chat widget, no map).
9. Trust nothing the browser could change: role, company and plan come from the server. Estimates are scoped by the server.
10. The error reporter strips addresses to the path and never sends query values, form values or tokens.

## 13. Project structure, build order, testing and checklists

**Folders added by this module**

| Path | Content |
| --- | --- |
| `src/routes/(public)/tools/` | `hs-code-finder`, `landed-cost` |
| `src/routes/(public)/guides/` | `incoterms`, `shipping-customs`, `customs-documents`, `glossary` |
| `src/routes/(public)/` | `how-it-works`, `trade-assurance`, `safety-disputes`, `faqs`, `contact` |
| `src/routes/(public)/help/` | hub, `topics/[topic]`, `articles/[slug]` |
| `src/routes/api/consent/` | The consent endpoint |
| `src/routes/sitemap.xml/`, `robots.txt/` | Sitemap and robots |
| `src/lib/components/guides/` | `GuideLayout`, `Toc`, `FeedbackBar`, `IncotermMatrix`, `StepList`, `SimpleTable`, `Callout`, `AnnotatedInvoice` |
| `src/lib/components/tools/` | `ToolShell`, `hs/*`, `landed/*` |
| `src/lib/components/help/` | `ArticleBlocks`, `HelpTile`, `TopicCard`, `SearchBox`, `SearchResults` |
| `src/lib/components/support/` | `SupportForm`, `FileDrop`, `ContactCard`, `Confirmation` |
| `src/lib/components/shell/` | `CookieNotice`, `CurrencyMenu`, `ErrorState` |
| `src/lib/content/guides/` | One typed file per guide (text, tables, steps, titles, descriptions) |
| `src/lib/api/` | `tools.ts`, `hs.ts`, `help.ts`, `support.ts`, `estimates.ts`, `site.ts` |
| `src/lib/schemas/` | `landedCost.ts`, `support.ts`, `feedback.ts` |
| `src/lib/hooks/` | `useLandedCost.svelte.ts`, `useSiteConfig.ts`, `useFx.ts`, `useDisplayCurrency.ts` |
| `src/lib/utils/` | `fx.ts` (display conversion), `consent.ts`, `dates.ts`, `ports.ts` |
| `tests/` | Unit, component and Playwright tests |

**Build order (each step is its own pull request)**

1. Shared parts: API wrappers and error mapping, MSW mocks for every route, `useSiteConfig`, `useFx`, date helper, `formatMoney` use, `ErrorState`.
2. Cookie notice, `/api/consent`, consent helper, currency menu and `useDisplayCurrency` (and the one line change in the Module 2 price component).
3. `GuideLayout`, `Toc`, `SimpleTable`, `Callout`, `StepList`, `FeedbackBar`, then the three simple guides: shipping and customs, how it works, trade assurance, safety and disputes.
4. Incoterms guide (`IncotermMatrix`) and customs documents guide (`AnnotatedInvoice`).
5. Glossary and FAQs.
6. Help hub, topic page, article page, `ArticleBlocks`, search.
7. Contact page: form, file drop, confirmation, contact cards, prefill from the address.
8. HS code finder (page, detail, picker overlay).
9. Landed cost calculator: `useLandedCost`, form, result, warnings, compare box.
10. Estimates panel, save, open, delete, prefill to RFQ.
11. SEO: titles, descriptions, canonical, `noindex` rules, sitemap, robots.
12. Responsive pass, accessibility pass, performance pass, security checklist, full end to end.

**Testing plan**

| Level | What to test |
| --- | --- |
| Unit (Vitest) | `formatMoney` for each currency, `MoneyField` input filtering, Zod schemas (pass and fail values), `convertForDisplay`, date formatting in UTC, consent helper, warning and label maps, address value parsing (`?code=`, `?hs=`), snippet marker splitting, link allowlist in `ArticleBlocks` |
| Component (Testing Library and MSW) | `useLandedCost` fires one request after the pause and cancels older ones, field errors from the server land under the right input, DDP hides rows, CIF disables freight, dimmed state while loading, estimates panel for visitor, viewer and sales, contact form validation and the success card, `FeedbackBar` states, accordion keyboard use, `IncotermMatrix` letters, `ArticleBlocks` skips unknown blocks |
| Accessibility (axe) | Every page at phone and desktop widths, with the picker overlay, the currency menu and the cookie notice open |
| End to end (Playwright) | The flows below, on a phone and a desktop viewport |
| Security | After the flows, assert that storage, cache dumps and the address hold no calculator values or ticket text. Scan the response headers of every route for unknown cookies. Assert that no `{@html}` is in `src/` (a lint rule) |
| SEO | Each public page has one `h1`, a title, a description and a canonical link. Pages with query values have `noindex`. The sitemap lists the help articles |

**End to end flows**

1. Visitor searches “basmati rice” in the HS finder, picks 1006.30, sees duty with its date, clicks “Use in landed cost” and lands on the calculator with the code filled.
2. Visitor fills the calculator with the worked example (mock API) and sees a total of 104,924.00 USD and a markup of 16.6 percent.
3. Visitor switches the term to CIF and sees freight and insurance greyed with the included text.
4. Visitor switches to DDP and sees the duty, VAT and local rows replaced by the included text.
5. Visitor clicks “Save estimate”, signs in through the overlay, names the estimate and sees it in the panel; opens it and sees the banner; deletes it.
6. Signed in user clicks “Post an RFQ with these numbers” and arrives on the RFQ form with the token in the address.
7. A duty value is typed over the tariff value: the warning shows and “Reset to tariff” restores it.
8. The API answers `RATES_REQUIRED`: the duty and VAT fields are highlighted.
9. Visitor opens the Incoterms guide, uses the contents list, deep links to `#term-FOB`, and sends feedback No with a comment.
10. Glossary: letter bar, search for “letter of credit”, alias `?term=lc` opens the main entry.
11. FAQ: deep link `#payments` opens the topic; the accordion works with the keyboard.
12. Help: search “proforma”, open an article, see blocks drawn, external link has `rel`; unknown article shows the 404 page.
13. Contact: fill the form with 2 files, send, see the reference; repeat with the API returning `RATE_LIMITED`; check the honeypot field stays empty.
14. Error page: the API returns 500 on a page; the error page shows the request id and a link to `/contact?topic=bug&error=...` that fills the form.
15. Cookie notice: choose “Only essential”, change the currency, reload: the currency is back to default; choose “Accept all”, change it, reload: it stays.
16. The API is down: guides still render, the contact cards and currency menu are hidden.

**Pull request checklist**

- Every page has the four states and works from 360 px to 1440 px.
- No money maths except `convertForDisplay`. No amount is parsed to a number.
- No `{@html}`, no storage of calculator or ticket data, no unknown cookie.
- Every duty and exchange rate on screen has its date.
- Numbers owned by the API (support hours, dispute days, editions) are read from `site-config`.
- The design differences of section 3 are applied and listed in the pull request.
- `axe`, unit, component and the related end to end flow pass. TypeScript strict has no errors and there is no `any`.
- Screenshots of phone and desktop are in the pull request.

**Definition of done for the module**

1. All 16 end to end flows pass in CI on Chromium, Firefox and WebKit.
2. No serious `axe` issue. Lighthouse accessibility 95 or more and SEO 95 or more on every public page.
3. The design owner checked each page and every difference is listed in section 3.
4. The security tests pass, including the cookie scan.
5. Every route of the Module 6 backend doc used by the screens is called through the generated client, with no hand written URLs.

**Common mistakes to avoid**

| Mistake | Do this instead |
| --- | --- |
| Adding up the breakdown in the browser | Show the lines and the total from the API |
| Copying numbers from the design boards into code | Use API data. Boards are examples |
| Showing a duty rate without a date | Show “checked {date}” next to it |
| Typing support hours, phone or dispute days in components | Read `site-config` |
| Using `{@html}` for articles or snippets | Draw blocks and `mark` elements |
| Recalculating on every key press | 400 ms pause and abort old requests |
| Putting calculator values in the address or in storage | Keep them in memory. Only the HS code may be in the address |
| Setting a cookie before the user agreed | Only `sd_consent` and the session cookie. `sd_pref` needs `all` |
| Rendering guides only in the browser | Render on the server so the text is in the HTML |
| Showing colour only for seller and buyer in the matrix | Add the letters S and B |
| Calling the “Save estimate” button “Save as proforma” | Use the name of section 3, row 1 |
| Saying funds are “released” in trade assurance texts | Use the corrected text. Saudaro never holds money |
