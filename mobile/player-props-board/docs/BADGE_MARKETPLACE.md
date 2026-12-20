# Badge Marketplace — how it works and its limits

Profile → **🏷️ Badge Marketplace** lets users resell badges they own to other
AMGPICKZ users at a fixed price of their choosing, receive offers, and buy
badges from others.

## Flow

1. **List:** an owner picks a badge they own, enters a fixed USD price
   ($0.50–$1,000.00) and how buyers pay them directly (e.g. a $CashApp
   handle or Venmo). Listings expire after 30 days.
2. **Browse / offer:** other users see listings from all devices and can
   **Buy** at the list price or **Make offer** at their own amount. Offers
   expire after 7 days.
3. **Accept & transfer:** the seller accepts (two-tap confirmation) only
   once they've received payment at the agreed price. Accepting publishes
   the accept + transfer; the badge is removed from the seller's device and
   granted to the buyer (including after the PSA 10 shop listing is deleted
   on Apr 1, 2027 — resale by owners continues).

**PSA 10 editions:** the PSA 10 Gem Slab First Edition is a numbered limited
edition of 10. Primary purchases are numbered 1–10 in purchase order via a
synced claim ledger (`congo-psa10-editions-v1`); the shop sells out when all
10 are claimed. Resale transfers preserve the edition number (a listing and
transfer carry the seller's edition, and mismatched edition transfers are
rejected), and buyers see a reveal animation with their number. As with all
device-local state here, the ledger is best-effort across devices — a
server registry would be needed for authoritative scarcity.

## Transport & validation

Messages travel on the public, unauthenticated relay topic
`congo-badge-market-v1` (ntfy, same pattern as chat):

`badge_list` → `badge_offer` → `badge_offer_resp` (accept/decline) →
`badge_transfer`, each carrying device ids and timestamps. The receiving
device only grants a transferred badge when the full chain verifies:
listing exists from that seller, offer exists from that buyer for that
listing, seller accepted, transfer names the same buyer/seller/badge.
Forged transfers without the accepted-offer chain are ignored. Prices are
bounded ($0.50–$1,000.00), names/payment handles pass the same profanity
filter as chat, and expired listings/offers are pruned.

## Withdrawals (Earnings & Withdrawals in Profile)

When a seller's badge transfers, the agreed sale amount is recorded
automatically as a pending earning (badge/edition, buyer, date). The seller
saves payout methods and can **Cash out** any pending earning — or all of
them at once (two-tap confirm) — at any time, with no minimums, holds or
AMGPICKZ fees. Cash-out stamps the method, handle and date and moves the
amount to the lifetime cashed-out total.

Universal destinations (saved in Profile, any of them selectable per
cash-out): **AMGPICKZ balance** (instant, spendable in-app, no external
account needed — cashed-out earnings credit the balance directly),
**Cash App**, **Venmo**, **PayPal**, **Zelle**, **Bank / Wise**, or a
custom handle. External methods record payouts the buyer sends the seller
directly; AMGPICKZ-balance cash-out is the one rail that settles inside the
app today. A future server escrow (Stripe Connect bank/debit payouts with
KYC) is documented under "Honest limits" below.

Important: marketplace payments settle **directly buyer → seller** (see
below), so “cash out” here records/settles the payout the seller has
received off-app; AMGPICKZ is not holding the funds. Moving money *through*
AMGPICKZ (buyer pays AMGPICKZ → seller withdraws to bank) requires a server
ledger plus Stripe Connect payouts with seller KYC/onboarding, fraud and
chargeback holds, and tax reporting — deliberately not faked client-side.
See `docs/BALANCE.md` for the same constraint on balance loads.

## Honest limits (no server = no escrow)

- **AMGPICKZ does not hold money, escrow payments, or guarantee trades.**
  Payment happens directly between buyer and seller using the seller's
  payment handle (Cash App, Venmo, a Stripe Payment Link, …) at whatever
  fixed price they agreed. The only order that protects a seller is:
  receive payment first, then tap Accept & transfer.
- The relay is public and unauthenticated, so message *identities* are
  device-generated, not verified accounts. A determined attacker who knows
  a seller's/buyer's device id (visible in their messages) could forge
  messages; the chain checks make casual forgery fail, but this is not a
  trustless system.
- The free relay retains messages for roughly 12 hours. Offers/listing
  updates reach a user when they're next in the app within that window
  (the app also polls). Long-offline users may miss offers.
- Badge ownership remains device-local (`pb_premium_v2`), consistent with
  the rest of AMGPICKZ. A real-money marketplace at scale needs a server:
  verified accounts, authoritative ownership registry, payment escrow
  (e.g. Stripe Connect), and dispute handling — plus Google Play Billing
  rules for digital goods on Play distribution. See `docs/BALANCE.md`.
