# SAUDARO Frontend Architecture: Module 1 (Foundation and Access)

Dec 23, 2026 · @Muhammad Wahab Ansari

## 1. Scope

Module 1 builds the app shell and the sign-in and account pages, all new code, matching the design file screen for screen. It talks to the Module 1 backend only (see the backend architecture doc). The design boards are a visual reference; no HTML or CSS is copied from them or from any older app.

**Pages and routes**

| Page | Route | Who can open it |
| --- | --- | --- |
| Login | `/login` | Signed-out only |
| Sign up (3 steps) | `/signup` | Signed-out only |
| Forgot password | `/forgot-password` | Signed-out only |
| Reset password | `/reset-password` | Anyone with a valid link |
| Verify email | `/verify-email` | Anyone with a valid link, plus a “check your inbox” state |
| Accept invitation | `/accept-invitation` | Anyone with a valid link. Not in the design yet; reuses the auth layout |
| Account: Profile, Company, Notifications, Security, Team | `/account/profile`, `/account/company`, `/account/notifications`, `/account/security`, `/account/team` | Signed-in |
| Not found | any unknown URL | Everyone |
| Error page | shown on a server error | Everyone |
| Design system (all components and states) | `/design-system` | Development builds only |

**Shared parts built in this module:** header with mega menu, footer, currency selector (signed-out header), avatar menu (signed-in), toast, modals (invite teammate, remove member, sign out everywhere, session expired).

**Left out of Module 1:** chat, RFQs, products, orders, payments, invoices, the Verification and Addresses tabs of Account (they belong to later modules), OTP, phone verification, Google and WhatsApp sign-in. Header links that point to later modules open a simple “not available yet” page until those modules exist.

## 2. Decided stack

The frontend is SvelteKit with Svelte 5 and strict TypeScript. React Query itself needs React, so Svelte uses **TanStack Query**, the same library with a Svelte adapter (`@tanstack/svelte-query`): same query keys, caching, mutations and invalidation, written for Svelte. Check each version against its documentation when installing, especially which adapter version supports Svelte 5.

| Need | Choice | How it is used |
| --- | --- | --- |
| Framework | SvelteKit 2, Svelte 5, `adapter-node` | Server rendering, form actions, server routes. Runs on Railway as its own service |
| Language | TypeScript, strict mode | `svelte-check` in CI; no `any` |
| Styling | Plain CSS: global tokens file plus Svelte scoped styles | The design’s colours, radii, spacing and type become CSS variables. No Tailwind, so values cannot drift from the design |
| Behaviour of components | Bits UI | Unstyled, accessible parts for dialog, popover, dropdown menu, select, tabs, tooltip, accordion, checkbox, radio group, switch, avatar. Styled by us to the design. (Radix UI is React-only; Bits UI is its Svelte counterpart) |
| Icons | `phosphor-svelte`, duotone weight | The design uses Phosphor Icons duotone (core version 2.1.1). Import icons one by one so only used ones are bundled |
| Font | `@fontsource-variable/inter`, self-hosted | Same Inter as the design, no request to Google |
| API calls and caching | TanStack Query for Svelte | Every read and write after sign-in |
| Typed API client | `openapi-typescript` and `openapi-fetch` | Types are generated from the backend’s OpenAPI file, so a changed URL or field breaks the build instead of production |
| Forms | `sveltekit-superforms` | Same schema checks in the browser and on the server, field errors, dirty tracking |
| Validation | Zod | One schema per form in `src/lib/schemas`, with limits copied from the backend doc |
| Phone numbers | `libphonenumber-js` (min build) | Format and check numbers; send them in international format |
| Password strength meter | `@zxcvbn-ts/core`, loaded only on password pages | Visual hint only; the real rules are length and the server’s breach check |
| Motion | Svelte’s own transitions, CSS transitions, View Transitions API | No animation library. See section 4 |
| Money display | `Intl.NumberFormat` | Rates come from `/v1/fx-rates` |
| Tests | Vitest, Testing Library for Svelte, Playwright, `@axe-core/playwright`, MSW for unit tests | See section 11 |
| Quality | ESLint (`eslint-plugin-svelte`, `typescript-eslint`), Prettier, `svelte-check` | Run in CI and in a pre-commit hook |
| Packages | Node 22 LTS, pnpm with a committed lock file | `pnpm install --frozen-lockfile` in CI; install scripts allowed only for listed packages |

Not used on purpose: Tailwind, any UI kit with its own look, any state library besides TanStack Query and Svelte’s own state, any analytics or third-party script, Storybook (the `/design-system` page does its job inside the app).

## 3. Design fidelity

The values below were read from the design file and become the only source of colour, size and shape in the app. Nothing is picked by eye. If a value is missing here, the design is checked first and this table is updated before the code is.

### Tokens

