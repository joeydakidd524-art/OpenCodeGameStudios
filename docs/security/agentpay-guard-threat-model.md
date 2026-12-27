# AgentPay Guard — Phase 4 Threat Model

Status: Draft for decision
Date: 2026-12-27
Related: `design/agent-payments-rails.md` (Section 8 Security and safety
requirements), ADR-0001, ADR-0002, ADR-0003

This document records the Phase 4 security review of the
`agentpay-guard` package: the threat model, the concrete findings, their
status, and the residual (known) limitations. It is an engineering review,
not a legal or financial assessment.

## 1. Scope

In scope: the AgentPay Guard package (`packages/agentpay-guard/src`),
the `apps/3d-store` x402 server, and the payment proxy behavior around
Spend Tokens, policy, receipts, and x402 rails (mock and Base Sepolia).

Out of scope: the storefront's hosted-checkout flow (Payhip-style), the
root OpenCode Game Studios repository tooling, and anything not reachable
through the proxy or the x402 endpoints.

## 2. Assets

- Spend Tokens (Ed25519-signed claims: budget, allowlist, denylist, expiry,
  scope).
- Receipt log (SHA-256 hash chain, Ed25519 signatures) — evidence of what an
  agent paid, by whom, and under which policy decision.
- Budget/spend state (per token nonce: spent + pending reservations).
- Upstream responses (free content of the paid service, paid downloads).
- Payer wallet keys (x402 EIP-3009 signers; disposable testnet keys only).

## 3. Actors

- Caller (agent or human) with an `x-spend-token`.
- Issuer (proxy operator) holding the Ed25519 public key; private key used to
  sign tokens and receipts.
- Upstream paid service (e.g. `apps/3d-store` server).
- x402 facilitator (e.g. `https://x402.org/facilitator`) or
  `MockFacilitator`.
- Human approval handler (operator) for amounts above `approve_over`.

## 4. Trust boundaries

1. Caller → proxy: caller presents an `x-spend-token`; proxy verifies the
   signature and schema, then enforces policy (scope, expiry, merchant
   allow/deny, per-tx cap, budget with pending reservations).
2. Proxy → upstream: proxy forwards the caller request (minus
   payment/receipt headers) after token verification. For 402 challenges,
   the proxy retries with `PAYMENT-SIGNATURE` (direct rail) or
   `PAYMENT-SIGNATURE` (x402 deferred).
3. Upstream → proxy → caller: response headers are relayed minus hop-by-hop
   and payment/receipt headers, which the proxy replaces with its own
   evidence (`PAYMENT-RESPONSE`, `X-AGENTPAY-RECEIPT`).
4. Payer wallet ↔ facilitator: the payer key signs an EIP-3009
   `transferWithAuthorization`; the facilitator verifies, the resource
   executes, and settlement is recorded from the resource's
   `PAYMENT-RESPONSE`.

## 5. Findings and status

