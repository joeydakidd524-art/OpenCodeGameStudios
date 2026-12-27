# AgentPay Guard — Phase 4 Self-Audit Checklist

Status: Draft for decision
Date: 2026-12-27
Related: `design/agent-payments-rails.md` (Section 8), ADR-0001,
ADR-0002, ADR-0003, `docs/security/agentpay-guard-threat-model.md`

Run this checklist after the Phase 4 code changes and demos. All items can
be executed locally; the live testnet item requires a funded disposable
wallet key in `packages/agentpay-guard/.keys/`.

## A. Automated tests

- [x] `cd packages/agentpay-guard && node --test` → 72 tests, all passing.
- [x] New regression tests present:
  - forged token does not receive a non-402 upstream response body
    (`test/proxy.test.ts`),
  - token expiry during the approval wait is denied with a denial receipt
    (`test/proxy.test.ts`),
  - request/response body over the cap returns 413 `body_too_large`
    (`test/proxy.test.ts`),
  - settlement with wrong `amount`/`asset` fails closed (`test/x402.test.ts`),
  - EVM address merchant matching is case-insensitive (`test/policy.test.ts`).

## B. Demos

- [x] `node demo/demo.ts` (exit 0, receipts verified).
- [x] `node demo/x402-demo.ts` (exit 0, mock facilitator balances correct).
- [x] `node demo/3d-store-demo.ts` (exit 0, store purchase/denial/audit flow).

## C. Key handling

- [x] `packages/agentpay-guard/.keys/` is gitignored.
- [x] Key files are mode `0600`.
- [x] No private key appears in source, tests, logs, or receipt output
      (grep for key material outside `.keys/`).
- [x] `X402Ledger` stores its payer key in a private field
      (`packages/agentpay-guard/src/x402.ts`).

## D. Non-custodial posture

- [x] The proxy never holds agent funds; the x402 payer key belongs to the
      caller (disposable testnet wallet).
- [x] `MockLedger` only debits a test funder in tests/demos.

## E. Evidence chain

- [x] Receipt log verifies offline with `apg verify` and
      `verifyReceiptLog` (receipt tests).
- [x] Audit bundle refuses export when the chain does not verify.

## F. Open items (require external resources)

- [ ] Live Base Sepolia payment with a funded disposable wallet; record the
      transaction hash. Needed for ADR-0001's "Last Verified" live item.
- [ ] Legal/jurisdiction review decision (see threat model section 10).

## G. Known limitations (accepted for Phase 4)

- Direct-ledger retry fetch has no error handling after settlement
  (T8 in the threat model).
- Policy is not evaluated for free (non-402) upstream responses (T9).
- Oversized request bodies are answered with 413 without draining the body.
