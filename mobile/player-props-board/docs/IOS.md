# Running AMGPICKZ on iPhone

Two paths: the PWA (works today, nothing to build) and a native iOS app
(needs a Mac and an Apple account).

## A. PWA - install from Safari today

1. Open https://joeydakidd524-art.github.io/OpenCodeGameStudios/ in **Safari**.
2. Share -> **Add to Home Screen**.
3. Launch it from the home screen icon - it runs standalone (the
   `apple-mobile-web-app-*` meta tags and touch icon are already in place).

Works: the board, cards, chat, trades, ranked, the Oracle (the AI answer needs
the user's own key), the relay connection, market names in every language,
and the safe-area layout (iOS reports `env(safe-area-inset-*)` natively; the
page reads the CSS variables with that fallback).

Doesn't work on iOS PWA (Android-native features, all guarded so the UI stays
clean instead of showing dead buttons):
- AdMob banner / interstitial ads and the premium ad rewards.
- The in-app APK updater (it only appears when the native bridge reports a
  version).
- Native helpers: the mini stream player, installed-apps handoff, sharing to
  other apps.
- Voice notes depend on Safari's MediaRecorder support for the user's iOS
  version.

## B. Native iOS app (Capacitor)

Requirements: a **Mac with Xcode** (iOS builds cannot be produced on Android
or Linux), and an **Apple account**.

- Free Apple account: run on your own iPhone, 7-day signature expiry.
- Apple Developer Program (99 USD/year): TestFlight and the App Store.

On the Mac, from `mobile/player-props-board`:

```bash
npm install
npx cap add ios      # generates ios/ (already has @capacitor/ios installed)
npx cap sync ios
open ios/App/App.xcworkspace
```

Then in Xcode: set the team/signing, the bundle id (default
`com.congoappdev.app`), the app icons and launch screen, and run on a device.

Still missing for a store-ready iOS build (Android-specific today):
- AdMob for iOS (unit IDs, Info.plist keys) - the ads bridge is a no-op
  without it, no crash.
- Native equivalents for the mini stream player and installed-apps handoff.
- App Store screenshots, privacy answers (Data safety is Play-only; Apple has
  its own privacy form) and a review pass.

## Prepared for the Xcode project

- `store-assets/ios/AppIcon.appiconset/` - the 1024 app icon (opaque, generated
  from the Android icon) with its `Contents.json`.
- `store-assets/ios/LaunchImage.imageset/` - the 2732 launch image on the app
  background, with `Contents.json`.
- `docs/templates/AdsPlugin.swift` - the iOS twin of the Android ads bridge
  (`adsSetBannerVisible`, `adsLoadInterstitial`, `adsShowInterstitial`,
  `adsShowRewarded`). It registers as `CongoNative`, so the web app does not
  change; drop it into `ios/App/App/` on the Mac, add the Google Mobile Ads
  package, and set the iOS ad unit ids (the Android ids do not work on iOS).

## What not to do

Don't try to install the Android APK on an iPhone - it cannot run, and the
in-app updater is deliberately hidden there.
