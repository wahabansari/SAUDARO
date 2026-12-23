# SAUDARO Complete Test and Completeness Checklist (All Modules)

Dec 23, 2026 · @Muhammad Wahab Ansari

Use this list to check the whole app: what works, what is broken and what is missing. Specs: Module 1 to 6 backend and frontend docs, and the design https://claude.ai/artifact/NuAXsVciZQnz2uZfdn18SS.

## 1. How to use this checklist

This checklist has 320 tests across the 6 modules, the cross-module journeys, security, devices and deployment. Every line is one test with the expected result. The list is written from the Module 1 to 6 docs, so a failed test means the build differs from the plan, and a missing feature shows up as a test you cannot run.

**How to mark a test**

- Tick the box when the result is exactly what the line says.
- Leave it unticked when you have not tested it yet.
- If it fails, do not tick it. Add `FAIL:` and one line at the end (what you saw, on which page, with which account) and a severity.
- If the feature does not exist in the app, add `MISSING:` at the end. Section 13 collects these.

**Severity**

| Severity | Meaning | Example |
| --- | --- | --- |
| S1 Blocker | Money, data leak, security hole, or a deal cannot be finished | A buyer sees another company’s order |
| S2 Major | A main flow breaks but there is a workaround | Invoice PDF fails for one currency |
| S3 Minor | Wrong text, layout slip, slow but works | Date shown in the wrong format |
| S4 Polish | Nice to have | Animation feels abrupt |

**Order of testing**

1. Section 2: prepare accounts and data.
2. Sections 3 to 8: one module at a time, in order, because later modules use earlier data.
3. Section 9: full journeys that join the modules.
4. Sections 10 to 12: security, devices, deployment.
5. Section 13: add up the scorecard and list what is missing.

**Release rule:** no open S1, no more than 5 open S2, and sections 9 and 10 fully ticked.

## 2. Before you test: environment, accounts and data

Test on a staging copy (own Supabase project, own Railway services, own email inbox), never on production. Use real browsers, not only the dev server.

**Environment checks**

- [ ] Staging frontend and API open over HTTPS and `GET /health` answers 200.
- [ ] Staging uses its own database, storage bucket and `FIELD_ENC_KEYS`. Nothing is shared with production.
- [ ] Email goes to a test inbox you can read (outbox worker is running).
- [ ] Railway cron jobs are running: outbox, expiry, FX rates, content sync, retention.
- [ ] `python -m app.cli content sync` has run, so incoterms, HS codes, glossary and help articles exist.
- [ ] Browsers ready: Chrome and Firefox on desktop, Safari on iPhone, Chrome on Android.

**Test accounts (create all of them)**

| Account | Role | Company | Used for |
| --- | --- | --- | --- |
| Visitor | None, signed out | None | Public pages, sign up |
| Buyer owner | owner | Importer company A | RFQs, orders, payments |
| Buyer sales | sales | Importer company A | Role limits |
| Buyer viewer | viewer | Importer company A | Read-only checks |
| Seller owner | owner | Exporter company B | Listings, quotes, invoices |
| Seller admin | admin | Exporter company B | Team and settings |
| Seller viewer | viewer | Exporter company B | Read-only checks |
| Outsider | owner | Company C, unrelated | Cross-company leak tests |
| Staff | support or admin staff | Saudaro | Verification, disputes, tickets |

**Test data to prepare**

- [ ] Company B verified, with 5 products in at least 3 categories and prices in USD, EUR and PKR.
- [ ] Company A unverified, then verified (so you can test both).
- [ ] One RFQ with 3 quotes, one with 0 quotes, one expired.
- [ ] Files: a 1 MB PDF, a 1 MB JPG, a 12 MB file (must fail), an `.exe` renamed to `.pdf` (must fail), an empty file.
- [ ] Test strings: a name with accents, an Arabic or Urdu name, a 5,000 character text, text with `<script>alert(1)</script>`, and an emoji.
- [ ] A stopwatch or the browser network tab to see response times.

## 3. Module 1: foundation and access

Spec: Module 1 backend and frontend docs. Login is email and password with a JWT. There is no OTP, no 2FA and no phone check.

**3.1 Sign up and email check**

- [ ] Sign up with a new email and a strong password: account is created and a verification email arrives.
- [ ] The email link verifies the account and lands on a clear success page.
- [ ] Sign up with an email that already exists: the message does not reveal that the account exists.
- [ ] Weak password (short, common) is refused with a message under the field.
- [ ] Empty fields, invalid email, and a 300 character name each show a field error, not a crash.
- [ ] Sign in before verifying the email: blocked with a clear message and a way to resend.
- [ ] Resend verification works and is rate limited after repeated clicks.
- [ ] An expired or reused verification link shows a friendly error.

**3.2 Sign in, session and sign out**

