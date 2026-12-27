# agentpay-guard

Control and evidence layer for AI agent payments: scoped spend tokens, a
policy-enforcing payment proxy, and signed receipts. Phase 1 prototype — no real
money, runs on a mock ledger.

See [`design/agent-payments-rails.md`](../../design/agent-payments-rails.md) for
the product design and phased plan.

## Requirements

- Node.js >= 22.6 (runs TypeScript natively via type stripping; no build step)

## Quick start

```bash
cd packages/agentpay-guard
npm test        # 23 tests with node --test
npm run demo    # scripted agent against a fake paid endpoint
```

CLI:

```bash
node src/cli.ts keygen --out .keys
node src/cli.ts verify receipts.jsonl --pubkey .keys/issuer.pub.pem
```

`keygen` writes the private key with `0600` permissions into a gitignored
`.keys/` directory by default. Never commit keys.

## What is here

| File | Role |
|------|------|
| `src/token.ts` | Ed25519-signed Spend Token: `signToken`, `verifyToken`, `validateClaims` |
| `src/policy.ts` | Pure `evaluatePolicy(claims, terms, state, now, scope)` |
| `src/state.ts` | `SpendStore`: per-token spent/pending reservations |
| `src/ledger.ts` | `LedgerAdapter` interface + `MockLedger` |
| `src/receipt.ts` | Hash-chained, Ed25519-signed `ReceiptLog` + `verifyReceiptLog` |
| `src/approval.ts` | `ApprovalHandler` + `ConsoleApproval`, `AutoApprove`, `AutoDeny` |
| `src/proxy.ts` | HTTP payment proxy handling `402`/`PAYMENT-REQUIRED`/`PAYMENT-SIGNATURE` |
| `src/cli.ts` | `apg` CLI (`keygen`, `verify`) |
| `demo/demo.ts` | End-to-end mock demo: allow, escalate, deny |

## Payment flow

1. Agent calls the proxy with an `x-spend-token` header.
2. Proxy forwards to the upstream service; if it answers `402` with
   `PAYMENT-REQUIRED`, the proxy parses the terms.
3. Token is verified (signature + schema), then evaluated against policy:
   expiry, scope, amount, allow/deny list, per-tx cap, budget (spent + pending).
4. Amounts above `approve_over` go to the `ApprovalHandler`; denial or timeout
   is denied and receipted.
5. Budget is reserved, the `LedgerAdapter` settles, and a signed receipt is
   appended (hash-chained).
6. Proxy retries with `PAYMENT-SIGNATURE` and relays the response plus a
   `PAYMENT-RESPONSE` receipt summary.

## Testnet keys

Testnet keys live in `packages/agentpay-guard/.keys/` (gitignored, `0600`).
They are disposable. Production keys must not be stored on a phone or
committed; that is a Phase 4 decision.

## Status

Phase 1 (mock ledger) is done. Next: Phase 2 — an x402 `LedgerAdapter` for
USDC on Base Sepolia, then integrating `apps/3d-store` as the first paid test
service behind the proxy.