| Token | Value | Use |
| --- | --- | --- |
| `--brand` / `--brand-h` | `#2F6AD0` / `#2859B3` | Primary buttons, links, focus, selected states |
| `--tint` / `--tint-l` | `#F3F7FE` / `#C3D8F8` | Light blue fills and borders (info tag, selected row) |
| `--ink` / `--ink2` / `--muted` | `#1A2B3C` / `#3A4B5D` / `#5F6F80` | Headings and body / secondary text / hints |
| `--s0` / `--s1` / `--s2` | `#FFFFFF` / `#F6F9FF` / `#F0F5FE` | Surfaces |
| `--line` / `--line2` | `#E8EEF7` / `#D7E0EE` | Dividers / input and button borders |
| `--navy` / `--navy2` | `#0B1B3A` / `#13306B` | Dark panels, shadow colour |
| `--ok` `--warn` `--bad` | `#14683F` `#6F4800` `#B0231A` | Text colours for success, warning, error |
| `--ok-bg` `--warn-bg` `--bad-bg` | `#E4F5EB` `#FFF3D6` `#FDEAE8` | Their backgrounds (with borders `#B5E0C8`, `#F2D48F`) |
| Focus ring | 2 px `--brand`, offset 2 px | Every focusable element |
| Input focus | border `--brand` and `0 0 0 3px #E3EDFC` | Fields |
| Font | Inter, then system fonts; body 14 px, line height 1.5, headings letter spacing -0.015em | Whole app |
| Type sizes used | 11, 11.5, 12, 12.5, 13, 13.5, 14, 15, 16, 17, 18, 20, 30 px | Weights 500 and 600 only |
| Page width | 1280 px maximum, 32 px side padding | Content container |
| Breakpoints | 560, 820 and 1024 px (max-width) | Layout changes; the top info bar hides at 820 |
| Radii | 5 (checkbox), 8, 10, 12 (inputs, cards), 14 (toast), 16, 18 (modal), 999 (buttons, tags) | Shapes |

Spacing runs on a 4 px base with steps 4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 32, 40.

### Component specs

| Component | Spec from the design |
| --- | --- |
| Button | Height 40, side padding 18, pill shape, 14 px weight 600, 8 px gap between icon and text. Large: 48 high, 26 padding, 15 px. Small: 32 high, 14 padding, 13 px. Primary: blue fill, white text, darker on hover. Outline: white, `--line2` border, blue border and text on hover. Ghost: `--s2` fill. Text: no fill, blue on hover |
| Icon button | 36 px circle, `--line` border, blue border and icon on hover |
| Field | Height 40, radius 12, 1 px `--line2` border, 14 px side padding, 10 px gap. Icons inside are `--muted`. Placeholder `#8A98AB`. Prefix and suffix are separated by a 1 px line. Error: `--bad` border and a 12 px error line with an icon. Textarea: at least 84 px high |
| Checkbox and radio | 18 px box, checkbox radius 5, 1.5 px `--line2` border. Checked checkbox: blue fill and white tick. Checked radio: white inside with a 5 px blue ring. Only the control changes, never the row |
| Segmented control | 4 px padding, pill, `--s2` track, selected segment white with a soft shadow |
| Tag | 22 px high, pill, 11.5 px weight 500. Variants: neutral, success, info, warning, dark |
| Modal | Radius 18, shadow `0 30px 70px -24px #0b1b3a88` plus `0 2px 6px #0b1b3a22`. Header padding 22 24 8, body 14 24 6, footer 18 24 22 with buttons right-aligned, 10 px gap |
| Toast | Radius 14, padding 14 16, 4 px left bar in blue, green (`#22A862`) or red (`#D6453A`), shadow `0 14px 34px -14px #0b1b3a77` |
| Tooltip | Text only, no title line. Opens and closes with a soft move, scale and fade (section 4) |
| Alert | Tinted background and border from the success, warning or error set, icon at the left |
| Icons | Phosphor duotone, 20 px by default, `currentColor`. Simple stroke ticks (not duotone) for check marks |

### Keeping the build identical

1. Tokens and component specs live in one file and one test: a Playwright test opens `/design-system` and compares each component’s computed height, radius, border, colour and font with these tables.
2. Each page is compared with its design board at 1440 px wide. The design boards are rendered once to PNG and stored; a visual test fails when a page differs by more than a small threshold, and a person reviews every difference.
3. A person checks icons by name against the design’s icon list; any icon not in the design is not allowed.

### Where the design must change for Module 1

The design still shows features removed or not yet built. These edits to the design come first, so code and design agree:

| Screen | In the design | In Module 1 |
| --- | --- | --- |
| Login | “Email or phone”, Google button, WhatsApp OTP button | “Email” only. Google and WhatsApp OTP removed. Keep “Keep me signed in” and “Forgot password?” |
| Sign up | Step 3 “Verification”, mobile number required with a WhatsApp note, “main products” picker | Step 3 becomes “Check your email” with a resend button. Mobile number optional (saved, not verified) and the WhatsApp note removed. The products picker is removed until the catalog exists |
| Verify email | Six-digit code box | “Check your inbox” text, resend button, and a confirm button on the link page |
| Reset password | “At least 8 characters” | “At least 12 characters” |
| Notifications | WhatsApp, SMS and in-app columns, WhatsApp alerts block, quiet hours | One email on/off switch per event. Other channels and quiet hours return when built |
| Account | Tabs Verification and Addresses, “Settlement currency”, “View documents” | Hidden or removed. Company verification status shows as a read-only tag |
| Modals | “Verify your phone” | Removed |
| Missing | No accept-invitation screen | New screen using the auth layout |

## 4. Motion and component behaviour

Every element that opens, closes, appears or changes state follows one set of rules and one set of timings, so the app feels the same everywhere. The tooltip timings come from the design (260 ms open, 180 ms close, soft move, scale and fade, with the arrow fading too). The other timings are starting values, to be tuned in the motion spike on real phones (see section 11).

### Rules

1. Animate only `transform`, `opacity`, colours, border colour and shadow. Never width, height, top or left, so animations stay on the graphics card and do not shake the layout.
2. Opening is slightly slower than closing: the user waits for nothing on the way out.
3. Everything can be interrupted. Open then close within 100 ms must reverse smoothly from where it was, never jump or get stuck.
4. Overlays grow from their trigger (the menu’s transform origin is the button), not from the screen centre.
5. Layout never jumps: loading placeholders, error lines and spinners reserve their space or animate into it.
6. Hover effects apply only on devices that can hover. Touch gets a press state instead.
7. With reduced motion on, movement and scaling are removed and only a short fade (100 ms) remains.

