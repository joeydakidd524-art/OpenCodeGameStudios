# agentpay-guard

Control and evidence layer for AI agent payments: scoped spend tokens, a
policy-enforcing payment proxy, signed receipts, and a zero-dependency x402
testnet rail (EIP-3009 USDC on Base Sepolia). Non-custodial; nothing here holds
funds or other people's keys.

See [`design/agent-payments-rails.md`](../../design/agent-payments-rails.md) for
the product design and phased plan, and
[`docs/architecture/adr-0001-agentpay-guard-x402-rail.md`](../../docs/architecture/adr-0001-agentpay-guard-x402-rail.md)
for the Phase 2 decision record.

## Requirements

- Node.js >= 22.6 (runs TypeScript natively via type stripping; no build step,
  no runtime dependencies)

## Quick start

```bash
cd packages/agentpay-guard
npm test             # 54 tests with node --test
npm run demo         # Phase 1: scripted agent against a mock-ledger endpoint
npm run demo:x402    # Phase 2: x402 v2 EIP-3009 flow with MockFacilitator
```

CLI:

```bash
node src/cli.ts keygen --out .keys
node src/cli.ts verify receipts.jsonl --pubkey .keys/issuer.pub.pem
node src/cli.ts wallet new --out .keys
node src/cli.ts wallet address --key .keys/payer.key
node src/cli.ts x402 supported --facilitator https://x402.org/facilitator
node src/cli.ts x402 pay http://127.0.0.1:4021/paid --key .keys/payer.key \
  --max-amount 5000 --network eip155:84532 --dry-run
```

`keygen` and `wallet new` write keys with `0600` permissions into a gitignored
`.keys/` directory by default. Never commit keys.

## What is here

| File | Role |
|------|------|
| `src/token.ts` | Ed25519-signed Spend Token: `signToken`, `verifyToken`, `validateClaims` |
| `src/policy.ts` | Pure `evaluatePolicy(claims, terms, state, now, scope)` |
| `src/state.ts` | `SpendStore`: per-token spent/pending reservations |
| `src/ledger.ts` | `LedgerAdapter` + `MockLedger`, and the deferred `DeferredLedgerAdapter` shape |
| `src/receipt.ts` | Hash-chained, Ed25519-signed `ReceiptLog` + `verifyReceiptLog` |
| `src/approval.ts` | `ApprovalHandler` + `ConsoleApproval`, `AutoApprove`, `AutoDeny` |
| `src/proxy.ts` | HTTP payment proxy: `402`/`PAYMENT-REQUIRED`, policy, approvals, x402 retry/settle |
| `src/keccak.ts` | Pure-TypeScript keccak-256 |
| `src/secp256k1.ts` | Pure-TypeScript secp256k1 keygen, pubkey derivation, RFC 6979 low-s sign/recover |
| `src/eip712.ts` | EIP-712 typed-data hashing and EIP-3009 `TransferWithAuthorization` signing |
| `src/x402.ts` | x402 v2 headers, `PaymentRequired` parsing, `X402Ledger` (EIP-3009 deferred signer) |
| `src/x402-facilitator.ts` | `HttpFacilitator`, `MockFacilitator`, `createX402ResourceHandler` |
| `src/cli.ts` | `apg` CLI (`keygen`, `verify`, `wallet`, `x402`) |
| `demo/demo.ts` | Phase 1 mock demo: allow, escalate, deny |
| `demo/x402-demo.ts` | Phase 2 x402 demo: allowed, pending, failed settlement, approval |

## Payment flow

1. Agent calls the proxy with an `x-spend-token` header.
2. Proxy forwards to the upstream service; if it answers `402` with
   `PAYMENT-REQUIRED`, the proxy parses the terms.
3. `PAYMENT-REQUIRED` can be the Phase 1 JSON shape or a base64 x402 v2
   `PaymentRequired`; for x402 the proxy picks an `exact` requirement (matching
   `--network`/`x402SelectRequirement` when supplied) and maps `payTo` to the
   policy merchant.
4. Token is verified (signature + schema), then evaluated against policy:
   expiry, scope, amount, allow/deny list, per-tx cap, budget (spent + pending).
5. Amounts above `approve_over` go to the `ApprovalHandler`; denial or timeout
   is denied and receipted.
6. Budget is reserved. Direct ledgers (`MockLedger`) settle before the retry;
   deferred ledgers (`X402Ledger`) prepare a signed `PAYMENT-SIGNATURE` header
   and settle after the resource responds.
7. A signed receipt is appended (hash-chained). On success the proxy relays the
   upstream response; for x402 it relays `PAYMENT-RESPONSE` and exposes the
   AgentPay summary in `x-agentpay-receipt`.

### x402 settlement semantics

- The facilitator verifies the EIP-3009 authorization (read-only), the resource
  executes, then the facilitator settles.
- `settlement_pending` with a non-empty transaction hash returns
  `Settlement { pending: true }`: the budget stays committed conservatively,
  the receipt is marked pending, and the resource is not delivered.
- Any other missing/invalid settlement fails closed with `502` and releases the
  reservation.

## Testnet keys

Testnet keys live in `packages/agentpay-guard/.keys/` (gitignored, `0600`).
They are disposable. Production keys must not be stored on a phone or
committed; that is a Phase 4 decision.

## Status

- Phase 1 (mock ledger, scoped spend tokens, policy, receipts): complete.
- Phase 2 (x402 v2 testnet rail on Base Sepolia USDC, pure-TypeScript crypto,
  facilitators, deferred proxy flow): complete offline; live settlement needs a
  funded disposable testnet wallet.
- Next: Phase 3 — integrate `apps/3d-store` (`sample-cube.zip`) as the first
  paid service behind the proxy, plus audit/export tooling.
