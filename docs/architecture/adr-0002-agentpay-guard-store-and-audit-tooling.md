# ADR-0002: AgentPay Guard Phase 3 — 3D Store integration and audit tooling

## Status

Accepted

## Date

2026-12-27

## Last Verified

2026-12-27

## Decision Makers

product owner, architecture (agentpay-guard package)

## Summary

Phase 3 proves AgentPay Guard with a real internal paid service and makes the
evidence chain usable by operators. We added an x402-enabled store server to
`apps/3d-store`, shipped `apg token verify` and `apg audit export|summary`, and
documented an offline end-to-end demo and test suite.

## Engine Compatibility

| Field | Value |
|-------|-------|
| **Engine** | Node.js >= 22.6 (developed on Node 26 type stripping) |
| **Domain** | Networking / Payments / Tooling |
| **Knowledge Risk** | LOW — builds on Phase 2 x402 interfaces already pinned by tests |
| **References Consulted** | `design/agent-payments-rails.md`; ADR-0001; `apps/3d-store/catalog.json` and README |
| **Post-Cutoff APIs Used** | None new; reuses x402 v2 headers and `createX402ResourceHandler` |
| **Verification Required** | Live Base Sepolia settlement still requires a funded disposable testnet wallet |

## ADR Dependencies

| Field | Value |
|-------|-------|
| **Depends On** | ADR-0001 (x402 testnet rail) |
| **Enables** | Phase 4 security/legal review; Phase 5 pilot with real receipts |
| **Blocks** | Any pilot that needs operator-verifiable audit exports |
| **Ordering Note** | None |

## Context

### Problem Statement

Phase 2 delivered a working proxy and rail adapter, but no real service was
protected by it and operators had no offline way to inspect tokens or export a
verified receipt bundle.

### Current State

`apps/3d-store` is a static storefront generator with `catalog.json` and a
`package.py` script that creates `dist/<slug>.zip`. `packages/agentpay-guard`
could verify receipt logs and pay x402 endpoints from the CLI, but could not
verify a Spend Token alone or produce an aggregate audit report.

### Constraints

- Zero runtime dependencies and no build step in `agentpay-guard`.
- The storefront's existing hosted-checkout flow must remain untouched; the
  x402 server is an additional agent-payable surface.
- The store integration must be testable offline and must not commit build
  artifacts (`apps/3d-store/dist/` is gitignored).
- Public catalog and previews stay readable without payment; only product
  downloads are gated.

### Requirements

- Serve a paid download route (`GET /download/<slug>.zip`) with an x402 v2
  challenge derived from `catalog.json` pricing.
- Provide an `--open` mode so local browsing works without payment.
- Support an offline `MockFacilitator` demo and a default
  `https://x402.org/facilitator` for testnet.
- Verify Spend Tokens and export/summarize verified receipt logs from the CLI.

## Decision

1. **Store server (`apps/3d-store/server.ts`)**: exports `createStoreServer`,
   `loadCatalog`, `priceToAtomic`. It serves `/health`, `/catalog.json` (adding
   `price_atomic`, `download_url`, `paid`), `/preview/<slug>`, and
   `/download/<slug>.zip`. In paid mode the download route is wrapped in
   `createX402ResourceHandler` with one `exact` requirement per product, priced
   from the catalog in 6-decimal USDC atomic units. `--open` bypasses payment.
   The CLI defaults to the public facilitator unless `--open` or `--facilitator
   mock` is passed.
2. **Audit module (`packages/agentpay-guard/src/audit.ts`)**:
   `summarizeReceipts(entries)` aggregates counted decisions, denial reasons,
   verified spend totals per asset, rails, merchants, and time bounds.
   `buildAuditBundle(entries, publicKey)` verifies the chain/signatures and
   returns `{ v, verified, errors, summary, entries }`.
3. **CLI (`apg`)**:
   - `apg token verify <token> --pubkey <pem> [--scope <aud>]` — offline
     signature, expiry, and audience check.
   - `apg audit export <receipts.jsonl> --pubkey <pem> [--out <bundle.json>]` —
     refuses to export an unverified log; writes `0600` when `--out` is used.
   - `apg audit summary <receipts.jsonl> --pubkey <pem>` — prints the verified
     summary JSON.
4. **Proxy relay fix**: `relayResponse` now forwards non-hop-by-hop upstream
   response headers (excluding settlement/receipt headers it sets itself), so
   store headers such as `x-3d-store-product` survive the proxy.
5. **Verification**: `test/store-integration.test.ts` (store pricing, public
   endpoints, 402 challenge, paid download bytes, budget denial,
   `settlement_pending`, open mode, catalog validation, tampered audit bundle)
   and `test/cli.test.ts` (token verify, audit export/summary, exit codes,
   tamper/key mismatch rejection) run with `node --test`.