### Tokens

| Token | Value |
| --- | --- |
| `--ease-out` | `cubic-bezier(.22, .9, .3, 1)` (from the design’s tooltip) |
| `--ease-in` | `cubic-bezier(.4, 0, 1, 1)` |
| `--ease-std` | `cubic-bezier(.4, 0, .2, 1)` |
| `--t-fast` / `--t-base` | 150 ms / 240 ms |

Svelte transitions use the same curves through a small `bezier()` helper in `lib/motion/easing.ts` (with a unit test), so CSS and Svelte animations match.

### Behaviour of each component

| Component | Open | Close | What moves | Also required |
| --- | --- | --- | --- | --- |
| Button | Hover colour 150 ms | Press: scale .98 for 80 ms | Colour, transform | Loading keeps the same width: the spinner replaces the text in place. Disabled has no hover |
| Field | Focus: border and 3 px ring, 150 ms | Blur: same, reversed | Border colour, shadow | Error line slides in over 160 ms. Error and hint share one line slot |
| Checkbox, radio | Box fills in 120 ms, tick draws in 160 ms | Reverse | Colour, tick stroke | Whole label is clickable; only the control highlights |
| Switch | Thumb slides 180 ms | Reverse | Transform, colour | Space and Enter toggle |
| Tabs | Indicator slides 240 ms to the new tab | n/a | Transform, width as scale | Panel fades in 160 ms. Tabs scroll sideways on small screens with the active tab kept in view |
| Accordion, collapsible | 240 ms | 200 ms | Height through a `grid-template-rows` 0fr to 1fr change, plus opacity | No measuring in code |
| Tooltip | 260 ms after a 250 ms hover delay | 180 ms after an 80 ms delay | Move 4 px, scale .96 to 1, fade; arrow fades | Opens on keyboard focus too. Touch: tap to open, tap elsewhere to close |
| Dropdown menu, select, popover | 180 ms | 120 ms | Fade, scale .98 to 1, move 4 px from the trigger | Arrow keys, type-ahead, Escape, focus returns to the trigger |
| Modal | Backdrop fades 200 ms; panel 260 ms, up 12 px, scale .97 to 1 | Panel 180 ms, backdrop 160 ms | Opacity, transform | Focus trap, Escape and backdrop click close it, focus goes back to the opener, page scroll locked with no side shift, background inert |
| Bottom sheet (modals under 560 px) | 320 ms slide up | 220 ms slide down | Transform | Same modal rules; drag handle optional later |
| Toast | 240 ms, up 12 px and fade | 180 ms | Opacity, transform | Success 5 s, error 8 s, paused while hovered or focused. Three at most; newer ones push older ones with a 200 ms move. Announced politely to screen readers |
| Page change | 180 ms cross-fade |  | View Transitions API through SvelteKit’s `onNavigate` | Skipped when reduced motion is on or the browser lacks support |
| Loading placeholder | Appears only if loading lasts over 150 ms, then stays at least 300 ms | Fades out 150 ms | Shimmer loop 1.4 s | Same size as the real content, so nothing jumps |

### How overlays are built

Bits UI handles focus, keys and accessibility. Overlays are drawn only while open, inside `forceMount` and a `child` snippet, with a Svelte transition, as Bits UI’s own transition guide describes. Pop-ups that open and close quickly (menu, select, popover) use one symmetric `transition:`, which Svelte reverses smoothly. Modal, toast and tooltip, which need different open and close times, use `in:` and `out:`; the motion spike checks that a rapid open and close still looks right in the installed Svelte version.

```svelte
<Dialog.Root bind:open>
  <Dialog.Portal>
    <Dialog.Overlay forceMount>
      {#snippet child({ props, open })}
        {#if open}
          <div {...props} class="scrim" in:fade={{ duration: 200 }} out:fade={{ duration: 160 }}></div>
        {/if}
      {/snippet}
    </Dialog.Overlay>
    <Dialog.Content forceMount>
      {#snippet child({ props, open })}
        {#if open}
          <div {...props} class="modal" in:pop={{ duration: 260 }} out:pop={{ duration: 180 }}>
            {@render children?.()}
          </div>
        {/if}
      {/snippet}
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
```

```ts
// lib/motion/pop.ts
import { bezier } from './easing';
const easeOut = bezier(0.22, 0.9, 0.3, 1);
export function pop(_node: Element, { duration = 260, y = 12, scale = 0.97 } = {}) {
  return {
    duration,
    easing: easeOut,
    css: (t: number) =>
      `opacity:${t};transform:translateY(${(1 - t) * y}px) scale(${scale + (1 - scale) * t})`
  };
}
```

The reduced-motion version of each transition is chosen once at start-up from `matchMedia('(prefers-reduced-motion: reduce)')`, so no component has to remember it.

### Keeping motion good

- A unit test reads every `transition-property` in the built CSS and fails on anything outside the allowed list from rule 1.
- Playwright runs open, close, open-again at 50 ms intervals on every overlay and checks the final state is correct and the element is not left half visible.
- Manual check on an iPhone with Safari, a mid-range Android phone and a laptop with the CPU slowed four times in browser tools: 60 frames per second, no dropped frames while opening a modal, a menu or a tooltip.

## 5. Data layer

