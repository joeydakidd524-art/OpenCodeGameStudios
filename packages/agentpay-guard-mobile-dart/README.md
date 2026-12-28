# agentpay_guard_mobile_dart

Pure-Dart port of the AgentPay Guard offline verification logic (Spend Token
Ed25519 verification, receipt hash-chain verification, audit summary). This is
the testable core used by the Flutter shell in
`apps/agentpay-guard-mobile/`.

## What's ported

- `canonical_json.dart` — deterministic JSON serialization (matches
  `packages/agentpay-guard/src/canonical.ts`).
- `token_verify.dart` — `SpendTokenClaims`, `validateClaims`, `verifyToken`
  (Ed25519 over `base64url(payload).base64url(signature)`).
- `receipt_verify.dart` — `ReceiptEntry`/`ReceiptBody`, `receiptHash`,
  `verifyReceiptLog` (SHA-256 hash chain + Ed25519 signatures).
- `audit_verify.dart` — `summarizeReceipts`, `buildAuditBundle`.
- `proxy_client.dart` — `sendThroughProxy` (HTTP client attaching
  `x-spend-token`).

## Verify

```bash
cd packages/agentpay-guard-mobile-dart
dart pub get
dart test
dart analyze
```

Tests run against Node-generated fixtures in `test/fixtures/agentpay-fixtures.json`
(produced by the Node implementation in `packages/agentpay-guard`).

## Notes

- This package runs on the aarch64 host via the arm64 Dart SDK; the Flutter
  shell (`apps/agentpay-guard-mobile/`) cannot be built on this host because
  Flutter does not publish Linux ARM64 builds.
- Signing (token/receipt creation) is intentionally not ported; only the
  verification paths are needed by the mobile app.
