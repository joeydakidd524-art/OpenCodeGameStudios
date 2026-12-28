# AgentPay Guard Mobile

Flutter shell for the AgentPay Guard mobile UI. The offline logic (spend
token verification, receipt/audit verification, and the payment proxy
client) lives in the pure Dart package at
`packages/agentpay-guard-mobile-dart/` and is imported via relative import
paths from the Flutter code.

Note: this scaffold cannot be built on this machine because Flutter does
not publish Linux ARM64 builds. Run the following on a Flutter-capable
machine:

    flutter pub get
    flutter analyze
    flutter run

The Dart logic package has its own tests; run `dart test` inside
`packages/agentpay-guard-mobile-dart/` on a Dart-capable machine.
