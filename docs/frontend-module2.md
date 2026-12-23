# SAUDARO Frontend Architecture: Module 2 (Marketplace and Trust)

Dec 23, 2026 · @Muhammad Wahab Ansari

**Design artifact:** [SAUDARO Website Pages](https://claude.ai/artifact/NuAXsVciZQnz2uZfdn18SS) (Module 2 boards: Home, Catalog, CategoryPage, ProductDetail, Exporters, ExporterProfile, DealPassport, CompareSuppliers, Verification, and the sign-in gate, filter and compare overlays). Backend: [Module 2 backend doc](https://claude.ai/artifact/HMEjSJBw1RArzQW2Csorgs).

## 1. Scope

Module 2 is the public face of Saudaro: nine pages and four overlays that let a buyer find products and stores, judge trust, and compare suppliers. It is built in the same SvelteKit app as Module 1, with the same stack, tokens, components and rules. Nothing here is copied from old code; every page is built fresh from the design boards.

**Pages and overlays**

| Route | Design board | Who sees it | Main job |
| --- | --- | --- | --- |
| `/` | Home | Everyone | Show what Saudaro is, start a search or an RFQ, browse categories, see featured products |
| `/catalog` and `/catalog/[category]` | Catalog | Everyone | Search and filter products |
| `/categories/[slug]` | CategoryPage | Everyone | Market summary, popular products, link to RFQ |
| `/p/[store]/[product]` | ProductDetail | Everyone, with a sign-in gate on locked parts | Judge one product and start a quotation or question |
| `/stores` | Exporters | Everyone | Browse verified stores |
| `/s/[store]` | ExporterProfile | Everyone | Store page with tabs |
| `/s/[store]/passport` | DealPassport | Everyone, no login | Public trade record |
| `/compare` | CompareSuppliers | Everyone | Side-by-side comparison, up to 4 |
| `/trust/verification` | Verification | Everyone | Explain levels and how to apply |
| Overlay | OvSignInGate | Guests | Sign-in prompt on locked actions |
| Overlay | OvFilters | Mobile and tablet | Filter drawer |
| Overlay | OvCompare | Catalog | Pick suppliers to compare |
| Overlay | OvCookies | First visit | Cookie choice |

**Also built in this module (no design yet, kept small)**

- Seller area under `/sell`: store setup, product list and product form, certificates, verification application. These reuse the Module 1 form, card, table and dialog components and the same visual style. The screens need a design review before build, and the doc marks where a design board is missing (section 7).
- Save store, save product and report, as small buttons and dialogs on existing pages.

**Not in Module 2:** RFQ form, chat, quotations, samples, orders, payments, and writing reviews. Buttons for them (“Request quotation”, “Chat”, “Send RFQ”, “Request a sample”) are built and look final, but until Module 3 they open the sign-in gate for guests and a short “Opens in the next release” dialog for signed-in users. Their targets are one constant per button, so wiring them later is a one-line change.

**Where each Module 2 number comes from.** Every figure on these pages (ratings, order counts, response rate, views, on-time shipment) comes from the backend. When the backend returns `null` the page hides that figure; it never shows a placeholder number. The numbers in the design boards are sample content.

## 2. Stack

Module 2 keeps the Module 1 stack unchanged and adds five small libraries. Anything not listed here is used exactly as the Module 1 frontend doc describes.

**Inherited from Module 1 (no change)**

| Need | Tool |
| --- | --- |
| Framework | SvelteKit 2, Svelte 5 (runes), TypeScript strict, adapter-node on Railway |
| Styling | Plain CSS with the design tokens, no Tailwind |
| Headless components | Bits UI (dialog, popover, tooltip, tabs, select, combobox, accordion, checkbox, switch, slider) |
| Icons | `phosphor-svelte`, duotone weight, same names as the design |
| Font | Inter variable through `@fontsource-variable/inter` |
| API calls and cache | `@tanstack/svelte-query` (the Svelte version of React Query) with `openapi-fetch` and types from `openapi-typescript` |
| Forms and validation | `sveltekit-superforms` with Zod |
| Phone, password strength | `libphonenumber-js`, `zxcvbn-ts` |
| Motion | Svelte transitions, CSS transitions, View Transitions API. No animation library |
| Sessions | httpOnly cookies through the SvelteKit server (BFF), proxy at `/api/v1/*` |
| Tests | Vitest, Testing Library, Playwright, axe, MSW |

**Added in Module 2**

| Library | Used for | How |
| --- | --- | --- |
| `embla-carousel-svelte` | Product image gallery and the featured-products row | Swipe and drag, snap points, keyboard arrows. About 4 KB. Thumbnails below the main image drive it through the Embla API |
| `@tanstack/svelte-virtual` | Long lists only if needed (store product tab with many items, document list) | Off by default. Catalog uses “Load more” pages of 24, which stay small enough to render directly |
| `qrcode` | QR code on the deal passport | Generated in the browser from the passport URL into an SVG, no image request |
| `dompurify` is not used |  | User text comes from the backend with tags already stripped and is shown through Svelte escaping; `{@html}` is banned by a lint rule |
| `svelte-meta-tags` or hand-written `<svelte:head>` | SEO tags | Hand-written helper `seo({title, description, image, canonical, jsonld})`, 30 lines, no package |
| `@sveltejs/enhanced-img` | Static page images (Home hero, category tiles) | Build-time resize to WebP and AVIF with `srcset` |

User uploaded images (product photos, store covers) come from the backend already resized to 240, 600 and 1200 px. The website only picks the right size through `srcset`.

**Rendering choices**

| Page type | Render | Why |
| --- | --- | --- |
| Home, category page, verification guide | Server-rendered, cached 60 seconds at the edge | Public, SEO matters, rarely changes |
| Catalog, store list | Server-rendered on first load, then client queries for filter changes | Search engines see results; filter changes feel instant |
| Product, store, passport | Server-rendered with full data for guests | Public pages must be indexable and shareable |
| Compare, saved items, seller area | Client-rendered after the signed-in shell loads | Private data, no SEO value |

The SvelteKit server fetches the public API without a token for guest pages, so a cached copy can never contain signed-in data. When a signed-in user opens a public page, the server fetches with their cookie and the page is marked `Cache-Control: private, no-store`.

## 3. Design fidelity

The built pages must match the design boards in layout, spacing, colour, type, icons and component shape. The design source uses the tokens below; the website uses the same names and values, so a spacing or colour is never “close”.

**Tokens used by Module 2 (from the design kit)**

| Token | Value | Used for |
| --- | --- | --- |
| `--brand`, `--brand-h` | #2F6AD0, #2859B3 | Primary buttons, links, active tab, focus ring |
| `--ink`, `--ink2`, `--muted` | #1A2B3C, #3A4B5D, #5F6F80 | Text levels |
| `--navy`, `--navy2` | #0B1B3A, #13306B | Home hero, dark bands |
| `--tint`, `--tint-l` | #F3F7FE, #C3D8F8 | Selected chip, badge fill, soft panels |
| `--s0`, `--s1`, `--s2` | #FFFFFF, #F6F9FF, #F0F5FE | Page, alternate section, quiet card |
| `--line`, `--line2` | #E8EEF7, #D7E0EE | Card and input borders |
| `--ok`, `--ok-bg`, `--ok-l` | #14683F, #E4F5EB, #B5E0C8 | Verified tag, success |
| `--warn`, `--warn-bg`, `--warn-l` | #6F4800, #FFF3D6, #F2D48F | Expiring, review |
| `--bad` | #B0231A | Errors, rejected |

Layout: content width 1280 px with 32 px side padding on desktop, section padding 64 px, card radius 12 px, buttons and search are pill shaped (999 px), type is Inter at 14 px base with 1.5 line height, headings use letter spacing -0.015em. Icons are Phosphor duotone at 20 px (16 and 24 where the design shows them). These values are copied into one `tokens.css` that Module 1 already owns; Module 2 adds no new colours.

**New shared components Module 2 builds (each has a Storybook-style test page in `/dev/components`, dev only)**

| Component | Appears on | Notes |
| --- | --- | --- |
| `ProductCard` | Home, Catalog, Category, Store, Related | Image, Verified and Negotiable tags, title, store line, four trade facts (MOQ, lead time, Incoterm, port), price range, “Request quote” button. Whole card is one link; the button is a separate target |
| `StoreCard` | Stores list, Home | Cover, initials badge, name, city, category, years, two rates |
| `VerifiedBadge` | Everywhere | Levels 1, 2, 3 with the same label and colour as the design; tooltip explains the level and links to the Verification page |
| `RatingStars` | Product, Store, Reviews | Read only, one decimal, count in brackets |
| `PriceTiers` | Product | Rows of quantity range and price, selected row follows the estimate input |
| `EstimateBox` | Product | Quantity input times tier price, “Indicative” note |
| `Gallery` | Product | Embla main image plus thumbnails, zoom dialog |
| `FilterPanel` | Catalog sidebar and OvFilters drawer | One component, two shells |
| `FacetChip` | Catalog | Applied filter chips with remove button |
| `Tabs` (sticky) | Product, Store | Bits UI tabs with scroll spy |
| `StatTile` | Store, Passport, Category | Number, label, small note |
| `BarSeries` | Passport (deals per month) | 12 bars drawn in SVG, no chart library |
| `CompareTable` | Compare | Sticky first column, highlighted rows |
| `DocumentRow` | Product, Store | Kind, validity, access state (open, locked, request), download button |
| `ReviewCard` | Product, Store, Passport | Initials circle, name, country and month, text |
| `Timeline` | Passport | Vertical list with dots for verification steps |
| `EmptyState` and `ErrorState` | All lists | Icon, one line, one action |
| `Skeleton*` | All pages | Same size as the real component (section 4) |

**Where the design must change (Module 2)**

The design boards were drawn before the backend was fixed. These are the points where the build follows the backend and the board needs a small update.

| Board | In the design | In the build |
| --- | --- | --- |
| Catalog | “Showing 1 to 9 of 132 listings (illustrative)” | Real count from the API, the word “illustrative” is removed |
| Catalog, OvFilters | Incoterm groups “CFR / CIF” and “DAP / DDP” | The UI keeps the groups; each sends both codes. A product with CIF matches the “CFR / CIF” chip |
| Catalog | Verified, Samples, Negotiable, Accepts L/C toggles | Same four, sent as `verified`, `samples`, `negotiable`, `lc` |
| Catalog | Lead time “Up to 15, 30, 45 days” | Radio group sending `lead_days_max` |
| Home | “Live” RFQ card with quotes and Accept and Counter buttons | A static illustration marked as an example, with no working buttons. The numbers strip uses `/v1/home` |
| Home, Product | Counts such as “1,248 verified stores”, “1.2k views”, “214 orders” | Shown only when the API returns them |
| ProductDetail | Tags “Trade assurance eligible”, “Online now”, “Replies in 4 h” | Hidden until the orders and chat modules send the data |
| ProductDetail | Sample documents with a Download button | Download works only through a signed link; locked rows show a lock and “Verified importers” and open the sign-in gate for guests |
| ProductDetail | Price tiers all visible | Guests see the first tier and a blurred row with “Sign in to see all prices” |
| ExporterProfile | Chat and Send RFQ buttons | Built, wired in Module 3 (section 1) |
| ExporterProfile | “Top responder” tag | Shown only if `store_stats` says so |
| DealPassport | “Passport no. SP-0418-2022” and QR code | Number from the API, QR made in the browser |
| CompareSuppliers | Tags “Fastest”, “Best price”, “Most orders” | Calculated in the browser from the compared values; no tag if values are equal or missing |
| CompareSuppliers | Header shows a signed-in user | The same page works for guests with the guest header |
| Verification | Static text | Text comes from `/v1/verification/levels` so it cannot drift from the backend; the layout is unchanged |

**Boards still missing (to design before the matching build step)**

| Missing | Needed for |
| --- | --- |
| Seller area: store setup, product list, product form, certificates, verification application | `/sell` |
| Saved stores and saved products page | `/me/saved` |
| Report dialog and “Opens in the next release” dialog | Report button, RFQ and chat buttons |
| Empty and error states for catalog, store, compare | All lists |
| Document request and locked document states | Product documents |

Until each board exists, the build uses the Module 1 components in the Module 1 style and flags the page “needs design review” in the issue tracker.

## 4. Motion and component behaviour

Motion has one job: show where something came from and where it went. Every open has a matching close, every motion starts from the thing that caused it, and nothing moves for decoration. All values below are tokens in `motion.css`, so one change updates every component.

**Motion tokens**

| Token | Value | Use |
| --- | --- | --- |
| `--ease-out` | `cubic-bezier(.22, .9, .3, 1)` | Things entering (same curve as the design’s tooltip) |
| `--ease-in` | `cubic-bezier(.4, 0, 1, 1)` | Things leaving |
| `--ease-move` | `cubic-bezier(.4, 0, .2, 1)` | Things that stay on screen and move |
| `--t-fast` | 120 ms | Hover, press, focus ring |
| `--t-base` | 180 ms | Small open and close, chips, toggles |
| `--t-open` | 260 ms | Dialogs, drawers, large entry |
| `--t-close` | 180 ms | Every close is faster than its open |
| `--t-page` | 220 ms | Route change |

Only `opacity` and `transform` are animated, with one exception: the accordion height (below). Colour changes use `transition: color, background-color, border-color, box-shadow var(--t-fast)`. Nothing animates `width`, `height`, `top` or `left`, so no layout work happens during motion.

**How open and close is built.** Bits UI sets `data-state="open"` or `"closed"` on every overlay part and keeps the element in the page until its closing animation ends. Each overlay has a CSS rule for both states, for example `[data-state=open]{animation: pop-in var(--t-open) var(--ease-out)}` and `[data-state=closed]{animation: pop-out var(--t-close) var(--ease-in)}`. This gives the same behaviour for every overlay, keeps focus handling from Bits UI, and needs no JavaScript timers. A closing overlay cannot be re-opened halfway into a broken state: opening during a close restarts from the current position because the animation uses `animation-fill-mode: both`.

**Overlays: exact behaviour**

| Component | Opens | Closes | Details |
| --- | --- | --- | --- |
| Tooltip | 260 ms after hover or focus, fade and 4 px rise, 180 ms | 120 ms fade | Same timings as the design. Shared delay group: moving to the next tooltip within 300 ms opens it with no delay. Never holds the page; hover on the tooltip keeps it open |
| Popover and menu (sort, currency, language, account) | 180 ms fade and 6 px rise, scale from 0.98, origin at the trigger | 120 ms fade | Click outside, Escape, or choosing an item closes it. Focus returns to the trigger. Arrow keys move through items |
| Combobox (search suggestions) | 140 ms fade and 4 px rise | 100 ms | Opens after 2 characters and 200 ms of no typing. Results replace in place with no list jump (fixed height while loading) |
| Dialog (sign-in gate, report, “next release”) | Backdrop fades to 40% navy over 260 ms; panel rises 12 px and fades in, scale 0.98 to 1, 260 ms | Panel fades and drops 8 px in 180 ms; backdrop fades 180 ms | Focus moves to the first field or the close button; focus is trapped; page behind stays still (scroll locked without layout shift by reserving the scrollbar width); Escape and backdrop click close, except while a request is running |
| Filter drawer (OvFilters) | Slides in from the left on tablets and from the bottom on phones, 260 ms with `--ease-out`; backdrop fades | 180 ms slide out | Drag handle on phones: a downward drag past 80 px or a fast flick closes it, with the sheet following the finger and springing back if released early. Apply button stays fixed at the bottom with the live count (“Show 124 products”) |
| Compare tray (OvCompare) | Bar slides up from the bottom edge 220 ms when the first item is ticked | Slides down 160 ms when the last is cleared | Shows up to 4 slots; adding fills the next slot with a 180 ms pop; “Compare 3” becomes active from 2 items |
| Cookie banner | Slides up 260 ms after first paint settles (not before the main content is visible) | Slides down 180 ms | Choice saved in a cookie for 12 months. The banner never covers the compare tray: the tray sits above it |
| Toast | Slides in from the bottom right 200 ms, stays 4 s (8 s with an action), pauses on hover or focus | Fades 150 ms | Up to 3 stacked. `role=status`, so screen readers hear it without a focus move |
| Image zoom dialog (gallery) | Image grows from its thumbnail position to centre, 260 ms (a clone animated with `transform`) | Shrinks back to the thumbnail, 180 ms | Arrow keys change image; pinch and double tap zoom on touch; Escape closes |

**In page motion**

| Element | Behaviour |
| --- | --- |
| Buttons | Hover changes colour in 120 ms. Press scales to 0.98 for 80 ms. Loading buttons keep their width and swap the label for a 16 px spinner (no layout jump) |
| Cards (product, store) | Hover: border to `--line2`, 2 px lift and a soft shadow, 150 ms. The image inside zooms to 1.03 over 300 ms. Touch devices skip the lift |
| Save (heart) button | Press: icon scales 1 to 1.25 to 1 in 220 ms and switches to the filled style at the midpoint. The server call is optimistic; on failure the heart reverts and a toast explains |
| Compare checkbox on cards | Tick animates the check mark in 120 ms; the compare tray reacts (above) |
| Tabs (product, store) | A 2 px underline slides between tabs in 200 ms with `--ease-move`. Clicking a tab scrolls the section into view smoothly (`scroll-behavior`, offset by the sticky header height). Scroll spy updates the active tab with a 100 ms debounce |
| Sticky tab bar | A 1 px shadow fades in once the bar sticks (180 ms) |
| FAQ accordion | Height animates open in 220 ms and closed in 180 ms using the `grid-template-rows: 0fr to 1fr` method, which animates without measuring. The chevron rotates 180 degrees in the same time |
| Gallery | Slide changes use Embla’s own 25 duration units (about 300 ms). Thumbnail selection ring moves in 150 ms. Image loads fade in over 200 ms over a blurred placeholder |
| Price tiers | The tier matching the quantity gets the tint background with a 150 ms fade; the estimated total updates without animation (it is read by screen readers as a live region) |
| Filter chips | New chip scales 0.9 to 1 and fades in, 150 ms. Removed chip fades and collapses sideways in 150 ms. Remaining chips slide to fill the gap using Svelte’s `animate:flip` |
| Results grid after a filter change | The old cards stay (dimmed to 60% opacity, 120 ms) while the new request runs; when data arrives the cards cross-fade in 180 ms. No empty flash, no jump. The count text changes without animation |
| Load more | New cards fade in with a 24 ms stagger (max 8 cards), and focus moves to the first new card |
| Compare table | Adding or removing a column slides the neighbours with `animate:flip` in 200 ms. Highlighted rows have a static tint |
| Passport bars | Bars grow from the baseline in 500 ms with a 30 ms stagger the first time the chart enters the screen (IntersectionObserver, once) |
| Home category marquee | A slow horizontal drift (CSS, 40 s loop) that pauses on hover and focus and is off for reduced motion |
| Section reveal on scroll | None. Content is visible at once; scroll animations slow reading and hurt search ranking signals |
| Route change | View Transitions: old page fades out 120 ms, new page fades in 220 ms. The header and footer stay. Falls back to no animation where unsupported |
| Back and forward | Scroll position is restored; the catalog also restores filters and loaded pages from the URL and the query cache |

**Loading states.** Every page and list has a skeleton with the same dimensions as the real content (no layout shift). Skeleton blocks use `--s2` with a slow 1.4 s shimmer gradient moving across. Skeletons appear only if a request takes longer than 200 ms, to avoid a flash on fast connections, and stay for at least 300 ms once shown. Buttons use spinners; images use a blurred low quality placeholder.

**Reduced motion.** Under `prefers-reduced-motion: reduce`, every transform animation is removed and overlays only fade (100 ms). The marquee stops, the bar growth is skipped, and View Transitions are turned off. Hover colour changes remain because they carry no motion.

**Performance rules for motion.** Animations use `transform` and `opacity` only, `will-change` is set only during an animation, no animation runs on more than 12 elements at once, and a test on a mid range phone profile must hold 60 frames per second while opening the filter drawer and scrolling the catalog.

## 5. Data layer

All API calls go through the typed client from Module 1 (`openapi-fetch`, types generated from the backend OpenAPI file) and are cached by TanStack Query for Svelte. A component never calls `fetch` itself. Query functions live in `lib/api/marketplace/`, one file per area, each exporting a key builder and a query or mutation factory.

**Query keys and freshness**

| Data | Key | Stale after | Kept in cache | Notes |
| --- | --- | --- | --- | --- |
| Categories tree | `['categories']` | 10 min | 1 hour | Loaded once per visit, also used by the header menu |
| Home | `['home']` | 60 s | 10 min | Server loaded, hydrated into the cache |
| Product list | `['products', filters]` | 60 s | 5 min | Infinite query, page size 24, `filters` is the cleaned object from the URL |
| Filter facets | `['facets', filtersWithoutPaging]` | 60 s | 5 min | Fetched with the first page only |
| Product detail | `['product', store, slug, viewerKind]` | 60 s | 10 min | `viewerKind` is `guest` or `user`, so a guest copy is never shown to a signed-in user |
| Product tiers and document link | `['product-tiers', id]`, no cache for links | 5 min, 0 | 10 min, 0 | Document links expire in 60 s so they are never cached |
| Store list | `['stores', filters]` | 60 s | 5 min | Infinite query |
| Store | `['store', slug, viewerKind]` | 60 s | 10 min |  |
| Store products | `['store-products', slug, filters]` | 60 s | 5 min |  |
| Store reviews | `['store-reviews', slug]` | 5 min | 10 min | Infinite |
| Passport | `['passport', slug]` | 5 min | 30 min | Public, same for everyone |
| Compare | `['compare', ids]` | 60 s | 10 min | `ids` sorted so the key is stable |
| Saved stores, saved products | `['saved', 'stores']`, `['saved', 'products']` | 30 s | 10 min | Signed in only |
| Verification levels | `['verification-levels']` | 1 hour | 24 hours | Static text from the backend |
| Seller store and products | `['sell', ...]` | 0 (always refetch on focus) | 5 min | Private, edited often |

Global defaults: `retry` 1 for reads (never for 4xx), 0 for mutations; `refetchOnWindowFocus` on only for the seller area; `gcTime` as listed. A query that gets 401 triggers the Module 1 single-flight refresh once, then retries; a second 401 sends the user to sign in with a return address.

**Server load and hydration.** Public pages are loaded in `+page.server.ts` with `fetch` from the SvelteKit server, passed to the page as `data`, and used as `initialData` for the matching query. The first paint therefore shows real content with no spinner, and the browser takes over refreshing without a second request. When `initialData` is used the query is marked fresh for 30 s so it does not refetch at once.

**Filters live in the URL.** The catalog never keeps filters only in memory.

1. The URL is the single source of truth: `/catalog/basmati-rice?incoterm=FOB,CIF&cert=halal&verified=1&price_max=1000&currency=USD&sort=price_asc`.
2. A small `filtersFromUrl(url)` function turns the query string into a typed, validated object (Zod). Unknown or invalid values are dropped, not shown as errors.
3. Changing a filter calls `goto(newUrl, {replaceState: true, keepFocus: true, noScroll: true})`, so the back button leaves the catalog instead of stepping through every tick. Text typing is debounced 350 ms before it touches the URL.
4. The query key is built from the same object, so the cache, the URL and the filter UI cannot disagree.
5. A shared link or a refresh renders the same results on the server.
6. “Clear all” navigates to the category URL with no query.

**Paging.** The catalog uses an infinite query with the backend cursor. “Load more” fetches the next page and appends; pages already fetched stay when the user opens a product and comes back (cache plus saved scroll position). A cursor error (expired after 30 minutes) restarts the list from page one and shows a quiet toast, “Results refreshed”.

**Prefetching.** Hovering or focusing a product card for 120 ms prefetches the product detail; hovering a store link prefetches the store; the Catalog link in the header prefetches page one of the default list. SvelteKit’s `data-sveltekit-preload-data="hover"` handles route code, and `queryClient.prefetchQuery` handles the data. Prefetch is skipped on slow connections (`navigator.connection.saveData`).

**Mutations (signed in)**

| Action | Call | UI behaviour |
| --- | --- | --- |
| Save or unsave store or product | `PUT` or `DELETE` saved | Optimistic: heart flips at once; on error it reverts and a toast shows the message; the saved list query is invalidated on success |
| Update compare set | `PUT /v1/me/compare` | Local first (the tray updates at once), server write debounced 500 ms |
| Report | `POST /v1/reports` | Button spinner, then a toast “Thanks, we will review it” and the dialog closes |
| Seller edits | `PATCH` calls | Form shows a saving state; success invalidates the product and store queries |
| Upload | `POST` multipart | Progress bar from `XMLHttpRequest` upload events (fetch cannot report upload progress); cancel button aborts |

**Guest state.** A guest’s compare list and saved items live in `localStorage` under `sd_compare` and `sd_saved` (ids only, max 4 and 50). When the guest signs in, the lists are merged into the server lists once, then the local copy is cleared. The key names and limits are one constant.

**Currency.** Prices arrive in the seller’s currency. The display currency is the `sd_cur` cookie from Module 1. Conversion uses the cached `fx-rates` query, is done by one `formatMoney(amount, from, to)` helper, and shows the converted number with a small “about” prefix and the original price in a tooltip (“Seller price: USD 1,180 per MT”). Sorting and the price filter are always done by the server, so the list order never depends on the browser’s rounding.

**Errors.** Every query and mutation error becomes an `ApiError` with the backend code. A shared handler decides: `VALIDATION_FAILED` goes to the form fields, `AUTH_*` goes to sign in, `NOT_FOUND` renders the not-found page, `AUTH_RATE_LIMITED` shows “Too many requests, try again in N seconds” using `Retry-After`, everything else shows the error state with a Retry button and the request id in small text for support.

## 6. Forms, validation and uploads

Module 2 has few forms for buyers (search, filters, estimate, report) and several for sellers. All use `sveltekit-superforms` with Zod, the same way as Module 1: one Zod schema per form, shared by the browser check and the server action, with the same limits as the backend (backend doc, section 10). The backend always checks again; the browser check is for speed and clear messages.

**Validation behaviour (every form)**

- Fields validate on blur the first time, then on every input after the first error (“reward early, punish late”).
- Errors show under the field in `--bad` text with an icon, linked to the field with `aria-describedby`. On submit with errors, focus moves to the first invalid field and a short summary is announced.
- Backend `field_errors` are mapped back to fields by name. An error that has no field shows above the submit button.
- Submit buttons are never disabled for invalid state (disabled buttons hide the reason); they are disabled only while a request runs.
- Unsaved changes in the seller forms show a “Leave without saving?” dialog on navigation and on tab close.
- Numbers accept pasted text with spaces, commas or currency symbols and clean it before validating.

**Buyer side**

| Form | Fields and rules | Submit behaviour |
| --- | --- | --- |
| Header search | Text 2 to 80 characters, optional category | Enter or the button goes to `/catalog?q=...`. Suggestions list opens after 2 characters |
| Price filter | Min and max numbers, min not above max, currency select | Applies after 500 ms idle or on Enter. A reversed range is corrected on blur by swapping, with no error shown |
| MOQ filter | Min and max with a unit select | Same as price |
| Estimate box | Quantity, whole number from 1 to 9,999,999, in the product unit | Updates the total as you type; a quantity below MOQ shows a quiet warning (“Below the minimum order of 25 MT”), not an error |
| Report dialog | Reason (select, required), note up to 500 characters | Counter shows remaining characters; after success the dialog closes with a toast |
| Cookie choice | Necessary only, or accept all | Saved at once, no form |

**Seller side (design pending, fields fixed by the backend)**

| Form | Fields and rules |
| --- | --- |
| Store profile | Display name 2 to 80, slug (auto from name, editable, letters, digits and hyphens, checked with the backend on blur), country (select), city, about up to 3,000 with a live counter, main products up to 200, export markets (multi select of countries), year established (1900 to this year) |
| Product basics | Title 5 to 140, category (two level select), summary up to 300, description up to 5,000, origin country, HS code (digits and dots, 4 to 10 characters), packing text |
| Trade terms | MOQ number and unit, Incoterms (multi select of the 11 codes), loading port, lead time min and max days (min not above max), accepts L/C, samples available |
| Price | Currency, min and max price with 2 decimals (max not below min), “price negotiable” switch, or “price on request” |
| Price tiers | Up to 6 rows: from quantity, to quantity (last row open ended), unit price. The form checks overlap and falling prices live and marks the offending row, matching the backend `TIERS_INVALID` rule |
| Specs | Up to 30 rows of label and value; add, remove and drag to reorder (keyboard: move up and down buttons) |
| FAQ | Up to 12 question and answer pairs |
| Certificate | Type (select), number, issuer, valid from and to (valid to after valid from), file |
| Verification papers | One upload slot per required paper for the store type (the list comes from `/v1/store/verification`), each shows status: not uploaded, uploaded, accepted, rejected with the reason |

Product forms are one page with a sticky section list on the left and a sticky “Save draft” and “Publish” bar at the bottom. Saving is explicit (no silent autosave), but a draft is kept in `sessionStorage` every 5 seconds so a crash does not lose work. “Publish” runs the full check first and lists everything that is missing, each item scrolling to its field.

**Uploads**

One `FileUpload` component is used for every upload (image, document, paper).

| Behaviour | Detail |
| --- | --- |
| Choosing a file | Click, keyboard (Enter and Space), drag and drop onto the area, or paste for images. The area highlights while a file is dragged over it (150 ms) |
| Browser checks before sending | Extension and size against the limits in the backend doc (section 7), image dimensions through `createImageBitmap`. A failure shows the reason at once and nothing is sent |
| Preview | Images show a thumbnail from `URL.createObjectURL`, released on removal. PDFs show an icon, name and size |
| Progress | Per file progress bar and percentage; several files upload one at a time to keep the connection stable |
| Cancel and retry | Cancel aborts the request; a failed file shows “Retry” without picking it again |
| After success | The thumbnail is replaced by the backend’s real image path (`240` size) so the user sees what the buyer will see |
| Reordering images | Drag with pointer events or move with buttons; the first image is the cover and is labelled |
| Errors | `FILE_TYPE_NOT_ALLOWED` “This file type is not allowed. Use JPG, PNG or WebP.”; `FILE_TOO_LARGE` “This file is larger than 8 MB.”; `IMAGE_LIMIT_REACHED` “You can add up to 8 photos.” |
| Privacy | Verification papers are never shown as a preview after upload except through a signed link the owner can open while the application is a draft |

The browser never learns the storage address. It sends the file to the website server, which forwards it to the API; the file is not kept on the website server.

## 7. Page by page

Each page lists its layout from top to bottom, the data it loads, what each element does, the flow a user follows, and the states it must handle. Every page also handles: loading (skeleton), empty, error (with retry), not found (404 page from Module 1) and offline (a banner, cached data stays visible).

### 7.1 Home `/`

**Data:** `GET /v1/home` and `GET /v1/categories`, loaded on the server.

| Block | Behaviour |
| --- | --- |
| Header (top bar, logo, search, actions, nav) | Shared with Module 1. Search has a category select on the left and a round search button; focus draws a 3 px brand ring. Nav item “Marketplace” opens a mega menu on hover (150 ms intent delay) and click; Escape closes it |
| Hero (navy) | Headline, short paragraph, two buttons: “Post an RFQ” (guest: sign-in gate, later: RFQ form) and “Browse verified stores” (goes to `/stores`). The right side card is a labelled illustration |
| Trust strip | Three short claims with icons |
| Category marquee | Links to categories, slow drift, pauses on hover |
| Numbers strip | Four numbers from `/v1/home`; each hidden if null; no count-up animation (numbers must be readable at once) |
| Browse by category | 8 tiles from the API with listing counts. Tile hover: border and 2 px lift. Click goes to `/catalog/[category]` |
| Featured listings | Embla row of `ProductCard` (12 items), arrows and swipe, “View marketplace” link |

**Flow:** guest lands, searches or picks a category, reaches the catalog in one step. Pressing Enter in search with text goes to `/catalog?q=`; with an empty field it goes to `/catalog`.

**States:** no featured products returns the block hidden (a new marketplace should not show an empty carousel); categories failing show the category block with a retry link while the rest of the page still renders.

### 7.2 Catalog `/catalog` and `/catalog/[category]`

**Data:** `GET /v1/products` with filters from the URL, `facets=1` on page one.

| Block | Behaviour |
| --- | --- |
| Breadcrumb | Home, category, subcategory. The last item is plain text |
| Title row | Category name, “Showing 1 to 24 of 132 listings” (real counts), link “Can’t find it? Post an RFQ” |
| Left filter panel (desktop) | Sticky below the header, own scroll. Sections: Category (tree with counts), Price (min, max, currency), Min order quantity (min, max, unit), Incoterm (checkboxes), Certifications (checkboxes), Seller (Verified only, Samples available, Negotiable price, Accepts L/C), Lead time (radio). Each section collapses with the accordion motion; the state of open sections is remembered for the visit. “Clear all” at the top |
| Applied chips row | One chip per active filter with a remove icon; “Clear all” at the end; row hidden when empty |
| Sort | Select: Most relevant, Newest, Price low to high, Price high to low, MOQ low to high, Verified first. Relevant is offered only when `q` is set |
| Results grid | 3 columns desktop, 2 tablet, 1 phone, `ProductCard`s. Under the grid: “Load more” button and “Showing 48 of 132” |
| Compare checkbox on each card | Ticking up to 4 shows the compare tray; the 5th shows a toast “You can compare up to 4” |

**Flow: filtering.** The user ticks “Halal”; the URL changes; the grid dims for 120 ms, new cards cross-fade in; the chip appears; facet counts update. The user opens a product and presses back: filters, loaded pages and scroll position are restored.

**Flow: no results.** The empty state shows the active filters as chips with a remove icon each, a “Clear all filters” button, and a link to post an RFQ. If a typo search used the fuzzy pass, a line says “Showing results for similar words”.

**Mobile and tablet:** the left panel becomes a “Filters” button with the number of active filters; it opens OvFilters (below). Sort stays in the title row.

**OvFilters (filter drawer):** same `FilterPanel` component in a drawer shell. Changes inside the drawer are held in a draft and applied with the bottom button, “Show 124 products”, whose count comes from a count-only request (`limit=1`, debounced 300 ms) so the user sees the effect before closing. “Clear all” in the drawer resets the draft only. Closing without Apply discards the draft.

**OvCompare:** opened from “Compare” in the tray. Shows the selected stores (up to 4) with initials badge and name, a remove icon on each, “Cancel” and “Compare N” (active from 2). Compare goes to `/compare?stores=a,b,c`.

### 7.3 Category page `/categories/[slug]`

**Data:** `GET /v1/categories/{slug}`, `GET /v1/products?category=slug&sort=verified&limit=6`.

| Block | Behaviour |
| --- | --- |
| Hero | Title “Basmati rice exporters in Pakistan” built from category and origin; primary button “Post an RFQ for basmati rice”, secondary “Browse all listings” (goes to the catalog with this category) |
| Market summary tiles | Verified exporters, typical price (FOB), typical MOQ, main ports, typical lead time. Hidden with the note “Not enough data yet” when the backend returns null (fewer than 5 products) |
| Popular products | 6 cards, “See all 128 products” link |
| Subcategory links | Chips to child categories |

The page title, description and `JSON-LD` (`CollectionPage`) come from the category data (section 8).

### 7.4 Product detail `/p/[store]/[product]`

**Data:** `GET /v1/products/{store}/{product}`, then for signed-in users the tiers and document links on demand. Fires `POST .../views` once after 3 seconds on screen.

| Block | Behaviour |
| --- | --- |
| Breadcrumb | Home, category, product name |
| Gallery (left) | Main image and up to 7 thumbnails; click or arrow keys change the image; the zoom icon or a click on the main image opens the zoom dialog |
| Summary (right) | Tags (Verified, Negotiable), title, store name (link) and city, rating with count, order and reply facts when present, price and the price tiers |
| Price tiers | Guest: first tier plus a blurred second row with a lock icon and “Sign in to see all prices” (opens OvSignInGate). Signed in: all tiers. The row that matches the estimate quantity is highlighted |
| Estimate box | Quantity input (default: MOQ) times the matching tier price, converted to the display currency, “Estimated total, FOB Karachi” with the “Indicative” note. Below MOQ: quiet warning |
| Trade facts | MOQ, Incoterm and port, HS code, lead time, packing, response time. Facts with no value are not shown |
| Buttons | “Request quotation” (primary), “Ask a question”, “Request a sample”: for guests open OvSignInGate; for signed in users they go to the Module 3 flows (until then, the “opens in the next release” dialog). Also a Save heart and a Compare checkbox |
| Sticky tab bar | Overview, Documents (count), Exporter, Shipping and payment, Reviews (count), FAQ. Scroll spy; smooth scroll on click. On phones the bar scrolls sideways and a fixed bottom bar shows price from and the “Request quotation” button |
| Overview | Description, certification chips, spec table (label and value rows) |
| Documents | `DocumentRow` list. States: open (download button creates a signed link, then the browser downloads), locked for importers (lock icon and “Verified importers”; guest click opens OvSignInGate, signed in but unverified shows a dialog explaining Level 1 is needed with a link to the account page), expired (grey, “Expired” tag, no download) |
| Exporter | Store card with the level badge, rates, certificates, “Visit store” |
| Shipping and payment | Table of loading port, Incoterms, lead time, container, samples policy, payment terms, currency, quotation validity |
| Reviews | Rating average, bar breakdown 5 to 1, `ReviewCard` list with “Load more”; empty text “Reviews come only from completed orders. This product has none yet.” |
| FAQ | Accordion |
| How ordering works | Four steps, static |
| Related products | Embla row of up to 8 cards |

**OvSignInGate:** a dialog with the title “Sign in to continue”, one line saying what the action needs (“to see all prices”, “to open this document”, “to request a quotation”), buttons “Sign in” and “Create account”, and a small “Not now”. It stores the current address and the pending action (`return_to` and `intent`) so that after Module 1 sign in the user lands back on this product and the action continues. The `return_to` value is checked against the site’s own paths to block open redirects.

**Flow: guest to quotation.** Guest reads product, clicks “Request quotation”, sees the gate, signs in, returns to the same product scrolled to the same place, and the RFQ flow opens (Module 3). **Flow: document.** Signed in and verified, clicks a document row, spinner on the button for under a second, the file downloads, a toast says “Downloaded”; if the link request fails the row shows “Try again”.

### 7.5 Stores `/stores`

**Data:** `GET /v1/stores` with `q`, `category`, `country`, `sort` from the URL.

| Block | Behaviour |
| --- | --- |
| Title and lead | “Verified exporters and manufacturers” with one sentence. The word “verified” only appears if the list is filtered to Level 2 or higher; the default list shows all published stores with their own badge |
| Category chips | “All stores” plus categories; one active at a time; sets `category` in the URL; the row scrolls sideways on small screens and the active chip scrolls into view |
| Store grid | 3 columns desktop, 2 tablet, 1 phone, `StoreCard`: cover, initials badge, badge, name, city, category, years on Saudaro, main products line, response rate and on-time rate (each hidden if null). The card is one link to the store |
| Paging | “Load more”, same behaviour as the catalog |

### 7.6 Store profile `/s/[store]`

**Data:** `GET /v1/stores/{slug}` and `GET /v1/stores/{slug}/products`; reviews, certificates and the rest load when their tab is opened.

| Block | Behaviour |
| --- | --- |
| Cover and header | Cover image (blurred placeholder first), logo or initials, name, badges (level, and “Top responder” if present), city, rating and count, “On Saudaro since”, “Online now” only if the API says so |
| Action row | Save store (heart), Chat, Send RFQ (Module 3 wiring), Share (copies the link and shows a toast; on phones opens the system share sheet), Report (opens the report dialog) |
| Stat tiles | Response rate, on-time shipment, completed orders, export markets; each with a small note (“Last 12 months”); hidden if null |
| Passport link | A bar “View the deal passport” to `/s/[store]/passport` |
| Tabs | Products, About, Certificates, Reviews, FAQ and contact. The tab is part of the URL (`?tab=reviews`) so it can be shared; switching tabs uses the sliding underline and does not scroll the page to the top |
| Products tab | Search in store (debounced 350 ms), group chips (“All (14)”, “Basmati 1121” and so on), sort, `ProductCard` grid, “View all 14 products” |
| About tab | Text, year established, employees band, main products, export markets |
| Certificates tab | Each certificate with type, number, issuer, validity and a “Checked” tag; expired ones are greyed with an “Expired” tag |
| Reviews tab | As on the product page, for the whole store |
| FAQ and contact | Store questions; no email or phone is shown (all contact goes through chat in Module 3) |

**Not found and unpublished:** a store that does not exist or is not published shows the 404 page; a suspended store shows the same 404 (the backend does not distinguish them).

### 7.7 Deal passport `/s/[store]/passport`

Public, no login, built to be shared.

**Data:** `GET /v1/stores/{slug}/passport`.

| Block | Behaviour |
| --- | --- |
| Header | Store name and “Deal passport”, the sentence “It shows what the store did, not what it says”, “Updated today” from the API date |
| Trade record tiles | Deals completed, on-time shipment, response rate, dispute rate, repeat buyers. A tile with null shows “Not enough deals yet” |
| Deals per month | `BarSeries`, 12 bars, hover or focus shows a tooltip “Mar 2026: 18 deals”; a screen reader table of the same values sits next to it (visually hidden) |
| Recent deals table | Buyer (country label), product, value band, delivery, outcome. On phones each row becomes a stacked card |
| Reviews from completed deals | Average, four category scores, up to 3 reviews, link to all |
| Side card | Store, level badge, passport number, “Chat with store”, “Send RFQ”, “View store” |
| Verification timeline | `Timeline` of the verification events from the API |
| Share | The URL with a Copy button (toast “Link copied”), and a QR code that opens the passport on a phone |
| How it is calculated | Three short rules, static |

**Empty state (a new store):** a friendly panel, “This store has no completed deals on Saudaro yet”, with the verification timeline still shown, because trust comes from verification until deals exist.

### 7.8 Compare `/compare`

**Data:** `GET /v1/compare?ids=...` from the URL, or the saved set for signed-in users.

| Block | Behaviour |
| --- | --- |
| Title row | “Compare suppliers side by side” and the note that prices are indicative |
| Column headers | Initials badge, name, city, Verified badge, computed tag (“Fastest”, “Best price”, “Most orders”) and a remove icon |
| Table | Sections and rows from the design: unit price, minimum order, lead time, payment terms, sample policy, certificates, loading port, response rate, on-time shipment, years, orders completed. First column sticky; rows that matter for the buyer’s RFQ are tinted (rows are tinted for the lowest price and the shortest lead time) |
| Missing value | “Not provided” in muted text, never a guess |
| Message buttons | “Message seller” per column (Module 3; guests see the sign-in gate) |
| Add another | A column with a “Add supplier” button, hidden at 4 columns; it opens a search dialog over the stores list |

**Rules:** at least 2 columns are needed; with 1 the page shows “Pick another supplier to compare” with the add button. Removing a column updates the URL with `replaceState` and the compare set. On phones the table scrolls sideways with the first column fixed and shows a one-time hint (“Swipe to see more”) that fades after 2 seconds.

### 7.9 Verification `/trust/verification`

**Data:** `GET /v1/verification/levels` (server loaded, cached 1 hour).

| Block | Behaviour |
| --- | --- |
| Page title and “On this page” list | Sticky table of contents on desktop with scroll spy; on phones a collapsed “On this page” bar |
| Three levels | Three cards: Registered, Verified, Verified+ with what each checks |
| How verification works | Four numbered steps |
| What you need | A table by business type |
| What a badge does and does not mean | Three notes including the “not a guarantee” note |
| Helpful? | Yes and No buttons; No opens a small text field and sends feedback to a Module 1 contact endpoint |
| Keep reading | Three link cards |
| Apply as a seller | Goes to `/sell/verification` for signed-in owners; others see the sign-in gate or a message that a store is needed first |

### 7.10 Cookie banner (OvCookies)

A fixed bar at the bottom on first visit with two buttons: “Necessary only” and “Accept all”. Necessary only is as easy to press as accept (same size and prominence). Analytics scripts load only after “Accept all”. The choice is stored for 12 months and can be changed later from the footer link “Cookie settings”, which reopens the bar as a dialog.

### 7.11 Seller area `/sell` (design pending)

Built in the Module 1 style with Module 1 components. Pages: `/sell` (checklist and stats), `/sell/store`, `/sell/products` (table with status filter, search, publish toggle), `/sell/products/new` and `/sell/products/[id]` (the product form in section 6), `/sell/certificates`, `/sell/verification` (status, papers, submit). Only members of an exporter or both company see it; others get a page explaining how to add a store. Each page has the same states as above, plus a checklist panel on `/sell` (“Add your logo, add 3 products, upload your registration”) that ticks off by itself from the API data.

## 8. Routing, guest and signed-in views, SEO and sharing

**Route map**

| Route | Access | Load | Notes |
| --- | --- | --- | --- |
| `/` | Public | Server |  |
| `/catalog`, `/catalog/[category]` | Public | Server then client | Filters in the query string |
| `/categories/[slug]` | Public | Server |  |
| `/p/[store]/[product]` | Public | Server | Locked parts need sign in |
| `/stores`, `/s/[store]`, `/s/[store]/passport` | Public | Server | `?tab=` on the store |
| `/compare` | Public | Client after shell | Guest list from `localStorage` |
| `/trust/verification` | Public | Server |  |
| `/me/saved` | Signed in | Client | Design pending |
| `/sell/**` | Signed in, store member | Client | Seller area |

Routes use a slug and not an id. A product or store whose slug changes keeps working: the backend answers with the new slug and the page redirects (301) to it.

**Guards.** `+layout.server.ts` for `/sell` and `/me` reads the session from the cookie (Module 1) and redirects to sign in with `return_to`; a signed-in user without a store sees an explanation, not an error. Guards are also checked by the backend, so hiding a link never replaces a check.

**Guest and signed-in views.** One component renders both. The only differences come from the API (for example `tiers_locked`, `locked` on documents), never from a separate guest copy of the page. A test renders each page with a guest fixture and a user fixture and checks that no locked value appears in the guest page source.

**SEO (public pages)**

| Item | Rule |
| --- | --- |
| Title and description | Built by `seo()` from data, for example a product title “Basmati Rice 1121 Steam, FOB Karachi - Al Noor Foods - Saudaro”, up to 60 characters for the title and 155 for the description |
| Canonical | Clean URL without sort, paging or tracking parameters; filtered catalog pages with more than one filter are `noindex, follow` |
| Structured data | `Product` with `offers` as `AggregateOffer` (low and high price) on products, `Organization` on stores, `BreadcrumbList` everywhere, `CollectionPage` on categories. The price in the markup is the seller’s currency, not the converted one |
| Sitemap | `/sitemap.xml` generated by the server from published products, stores and categories, split into files of 5,000 URLs, rebuilt hourly |
| `robots.txt` | Allows public pages; blocks `/api`, `/sell`, `/me`, `/compare`, and any URL with `?cursor=` |
| Open Graph and Twitter | Image is the first product image (1200 px) or the store cover; a default branded image otherwise; passport pages use a branded card with the store name and level |
| Language and currency | Page language `en`; prices in the markup do not change with the visitor’s currency |
| Not found | Real 404 status and a `noindex` page; removed products return 410 when the API reports `removed` |

**Sharing.** The Share button copies the clean URL and, where the browser supports it, opens the system share sheet with title and link. Passport URLs are stable and carry no user data. The QR code encodes the same URL.

**Links to Module 3 targets.** Buttons that start RFQ, chat or sample flows read their target from `lib/targets.ts` (one constant each) and are guarded by `isFeatureOn('rfq')`. Until a feature is on, the button shows the sign-in gate for guests and the “opens in the next release” dialog for users.

## 9. Responsive plan

Breakpoints are the Module 1 values: 560, 820 and 1024 px. Layouts are built mobile first with CSS grid and container queries; no page depends on a fixed width. Tested widths: 320, 360, 390, 430, 560, 768, 820, 1024, 1280, 1440 and 1920 px, in portrait and landscape on phones and tablets.

| Page | Below 560 (phone) | 560 to 819 | 820 to 1023 (tablet) | 1024 and above |
| --- | --- | --- | --- | --- |
| Header | Logo, search icon that expands to a full width field, cart-like icons, menu button; nav moves into a full screen menu | Same | Search bar inline, nav in a drawer | Full header with top bar, search, nav |
| Home | Hero stacks, illustration below the text; categories 2 columns; featured row swipes with 1.2 cards visible | Categories 3 columns | Hero two columns, categories 4 | Full layout |
| Catalog | 1 card column; filters in OvFilters bottom sheet; sort under the title; applied chips scroll sideways | 2 columns | 2 columns; filters in a left drawer | 3 columns with sticky left panel |
| Category | Tiles 2 per row | 3 | 5 in a row | 5 in a row |
| Product | Gallery full width with dots, then summary, then tabs; bottom bar with price and “Request quotation”; tabs scroll sideways | Same | Two columns (gallery, summary), tabs under | Two columns with sticky summary |
| Stores list | 1 column | 2 | 2 | 3 |
| Store profile | Cover shorter (140 px), actions in a row of icons with a “Send RFQ” button, tiles 2 by 2, tabs scroll sideways | Tiles 4 in a row | Same as desktop | Full layout |
| Passport | Tiles stack 2 by 2, chart full width, deals as cards, side card moves above the timeline | Same | Two columns | Two columns |
| Compare | Horizontal scroll with fixed first column of 120 px and columns of 160 px | Same | Columns share the width | Columns share the width |
| Verification | Table of contents collapses; level cards stack; the business type table becomes stacked cards | Level cards 3 wide | Same | Sticky contents on the left |
| Dialogs | Bottom sheet style (full width, rounded top, drag handle) | Centered, 480 px wide | Centered | Centered |
| Seller forms | One column, sticky save bar | One column | Two columns | Two columns with section list |

**Rules for all sizes**

- Touch targets are at least 44 by 44 px; spacing between targets at least 8 px.
- Text never goes below 12 px; body text is 14 to 16 px (inputs are 16 px on phones so iOS does not zoom).
- Images keep their aspect ratio through `aspect-ratio` so there is no layout shift while loading.
- Hover only styles are paired with focus styles, and anything that needs hover on desktop has a tap or focus path on touch (for example tooltips open on focus and on a tap of the info icon).
- Fixed bars (cookie banner, compare tray, product bottom bar) never stack on top of one another: the order from the bottom is cookie banner, compare tray, product bottom bar, and the page reserves matching bottom padding.
- The safe area insets (`env(safe-area-inset-*)`) are respected on notched phones.
- Landscape phones use the tablet layout rules and shorter overlays (sheet maximum height 90% of the viewport).
- Long words (product names, emails) wrap with `overflow-wrap: anywhere`; numbers use tabular figures.

**Responsive tests.** Playwright runs every public page at 320, 390, 768, 1024 and 1440 px and checks: no horizontal scroll (except compare and the tabs bars), no overlapping fixed bars, every button reachable, and screenshots match the approved baseline within a small tolerance. Real devices checked before release: an iPhone, an Android phone and an iPad.

## 10. Accessibility, performance and security

**Accessibility (target: WCAG 2.2 AA)**

| Area | Rule |
| --- | --- |
| Structure | One `h1` per page, headings in order, landmarks (`header`, `nav`, `main`, `footer`), skip link “Skip to content” as the first focus stop |
| Keyboard | Everything works with the keyboard. Tab order follows reading order. Focus ring is the 2 px brand outline with 2 px offset on every control. Cards are one link; inner buttons are separate stops |
| Overlays | Focus trapped and returned to the trigger on close, Escape closes, background is inert (`inert` attribute), labelled by their title |
| Tabs | Arrow keys move between tabs, Home and End jump, the panel is labelled by its tab |
| Carousels | Region labelled “Featured products”, arrow buttons with names, no auto play, slides announce “3 of 12” |
| Filters | Each group is a `fieldset` with a `legend`. A result count change is announced politely (“124 products”) through a live region, after the debounce |
| Forms | Visible labels, errors linked with `aria-describedby`, required marked in text and not by colour alone |
| Images | Product images use the seller’s alt text or the product title; decorative images have empty alt |
| Chart | Passport bars have a text table equivalent and each bar a label with value |
| Compare table | Real `table` with `th scope` for columns and rows; the tags (“Best price”) are text |
| Colour | Text contrast at least 4.5 to 1 (the token pairs were checked: `--muted` on white is 5.2 to 1); status is never colour alone (icon and word) |
| Motion | Reduced motion respected (section 4) |
| Zoom | Works at 200% text size and 400% page zoom without loss of function |
| Language | `lang` set on the page; the Urdu or other languages are not in Module 2 |

Tests: `axe` runs in Playwright on every page and overlay in CI and fails on any serious issue; a manual pass with a screen reader (VoiceOver and NVDA) covers catalog filtering, product detail, compare and the sign-in gate before release.

**Performance budgets (mobile, 4G, mid range phone)**

| Metric | Target |
| --- | --- |
| Largest Contentful Paint | Under 2.5 s on Home, Catalog and Product (hero or first product image) |
| Interaction to Next Paint | Under 200 ms for filter changes and tab switches |
| Cumulative Layout Shift | Under 0.05 (fixed image ratios, skeletons the real size, reserved space for bars) |
| JavaScript per route | Under 120 KB compressed for public pages (Embla and QR code load only where used, through dynamic import) |
| Image sizes | The right `srcset` size; first product image preloaded with `fetchpriority="high"`, all others `loading="lazy"` and `decoding="async"` |
| Fonts | Inter variable subset (Latin), `font-display: swap`, preloaded |
| Requests per page | Under 30 on first load |

How the budgets are kept: route level code splitting; the compare, QR code, zoom dialog and seller area are lazy loaded; icons are imported one by one (no icon pack); the build fails if a route grows by more than 10% (a size check in CI); a Lighthouse run on Home, Catalog and Product in CI warns when a score falls under 90.

**Security (frontend)**

| Risk | Rule |
| --- | --- |
| Script injection | No `{@html}` (lint rule). All user text is shown through Svelte escaping. JSON-LD is written with `JSON.stringify` and `<` escaped |
| Content Security Policy | Strict policy from Module 1 with nonces; images allowed from the media domain only; no inline event handlers |
| Open redirect | `return_to` and `intent` are checked: path only, starts with `/`, not `//`, not a full URL |
| Tokens | Only httpOnly cookies; nothing secret in `localStorage` (only the guest compare and saved ids and the cookie choice) |
| Request forgery | Origin check on every non-GET call through the website server; same site cookies |
| Locked data | A guest page never contains locked values, even hidden in the page data; checked by the guest fixture test |
| Document links | Requested on click, opened immediately, never put in the page address or kept in the cache |
| Uploads | Checked in the browser for comfort, again by the backend; the browser never talks to the storage service directly |
| Third party scripts | None in Module 2 except optional analytics after cookie consent, loaded with `async` and a subresource policy |
| Links to outside sites | Store websites (if shown) use `rel="noopener noreferrer nofollow ugc"` |
| Scraping | The website adds nothing the API does not already limit; rate limit errors are shown calmly (section 5) |
| Errors | The error page shows the request id only, never a stack trace or a backend message that was not meant for users |

## 11. Project structure, testing and definition of done

**Folders added by Module 2 (inside the Module 1 app)**

| Path | Holds |
| --- | --- |
| `src/routes/(public)/` | Home, catalog, category, product, stores, store, passport, compare, trust pages |
| `src/routes/(app)/sell/` and `(app)/me/` | Seller area and saved items (signed in) |
| `src/lib/api/marketplace/` | Query and mutation factories, one file per area, plus `keys.ts` |
| `src/lib/components/market/` | `ProductCard`, `StoreCard`, `VerifiedBadge`, `PriceTiers`, `Gallery`, `FilterPanel`, `CompareTable`, `BarSeries` and the rest of section 3 |
| `src/lib/components/overlays/` | `SignInGate`, `FilterDrawer`, `CompareTray`, `CookieBanner`, `ReportDialog`, `NextReleaseDialog`, `ZoomDialog` |
| `src/lib/filters/` | `filtersFromUrl`, `filtersToUrl`, Zod schemas, group maps (Incoterm groups) |
| `src/lib/stores/` | Guest compare and saved lists (Svelte stores backed by `localStorage`) |
| `src/lib/format/` | `formatMoney`, `formatQty`, `formatDate`, `initials` |
| `src/lib/seo/` | `seo()` and the JSON-LD builders |
| `src/styles/` | `tokens.css` and `motion.css` (shared with Module 1) |

**Build order**

| Step | Work | Done when |
| --- | --- | --- |
| 1 | Motion tokens, overlay animation rules, `Skeleton`, `EmptyState`, `ErrorState`, toast | Overlays in `/dev/components` open and close with the specified timings |
| 2 | Marketplace API layer, filters in URL, money and quantity formatters | Unit tests pass; the mock server (MSW) returns catalog data |
| 3 | `ProductCard`, `StoreCard`, `VerifiedBadge`, `RatingStars` | Match the design boards at 1280 and 390 px in a visual test |
| 4 | Header search, mega menu, Home | Home matches the design; LCP under budget |
| 5 | Catalog, `FilterPanel`, filter drawer, chips, sort, load more, compare tray, OvCompare | Filter flows, back button and shared link all restore the same state |
| 6 | Category page and Stores list | Pass visual and axe tests |
| 7 | Product detail: gallery, tiers, estimate, tabs, documents, sign-in gate | Guest and user fixtures render correctly; locked data absent for guests |
| 8 | Store profile and passport | Empty and full states work; the QR code scans |
| 9 | Compare page and guest to user merge of lists | Add, remove, share and merge tested |
| 10 | Verification page, cookie banner, report and share | Text comes from the API; the cookie choice persists |
| 11 | Seller area (after design approval) | A test seller can publish a store and a product with images and documents |
| 12 | SEO, sitemap, performance and responsive pass, real device checks | Budgets and the checklist below are green |

**Test plan**

| Kind | Tool | Covers |
| --- | --- | --- |
| Unit | Vitest | Filter parsing and clean up, URL building, `formatMoney`, tier selection, compare tags, `return_to` check, guest list merge |
| Component | Vitest and Testing Library | Each shared component in every state (loading, empty, error, locked, long text, missing values) |
| Visual | Playwright screenshots | Every page and overlay at 390, 768 and 1280 px against the approved design capture |
| Flow (end to end) | Playwright | Guest finds a product through filters, opens it, hits the gate, signs in, returns; save and compare; document link; seller publishes a product |
| Accessibility | axe in Playwright, manual screen reader pass | Section 10 |
| Motion | Playwright with tracing | Open and close of each overlay finish within their token time; reduced motion removes transforms |
| Performance | Lighthouse CI, bundle check | Section 10 budgets |
| Contract | Types generated from the OpenAPI file | A changed backend field fails the build |
| Network faults | MSW | 401 with refresh, 403, 404, 409, 429 with `Retry-After`, 500, timeout, offline |

**Definition of done for the Module 2 frontend**

- [ ] Every page and overlay in section 1 is built and matches its design board at 390, 768 and 1280 px.
- [ ] Each open and close in section 4 uses the listed timing and curve, and reduced motion is honoured.
- [ ] Filters, sort, tab and paging state live in the URL and survive refresh, back and a shared link.
- [ ] Guest pages contain no locked data; the sign-in gate returns the user to the same place and action.
- [ ] All figures come from the API; null values hide their block; no sample numbers remain.
- [ ] Loading, empty, error and offline states exist for every list and page.
- [ ] axe reports no serious issue; the keyboard and screen reader passes are recorded.
- [ ] Performance budgets are met on the mid range phone profile; scrolling and drawer motion hold 60 frames per second.
- [ ] ESLint, Prettier, `svelte-check` and the no-`{@html}` rule pass in CI.
- [ ] Boards missing in section 3 are designed and the seller area is reviewed against them.

**Open decisions for the product owner**

1. Approve the seller area design before step 11.
2. Confirm the `/sell` path and the store address pattern `/s/[store]`.
3. Decide whether “Online now” and “Replies in 4 h” ship with Module 3 (chat) or are removed from the design.
