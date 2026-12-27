# Agent Payments Rails — Design & Plan (Control & Evidence Layer)

Status: Draft for decision
Date: 2026-12-27
Related: `design/cryptocoin-design-and-plan.md`

This document is a technical design, not financial or legal advice.

## 1. Problem

AI agents are starting to spend money: buying API calls, data, compute, digital
goods, and other agents' services. Today they do it with a human's card or a
pile of prepaid vendor credits. That model breaks down:

- No per-agent budget — a looping agent can drain a shared card.
- No allowlist or revocation — one leaked key grants everything.
- Fixed card fees make sub-cent machine-to-machine payments uneconomical.
- No audit trail — which agent bought what, on whose authority, for which task.
- No dispute or chargeback model for purchases a human never saw approve.

## 2. Opportunity and timing

The payment *plumbing* is being standardized right now; the *control and
evidence* layer above it is not.

| Standard | Owner / governance | What it covers | Status (late 2026) |
|----------|--------------------|----------------|--------------------|
| x402 | Open standard, x402 Foundation under the Linux Foundation (Coinbase + Cloudflare origin) | HTTP 402 flow: server advertises terms (`PAYMENT-REQUIRED`), client retries with signed payment (`PAYMENT-SIGNATURE`), response carries settlement (`PAYMENT-RESPONSE`). Stablecoin-first (USDC on Base, Solana, etc.) | v2 spec live; growing adoption (tens of thousands of active agents) |
| AP2 | Google-initiated, donated to the FIDO Alliance (Apr 2026) | Signed *mandates* proving what the user authorized the agent to buy; payment-agnostic (cards, bank, stablecoins) | v0.2; early B2B pilots |
| ACP | OpenAI + Stripe (Meta also named maintainer) | Merchant checkout, shared payment tokens, product discovery | Beta; ChatGPT Instant Checkout scaled back in Mar 2026, now mainly discovery |
| Card network agent tokens | Visa / Mastercard | Delegated card credentials scoped to merchant/amount | Rolling out in pilots |

**Implication:** do **not** compete with x402/AP2/ACP. Compete on the layer all
of them leave thin: a vendor-neutral way to *authorize, constrain, and prove*
agent spending across rails, with great developer experience and an
independently verifiable receipt.

## 3. Our position

Working name: **AgentPay Guard** (placeholder).

Positioning: "the seatbelt and receipt printer for agents that spend money."

- Rail-agnostic: works with x402/USDC, card tokens, AP2-style mandates, or an
  off-chain ledger.
- Non-custodial: never holds user funds or private keys for customer money.
- Evidence-first: every payment produces a signed receipt a human or accountant
  can verify offline.
- Small and embeddable: a library + local proxy, not a platform.

## 4. Product components (v1)

| Component | What it does |
|-----------|--------------|
| Scoped Spend Token | Signed permission (JWT/Ed25519) an agent holds: budget, allowlist, expiry, approval threshold, nonce |
| Policy Engine | Validates a proposed payment against the token and mutable spend state |
| Payment Proxy | Sits between agent and paid endpoint; inspects HTTP 402 terms; pays automatically only if policy allows, else escalates |
| Ledger Adapter | Pluggable settlement: mock ledger (dev) → off-chain credits → x402 on Base Sepolia USDC |
| Receipt Log | Append-only signed receipts (who, what, how much, which policy, tx/ledger ref, hash chain) |
| Verify CLI | Offline verification of tokens and receipts; detects replays and tampering |
| Approval Channel | Human-in-the-loop step when a purchase exceeds the token's auto-approve limit (CLI prompt or webhook first) |

## 5. Architecture

```
[Agent / script]
      |  (1) HTTP request with Spend Token
      v
[Payment Proxy] --(2)--> [Policy Engine] --(3)--> [Spend State store]
      |                        |
      |  allowed               | denied / over threshold
      v                        v
[Paid API / merchant]     [Approval Channel] (human approve/reject)
      | 402 Payment Required
      v
[Ledger Adapter] --(4)--> mock ledger | off-chain credits | x402 (USDC testnet)
      |
      v
[Receipt Log] --(5)--> signed receipt returned to agent + written append-only
```

## 6. Data formats (draft)

### Spend Token (signed, Ed25519)

| Field | Meaning |
|-------|---------|
| `iss` | issuer key id (operator / app / user) |
| `sub` | agent identifier |
| `aud` | payment proxy or merchant scope |
| `budget_max` | total cap in base units (e.g. USDC micro-units) |
| `per_tx_max` | max single payment |
| `allow` | allowed merchants/hosts or asset+payee list |
| `deny` | optional blocklist |
| `approval_over` | auto-approve below this, escalate above |
| `expires` | expiry timestamp |
| `nonce` | replay protection |
| `purpose` | free-text task reference for audit |

