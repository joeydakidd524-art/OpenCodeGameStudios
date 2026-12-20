# AMGPICKZ token economy - design options

This document works through the six questions in order for AMGPICKZ
specifically, and ends with a recommendation ladder: what to build now,
what needs what before going further.

## 1. Real use case & users - why would a token exist?

AMGPICKZ's economy today: cards are minted only from witnessed live moments,
pack tokens are earned by staying in live rooms, cards trade between
devices over the relay, and the Vault/Canon/editions give them identity.
That is already an economy. A token only adds value if it does one of:

- **Portable ownership**: a card survives a reinstalled app, a lost phone or
  a move between devices (today everything is local storage - a lost device
  loses the collection). This is the strongest real argument.
- **Provable scarcity**: editions and serials are currently trusted to the
  client. An on-chain record makes "1 of 1" verifiable by anyone.
- **Cross-app trading**: cards tradable with other collectors outside AMGPICKZ.
- **Incentives**: rewarding early users without paying cash.

Anything else ("price goes up", speculation) is not a use case, and building
for it is how apps get a reputation as a scam.

## 2. Tokenomics - supply, distribution, vesting

Three very different designs, in increasing risk:

**A. Earned-only credits (no token sale)** - the current pack-token idea
extended: watch, call correctly, trade. No cash in, no cash out,
non-transferable. No supply cap needed; sinks are packs, cosmetics, room
perks. Zero investor pressure, zero securities question.

**B. In-app transferable currency** - credits tradable player-to-player for
cards. Adds a market (and with it, gray-market cash trading, which you cannot
prevent - Discord has done this with Roblox items for years). Requires an
inventory ledger on the relay (we have Postgres ready).

**C. Public ERC-20 on Base** (if a real token is ever justified):
- Supply: fixed 100M, never minted again.
- 40% earned by users over 4 years (witnessing, calls, seasons)
- 20% treasury (multisig, published address)
- 15% team (4-year vest, 1-year cliff)
- 15% liquidity (locked 24 months)
- 10% community/creator grants
- No presale to the public. No promises of returns.

Transparency rule: publish every address, vesting contract and unlock date
before anything is minted.

## 3. Tech

- **Now**: the app is local-first. The relay already runs Postgres when
  configured - an inventory ledger (`card_owner`, `credit_ledger`) gives
  device-independent ownership without any chain. Ship this first.
- **Witnessed-card NFTs** (Base, ERC-721): the pivot moment is a card of a
  real event - a great NFT use case. Mint on claim, store the game id, player,
  stat and witnesses in the metadata. Keep the app usable offline: the chain
  is the registry, not the runtime.
- **ERC-20 (Base)**: OpenZeppelin template, then an independent audit before
  any value is attached. A basic contract is a day's work; security is not.

## 4. Liquidity & listings

Only relevant to design C. Providing liquidity costs capital and carries
impermanent-loss and volatility risk; nobody in this project should be
expected to fund it. A token with no liquidity is unusable; a token with
liquidity is a serious financial commitment. Design A and B need none.

## 5. Legal & compliance

- Transferable tokens sold or promised value can be securities (Howey test in
  the US), money transmission, or regulated assets, and this differs by
  country. Earn-only, non-transferable credits are the lowest-risk design by
  far.
- Get qualified legal advice before selling anything to the public. Nothing in
  this document is legal advice.
- AMGPICKZ's audience includes minors in sports spaces - a cash-out token plus
  kids is a serious problem. Age-gating and no cash-out would be mandatory.

## 6. Trust

People assume a token is a scam unless proven otherwise. Minimum bar: real
identity behind it, public docs, audited contracts, locked liquidity,
published vesting, no presale hype. AMGPICKZ has a stronger trust asset than
most: the witness model - cards are proof you were there, not a lottery.

---

## Recommendation ladder for AMGPICKZ

1. **Stage 0 (build now)**: inventory ledger on the relay + earned-only
   witness credits. Cards survive devices, credits have sinks, nothing is
   sold. This is where 90% of the user value lives.
2. **Stage 1**: player-to-player trading of cards through the relay ledger
   (already exists as device-to-device trades; move the record server-side).
3. **Stage 2**: optional on-chain witnessed-card NFTs (Base) for people who
   want provable ownership - no token sale.
4. **Stage 3**: a public token only if demand is real and counsel clears it.

Avoid starting at stage 3: it inverts the trust and legal order and puts the
whole app at risk for a feature nobody asked AMGPICKZ for yet.
