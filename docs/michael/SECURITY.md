# Michael Security Notes (draft)

## What Michael protects
- Unauthorized/over-budget agent spend (mandate limits, allow/deny, expiry).
- Unapproved sensitive payments (HITL gate).
- Missing evidence (signed, hash-chained receipts).

## Controls
- Ed25519-signed spend mandates (tokens) verified before use.
- Policy evaluation: budget/per-tx/merchant allow-deny/expiry/nonce scope.
- Spend reservation to prevent race overrun.
- Human approval required by policy threshold or selected rail (Prava/Mastercard Agent Pay/Stripe Issuing/Agentcard).
- Receipts: SHA-256 hash chain + Ed25519 signature; offline verification; export.
- Proxy strips forwarding of sensitive upstream/payment headers.

## Data handling
- Do not store real funded wallet private keys in the app. Use disposable/test keys for demos.
- Tokens/receipts may contain agent/merchant/resource metadata; treat as sensitive operational data.
- Configure retention and access controls for receipt logs.

## Limits / honest status
- Demo/mock ledger does not move real money.
- x402 rail can settle real USDC only when configured with real wallet/facilitator endpoints.
- Mastercard Agent Pay / Stripe Issuing / Tempo / Agentcard live settlement requires partner programs, credentials, compliance review, and production hardening.
- This is not legal/compliance advice; payment products require regulated-partner review (PCI scope, KYC/AML where applicable, terms, privacy).

## Pre-sale hardening checklist
- Independent penetration test + fix findings.
- Key management (KMS/HSM), secret rotation, least privilege.
- Authn/authz/SSO, RBAC, audit access logs.
- Signed releases, SBOM, dependency scanning.
- Hosted proxy hardening (TLS, rate limits, WAF, monitoring, backups).
- Incident response + vulnerability disclosure process.