- [ ] Correct email and password signs in and lands on the dashboard for the role.
- [ ] Wrong password shows one generic message (no hint about which part is wrong).
- [ ] After 5 to 10 wrong tries the account or IP is rate limited and the message says to wait.
- [ ] The session cookie is `httpOnly`, `Secure`, `SameSite` and no token is visible in localStorage or JavaScript.
- [ ] Refreshing the page keeps you signed in; the token refreshes without a visible flicker.
- [ ] Sign out clears the session and the back button does not show private pages.
- [ ] Signing out in one tab signs out the other tab on the next action.
- [ ] Opening a private page while signed out redirects to sign in and returns you to that page after.

**3.3 Password reset and change**

- [ ] “Forgot password” sends an email for a known address and shows the same message for an unknown one.
- [ ] The reset link works once, sets a new password, and the old password stops working.
- [ ] Changing the password inside the account asks for the current password.
- [ ] After a password change other sessions are signed out.

**3.4 Company, team and roles**

- [ ] The first user creates a company and becomes owner.
- [ ] Owner invites a user by email; the invite email arrives and the link joins the right company with the right role.
- [ ] An invite link used twice or after it expires is refused.
- [ ] Owner can change a role and remove a member; the removed user loses access on the next request.
- [ ] Admin cannot remove or demote the owner.
- [ ] Sales and viewer cannot open team settings (page and API both refuse).
- [ ] Viewer sees data but every create, edit and delete button is hidden or disabled, and the API returns 403 if called directly.
- [ ] The last owner cannot leave or be removed.

**3.5 Company profile and verification**

- [ ] Edit company name, country, address, tax number, contact: saved and shown again after reload.
- [ ] Sensitive fields (tax number, bank details) are not visible in the page source of other users and are encrypted in the database.
- [ ] Upload verification documents (PDF, JPG): accepted, listed, and viewable only by the company and staff.
- [ ] Wrong file type, oversize file, and a renamed `.exe` are refused with a clear message.
- [ ] Staff approves the company: the verified badge appears everywhere the company is shown, and an email is sent.
- [ ] Staff rejects with a reason: the user sees the reason and can upload again.

**3.6 Platform behaviour**

- [ ] Every API error uses the same envelope with `code`, `message`, `field_errors` and `request_id`, and the screen shows the request id for server errors.
- [ ] Asking for another company’s record by id returns 404, not 403 and not the data.
- [ ] A double click on any submit button creates one record only (idempotency).
- [ ] Audit log has an entry for sign in, role change, company edit, verification decision, and file download.
- [ ] Notification emails use the outbox: stop the email provider, do an action, start it again, and the email still goes out.
- [ ] Text with `<script>` entered in any field is shown as plain text and never runs.
- [ ] The 404 page, the 500 page and the offline state look correct and have a way back.

## 4. Module 2: marketplace and trust

Spec: Module 2 backend and frontend docs. Check against the Module 2 doc for any screen not named here.

**4.1 Seller listings**

- [ ] Seller creates a product with name, category, description, price tiers, minimum order quantity, unit, origin, lead time and photos: saved as draft.
- [ ] Publish moves it to live; unpublish hides it from search within a minute.
- [ ] Required fields missing: each shows a field error and nothing is saved.
- [ ] Up to the allowed number of photos upload; the first is the cover; reorder works; a 12 MB photo is refused.
- [ ] Price tiers cannot overlap or go negative; currency shows correctly (USD, EUR, PKR).
- [ ] Edit a live product: the change is visible on the public page after save.
- [ ] Delete or archive a product that has open quotes: the user is warned and old quotes keep their data.
- [ ] An unverified seller can create drafts but follows the rule for publishing (blocked or limited, as the doc says).
- [ ] A seller cannot edit another seller’s product (API returns 404).

**4.2 Browse, search and filter (buyer or visitor)**

- [ ] The marketplace home loads categories and featured items in under 3 seconds on a normal connection.
- [ ] Search for a product name returns matching items first; misspelling still finds the item (trigram).
- [ ] Filters work alone and together: category, country, price range, minimum order, verified only.
- [ ] Sort works: relevance, newest, price low to high.
- [ ] Pagination or infinite scroll never repeats or skips an item.
- [ ] Empty search shows a helpful empty state with a link to post an RFQ.
- [ ] The filter state is in the address, so refresh and share keep the same results.
- [ ] A product page shows photos, price tiers, supplier card, verified badge and a clear “Send inquiry” or “Request quote” action.
- [ ] A product that was unpublished shows a clean “no longer available” page, not an error.

**4.3 Supplier and buyer profiles**

- [ ] A public supplier page lists company details, country, year started, products, and trust badges.
- [ ] Contact details that must stay private (email, phone, tax number) are not shown to visitors.
- [ ] The verified badge shows only for verified companies and disappears when verification is removed.
- [ ] Trust score or badges match the rules in the doc (check one company at each level).
- [ ] Edit your own public profile: change is visible on the public page.

