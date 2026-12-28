# Implementation Plan: AgentPay Guard Mobile App

Date: 2026-12-27
Status: Approved (with environment-driven deviations)
Plan mode: 041-planning-plan-mode (plan-only; no OpenSpec)

## Source artifacts and derivation

| Source | Concern | Authority |
|--------|---------|-----------|
| `design/agent-payments-rails.md` | Product direction, security requirements (Section 8), Phase plan | Approved design |
| `docs/architecture/adr-0001-agentpay-guard-x402-rail.md` | x402 rail, EIP-3009, pure-TS crypto | Accepted ADR |
| `docs/architecture/adr-0002-agentpay-guard-store-and-audit-tooling.md` | Store integration, audit tooling | Accepted ADR |
| `docs/architecture/adr-0003-agentpay-guard-phase4-security-hardening.md` | Phase 4 hardening decisions | Accepted ADR |
| `packages/agentpay-guard/src/*` | Current implementation (token, policy, receipt, audit, proxy, CLI) | Code base |
| User decisions (conversation) | Platform = Flutter; scope = all four features; architecture = self-contained Dart ports for offline logic; Dart-only execution path due to aarch64 host | Explicit user decision + environment constraint |

Derivation direction: design + ADRs + code base + user decisions -> plan.
Selected execution authority: this plan (plan-only workflow).

## Requirements summary

- Build a cross-platform mobile app (Flutter) that exposes the AgentPay
  Guard features:
  1. Spend Token verification (offline; Ed25519 signature + claim schema check).
  2. Policy proxy + payment flow (call the payment proxy with the
     `x-spend-token` header; relay upstream responses and receipt headers).
  3. Human approval prompts for amounts above `approve_over`.
  4. Audit export/verify (receipt hash chain + Ed25519 signature verification).
- Zero new runtime dependencies for the Node package (unchanged).

## Approach

Two packages:

- `packages/agentpay-guard-mobile-dart/` — pure Dart package containing the
  ported offline logic (canonical JSON, token verify, receipt verify,
  audit verify, proxy HTTP client). This is the testable core.
- `apps/agentpay-guard-mobile/` — Flutter project shell (pubspec, main.dart,
  screens: token verify, proxy flow, approval dialog, audit) that imports
  the Dart package via relative paths for the logic.

Open questions (recorded, not decided here):
- Ed25519/SHA-256 implementations in Dart: resolved to the vetted pure-Dart
  packages `cryptography` (Ed25519) and `crypto` (SHA-256).
- Approval prompts: resolved to in-app dialogs in the Flutter shell; the
  Node proxy's console approval handler is a documented limitation for the
  mobile build.

## Environment constraint (executes this plan)

The build host is aarch64 and Flutter publishes no Linux ARM64 SDK
builds, so the Flutter shell cannot be compiled or tested here. The Dart
package is therefore the verifiable deliverable on this machine; the
Flutter shell files are authored but not compiled. `dart` (arm64 SDK
3.14.5) is available via a proot wrapper at /data/user/0/ai.antigem/files/home/bin/dart.

## Task list

Milestone 1 — Dart logic package
1. Create `packages/agentpay-guard-mobile-dart/` (pubspec: cryptography, crypto, http, test).
2. Port `canonical_json.dart` (canonical JSON serialization).
3. Port `token_verify.dart` (SpendTokenClaims, validateClaims, verifyToken with Ed25519 verification).
4. Port `receipt_verify.dart` (ReceiptBody, ReceiptEntry, receiptHash, verifyReceiptLog).
5. Port `audit_verify.dart` (summarizeReceipts, buildAuditBundle).
6. Port `proxy_client.dart` (sendThroughProxy via package:http).
7. Write tests for each port and run `dart test` (all green).

Milestone 2 — Flutter shell
8. Create `apps/agentpay-guard-mobile/` (pubspec with flutter deps, lib/main.dart, screens: token verify, proxy flow, approval dialog, audit).
9. Update README files.

## Execution instructions

1. Confirm this plan (approval).
2. Create the Dart package and implement Milestone 1 (red-green: tests first where practical).
3. Run `dart pub get && dart test` in `packages/agentpay-guard-mobile-dart`; fix until green.
4. Create the Flutter shell files for Milestone 2 (authored, not runnable on this host).
5. Update this plan and the design doc with the environment deviation.

## File checklist

- `packages/agentpay-guard-mobile-dart/` (new pure Dart package)
- `packages/agentpay-guard-mobile-dart/lib/src/*.dart`
- `packages/agentpay-guard-mobile-dart/test/*.dart`
- `apps/agentpay-guard-mobile/` (Flutter project shell)
- `apps/agentpay-guard-mobile/pubspec.yaml`, `lib/main.dart`, `lib/screens/*.dart`
- `docs/plans/agentpay-guard-mobile-app-plan.md` (this file)

## Notes

Conflicts and unresolved questions:
- Ed25519 in Dart: resolved to `package:cryptography`.
- Approval prompts: in-app dialogs in the Flutter shell; the Node proxy console handler remains a limitation.
- Flutter toolchain unavailability: documented; Dart package is the verifiable core.

Explicit user decisions:
- Flutter platform (shell authored).
- Scope = all four features.
- Self-contained Dart ports for offline logic; HTTP call to the Node proxy for the payment flow.