### Architecture

```
Agent --(x-spend-token)--> AgentPay proxy --(x402)--> apps/3d-store server
                              |                         |-- /health, /catalog.json, /preview (public)
                              |                         |-- /download/<slug>.zip (x402 exact challenge)
                              |<-- zip + PAYMENT-RESPONSE + X-AGENTPAY-RECEIPT
                              |
                              +--> signed receipt log (JSONL) --> apg audit export/summary
```

## Alternatives Considered

### Alternative 1: Gate store downloads with the existing hosted checkout only

- **Description**: Link buyers to Payhip/Gumroad and skip an agent-payable route.
- **Pros**: No new server surface.
- **Cons**: Agents cannot pay programmatically; no internal integration proof
  for Phase 3's success metric.
- **Rejection Reason**: Product direction requires at least one internal paid
  service behind the proxy.

### Alternative 2: Write a separate demo server inside the agentpay-guard package

- **Description**: Keep the integration purely in `packages/agentpay-guard/demo`.
- **Pros**: No changes to app code.
- **Cons**: Does not prove the pattern on a real app or exercise catalog
  loading, previews, or packaging artifacts.
- **Rejection Reason**: The approved decision named `apps/3d-store` as the
  first internal paid service.

### Alternative 3: On-chain audit anchoring in Phase 3

- **Description**: Anchor receipt hashes to a chain in addition to exports.
- **Pros**: Public tamper evidence.
- **Cons**: Adds gas, key handling, and chain coupling before Phase 4 review.
- **Rejection Reason**: Deferred by decision 4 (no on-chain anchoring in v1).

## Consequences

### Positive

- Real app integration verified offline with matching download bytes and
  settlement amounts.
- Operators can verify tokens and export tamper-evident audit bundles without
  network access.
- Storefront hosted-checkout flow remains unchanged.

### Negative

- `apps/3d-store` now has a Node runtime dependency for the optional server
  (relative import of `packages/agentpay-guard/src/index.ts`).
- Audit summaries aggregate verified receipt entries but do not reconcile
  pending settlements against the chain.

### Neutral

- Store server is optional; static site generation and packaging remain the
  primary workflow.

## Risks

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|-----------|
| Store server drift from catalog packaging | Medium | Medium | Tests build fixture `dist/`; demo runs `package.py` if missing; fail closed on missing zip (404) |
| Facilitator unavailability | Medium | Low | Offline `MockFacilitator` demo/tests; paid downloads fail closed |
| Audit bundle misread as legal proof | Low | Medium | Bundle includes `verified` and `errors`; Phase 4 review required before claims |

## Performance Implications

| Metric | Before | Expected After | Budget |
|--------|--------|---------------|--------|
| Store download overhead | n/a | one static file read + x402 verify/settle | < 500 ms local |
| Audit export | n/a | linear scan/signature verify of log | < 100 ms per 1k receipts |
| Memory | n/a | one zip + receipt log in memory | < 50 MB for demos |

## Migration Plan

1. Run `npm test` in `packages/agentpay-guard` (66 tests).
2. Run `node demo/3d-store-demo.ts` for the offline purchase/denial/audit flow.
3. For a real testnet run, start `apps/3d-store/server.ts --pay-to <addr>` with
   a funded disposable payer key and a store zip built via `package.py`.

**Rollback plan**: Remove `apps/3d-store/server.ts` and its `package.json`;
the storefront static generator is unaffected. The audit CLI and module are
additive and can be reverted independently.

## Validation Criteria

- [x] Store server serves public catalog/previews and x402 v2 download
      challenges with catalog-derived atomic prices.
- [x] Proxy-paid download returns exact zip bytes with settlement proof,
      verified receipt, and audit summary.
- [x] Budget denial and `settlement_pending` paths behave fail-closed and are
      receipted.
- [x] `apg token verify` and `apg audit export|summary` pass CLI tests including
      tamper and wrong-key rejection.
- [x] Demo runs offline and exits non-zero on scenario mismatch.
- [ ] Live Base Sepolia payment recorded with a tx hash (pending funded wallet).

## GDD Requirements Addressed

Foundational — no GDD requirement. Implements the Phase 3 scope in
`design/agent-payments-rails.md`.

## Related

- `design/agent-payments-rails.md`
- `docs/architecture/adr-0001-agentpay-guard-x402-rail.md`
- `apps/3d-store/server.ts`
- `packages/agentpay-guard/src/audit.ts`
- `packages/agentpay-guard/src/cli.ts`
- `packages/agentpay-guard/demo/3d-store-demo.ts`
- `packages/agentpay-guard/test/store-integration.test.ts`
- `packages/agentpay-guard/test/cli.test.ts`