**4.4 Saved items and following**

- [ ] Save a product or supplier; it appears in the saved list; remove works.
- [ ] Saved list is private to the user and company as the doc says.
- [ ] A saved product that is later unpublished is shown as unavailable, not deleted silently.

**4.5 Reviews, reports and moderation (as built)**

- [ ] Only a buyer with a completed order can leave a review for that supplier.
- [ ] A review shows rating, text and date; the seller can reply once.
- [ ] Report a listing or a company: the report reaches staff and the reporter gets a confirmation.
- [ ] Staff can hide a listing; it disappears from search and the seller is told why.
- [ ] Abusive text in reviews or descriptions is shown as plain text and cannot inject links or HTML.

**4.6 Trust and fairness**

- [ ] Buyer and seller see the same facts about a company (no hidden fields leaking to the wrong side).
- [ ] Rate limits protect search and listing creation (try 100 fast requests: get 429 with a retry message).
- [ ] Product images are served from storage with safe types; a renamed script file cannot be uploaded as an image.

## 5. Module 3: RFQ, negotiation and samples

**5.1 Post an RFQ (buyer)**

- [ ] Buyer posts an RFQ with product, specification, quantity, unit, target price, destination, Incoterm, required date and attachments: saved and shown in “My RFQs”.
- [ ] Required fields missing, quantity zero or negative, and a past date each show a field error.
- [ ] Saving as draft keeps all fields and the buyer can continue later.
- [ ] A buyer who is not verified follows the posting rule in the doc (blocked or limited, with a clear message).
- [ ] A viewer cannot post; a sales user can; the API agrees with the screen.
- [ ] The RFQ shows a reference number and a status (draft, open, closed, expired).
- [ ] Edit an open RFQ before any quote: allowed. After quotes arrive: the rule in the doc applies (locked or versioned) and quoting sellers are told.
- [ ] Close and cancel an RFQ: it leaves search for sellers and open quotes are marked accordingly.
- [ ] RFQ prefilled from the landed cost calculator arrives with the same product and numbers.

**5.2 Sellers find and answer RFQs**

- [ ] Verified sellers see matching RFQs by category and country; unmatched ones do not appear.
- [ ] The buyer’s private details stay hidden until the rule in the doc allows them.
- [ ] Seller sends a quote: unit price, quantity, validity date, lead time, Incoterm, payment terms, notes and files.
- [ ] A quote with an expired validity date or a price of zero is refused.
- [ ] One seller cannot send two live quotes to the same RFQ (or the second replaces the first, as the doc says).
- [ ] Buyer sees all quotes side by side and can sort or compare them.
- [ ] Seller edits or withdraws a quote before it is accepted; the buyer is notified.
- [ ] RFQ expiry: after the end date the RFQ closes by itself (cron) and sellers can no longer quote.

**5.3 Negotiation thread**

- [ ] Buyer and seller exchange messages in one thread tied to the RFQ and quote; order and timestamps are right.
- [ ] Counter offers (price, quantity, date) show as structured cards, not just text.
- [ ] Accepting an offer locks the agreed terms and shows who accepted and when.
- [ ] Attachments in the thread follow the file rules (type, size, virus rule as built).
- [ ] Messages from users outside the two companies cannot be read or sent (try with Outsider).
- [ ] A new message creates an in-app notice and an email, with no message text leaking into the subject line.
- [ ] The thread shows read state or last seen as designed, and does not slow down with 200 messages.
- [ ] Contact details shared in free text are handled by the platform rule (warning, block, or allowed, as the doc says).

**5.4 Samples**

- [ ] Buyer requests a sample with quantity and delivery address; the seller sees it.
- [ ] Seller accepts, sets a sample fee or free, and marks it shipped with a tracking number.
- [ ] Buyer confirms receipt and can say if it passed or failed.
- [ ] A rejected sample request shows a reason.
- [ ] The sample status is visible in the thread and in both dashboards.

**5.5 From deal to order**

- [ ] “Accept quote” on the buyer side creates an order with the exact agreed numbers and terms (check each field).
- [ ] Accepting the same quote twice creates one order only.
- [ ] After acceptance the other quotes on the RFQ are marked not selected and those sellers are told.
- [ ] An expired quote cannot be accepted and shows why.

## 6. Module 4: orders, payments and disputes

Rule to check everywhere: Saudaro never holds money. Buyers pay sellers directly. The app records proof and status only. No text may say “funds released” or “held by Saudaro”.

**6.1 Order lifecycle**

