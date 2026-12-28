# Michael — Approve or block agent spending

Michael is a simple control app for AI agents that can spend money. It sets a limit, asks for approval when needed, and keeps a verified receipt.

## V1 (simple, Stripe Issuing-first)
- **Main product:** Michael mobile app (Android) + small service/proxy.
- **Default mode:** Demo mode (no real money) so anyone can try it in 30 seconds.
- **Primary real connection (v1):** **Stripe Issuing** (real card spending controls for business agents).
- **Other rails:** Mastercard Agent Pay, Prava HITL, Coinbase x402/USDC, Tempo, Agentcard are available as advanced/coming-soon connectors behind the control plane (not the main v1 flow).

## The 3-screen app
1. **Home** — Protected/Paused, limit, spending, pending count.
2. **Approvals** — approve/deny requests with a clear reason.
3. **Receipts** — verified history + export/share.

Setup is 3 steps: **Name agent -> Set limit -> Choose connection (Demo or Stripe Issuing)**.

## What "complete" means for v1
- Works out of the box in Demo mode.
- One real connector path: Stripe Issuing sandbox first, then live (requires Stripe account/Issuing program + Michael service config).
- Human approval before risky/over-limit spend (HITL).
- Verified receipt proof (Ed25519 signature + hash chain) and export (JSON; PDF/share next).
- Auto-update check in app (install tap for sideloaded APK).
- Clear privacy/terms/help in Settings.

## Honest status
- Implemented now: demo flow, limits, approvals inbox, receipt verification/export, update checks, policy proxy/HITL/audit backend, Stripe Issuing as the selected rail profile.
- Requires real accounts/integration for production: Stripe Issuing credentials/program, hosted Michael service, real push notifications, auth/accounts, and app-store distribution for fully managed updates.

## Pricing (simple)
- **Free / Demo:** local demo, no real money.
- **Pro ($29/mo):** 1 real connection (Stripe Issuing sandbox/live), approvals, verified receipts/export.
- **Team ($99/mo):** multiple agents/users, shared approvals, audit exports, webhook/SIEM.
- **Business (custom):** compliance support, SSO, SLA, additional rails/connectors.