The browser never talks to the FastAPI service and never holds a token. It calls its own SvelteKit server, which attaches the token from an httpOnly cookie and forwards the call. TanStack Query manages everything after sign-in; the sign-in forms themselves are SvelteKit form actions, because only the server can set the cookies.

### Request paths

| Path | Used for | How it works |
| --- | --- | --- |
| Form actions | Sign up, login, forgot and reset password, verify email, accept invitation, logout | The form posts to its own page. The server validates with the same Zod schema, calls the API, sets or clears cookies, and redirects. Works even before JavaScript loads |
| Proxy `/api/v1/*` | Every call after sign-in (profile, company, team, preferences, rates) | A SvelteKit server route that forwards method, path and body to the API, adds `Authorization: Bearer` from the cookie and the client’s real IP, and returns the answer. Cookies from the API are never passed on |
| Media route `/media/avatar/<id>` | Profile photos | The server fetches the signed storage link from the API and streams the image, so the browser never sees the Supabase address |

The FastAPI service has no public address in Module 1. It is reachable only from the SvelteKit service through Railway’s private network, which removes the whole API from the internet.

### Proxy rules

- Forward only `GET`, `POST`, `PUT`, `PATCH`, `DELETE` to paths under `/v1/`, matched against an allow-list of known URLs. Anything else answers 404.
- Every non-GET call must carry an `Origin` header equal to the site’s own origin, and a JSON content type (or multipart for the photo). Otherwise 403. Together with SameSite cookies this blocks cross-site requests.
- Forward only these headers: content type, accept, a request id (created if missing). Add `X-Forwarded-For` with the client’s IP.
- Request limits: 1 MB body (2 MB for the photo), 15 s timeout, no redirects followed.
- Refresh: if the access token ends within 60 seconds, or the API answers `AUTH_TOKEN_EXPIRED`, the server refreshes once and retries once. Refresh tokens are single-use, so parallel requests share one refresh in progress (an in-memory lock per session). Run one SvelteKit instance in Module 1, and keep Supabase’s refresh reuse window at its default, so a rare double refresh does not sign the user out.
- If refresh fails, cookies are cleared and the browser gets `401 AUTH_SESSION_ENDED`.

### Typed client

The backend exports its OpenAPI file in CI. `openapi-typescript` turns it into types and `openapi-fetch` gives a client where URL, body, answer and error shapes are all typed. All query and mutation functions call this one client, which also converts the standard error body into an `ApiError` (code, message, field errors, request id, status).

### Queries

| Query key | URL | Fresh for | Kept for | Refetch on focus | Refreshed after |
| --- | --- | --- | --- | --- | --- |
| `['me']` | `GET /v1/me` | 5 min | 30 min | Yes | Profile save, photo upload, currency change |
| `['company']` | `GET /v1/company` | 2 min | 30 min | Yes | Company save |
| `['members']` | `GET /v1/company/members` | 30 s | 10 min | Yes | Role change, removal, invitation accepted |
| `['invitations']` | `GET /v1/company/invitations` | 30 s | 10 min | Yes | Invite sent or cancelled |
| `['notification-preferences']` | `GET /v1/me/notification-preferences` | 5 min | 30 min | No | Switch toggled |
| `['fx-rates']` | `GET /v1/fx-rates` | 6 h | 24 h | No | Never by hand |

Query keys come from one factory file, never typed twice. Defaults: retry twice with 1 s then 2 s delay for network errors and 5xx answers, never for 4xx. Mutations are never retried automatically.

### Mutations

| Action | Call | After success |
| --- | --- | --- |
| Save profile | `PATCH /v1/me` | Write the answer into `['me']` so the header updates at once |
| Upload photo | `POST /v1/me/avatar` (multipart) | Update `['me']` |
| Save company | `PUT /v1/company` | Write the answer into `['company']` |
| Switch notification | `PUT /v1/me/notification-preferences` | Optimistic: flip at once, restore the old value and show a toast if the call fails |
| Invite, cancel invite | `POST` and `DELETE /v1/company/invitations` | Invalidate `['invitations']` |
| Change role, remove member | `PATCH` and `DELETE /v1/company/members/{id}` | Invalidate `['members']`; removal is confirmed in a modal first |
| Change password | `POST /v1/auth/change-password` | Toast; other devices are signed out by the server |
| Sign out everywhere | `POST /v1/auth/logout` with scope all | Clear cookies and the whole query cache, go to login |

Only the notification switch is optimistic. Anything involving money, access or people waits for the server.

### First paint without flicker

For signed-in pages the server `load` function fetches `me` (and the page’s own data), and the page passes it to TanStack Query as `initialData`. The header shows the real name, photo and currency in the first HTML, with no loading flash. The query client is created per browser session only, never shared on the server between users.

### Global error handling

| Error | What the app does |
| --- | --- |
| `401 AUTH_SESSION_ENDED` | Clear the cache, show the “session expired” modal, then go to login with the page to return to |
| `403 FORBIDDEN` | Toast “You do not have permission”; the role should have hidden that control already |
| `404 NOT_FOUND` | The page’s own empty or not-found state |
| `409 CONFLICT`, `410 INVITE_EXPIRED` | Message from the API shown in the form or modal |
| `422 VALIDATION_FAILED` | Field errors placed on the matching fields; focus moves to the first one |
| `429 AUTH_RATE_LIMITED` | Message with a countdown from `retry_after`; the submit button waits |
| 5xx or no network | Toast with the request id for support, and a retry button on the section. A banner shows while the browser is offline |

## 6. Forms and validation

