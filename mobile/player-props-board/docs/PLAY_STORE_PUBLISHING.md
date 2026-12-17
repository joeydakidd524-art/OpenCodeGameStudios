# Publishing checklist — Player Props Board on Google Play (2026 rules)

Verified rules summary (Dec 2026): New apps must be a signed **Android App Bundle
(.aab)**, **target API 36+** (from Aug 31, 2026 — this project generates
targetSdk 37, which satisfies it; if your Android Studio only has SDK 36
installed, set `compileSdkVersion`/`targetSdkVersion` to 36 in
`android/variables.gradle`), pass a **Data Safety** section + **privacy policy
URL**, complete the **content rating** questionnaire, and — for **new personal
developer accounts** — pass a **closed test: ≥12 opted-in testers for 14+
continuous days** (recruit ~15 to buffer dropouts; testers must stay opted in)
before applying for production access.

> ⚠️ The AAB can only be built on a desktop with Android Studio + Android SDK.
> It cannot be built on the Android phone this project was authored on
> (no Android SDK available there). Budget ~30–60 min on a PC/Mac/Linux box.

## 0. Before you build (one-time decisions)
- [ ] **App ID is forever.** `com.congoappdev.app` is set in
      `capacitor.config.json` and must match the package you upload — you
      cannot change the app ID after first upload.
- [ ] Replace contact email placeholders in `docs/PRIVACY_POLICY.md` and Title/Contact in `docs/STORE_LISTING.md`.
- [ ] Host the privacy policy: push this repo (or just that file) to GitHub Pages
      and use the `https://…github.io/…/PRIVACY_POLICY.html` URL in Console.
      Dead/placeholder URLs are a common rejection cause.

## 1. Google Play developer account
- [ ] play.google.com/console — pay the **$25 one-time** registration fee.
- [ ] Complete identity/verification steps (personal accounts: ID verification).
- [ ] Note: a brand-new personal account also needs the closed-test gate (step 5).

## 2. Build the signed AAB (desktop)
Prereqs: Node 22+, Android Studio (bundled JDK 17+), Android SDK Platform 36/37.

```bash
cd mobile/player-props-board
pnpm install
npx cap sync android
npx cap open android        # opens Android Studio
```

In Android Studio: **Build → Generate Signed App Bundle / APK → Android App
Bundle** → Create new keystore (save it + passwords somewhere safe and
offline — losing the upload key means a painful reset via Play support;
Play App Signing then manages the final app-signing key at Google).
Output: `android/app/build/outputs/bundle/release/app-release.aab`.

Smoke-test first via **Build → Build APK(s)** and install on a real phone:
verify boards load, filters work, off-season tabs show, no blank WebView.

## 3. Create the app in Play Console
- App name, language, app/game, free, declarations → create.
- **Store listing:** paste from `docs/STORE_LISTING.md`; upload `store-assets/icon-512.png`,
  `feature-graphic-1024x500.png`, and ≥2 phone screenshots (1080×1920+).
- **Category:** Sports. **Target audience:** 18+ (see gambling positioning below).

## 4. Policy forms (fill honestly, copy from PRIVACY_POLICY.md)
- **Privacy policy URL:** hosted URL from step 0.
- **Data Safety:** copy the inventory from `PLAY_LAUNCH_CHECKLIST.md`:
  - Chat messages + username + random device ID: collected and shared with the
    public relay and other room users (User content → Messages).
  - Advertising ID + ad interactions (AdMob, Play build): collected and shared with Google.
  - Local-only data (password hash, recovery contact, favorites, purchases,
    bookmaker usernames, profile photo): not collected - never leaves the device.
  - Encrypted in transit: **Yes** (HTTPS only). Data deletion: in-app
    Profile → Erase my local data.
- **Content rating (IARC questionnaire):** answer truthfully - user-generated
  chat, ads, and gambling references (informational odds only, no wagering)
  will likely land at an Adults/18+ rating. Target audience: 18+, never Families.
- **Ads declaration:** "Contains ads". Replace the Google TEST ad IDs
  (`AndroidManifest.xml` APPLICATION_ID and `ADMOB_*_UNIT` in `www/index.html`)
  with real AdMob IDs before production; keep test IDs for internal testing.

### Gambling-policy positioning (important)
This app is positioned as an **educational sports-statistics** app:
it does **not** offer real-money gambling, place bets, provide sportsbook
odds (lines shown are players' own prior averages, explicitly labelled as
non-book lines in-app and in the listing), link/affiliate to sportsbooks,
and shows **no gambling ads**. Keep it that way — gambling ads inside a
sports-tracking/companion app are specifically prohibited, and real-money
gambling apps need separate licensing/approval in limited countries.
If a reviewer asks, the in-app disclaimer + listing fine print are the evidence.
Also respect the **minimum-functionality** policy: this is not a bare website
wrapper (aggregation engine is in-app, caches data on-device, works from the
installed bundle) — if challenged, say so with the smoke-test screenshots.

### Play vs sideload build behavior
The same web payload ships everywhere; at runtime the app checks whether it was
installed by Google Play (`CongoNative.isPlayInstall()` → installer
`com.android.vending`). In Play installs it hides the money features (balance,
Premium Shop, marketplace, tip jar, send-money) and disables the remote payload
updater, because Play requires its own billing for digital goods and prohibits
downloading executable code. Sideload installs keep both. Keep the AdMob
disclosures in sync with this split.

## 5. Closed test (new personal accounts) — 14 days
- Release track: **Testing → Closed testing** → create release with your AAB,
  add testers (Google Groups or email list, aim 15–20 invited, ≥12 must stay opted in continuously).
- Send testers the opt-in link; remind them to actually open the app.
- After 14 continuous days at ≥12 opted-in, apply for **production access**
  (3-part form: about your app, testing evidence, policy compliance). Review ~7 days.

## 6. Production release
- Production track → create release → upload same/signed newer AAB →
  release notes e.g. `1.0.0 — Last-5 over/under boards for NBA/NFL/NCAA/NHL; WNBA & MLB off-season tabs.`
- Rollout: start staged (e.g. 20%) if available, monitor Android vitals
  (crashes/ANRs must stay clean or production access can be revoked).

## 7. After launch
- Watch Console vs. crashes; reply to reviews; update ESPN window logic yearly
  (season calendars change; `www/index.html` is the only file to edit — re-run `npx cap sync` and bump `versionCode`/`versionName` in `android/app/build.gradle` for each upload).