- [ ] A new order shows reference, parties, items, quantity, unit price, currency, Incoterm, payment terms, delivery date, and the totals match the accepted quote to the cent.
- [ ] Status moves in the allowed order only (for example confirmed, in production, shipped, delivered, completed). Skipping a step through the API is refused.
- [ ] Only the right party can move each step (seller marks shipped, buyer confirms delivery).
- [ ] Both sides see the same status within a few seconds of a change.
- [ ] The order timeline lists every event with time and user.
- [ ] An order cannot be edited after confirmation except through the change request flow in the doc.
- [ ] Change request: one side proposes, the other accepts or declines, and totals update only on accept.
- [ ] Cancel before production works and records who and why; cancel after shipment follows the doc rule.
- [ ] Orders list filters by status, date and company; export works if built.

**6.2 Payments (recorded, not held)**

- [ ] Payment schedule (advance, balance, or as agreed) shows amounts and due dates that add up to the order total.
- [ ] Buyer records a payment with amount, date, method, reference and a proof file; the seller gets a notice.
- [ ] Seller confirms receipt or disputes the amount; status changes to paid, part paid or mismatch.
- [ ] Part payments add up correctly and the balance due is right to the cent in every currency used (test USD, EUR, PKR, JPY).
- [ ] Recording the same payment twice (double click) creates one record.
- [ ] A payment amount above the order total or below zero is refused.
- [ ] Bank details are only visible to the right counterpart, are encrypted at rest, and are masked in lists.
- [ ] Overdue payments show a warning and send a reminder email on the due date (cron).
- [ ] Search every payment page for words about “escrow”, “released” or “held” and confirm none appear.

**6.3 Shipping and delivery**

- [ ] Seller adds shipment details: carrier, tracking, container or bill of lading, ship date, ETA, port, and files.
- [ ] Buyer sees the same details and can download the documents they are allowed to see.
- [ ] ETA change shows the old and new date and notifies the buyer.
- [ ] Buyer confirms receipt; partial delivery is supported or refused as the doc says.
- [ ] Delivery confirmation starts the dispute window shown on screen (read the number from site config, not from the design).

**6.4 Disputes**

- [ ] Either party opens a dispute with a reason, description, amount and evidence files; order status shows “in dispute”.
- [ ] The other party is notified and can respond within the allowed days; the deadline is shown.
- [ ] Both sides add messages and evidence; a third company cannot see the case.
- [ ] Staff can view the full case, set a decision, and record the outcome; both sides get an email.
- [ ] Opening a dispute after the window ends is refused with the reason.
- [ ] Withdrawing a dispute returns the order to its previous status.
- [ ] Dispute outcome never says Saudaro moved money; it records what the parties agreed or staff decided.
- [ ] A dispute opened on a completed and paid order is handled as the doc says.

**6.5 Documents on the order**

- [ ] Order PDF or summary downloads, has the right numbers and the right company details, and opens on phone.
- [ ] Files on an order are private; a signed link stops working after it expires.
- [ ] Every download is written to the audit log.

## 7. Module 5: invoicing and seller growth

**7.1 Invoices**

- [ ] Seller creates a proforma invoice from an order: seller, buyer, items, quantity, unit price, taxes, shipping, total, currency, payment terms and bank details are filled from the order.
- [ ] Invoice numbers are unique, follow the format in the doc, and have no gaps after a failed save.
- [ ] Line totals, tax, discount and grand total are exact in every currency. Test a case with 3 decimals (for example 0.125 times 3) and check half-up rounding.
- [ ] JPY shows 0 decimals, USD and EUR 2 decimals, and the amounts add up when you check by hand.
- [ ] Convert proforma to commercial invoice: numbers stay equal and the status changes.
- [ ] A sent invoice is locked; changes need a credit note or a new version as the doc says.
- [ ] Credit note reduces the balance and shows the link to the original invoice.
- [ ] Invoice PDF opens, looks right on A4, shows the right logo, address and totals, and the file name is sensible.
- [ ] Send invoice by email: the buyer gets the email and a link or attachment; the sent date is recorded.
- [ ] Buyer can view and download only invoices of their own company; Outsider gets 404.
- [ ] Invoice status follows payments (unpaid, part paid, paid, overdue) when payments are recorded in Module 4.
- [ ] A viewer can see invoices but cannot create or send them.
- [ ] Money values in the page are text from the API; nothing is added up in the browser.

**7.2 Seller dashboard and growth tools**

- [ ] The dashboard shows RFQs received, quotes sent, quote win rate, orders, revenue by currency, and pending actions, and each number matches the underlying lists.
- [ ] Date range filter changes every widget and the figures stay consistent with each other.
- [ ] Product and profile visit counts increase when a visitor opens a page, once per visitor per day, with no cookie set (check the cookie list in the browser).
- [ ] Refreshing 20 times as the same visitor does not inflate the count; a second device counts as a new visitor as designed.
- [ ] Your own visits as a seller do not count (or are marked, as the doc says).
- [ ] Profile strength or growth tips show real missing items (photos, certificates, verification) and disappear when done.
- [ ] A seller with no data sees friendly empty states, not zeros that look like errors or blank charts.
- [ ] Revenue per currency is never added into one number without a clear conversion note.