### Receipt (signed, hash-chained)

| Field | Meaning |
|-------|---------|
| `receipt_id`, `prev_hash` | append-only chain |
| `agent`, `token_id` | who spent, under which token |
| `merchant`, `resource` | what was bought |
| `amount`, `asset`, `chain` | price and settlement asset/network |
| `rail` | `mock` / `ledger` / `x402` / `card` |
| `settlement_ref` | tx hash or ledger entry id |
| `policy_decision` | allowed / approved_by_human / denied |
| `timestamp`, `signature` | issuer signature |

## 7. Core payment flow

1. Caller issues a Spend Token to an agent (budget, allowlist, expiry).
2. Agent calls a paid endpoint through the proxy, passing the token.
3. Proxy forwards request; endpoint replies `402` with terms.
4. Policy Engine checks token validity, remaining budget, allowlist, per-tx cap.
5. If over `approval_over`, payment pauses for human approval; otherwise the
   Ledger Adapter settles (mock → testnet later).
6. Proxy returns the resource and a signed receipt; spend state is updated.
7. Any later policy failure (cap hit, expired, replay, tampered token) is denied
   and logged.

## 8. Security and safety requirements

- Signing keys never in source or logs; test keys only on testnets.
- Token nonce + spend-state check to stop replay and double-spend.
- Fail closed: unknown asset/chain, missing price, or ambiguous terms = deny.
- Receipt hash chain makes tampering detectable offline.
- No custody: the adapter signs payments using the user's own wallet/key
  (v1 tests with a disposable testnet wallet).
- Clear separation between "agent holds a token" and "agent holds funds".
- Rate limits and circuit breaker (global daily cap) even inside a valid token.

## 9. Non-goals and boundaries

- Not a bank, payment processor, or money transmitter.
- No fiat on/off-ramp, no exchanging crypto for fiat, no custody of customer funds.
- No new token/coin issuance in v1 (see `cryptocoin-design-and-plan.md`; a later
  utility token can simply be one accepted asset in the Ledger Adapter).
- Not rebuilding x402/AP2/ACP — integrate with them.
- No promise of profit, redemption, or yield.

## 10. Relation to the cryptocoin plan

The token plan's Phase 3+ needs a concrete use. This design gives it one:
"pay-per-agent-action" where our token is accepted alongside USDC. Start with
the mock ledger and USDC testnet under an existing standard (x402) — the
utility token only becomes relevant once real usage exists.

## 11. Phased plan

### Phase 0 — Decisions (this doc)
- Confirm working name, v1 scope, approval channel (CLI vs webhook), rail for
  testnet (x402 on Base Sepolia USDC vs mock-only first).
- Output: this doc + decision list resolved.

### Phase 1 — Local prototype (no real money)
- TypeScript project: Spend Token sign/verify, policy engine, payment proxy,
  in-memory mock ledger, receipt hash chain, tests.
- Demo: scripted agent calls a fake paid endpoint; proxy allows one small
  payment under the cap, escalates an over-threshold payment to the approval
  handler, and denies an over-cap request.
- Output: code + passing tests + demo transcript. (Implemented in
  `packages/agentpay-guard/`: 23 passing tests, `npm run demo`.)

### Phase 2 — Testnet
- Swap mock ledger for x402-compatible client on Base Sepolia USDC; stand up a
  tiny paid test endpoint (or use an existing x402 testnet resource).
- Verify settlement via testnet explorer; record tx hashes.
- Output: testnet demo + screenshots/tx hashes. (Offline implementation complete
  in `packages/agentpay-guard/`: pure-TS keccak/secp256k1/EIP-712/EIP-3009,
  x402 v2 headers/parser, deferred `X402Ledger`, `MockFacilitator` /
  `HttpFacilitator` / `createX402ResourceHandler`, proxy x402 flow, 54 tests,
  `npm run demo:x402`, ADR-0001. Live Base Sepolia settlement against
  `https://x402.org/facilitator` still requires a funded disposable test wallet.)

### Phase 3 — Evidence tooling & integration
- `verify` CLI for tokens/receipts; export audit log.
- Integrate one of our own apps as a first paid service (e.g. `apps/3d-store`
  listing or a props/data endpoint) behind a flag.
- Output: working feature + integration notes. (Complete offline:
  `apps/3d-store/server.ts` serves public catalog/previews and x402-paid
  `/download/<slug>.zip` with `--open` free mode; `apg token verify` added;
  `apg audit export|summary` verify and aggregate logs; `src/audit.ts`
  `buildAuditBundle`; store demo, store integration tests, CLI tests, 66
  passing tests total, ADR-0002.)

