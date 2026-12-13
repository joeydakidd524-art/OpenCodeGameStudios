# LIVE DATA — Android app (Capacitor)

Mobile (Android / Google Play) version of the last-5-games over/under board in
`tools/player-props-app/index.html`. The heavy lifting (fetching ESPN boxscores,
aggregating per-player last-5 hit rates) is the in-app web code in `www/`;
Capacitor wraps it as a native Android app.

## Structure
- `www/index.html` — the whole app (single file, live ESPN data, on-device cache)
- `android/` — generated Capacitor Android project (Gradle wrapper included)
- `capacitor.config.json` — appId `com.playerpropsboard.app` (**change before first upload**), appName, webDir
- `store-assets/` — generated 512 icon + 1024×500 feature graphic
- `docs/PRIVACY_POLICY.md` — host this (GitHub Pages) and use the URL in Play Console
- `docs/STORE_LISTING.md` — listing copy (title, short/full description)
- `docs/PLAY_STORE_PUBLISHING.md` — full 2026 publishing checklist (AAB, API 36+, closed test, Data Safety, gambling positioning)

## Build (desktop required)
```bash
pnpm install
npx cap sync android
npx cap open android     # Android Studio → Build → Generate Signed App Bundle
```
See `docs/PLAY_STORE_PUBLISHING.md` for keystore, target-API, testing-track and
review steps. The signed `.aab` cannot be produced on an Android phone
(no Android SDK); everything else in this folder is build-ready.

## Updating the web app
Edit `www/index.html`, run `npx cap sync android`, bump `versionCode` /
`versionName` in `android/app/build.gradle`, rebuild the AAB.

## Honest limitations
- Lines are each player's prior-average proxy, **not sportsbook odds** (labelled in-app).
- NCAA boards cover AP/CFP Top-25 programs (full D1/FBS boxscore pulls are infeasible client-side).
- Screenshots must be captured on a device/emulator after first build.