**7.3 Team and reports**

- [ ] Export a report (CSV or PDF as built): numbers equal the screen, headers are readable, and special characters survive.
- [ ] Role limits: sales sees own data as the doc says, viewer sees read-only, outsider sees nothing.
- [ ] Reports of 1,000 or more rows load without the page freezing.

**7.4 Output safety**

- [ ] Text with HTML or script in product names, notes and company names shows as plain text in invoices, PDFs, emails and the dashboard.
- [ ] Long names and long numbers wrap or truncate cleanly in the PDF and on phone.

## 8. Module 6: tools, guides and help

**8.1 Landed cost calculator**

Golden case: 100 MT at USD 900, FOB, freight 3,800, insurance 0.3%, duty 5%, tax 5%, local 1,200.

- [ ] The golden case returns insurance 281, customs value 94,081, duty 4,704, tax 4,939, total 104,924.00 USD, per unit 1,049.24, markup 16.6%.
- [ ] Switch to CIF: freight and insurance are greyed with the included text, and the total changes correctly.
- [ ] Switch to DDP: duty, tax and local rows show as included and are 0.
- [ ] Switch to EXW, FCA, FAS, CFR, CPT, CIP, DAP and DPU: each follows the Incoterm rule table in the backend doc.
- [ ] Typing in a field recalculates once after a short pause (about 400 ms), with the old result dimmed while loading.
- [ ] Negative numbers, letters, empty values and huge values give field errors, not a crash.
- [ ] Typing a duty rate over the tariff value shows the “overridden” warning and “Reset to tariff” restores it.
- [ ] A missing tariff shows the “rates required” message under the duty and tax fields.
- [ ] Every duty and exchange rate shown has a date next to it.
- [ ] Calculator values are not stored in the address, localStorage or cookies (only the HS code may be in the address).
- [ ] “Save estimate” works for a signed in buyer, asks a name, and the estimate appears in the panel; open, rename and delete work.
- [ ] The limit of saved estimates shows the “limit reached” message when exceeded.
- [ ] “Post an RFQ with these numbers” opens the RFQ form with the numbers prefilled and the prefill link works only once or until it expires.
- [ ] A visitor who clicks save is asked to sign in and returns to the same calculation.

**8.2 HS code finder**

- [ ] Search “basmati rice” shows 1006.30 near the top with its description and duty.
- [ ] Search by code (1006, 100630) and by a misspelling (“basmti”) both find results.
- [ ] Group filter and country filter change the results and stay in the address.
- [ ] Detail view shows description, notes, parents, duty by country and the date checked.
- [ ] “Use in landed cost” opens the calculator with the code filled.
- [ ] A code that does not exist shows “HS code not found” with a way back.
- [ ] Query with 1 character or with only symbols shows the search message, not an error.
- [ ] The picker overlay inside the calculator selects a code and closes with keyboard (Escape) and focus returns.

**8.3 Guides and static pages**

- [ ] Incoterms guide: matrix shows S and B letters as well as colours, contents list jumps, `#term-FOB` deep link works.
- [ ] Shipping and customs, customs documents, how it works, trade assurance, and safety and disputes pages render with the server (view source shows text).
- [ ] Trade assurance and safety pages say Saudaro does not hold money, and show the dispute days from site config.
- [ ] Glossary: letter bar, search, and alias links (`?term=lc`) open the main entry.
- [ ] FAQ: accordion works with mouse and keyboard, deep links open the right topic.
- [ ] Feedback bar on guides sends Yes or No with an optional comment and shows thanks; sending twice from one browser is limited.
- [ ] Pages are in the sitemap and the sitemap lists help articles.

**8.4 Help centre and support**

- [ ] Help hub lists topics; topic page lists articles; article page renders blocks and external links open safely.
- [ ] Help search finds “proforma” and shows highlighted matches without HTML injection.
- [ ] An unknown article address shows the 404 page.
- [ ] Contact form: fill name, email, topic, message and 2 files: you get a reference like `SUP-2026-000001` and an email.
- [ ] The honeypot field stays empty for users; a bot filling it is silently dropped.
- [ ] More than 5 files, a file over 10 MB, or a wrong type is refused with a clear message.
- [ ] Repeating the form quickly returns “too many requests” with a wait time.
- [ ] The error page shows the request id and a link to `/contact?topic=bug&error=...` that fills the form.

**8.5 Currency, cookies and consent**