Every form uses Superforms with one Zod schema. The schema runs in the browser for instant feedback and again on the server, and the backend checks everything a third time, since the browser can never be trusted. Limits live in one file, `limits.ts`, and a test compares them with the numbers in the backend’s OpenAPI file.

### Schemas

| Field | Rule | Notes |
| --- | --- | --- |
| Email | Trimmed, lower-case, valid format, up to 254 characters | Never checked for “already taken” on screen, which would reveal who has an account |
| Password (sign up, reset, change) | 12 to 128 characters | Strength meter is a hint only; the server also rejects breached passwords and shows its message |
| Password (login) | Not empty, up to 128 characters | No length rule shown at login |
| Confirm password | Equal to the new password | Checked in the browser only |
| Full name | 1 to 120 characters |  |
| Job title | Up to 120 | Optional |
| Mobile number | Optional; valid for the chosen country; sent in international format, at most 20 characters | Not verified in Module 1 |
| Role at sign up | Import, export or both |  |
| Company legal name | 2 to 200 characters |  |
| Country | Two-letter code from a fixed list, shown with its name |  |
| City, address | Up to 120 and 300 characters | Optional |
| Business type | One of the design’s options |  |
| Registration or tax number | Up to 50 characters: letters, digits, spaces, dash, slash | Optional; shown masked after saving |
| Website | Address starting with http or https, up to 300 characters | Optional. If the person types `example.com`, the form adds `https://` |
| Terms | Must be ticked | Sign up only |
| Display currency | One of the eight currencies |  |
| Invite | Email and a role of admin, sales or viewer | An invitation can never create an owner |
| Photo | JPEG, PNG or WebP, up to 2 MB | Checked before upload; the server re-checks and crops |

### Behaviour

- Errors appear when a field loses focus for the first time, then update while the person types, so nobody sees red before finishing a word.
- Submitting an invalid form does not disable the button. It shows all errors, scrolls to the first one below the sticky header, and moves focus there.
- While a request runs the button shows its spinner and ignores further clicks. A second submit of the same form is impossible.
- API field errors are matched to fields by name. Errors with no field show in an alert at the top of the form.
- Wrong-credential and rate-limit messages come from the API as written; the app adds nothing that would reveal whether an email exists.
- A form with unsaved changes asks before leaving the page, and the browser’s own leave warning covers closing the tab.
- The three sign-up steps keep their values in memory only (never in storage), and Back never loses what was typed. Passwords are cleared if the page is reloaded.
- Pasting is always allowed in every field.

### Browser help

| Field | Attributes |
| --- | --- |
| Login email | `type="email"`, `autocomplete="username"`, `autocapitalize="off"`, `spellcheck="false"`, `inputmode="email"` |
| Login password | `autocomplete="current-password"`, with a show and hide button |
| New and confirm password | `autocomplete="new-password"` |
| Name, company, city | `autocomplete="name"`, `"organization"`, `"address-level2"` |
| Mobile number | `type="tel"`, `autocomplete="tel"`, `inputmode="tel"` |
| Every field | A visible label tied with `for`, `aria-invalid` and `aria-describedby` pointing to the hint and error, and the right `enterkeyhint` so the phone keyboard shows Next or Go |

## 7. Page by page

Every page has these states built and tested, not only the happy one: loading placeholder, empty, error with a retry button, offline banner, read-only (for roles that cannot edit), submitting, and field errors. The tables list what is specific to each page.

### Sign-in pages (form actions, no tokens in the browser)

| Page | Calls | Behaviour |
| --- | --- | --- |
| Login | `POST /v1/auth/login` | Email and password. On success the server sets the cookies and goes to the page asked for (`next`, checked against a list of own routes) or to `/account/profile`. “Keep me signed in” ticked: cookies last 7 days; unticked: cookies end when the browser closes. Wrong credentials: one alert, password cleared, focus back in the password field. Unverified email: alert with a “Send the link again” button. Too many tries: message with a countdown. Already signed in: redirected away |
| Sign up | `POST /v1/auth/signup` | Step 1 Account: role cards (Import, Export, Both), full name, job title, work email, mobile, password with meter. Step 2 Business: company legal name, country, city, business type, registration or tax number, website, terms. The request is sent at the end of step 2. Step 3 shows “Check your email” with the address, a resend button (30 s wait between sends) and “Use a different email”. Steps are real browser history entries, so Back goes one step. The answer is the same whether or not the email exists |
| Forgot password | `POST /v1/auth/forgot-password` | Email field. Always shows “If an account exists, we have sent a link”. Resend wait: 60 s |
| Reset password | `POST /v1/auth/reset-password` | Opens from the emailed link. The server reads the token from the address, removes it from the address bar at once, and keeps it in a hidden field. New password, confirm, strength meter. Success: signed in, toast, go to account. Expired or used link: explanation and a button to ask for a new one |
| Verify email | `POST /v1/auth/verify-email` | The link opens a page with a “Confirm my email” button, so email scanners cannot use the link up. Success: signed in and taken to the account with a welcome toast. Expired link: field to send a new one |
| Accept invitation | `GET /v1/invitations/preview`, `POST /v1/invitations/accept` | Shows the company name, the invited email and the role. New person: name and password. Person with an account: one button. Already in a company: clear message with no way forward |

All six pages share the split layout from the design (form on one side, trust panel on the other, no footer). The trust panel hides under 1024 px, as in the design.

### Account pages (signed in, TanStack Query)

