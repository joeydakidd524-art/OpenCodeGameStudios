# ADR-0001: AgentPay Guard x402 testnet rail as a deferred, zero-dependency adapter

## Status

Accepted

## Date

2026-12-27

## Last Verified

2026-12-27

## Decision Makers

product owner, architecture (agentpay-guard package)

## Summary

AgentPay Guard needed a real testnet payment rail without adding payment SDK
dependencies or taking custody of funds. We chose to implement the x402 v2
`exact` EIP-3009 flow (USDC on Base Sepolia) as a pure-TypeScript deferred
`LedgerAdapter` inside `packages/agentpay-guard`, signing client-side and
delegating verification/settlement to a facilitator.

## Engine Compatibility

| Field | Value |
|-------|-------|
| **Engine** | Node.js >= 22.6 (developed on Node 26 type stripping) |
| **Domain** | Networking / Payments / Scripting |
| **Knowledge Risk** | MEDIUM — x402 v2 and EIP-3009 specs are evolving; reviewed against public x402 specs on 2026-12-27 |
| **References Consulted** | `design/agent-payments-rails.md`; x402 v2 spec (`spec.md`, `exact.md`, `http.md`) fetched 2026-12-27; `https://x402.org/facilitator/supported` |
| **Post-Cutoff APIs Used** | x402 v2 headers (`PAYMENT-REQUIRED`, `PAYMENT-SIGNATURE`, `PAYMENT-RESPONSE`), `settlement_pending` error semantics |
| **Verification Required** | Live Base Sepolia payment through `https://x402.org/facilitator` once a funded test wallet and paid endpoint exist |

## ADR Dependencies

| Field | Value |
|-------|-------|
| **Depends On** | None |
| **Enables** | Phase 3 integration of `apps/3d-store` as a paid resource; Phase 4 security review |
| **Blocks** | Any story that needs real testnet settlement through AgentPay Guard |
| **Ordering Note** | None |

## Context

### Problem Statement

Phase 1 proved scoped spend tokens, policy enforcement, and signed receipts
against a mock ledger. To validate that the control layer works with a real
payment rail, we need one testnet rail where funds move without us becoming a
custodian or depending on a heavyweight SDK.

### Current State

`packages/agentpay-guard` implements a rail-agnostic `LedgerAdapter` where the
proxy calls `pay(terms)` synchronously and then retries the upstream request.
x402 `exact` cannot work that way: the payer signs an EIP-3009 authorization,
the resource server verifies and executes the request, then settles on-chain.
The settlement proof only exists in the final response.

### Constraints

- Zero runtime dependencies; native TypeScript on Node >= 22.6, no build step.
- Non-custodial: AgentPay Guard never holds funds or private keys of others.
- Must not weaken Phase 1 policy/receipt guarantees or break existing tests.
- Testnet only for this phase; no mainnet or real-money claims yet.

### Requirements

- Sign EIP-3009 `transferWithAuthorization` payloads for EVM `exact`
  requirements with only Node's `node:crypto` primitives.
- Verify and settle via an injectable facilitator (`MockFacilitator` offline,
  `HttpFacilitator` for remote x402 facilitators).
- Preserve fail-closed semantics: no resource delivery without settlement
  proof; conservative budget commit on `settlement_pending`.
- Surface a verifiable AgentPay receipt alongside the protocol
  `PAYMENT-RESPONSE`.

## Decision

Implement the x402 v2 `exact` testnet rail (Base Sepolia USDC) as a
**deferred `LedgerAdapter`** using pure-TypeScript crypto:

1. **Crypto (`keccak.ts`, `secp256k1.ts`, `eip712.ts`)**: keccak-256, secp256k1
   public-key derivation, RFC 6979 low-s signing and recovery, EIP-712 typed
   data hashing/signing. No `viem` or `@x402/evm` dependency.
2. **Protocol (`x402.ts`)**: x402 v2 header codecs, `PaymentRequired` parser
   into rail-agnostic `PaymentTerms` (`payTo` becomes `merchant`), and
   `X402Ledger` which prepares a signed payload and validates the settlement
   response. `settlement_pending` with a non-empty tx hash returns
   `Settlement { pending: true }`; anything else without a valid settlement
   throws.
3. **Deferred proxy contract (`ledger.ts`, `proxy.ts`)**: `prepare(terms)` returns
   request headers plus `settle(response)`; the proxy sends the payment, calls
   `settle`, releases the reservation on failure (502), or commits and records
   the receipt on success. The protocol `PAYMENT-RESPONSE` is relayed and the
   AgentPay summary is exposed in `X-AGENTPAY-RECEIPT`.
4. **Facilitators (`x402-facilitator.ts`)**: `HttpFacilitator` for remote
   `/verify`, `/settle`, `/supported`; `MockFacilitator` for offline tests and
   demos with signature, window, nonce, balance, and failure simulation; and
   `createX402ResourceHandler` for protecting a paid endpoint.
5. **Operator tooling (`cli.ts`)**: `apg wallet new|address` and
   `apg x402 supported|pay` (requires `--max-amount`, supports `--dry-run`).

### Architecture

```
Agent --(x-spend-token)--> AgentPay proxy --(first request)--> x402 resource server
                              |                                     |
                              |<-- 402 + PAYMENT-REQUIRED ----------|
                              |                                     |
                              | parse terms -> policy -> approval -> X402Ledger.prepare()
                              |                                     |
                              +--(PAYMENT-SIGNATURE)--------------->| verify (facilitator)
                                                                    | execute handler
                                                                    | settle (facilitator)
                              |<-- response + PAYMENT-RESPONSE -----|
                              | settle(response) -> receipt -> relay + X-AGENTPAY-RECEIPT
```