- [ ] Cookie notice appears for new visitors; “Only essential” sets only `sd_consent` and the session cookie.
- [ ] “Accept all” allows the `sd_pref` cookie; the display currency stays after reload. With “Only essential” it resets to default.
- [ ] Display currency shows “about” amounts with the FX date; the real money amounts in orders never change.
- [ ] If the FX source is down, the currency menu hides and nothing breaks.
- [ ] Scan the cookie list on every page: nothing except `sd_consent`, `sd_pref` and the session cookie.

## 9. Full deal journeys across modules

These journeys join the modules. Run each with real accounts from section 2, do not skip steps, and write what you see at each step. A journey passes only when every step passes.

**Journey A: RFQ to paid and delivered order (main path)**

- [ ] A1. Buyer owner signs up, verifies email, creates company A and gets verified by staff.
- [ ] A2. Buyer uses the HS finder and landed cost calculator, saves an estimate, and posts an RFQ from it.
- [ ] A3. Seller B is notified of the matching RFQ and sends a quote.
- [ ] A4. Buyer and seller negotiate in the thread, make a counter offer and accept it.
- [ ] A5. Buyer requests a sample, the seller ships it, the buyer confirms it passed.
- [ ] A6. Buyer accepts the quote and an order is created with the exact agreed numbers.
- [ ] A7. Seller sends the proforma invoice; the buyer gets the email and opens the PDF.
- [ ] A8. Buyer pays the seller outside the app and records the advance payment with proof; the seller confirms.
- [ ] A9. Seller marks the order in production, then shipped with tracking and documents.
- [ ] A10. Buyer confirms delivery; the balance is recorded and confirmed; the invoice shows paid.
- [ ] A11. The order completes, the buyer leaves a review, and both dashboards show the right numbers.
- [ ] A12. Every email in this journey arrived once, with correct text and working links.

**Journey B: product search to inquiry**

- [ ] B1. A visitor searches, filters, opens a product and a supplier page.
- [ ] B2. The visitor clicks to request a quote and is taken through sign up and back to the same product.
- [ ] B3. The new buyer sends the inquiry and the seller sees it with the product context.

**Journey C: dispute**

- [ ] C1. Order delivered, buyer opens a dispute with evidence inside the window.
- [ ] C2. Seller responds with evidence; both attach files; deadlines show.
- [ ] C3. Staff decides; both sides get the decision; the order status and invoice reflect it.
- [ ] C4. No screen or email claims Saudaro held or released money.

**Journey D: team and roles**

- [ ] D1. Owner invites sales and viewer users; each accepts and sees only what the role allows.
- [ ] D2. Sales posts an RFQ and negotiates; viewer can watch but not act; owner removes the sales user and access ends at once.
- [ ] D3. The removed user’s earlier messages and records stay in the history with their name.

**Journey E: cancel and expire paths**

- [ ] E1. An RFQ expires with open quotes: quotes close and everyone is told.
- [ ] E2. A quote expires before acceptance: accept is blocked with a clear message.
- [ ] E3. An order is cancelled before payment: invoice is voided or credited and totals show it.

**Journey F: help when stuck**

- [ ] F1. A user hits a server error, follows the link to contact with the request id filled, and sends the ticket.
- [ ] F2. Staff replies by email; the user receives it with the same reference number.

**Cross-module consistency**

- [ ] The same company name, badge, currency and amounts appear in the RFQ, quote, order, invoice, dashboard and emails.
- [ ] Dates and time zones are the same everywhere (stored in UTC, shown in the user’s setting, no off by one day).
- [ ] Notifications are not duplicated and not missing for any step above.
- [ ] Deleting or archiving a product, RFQ or user never breaks an old order or invoice page.

## 10. Security and data protection tests

Security is the top concern, so every line here is S1 if it fails. Test with the Outsider account and with a tool such as the browser network tab, curl or Postman.

**10.1 Access control**

- [ ] Change an id in the address or API call (order, invoice, RFQ, file, estimate, ticket) to one of Company C: always 404.
- [ ] Call every write endpoint as viewer, as signed out, and as the wrong company: always refused, never partly saved.
- [ ] Call the Supabase REST address directly with a user token: nothing is readable (the API is the only door, RLS is forced).
- [ ] A removed team member’s old token stops working within the token lifetime and the session is revoked.
- [ ] Staff pages and staff API are refused for every normal user.

**10.2 Authentication and session**

- [ ] Cookies are `httpOnly`, `Secure` and `SameSite`; no token is in localStorage, sessionStorage, the address or the page source.
- [ ] A tampered or expired JWT returns 401 and the user is sent to sign in without losing the form data where possible.
- [ ] Login and reset endpoints are rate limited and do not reveal whether an email exists.
- [ ] CSRF: a form post from another website to a state changing route is refused.

**10.3 Input and output**

