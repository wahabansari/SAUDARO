# SAUDARO Frontend Architecture: Module 3 (RFQ, Negotiation and Samples)

Dec 23, 2026 · @Muhammad Wahab Ansari

**Design artifact:** [SAUDARO Website Pages](https://claude.ai/artifact/NuAXsVciZQnz2uZfdn18SS) (Module 3 boards: PostRFQ, RFQs, RFQDetail, TrendingRFQs, Negotiation, ActiveNegotiations, SampleRequest, and the OvQuote, OvCounterOffer, OvAcceptOffer and OvToastOffer overlays). Backend: [Module 3 backend doc](https://claude.ai/artifact/4e3DateantCDB4wREZvB4B). Earlier frontend docs: [Module 2](https://claude.ai/artifact/Bc2vSxLivq9foYfiNmYJQJ).

## 1. Scope and how to read this doc

Module 3 is the working heart of the product: buyers post RFQs, sellers quote, and both negotiate in a live chat until an offer is accepted. It has more moving parts than Modules 1 and 2, because screens update by themselves while the user watches. This doc is written so a junior developer can build it step by step: each section says what to build, in what order, and what can go wrong.

**How to use this doc**

1. Read sections 1 to 4 once, to learn the rules that apply everywhere (stack, design, motion).
2. Build the real-time client (section 5) and the data layer (section 6) before any chat screen. Everything in Module 3 depends on them.
3. Build each page from section 8 in the order of section 13. For every page, also read its edge cases in section 9.
4. Before calling a page done, tick the checklist in section 13.
5. When this doc and the design board disagree, section 3 says which one wins.

**Words used in this doc.** *Buyer* is a signed-in user whose company posted the RFQ. *Seller* is a member of the store that quotes. *Thread* is the chat between one buyer company and one seller company. *Offer* is a price and terms card inside a thread. *Deal* is what exists after an offer is accepted. *Event* is a small message from the server saying something changed.

**Pages and overlays**

| Route | Design board | Who | Main job |
| --- | --- | --- | --- |
| `/rfqs` | RFQs | Buyer | List own RFQs with counts and status filters |
| `/rfqs/new` and `/rfqs/[id]/edit` | PostRFQ | Buyer | Five step form to create and publish an RFQ |
| `/rfqs/[id]` | RFQDetail | Buyer | See quotes, compare, Q&A, activity; edit, extend, close |
| `/board` | TrendingRFQs | Everyone | Public list of open RFQs |
| `/board/[number]` | (RFQ view for sellers, uses the RFQDetail style) | Seller, guest | Read an RFQ and send a quotation |
| `/seller/rfqs` | (list for sellers, uses the RFQs style) | Seller | RFQs matched to or inviting the store |
| `/chats` and `/chats/[id]` | Negotiation | Buyer, seller | Thread list and chat window with deal panel |
| `/negotiations` | ActiveNegotiations | Buyer | Summary of active threads |
| `/samples/new?product=` | SampleRequest | Buyer | Request a sample |
| `/samples` | (list, in the RFQs style) | Buyer, seller | Track sample requests |
| `/notifications` | Notifications (Module 1 page, extended) | Signed in | In-app notification list |
| Overlay | OvQuote | Seller | Send or revise a quotation |
| Overlay | OvCounterOffer | Buyer, seller | Send an offer or counter offer |
| Overlay | OvAcceptOffer | Buyer, seller | Confirm acceptance |
| Overlay | OvToastOffer | Both | “Offer sent” toast |

Pages with no design board of their own (the seller RFQ list, sample list, board detail for sellers) are built from the same components in the same style and flagged “needs design review” in section 3.

**Out of scope:** orders, payments, invoices, tracking, disputes and reviews (Module 4). The buttons that point to them exist but show “Opens in the next release” until Module 4 is on, using the same switch as Module 2 (`isFeatureOn('orders')`).

**Golden rules for this module (repeat them to yourself while coding)**

- The server is the truth. The screen never decides a price, a total, a status or who may do what. It shows what the server says and asks the server to change things.
- Nothing the user typed may be lost. Drafts, unsent messages and half-filled forms survive refresh, back, a dropped connection and an expired session.
- Every button that sends something has four states: ready, sending, done, failed. Build all four every time.
- Every list has loading, empty, error and offline states. No exceptions.
- Never trust the clock in the browser for anything that matters (offer expiry, deadlines): use the server’s time sent with the data.

## 2. Stack

Everything from Modules 1 and 2 is used unchanged: SvelteKit 2 with Svelte 5 runes, TypeScript strict, plain CSS tokens, Bits UI, Phosphor duotone icons, Inter, TanStack Query for Svelte, `openapi-fetch` with generated types, `sveltekit-superforms` with Zod, `libphonenumber-js`, the cookie session through the SvelteKit server, Vitest, Testing Library, Playwright, axe and MSW. Module 3 adds very little, on purpose.

| Library or tool | Used for | How |
| --- | --- | --- |
| Browser `EventSource` | The live stream from `GET /v1/stream` | Wrapped in one class, `LiveConnection` (section 5). It already sends cookies and the `Last-Event-ID` header on reconnect, so no package is needed |
| `BroadcastChannel` (browser) | Several tabs of the same user | One tab owns the stream and shares events with the others, so the server sees one stream per user and not one per tab (the server allows 3) |
| `idb-keyval` | Unsent messages and drafts that must survive a refresh | Small wrapper over IndexedDB: `set`, `get`, `del`. Used for the chat outbox and the RFQ wizard backup |
| `@tanstack/svelte-virtual` | Long message lists (more than 200 messages) | Switched on only above 200 items; below that a plain list is simpler and safer |
| `fast-average-color` is not used |  | Avatars are initials circles from the design |
| `date-fns` is not used |  | Dates use `Intl.DateTimeFormat` and `Intl.RelativeTimeFormat` in one helper file, `lib/format/date.ts` |
| `Intl.NumberFormat` | Money, quantities | One helper, `formatMoney(amount, currency)`, from Module 2 |
| Svelte `animate:flip`, `transition:` | List and bubble motion | No animation library |
| `Notification` and Badging APIs (browser) | Optional desktop alerts and tab title counter | Tab title shows “(3) Saudaro” when there are unread items; desktop alerts only if the user opts in, and only when the tab is hidden |

No editor library, no emoji picker library and no rich text: messages are plain text, as the backend only accepts plain text.

**Rendering choices**

| Page type | Render | Why |
| --- | --- | --- |
| `/board` and `/board/[number]` (public part) | Server rendered, cached 60 seconds for guests | Public, shareable |
| All other Module 3 pages | Client rendered after the signed-in shell loads | Private, live data, no search value |
| `/chats/[id]` | Shell from the server, messages fetched on the client | The live connection starts in the browser |

All Module 3 pages except the public board are `noindex` and are never cached by the browser (`Cache-Control: private, no-store`).

## 3. Design fidelity

Build each page to match its design board: layout, spacing, colours, type, icons and component shape. Use the tokens in `tokens.css` (Module 2 doc, section 3); never type a colour or a pixel value that is not a token. Chat uses the same tokens: sent bubbles use `--tint` with `--tint-l` border, received bubbles use white with `--line` border, system lines use `--muted` on no background.

**Components Module 3 builds**

| Component | Appears on | What it must do |
| --- | --- | --- |
| `Stepper` | Post RFQ, Sample request | Numbered steps, current step highlighted, completed steps show a tick and are clickable, future steps are not |
| `Field`, `MoneyInput`, `QtyInput`, `UnitSelect`, `CurrencySelect`, `IncotermSelect`, `PaymentTermsSelect`, `CountrySelect`, `PortInput`, `DateInput` | All forms | One wrapper for label, hint, error and required star; the specialised inputs clean pasted text and show the unit (“/ MT”) |
| `HintCard` | Post RFQ, overlays | The explanation box that opens under HS code, Incoterm and payment terms (“What this code means”) |
| `FileDrop` | RFQ attachments, quotation PDF, chat files | Module 2 `FileUpload` with the Module 3 limits |
| `RfqRow` and `RfqTable` | RFQs, board, seller list | Table on desktop, stacked cards on phones |
| `QuoteCard` and `QuoteTable` | RFQ detail | Price, tags, terms, Negotiate and Accept buttons, checkbox for compare |
| `ThreadListItem` | Chats | Avatar, name, last message, time, unread badge, offer summary |
| `MessageBubble`, `SystemLine`, `DateDivider`, `TypingBubble` | Chat | See section 4 |
| `OfferCard` | Chat | Offer numbers, status chip, Accept and Counter buttons while pending, countdown |
| `FileCard` | Chat | Name, type, size, download |
| `Composer` | Chat | Auto-growing text box, attach, send, quick action chips |
| `DealPanel` | Chat | Store info, deal terms, price history, documents, mute, report, block |
| `StatusChip` | Everywhere | Open, Draft, Closed, Expired, Awarded, Pending, Accepted, Countered, Sample states, with icon and word |
| `Countdown` | RFQ detail, offer card | Time left from the server’s expiry time, updates each minute (each second in the last minute) |
| `Badge` (count) | Header, tabs, thread list | Unread counts, “99+” above 99 |
| `ConnectionBanner` | Chat and RFQ detail | “Reconnecting...” and “You are offline” (section 5) |

**Where the design must change for Module 3**

| Board | In the design | In the build |
| --- | --- | --- |
| Header on all Module 3 boards | “Post RFQ” button and avatar | Same. The header also shows a bell with a count and a chat icon with a count, filled from `GET /v1/me/unread` and kept live by events |
| PostRFQ step 1 | Category shown as “Rice & grains › Basmati rice” | Two level picker using the Module 2 category tree |
| PostRFQ step 2 | “Price visibility” with two radio choices | Same, sent as `target_visible` |
| PostRFQ step 4 | “Verified stores”, “Invite stores”, “Private link” | Same three. Invite stores opens a search dialog (stores list from Module 2, with checkboxes, max 50). Private link shows the link once after publish, with Copy |
| PostRFQ step 4 | “Minimum supplier history: Any” | Select with Any, 1, 3, 5 years |
| PostRFQ step 5 | Invoicing and billing preferences | Fields are stored with the RFQ. Invoices themselves are Module 5; the screen shows a small “Used when invoices start” note |
| PostRFQ summary | “About 18 matching verified stores will be notified” | Number from `POST /v1/rfqs/match-preview`, updated 600 ms after the last change; never shows names |
| RFQs list | Columns RFQ no., Product, Quantity, Destination, Incoterm, Quotes, Closes, Status; tabs All, Open, Quotes received, Drafts, Closed | Same. Rows are links; draft rows open the wizard |
| RFQDetail | Tabs Quotes, Compare, Q\&A; filters “Verified only”, “Lowest price” | Sort and filter are sent to the server; tags (“Best price”, “Fastest”, “Top rated”) come from the server |
| RFQDetail | Quote rows with Negotiate and Accept | Negotiate opens the thread (created if missing). Accept on a quote sends an offer acceptance for the quote’s first offer through the same overlay as the chat |
| RFQDetail | Buttons Edit RFQ, Extend deadline, Close RFQ | Hidden or disabled by status (section 9). Extend opens a small date dialog; Close opens a confirm dialog |
| TrendingRFQs | Table with “Buyer contact details stay hidden until you quote” | Same text. Quote button for guests opens the sign-in gate (Module 2) |
| Negotiation | Tabs All, Unread, Offers, Orders | “Orders” shows an empty state until Module 4 |
| Negotiation | “typing...” and “online” | Only shown when the server sends them; the user can turn online state off in settings |
| Negotiation | Quick action chips (Accept USD 905, Counter offer, Ask for a sample, Request lab report) | Chips depend on the last offer: Accept only if a pending offer from the other side exists; others are always available. “Request lab report” inserts a template sentence into the composer (the user can edit it) |
| Negotiation | Deal info panel with “Invoice” button | Button hidden until Module 4 |
| Negotiation | “Report this seller” and “Block” | Wording follows the user’s role: “Report this buyer” for sellers. Block asks for confirmation |
| SampleRequest | Steps 1 to 3, “Save as draft” | Same. Draft is saved to the server (`draft: true`) |
| SampleRequest | Courier choice “Store arranges DHL, I pay on delivery” | Choices come from the product (`courier_mode` list) |
| Notifications (Module 1) | Channels WhatsApp, SMS, in-app | Only in-app and email. The other channels stay removed |
| Overlays | Quote, Counter, Accept, Toast | Same content; fields and rules in section 7 |

**Boards still missing (build with Module 1 components and flag “needs design review”)**

| Missing | Needed for |
| --- | --- |
| Seller RFQ list and board detail for sellers | `/seller/rfqs`, `/board/[number]` |
| Sample requests list and status page | `/samples` |
| Invite stores dialog | PostRFQ step 4 |
| Extend deadline and Close RFQ dialogs | RFQ detail |
| Q&A answer form | RFQ detail |
| Empty states for chats, RFQs, quotes, negotiations | All lists |
| Block and Report dialogs | Chat |
| Connection banner, send failed state on messages | Chat |
| Expired and Countered offer card states | Chat |
| Mobile chat layouts (list, then chat as a full screen) | Chat |

## 4. Motion and component behaviour

Use the motion tokens from Module 2 (`--ease-out`, `--ease-in`, `--ease-move`, `--t-fast` 120 ms, `--t-base` 180 ms, `--t-open` 260 ms, `--t-close` 180 ms). The rules are the same: animate only `opacity` and `transform`, every close is faster than its open, reduced motion removes movement. Dialogs, popovers, tooltips, toasts and drawers behave exactly as listed in the Module 2 doc, section 4. This section adds what is new in Module 3.

**Chat motion**

| Element | Behaviour |
| --- | --- |
| New message from the other person | Bubble fades in and rises 8 px over 180 ms. If the user is near the bottom (within 120 px), the list scrolls down smoothly with it. If the user has scrolled up, nothing moves and a “1 new message” pill appears above the composer (below) |
| Message you send | Bubble appears at once in a “sending” look (slightly lighter, small clock icon). When the server confirms it, the bubble becomes normal and the icon becomes one tick, 120 ms cross fade. No jump |
| Failed message | Bubble shows a red exclamation icon and the words “Not sent. Tap to retry”; retry button and delete button appear. The bubble stays in its place |
| Read state | One tick when delivered, two ticks when the other company has read it. Ticks change colour over 150 ms |
| “New messages” pill | A round pill with the count, slides up from the composer 180 ms. Click scrolls to the first unread message smoothly and the pill slides away. It also goes away by itself when the user scrolls to the bottom |
| Typing bubble | Three dots in a grey bubble appear 150 ms after the first typing event and disappear 5 seconds after the last one, or at once when the message arrives. The dots pulse one after another (a 1.2 s loop, opacity only). With reduced motion the dots are static |
| Date divider | Appears with the messages; “Today”, “Yesterday”, then the date. The floating divider stays at the top of the list while scrolling and fades 400 ms after scrolling stops |
| Loading older messages | At the top of the list a small spinner row; when messages are added above, the scroll position is kept so the list does not jump (measure the height before and after, then adjust `scrollTop`) |
| Opening a thread | The list is placed at the bottom before the first paint (no scroll animation). If there are unread messages it scrolls to the first unread one instead and highlights that line with a 1.5 s fading tint |
| Thread list reordering | When a thread gets a new message it moves to the top with `animate:flip` in 200 ms; the unread badge pops (scale 0.8 to 1, 150 ms) |
| Composer | The text box grows with the text up to 6 lines (height changes with no animation to avoid input lag), then scrolls. The send button is a grey circle when empty and brand blue when there is text, colour change 120 ms |
| Quick action chips | Fade in 150 ms after the thread opens, hide while the user is typing (120 ms) |

**Offer card motion**

| Moment | Behaviour |
| --- | --- |
| Offer arrives | Same as a new message, then the card border pulses once in brand blue (600 ms) to draw the eye |
| Accept pressed | The Accept button shows a spinner; when the server confirms, the card header changes from “Awaiting reply” to “Accepted” with a tick that draws in 250 ms (SVG stroke), the buttons collapse out (180 ms), and the green “Deal created” system line appears below |
| Countered | The old card greys out (opacity of its background only, text stays readable) and gets a “Countered” chip; the new card appears below |
| Expired | Buttons fade out; chip changes to “Expired” with a clock icon. The change happens when the server says so, or when the countdown reaches zero (the screen then asks the server to confirm, section 9) |
| Countdown | Plain text that updates; no ring or animation. Under 1 hour it turns amber, under 10 minutes red, and it also has the words so colour is never the only signal |
| Price change in a revised quotation | In the RFQ quotes list the price cell shows the old price struck through for 4 seconds with the new price next to it, then the old one fades out |

**Wizard, lists and overlays**

| Element | Behaviour |
| --- | --- |
| Stepper | Moving to the next step: the old step content fades out and moves 12 px left (120 ms), the new one fades in from 12 px right (180 ms). Going back mirrors it. The stepper circle fills in 180 ms. Focus moves to the step heading |
| Step validation error | The first invalid field scrolls into view (smooth, centred) and receives focus; its error text fades in 120 ms; the field border changes colour over 120 ms |
| Hint card (“What this code means”) | Opens below its field with the accordion height motion (220 ms), closes in 180 ms; opens only when the user asks (info button or when the field gets focus the first time) |
| Draft saved | A small “Saved” text with a tick fades in beside the buttons for 2 seconds after each save |
| RFQ table rows | Rows fade in 150 ms with no stagger; a row whose quote count changes live shows the new number with a 600 ms tint highlight |
| Quotes list sort or filter | Same as the catalog: old rows dim to 60% while loading, new rows cross-fade 180 ms |
| Compare selection bar | Slides up from the bottom when 2 or more quotes are ticked (220 ms), slides down when fewer |
| Overlay: OvQuote, OvCounterOffer, OvAcceptOffer | Dialog motion from Module 2 (260 ms open, 180 ms close). On phones they are bottom sheets. While a request is running the close button, Escape and the backdrop do nothing |
| OvToastOffer | The standard toast (slides in 200 ms, stays 4 s) with a “View” action that scrolls to the offer |
| Connection banner | Slides down from under the header 180 ms; hides 180 ms after the connection returns, after showing “Back online” for 2 seconds |
| Tab title and favicon badge | Update at once, no motion |
| Skeletons | Chat list rows, message bubbles (alternating left and right), RFQ rows and quote cards, each the size of the real item; they show only after 200 ms of loading and for at least 300 ms |

**Rules a junior developer must follow**

1. Never animate `height` or `top` of something that holds a text input or the message list; it makes typing and scrolling lag.
2. Never run two animations on the same element at the same time; remove the first before starting the second.
3. Every animation that moves things has a reduced motion version: only a short fade.
4. Do not animate on every incoming event. If more than 10 events arrive in a second (a long catch up after reconnect), apply them without animation.
5. Test with a throttled CPU (4 times slower in browser tools); the chat must still scroll and type smoothly.

## 5. Real-time client

Build this before any chat screen. It is one small piece of code, `lib/live/`, that every page uses. A page never opens its own connection and never calls `EventSource` itself.

*Diagram: The live connection always finds its way back to Live (live connection states · 5 states)*

Connection states of LiveConnection. The banner shows in every state except Live.\
Connecting\
Live\
Reconnecting\
Refreshing login\
Offline\
first event\
drops\
replayed\
reauth event\
no network\
new token\
online event or 30 s retry

In the picture, “Live” is the only state with no banner. In every other state the banner is visible and the composer still works: messages go to the outbox (below) and are sent as soon as the connection returns.

**What `LiveConnection` does (build in this order)**

1. A class with `start()`, `stop()`, `on(type, handler)` and a readable `status` (a Svelte rune). One instance exists for the whole signed-in session, created in the signed-in layout and stopped on sign out.
2. `start()` opens `new EventSource('/api/v1/stream')`. The cookie goes with it (same site). The browser adds `Last-Event-ID` on its own when it reconnects.
3. On `open` the status becomes Live and the retry counter resets to zero.
4. On a named event (`message.new`, `offer.updated`, `thread.read`, `typing`, `presence`, `notification.new`, `rfq.quote_received`) parse the JSON data and call the handlers registered for that type. A handler that throws is caught and logged; it never stops other handlers.
5. On `error` close the source, set status Reconnecting, wait with growing delay (1, 2, 4, 8, 16, then 30 seconds, plus up to 20% random time so thousands of users do not return at the same second) and start again.
6. On the `reauth` event (the server tells us the login is about to end): set status Refreshing login, call the session refresh from Module 1 (one call even if several tabs are open), then start again. If the refresh fails with 401, stop and send the user to sign in with `return_to`.
7. Listen to `window` `offline` and `online`: on `offline` set Offline and stop retrying; on `online` start at once. Also retry every 30 seconds while Offline in case the event did not fire.
8. Listen to `document` `visibilitychange`: when the tab is hidden for more than 2 minutes, close the stream to save battery; when it becomes visible, start again and run a catch up (below).
9. After every start that follows a gap, run the catch up: refetch the thread list, the open thread’s newest messages (`after=<last id>`), the unread counts and the notifications. The server replay fills small gaps; the refetch covers long ones (more than 7 days of events are not replayed).

**One stream for many tabs.** Use `BroadcastChannel('sd-live')` with a simple leader election: the first tab takes a lock with `navigator.locks.request('sd-live-leader', ...)`, opens the stream and posts every event to the channel; other tabs listen to the channel and do not open a stream. When the leader tab closes, the lock passes to another tab, which opens the stream. If `navigator.locks` is missing (very old browsers), every tab opens its own stream; the server allows 3.

**Sending a message (the outbox)**

This is the part that needs the most care. Follow these steps exactly.

1. The user presses Send. Make a `client_id` with `crypto.randomUUID()`.
2. Put a message object in the thread’s cache with `status: 'sending'`, the text, the `client_id` and a temporary sort key at the end. The bubble shows at once.
3. Save the same object in the outbox (`idb-keyval`, key `outbox:<thread id>`), so a refresh does not lose it.
4. Call `POST /v1/threads/{id}/messages` with `client_id` and the text.
5. On success replace the temporary object with the server’s message (match by `client_id`), remove it from the outbox. If the response says `masked_warning`, show the “Keep contact details on Saudaro” notice under the bubble.
6. On a network error or 5xx: keep `status: 'failed'`, keep it in the outbox, and retry automatically when the connection returns (up to 5 times, with the same `client_id`, so the server never makes a copy). After that, wait for the user to tap Retry.
7. On a 4xx error: do not retry. Show the reason on the bubble (“Not sent. This conversation is closed”) with Delete. Remove it from the outbox when the user deletes it.
8. When the stream delivers the same message back (it will, because both sides get the event), ignore it if a message with that `client_id` or id is already in the cache.

**Receiving a message**

1. The stream sends `message.new` with thread id and message id (no text).
2. If the thread is open: fetch that message (`GET .../messages?after=<last id>`), add it to the cache in id order, ignore duplicates. If the tab is visible and the user is within 120 px of the bottom, send `POST .../read` (debounced 400 ms) and scroll; otherwise show the “new message” pill and leave the read state alone.
3. If another thread is open or none: update the thread list entry (last message, time, unread +1) from a small fetch of that thread and move it to the top.
4. Update the unread counts in the header and the tab title.
5. If the tab is hidden and the user allowed alerts, show a desktop alert with only the sender name (“New message from Al Noor Rice Mills”); never the text.

**Read, typing and online**

- Send `POST .../read` only when the thread is open, the tab is visible and the newest message is on screen. Never when the tab is in the background.
- Send `POST .../typing` at most once every 3 seconds while the user types, and never for an empty box. Show “typing...” for 5 seconds after the last typing event; clear it when a message arrives from that person.
- Show “online” only when the last `presence` event or thread header says so, and say nothing (not “offline”) otherwise.

**Ordering.** Messages are ordered by the server’s id. A message the user is sending (no id yet) is shown last and takes its place by id when confirmed. Do not sort by time on the client; clocks differ.

**Time.** The server sends `server_time` with list responses. Save the difference to the browser clock once and use it for countdowns, so a wrong clock on the user’s computer does not show a wrong expiry.

**Things this client must never do:** open more than one stream per tab, put message text in a URL or log, keep a stream open after sign out, retry a 4xx error, or assume an event arrives exactly once (always make handlers safe to run twice).

## 6. Data layer

Data comes from the API through `openapi-fetch` (generated types, so a wrong field name fails the build) and is cached by TanStack Query. The rules from Module 2 stay: components never call `fetch`; they use a query or mutation from `lib/api/rfq.ts`, `lib/api/threads.ts`, `lib/api/samples.ts`. Money is a string from the server (never a float); convert only when showing.

**Query keys**

| Data | Key | Stale time | Notes |
| --- | --- | --- | --- |
| My RFQs list | `['rfqs', 'mine', {status, page}]` | 30 s | Keyset paging with `useInfiniteQuery` |
| One RFQ | `['rfq', id]` | 30 s | Patched by events |
| Quotes of an RFQ | `['rfq', id, 'quotes', {sort, filter}]` | 15 s | Patched by `rfq.quote_received` |
| Q&A of an RFQ | `['rfq', id, 'questions']` | 60 s |  |
| Board list | `['board', {filters}]` | 60 s | Public; guests see the first rows only |
| Board detail | `['board', number]` | 60 s |  |
| RFQs for my store | `['rfqs', 'for-me', {page}]` | 30 s | Sellers |
| Match preview | `['rfq-preview', hash of the form]` | 0 | Called with a 600 ms debounce |
| Thread list | `['threads', {tab}]` | 10 s | Tabs All, Unread, Offers, Orders |
| One thread header | `['thread', id]` | 30 s | Store, deal terms, status, mute, block |
| Messages | `['thread', id, 'messages']` | Infinity | Managed by hand (below) |
| Negotiations | `['negotiations']` | 30 s | The active list page |
| Samples | `['samples', {status}]` and `['sample', id]` | 30 s |  |
| Unread counts | `['unread']` | 30 s | Header badges |
| Notifications | `['notifications', {page}]` | 30 s |  |

All keys also contain the signed-in company id as the first item, so switching company never shows old data. On sign out, `queryClient.clear()` and also remove IndexedDB outbox items.

**Messages are special.** Do not use a normal query that refetches. The message list is an infinite query with `staleTime: Infinity`, `refetchOnWindowFocus: false` and `refetchOnReconnect: false`; only the live code (section 5) and the catch up change it, always with `queryClient.setQueryData`. Reasons: a refetch would make the list jump, drop the “sending” bubbles and fight with the stream. Keep pages as `{messages: [...], next_cursor}` and a helper `addMessage(threadId, message)` that finds the right place by id, ignores duplicates and returns the old data if nothing changed.

**Event to cache table (the whole live behaviour is this table)**

| Event | What to do |
| --- | --- |
| `message.new` | Messages helper `addMessage` (open thread) or thread list update; unread count +1 if not open |
| `thread.read` | Set the “read” ticks up to the given message id; no refetch |
| `typing` | Local state only, not in the cache |
| `presence` | Local state only |
| `offer.updated` | Patch the offer card in messages and the thread header (`deal`), invalidate `['rfq', id, 'quotes']` |
| `deal.agreed` | Patch the thread header status to “Deal agreed”, show the system line, invalidate `['negotiations']` |
| `rfq.quote_received` | Invalidate `['rfq', id]` and its quotes; update the count in `['rfqs','mine']` without a fetch |
| `rfq.updated` | Invalidate `['rfq', id]` and the lists (status change, extended, closed, expired) |
| `question.new` and `question.answered` | Invalidate `['rfq', id, 'questions']` |
| `sample.updated` | Invalidate `['sample', id]` and `['samples']` |
| `notification.new` | Add to `['notifications']`, increase `['unread']` |
| `reauth` | Handled by `LiveConnection`, not by the cache |

Events carry ids only. If a handler needs data, it fetches that one item; it never trusts data from the event for amounts or text.

**Mutations**

| Action | Type | Cache change |
| --- | --- | --- |
| Send message | Optimistic (section 5) | Message helper |
| Mark read | Fire and forget | Unread counts patched at once, rolled back on error |
| Mute, unmute thread | Optimistic | Thread header and list |
| Hide own message (within 5 min) | Optimistic | Bubble becomes “You removed a message” |
| Create, save draft RFQ | Not optimistic | Replace the draft in the cache with the response |
| Publish RFQ | Not optimistic (the server decides) | Invalidate RFQ lists, go to the RFQ page |
| Submit quotation | Not optimistic | Invalidate `['rfq', id, 'quotes']`, show toast |
| Create offer, counter | Not optimistic | The offer arrives back as a message and an event; do not add it twice |
| Accept offer | Not optimistic (money terms) | Wait for the server, then patch the card |
| Withdraw offer | Not optimistic | Same |
| Close, extend RFQ | Not optimistic | Replace RFQ in the cache |
| Request sample, cancel sample | Not optimistic | Invalidate samples |

**Errors.** One helper turns the API error envelope (`error.code`, `field_errors`, `request_id`) into: a field error (forms), a banner (page level) or a toast (actions). The table of codes and their messages is in section 9; show `request_id` in a small “Copy error code” link for 5xx errors so support can find them.

**Idempotency.** Create RFQ, submit quotation, create offer, accept offer and request sample send an `Idempotency-Key` header made once per form open (`crypto.randomUUID()`), kept in the form state, and reused on retry. A new key is made only after a success or when the form content changes after a failure that was a 4xx.

## 7. Forms and validation

Every form uses `sveltekit-superforms` with a Zod schema in `lib/schemas/`. The same limits as the backend (Module 3 backend doc, section 10) are used; the server is still the final judge, and its `field_errors` are shown under the matching field. Rules for all forms: validate on blur for a field and on submit for the whole form; show an error only after the user touched the field or tried to submit; trim text; show a counter for long text (“412 / 2000”); disable the submit button only while sending (never because the form is invalid, so the user can press it and see what is wrong); warn before leaving with unsaved changes.

**Post RFQ (5 steps)**

| Step | Field | Rule | Notes |
| --- | --- | --- | --- |
| 1 Product | Title | 5 to 120 characters | Suggested from category |
|  | Category | Required, second level | Two level picker |
|  | HS code | Optional, 6 to 10 digits | Hint card; digits only, dots removed |
|  | Description and specs | 10 to 4000 characters |  |
|  | Attachments | Up to 5 files, 10 MB each, PDF, JPG, PNG, DOCX, XLSX | Uploaded at once, shown with progress and remove |
| 2 Quantity and schedule | Quantity | Number above 0, up to 3 decimals | Shows unit next to it |
|  | Unit | Required | List from the category |
|  | Target price | Optional, above 0 | With currency; “Visible to sellers” radio |
|  | Required by date | Today plus 7 days or later, within 1 year |  |
|  | Deadline for quotes | Between 1 hour and 60 days from now, before the required date | Default 14 days |
|  | Repeat order | Optional | One time, monthly, quarterly |
| 3 Shipping and payment | Destination country | Required |  |
|  | Destination port or city | Required, 2 to 80 characters |  |
|  | Incoterm | Required | EXW, FCA, FOB, CIF, CFR, DAP, DDP; hint card for each |
|  | Payment terms | Required | LC, TT advance, TT after delivery and so on; hint card |
|  | Packaging notes | Optional, up to 500 characters |  |
| 4 Supplier requirements | Visibility | Verified stores, Invited stores or Private link | Invited needs 1 to 50 stores |
|  | Required certificates | Optional multi select | From the Module 2 list |
|  | Supplier country | Optional multi select |  |
|  | Minimum history | Any, 1, 3, 5 years |  |
| 5 Invoicing and billing | Billing name, address, tax number | Optional, text limits as in Module 1 company profile | Saved with the RFQ. Not shown to sellers |
|  | Invoice currency and email | Optional | Email checked by format |

**How the wizard behaves (build exactly like this)**

1. One Superform for all steps, with one Zod schema per step and a final merged schema. “Next” validates only the current step.
2. Autosave: when the user has changed something, save the draft 2 seconds after the last change, and when moving to the next step. First save creates the draft (`POST /v1/rfqs`), later saves update it (`PATCH`). Show “Saving...” and then “Saved”. If saving fails, show “Not saved. Retrying” and retry silently; never lose the form.
3. Local backup: also write the form to IndexedDB on each change (`rfq-wizard:<draft id or new>`). On opening the wizard, if a backup is newer than the server draft, ask “Continue where you left off?”.
4. The step number is in the URL (`?step=3`). A user cannot open a step ahead of the first invalid step; they are moved back to it with the error shown.
5. The summary sidebar shows the main numbers and the match preview count. The count uses `POST /v1/rfqs/match-preview` with only category, country, certificates and history; it shows “About 18 matching verified stores”, or “Not enough matching stores yet. You can still post” when below 3, or “Looking...” while loading. It never lists stores.
6. “Post RFQ” validates all steps. If a step is invalid, go to the first invalid step and show its errors. If the account cannot publish (no company profile, not verified at the needed level), the API returns `RFQ_INCOMPLETE` or a verification code; show a banner with the missing item and a link to fix it.
7. After publish, go to `/rfqs/[id]` with a success toast. For Private link, show a dialog once with the link, “Copy” and the words “This link is shown only now”. The link cannot be shown again; the owner can create a new one.
8. “Save as draft” saves and goes to the list. “Discard draft” asks for confirmation.

**Quotation (OvQuote)**

| Field | Rule |
| --- | --- |
| Unit price | Above 0, up to 4 decimals, currency from the RFQ (cannot change) |
| Quantity offered | Above 0; may be lower than requested, then a note appears “Less than the requested quantity” |
| Incoterm and port | Defaults from the RFQ; the seller may change them |
| Lead time | Whole days, 1 to 365 |
| Validity | 1 to 60 days, default 14 |
| Payment terms | From the RFQ list |
| Message | Up to 1000 characters; contact guard warning shows live if it finds an email, phone or link |
| PDF | Optional, one file, 10 MB |

The total (“USD 45,250”) is calculated for display only. If the price is more than 3 times away from the target price, the server returns `QUOTE_OUT_OF_RANGE`; show a confirm line “This price looks very different from the target. Check it”, with the field highlighted. If the seller already quoted, the form opens as a revision and says so (`QUOTE_EXISTS` is handled by switching to the revision call).

**Counter offer (OvCounterOffer) and new offer**

| Field | Rule |
| --- | --- |
| Price per unit | Above 0, same currency as the thread |
| Quantity | Above 0 |
| Incoterm, port, payment terms, lead time | As in quotation |
| Valid for | 1 hour to 14 days; default 48 hours |
| Note | Up to 500 characters |

The card shows “Change from the last offer” with the changed fields in bold. The button is disabled while the other side’s offer is not pending and the user has no pending offer of their own to withdraw. If the user already has a pending offer, the server returns `OFFER_PENDING_OWN`; the form says “You have an offer waiting. Withdraw it first” with a Withdraw button.

**Accept offer (OvAcceptOffer)**

1. The dialog shows the offer terms read only, the total and the words “This creates an agreement with the seller”. A checkbox “I confirm these terms” must be ticked.
2. The request sends the `offer_hash` of the offer as it was shown, and an `Idempotency-Key`.
3. `OFFER_CHANGED` (the other side changed it meanwhile): the dialog switches to “This offer changed” and shows the new terms with a new confirm checkbox; nothing is accepted.
4. `OFFER_EXPIRED`, `NOT_RECEIVER`, `THREAD_CLOSED`: show the matching message and close the dialog after the user presses OK.
5. Success: the toast “Offer accepted”, the card changes, and, only when Module 4 is on, a button “Go to order” appears.

**Chat message**

1 to 4000 characters after trimming; an empty or space only message cannot be sent. Pressing Enter sends and Shift+Enter makes a new line on desktop; on phones Enter makes a new line and the send button sends. Pasted files in the box are added as attachments.

**Chat file.** Up to 5 files per message, 10 MB each, same types as RFQ. Check type and size before upload and show the error on the file chip. Executables and archives are refused.

**Sample request (3 steps)**

| Step | Field | Rule |
| --- | --- | --- |
| 1 Sample | Quantity | Above 0, within the seller’s limit shown on the product |
|  | Free or paid | Chosen from what the product offers (`SAMPLE_NOT_OFFERED` if not) |
|  | Purpose | Optional, up to 300 characters |
| 2 Delivery | Recipient name, phone, address lines, city, postal code, country | Required except line 2; phone checked with `libphonenumber-js`; these are sent encrypted and only the seller sees them after the request is accepted |
|  | Courier | From the product list (seller arranges, buyer account, pay on delivery) |
| 3 Review | Read only summary | Terms checkbox must be ticked; “Send request” |

Save as draft saves to the server with `draft: true`.

## 8. Page by page

For each page: what loads, what the user can do, how each part works, and the states. Every page has four states you must build: **loading** (skeleton), **empty** (message and one clear action), **error** (message, “Try again”, `request_id` for 5xx) and **normal**. Every list page has these three extra cases: slow network, 0 results after filters, and a very long list.

**8.1 `/rfqs/new` and `/rfqs/[id]/edit` (Post RFQ wizard)**

- Loads: the draft if an id is given, category tree, units, Incoterms, certificate list (all cached for 1 hour).
- Works: see section 7. A published RFQ opens in edit mode with locked fields: title, category, quantity, unit and destination cannot change once there are quotes (`RFQ_LOCKED_FIELD`); those fields are disabled with the note “Locked because stores have quoted”. Description, attachments, deadline (extend only), packaging notes can change.
- Empty or error: if the category tree fails to load, step 1 shows “Could not load categories. Try again” and the wizard cannot move on.
- Guards: signed in, buyer company with a profile; otherwise the Module 1 gate with `return_to`.

**8.2 `/rfqs` (my RFQs)**

- Loads: counts for Open, Quotes received, Awaiting reply, Draft (from the list call) and the first page of the list for the selected tab. The tab is in the URL (`?tab=open`).
- Works: a row is a link to the RFQ (a draft goes to the wizard). A row’s quote count updates live. “Post RFQ” button at the top.
- States: empty for a new user shows “You have not posted an RFQ yet” with a “Post your first RFQ” button; empty tab shows “No RFQs here”.
- Phones: rows become cards with status chip, product, quantity, quotes count and close date.

**8.3 `/rfqs/[id]` (RFQ detail, buyer)**

- Loads: RFQ, quotes (sort and filter in the URL), questions.
- Top: title, number, status chip, deadline countdown, buttons Edit, Extend, Close (shown by status).
- Quotes tab: table (cards on phones) with store name and verification badge, unit price, total, Incoterm, lead time, validity, tags. Row buttons: **Negotiate** (opens the thread, creating it if needed, then goes to `/chats/[id]`), **Accept** (opens OvAcceptOffer for the quote’s first offer; if the quote has no offer yet, the button is called “Start deal” and opens the thread with the offer composer), checkbox to compare.
- Compare tab: needs 2 to 4 ticked quotes; side by side with the lowest value in each row marked; the same table on phones scrolls sideways with the first column fixed.
- Q&A tab: questions from sellers and the buyer’s answers (public to all quoting sellers). Answer form up to 1000 characters.
- Activity list: events like “Store X quoted” and “Deadline extended”, from the server.
- Live: new quotes appear with the highlight; a banner “3 new quotes” is shown instead if the user has scrolled or changed sort, so rows do not jump.
- Closed RFQ: all buttons that change data are removed; quotes stay readable; a line says why (“Closed by you”, “Expired”, “Awarded”).

**8.4 `/board` (RFQ board, public)**

- Loads: public RFQs with filters category, country, quantity range, closes soon, search. Filters are in the URL, as in the Module 2 catalog.
- Shows: product, quantity, destination, Incoterm, closing time, quote count band (“5+ quotes” never the exact number for sellers). The buyer name is never shown: “Buyer contact details stay hidden until you quote”.
- Guests: first 10 rows only, with a sign in gate for more and for the Quote button.
- Sellers: a badge “Matches your store” on matched RFQs; “Quote” button.
- SEO: indexable, with the public fields only.

**8.5 `/board/[number]` (board detail)**

- Shows the public RFQ fields and, for a signed in seller who quoted, buyer company name and attachments (the server decides what to send).
- Buttons by state: Guest “Sign in to quote”; Seller without a store “Create your store” (`NO_STORE`); Seller not matched “This RFQ is limited to other stores” (`NOT_MATCHED`); Seller matched “Send quote” (opens OvQuote); Seller who quoted “Edit your quote”; Closed “This RFQ is closed”.
- Ask a question form for sellers (up to 500 characters).

**8.6 `/seller/rfqs` (RFQs for my store)**

Tabs: New for you, Quoted, Won, Missed. Same table component as 8.2 with different columns (buyer country, quantity, closes, my quote status). New items are marked with a dot until opened. Empty state: “No matching RFQs yet. Add products and certificates to match more” with a link to the store setup.

**8.7 `/chats` and `/chats/[id]` (inbox and conversation)**

- Layout on desktop: two columns, list on the left (360 px), conversation in the middle, deal panel on the right (320 px; closed by default below 1280 px, opened with an icon). On tablets: list and conversation, panel as a drawer. On phones: list is one screen; `/chats/[id]` is a full screen with a back arrow; the deal panel is a bottom sheet.
- List: tabs All, Unread, Offers, Orders; search by store name or RFQ number (server side, 300 ms debounce); each row shows avatar initials, store name, RFQ title, last message (text cut to one line, “Offer: USD 905 / MT” for offers, “File: contract.pdf”), time, unread badge and a mute icon. Rows reorder live.
- Conversation header: store name with verification badge, RFQ link, online dot, and icon buttons for deal panel and menu (Mute, Report, Block).
- Message list, oldest at the top. A thread opens at the first unread message. Loading older messages happens when the user scrolls to the top (cursor paging, 30 messages each time).
- Messages: text bubbles (links shown as plain text, never clickable inside masked content), file cards, offer cards, system lines (“Offer expired”, “Deal created”, “Sample requested”). Read ticks on the user’s own messages. A message the user removed shows “You removed a message”.
- Composer: auto growing text box, attach button, send button, quick action chips. The contact guard shows live under the box: “Phone numbers, emails and links are hidden until a deal is agreed”.
- Deal panel: store card, current terms and status, price history (a small list of offers with dates), documents (files shared in the thread), actions (Mute, Report, Block), and a note “Keep payments and documents on Saudaro”.
- Blocked: a thread with a blocked company shows a read only message and no composer; the block can be removed from the menu.
- Closed thread: after the RFQ is awarded to another store, the thread shows “This RFQ was awarded to another store” and the composer is disabled.

**8.8 `/negotiations` (active negotiations)**

A table of threads with a pending or recent offer: store, RFQ, last offer price, status chip, time left, Open button. Filters Waiting for me, Waiting for them, Expiring soon. Rows change live. Empty state: “No active negotiations” with a link to RFQs.

**8.9 `/samples/new?...` and `/samples` (sample requests)**

- New: three steps (section 7). It opens from a product page, a quote or a chat, with the product (and thread) passed in the URL; without it the page shows “Choose a product” with a product picker.
- List: tabs Requested, Accepted, Shipped, Delivered, Declined; each row shows product, store, quantity, status and date. Detail view shows the status timeline and, for the seller after accepting, the delivery details; the buyer sees courier and tracking number when the seller adds them.
- Seller actions: Accept, Decline (reason required), Mark as shipped (courier and tracking number up to 60 characters).

**8.10 `/notifications`**

List grouped by Today, Yesterday, Earlier; each row has an icon, text, time and a link. Unread rows have a tint; opening one marks it read. “Mark all read” button. Preferences link to Module 1 notification settings, which only show In-app and Email.

## 9. Edge cases

This is the list a junior developer should read twice. Every row has what happens, what the user sees, and what the code does. Build each one and write a test for it (section 13).

**9.1 Error codes from the API and what to show**

| Code | Meaning | What the user sees | What the code does |
| --- | --- | --- | --- |
| `RFQ_INCOMPLETE` | A required field is missing at publish | Banner “Complete these items to post” with the list | Go to the first missing field’s step |
| `RFQ_NOT_OPEN` | RFQ closed, expired or awarded | “This RFQ is no longer open” | Refresh the RFQ, disable quote and edit buttons |
| `RFQ_LOCKED_FIELD` | Field cannot change after quotes | Field error “Locked because stores have quoted” | Reset the field to the server value |
| `NOT_MATCHED` | Seller does not match the RFQ rules | “This RFQ is limited to other stores” | Hide the quote button |
| `NO_STORE` | Seller has no store | “Create your store to quote” | Link to store setup |
| `QUOTE_EXISTS` | Seller already quoted | Form becomes “Revise your quote” | Switch to the revise call with the existing quote loaded |
| `QUOTE_OUT_OF_RANGE` | Price very far from target | Confirm line under the price | Highlight price; allow send after confirm |
| `OFFER_PENDING_OWN` | User already has a pending offer | “Withdraw your pending offer first” | Show Withdraw button |
| `OFFER_CHANGED` | Offer changed before accept | “This offer changed” with new terms | Show new terms and a fresh confirm |
| `OFFER_EXPIRED` | Offer ran out of time | “This offer has expired” | Update the card to Expired |
| `NOT_RECEIVER` | User tried to accept their own offer | “Only the other side can accept” | Hide Accept on own offers (this is a code bug if it shows) |
| `THREAD_CLOSED` | Thread closed | “This conversation is closed” | Disable the composer |
| `BLOCKED` | One side blocked the other | “You cannot message this company” | Read only thread |
| `TOO_LATE` | Hide window (5 minutes) passed | “You can remove a message only in the first 5 minutes” | Remove the menu item |
| `ATTACHMENT_LIMIT` | Too many or too large files | Message on the file chip | Remove the file from the send list |
| `SAMPLE_NOT_OFFERED` | Product has no samples | “This store does not offer samples” | Hide the sample button |
| 401 | Login ended | See 9.2 | Refresh session, then retry once |
| 403 | Not allowed | “You do not have access” page | Do not retry |
| 404 | Not found or foreign data | “We could not find this page” | Never say whether it exists |
| 409 | Conflict (idempotency in progress) | Wait and retry once after 1 second | Same key |
| 413 | File too large at the gateway | Same as `ATTACHMENT_LIMIT` |  |
| 422 | Validation | Field errors | Map `field_errors` to fields |
| 429 | Too many requests | “Slow down for a moment” with the seconds from `Retry-After` | Disable the action until then |
| 5xx | Server problem | “Something went wrong. Try again” with Copy error code | Retry reads automatically (2 times); never retry writes without the same idempotency key |

**9.2 Session and token**

| Case | Handling |
| --- | --- |
| Token ends while the user is typing a long message or form | The server proxy refreshes silently (Module 1). The form is never reset. If refresh fails, a dialog “Your session ended. Sign in again” opens over the page, and the draft is saved locally; after sign in the user returns to the same page with the text back |
| Two tabs refresh at the same time | One refresh call using `navigator.locks`; the other tab waits and reuses the result |
| User signs out in one tab | Other tabs get a `BroadcastChannel` message, stop the stream, clear data and go to sign in |
| Company switched | Stream restarts, caches cleared, page goes to the list of the new company |

**9.3 Connection and timing**

| Case | Handling |
| --- | --- |
| Network drops while sending | Message stays “sending”, then “failed” after 10 seconds; retried automatically when online (section 5) |
| Stream drops for hours (laptop closed) | Catch up after wake: refetch lists and the open thread’s newest messages; if more than 200 new messages, show the last 50 and load the rest on scroll up |
| Same message arrives twice (event and response) | Ignore by `client_id` or id |
| User double clicks Send, Accept or Post | The button is disabled at the first click; the idempotency key is the same; the server returns the first result |
| User presses Back during a request | The request continues; when the page is left, the result is shown as a toast if it succeeded |
| Wrong clock on the user’s computer | Countdowns use server time offset (section 5) |
| Countdown reaches zero | Show “Checking...” for up to 5 seconds and ask the server; show Expired only after the server confirms (or after the next event) |
| Offline for a long time with an unsent RFQ draft | Local backup restores it (section 7) |
| Slow network (more than 3 seconds) | Skeletons stay; actions show spinners; nothing shifts |
| User is on a very slow device | Virtual list over 200 messages; no animations when the CPU is slow (`prefers-reduced-motion` or more than 10 events a second) |

**9.4 Negotiation logic**

| Case | Handling |
| --- | --- |
| Both sides send an offer at nearly the same time | The server allows one pending offer; the second gets `OFFER_PENDING_OWN` or the first is replaced by a counter. The UI always shows what the server says; the losing form shows “A new offer arrived. Review it first” and keeps the user’s numbers in the form |
| Other side withdraws the offer while the dialog is open | The dialog switches to “This offer is no longer available” |
| Accept pressed but the offer expired 1 second before | `OFFER_EXPIRED`; the card updates; the user can send a new offer |
| Buyer awards to another store while a seller is typing | The thread status event closes the composer; the typed text stays visible so it is not lost |
| RFQ is closed while a seller is quoting | `RFQ_NOT_OPEN` on send; the form stays with the text; a banner explains |
| Deadline extended while a seller views the RFQ | `rfq.updated` event updates the countdown and the row |
| Seller revises the quote while the buyer compares | The compare table updates the price with the old price struck through (section 4) and a small note “Updated” |
| Buyer edits an RFQ after quotes | Only allowed fields; the sellers get a notification and a system line; quotes marked “RFQ changed” until the seller confirms |
| Quantity lower than the buyer asked | Shown with a warning chip “Partial quantity” |
| Different currency in an offer | Not possible; the currency is fixed to the RFQ. If the data shows another currency, show it with its code and log an error |
| User tries to put a phone number in a message before a deal | The server masks it and returns `masked_warning`; the bubble shows the masked text and the notice “Contact details are shared after a deal” |
| Message with only a link | Same masking; the link text is hidden |
| Very long word or URL in a message | The bubble breaks long words (`overflow-wrap: anywhere`) and never causes sideways scroll |
| Message with right to left text (Arabic, Urdu) | Each bubble uses `dir="auto"` so it aligns correctly |
| Emoji only message | Shown larger (no bubble tint change); count as normal text |

**9.5 Blocking, reporting, muting**

| Case | Handling |
| --- | --- |
| Block | Confirm dialog explains the effect (no new messages, RFQ quotes hidden); on success the composer is replaced by a line and the thread leaves the active tabs |
| Blocked by the other side | The user is not told; sending gives `BLOCKED` with “You cannot message this company” |
| Report | Dialog with reason list and note up to 500 characters; success toast; the thread stays |
| Mute | The thread stays in the list with a mute icon; no desktop alerts and no unread count in the header; the unread dot on the row stays |

**9.6 Files**

| Case | Handling |
| --- | --- |
| Wrong type or too big | Rejected before upload with the reason on the chip |
| Upload fails halfway | Chip shows Retry and Remove; the message cannot be sent while a chip is failed |
| Same file added twice | Allowed in a chat; in the RFQ the second is ignored with a hint |
| Download link ends (links last 60 seconds) | The download button asks for a new link at each click; never store the link |
| Image preview | Only images from the server’s signed link; shown in a dialog with Escape and arrow keys to move |
| File in a message of a hidden message | Removed with the message |

**9.7 Multi tab and multi device**

| Case | Handling |
| --- | --- |
| The same thread open in two tabs | Both show the same messages; only the focused, visible tab sends read marks |
| Message sent from another device | Arrives as an event; the sending tab already has it by `client_id` and ignores the copy |
| 4th tab opened | The server closes the oldest stream; that tab shows the connection banner and uses the leader tab’s events through the channel |
| User opens a link to a thread of another company | 404 page |
| Opening an RFQ link after it expired | The page shows the RFQ as Expired with a “Post a similar RFQ” button for the owner |

**9.8 Roles**

| Case | Handling |
| --- | --- |
| Viewer role | Sees RFQs, chats and samples, but every button that changes data is disabled with a tooltip “Your role cannot do this”; the composer is replaced by “View only” |
| Sales role | Can quote, chat, offer and accept up to what the company allows; cannot delete RFQs |
| Admin and owner | Everything |
| Role changes while the page is open | The `/v1/me` refetch on the next focus updates the buttons; an action that the server rejects with 403 shows “Your role changed” and refreshes |

**9.9 Display**

| Case | Handling |
| --- | --- |
| Very long store or product name | One line with an ellipsis and the full text in a tooltip (title) |
| Missing logo | Initials circle with a colour from the company id |
| Money of 0 or missing | Show “Not set” and never “0” |
| Large numbers | `Intl.NumberFormat` with the user’s currency settings; no scientific notation |
| Date in another time zone | Show in the user’s time zone; the tooltip shows the full date and zone |
| 99+ unread | Show “99+” |
| 1000+ RFQs in a list | Keyset paging with a “Load more” button; no page numbers |
| Zero quotes on an RFQ | The empty message “No quotes yet. Stores that match will see it” with the match count if known |
| Deleted or suspended store in an old thread | The name stays; the thread is read only with the note “This store is no longer active” |

## 10. Routing, guards, notifications and SEO

**Route guards.** Guards run in `+layout.server.ts` files, so a page never renders for the wrong person.

| Route | Guest | Signed in | Extra rule |
| --- | --- | --- | --- |
| `/board`, `/board/[number]` | Public view (limited) | Full view | Quote button needs a store |
| `/rfqs`, `/rfqs/new`, `/rfqs/[id]`, `/rfqs/[id]/edit` | Go to sign in with `return_to` | Allowed | Company must have a profile; edit only for the owner company; viewer role is read only |
| `/seller/rfqs` | Sign in | Allowed | Needs a store, else “Create your store” page |
| `/chats`, `/chats/[id]` | Sign in | Allowed | Thread must belong to the user’s company, else 404 |
| `/negotiations`, `/samples`, `/samples/new`, `/notifications` | Sign in | Allowed | Same company rule |
| `/rfq/join/[token]` (private link) | Sign in, then back | Allowed | Token checked by the server; invalid or old token shows “This link is not valid” |

`return_to` is accepted only if it starts with a single `/` and not `//`, and only for our own paths. After sign in the user lands back with the form or thread intact.

**Deep links.** A notification, email or push opens the exact target: a quote goes to `/rfqs/[id]?quote=<id>` and scrolls to that row with a highlight; an offer goes to `/chats/[id]?offer=<id>` and scrolls to the card; a sample goes to `/samples/[id]`. If the target is gone, show the page’s normal 404 with a button to the list.

**Notification centre (header bell).**

1. The bell shows the unread count (99+). Click opens a popover with the last 10 items and “View all”.
2. An item click marks it read, closes the popover and navigates.
3. New notifications arrive live and increase the count; if the popover is open the item is added at the top without moving the list under the cursor (a “New” pill appears instead when the user has scrolled).
4. Chat messages do not create a bell item per message; the chat icon shows its own unread count. A bell item is created for offers, quotes, RFQ events and samples.
5. Desktop alerts are asked for only after the user presses “Turn on alerts” in settings, never on page load.

**Tab title and favicon.** `(3) Saudaro` when there are unread items; the title returns to normal when none. A thread page shows `Store name - Saudaro`.

**SEO and meta**

| Page | Robots | Title pattern | Notes |
| --- | --- | --- | --- |
| `/board` | index, follow | `Open buying requests - Saudaro` | Canonical without filter parameters except category |
| `/board/[number]` open | index, follow | `{Product} {Quantity} - RFQ {number} - Saudaro` | JSON-LD is not used; only public fields in the page |
| `/board/[number]` closed | noindex, follow | Same | After 30 days the server returns 410 |
| All other Module 3 routes | noindex, nofollow | `{Page} - Saudaro` | `X-Robots-Tag` header also set |

Private pages never put names, prices or quantities in the `<title>` of a shared link preview (no Open Graph tags on private pages).

**URL state.** Filters, sort, tab, step and page cursor live in the URL (`replaceState` for typing, `pushState` for tab and step changes). Message text, offers and personal data never go in a URL.

## 11. Responsive behaviour

Breakpoints are the same as in Modules 1 and 2: 560, 820 and 1024 px, content width up to 1280 px. Build phone first, then widen. Minimum tap target is 44 by 44 px. Test at 360, 390, 768, 1024, 1280 and 1536 px wide.

| Page or part | Phone (below 560) | Tablet (560 to 1023) | Desktop (1024 and up) |
| --- | --- | --- | --- |
| Post RFQ wizard | One column; the stepper becomes “Step 2 of 5” with a thin progress bar; the summary moves to a sticky bar at the bottom with the match count and a Next button | Two columns when 820 or wider; summary below the form otherwise | Form on the left, sticky summary on the right (320 px) |
| RFQs list, board, seller list | Cards, one per row; filters in a bottom sheet opened by a Filters button with a count | Table with fewer columns (hide Incoterm and Destination) | Full table |
| RFQ detail quotes | Quote cards; compare tab scrolls sideways with a fixed first column; buttons Negotiate and Accept at the bottom of each card | Cards in two columns | Table |
| Chats | List screen; opening a thread is a new screen with a back arrow; the header is sticky; the composer is sticky at the bottom above the keyboard | List and conversation side by side; deal panel is a drawer | Three columns |
| Deal panel | Bottom sheet (up to 85% height) | Right drawer 360 px | Fixed column |
| Overlays (Quote, Counter, Accept) | Bottom sheets with a drag handle; content scrolls, buttons stay at the bottom | Centred dialog 560 px | Centred dialog 560 px |
| Header | Logo, bell, chat icon, avatar; menu in a drawer | Same | Full header |
| Compare selection bar | Fixed above the bottom with count and Compare button | Same | Same |
| Sample request | One column, steps as before | Same | Two columns with the summary on the right |

**Phone details that are easy to miss**

1. Use `100dvh` for full screen chat and `env(safe-area-inset-bottom)` for the composer so it is not covered by the home bar.
2. When the keyboard opens, the composer stays above it and the list keeps the last message visible (use the `visualViewport` API to adjust).
3. Inputs use font size 16 px or more so that iOS does not zoom in.
4. Use the right `inputmode` and `autocomplete`: `decimal` for price and quantity, `tel` for phone, `email` for email.
5. Swipe and long press are extras only: every action also has a visible button or a menu item.
6. Long press on a message opens its menu (Copy, Hide if allowed); on desktop it is a hover menu with the same items.
7. Hover only features (tooltips) must have another way on touch devices, such as the info button.
8. Tables never overflow the page: wrap them in a container with `overflow-x: auto` and a visible shadow at the edge when more can be scrolled.
9. Pull to refresh is not built; the stream and catch up cover it.

**How to test responsive**

- Playwright projects for 360x740, 390x844, 768x1024, 1280x800 and 1536x864 run the same flows: post RFQ, quote, chat, counter, accept, sample.
- Check there is no horizontal page scroll at any width (a test that compares `document.scrollingElement.scrollWidth` with the window width).
- Check with browser zoom 200% and with a larger font setting.

## 12. Accessibility, performance and security

**Accessibility (target: WCAG 2.2 AA)**

| Part | Rule |
| --- | --- |
| Message list | `role="log"` with `aria-live="polite"` and `aria-relevant="additions"`. Announce only new messages from others (“Al Noor: We can do 905”); never announce the user’s own messages or typing |
| Typing | Not announced; shown visually only |
| Offer card | A `section` with an `aria-label` like “Offer from Al Noor, USD 905 per MT, waiting for reply”; the status is text, not only colour; the countdown has `aria-label` with the full time left and is not live (no ticking announcements) |
| Status changes (accepted, expired) | One polite announcement in a visually hidden live region |
| Wizard | Each step heading receives focus on step change; the stepper is an ordered list with `aria-current="step"`; errors are linked with `aria-describedby`; an error summary at the top of the step lists the problems as links to the fields |
| Dialogs and sheets | Bits UI traps focus, closes on Escape, returns focus to the button; the first focus goes to the heading or first field |
| Tables | Real `table` with `th scope`; sortable headers are buttons with `aria-sort`; on phones cards keep the same reading order |
| Compare | Checkboxes have labels (“Compare quote from Al Noor”); the compare bar announces the count |
| Composer | Label “Message” (visually hidden); send button has a name; Enter behaviour is explained in a hint available to screen readers |
| Connection banner | `role="status"`, announced politely |
| Colour | All text meets 4.5:1 (3:1 for large text and icons); status always has an icon or word; focus ring 2 px `--brand` with 2 px offset on every interactive item |
| Keyboard | Everything works with keyboard: Tab order follows the screen; in the chat list arrow keys move between rows; `Ctrl+Enter` sends in the composer on desktop; Escape closes overlays; no keyboard trap |
| Motion | Reduced motion removes sliding and pulsing (section 4) |
| Zoom and text | Works at 200% zoom and with 150% text; no fixed heights on text containers |
| Touch | 44 px targets; at least 8 px between buttons |

**Performance targets**

| Measure | Target |
| --- | --- |
| Chat page JavaScript (first load, gzip) | At most 90 KB on top of the app shell |
| Board page LCP on a mid range phone, 4G | 2.5 s or better |
| Interaction delay (INP) | 200 ms or better; typing in the composer must stay below 50 ms per key |
| Layout shift (CLS) | 0.1 or lower; skeletons have the final size; images have width and height |
| Opening a thread with 50 messages | Messages visible in 300 ms after the data arrives |
| Memory | The messages cache keeps at most 500 messages per thread in memory; older ones are dropped from the cache and fetched again on scroll |

How to meet them:

1. Load the chat page code, the wizard and the compare view with dynamic `import()` so the board and lists stay small.
2. Do not render long lists fully: virtualize message lists above 200 items and tables above 100 rows.
3. Debounce typing (match preview 600 ms, search 300 ms, typing event 3 s throttle).
4. Use `$derived` for calculated values; never run expensive code inside a template.
5. Avoid reading layout (like `offsetHeight`) in loops; read once and write once.
6. Event handlers for the stream must be cheap; batch cache updates when many events arrive together (collect for 50 ms, then apply once).
7. Preload the next step’s data (for example units and Incoterms) when the wizard opens.
8. Images (avatars, previews) use `loading="lazy"` and fixed sizes.

**Security rules for this module**

| Rule | How |
| --- | --- |
| Messages are text | Render with Svelte’s normal `{text}` output only. Never use `{@html}` for any user content. Line breaks with CSS `white-space: pre-wrap` |
| Links | Links in text are not made clickable before a deal; after a deal, links open with `rel="noopener noreferrer nofollow ugc"` and `target="_blank"` |
| File previews | Only images and PDFs from signed links; PDFs open in a new tab (no inline embed); filenames are shown as text |
| Signed links | Never saved in the cache for more than 50 seconds; never put in the URL bar or logs; a new link is requested at each click |
| Tokens | Cookies only (`httpOnly`); nothing in `localStorage` or `sessionStorage`. IndexedDB holds only unsent message text, drafts and form backups; it is cleared at sign out |
| Company data | The company id never comes from the page; the server uses the session. The client never sends a company id |
| Private fields | Delivery addresses, tax numbers and buyer names for other companies are never put in the cache of the wrong thread; on sign out and company switch the cache is cleared |
| Private link token | Shown once; never stored in the cache; removed from the URL after the first load (`history.replaceState`) |
| Offers | The client never calculates what the server accepts; Accept always sends `offer_hash`; the total shown is for display only |
| Idempotency | Keys are random, never derived from user data |
| Logs and analytics | Never log message text, prices, file names or addresses; error reports contain `request_id`, route and status only |
| Content Security Policy | `default-src 'self'`; `connect-src 'self'`; `img-src 'self' data: blob:` and the storage host; no inline scripts except SvelteKit’s nonce |
| Clipboard | “Copy” only copies what the user sees; the private link copy needs a user click |
| Drag and drop | Only files; text drops into the composer are accepted as plain text |
| Open redirects | `return_to` rule in section 10 |
| Dependencies | Lockfile committed; `npm audit` in CI; no new package without a note in the pull request |

## 13. Project structure, build order, testing and checklist

**Folder structure (new for Module 3, inside the Module 1 and 2 layout)**

| Folder or file | Contents |
| --- | --- |
| `src/lib/live/` | `LiveConnection.ts`, `leader.ts` (tab leader), `handlers.ts` (event to cache table), `outbox.ts`, `serverTime.ts` |
| `src/lib/api/rfq.ts`, `threads.ts`, `offers.ts`, `samples.ts`, `notifications.ts` | Queries and mutations with keys (section 6) |
| `src/lib/schemas/rfq.ts`, `quote.ts`, `offer.ts`, `sample.ts`, `message.ts` | Zod schemas with the limits (section 7) |
| `src/lib/components/rfq/` | `RfqRow`, `RfqTable`, `QuoteCard`, `QuoteTable`, `CompareTable`, `QaList`, `MatchPreview`, `InviteStoresDialog` |
| `src/lib/components/chat/` | `ThreadList`, `ThreadListItem`, `MessageList`, `MessageBubble`, `SystemLine`, `OfferCard`, `FileCard`, `Composer`, `TypingBubble`, `DealPanel`, `ConnectionBanner`, `NewMessagesPill` |
| `src/lib/components/forms/` | `Stepper`, `Field`, `MoneyInput`, `QtyInput`, `HintCard`, `FileDrop` and the select inputs |
| `src/lib/components/overlays/` | `OvQuote`, `OvCounterOffer`, `OvAcceptOffer`, `OvConfirm`, `OvBlock`, `OvReport` |
| `src/routes/(app)/rfqs/**`, `chats/**`, `negotiations`, `samples/**`, `seller/rfqs`, `notifications` | Private pages |
| `src/routes/(public)/board/**` | Public board pages |
| `tests/` | `unit/`, `component/`, `e2e/`, `mocks/` (MSW handlers and a fake stream server) |

**Build order (do it in this order, one step per pull request)**

1. Shared form parts: `Field`, inputs, `Stepper`, `FileDrop`, `StatusChip`, `Countdown`, `Badge` and their tests.
2. API layer and query keys for RFQs; the RFQs list and detail pages (read only) with skeletons, empty and error states.
3. Post RFQ wizard with autosave, backup, match preview and the private link dialog.
4. Board list and detail, guest limits, SEO.
5. `LiveConnection`, leader tab, catch up, and the connection banner (test with the fake stream server).
6. Thread list and chat page: messages, composer, outbox, read ticks, typing, files, unread counts.
7. Quotation form and RFQ detail quote actions, compare, Q&A.
8. Offers: offer cards, counter, accept, withdraw, expiry, with all error codes.
9. Negotiations page, deal panel, block, report, mute.
10. Samples: request wizard, list, seller actions.
11. Notifications: bell, centre page, tab title, desktop alerts.
12. Roles, guards and deep links.
13. Motion pass, responsive pass, accessibility pass, performance pass.
14. Full end to end flows and the final checklist.

**Testing plan**

| Level | Tool | What to test |
| --- | --- | --- |
| Unit | Vitest | Zod schemas (every limit, both sides of it), `formatMoney`, date helpers, `addMessage` (order, duplicates), outbox (retry, dedupe), server time offset, `return_to` check, event to cache handlers |
| Component | Testing Library | Composer keys (Enter, Shift+Enter, Ctrl+Enter), message states (sending, failed, sent, read), offer card states, wizard step validation, forms showing server `field_errors`, role disabled buttons |
| Contract | MSW with generated types | Every error code in section 9.1 is returned once and the UI result is checked |
| Stream | Fake stream server | Open, event, drop, reconnect with `Last-Event-ID`, `reauth`, offline and online, hidden tab, two tabs |
| End to end | Playwright | The main flows below, on desktop and phone sizes |
| Accessibility | axe in Playwright | Every page in every state with no serious issues; keyboard only pass of the wizard and chat |
| Visual | Playwright screenshots | Each design board at 1280 and 390 px compared with the baseline |

**End to end flows (each must pass)**

1. Buyer posts an RFQ through 5 steps, refreshes in the middle and the draft comes back.
2. Seller opens the board, signs in, quotes; buyer sees the quote live.
3. Buyer clicks Negotiate; messages go both ways; a failed send is retried.
4. Seller sends an offer; buyer counters; seller accepts; deal is created and the card is final.
5. Offer expires while the buyer has the accept dialog open.
6. Both sides click accept twice; only one deal exists.
7. Network goes off for 30 seconds during a chat; no message is lost or doubled.
8. Token ends during typing; the text is still there after refresh.
9. Buyer closes the RFQ while a seller is quoting.
10. Sample request from a product page, accepted and shipped by the seller.
11. Block and report flows.
12. Viewer role sees everything but cannot change anything.

**Checklist for every pull request**

- Matches the design board at all breakpoints (or the gap is listed in section 3).
- Loading, empty, error and normal states exist.
- Every API error code that can come from this call is handled (section 9.1).
- Buttons that send data are disabled while sending and use an idempotency key.
- No `{@html}`, no secrets or message text in logs, no tokens in storage.
- Keyboard, screen reader and 200% zoom checked.
- Reduced motion checked; no motion that blocks typing or scrolling.
- Tests added for the new logic and the new edge cases.
- No console errors or warnings; no unused code.
- Types come from the generated API types; no `any`.

**Definition of done for Module 3**

1. All pages in section 8 work for buyer, seller and viewer roles.
2. All end to end flows pass on desktop and phone sizes.
3. The live connection recovers from every case in section 9.3 without a refresh and without lost or doubled messages.
4. No serious accessibility issues; performance targets in section 12 met on a mid range phone.
5. Every design board of Module 3 is matched or its gap is written down and agreed.
6. The Module 3 backend contract tests and the frontend contract tests use the same OpenAPI file and pass.
7. Boards that do not exist yet (section 3) are listed with the owner who will design them.

**Common mistakes to avoid**

- Fetching messages again on every event (use the cache helpers).
- Sorting messages by the browser time.
- Letting a failed send disappear.
- Trusting a price shown in the event or the page instead of the server’s offer.
- Forgetting to clear caches and IndexedDB on sign out.
- Opening a stream in each component.
- Making every error a toast; field errors belong under the field.
- Animating height of the message list.