| Page | Calls | Behaviour |
| --- | --- | --- |
| Account layout | `GET /v1/me` | Left tab list on desktop; a sideways-scrolling tab strip on phones that keeps the active tab in view. Tabs are real routes, so each can be bookmarked. Each tab slides its indicator and fades its content |
| Profile | `PATCH /v1/me`, `POST /v1/me/avatar` | Photo with “Change photo” (type and size checked, preview before upload), name, job title, mobile. Work email is shown read-only. “Currency and region” card with the display currency list; saving changes prices everywhere at once |
| Company | `GET` and `PUT /v1/company`, `POST /v1/company/reveal-numbers` | Legal name, business type, country, city, address, website, registration or tax number shown as `••••1234`. Owners and admins see a “Reveal” button that shows the full value for 30 seconds. Verification status is a read-only tag. Sales and viewer roles see all fields read-only |
| Notifications | `GET` and `PUT /v1/me/notification-preferences` | One row per event with an email switch. Switching is instant (optimistic). A note says security emails are always sent |
| Security | `POST /v1/auth/change-password`, `POST /v1/auth/logout` | Change password form (current, new, confirm, meter). “Sign out of all devices” opens a confirmation modal |
| Team | `GET` members and invitations, `POST`, `PATCH`, `DELETE` | Members table (photo, name, email, role, remove), pending invitations (cancel), “Invite teammate” opens the invite modal. Only owners change roles. An owner row cannot be removed, and the last owner cannot demote or remove themselves (disabled with a tooltip that says why). Removal asks for confirmation |
| Not found | none | The design’s 404 inside the shell, with “Go to home” and “Browse products” |
| Error | none | The design’s 500 inside the shell. Shows the request id in small text when known. “Try again” reloads the data, not the whole page |

### Modals in this module

Invite teammate, remove member, sign out of all devices, session expired. Each follows the open and close rules in section 4 and turns into a bottom sheet under 560 px.

### Shared shell

| Part | Behaviour |
| --- | --- |
| Header | 76 px high, with the 36 px info bar above it on desktop. Signed out: logo, mega menu, currency button, Sign in, Join free. Signed in: logo, mega menu, avatar menu (Account settings, Sign out). Under 820 px: logo, avatar or Sign in, and a menu button that opens a full-height panel with the menu in accordions and the currency list inside |
| Mega menu | Full width. Opens on hover with a 250 ms hold so the pointer can cross the gap, on click and keyboard too. Left: category list. Right: the hovered category’s links. Closes on Escape, outside click and route change |
| Currency button (signed out only) | Eight currencies; the choice is stored in a cookie so the first page already shows it, and replaced by the profile currency after sign-in. “Sign in to save a default” at the foot |
| Footer | As designed; links to later modules go to the “not available yet” page |

### Changes the backend doc needs for these pages

1. `POST /v1/auth/signup` accepts the optional job title, mobile, city, business type, registration or tax number and website, because they are typed before the user can sign in.
2. New `GET /v1/invitations/preview?token=` returns the company name, invited email, role and whether an account exists. The invite link already proves the person owns that email.
3. `GET /v1/me` also returns email, email-verified flag, role, company id and status, avatar path and display currency.
4. `business_type`, `kind` and `role` are enums in the OpenAPI file, so the generated types give the lists.
5. `GET /v1/fx-rates` returns the base currency, the date and a rate for each of the eight currencies.

## 8. Sessions and route guards

Tokens exist only in httpOnly cookies set by the SvelteKit server. Page scripts cannot read them, and nothing about a session is kept in local or session storage.

### Cookies

| Cookie | Holds | Attributes |
| --- | --- | --- |
| `__Host-sd_at` | Access token (15 minutes) | httpOnly, Secure, SameSite=Lax, Path=/, no Domain |
| `__Host-sd_rt` | Refresh token (7 days, single use) | httpOnly, Secure, SameSite=Lax, Path=/, no Domain |
| `sd_cur` | Chosen display currency for signed-out visitors | Secure, SameSite=Lax, one year, not secret |

The refresh cookie uses Lax, not Strict, on purpose: with Strict, a person who opens the app from an email link after 15 minutes would arrive without the refresh cookie and be sent to login. When “Keep me signed in” is off, both session cookies carry no expiry and end with the browser.

### Server hook

`hooks.server.ts` runs on every request:

1. Read the cookies. Decode only the expiry of the access token to decide whether to refresh; the claims are never used to decide what a person may do.
2. Refresh if needed (one shared refresh per session, as in section 5), and set the new cookies on the response.
3. Put `session` (signed in or not) and a request id into `locals`.
4. Add the security headers from section 10.

Who the person is and what they may do always comes from `GET /v1/me`, never from the cookie.

### Guards

| Route group | Rule |
| --- | --- |
| Signed-out only (login, sign up, forgot password) | A signed-in visitor is redirected to `/account/profile` |
| Signed in (account) | No valid session: redirect to `/login?next=<path>`. Pages answer with `Cache-Control: no-store`, so the Back button after sign out never shows account data |
| Link pages (reset, verify, accept invitation) | Open to everyone; the token is read once on the server and removed from the address bar |
| Role limits | The UI hides or disables what a role cannot do, but the API is what enforces it. A 403 is always handled |

`next` is accepted only if it starts with a single `/`, has no `//`, backslash or scheme, and matches one of the app’s own route patterns. Anything else is ignored.

### Ending a session

- Sign out is a `POST` (never a link), so another site cannot trigger it. It calls the API, clears both cookies and the whole query cache, and redirects to login.
- “Sign out of all devices” asks the API to end every session for the user, then does the same clean-up.
- When the API says the session ended (password changed elsewhere, removed from the company, refresh token reuse), the app clears the cache and shows the “session expired” modal. Its single button goes to login with the current page as `next`.
- Several tabs stay in step: a sign-out in one tab is announced through a `BroadcastChannel` and the other tabs show the same modal.

