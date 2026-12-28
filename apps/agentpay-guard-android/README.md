# Michael Android app

Simple mobile app for Michael: **Approve or block agent spending.**

## What it does (v1)
- 3-step setup: name agent, set limit, choose Demo or Stripe Issuing.
- Home: protected/paused status + spending summary.
- Approvals: approve/deny requests with plain reasons (local demo + live service queue).
- Receipts: verified proof history + JSON export.
- Settings: connection, auto-update check, help, privacy/terms. Advanced tools hidden.

## Build
```bash
cd apps/agentpay-guard-android
export JAVA_HOME=/data/data/ai.antigem/files/usr/lib/jvm/java-21-openjdk
./gradlew --no-daemon assembleDebug
```

APK output: `app/build/outputs/apk/debug/app-debug.apk` (copy to `release/michael.apk` for update channel).

## Install (Termux/Android)
```bash
cp app/build/outputs/apk/debug/app-debug.apk /sdcard/Download/michael.apk
termux-open /sdcard/Download/michael.apk
```
If blocked, allow installing unknown apps for the installer.

## Notes
- Demo mode uses test data and does not move real money.
- Stripe Issuing is the primary real connection for v1; real live settlement needs Stripe Issuing setup + Michael service config.
- Sideloaded APK updates are check-and-install (user confirms); silent background install is not supported without Play Store/MDM/device-owner.