- [ ] Paste `<script>alert(1)</script>`, `"><img src=x onerror=alert(1)>` and SQL like `' OR 1=1 --` in every text field: nothing runs and nothing breaks.
- [ ] Search the code and the browser for `{@html}` use: none on user text.
- [ ] Upload a renamed executable, a zip bomb, an SVG with script and a very large image: all refused or neutralised.
- [ ] File links are signed and expire; an old link or a link of another company fails.
- [ ] The CSV and PDF exports start no formulas (a cell beginning with `=` is neutralised).

**10.4 Data protection**

- [ ] In the database, tax numbers, bank details and other protected fields are encrypted (not readable text).
- [ ] Logs, error pages and emails contain no passwords, tokens, bank numbers or full message text.
- [ ] Staging and production use different keys; rotating `FIELD_ENC_KEYS` keeps old data readable.
- [ ] A user data export and a delete request work as the doc says, and delete leaves the legal records (invoices) with the right masking.
- [ ] Retention jobs remove old tickets, attachments and visit data on schedule.
- [ ] Backups are encrypted and a test restore on staging works.

**10.5 Abuse and limits**

- [ ] Rate limits answer 429 with a wait time on login, sign up, search, contact, feedback, upload and calculator.
- [ ] Idempotency: send the same create call twice with one key: one record.
- [ ] A 100 MB upload, a 10,000 character field and 1,000 fast clicks do not crash or slow the app for others.

**10.6 Headers and transport**

- [ ] Responses send HSTS, CSP, `X-Content-Type-Options`, `Referrer-Policy` and frame protection; the site cannot be put in an iframe.
- [ ] HTTP redirects to HTTPS; the TLS test (for example SSL Labs) gives A or better.
- [ ] CORS only allows the real frontend address.
- [ ] Dependency scan (npm and pip audit) shows no high or critical issue that is open.

## 11. Responsive, accessibility and performance

**11.1 Devices and browsers**

Breakpoints are 560, 820 and 1024 px. Check each of these main pages at 360, 560, 820, 1024 and 1440 px: home, search, product, RFQ form, thread, order, invoice, dashboard, calculator, help.

- [ ] No horizontal scroll, no overlapping text, no cut buttons at any width.
- [ ] Tables turn into cards or scroll cleanly on phone.
- [ ] Forms are usable with the phone keyboard open; number fields show the number keypad.
- [ ] Works in Chrome, Firefox, Safari (iPhone) and Chrome (Android); also check Edge once.
- [ ] Landscape on phone and tablet width look right.
- [ ] Long names, long words and 5,000 character text do not break the layout.
- [ ] Urdu or Arabic text shows correctly (right to left inside user text, no broken characters).

**11.2 Accessibility**

- [ ] Every page can be used with the keyboard only; the focus ring is always visible and the order is logical.
- [ ] Dialogs and overlays trap focus, close with Escape and return focus to the button that opened them.
- [ ] Every input has a label; errors are read out by a screen reader and linked to the field.
- [ ] Colour is never the only signal (status, matrix letters, errors).
- [ ] Text contrast passes AA; the page works at 200 percent zoom.
- [ ] Animations stop when the system asks for reduced motion.
- [ ] Automated axe run shows no serious or critical issue on any main page.

**11.3 Performance**

- [ ] Lighthouse on key public pages: performance 85 or more, accessibility 95 or more, SEO 95 or more (mobile).
- [ ] Largest content shows in under 2.5 seconds on a throttled 4G connection.
- [ ] Search, RFQ list and order list answer in under 500 ms on staging with 10,000 records (load test data first).
- [ ] 50 users at the same time on search and RFQ pages: no errors and response stays steady.
- [ ] Images are resized and lazy loaded; no image over 300 KB on a list page.
- [ ] The browser console has no errors or warnings on the main pages.
- [ ] The app works on a slow or dropped connection: a clear offline or retry message, and no double saves when the network returns.

## 12. Deployment, backup and monitoring readiness

**12.1 Deploy**

- [ ] Production has its own Railway services (frontend, API, cron), Supabase project, storage bucket and keys.
- [ ] All secrets are in environment settings, none in the repository (search the history too).
- [ ] Database migrations run from empty to current on a fresh database without errors, and a second run changes nothing.
- [ ] A deploy with no downtime: health check passes before traffic moves; a bad deploy can be rolled back in minutes.
- [ ] Domain, HTTPS, email sender (SPF, DKIM, DMARC) and the support address work; a test email lands in the inbox, not spam.
- [ ] Content sync ran on production and the reference data (incoterms, HS codes, tariffs, glossary, help) is present.
- [ ] Cron jobs ran at least once on production and left a success log.

**12.2 Backup and recovery**

- [ ] Automatic database backups are on and the last one is under 24 hours old.
- [ ] A restore of the latest backup into a new database was tested and a sample order, invoice and file were checked.
- [ ] Storage files are backed up or versioned, and a deleted file can be restored within the stated days.
- [ ] Written steps exist for “database lost”, “API down” and “key leaked”, with who does what.

