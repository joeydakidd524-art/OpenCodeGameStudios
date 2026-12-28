# Michael — Agentic Payments Control Plane

Michael controls what AI agents are allowed to pay, enforces human approval when needed, and produces verifiable audit evidence.

## Buyer / problem
- Teams using AI agents that can spend money (API calls, SaaS, ads, vendor payments).
- Risks: runaway spend, wrong merchant, no approval, no audit trail.

## Core value
- **Mandates:** signed spend limits (budget, per-tx, allow/deny merchant, expiry, purpose).
- **Human-in-the-loop:** local prompt + server approval queue before settlement (Prava-style).
- **Policy proxy:** verifies mandate, evaluates policy, reserves spend, settles via rail.
- **Verifiable audit:** SHA-256 hash-chained, Ed25519-signed receipts; offline verification + JSON/CSV export.

## Integrated rail pieces
| Rail | Piece integrated | Status |
|---|---|---|
| Mastercard Agent Pay | Mandate/consumer controls + HITL confirmation | Control-plane integrated |
| Prava | Human-in-the-loop approval queue | Integrated |
| Coinbase Agentic Wallets & x402 | Crypto/API micropayments (USDC EIP-3009) | Live x402 flow (configurable) |
| Tempo | Micropayment/metered rail profile | Profile integrated (adapter config) |
| Stripe Issuing | Agent virtual card/budget controls | Control-plane integrated |
| Agentcard | Agent card identity/controlled spend | Control-plane integrated |

Honest status: control plane + x402 flow are implemented; live card-network/Stripe Issuing/Tempo settlement requires partner credentials/program onboarding.

## Packaging (recommended)
- **Starter:** local policy + audit, demo/mock rail.
- **Pro:** HITL approvals, team roles, audit export, managed proxy.
- **Business:** production rail connectors, SSO, SIEM/webhooks, SLA.

## Demo
```bash
cd packages/agentpay-guard
npm run demo:michael
# Admin: http://127.0.0.1:8788/admin
# App:   http://127.0.0.1:8788/app
# Proxy: http://127.0.0.1:8787
```
