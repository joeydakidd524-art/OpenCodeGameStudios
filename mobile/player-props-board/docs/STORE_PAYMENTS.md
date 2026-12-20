# Premium shop payments (pay-first gate)

Premium Chat Shop items unlock **only** after a completed hosted checkout:

1. `STORE_CHECKOUT_URLS[`<itemId>`]` in `www/index.html` holds the item's
   Stripe Payment Link (hosted checkout: cards, debit, Google Pay / Apple Pay
   and Cash App Pay where enabled in Stripe). Empty = locked with a
   "being finalized" notice; nothing unlocks.
2. Tapping **Secure checkout** stores a pending purchase
   (`pb_store_pending`) and opens the checkout in AMGPICKZ's in-app browser
   (native `openBook` bridge, `bookId = "store:<id>"`).
3. Configure the Stripe Payment Link's confirmation page to redirect to any
   HTTPS URL whose path contains `/pay/success` and which carries the session
   id, e.g. `https://example.com/pay/success?session_id={CHECKOUT_SESSION_ID}`.
4. The in-app browser detects that redirect (`ArticleActivity` store-success
   detection), the app consumes it on return (`takeStoreResult()` +
   `checkStoreReturn()`), and only then is the item granted
   (`pb_premium_v2`; consumables venom and heisman/Fire Ice Block increment stock).

Ownership is device-local in this build. Before charging real money at scale,
add server-side verification (Stripe webhook → signed receipt checked by the
app) — the client-side redirect check is a UX gate, not proof of payment
against a determined attacker. If distributing through Google Play, digital
goods must use Play Billing instead of external payment links.

Demo unlocks from builds before the pay gate (`pb_premium_v1`) are ignored.