### Key Interfaces

```ts
interface DeferredLedgerAdapter {
  readonly rail: string;
  prepare(terms: PaymentTerms): Promise<PreparedPayment>;
}
interface PreparedPayment {
  headers: Record<string, string>;
  settle(response: Response): Promise<Settlement>;
  cancel(): void;
}
```

### Implementation Guidelines

- Keep `LedgerAdapter` and `MockLedger` intact; the proxy dispatches via
  `isDeferredLedger` / `isDirectLedger`.
- Do not accept a settlement without a non-empty transaction hash and matching
  network and payer. Treat `settlement_pending` as a conservative commit
  (`pending: true` in receipt summary) so budgets are not overrun.
- Never log or commit private keys. Payer keys belong in gitignored `.keys/`
  with `0600` permissions.
- When the x402 specs change, adapt `x402.ts` and `x402-facilitator.ts` behind
  the existing interfaces rather than leaking protocol fields into policy.

## Alternatives Considered

### Alternative 1: Depend on `viem` + `@x402/evm`

- **Description**: Use the official x402 EVM packages for signing and clients.
- **Pros**: Less crypto code to maintain; follows upstream closely.
- **Cons**: Adds runtime dependencies and a build/transpile chain; conflicts
  with the zero-dependency, native-TypeScript constraint.
- **Estimated Effort**: Lower initially.
- **Rejection Reason**: The crypto surface needed for `exact` EIP-3009 is
  bounded and testable against known vectors; zero-dependency portability is a
  product differentiator.

### Alternative 2: Synchronous ledger that settles before retrying

- **Description**: Call facilitator `/settle` as part of `pay(terms)`, then
  retry the resource request.
- **Pros**: Matches Phase 1's synchronous `LedgerAdapter` shape.
- **Cons**: x402 `exact` requires verification before execution and settlement
  after execution; settling first risks paying for a resource that errors or
  refuses the payment, and diverges from the protocol flow.
- **Estimated Effort**: Medium (would require protocol deviations).
- **Rejection Reason**: Deferred settlement matches the x402 authorization
  flow and preserves fail-closed behavior.

## Consequences

### Positive

- Real testnet rail with no new dependencies and no build step.
- Policy, approval, spend tracking, and receipts remain rail-agnostic.
- Offline tests and demos via `MockFacilitator`; live facilitator reachable
  through `HttpFacilitator`.
- Pending settlements are conservatively accounted for rather than lost.

### Negative

- Maintains hand-written secp256k1/EIP-712 code, which needs careful review
  before any mainnet use.
- Only x402 `exact` on EVM networks is supported; `upto` and non-EVM schemes are
  rejected.
- A pending settlement does not yet have an automated reconciliation command;
  operators must check the tx on-chain.

### Neutral

- Receipts still use the Phase 1 Ed25519 hash chain rather than on-chain
  anchoring.

## Risks

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|-----------|
| Hand-written crypto defect | Low | High | Known-vector tests, low-s RFC 6979, recovery checks, ADR-mandated review before mainnet |
| x402 spec drift | Medium | Medium | Isolate protocol in `x402*.ts`; pin behavior with tests |
| Pending settlement never confirms | Low | Medium | Receipt marked `pending: true`, budget conservatively committed; reconcile by tx hash |
| Testnet USDC availability | Medium | Low | `MockFacilitator` for tests; live runs documented separately with tx hashes |

## Performance Implications

| Metric | Before | Expected After | Budget |
|--------|--------|---------------|--------|
| CPU (pure signing) | n/a | ~10-50 ms per payment in JS tests | < 500 ms |
| Memory | n/a | negligible (no chain client) | < 50 MB |
| Load Time | n/a | no build step | n/a |
| Network (if applicable) | n/a | 2 facilitator HTTP calls + on-chain settle | facilitator timeout 30 s |

## Migration Plan

1. Phase 1 mock ledger remains the default for unit tests and offline demos.
2. Opt into x402 by passing `X402Ledger` to `createPaymentProxy` and running a
   remote or mock facilitator on the resource side.
3. Verify with `npm test`, `npm run demo:x402`, and (once funded) `apg x402 pay`.

**Rollback plan**: Pass `MockLedger` back into `createPaymentProxy`; the core
policy/receipt/proxy surface is unchanged.

## Validation Criteria

- [x] Known-vector tests pass for keccak-256, secp256k1, EIP-712, and EIP-3009.
- [x] Offline end-to-end x402 test suite passes (header codec, parser, ledger,
      facilitators, resource handler, proxy scenarios).
- [x] x402 demo covers allowed, `settlement_pending`, failed settlement, and
      approval flows with verified receipts.
- [ ] One live Base Sepolia USDC payment recorded with a tx hash via
      `https://x402.org/facilitator`.

## GDD Requirements Addressed

Foundational — no GDD requirement. Enables: the AgentPay Guard testnet rail
described in `design/agent-payments-rails.md` Phase 2, and the Phase 3 paid
integration of `apps/3d-store`.

## Related

- `design/agent-payments-rails.md`
- `packages/agentpay-guard/src/x402.ts`
- `packages/agentpay-guard/src/x402-facilitator.ts`
- `packages/agentpay-guard/src/ledger.ts`
- `packages/agentpay-guard/src/proxy.ts`
