# ADR-0003: AgentPay Guard Phase 4 — Security hardening

## Status

Accepted

## Date

2026-12-27

## Last Verified

2026-12-27

## Decision Makers

product owner, architecture (agentpay-guard package)

## Summary

Phase 4 review of the `agentpay-guard` proxy, x402 ledger, policy engine, and
approval flow found concrete issues and hardened them: unverifiable tokens no
longer observe upstream response content, the token and policy are re-checked
after a human approval wait, request/response bodies are size-capped,
x402 settlement responses must agree with the requirement on amount and asset,
EVM address merchants match case-insensitively, the x402 ledger key is private,
and the console approval timeout is cleared.

## Engine Compatibility

| Field | Value |
|-------|-------|
| **Engine** | Node.js >= 22.6 (developed on Node 26 type stripping) |
| **Domain** | Networking / Payments / Policy / Secrets hygiene |
| **Knowledge Risk** | LOW — reuses existing pure-TS crypto and test infrastructure |
| **References Consulted** | `design/agent-payments-rails.md`; ADR-0001; ADR-0002 |
| **Post-Cutoff APIs Used** | None new; Node `http`/`fetch` APIs available in the pinned runtime |

## ADR Dependencies

| Field | Value |
|-------|-------|
| **Depends On** | ADR-0001 (x402 rail), ADR-0002 (store + audit tooling) |
| **Enables** | Phase 5 pilot with verified tokens/receipts |
| **Blocks** | Any claim of legal validity or on-chain anchoring (still open) |
| **Ordering Note** | None |

## Context

The Phase 1–3 code was reviewed line by line against the design's security
requirements (fail closed, no custody, key handling, receipt integrity).
Several issues were real and are fixed in this change; others are documented as
known limitations rather than silently claimed as fixed.

## Decision

1. **Gate non-402 upstream relays on token verification.** A caller whose
   `x-spend-token` fails signature/schema verification gets a `403` and the
   upstream response is never relayed, so an unverifiable token cannot
   observe upstream content.
2. **Re-check token and policy after the human approval wait.** When the
   approval handler resolves, the proxy re-verifies the token and re-runs
   policy with the current clock and spend state. If the token expired or the
   policy now denies, the reservation is released and a denial receipt is
   logged. The reservation is then re-applied if policy still allows.
3. **Size-cap request and response bodies.** Request bodies and relayed
   response bodies are capped (default 8 MiB, configurable via
   `ProxyOptions.maxBodyBytes`). Oversized bodies get `413 { decision: denied,
   reason: body_too_large }`.
4. **Validate x402 settlement agreement.** When a `PAYMENT-RESPONSE`
   settlement includes `amount` or `asset`, they must match the payment
   requirement; otherwise settlement fails closed with `amount_mismatch` or
   `asset_mismatch`.
5. **Case-insensitive EVM address merchant matching.** Allow/deny list
   entries and terms merchants that are EVM addresses compare
   case-insensitively; non-address merchants remain case-sensitive.
6. **Private key hygiene.** `X402Ledger` stores its payer private key as a
   private field (no external mutation).
7. **Approval timeout hygiene.** `ConsoleApproval` clears its timeout timer
   once the question is answered.

## Alternatives Considered

### Alternative 1: Verify the token before the first upstream fetch

- **Description**: Reject unverifiable tokens before contacting the upstream
  at all.
- **Pros**: No upstream request from an unverifiable caller.
- **Cons**: The 402 challenge (terms) would then be unobtainable for the
  denial receipt, and policy cannot run before terms exist.
- **Rejection Reason**: The design requires denial receipts with terms for
  tampered tokens; the chosen fix (gate the non-402 relay) closes the actual
  content-leak without losing the receipt trail.

### Alternative 2: Drain oversized bodies instead of capping

- **Description**: Keep buffering but drain the remainder.
- **Pros**: Simpler.
- **Cons**: An unbounded body still enables memory exhaustion.
- **Rejection Reason**: Rejected; a hard cap is required for DoS resistance.

## Consequences

### Positive

- Forged/tampered tokens can no longer read free upstream content.
- Tokens that expire while a human is approving are denied with a denial
  receipt instead of spending budget on an expired token.
- Settlement responses claiming the wrong amount/asset fail closed.
- Merchant allowlists no longer bypass on address case differences.
- Request/response memory use is bounded.

### Negative

- The direct-ledger retry fetch still has no error handling: if the upstream
  drops the connection after the rail settled, the client receives a
  `502 proxy_error` while the receipt and spend stay committed (the payment
  did settle on the rail). Documented as a known limitation.
- Policy (merchant/scope/budget) is evaluated only against 402 terms; free
  (non-402) upstream responses are gated only on token signature validity.

### Neutral

- `ProxyOptions.maxBodyBytes` is a new optional knob; default behavior is the
  previous unbounded behavior minus the new cap.

## Risks

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|
| Caller streams an oversized body and the 413 is not delivered | Low | Low | Cap exists; client sees 413 once the socket delivers it |
| Policy state changes between approval and commit | Medium | Medium | Post-approval policy re-check with release/re-reserve |
| x402 facilitator lies about amount/asset | Low | Medium | Settlement agreement validation added |

## Performance Implications

| Metric | Before | After | Budget |
|--------|--------|-------|--------|
| Request body memory | unbounded | capped at `maxBodyBytes` (default 8 MiB) | configurable |
| Response body memory | unbounded (arrayBuffer) | capped at `maxBodyBytes` | configurable |
| Policy re-check cost | none | one extra verifyToken + evaluatePolicy per approval-required payment | negligible |

## Migration Plan

1. Run `node --test` in `packages/agentpay-guard` (72 tests).
2. Run the demos (`node demo/demo.ts`, `node demo/x402-demo.ts`,
   `node demo/3d-store-demo.ts`).
3. Threat model and self-audit checklist live in `docs/security/`.

**Rollback plan**: revert this change; all edits are additive guards plus two
behavior changes (non-402 relay gating and post-approval re-check) that are
covered by the new tests.

## Validation Criteria

- [x] Forged token does not receive a non-402 upstream response body.
- [x] Token expiry during the approval wait yields `token_expired` denial,
      released reservation, and a denial receipt.
- [x] Settlement with a wrong `amount`/`asset` fails closed.
- [x] EVM address merchant matching is case-insensitive; non-address
      merchants stay case-sensitive.
- [x] Request body over the cap returns 413 `body_too_large`; response body
      over the cap returns 413 `body_too_large`.
- [x] Full suite: 72 tests passing.

## GDD Requirements Addressed

None (Phase 4 scope in `design/agent-payments-rails.md`).

## Related

- `design/agent-payments-rails.md`
- `docs/security/agentpay-guard-threat-model.md`
- `docs/security/agentpay-guard-self-audit.md`
- `packages/agentpay-guard/src/proxy.ts`
- `packages/agentpay-guard/src/x402.ts`
- `packages/agentpay-guard/src/policy.ts`
- `packages/agentpay-guard/src/approval.ts`
