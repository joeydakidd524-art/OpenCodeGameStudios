# AdMob integration (banner + interstitial on Oddsmaker)

AMGPICKZ has a complete AdMob integration wired for the **Play Store (Gradle/Capacitor) build**:
banner ads while the Oddsmaker tab is open, and an interstitial at a natural break
(leaving Oddsmaker after real browsing, frequency-capped in JS).

## What is implemented

- **Native AdMobManager** (`android/app/src/main/java/com/amgpickzappdev/app/AdMobManager.java`)
  - `MobileAds.initialize` + UMP consent update/form (EEA/UK) at app start
  - Anchored adaptive **banner** pinned to the bottom of MainActivity; the WebView gets a
    bottom margin while the banner is visible so the in-app bottom nav is never covered
  - **Interstitial** preloaded silently; shown only via `adsShowInterstitial()`
- **Bridge** (`CongoNative` in MainActivity): `adsSetBannerVisible(unitId, visible)`,
  `adsLoadInterstitial(unitId)`, `adsShowInterstitial()`
- **JS policy** (`www/index.html`, ADMOB block): banner shows exactly while Oddsmaker is open;
  interstitial only after ≥20s dwell in Oddsmaker, at most once per visit and at most
  once per 3 minutes (`pb_ad_last_interstitial`)
- **Gradle**: `implementation 'com.google.android.gms:play-services-ads:23.6.0'` in
  `android/app/build.gradle`; manifest carries the AdMob APPLICATION_ID meta-data
- **Sideload APK**: compiles a no-op stub of AdMobManager (the Ads AAR tree — 10+ artifacts
  plus resource/manifest merging — cannot be hand-linked safely with the on-device
  javac/d8/aapt2 pipeline, and a broken merge would crash the shipped app). JS calls are
  guarded, so the sideload runs identically with ads silently disabled.

## Test ad units (current defaults — safe to ship/test with)

Google's official test units are in place, so internal testing shows test ads and never
risks account validity:

| Slot | ID |
|---|---|
| App ID (manifest meta-data) | `ca-app-pub-6561268823734922~9905428996` |
| Banner unit (JS `ADMOB_BANNER_UNIT`) | `ca-app-pub-6561268823734922/3668012063` |
| Interstitial unit (JS `ADMOB_INTERSTITIAL_UNIT`) | `ca-app-pub-6561268823734922/8657769818` |

Real AMGPICKZ units are configured as of build 273 (created in AdMob on 2026-12-17). While
testing, register the phone as a test device in AdMob instead of tapping live ads.

## Owner checklist before earning revenue

1. Create an AdMob account; register the app (`com.congoappdev.app`) on AdMob.
2. Create a **Banner** ad unit and an **Interstitial** ad unit.
3. Paste the real IDs:
   - App ID → `APPLICATION_ID` meta-data in BOTH `android/app/src/main/AndroidManifest.xml`
     and the manifest heredoc in `build-device-apk.sh`
   - Banner/interstitial units → `ADMOB_BANNER_UNIT` / `ADMOB_INTERSTITIAL_UNIT` in `www/index.html`
   - Re-sign `updates.json` after any `www/index.html` change (existing workflow)
4. Publish a **hosted privacy policy URL** (required by Play + AdMob; must disclose
   AdMob data collection: advertising ID, device/IP, ad interactions). Already hosted:
   `https://joeydakidd524-art.github.io/OpenCodeGameStudios/privacy.html`
   (source: `www/privacy.html`) - enter it in AdMob app settings and Play Console.
5. In Play Console: complete the **ads declaration** ("contains ads") and the
   **Data Safety** section (AdMob collects device/advertising IDs for ads/analytics).
   Prepared answers: `docs/PLAY_CONSOLE_FORMS.md`.
6. Keep the app's 18+ positioning: gambling-related content must be declared
   accordingly in Play Console content rating; AdMob may serve restricted gambling
   creatives only to eligible adult traffic — do not enable "Google ads for kids/families".
7. Build the `.aab` with desktop Android Studio (existing Play workflow) — the Gradle
   build is what actually links the Ads SDK and earns revenue. Verify with an internal
   testing track first (test ads appear until real unit IDs are swapped in).

## Notes

- Never click your own live ads; use test units/internal test devices ad inspector while testing.
- Revenue only starts after step 3 + a production Play release of the Gradle build.

## Mediation, placements and rewarded ads

**Mediation.** `app/build.gradle` includes the AdMob adapters for Unity Ads,
AppLovin and Meta plus each network's SDK (the adapters declare their SDK as
compile-only, so the SDK versions must match the adapter versions). To turn
mediation on: AdMob console -> Mediation -> create a mediation group, add the
three ad sources, and map them to the ad units. Fill rate below ~95% during
games is the signal that mediation is needed.

**Placements.** Every surface has its own AdMob unit so eCPM/RPM can be read
per placement instead of blended. The units live in `AD_UNITS` in
`www/index.html` and can be overridden in the field without a build:

```js
localStorage.pb_ad_config = JSON.stringify({
  banner: "ca-app-pub-.../...",
  interstitial: "ca-app-pub-.../...",
  rewarded: "ca-app-pub-.../...",
  minDwellMs: 20000,
  minGapMs: 180000
});
```

**Rewarded ads.** The native bridge exposes `adsShowRewarded(unitId, rewardKey)`
(`AdMobManager.showRewarded`). When - and only when - the user earns the reward,
the app calls `window.__congoReward(rewardKey)`. The first reward is
`streak`: it buys a streak shield that forgives one future Oracle miss
(shields only cover misses that settle after they were bought).

**app-ads.txt.** `www/app-ads.txt` contains the AdMob line
(`google.com, pub-6561268823734922, DIRECT, ...`). AdMob crawls it at the ROOT
of the developer website domain - this Pages site serves it under
`/OpenCodeGameStudios/`, so it must also be published at
`https://joeydakidd524-art.github.io/app-ads.txt` (the user-site repo) or on a
custom domain for the verification to pass.
