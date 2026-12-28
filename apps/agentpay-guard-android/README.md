# AgentPay Guard Android

Real installable Android app (WebView + native Java crypto bridge) for
AgentPay Guard.

## Features

- **Verify Token** — offline Ed25519 verification of a Spend Token
  (`base64url(payload).base64url(signature)`) against a raw 32-byte public key.
- **Proxy / Pay** — sends a request through an AgentPay Guard policy proxy over
  HTTP with the `x-spend-token` header; shows response, receipt/payment headers.
  Includes a local in-app approval prompt gate.
- **Audit** — verifies a signed receipt hash chain (SHA-256 + Ed25519) and
  summarizes decisions/totals. Includes a "Load sample fixture" button.

## Build

```sh
export JAVA_HOME=/data/data/ai.antigem/files/usr/lib/jvm/java-21-openjdk
./gradlew --no-daemon assembleDebug
# APK: app/build/outputs/apk/debug/app-debug.apk
```

Notes:
- Requires Android SDK (platform/build-tools). The bundled `gradle.properties`
  pins `android.aapt2FromMavenOverride` to the system arm64 aapt2 (needed on
  aarch64 hosts where the Maven aapt2 is x86_64).
- `minSdk 33` (Ed25519 / modern WebView).
- Never paste real funded wallet keys; use disposable/test keys.

## Install on this device

```sh
termux-open app/build/outputs/apk/debug/app-debug.apk
# or copy to shared storage and install via the package installer
```