## 9. Responsive plan and tests

Pages are built mobile first and tested on every screen below before a page counts as done. The design’s breakpoints (560, 820 and 1024 px) decide layout changes; between them everything flows, so no screen width has a broken in-between state.

### Layout rules

| Width | Layout |
| --- | --- |
| Under 560 | One column. Modals become bottom sheets. Buttons in a form footer stack full width. Sign-up role cards stack. Tables turn into stacked rows (name and role on top, actions below) |
| 560 to 819 | One column with wider padding; two-column field pairs return |
| 820 to 1023 | Info bar hidden, menu in a panel, account tabs as a strip |
| 1024 and up | Full header and mega menu; sign-in pages show the trust panel; account has the side tab list |
| Over 1280 | Content stays at 1280 px wide and centred |

- Text sizes never go below 12 px. Fields are 16 px on phones so Safari does not zoom in on focus; the design’s 14 px is kept from 561 px up.
- Layout uses the viewport units `dvh` and `svh`, so the phone’s address bar does not cut off modals or the sign-in form.
- Safe-area insets are respected for sheets and bottom bars on phones with notches.
- Touch targets are at least 44 by 44 px. Controls the design draws smaller (the 36 px icon button) get an invisible larger hit area, so the look does not change.
- Long words, emails and company names wrap or are cut with an ellipsis and a tooltip; nothing pushes the page wider than the screen.
- The app works at 200% browser zoom and with larger system text, and in portrait and landscape.

### Test matrix

| Group | Sizes (px) | Examples |
| --- | --- | --- |
| Small phones | 320 × 568, 360 × 740 | iPhone SE, small Android |
| Phones | 390 × 844, 412 × 915, 430 × 932 | iPhone 15, Pixel 7, iPhone Pro Max |
| Phone landscape | 844 × 390 | Short screens: modals must scroll inside |
| Tablets | 768 × 1024, 820 × 1180, 1024 × 1366 | iPad Mini, iPad Air, iPad Pro, both orientations |
| Laptops | 1280 × 800, 1440 × 900 | Design reference at 1440 |
| Large | 1920 × 1080, 2560 × 1440 | Centred content, no stretching |

Browsers: Chromium, Firefox and WebKit through Playwright, plus a manual pass on real iPhone Safari and Android Chrome before each release.

### What runs on every page at every size

1. No sideways scroll: the page’s scroll width equals the window width.
2. No two clickable elements overlap, and none sits partly outside the screen (a bounding-box check).
3. Touch targets are 44 px or larger, or have an enlarged hit area.
4. Every overlay opens fully inside the screen, scrolls inside itself when taller than the screen, and its close button stays reachable.
5. Screenshots at 390, 820 and 1440 px are compared with the stored baseline; a difference above the threshold fails the build.
6. Keyboard only: every action can be reached and used, with a visible focus ring.
7. At 200% zoom and with text enlarged, nothing is cut off or hidden.

The `/design-system` page shows every component in every state, and runs the same checks, so a component bug is found there before it reaches a page.

## 10. Accessibility, performance and frontend security

### Accessibility (WCAG 2.2 level AA)

- Real elements first: `button`, `a`, `form`, `label`, `table`. ARIA only where Bits UI or the pattern needs it.
- Every field has a visible label. Errors use `aria-invalid` and `aria-describedby`, and a short summary in a polite live region announces how many errors a failed submit found.
- Modals are labelled and described, trap focus, close with Escape and return focus. Toasts use `role="status"` (errors `role="alert"`).
- A “skip to content” link, one `h1` per page, landmarks for header, main and footer, and `lang` on the page.
- Colour is never the only signal: errors also have an icon and text.
- Contrast checked on the design’s colours: body text, muted text (`#5F6F80`, about 5.1:1) and the brand colour on white (`#2F6AD0`, about 5.1:1) pass. The placeholder colour `#8A98AB` is about 2.9:1 and fails; labels always carry the meaning, and the placeholder gets a darker shade, to be agreed with the design owner.
- Motion follows `prefers-reduced-motion`. Nothing flashes.
- A person with a screen reader can finish sign-up, login, password reset and every account action. This is tested with VoiceOver and NVDA before release, besides the automatic axe checks.

### Performance

Targets to measure on a mid-range phone with a slow 4G connection, not assumed:

| Measure | Target |
| --- | --- |
| Largest content shown | Under 2.5 s on sign-in pages, under 3 s on account pages |
| Layout shift | Under 0.05 |
| Reaction to taps and keys | Under 200 ms |
| JavaScript on first load | Sign-in pages about 60 KB or less, account pages about 120 KB or less, compressed |

How: server-rendered first paint; routes split by code; icons imported one by one; the Inter font self-hosted, only the Latin file preloaded, `font-display: swap` with a matched fallback font so text does not jump; the password strength library loaded only on password pages; no third-party scripts; images sized with width and height; the signed-in header comes from server data, so nothing pops in. Lighthouse runs in CI on login and account pages and fails the build if a target is missed.

### Frontend security