| ID | Threat | Severity | Status | Evidence / fix |
|----|---------|----------|--------|----------------|
| T1 | A caller with a forged/invalid token has the upstream response relayed (content leak for non-402 upstreams) | High | Fixed | `packages/agentpay-guard/src/proxy.ts`: non-402 responses are relayed only after `verifyToken` succeeds; forged token gets `403` without the body. Test: "does not relay a non-402 upstream response to a caller with a forged token". |
| T2 | The token expires while the proxy waits for human approval; the payment then commits against an expired token | High | Fixed | After the approval resolves, the proxy re-verifies the token and re-runs `evaluatePolicy` with the current clock and spend state; on denial the reservation is released and a denial receipt is logged. Test: "re-checks policy after the approval wait; denies when the token expired during the wait". |
| T3 | A `PAYMENT-RESPONSE` settlement claims an amount/asset that disagrees with the payment requirement | Medium | Fixed | `X402Ledger` settle validates `settlement.amount` (when present) against the requirement amount and `settlement.asset` (when present) via `sameAddress`; mismatch fails closed with `amount_mismatch` / `asset_mismatch`. Tests in `test/x402.test.ts`. |
| T4 | Merchant allow/deny bypass via address case (checksummed allowlist entry vs lowercase term merchant) | Medium | Fixed | `evaluatePolicy` compares EVM addresses case-insensitively via `sameMerchant`; non-address merchants remain case-sensitive. Tests in `test/policy.test.ts`. |
| T5 | Unbounded request/response body buffering enables memory exhaustion (DoS) | Medium | Fixed | `readBody` and response relaying are capped (default 8 MiB, `ProxyOptions.maxBodyBytes`); oversized bodies get `413 { decision: denied, reason: body_too_large }`. Tests: "rejects request bodies over maxBodyBytes with 413", "rejects upstream response bodies over maxBodyBytes with 413". |
| T6 | `X402Ledger` exposes the payer private key as a public property | Low | Fixed | The key is now a private class field; no external code reads or mutates it. |
| T7 | `ConsoleApproval` timeout fires after the question was answered (stale timer) | Low | Fixed | The timer is stored and cleared once the answer wins the race. |
| T8 | Direct-ledger retry fetch fails after settlement (client gets 502, but receipt and spend stay committed) | Low | Known limitation (documented) | The payment did settle on the rail; the client-side retry fetch has no error handling. See section 7. |
| T9 | Policy is not enforced for free (non-402) upstream responses; a token with wrong scope/budget still reaches upstream content | Medium | Known limitation (documented) | Policy needs 402 terms (merchant, amount) to evaluate; non-402 responses are gated only on token signature validity. See section 7. |

## 6. Existing mitigations (unchanged)

- Missing token: `401 missing_token`, no upstream contact.
- Forged token on the 402 flow: `403 bad_signature` plus a denial receipt
  (terms are known from the challenge).
- Nonce/spend-state reservation prevents replay and double-spend
  (`SpendStore.tryReserve`/`commit`/`release`).
- Receipt chain: any tampering breaks hash chain or signature; verify with
  `apg verify` / `verifyReceiptLog`.
- x402 authorization nonce/validity/balance checks in `MockFacilitator`
  and the `HttpFacilitator` validation path.
- Fail closed on unknown asset/chain, unsupported scheme, network mismatch,
  missing settlement response, settlement without tx hash, wrong payer,
  wrong amount/asset.

## 7. Known limitations (documented, not claimed fixed)

- **T8 (direct-ledger retry fetch)**: for the direct (mock) ledger, the
  payment is settled before the retried upstream request. If that retry
  fetch throws, the outer handler answers `502 proxy_error` while the
  receipt and spend remain committed. The rail (mock) has already debited
  the funder, so there is no clean rollback path without adding refund
  semantics to the ledger adapter.
- **T9 (policy on free responses)**: the proxy cannot evaluate merchant
  allowlists, budgets, or approval thresholds for upstream responses that
  carry no 402 terms. Such responses are relayed to callers whose token
  signature verifies, even if the token's policy would deny a paid version
  of the same resource.
- **Oversized request bodies**: the proxy answers `413 body_too_large`
  without draining an oversized request body; a client streaming an
  unbounded body can hold the socket open.
- **Live Base Sepolia settlement** still requires a funded disposable test
  wallet; it is recorded separately.

## 8. Key handling review

- Keys are generated with `apg keygen` into `packages/agentpay-guard/.keys/`
  (gitignored, mode `0600`).
- Test keys are throwaway; no key is committed.
- Private keys are never written to logs or receipt/audit output.
- `X402Ledger` holds the payer key in a private field only.

## 9. Non-custodial posture

AgentPay Guard does not custody funds: the proxy does not hold wallet keys
for agents; x402 authorizations are signed by the caller's own wallet key
and submitted by the facilitator; the mock ledger only debits a test funder
in tests/demos. No fiat on/off-ramp, no exchanging crypto for fiat, no
custody of customer funds.

## 10. Legal and jurisdiction

This review makes no legal claims. Open questions for the maintainers:
which jurisdiction governs the project, whether Base Sepolia USDC (testnet)
and disposable wallets create any legal exposure, and what "go/no-go"
criteria mean for live settlement.