### Phase 4 — Security and legal review
- Threat model, self-audit checklist, key-handling review.
- Confirm non-custodial posture and jurisdiction questions (no legal claims
  until reviewed).
- Output: security checklist, go/no-go gate.
  (Complete offline: threat model and self-audit in `docs/security/`,
  hardening decisions in ADR-0003; live testnet item still open.)

### Phase 5 — Pilot
- Invite a small number of developers/agents; measure receipts, failures, and
  denied payments. Only then consider mainnet or token acceptance.

## 12. Costs and risks

- **Build cost:** near zero — TypeScript + local tests; testnet gas is trivial.
- **Competitive risk:** big players may bundle basic spend caps; our defense is
  vendor-neutral, independently verifiable receipts and developer experience.
- **Regulatory risk:** stay non-custodial, don't touch fiat; get advice before
  any real-money or token-acceptance step.
- **Technical risk:** x402/AP2 specs still evolving — isolate the rail behind
  the Ledger Adapter so we can adapt without rewriting the core.
- **Scope risk:** keep v1 to policy + proxy + receipts; no dashboards, no
  marketplace, no token launch.

## 13. Success metrics (v1)

- A developer can protect a paid endpoint in under 10 minutes.
- Policy denials and approvals are 100% logged and verifiable offline.
- Zero custody of funds; zero secrets in repo.
- At least one real integration uses the proxy for a paid action.

## 14. Decisions (resolved 2026-12-27)

| # | Decision | Resolution |
|---|----------|------------|
| 1 | Working name / package | **AgentPay Guard**, package `agentpay-guard`, CLI `apg`, at `packages/agentpay-guard/` |
| 2 | Approval channel for v1 | Pluggable `ApprovalHandler`; v1 ships `ConsoleApproval` (y/N prompt, timeout = deny). Webhook adapter deferred |
| 3 | Testnet rail | **Mock ledger** for Phase 1; **x402 + USDC on Base Sepolia** for Phase 2, behind `LedgerAdapter` |
| 4 | Receipt format | **Ed25519-signed canonical JSON** with SHA-256 hash chain (JSONL append log + per-receipt summary). No on-chain anchoring in v1 |
| 5 | First internal paid service | **`apps/3d-store`** — agent buys `sample-cube.zip` through the proxy. Fallback: props-board odds endpoint |
| 6 | Testnet key storage | Gitignored `packages/agentpay-guard/.keys/` with `0600` perms, generated by `apg keygen`; no keys committed |

**Tooling:** zero-dependency TypeScript run natively by Node 26 (type
stripping), ESM, tests via `node --test`, no build step.

**Phase 1 status:** complete in `packages/agentpay-guard/` — Spend Token
sign/verify, pure policy engine, spend store with pending reservations,
mock ledger, hash-chained signed receipt log, HTTP payment proxy, console/test
approval handlers, `apg` CLI (`keygen`, `verify`), demo, and tests.

**Phase 2 status:** complete offline in `packages/agentpay-guard/` — pure-TS
keccak-256, secp256k1, EIP-712/EIP-3009 signing, x402 v2 header codec and
challenge parser, deferred `X402Ledger` on Base Sepolia USDC (EIP-155 chain id
84532, USDC `0x036CbD53842c5426634e7929541eC2318f3dCF7e`), `HttpFacilitator`
(`https://x402.org/facilitator`), `MockFacilitator` for offline tests/demos,
`createX402ResourceHandler` for paid endpoints, deferred proxy flow with
`settlement_pending` conservative commit, `apg wallet` / `apg x402` commands,
x402 demo, and 54 passing tests. Decision recorded in ADR-0001. Live Base
Sepolia settlement against the public facilitator still needs a funded
disposable wallet.

## 15. Immediate next steps

1. ~~Resolve the six decisions in section 14.~~ Done.
2. ~~Scaffold the TypeScript prototype (Phase 1) with tests.~~ Done.
3. ~~Write an ADR in `docs/architecture/` once the prototype shape is agreed.~~
   Done: ADR-0001.
4. ~~Phase 2: x402 `LedgerAdapter` for Base Sepolia USDC + a paid test endpoint.~~
   Done offline; live testnet settlement pending a funded wallet.
5. ~~Phase 3: integrate `apps/3d-store` (`sample-cube.zip`) behind the proxy as
   the first internal paid service; add audit export/verify tooling.~~ Done
   offline: store server, audit module, CLI commands, demo, tests, ADR-0002.
6. ~~Phase 4: threat model, self-audit checklist, key-handling review, and
   non-custodial/jurisdiction questions before any real-money use.~~ Done
   offline: `docs/security/` (threat model, self-audit) and ADR-0003.
7. ~~Live testnet check (still open): fund a disposable Base Sepolia wallet and
   record a tx hash via `https://x402.org/facilitator`.~~ Still open.