**12.3 Monitoring**

- [ ] Errors from the API and the frontend reach one place (for example Sentry or logs) with the request id.
- [ ] Alerts exist for: site down, error rate high, outbox stuck, cron missed, disk or database size near the limit.
- [ ] Logs hold no secrets or personal data beyond what the doc allows.
- [ ] A test error shows up in the alert channel within 5 minutes.

**12.4 Legal and operations**

- [ ] Terms, privacy policy and cookie text match what the app really does (cookies, data kept, email use).
- [ ] Support has a named owner, a work schedule and the reply times shown on the site.
- [ ] Staff have written steps for verification, disputes, and ticket replies, and each staff account uses a strong password.

## 13. Missing things audit and final scorecard

**13.1 Scorecard (fill after testing)**

| Section | Tests | Passed | Failed | Missing |
| --- | --- | --- | --- | --- |
| 2 Setup | 12 |  |  |  |
| 3 Module 1 | 41 |  |  |  |
| 4 Module 2 | 34 |  |  |  |
| 5 Module 3 | 34 |  |  |  |
| 6 Module 4 | 34 |  |  |  |
| 7 Module 5 | 26 |  |  |  |
| 8 Module 6 | 42 |  |  |  |
| 9 Journeys | 31 |  |  |  |
| 10 Security | 27 |  |  |  |
| 11 Devices, access, speed | 21 |  |  |  |
| 12 Deploy and operations | 18 |  |  |  |
| Total | 320 |  |  |  |

**13.2 Things that are easy to forget (check each exists)**

For each line write Yes, No or Not needed. A No on a line marked must is a gap to build before launch.

| Area | What to look for | Need |
| --- | --- | --- |
| Staff back office | Screens for staff to verify companies, decide disputes, answer tickets, hide listings and read the audit log. The docs plan staff actions but no separate admin design exists | Must |
| Email templates | One template per event (verify, invite, reset, new quote, new message, order, payment, invoice, dispute, ticket) in plain text and HTML, with sender and unsubscribe rules | Must |
| In-app notifications | A bell or list with read state, and settings to choose which emails to receive | Must |
| Terms and privacy consent | Record of which version of terms each user accepted and when | Must |
| Account deletion and data export | A user can ask for both and staff can complete it | Must |
| Legal pages | Terms, privacy, cookie policy, and refund or dispute policy pages match the real behaviour | Must |
| Antivirus for uploads | Open question 5 of Module 6: scanning is decided or the risk is accepted in writing | Should |
| Tariff data owner | Open question 4 of Module 6: a person updates duty data and the check dates stay fresh | Should |
| FX source terms | Open question 2 of Module 6: the free rate source allows this use | Should |
| Dispute and verification days | Open question 1 of Module 6: Module 2, 4 and 6 show the same number of days | Must |
| Module 1 backend changes | The 5 changes agreed for the Module 1 backend doc are applied to the build | Must |
| Phone verification board | The `OvVerifyPhone` board is removed from the design and nothing in the app asks for a phone code | Should |
| Design conflicts | The 16 conflicts listed in the Module 6 backend doc are fixed in the screens (for example 281 not 283 in the calculator example) | Must |
| Old documents | The old Module 1 backend doc is deleted so nobody builds from it | Should |
| Search quality | Real product names, synonyms and Urdu or Hindi spellings return sensible results | Should |
| Languages | English only is a decision, or language switching exists | Decide |
| Time zones | Users can see and set their time zone; reminders go out at sensible hours | Should |
| Multi-currency display | Orders and invoices keep their own currency; display conversion is marked as an estimate | Must |
| Seed and demo data | A clean demo setup for showing the app, which can be reset | Should |
| Status page and support hours | Users can see if the service is down and when support answers | Should |
| Analytics without cookies | Visit counts and funnel numbers work without tracking cookies | Should |
| Mobile app | Not planned: the website works on phone. Confirm this is the decision | Decide |
| Money handling rules | Written statement, in Terms and in the app, that Saudaro does not hold funds | Must |
| Test automation | Unit, component, axe and end to end tests run in CI on every change | Must |

**13.3 Gap log (write each missing item)**

| No | Gap found | Where | Severity | Owner | Status |
| --- | --- | --- | --- | --- | --- |
| 1 |  |  |  |  |  |
| 2 |  |  |  |  |  |
| 3 |  |  |  |  |  |
| 4 |  |  |  |  |  |
| 5 |  |  |  |  |  |

**13.4 Go or no go**

- [ ] Section 9 journeys A to F all pass.
- [ ] Section 10 security tests all pass.
- [ ] No open S1 and 5 or fewer open S2.
- [ ] Every “Must” line in 13.2 is Yes.
- [ ] Backup restore tested and alerts tested.
- [ ] The person who owns the product has signed off the scorecard.
