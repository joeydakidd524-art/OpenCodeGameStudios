# Michael (Android)

Michael is an installable Android agentic-payments guard app (WebView + native
Java crypto bridge). Purple "M" brand.

## What it integrates (a piece of each)

- **Mastercard Agent Pay** — mandate/controls model: spend limits, merchant
  rules, expiry/purpose, and human confirmation for sensitive actions.
- **Prava** — human-in-the-loop approvals: local in-app prompt and server
  approval queue (`/__agentpay/approvals`) before settlement.
- **Coinbase Agentic Wallets & x402** — crypto/API micropayments via x402
  (EIP-3009 USDC) through the policy proxy, with verifiable settlement/receipts.
- **Tempo** — micropayment/metered rail profile (rail selection + metadata +
  receipt tagging); settlement adapter configurable/stubbed.

- **Stripe Issuing** — per-agent virtual card/budget model, merchant/category
  controls, and real-time authorization decisions mapped to policy/HITL/audit.
- **Agentcard** — agent payment-card identity/profile with controlled spend
  limits and auditable approvals.

## Features

- **Verify** — offline Ed25519 verification of a Spend Token / mandate
  (`base64url(payload).base64url(signature)`).
- **Pay / Proxy** — sends requests through the Michael policy proxy with
  `x-spend-token` + selected rail headers; shows receipt/payment response.
  Includes local HITL prompt and server-approval resolve (HttpApproval).
- **Audit** — verifies signed receipt hash chain (SHA-256 + Ed25519) and
  summarizes decisions/totals. Includes "Load sample fixture".

## Build

```sh
export JAVA_HOME=/data/data/ai.antigem/files/usr/lib/jvm/java-21-openjdk
./gradlew --no-daemon assembleDebug
# APK: app/build/outputs/apk/debug/app-debug.apk
```

Notes:
- Requires Android SDK (platform/build-tools). `gradle.properties` pins
  `android.aapt2FromMavenOverride` to the system arm64 aapt2 (needed on
  aarch64 hosts where Maven aapt2 is x86_64).
- `minSdk 33` (Ed25519 / modern WebView).
- Never paste real funded wallet keys; use disposable/test keys.

## Install on this device

```sh
termux-open /sdcard/Download/michael.apk
# or open Downloads and tap michael.apk
```
