# Getting paid by AdMob

AdMob pays out through Google Payments. Everything here happens on
admob.google.com / payments.google.com - none of it is in the app.

## Before the money

| Step | Where | When |
|---|---|---|
| AdMob account + app registered | admob.google.com | done (app `com.congoappdev.app`) |
| Real banner/interstitial units | AdMob → Apps → ad units | done (see docs/ADMOB.md) |
| Payment profile (name + address exactly as on your bank) | AdMob → Payments | required |
| Payment method (bank account or wire) | Payments → Payment settings | required |
| Tax info (W-9 for US, W-8BEN otherwise) | Payments → Tax info | required - payments are held without it |
| Identity verification | triggered at ~$10 | required |
| Address PIN by mail | triggered at ~$10 | required - it takes weeks, start early |

## Thresholds and timing

- **$10 verification threshold** - Google starts verifying identity / mailing the PIN.
- **$100 payment threshold** - a payment is issued only for a month whose finalized
  balance reaches it; anything under rolls into the next month.
- Earnings finalize on the **3rd** of the following month; payments go out around the **21st**.
- Payments can be held for: missing tax info, unverified identity/address,
  no payment method, or a self-imposed hold.

## Ads only run in the Play build

The sideload APK ships a no-op ad stub on purpose (docs/ADMOB.md).
Revenue therefore requires the **Play Store release** of the Gradle build.

## Rules that protect the account

- Never tap your own live ads - register the phone as a test device in AdMob.
- Keep the app-ads.txt current: `https://joeydakidd524-art.github.io/OpenCodeGameStudios/app-ads.txt`
  (already deployed) and set that site as the developer website in AdMob.
- Don't place ads where they cover content or the navigation (the banner already
  reserves space for the bottom nav).
- 18+ / gambling-adjacent content can limit serving - keep the app's declarations
  consistent with the Play Console content rating.
