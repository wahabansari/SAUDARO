# SAUDARO Frontend Architecture: Module 4 (Orders, Payments and Disputes)

Dec 23, 2026 · @Muhammad Wahab Ansari

Design artifact: [SAUDARO Website Pages](https://claude.ai/artifact/NuAXsVciZQnz2uZfdn18SS), the six Module 4 boards and four overlays. Backend: [Module 4 backend doc](https://claude.ai/artifact/CFZW6oYyGL1nnYcbC4CLuP). Earlier frontend docs: [Module 2](https://claude.ai/artifact/Bc2vSxLivq9foYfiNmYJQJ), [Module 3](https://claude.ai/artifact/JFffsy8UZkaz1KRkfzvNwh).

## 1. Scope and how to read this doc

This doc tells a junior developer how to build every Module 4 screen in SvelteKit: what loads, what each button does, what animates, what can go wrong and what to show. Module 4 is the part of Saudaro where an agreed deal becomes an order: tracking, payments, documents, problems (disputes) and reviews. **Saudaro never holds or moves money.** The buyer pays the seller directly; the screens only record instructions, proof and confirmation. Every sentence on screen must keep saying that.

**How to use this doc**

1. Read sections 1 to 5 once. They are the rules for the whole module.
2. Build pages in the order of section 13. For each page read its part of section 8, the forms in section 7 and the edge cases in section 9.
3. Open the design artifact (link under the title) next to your code and match it.
4. Use the backend doc (link under the title) for exact routes, fields and error codes. Everything here uses those names.
5. Before each pull request, run the checklist in section 13.

**Words used in this doc**

| Word | Meaning |
| --- | --- |
| Order | The deal after both sides agreed, with a number like `ORD-2026-0192` |
| Milestone | One of six steps of the order: Confirmed, Payment gate, Production, Inspection, Shipped, Delivered |
| Payment step | One instalment of the payment plan, such as “Before shipment, 40%” |
| Proof | The receipt the buyer uploads after paying |
| Instructions | The seller’s bank details shared for one order |
| Slot | One document the order needs, such as “Packing list” |
| Dispute | The formal “Report a problem” case |
| Side | Which company the signed in user belongs to for this order: buyer or seller. The page changes by side |
| Flag | `dispute_open` and `payment_on_hold` on an order |

**Pages, routes and overlays**

| Design board | Route | Who sees it |
| --- | --- | --- |
| Tracking | `/orders/[id]` | Buyer and seller |
| Payments | `/orders/[id]/payments` | Buyer and seller (different content) |
| OrderDocuments | `/orders/[id]/documents` | Buyer and seller |
| RaiseDispute | `/orders/[id]/dispute/new` | Buyer and seller |
| WriteReview | `/orders/[id]/review` | Buyer |
| BankDetails | `/account/payments` | Seller owner or admin |
| OvPaymentProof | Overlay on Payments | Buyer |
| OvPaymentReceived | Overlay on Payments | Seller |
| OvCancelOrder | Overlay on Tracking | Both |
| OvGoodsReceived | Overlay on Tracking | Buyer |
| Missing board: orders list | `/orders` | Both |
| Missing board: dispute page | `/disputes/[id]`, list at `/disputes` | Both |
| Missing board: refund card | Part of Tracking and Payments | Both |

`[id]` is the order id; the page also opens by number (`/orders/ORD-2026-0192`) and the router redirects to the id. Staff screens are not part of this module.

**Out of scope:** invoices (Module 5, the invoices box on Tracking stays hidden until it is on), staff tools, carrier tracking maps (the route map says “available after booking” and shows only text), payment gateways, SMS and WhatsApp.

**Golden rules (never break these)**

1. The server decides. The client never works out a status, an amount or a permission; it shows what the API returned and hides or disables buttons from the flags the API sent.
2. No money maths in the browser. Amounts are strings from the API and are only formatted with `formatMoney`. Never add, multiply or compare amounts in JavaScript.
3. Bank details, receipts and evidence are secrets. They never go into the query cache for longer than the screen needs, never into `localStorage`, logs, URLs or analytics (section 5).
4. Never write or show “we hold”, “we release”, “escrow” or “protected funds”. The words come from the design and the backend doc.
5. Every action that changes an order, a payment or a dispute sends an `Idempotency-Key`, is disabled while sending, and shows the server’s reason when refused.
6. Dangerous actions (cancel order, confirm money received, goods received, send dispute) always open a confirm overlay that says what will happen.
7. Every page has loading, empty, error and normal states, and works on a phone.

## 2. Stack

Everything from Modules 1 to 3 is reused without change: SvelteKit 2 with Svelte 5 runes, TypeScript strict, plain CSS tokens, Bits UI, Phosphor duotone icons, Inter, TanStack Query for Svelte, `openapi-fetch` with generated types, `sveltekit-superforms` with Zod, `libphonenumber-js`, the cookie session through the SvelteKit server, the live stream (`LiveConnection` from the Module 3 doc), `idb-keyval`, Vitest, Testing Library, Playwright, axe and MSW. Module 4 adds almost nothing.

| Tool | Used for | How |
| --- | --- | --- |
| `Intl.NumberFormat` | Money | One helper `formatMoney(amount, currency)` from Module 2. JPY shows no decimals. Takes the string from the API |
| `Intl.DateTimeFormat`, `Intl.RelativeTimeFormat` | Dates, “2 days left”, “Due 24 Dec” | `lib/format/date.ts` from Module 3. Dates come as UTC and show in the user’s time zone |
| Module 2 `FileUpload` | Receipts, documents, evidence, review photos | Uploads first to `POST /v1/uploads`, gets a `file_token`, then the form sends the token. Progress, cancel and retry are built in |
| `jszip` is **not** used | ZIP download | The server streams the ZIP; the button is a normal download link with a fresh request |
| `Clipboard API` | Copy buttons on bank details | Only after the user clicks; the value is requested from the reveal call at that moment (section 5) |
| `idb-keyval` | Unsent form backups | Dispute draft text and review text only. Never payment data |
| Svelte `transition:`, `animate:flip`, CSS only | Motion | No animation library |
| `qrcode` | Not needed here |  |

No charting library: the one progress bar and the document progress are plain CSS.

**Rendering choices**

| Pages | Render | Why |
| --- | --- | --- |
| All Module 4 pages | Client rendered after the signed in shell loads | Private, live data, no search value |
| The shell and the first data | The SvelteKit `load` function fetches the order on the server with the user’s cookie, so the first paint already has data | Faster first view |

Every Module 4 response and page is `Cache-Control: private, no-store`, `noindex`. Nothing here is ever public.

## 3. Design fidelity

Build each page to match its board: layout, spacing, colours, type, icons and component shape. Use the tokens in `tokens.css` (Module 2 doc, section 3); never type a colour or pixel value that is not a token. Status colours: done and confirmed use `--ok`, waiting and your turn use `--warn`, problems and cancel use `--bad`, everything else neutral. A status is always shown with an icon and a word, never colour alone.

**Components Module 4 builds**

| Component | Appears on | What it must do |
| --- | --- | --- |
| `OrderHeader` | Tracking, Payments, Documents | Number, status chip, product and quantity, store and place, placed date, buttons Message seller, Report a problem (Create invoice stays hidden until Module 5) |
| `MilestoneTracker` | Tracking | Six steps in a row with icon, label and date (“Due 24 Dec”, “ETD 29 Dec”); done = filled tick, current = brand ring, later = grey; a line joins them and fills up to the current step |
| `CurrentStepCard` | Tracking | Title (“Production: milling and packing”), progress bar with percent, due date and days left |
| `FactCard` | Tracking | Order value, payment, route, estimated arrival as small label and value pairs |
| `TaskList`, `TaskRow` | Tracking | “What you need to do” with a count chip; each row has a title, a reason line and one action button |
| `ActivityList` | Tracking, Payments | Dated lines, newest first, with actor and time; loads older lines on request |
| `ShipmentCard` | Tracking | Booking number, container, carrier, ports; “Not yet booked” states; route line is text only |
| `DocSummaryCard` | Tracking | “2 of 8 ready” with rows and chips (Ready, Pending), link Open checklist |
| `PaymentSummaryCard` | Tracking | Terms, total, status chip, short note, link to Payments |
| `PaymentPlan`, `PlanStep` | Payments | Terms heading, total and confirmed and remaining, then each step with percent, amount, due text and a status chip (Confirmed, Your turn, Not started, On hold, Partial, Overdue) |
| `PayStepper` | Payments | Four small steps: Details shared, Pay from your bank, Send proof, Seller confirms; the current one is highlighted |
| `BankCard` | Payments, BankDetails preview | Holder, bank, IBAN (masked), SWIFT, reference, each with a Copy button |
| `ProofForm` | Payments, OvPaymentProof | Amount, currency, date, bank reference, receipt drop zone, “Check before you pay” callout, submit button |
| `SafetyCallout` | Payments, BankDetails | Warm coloured box with an icon and 1 to 3 short lines |
| `PaymentSidebar` | Payments | Summary, Pay safely list, “Something wrong?” box with Report a problem, “Getting paid?” box |
| `DocSlotRow`, `PhaseGroup` | Documents | Group header with count (“3 of 4 done”); rows with name, provider, due and a status chip and one action |
| `DocProgress` | Documents | Number “3/11” and a bar, text “8 documents still to come” |
| `IssueBanner` | Documents | Warm box with the issue sentence and a Review button |
| `ChecklistCard` | Documents | “UAE import: what customs ask for” list and a note that the clearing agent has the final list |
| `ProblemTypeCards`, `OutcomeCards` | Dispute | Selectable cards (radio behaviour) with icon and label |
| `NextStepsCard` | Dispute | Numbered “What happens next” with the real deadlines |
| `RatingRow` | Review | Label, hint and five stars; keyboard and touch friendly |
| `ChoiceChips` | Review, BankDetails | Yes, Maybe, No; method cards with check state |
| `StatusChip` | Everywhere | One component for all statuses of orders, steps, documents, disputes and refunds |
| `ConfirmOverlay` | All overlays | Title, short text, optional fields, two buttons, spinner state |

**Where the design must change**

| Board | In the design | In the build |
| --- | --- | --- |
| Tracking, payment note | “...or through a licensed escrow partner if you choose protected payment” | Remove. Show “Saudaro records payment status. Funds move through your bank.” |
| Tracking, trade assurance line | “Raise a dispute within 7 days of delivery” | “Report a problem any time before the order is completed. Goods count as accepted 7 days after delivery.” |
| Tracking, buttons | “Create invoice”, the Invoices box | Hidden until Module 5 is on |
| Tracking, route | “Route map ... available after booking” | Text only, no map in this version |
| Tracking, tasks | Book third party inspection, Confirm shipping instructions | Each opens a small overlay (missing boards, below) |
| Payments | Inline form and also OvPaymentProof | Same `ProofForm`. Inline on desktop. In an overlay on phones and when started from a Tracking task |
| Payments | “Pay safely” list | Keep. Add the line “Never pay to a personal account” |
| OvPaymentReceived | Not yet, Yes money received | Three choices: Money received, Different amount (shows an amount field), Not received (shows a note field). The wording “Not yet” becomes “Not received” |
| BankDetails, “Ask for a code” | A 6 digit code to your phone | “Ask me to confirm my password before details are shown” |
| BankDetails, “Type it in each deal” | Paste details in the deal chat | “Fill a form for each deal. Nothing is saved on your profile.” Details never go through chat |
| BankDetails, “Changes apply to new deals only” | One line | Keep, and add on the order’s Payments page a button “Update details for this order” for the seller |
| RaiseDispute | One form for buyers | Sellers get the kinds Payment problem and Something else and the outcome More time or Partial payment |
| RaiseDispute, “A dispute pauses the next payment” | Says pauses | “The next payment step is put on hold on both sides” |
| WriteReview | “Show my name as: company” | A choice: company name or “Verified buyer”. “Save as draft” works |
| All boards | `ORD-0181` and `ORD-2026-0192` | One format `ORD-YYYY-NNNN`; references `ORD-2026-0192-M2` |

**Boards still missing (build them with the components above and mark “needs design review”)**

| Missing | Needed for |
| --- | --- |
| Orders list with tabs and counts | `/orders` |
| Seller view of Payments: share details form, waiting for proof, confirm | Payments |
| Changed details warning and the buyer’s “I confirmed by phone” tick | Payments |
| Password check dialog | BankDetails, share and reveal |
| Production progress updater, shipment form, mark shipped and mark delivered dialogs | Tracking, seller |
| Inspection form and shipping instructions form | Tracking, buyer |
| Upload document dialog with the key fields, and the issue compare dialog | Documents |
| Refund card with Sent, Confirm, Not arrived | Tracking, Payments |
| Dispute page: timeline, evidence, reply form, staff proposal with Accept and Reject | `/disputes/[id]` |
| Orders and disputes empty and error states | All lists |
| Phone layouts for Tracking, Payments, Documents | All pages |

## 4. Motion and component behaviour

Use the motion tokens from Module 2 (`--ease-out`, `--ease-in`, `--ease-move`, `--t-fast` 120 ms, `--t-base` 180 ms, `--t-open` 260 ms, `--t-close` 180 ms). Same rules: animate only `opacity` and `transform`, closing is faster than opening, reduced motion removes movement and keeps a short fade. Dialogs, popovers, tooltips, toasts and drawers behave as in the Module 2 doc, section 4. Money screens are calm: no bounce, no confetti, no sound. Motion shows what changed; it never celebrates.

**Tracking page**

| Element | Behaviour |
| --- | --- |
| Milestone line | On first load the line fills from the first step to the current one in 400 ms (`transform: scaleX`, origin left). On later visits it is already filled, with no animation |
| A milestone becomes done (live event) | The ring turns into a filled circle over 180 ms and the tick draws with a 250 ms stroke animation; the line extends to the next step in 300 ms; the next step gets the brand ring |
| Production progress bar | Width is a `scaleX` bar. When the seller updates progress, the bar moves smoothly in 300 ms and the percent text changes with a 120 ms cross fade. Under reduced motion it jumps |
| Days left text | Plain text, changes at midnight; turns amber under 3 days and red when overdue, always with the words |
| Task list | A done task fades and collapses (180 ms) and the count chip changes with a small pop (scale 0.9 to 1, 150 ms). A new task slides in from the top (180 ms) with a 600 ms tint |
| Activity list | A new line fades in and rises 8 px (180 ms) with a 600 ms tint. If the user has scrolled the page, nothing moves; no jump |
| Shipment card | “Not yet booked” changes to the real values with a 180 ms cross fade |
| Document summary chips | Pending to Ready: chip cross fade 150 ms, counter text “2 of 8 ready” changes in place |
| Flags | When `dispute_open` becomes true a banner slides down under the header (180 ms); when false it slides up |
| Skeletons | Shown only after 200 ms of loading and at least 300 ms long, same size as the real blocks |

**Payments page**

| Element | Behaviour |
| --- | --- |
| Plan step status | Chip cross fades (150 ms) when the status changes. A step becoming “Your turn” opens its detail panel with the height motion of the accordion (220 ms, closing 180 ms) |
| Locked step | Greyed, lock icon, no hover effect, no motion on click; clicking shows a small tooltip “Opens when production is complete” |
| `PayStepper` | The active step circle fills in 180 ms; going to the next step happens when the data says so (for example, after proof is sent), never because of a timer |
| Copy buttons | On click the icon changes to a tick for 1.5 s with a 120 ms swap and a tooltip “Copied”; then back. If the value is still loading from the reveal call, the button shows a small spinner (never longer than 3 s) |
| Revealing masked values | The mask dots stay; nothing on screen is replaced by the full value (only the clipboard receives it), so nothing animates |
| Proof form | Receipt drop zone border and background change in 120 ms on drag over. Upload shows a thin progress bar under the file name; on success a tick appears; Remove fades out the row |
| Submit proof | Button shows a spinner (width stays the same); on success the form collapses (220 ms), the step chip changes to “Proof sent, waiting for seller” and the toast “Proof sent” appears |
| Seller confirms | The overlay buttons show a spinner; on success the overlay closes (180 ms), the step chip changes to Confirmed with the tick drawing (250 ms), the next step opens |
| Changed details banner | Slides down 180 ms with a warm tint; the acknowledge tick box shows its check with a 120 ms draw; when ticked the new details cross fade in (180 ms) |
| Overdue | A small red dot pulse is **not** used; overdue is only text and colour |

**Documents page**

| Element | Behaviour |
| --- | --- |
| Phase groups | Three groups open by default for the first phase with open items, others collapsed. Open and close with accordion motion (220 and 180 ms); the count text stays visible |
| Upload | The row shows a progress bar under the name; on success the chip changes (150 ms), the group count and `DocProgress` update, and the bar grows in 300 ms |
| Issue banner | Appears with a 180 ms slide down when an issue is found, and slides up when fixed; the Review button opens the compare dialog |
| ZIP download | The button shows a spinner while the browser starts the download (up to 5 s), then returns to normal; no progress percent (the server streams) |

**Forms, dispute and review**

| Element | Behaviour |
| --- | --- |
| Dispute stepper | Same wizard motion as Module 3: old step fades out and moves 12 px left (120 ms), new one fades in from 12 px right (180 ms); focus goes to the step heading |
| Problem type and outcome cards | Selecting changes border and background over 120 ms and shows a check with a small pop (150 ms) |
| Stars | Hover fills up to the hovered star in 80 ms; click sets it; a half pressed state on touch; no bounce |
| Overlays | Dialog motion from Module 2 (260 ms open, 180 ms close); bottom sheets on phones. While a request runs, Escape, backdrop click and the close button do nothing |
| Draft saved | A small “Saved” text with a tick fades in for 2 seconds |
| Toasts | Standard toast, 4 seconds, with an action link when useful (“View”) |

**Rules a junior developer must follow**

1. Never animate `height`, `top` or `left` of things inside a form or a list the user is typing in or scrolling.
2. Never show an optimistic state for money, status or permission. The UI changes only after the server answers or an event arrives.
3. Every moving thing has a reduced motion version: a short fade only.
4. When more than 10 events arrive in a second (a catch up), apply them without animation.
5. Test with the CPU throttled 4 times; the pages must still scroll and type smoothly.

## 5. Payment flow, live updates and secrets on the client

This is the most sensitive part of the module. Read it before building any Payments or BankDetails screen.

*Diagram: Only the seller checking their own bank completes a payment step (one payment step · buyer, page and seller)*

Buyer\
Saudaro page\
Seller\
Shares bank details for this order\
Step becomes Due buyer sees masked details\
Pays from own bank writes the reference\
Uploads the receipt and sends proof\
Step is Proof sent seller gets a task\
Checks own bank then decides\
Step Confirmed next step opens\
Different amount: the step becomes Partial and stays open for the rest.\
Not received: the step goes back to Due and the buyer can send new proof.

The picture shows one payment step from both sides. The seller shares details once per order, the buyer pays in their own bank (outside Saudaro), sends proof, and the seller decides after checking their own bank statement. The client only displays these states and sends the actions; it never moves a step by itself.

**What the Payments page shows, by side and step status**

| Step status | Buyer sees | Seller sees |
| --- | --- | --- |
| `locked` | Greyed step with the unlock rule in words | Same |
| `due`, details not shared | “Waiting for the seller to share payment details” | The share details form (use the profile template, or fill the form) |
| `due`, details shared | The bank card, reference and the proof form | “Waiting for the buyer to pay” and the button “Update details for this order” |
| `due`, details changed in the last 48 hours | A warm banner, the tick “I confirmed the change by phone”; the new details stay hidden until it is ticked | The same banner text so both sides see it |
| `proof_sent` | “Proof sent. Seller confirms: usually in 1 day” and a link to the receipt | The proof, a link to the receipt and the three decision buttons |
| `partial` | Amount confirmed so far, amount still due, the proof form again | Same numbers; waiting for the buyer |
| `lc_opened` (L/C only) | “L/C opened” with the L/C number | Button “Confirm bank paid” |
| `confirmed` | Green chip, date, amount | Same |
| `on_hold` | “On hold: a dispute is open” with a link to it; no pay button | Same |
| `cancelled` | Greyed with “Order cancelled” | Same |

**Live updates.** The Module 3 `LiveConnection` already runs. Module 4 only adds handlers in `lib/live/handlers.ts`:

| Event | What to do |
| --- | --- |
| `order.updated` | Invalidate `['order', id]` and the orders list; patch the order row counts in place |
| `payment.updated` | Invalidate `['order', id, 'payments']` and `['order', id, 'refunds']`; if the proof overlay is open for that step, close it and show a toast that the status changed |
| `document.updated` | Invalidate `['order', id, 'documents']` |
| `dispute.updated` | Invalidate `['dispute', id]`, `['disputes']` and `['order', id]` (flags) |

Events carry only ids. Handlers are safe to run twice. A page that is open refetches at most once every 2 seconds, however many events arrive. When the tab is hidden for more than 2 minutes the page refetches once on return.

**Handling secrets (bank details, receipts, evidence)**

| Rule | How |
| --- | --- |
| Masked by default | The API sends the IBAN masked (first two and last four characters). Show it exactly as sent; never try to unmask or re-mask it |
| Copy needs the reveal call | A Copy button calls `POST /v1/orders/{id}/payment-instructions/reveal` with the field name, writes the answer straight to the clipboard with `navigator.clipboard.writeText`, and drops the variable. The value is never put in state, in the query cache, in the DOM, in a log or in an error report |
| If the clipboard is blocked | Show the message “Your browser blocked copying. Type the value from the bank card” and offer a “Show for 10 seconds” button that reads the same reveal call and displays the value in a box that clears itself after 10 seconds and when the tab is hidden |
| Reveal limit | The API allows 20 reveals an hour. On `RATE_LIMITED` show “Too many copies. Try again in a few minutes” |
| No storage | Nothing from Payments or BankDetails goes into `localStorage`, `sessionStorage` or IndexedDB. The BankDetails form has `autocomplete="off"` and `data-lpignore` on every field |
| Cache | Payment queries use `gcTime: 0` (removed as soon as the page closes) and `staleTime: 0`; receipts and evidence are fetched through a fresh 60 second link at each click and never saved |
| Leaving the page | When the user leaves Payments or BankDetails the payment queries are removed from the cache |
| Screens and sharing | Pages are `noindex`, `no-store`, and carry no Open Graph tags |
| Logs and analytics | Never send amounts, references, file names or details; events are limited to “payment page opened” and “proof sent” with the order id |

**Password check (re-authentication).** When the API answers `REAUTH_REQUIRED`:

1. Open the `ReauthDialog`: one password field, the text “Confirm your password to continue”, buttons Cancel and Confirm.
2. Send `POST /v1/me/reauth` with the password. Never keep it in state after the call; clear the field at once.
3. On success the API returns `reauth_until`; run the original action again automatically.
4. On a wrong password show “That password is not right” (and the number of tries left if the API sends it). After 5 wrong tries the API pauses the user for 15 minutes; show the time and disable the field.
5. Cancel stops the action and leaves the page as it was.

**Time.** All countdowns and “due in 2 days” use the server time offset from Module 3 (`serverTime.ts`), so a wrong computer clock never shows a wrong date.

## 6. Data layer

Data comes through `openapi-fetch` with the generated types and is cached by TanStack Query. Components never call `fetch`; they use the queries and mutations in `lib/api/orders.ts`, `payments.ts`, `documents.ts`, `disputes.ts` and `reviews.ts`. Every key starts with the signed in company id, so switching company never shows old data. On sign out call `queryClient.clear()`.

**Query keys**

| Data | Key (after the company id) | Stale time | Notes |
| --- | --- | --- | --- |
| Orders list | `['orders', {role, status, needs_action, q}]` | 30 s | `useInfiniteQuery`, keyset paging; tab counts come with it |
| One order | `['order', id]` | 15 s | The detail call (order, milestones, tasks, shipment, summaries, last 20 activity lines) |
| More activity | `['order', id, 'activity']` | 30 s | Infinite, older lines |
| Payments page | `['order', id, 'payments']` | 0 | `gcTime: 0`; refetched on every event and on focus |
| Refunds | `['order', id, 'refunds']` | 0 | `gcTime: 0` |
| Documents | `['order', id, 'documents']` | 30 s | Slots, progress, issues |
| Disputes list | `['disputes', {status}]` | 30 s |  |
| One dispute | `['dispute', id]` | 15 s | Events, evidence, proposal |
| Review | `['order', id, 'review']` | 60 s | Eligibility, draft |
| My tasks | `['me', 'tasks']` | 30 s | Header badge and dashboard |
| Payment settings | `['payment-settings']` | 0 | `gcTime: 0`; details masked |
| Public reviews and passport | `['store', slug, 'reviews']` | 60 s | From Module 2 |

**Rules for queries**

1. `gcTime: 0` and `staleTime: 0` for everything in the Payments and BankDetails area (section 5).
2. Retry reads 2 times on network errors and 5xx, never on 4xx.
3. `refetchOnWindowFocus: true` for the order, payments, documents and dispute queries, so a user who returns to the tab sees the latest status.
4. `select` a small piece when a component needs only part of the data (the header badge reads only the task count).
5. Keep server types as they come. Do not copy server data into your own stores; derive values with `$derived`.

**Mutations (none is optimistic)**

Nothing in this module changes the screen before the server answers. Money, status and permissions are never guessed. Buttons show a spinner and stay the same width.

| Action | Call | After success |
| --- | --- | --- |
| Production progress | `PATCH /v1/orders/{id}/production` | Replace the order in the cache with the answer |
| Save shipment, inspection, shipping instructions | `PUT` or `POST` as in the backend doc | Invalidate `['order', id]` |
| Mark shipped | `POST .../ship` (**IK**) | Invalidate the order, documents and payments |
| Mark delivered, goods received | `POST .../delivered`, `.../goods-received` (**IK**) | Invalidate the order, payments and review |
| Cancel order | `POST .../cancel` (**IK**) | Invalidate the order, payments, refunds, orders list |
| Share or update payment details | `POST .../payment-instructions` (**IK**) | Invalidate payments |
| Acknowledge changed details | `POST .../payment-instructions/ack` | Invalidate payments |
| Send proof | `POST /v1/payment-steps/{id}/proofs` (**IK**) | Invalidate payments and the order; toast “Proof sent” |
| Withdraw proof | `DELETE /v1/payment-proofs/{id}` | Invalidate payments |
| Seller decision | `POST /v1/payment-proofs/{id}/decision` (**IK**) | Invalidate payments, the order and tasks |
| L/C paid | `POST /v1/payment-steps/{id}/lc-paid` (**IK**) | Same |
| Refund sent, confirmed, not arrived | `POST /v1/refunds/{id}/...` (**IK**) | Invalidate refunds and the order |
| Upload a document file | `POST /v1/orders/{id}/documents/{code}/files` (**IK**) | Invalidate documents, the order |
| Accept proforma or contract | `POST /v1/order-documents/{id}/accept` | Invalidate documents |
| Acknowledge an issue | `POST /v1/order-document-issues/{id}/acknowledge` | Invalidate documents |
| Create, edit, send a dispute | `POST /v1/orders/{id}/disputes`, `PATCH`, `.../send` (**IK**) | Invalidate disputes, the order |
| Add evidence, reply, request review, decide on a proposal, agree, withdraw | The dispute routes (**IK** where marked) | Invalidate the dispute and the order |
| Save review draft, publish | `PUT`, `POST .../publish` (**IK**) | Invalidate the review and the passport reviews |
| Store reply | `POST /v1/reviews/{id}/reply` | Invalidate the store reviews |
| Save payment settings | `PUT /v1/payment-settings` | Invalidate settings |

**Idempotency keys.** Use one helper, `useIdempotencyKey()`. It makes a key with `crypto.randomUUID()` when a dialog or form opens, keeps it for every retry of the same action, and makes a new key only after a success or when the user changes the content after a 4xx error. A double click therefore always sends the same key.

**File uploads.** Files go first to `POST /v1/uploads` and give a `file_token`; the form sends only the token. A token that has expired makes the file chip show “Upload again”. The form cannot be sent while any chip is uploading or failed.

**Money in the cache.** Amounts stay strings. `formatMoney` is the only code that turns them into text. There is no addition, no percentage and no comparison of amounts in the client.

**Errors.** One helper turns the API error envelope into: a field error (forms), a banner (page level) or a toast (actions). The full table of codes is in section 9. For 5xx errors show a small “Copy error code” link with the `request_id`.

## 7. Forms and validation

Every form uses `sveltekit-superforms` with a Zod schema in `lib/schemas/`. The limits are the same as the backend doc, section 10; the server is the final judge and its `field_errors` show under the matching field. The one new package of this module is `ibantools` (small), used to check IBAN structure in the browser; the server checks again.

**Rules for all forms**

1. Validate a field on blur and the whole form on submit; show an error only after the field was touched or a submit was tried.
2. Trim text. Show a counter for long text (“412 / 3000”).
3. Never disable the submit button because the form is invalid; disable it only while sending. The user presses it and sees what is wrong; the first invalid field scrolls into view and gets focus.
4. Amount inputs use `inputmode="decimal"`, accept a comma or a point, show the currency code beside them, and allow only the decimals of the currency (2, or 0 for JPY). They send a string.
5. Warn before leaving a form with unsaved changes (dispute and review text are also backed up to IndexedDB; payment forms are never backed up).
6. Every submit sends an `Idempotency-Key` (section 6).

**Proof of payment (`ProofForm`, `OvPaymentProof`)**

| Field | Rule |
| --- | --- |
| Amount | Required, above 0. Starts with the step amount filled in; the user can change it |
| Currency | Required, one of USD, EUR, GBP, AED, PKR, INR, CNY, JPY; starts with the order currency. A different currency shows “Different from the order currency. The seller confirms the amount received” |
| Payment date | Required, not in the future, not before the order date |
| Bank reference | Optional, up to 60 characters; letters, digits, space and `- _ / .` |
| Receipt | Required, one file, PDF, JPG or PNG, 10 MB |
| Callout | “Check before you pay” is always shown above the button, and the account name check text stays visible |

Errors: `PROOF_PENDING`, `PROOF_REUSED`, `PROOF_DATE_INVALID`, `STEP_NOT_DUE`, `STEP_ON_HOLD` (section 9).

**Seller decision (`OvPaymentReceived`)**

| Choice | Extra field | Rule |
| --- | --- | --- |
| Money received | None | The overlay text stays: “Confirm only after you see the money. A receipt can be edited. Check your own bank statement.” |
| Different amount | Amount received in the order currency | Above 0, currency decimals, up to the step amount times 1.5 |
| Not received | Note | 5 to 500 characters |

The three choices are radio cards; only the chosen one shows its field. The confirm button changes its words with the choice (“Confirm money received”, “Confirm amount”, “Tell the buyer”).

**Share payment details (seller, per order) and the profile template (`BankDetails`)**

| Field | Rule |
| --- | --- |
| Account holder | Required, 2 to 140 characters. Must equal the verified company name (shown under the field). Server code `HOLDER_NAME_MISMATCH` shows “The account name must match your verified company name” |
| Bank name | Required, 2 to 140 characters |
| IBAN or account number | Required, 5 to 34 characters, letters and digits; if it starts with two letters and a number pattern, `ibantools` checks the IBAN |
| SWIFT or BIC | Required, 8 or 11 characters, letters and digits |
| Account currency | Required, from the list |
| Bank country | Required |
| Methods | At least one of Bank transfer, Letter of credit, Other |
| Usual terms | Optional text up to 80 characters (display only) |
| Storage choice | Type it in each deal, or Save a template |
| Safety switches | “Show details only after the deal is accepted” is always on and cannot be turned off (shown as a locked switch); “Warn the buyer for 48 hours when details change” is on by default; “Ask me to confirm my password” is optional |

The form shows a live “What the buyer sees” card. If the storage choice is “Type it in each deal”, the field group is shown as a preview and is not saved; it is filled on the order’s Payments page instead. Saving needs a recent password check when that switch is on (section 5).

**Order updates (seller and buyer)**

| Form | Fields and rules |
| --- | --- |
| Production progress | Slider and number 0 to 100; going down needs a note; note up to 500 characters |
| Shipment | Booking number (60), carrier (2 to 120), container type and count, ETD and ETA dates (ETA not before ETD), tracking link (https only, 300) |
| Inspection (buyer) | Company name (2 to 120), date, place (2 to 120); after the date a result choice Passed or Failed |
| Shipping instructions (buyer) | Consignee name and notify party name, 2 to 120 each; a hint “Must match the letter of credit exactly” |
| Mark shipped | Requires the bill of lading slot; shows a checkbox “Some payments are not confirmed yet” (`ack_unpaid`) or “Some document warnings are open” (`ack_issues`) only when the server asked for them |
| Cancel order (`OvCancelOrder`) | Reason from the list (required), details up to 500 characters; the red button says “Cancel order” and the quiet one “Keep order” |
| Goods received (`OvGoodsReceived`) | No fields; two buttons, “Report a problem” and “Yes, all good” |
| Refund sent (seller) | Date, bank reference (60), receipt (PDF, JPG, PNG, 10 MB) |
| Refund not arrived (buyer) | Note, 5 to 500 characters |

**Upload a document**

| Field | Rule |
| --- | --- |
| File | PDF, JPG, PNG, DOCX or XLSX, up to 15 MB; one file per upload |
| Draft | Switch “This is a draft” (packing list can be a draft) |
| Issue date | Required, not in the future (bill of lading may be up to today) |
| Reference number | Optional, 60 characters |
| Consignee, shipper, notify party | Text, 2 to 120 each; shown for the slots that need parties (packing list, commercial invoice, bill of lading, letter of credit) |
| HS code | Digits and dots, 6 to 10 digits; starts with the order’s HS code filled in |
| Quantity and unit | Above 0, unit from the order; starts with the order quantity |
| Open issues | When the server answers `ISSUES_OPEN`, the dialog shows the issues and a checkbox “I understand and want to upload anyway” (`ack_issues`) |

The dialog pre-fills what it can from the order and the earlier documents, so the user only checks them. A hint under each party field says “Type it exactly as printed on the document”.

**Dispute (`RaiseDispute`, four steps: What happened, Evidence, What you want, Send)**

| Step | Field | Rule |
| --- | --- | --- |
| 1 | Order | Preselected from the page; locked |
| 1 | Type of problem | One of the six cards (the seller sees two) |
| 1 | Description | 20 to 3000 characters, with a counter and the hint “Describe what was agreed and what you got” |
| 2 | Evidence | Up to 20 files, 10 MB each (PDF, JPG, PNG, DOCX, XLSX); the note “Messages from the deal thread are added for you” stays |
| 3 | Preferred outcome | One of the four cards |
| 3 | Amount affected | Above 0, up to the order total (the server returns the total in the order data; do not compute) |
| 4 | Review and send | Read only summary; the button “Send dispute” opens a confirm overlay that says “The next payment step will be put on hold on both sides” |

“Save as draft” works at every step. A draft returns the user to the order page with a toast. Reply form: text 20 to 3000 characters and evidence. Proposal decision: two buttons Accept and Reject, each with a confirm overlay.

**Review (three steps: Rate the deal, Your review, Publishing)**

| Field | Rule |
| --- | --- |
| Four ratings | Quality, as described, communication, shipping time: 1 to 5 each, all required |
| Would order again | Yes, Maybe or No, required |
| Title | 5 to 80 characters |
| Review | 20 to 2000 characters; the server rejects contact details and links with `REVIEW_CONTACT_INFO`, shown as “Remove phone numbers, emails and links” |
| Photos | Up to 4, JPG or PNG, 5 MB |
| Show my name as | Company name or “Verified buyer” |
| Edit | A published review shows an Edit button for 24 hours, with the time left |

## 8. Page by page

For each page: what loads, what the user can do, how each part works, and the states. Every page has four states you must build: **loading** (skeleton), **empty** (message and one clear action), **error** (message, “Try again”, `request_id` for 5xx) and **normal**. The page changes by side (buyer or seller); the API sends `my_side`.

**8.1 `/orders` (orders list, missing board)**

- Loads: the first page for the tab. Tabs: All, Needs my action, In progress, Shipped, Completed, Cancelled (in the URL, `?tab=`). A filter for role (Buying, Selling) shows only when the company does both.
- Row: number, product and quantity, the other company, status chip, next milestone or “Needs your action” chip, order value, last update. The row is a link to the order. Cards on phones.
- Live: a row updates in place and moves to the top when it changes (200 ms `animate:flip`).
- Empty: “No orders yet. Orders start when you accept an offer” with a link to Negotiations. Empty tab: “Nothing here”.

**8.2 `/orders/[id]` (Tracking)**

- Loads: one call with everything for the first view (order, milestones, tasks, shipment, summaries, 20 activity lines, flags, `server_time`).
- Header: `OrderHeader`. Buttons by side: Message seller or Message buyer (goes to the deal thread); Report a problem (opens the dispute wizard; hidden when completed or cancelled); a menu with Cancel order (owner or admin, before shipped).
- Banners above the content, shown by flag: dispute open (“A problem is open. The next payment step is on hold” with a link), order cancelled (reason, who, and the refund card if one is owed), changed bank details (buyer, link to Payments).
- `MilestoneTracker`: six steps; the status chip in the header follows the order status. The current step card shows what is happening; for production the seller sees a button “Update progress”.
- Buyer view, “What you need to do”: tasks from the API, each with its action. Review the packing list opens the document page at that slot; Book inspection opens the inspection form; Confirm shipping instructions opens that form; Pay the next step goes to Payments.
- Seller view: tasks such as Confirm the payment (opens `OvPaymentReceived`), Upload a document, Respond to a dispute. Seller buttons in the current step card: Update progress, Save shipment details, Mark shipped (when allowed), Mark delivered.
- Goods received: from `shipped` the buyer sees a primary button “Confirm goods received” (opens `OvGoodsReceived`). It is hidden while a dispute is open.
- Cards: facts, shipment, documents summary (“2 of 8 ready” with link to Documents), payment summary (with link to Payments), refunds if any. The invoices card is hidden until Module 5.
- Activity: the list under the cards, “Show older” loads more.
- Empty or error: an order that does not exist or belongs to another company shows the standard not found page, with no hint that it exists.

**8.3 `/orders/[id]/payments` (Payments, buyer view)**

- Loads: the plan, summary, activity table, and the instructions card (masked).
- Layout: left column with the plan and the active step panel, right column with the summary sidebar.
- Plan: each step shows label, percent, amount, due text and a status chip. Only one step is open at a time (the first one that is `due`, `partial`, `proof_sent` or `on_hold`). Clicking another step opens its read only detail.
- Active step panel (when `due`): the `PayStepper`, then “1. Pay to this account” with the `BankCard`, then “2. Send your proof” with the `ProofForm`, then the “Check before you pay” callout and the buttons “I have paid, send proof” and “Ask the seller a question” (opens the deal thread).
- Before details are shared: the panel says “Waiting for the seller to share payment details” and shows “Ask the seller”.
- Details changed: banner and tick box (section 5); the bank card is hidden until the tick is saved.
- After proof is sent: the panel shows the proof summary, “Seller confirms: usually in 1 day” and a link to open the receipt (fresh 60 second link). While the proof is pending the buyer can “Withdraw proof”.
- L/C orders: the single step shows “Open the letter of credit”; the buyer uploads the L/C copy with the proof form (kind L/C copy, the L/C number as the bank reference); after the seller confirms it shows “L/C opened” and, later, “Paid against documents”.
- Activity table: Date, Event, By, Status, newest first.
- Sidebar: order value, confirmed, next amount, terms; “Pay safely” list; “Something wrong?” with Report a problem; “Getting paid?” with a link to payment details (seller only).
- States: on hold shows the dispute link and no pay button; completed shows only history.

**8.4 `/orders/[id]/payments` (Payments, seller view)**

- Plan and sidebar are the same, with seller wording (“Waiting for the buyer”).
- When a step is `due` and details are not shared: the share form (section 7) with the choice “Use my saved template” (if one exists) or “Fill the form for this order”, and a button “Share payment details”. Password check if required.
- After sharing: the card the buyer sees is shown as a preview and a button “Update details for this order” that explains the 48 hour warning before it saves.
- When a proof arrives: a card with amount, date, bank reference and the receipt link, and three buttons: Money received, Different amount, Not received. All open `OvPaymentReceived` with the chosen option selected. Only owner and admin see the buttons; sales see the proof read only.
- L/C: after the L/C copy arrives the seller sees “Confirm L/C opened”; after opening, “Confirm bank paid” with the received amount.

**8.5 `/orders/[id]/documents` (Documents)**

- Loads: slots by phase, progress, issues, destination checklist.
- Top: `DocProgress` (“3/11”, “8 documents still to come”) and the button “Download all as ZIP” (disabled when there are no files).
- Issue banner: lists each open issue in plain words (“The consignee on the packing list draft says X and the letter of credit says Y”) with Review, which opens a compare dialog showing both values side by side and a button “Upload a new version” and “I understand” (acknowledge).
- Phase groups: Before shipping, At shipping, At arrival, each with “n of m done”. A row shows the name, who provides it, due text, a status chip (Done, Draft, Due soon, Needed, Waiting) and one action: View, Upload, Replace or Accept (proforma and contract).
- Upload: only on slots the user’s side may upload (`DOC_SIDE_NOT_ALLOWED` is a bug if it shows). “Waiting” slots show why (“After sailing”). Versions: a small “v2” link opens the list of versions, each with a download.
- Right column: “UAE import: what customs ask for” (the checklist from the API) and the rules card (“Names and addresses are identical”, “HS code and quantity match”, “Dates are in order”).

**8.6 `/orders/[id]/dispute/new` (Report a problem)**

- Opens from Tracking, Payments, or the goods received overlay. The order is preselected.
- First, the box “Talk to the store first” with the button Open chat. It stays visible and does not block.
- The four steps from section 7 on the left, the “What happens next” card and “Before you send” list on the right with the real deadlines from the API (5 working days, 10 working days).
- Not allowed (`DISPUTE_NOT_ALLOWED`, `DISPUTE_EXISTS`): the page shows the reason with a link to the existing dispute or the order.
- After sending: go to `/disputes/[id]` with a toast “Dispute sent. The store has 5 working days to reply”.

**8.7 `/disputes` and `/disputes/[id]` (missing board)**

- List: rows with number, order, kind, status chip, the next deadline, and the other company. Tabs Open, Resolved.
- Detail: status banner with the next deadline; the description; the evidence list (download with fresh links); the timeline of events; a reply form for the other side while it is `open`; buttons Request review and Withdraw (raiser); when a staff proposal exists, a card with outcome, amount, reason and the buttons Accept and Reject, each with a confirm overlay and the decide by date.
- Resolution: a green box with the result. For refund outcomes it links to the refund card on the order.

**8.8 `/orders/[id]/review` (Write a review)**

- Loads the eligibility. If not eligible the page shows the reason in words: “Opens after the last payment is confirmed”, “A problem is still open”, “The order is not completed”, “The review time ended”.
- Three steps from section 7 with a live preview card at the right (stars, title, text, name). Publish needs a confirm line “Your review is public”. After publishing: toast, the page shows the published review with the Edit button and the countdown (24 hours).
- The right column keeps “Review guidelines” and “Why can I review?”.

**8.9 `/account/payments` (BankDetails, seller owner or admin)**

- Loads the settings with details masked. Sections: How a deal is paid (five small steps, read only), 1 How do you accept payment, 2 Where do your payment details live, 3 Safety settings, and the “What the buyer sees” card. Buttons Cancel and Save payment settings.
- Saving details needs a recent password check when that switch is on (section 5). Changing details shows a confirm line: “Changes apply to new orders only. Open orders keep their details”.
- Errors: `HOLDER_NAME_MISMATCH` under the holder field; `REAUTH_REQUIRED` opens the password dialog.

**8.10 Refund card (missing board, appears on Tracking and Payments)**

- Shown when a refund exists. States: Owed (seller sees “Send the refund and record it”), Sent (buyer sees “Confirm it arrived” and “It did not arrive”), Confirmed (done), Disputed (staff notified).
- The seller’s form: date, bank reference and receipt. The card always says “The seller pays the refund directly. Saudaro does not send it.”

## 9. Edge cases and error handling

Build every row below. A junior developer should be able to tick each one off in the PR.

**Error codes and what the user sees**

| Code | Where | Message and behaviour |
| --- | --- | --- |
| `ORDER_BAD_STATE` | Any order action | Toast “This order has changed. We refreshed it”; refetch the order and close the overlay |
| `DISPUTE_OPEN` | Cancel, goods received, new payment actions | Banner “A problem is open on this order” with a link to the dispute; buttons stay hidden |
| `DISPUTE_EXISTS` | New dispute | Page message with a link to the open dispute |
| `DISPUTE_NOT_ALLOWED` | New dispute | Reason from the API (for example order cancelled more than 30 days ago) |
| `STEP_NOT_DUE` | Proof, decision | “This step is not open yet”; refetch Payments |
| `STEP_ON_HOLD` | Proof, decision | “This step is on hold because of a dispute”; show the dispute link |
| `PROOF_PENDING` | Proof | “You already sent proof. Wait for the seller or withdraw it first” |
| `PROOF_REUSED` | Proof | Under the file: “This receipt was already used on another payment” |
| `PROOF_DATE_INVALID` | Proof | Under the date field with the allowed range |
| `HOLDER_NAME_MISMATCH` | Payment details | Under the holder field (section 8.9) |
| `REAUTH_REQUIRED` | Reveal, details, settings | Open the password dialog and retry (section 5) |
| `INSTRUCTIONS_NOT_SHARED` | Buyer opens details | “The seller has not shared details yet” |
| `ACK_REQUIRED` | Reveal, proof | Show the changed details banner and the tick box |
| `UNPAID_STEP` | Mark shipped | Show the checkbox `ack_unpaid` and send again |
| `ISSUES_OPEN` | Mark shipped, upload | Show the issues and the checkbox `ack_issues` and send again |
| `MILESTONE_ORDER` | Order updates | “Do the earlier step first”; refetch |
| `DOC_SIDE_NOT_ALLOWED` | Documents | “This document is added by the other side” (should not appear; log a client error) |
| `REFUND_BAD_STATE` | Refunds | Refetch refunds and show a toast |
| `REVIEW_NOT_ELIGIBLE` | Review | Show the reason on the page (section 8.8) |
| `REVIEW_EXISTS`, `REVIEW_LOCKED` | Review | “You already reviewed this order” or “The 24 hour edit time ended” |
| `REVIEW_CONTACT_INFO` | Review text | Under the text field (section 7) |
| `REPLY_EXISTS` | Store reply | “You already replied” |
| `ZIP_TOO_LARGE` | ZIP download | “Too large for one ZIP. Download the files one by one” and show the list |
| `RATE_LIMITED` | Any | Toast with the wait time from the `Retry-After` header |
| `VALIDATION_ERROR` | Forms | Map `field_errors` to fields; the first one gets focus |
| `FORBIDDEN` | Any | “Your role cannot do this”; the button should already be hidden, so also log a client error |
| `NOT_FOUND` | Pages | The standard not found page; no hint that the order exists |
| `IDEMPOTENCY_CONFLICT` | Any | Refetch and show “Already done” if the state matches |

**Roles**

| Action | Owner | Admin | Sales | Viewer |
| --- | --- | --- | --- | --- |
| See orders, documents, payments summary | Yes | Yes | Yes | Yes |
| Update production, shipment, inspection | Yes | Yes | Yes | No |
| Upload documents, send proof, write dispute text | Yes | Yes | Yes | No |
| See masked payment details | Yes | Yes | No | No |
| Reveal (copy) payment details | Yes | Yes | No | No |
| Share or change payment details, payment settings | Yes | Yes | No | No |
| Confirm or reject a payment (seller) | Yes | Yes | No | No |
| Cancel order, mark goods received, send dispute | Yes | Yes | No | No |
| Write or publish a review | Yes | Yes | No | No |

The client hides buttons the role cannot use and shows a short reason in a tooltip on disabled ones (“Ask an admin”). The hiding is for comfort only; the server decides.

**Edge cases to handle**

| Situation | What to do |
| --- | --- |
| Two people on the same company act at once | The second gets `ORDER_BAD_STATE` or `IDEMPOTENCY_CONFLICT`; refetch and show the new state |
| The seller confirms while the buyer withdraws the proof | The server answers one of them with `PROOF_PENDING` or `STEP_NOT_DUE`; refetch and explain in one line |
| Order cancelled while the buyer has the proof form open | The live event closes the form and shows the cancelled banner; keep what they typed out of storage |
| Dispute opened while a form is open | The step turns `on_hold`; the form is replaced by the hold notice |
| Bank details change while the buyer is on the page | The bank card is replaced by the banner and tick box at once |
| Session ends in the middle of a proof upload | The upload is lost; show “Sign in again to continue”, return to the same page, and ask the user to add the receipt again |
| Browser has no clipboard permission | The fallback in section 5 |
| Different currency or different amount from the order | Show a neutral note; the seller decides |
| JPY (0 decimals) and others (2 decimals) | Use `Intl.NumberFormat` with the currency; inputs follow the same decimals |
| Very large amounts | Use `tabular-nums`; never use `Number` for amounts; compare nothing |
| Dates and time zones | Show dates in the viewer’s zone; due dates and the 7 day auto complete use the zone in the API field `display_tz` and the text “by end of day” |
| Working days | Deadlines (5 and 10 working days) come as ready dates from the API; never count days in the client |
| Auto complete after 7 days | The order turns Completed through an event; show a toast and the review button when eligible |
| Goods received clicked twice | Same idempotency key; second call returns the same result |
| Cancel after the seller has shipped | The Cancel button is not shown; the API also refuses with `ORDER_BAD_STATE` |
| Receipt or document link expired | The fresh link call runs on every click; if it fails show “Link could not open. Try again” |
| Receipt is not a valid file | Show the file chip error and no upload call |
| Large ZIP or slow download | Show a progress toast; the browser handles the download; do not read it into memory |
| Same file added twice to a dispute | Skip the duplicate with a small note |
| More than 20 evidence files | Disable the add button and say “Up to 20 files” |
| The user leaves a dispute or review text unsaved | Draft is kept in IndexedDB for 7 days per order and user; cleared on send |
| Another tab sends the same action | The first success updates the other tab through the live event; the second tab shows “Already done” |
| Offline | Money actions are blocked with “You are offline. Connect to continue”; reading shows the last data with an offline bar |
| Viewer opens a page they cannot act on | Pages open read only with no buttons and no empty hole where they were |
| Order of another company or deleted order | Not found page |
| Old browser tab after a new release | The version check from Module 1 shows “New version available. Refresh”; do not refresh while a form has input |

## 10. Routing, guards, notifications and SEO

**Routes and guards**

| Route | File | Guard |
| --- | --- | --- |
| `/orders` | `routes/(app)/orders/+page.svelte` | Signed in, company selected |
| `/orders/[id]` | `.../orders/[id]/+page.svelte` | Signed in; member of buyer or seller company |
| `/orders/[id]/payments` | `.../payments/+page.svelte` | Same; viewer allowed (summary only, no details) |
| `/orders/[id]/documents` | `.../documents/+page.svelte` | Same |
| `/orders/[id]/dispute/new` | `.../dispute/new/+page.svelte` | Owner or admin only; others see a short “Ask an admin” page |
| `/orders/[id]/review` | `.../review/+page.svelte` | Buyer owner or admin only |
| `/disputes`, `/disputes/[id]` | `routes/(app)/disputes/...` | Signed in; member of either company |
| `/account/payments` | `routes/(app)/account/payments/+page.svelte` | Seller owner or admin only |

The guard runs in `+layout.server.ts` of the group and in each page’s `load`. A page that is not allowed returns the not found page for another company’s data and the forbidden page for a role problem. The server API repeats all checks.

**Rules**

1. `return_to`: when the session ends, the sign in page gets `?return_to=` with the path only (never a full URL, never with query secrets). After sign in the user goes back. The rule from Module 1 stays: the value must start with a single `/` and match a known route.
2. Deep links: the email and bell links are `/orders/[id]`, `/orders/[id]/payments?step=...`, `/orders/[id]/documents?slot=...` and `/disputes/[id]`. The page scrolls to and highlights the step or slot (`?step=`, `?slot=`) for 2 seconds. An unknown value is ignored.
3. Tabs and filters live in the URL so the back button and refresh keep them. Use `replaceState` for filter changes and `pushState` for tab changes.
4. A page opened without the right company selected shows the company switch prompt from Module 1, not an error.
5. Back from the dispute or review wizard asks to save a draft when something was typed.

**Notifications (bell and toasts)**

| Event | Bell text for the buyer | Bell text for the seller |
| --- | --- | --- |
| Order created | “Order ORD-... is confirmed” | “New order ORD-...” |
| Details shared or changed | “Payment details are ready” or “Payment details changed” | none |
| Proof sent | none | “Payment proof needs your check” |
| Payment confirmed, partial, not received | “Payment confirmed”, “Different amount confirmed”, “Seller did not receive it” | none |
| Document uploaded or issue found | “New document: ...” or “Check a document” | Same, from the other side |
| Shipped, delivered | “Your order has shipped”, “Marked as delivered” | none |
| Dispute events | “Reply received”, “Staff proposal” | “A problem was opened”, “Reply needed by ...” |
| Refund events | “Refund sent” | “Refund owed”, “Buyer says refund did not arrive” |
| Review | none | “New review”, “Reply to a review” |

The bell reads the notification list from Module 1 and only needs the new texts and links above. Notifications carry no amounts, no bank values and no file names. A toast appears only for events the user caused or for a step on the page they are looking at; other events only update the bell.

**Tab title and focus.** Set `<title>` to “ORD-2026-0192 · Orders · Saudaro” and, with open tasks, “(2) ORD-2026-0192...”. After a route change, move focus to the page `h1`.

**SEO and sharing.** Every page in this module sends `<meta name="robots" content="noindex,nofollow">` and the header `X-Robots-Tag`, plus `Cache-Control: no-store` on pages with payment or document content. There are no Open Graph tags. The public store reviews list (Module 2) is the only indexable part, and it has no order numbers or buyer details beyond the chosen display name.

## 11. Responsive behaviour

Breakpoints are the Module 1 ones: phone up to 560 px, tablet 561 to 820, small laptop 821 to 1024, desktop above. Build phone first. Test at 360, 390, 768, 1024 and 1440 px wide, and with text zoom at 200 percent.

| Area | Phone | Tablet | Desktop |
| --- | --- | --- | --- |
| Orders list | Cards, one per row; tabs scroll sideways with a fade at the edge | Table without the value column | Full table |
| Order header | Stacked: number, status chip, then buttons in a bottom bar (primary action) and a menu | Two lines | One line |
| `MilestoneTracker` | Vertical list with the current step open | Horizontal, labels under dots | Horizontal with dates |
| Order cards | One column; the facts card first, tasks first of all | Two columns | Content column plus side column |
| Payments | One column: summary on top (collapsed), plan, active step; sidebar content moves below | One column, wider cards | Two columns (plan and step, sidebar 320 px) |
| `BankCard` | Full width; copy buttons 44 px tall | Same | Same, 480 px max |
| Proof overlay and decision overlay | Bottom sheet, full width, up to 90 percent height, scrolls inside | Centered dialog 560 px | Centered dialog 560 px |
| Documents | Rows become cards with the action as a full width button; phase groups collapse (open the first with work to do) | Table | Table plus right column |
| Dispute and review wizards | Steps become a small “Step 2 of 4” bar at the top; Back and Next are fixed at the bottom | Steps on top | Steps on the left, help cards on the right |
| Tables in payments activity | Stacked rows with label and value | Table | Table |

**Rules**

1. No horizontal scroll on any page at 360 px, except the tab strip.
2. Touch targets are at least 44 by 44 px; spacing between two buttons at least 8 px.
3. Inputs use 16 px font so iOS does not zoom. Use `inputmode`, `autocomplete` and `enterkeyhint` (`decimal`, `off`, `send`) where it helps.
4. Bottom sheets stay above the keyboard: use `visualViewport` to keep the primary button visible while typing.
5. Use `100dvh`, never `100vh`. Respect the safe area (`env(safe-area-inset-bottom)`) for fixed bars.
6. File choosing on phones offers the camera for receipts (`accept` with `capture` is not used; let the system sheet decide).
7. Long values (references, IBAN) wrap with `overflow-wrap: anywhere`; the masked IBAN keeps the monospace font.
8. Hover only adds comfort; nothing important depends on hover. Tooltips also open on focus and tap.
9. Landscape phones keep the bottom sheet scrollable; do not lock the page.

## 12. Accessibility, performance and security

**Accessibility (WCAG 2.2 AA)**

| Part | Requirement |
| --- | --- |
| Status chips | Text always present; colour never alone (“Confirmed”, “On hold”) |
| `MilestoneTracker` | An ordered list; the current step has `aria-current="step"`; each step reads “Step 3 of 6, Production, in progress, 60 percent” |
| Payment plan | A list; each step is a button that expands (`aria-expanded`); the status is in the accessible name |
| Copy buttons | Name includes the field (“Copy IBAN”); after copy a polite live region says “IBAN copied”; value is never read aloud while masked |
| Overlays | Bits UI `Dialog`: focus moves in, is trapped, returns to the opener; Escape closes unless a request is running; the title is `aria-labelledby` |
| Radio cards (decision, outcome, type) | Real radio inputs inside labels; arrow keys move; the selected card is not shown by colour only |
| Forms | Labels always visible, errors linked with `aria-describedby`, an error summary at the top after a failed submit that links to each field |
| Upload | Drop area is also a button; progress as `role="progressbar"`; errors are in a live region |
| Wizard | Step heading gets focus on change; the progress text is a live region |
| Live updates | Status changes announce in a polite live region (“Payment confirmed”); never steal focus |
| Timers and countdowns | Text, not only a ring; they do not auto close anything |
| Motion | `prefers-reduced-motion` removes movement and keeps opacity changes (as in Module 1) |
| Contrast | Text 4.5:1, large text and icons 3:1; chips checked in light and dark themes |

Every PR runs `axe` on each changed page in Playwright (phone and desktop) and must show no serious violations.

**Performance**

| Topic | Rule |
| --- | --- |
| Bundle | Payments, Documents, Dispute and Review are separate route chunks; the ZIP and `ibantools` code load only where used |
| First load | Orders list under 120 KB of JavaScript for this module (gzip); LCP under 2.5 s on a mid phone on 4G |
| Lists | Orders and activity use paging of 20; long lists above 200 rows use virtual scrolling |
| Images and receipts | Thumbnails come from the API at 320 px; full size opens on click; `loading="lazy"` below the fold |
| Skeletons | Same size as the final content to avoid layout shift (CLS under 0.05) |
| Prefetch | Hovering or focusing an order row prefetches `['order', id]` (not payments) |
| Events | Handlers batch invalidations in one animation frame |
| Uploads | One file at a time per slot; up to 3 evidence files in parallel; cancel works at any time |

**Security (client side)**

1. No secrets in the bundle, URLs, `localStorage`, `sessionStorage`, IndexedDB, cookies readable by JavaScript, error reports or analytics (section 5).
2. Never use `{@html}` for server text; all user text (descriptions, replies, reviews, document fields) is shown as plain text. Links in text are not made clickable; the tracking link is a normal link with `rel="noopener noreferrer nofollow"` and only `https`.
3. File names from the server are shown as text and cleaned before use as a download name; the download itself uses the `Content-Disposition` from the API.
4. Receipts, documents and evidence open in a new tab only through a fresh signed link, with `rel="noopener noreferrer"`. Do not embed them in `iframe`.
5. Copy and reveal happen only on a real user click (`event.isTrusted`), never from a timer or an event.
6. The password dialog and `ReauthDialog` field use `autocomplete="current-password"`; the value is cleared at once and never logged.
7. Content Security Policy from Module 1 stays; this module adds no inline scripts and no new third party hosts.
8. A client error reporter (Module 1) strips URLs to the path, removes query strings and never sends form values.
9. Trust nothing the browser could change: the role, the company id, the side (`my_side`) and the allowed actions come from the server on every load, and the server checks them again on each call.

## 13. Project structure, build order, testing and checklists

**Folders added by this module**

| Path | Content |
| --- | --- |
| `src/routes/(app)/orders/` | List, order, payments, documents, dispute/new, review pages |
| `src/routes/(app)/disputes/` | List and detail pages |
| `src/routes/(app)/account/payments/` | Payment settings page |
| `src/lib/components/orders/` | `OrderHeader`, `MilestoneTracker`, `TaskList`, `ActivityList`, `ShipmentCard`, `RefundCard` |
| `src/lib/components/payments/` | `PayPlan`, `PayStepper`, `BankCard`, `ProofForm`, `DecisionForm`, `ChangedDetailsBanner`, `ReauthDialog` |
| `src/lib/components/documents/` | `DocProgress`, `DocSlotRow`, `DocUploadDialog`, `IssueCompare`, `VersionList` |
| `src/lib/components/disputes/` | `DisputeWizard`, `EvidenceList`, `ProposalCard`, `DisputeTimeline` |
| `src/lib/components/reviews/` | `RatingInput`, `ReviewForm`, `ReviewPreview` |
| `src/lib/api/` | `orders.ts`, `payments.ts`, `documents.ts`, `disputes.ts`, `reviews.ts` |
| `src/lib/schemas/` | One Zod file per form in section 7 |
| `src/lib/format/` | `money.ts`, `dates.ts`, `status.ts` (labels and chip colours from the API codes) |
| `src/lib/live/handlers.ts` | The four new event handlers |
| `tests/` | Unit, component and Playwright tests |

**Build order (each step is its own PR)**

1. Formatters, status labels, `useIdempotencyKey`, query helpers, error mapping, and MSW mocks for all routes.
2. Orders list and the order page with `MilestoneTracker`, tasks and activity (read only).
3. Production, shipment, inspection and shipping instruction forms; mark shipped; delivered; goods received; cancel and the refund card.
4. Payment settings page and the share details form with `ReauthDialog` and the live preview.
5. Payments page, buyer side: plan, `BankCard` with reveal and copy, changed details banner, `ProofForm`.
6. Payments page, seller side: decision overlay, L/C steps, partial and not received.
7. Documents page: slots, upload, versions, issues, acknowledgements, ZIP.
8. Dispute wizard, dispute pages, evidence, replies, proposals.
9. Review wizard, published review view, store reply, passport links.
10. Live handlers, bell texts, deep links, drafts in IndexedDB.
11. Responsive and accessibility pass, performance pass, security checklist, full e2e.

**Testing plan**

| Level | What to test |
| --- | --- |
| Unit (Vitest) | Formatters for every currency (including JPY), status label mapping, idempotency key rules, error mapping for every code in section 9, IBAN and SWIFT schemas, date range checks |
| Component (Testing Library and MSW) | Each form: every rule in section 7 with a passing and a failing value; `BankCard` copy success, blocked clipboard, rate limit; `ProofForm` states; decision overlay changes its button text; role hiding for viewer and sales; all four page states |
| Accessibility (axe) | Each page at phone and desktop widths, with overlays open |
| End to end (Playwright) | The flows below, each on a phone and a desktop viewport |
| Security | Assertions that no payment value appears in storage, the cache dump, logs or the URL after a full payment flow |

**End to end flows**

1. Buyer pays a 30/70 order: details shared, reveal and copy, proof for step 1, seller confirms, step 2 unlocks after inspection, proof, confirm, goods received, review published.
2. Seller says “Different amount” then the buyer sends the rest; the step becomes confirmed.
3. Seller says “Not received”; the buyer sends new proof.
4. Seller changes details; the buyer sees the 48 hour banner and must tick before seeing the new card.
5. Proof with a reused receipt is refused; a wrong date is refused.
6. L/C order: copy uploaded, seller confirms opened, then confirms paid against documents.
7. Documents: upload with a mismatched name, see the issue, acknowledge, mark shipped with `ack_issues`.
8. Mark shipped with an unpaid step, see the `ack_unpaid` checkbox.
9. Cancel before shipped; refund owed, sent, confirmed. Cancel after shipped is not offered.
10. Dispute: raise, step goes on hold on both sides, seller replies, staff proposal accepted, hold removed.
11. Review: not eligible reasons, contact info refused, publish, edit inside 24 hours, store reply.
12. Viewer and sales roles cannot see or use the restricted parts.
13. Session ends during a proof upload; sign in again returns to the same page.
14. Two tabs: an action in one updates the other.

**Pull request checklist**

- Pages have the four states and work from 360 px to 1440 px.
- Every form follows section 7 and sends an idempotency key.
- No money maths, no optimistic update, no secrets stored.
- No text says escrow, hold or release; the wording matches the design table in section 3.
- Roles and error codes from section 9 are handled; unknown errors show the generic message with the `request_id`.
- Motion follows section 4 and respects reduced motion.
- `axe`, unit, component and the related Playwright flow all pass; TypeScript strict has no errors; no `any`.
- Screenshots of phone and desktop are in the PR.

**Definition of done for the module**

1. All 13 end to end flows pass in CI on Chromium, Firefox and WebKit.
2. No serious `axe` issue; Lighthouse accessibility 95 or more on every page.
3. The design owner has checked each page against the design artifact, and every difference is listed in section 3.
4. The security test in the table above passes.
5. The backend doc routes are all used through the generated client; no hand written URLs.

**Common mistakes to avoid**

| Mistake | Do this instead |
| --- | --- |
| Adding amounts or percentages in the browser | Show the strings the API sends |
| Updating the screen before the server answers | Wait, then update from the answer |
| Copying the IBAN into state to show it or copy it later | Reveal at the click and write to the clipboard directly |
| Caching payment pages | `gcTime: 0` and `no-store` |
| Letting the button be clicked twice | Disable while sending and reuse the key |
| Hiding errors in a toast only | Field errors under fields, page errors in a banner |
| Using `{@html}` for text from users | Plain text only |
| Trusting the role from the browser | Read it from the server on each load |
| Building each overlay differently | Use the shared Bits UI dialog and bottom sheet |
| Copying design text that says escrow or phone code | Use the corrected wording from section 3 |