| Area | Rule |
| --- | --- |
| Tokens | Only in httpOnly cookies. Nothing in local storage, session storage, URLs or logs |
| Secrets | Browser code gets only variables beginning with `PUBLIC_`, and none of them is secret. The Supabase address and keys exist only on the servers |
| Headers | HSTS (one year, subdomains); `X-Content-Type-Options: nosniff`; `Referrer-Policy: no-referrer` on pages with link tokens and `strict-origin-when-cross-origin` elsewhere; `Permissions-Policy` that switches off camera, microphone and location; `Cross-Origin-Opener-Policy: same-origin` |
| Content Security Policy | Set through SvelteKit with a nonce per request: `default-src 'self'`, scripts only with the nonce, `connect-src 'self'`, `img-src 'self' data:`, `font-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`. Inline style attributes are allowed only if testing shows they are needed |
| Injected HTML | Never. The lint rule against `{@html}` is an error. User text is shown as text only |
| Links in emails | Tokens are read on the server, removed from the address bar, and the pages are `no-store` with no third-party content |
| Redirects | `next` values are checked as in section 8 |
| Forms | Same-origin checks on every write; Svelte’s built-in origin check stays on |
| Uploads | Type and size checked in the browser for speed; the server’s re-encoding is what protects |
| Dependencies | Locked versions, `pnpm audit` and Dependabot, install scripts allowed only for a short list, new packages reviewed for size and maintenance before use |
| Errors | `handleError` hooks log with the request id and show people only a friendly message and that id |
| Shared computers | Sign out clears cookies and the query cache; account pages are `no-store` |

## 11. Project, testing and definition of done

### Structure

```text
src/
  routes/
    (guest)/login, signup, forgot-password          form actions, signed-out only
    (links)/reset-password, verify-email, accept-invitation
    (app)/account/[profile|company|notifications|security|team]
    api/v1/[...path]/+server.ts                     the proxy
    media/avatar/[id]/+server.ts                    photo streaming
    design-system/                                  development only
    +error.svelte
  lib/
    ui/            Button, Field, Input, Select, Checkbox, Radio, Switch, Tabs,
                   Dialog, Sheet, Popover, Menu, Tooltip, Toast, Tag, Avatar,
                   Alert, Card, Skeleton, Stepper, Spinner
    motion/        easing, pop, slide, reduced-motion switch
    api/           generated types, client, ApiError, query keys, queries, mutations
    schemas/       one Zod schema per form, limits.ts
    server/        session, cookies, refresh lock, proxy helpers (server only)
    styles/        tokens.css, base.css, motion.css
    stores/        currency, toasts
  hooks.server.ts  hooks.client.ts
tests/             unit, component, e2e, visual, responsive
```

### Code rules

- All code is new. The design boards are only looked at; nothing is copied from them or from any earlier app.
- Components take typed props, use Svelte 5 snippets for content slots, and keep state local. The only shared state is the query cache, the currency and the toast list.
- Every UI component in `lib/ui` has: a spec row in section 3, every state shown on `/design-system`, a component test for keyboard use and open and close, and no page-specific code in it.
- Colours, sizes, radii and timings come only from tokens. A lint rule rejects raw hex colours and pixel durations outside `styles/`.
- No `any`, no unchecked type assertions, no `{@html}`, no `console.log` left in, no unused icons or props.
- Server-only code lives in `lib/server` and cannot be imported by browser code (SvelteKit enforces this).
- Text for people is in plain, short sentences, as in the design.

### Tests

| Layer | Tool | Covers |
| --- | --- | --- |
| Unit | Vitest | Schemas, `next` checker, money formatting, easing helper, query key factory, error mapping |
| Component | Vitest with Testing Library | Each UI component: keys, focus, open and close, disabled, error, reduced motion |
| End to end | Playwright against the real API and a test Supabase project | Sign up and verify (the test reads the link through a helper available only in the test environment), login, refresh, logout, forgot and reset, profile and company edits for each role, invitation sent and accepted, member removal, session expired, offline |
| Responsive and visual | Playwright projects for the matrix in section 9 | The seven checks listed there |
| Accessibility | `@axe-core/playwright` on every page and every modal | No serious or critical findings |
| Motion | Playwright and unit tests | Allowed animated properties only; rapid open and close leaves no half-visible element |
| Contract | Script | Generated types and `limits.ts` match the backend’s OpenAPI file |
| Performance | Lighthouse CI | Targets in section 10 |

Every pull request must pass type check, lint, unit, component, end-to-end, accessibility, visual and Lighthouse checks before it can merge; Railway deploys only from the main branch.

### Build order

1. **Foundation:** project, tokens, fonts, icons, lint and CI, and the typed API client.
2. **UI kit and motion spike:** build every component with all states on `/design-system`. Test opening and closing on a real iPhone, a mid-range Android phone and a slowed-down laptop; fix timings and the `in:`/`out:` choice before any page exists.
3. **Shell:** header, mega menu, footer, currency, avatar menu, 404 and error pages.
4. **Auth pages:** login, sign up, forgot and reset, verify, accept invitation, with the server hook, proxy and guards.
5. **Account pages:** profile, company, notifications, security, team, and their modals.
6. **Hardening:** full responsive, accessibility and performance passes, then a security review of headers, cookies and the proxy.

### Done means

- [ ] The page matches its design board at 1440 px and at the phone and tablet sizes, reviewed by a person
- [ ] All seven responsive checks pass on the whole matrix and in the three browsers
- [ ] Every open and close feels smooth on a real phone, with no dropped frames
- [ ] Every state exists: loading, empty, error, offline, read-only, submitting, field errors
- [ ] Keyboard-only and screen reader use work; axe finds nothing serious
- [ ] No token, secret or Supabase address is visible in the browser’s code, storage, network list or page source
- [ ] Every API error code is handled with the right message
- [ ] Type check, lint, all tests and Lighthouse pass in CI
- [ ] No code copied from the design file or any old app, no unused code or icons
