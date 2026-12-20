# Account Balance (wallet) — how it works and how to go live

AMGPICKZ users can load USD onto an **Account Balance** in Profile and spend it
on Premium Chat Shop items. Balance is **for AMGPICKZ digital items only**: it
cannot be used for betting, transferred between users, or cashed out.

## How it works in the app

1. **Profile → Account Balance** shows the current balance (starts at
   `$0.00` — there is no free/promo credit) and load packs:
   `$5.00` (`bal500`), `$10.00` (`bal1000`), `$25.00` (`bal2500`),
   `$50.00` (`bal5000`).
2. Tapping a pack opens that pack's **Stripe Payment Link** (hosted checkout:
   cards, Google Pay/Apple Pay where enabled) inside AMGPICKZ's in-app browser.
   AMGPICKZ never sees or stores card details.
3. The Payment Link's confirmation page must redirect to an HTTPS URL whose
   path contains `/pay/success` with the session id, e.g.
   `https://example.com/pay/success?session_id={CHECKOUT_SESSION_ID}`
   (same setup as `docs/STORE_PAYMENTS.md`).
4. The in-app browser detects that redirect, the app consumes it on return
   (`takeStoreResult()` → `checkStoreReturn()`), and the pack amount is
   credited to the balance with a ledger entry.
5. In the shop buy sheet, **“Pay with balance”** debits the exact item price
   (integer cents) and grants the item immediately. Insufficient balance
   shows how much is available and where to load more.
6. A recent-activity ledger (loads/spends with dates) is shown under the
   balance. **Erase my local data** also wipes the balance and ledger.

## Go-live (owner steps)

1. In Stripe, create one Payment Link per pack above for the exact USD
   amount, with the `/pay/success?session_id={CHECKOUT_SESSION_ID}`
   confirmation redirect from step 3.
2. Paste the four URLs into `BALANCE_CHECKOUT_URLS` in
   `www/index.html` (keys `bal500`, `bal1000`, `bal2500`, `bal5000`),
   re-sign `updates.json` (`node mobile/player-props-board/sign-update.mjs`),
   and rebuild.
3. Until the links are pasted, pack buttons show a “being finalized” notice
   and no balance can be loaded — by design, nothing is charged.

## Tip Jar (Profile → ☕ Tip Jar)

One-time voluntary tips to the developer ($1/$3/$5/$10 packs, ids
`tip100`/`tip300`/`tip500`/`tip1000`). Tips use the same hosted-checkout +
`/pay/success` flow with `bookId = "store:<tipId>"` and pending id
`<tipId>` in `pb_store_pending`. On success the app records a device-local
thank-you total (`pb_tips_v1`: total cents + count). Tips **do not** credit
Account Balance and **do not** unlock shop items. Go-live: create one Stripe
Payment Link per tip amount (same confirmation redirect as above) and paste
URLs into `TIP_CHECKOUT_URLS`. On Google Play, tips must use Play Billing
(digital content) — see below.

## Security & platform notes (read before real-money launch)

- **Device-local ledger:** in the sideload build the balance lives in
  `localStorage` (`pb_balance_v1`) on the user's device. That is a UX wallet,
  not proof against a determined attacker editing local storage. Before
  charging real money at scale, move to server-side verification: Stripe
  webhook → server ledger → app reads signed balance. The client-side
  redirect check is a gate, not proof of payment.
- **Google Play:** digital goods bought with a loaded balance are digital
  content — on Play distribution they must use **Google Play Billing**
  (or an approved alternative-payment program where eligible), not external
  Stripe links. Keep the Stripe packs for sideload/web builds.
- **Refunds/chargebacks:** handle in Stripe; a refunded load should debit
  the same amount from the server ledger when you move to the server model.
- **No gambling function:** balance cannot place bets, enter paid contests,
  or be withdrawn — keep the UI copy saying so (already in the app).
