# Play launch checklist (compliance)

Status against build 195 / v3.188+. Owner steps marked **[Console]** must be done
in Play Console / AdMob behind your paid developer account.

## In-app measures already implemented
- [x] 18+ age gate before Oddsmaker (remembered on-device; Exit leaves the tab closed)
- [x] Chat UGC controls: on-device profanity/link/spam bomb filter, per-message ··· message menu
      (Report hides that message locally + sends a report relay event; Block hides that user locally),
      Blocked-users list with Unblock in Profile, chat conduct rules in Terms
- [x] Trademark/non-affiliation disclaimer on Oddsmaker; stats-only disclaimers;
      “AMGPICKZ never places bets or moves money” statements
- [x] Account/data deletion: Profile → **Erase my local data** (double-tap confirm,
      wipes all `pb_*`/`props*` storage and reloads to a fresh gate); auth-gate erase too
- [x] No bookmaker/social passwords, bets, or balances collected; masked emails with reveal toggle
- [x] Cleartext off, backups off, signed fail-closed updates, WebView lockdown (see security docs)
- [x] targetSdk 36 (≥ Play minimum; platform 37 does not exist yet), 64-bit AAB built in CI
- [x] Play installs hide money features (balance/shop/marketplace/tips/send-money)
      and the remote payload updater via a runtime `isPlayInstall()` check
      (installer = com.android.vending); sideload builds keep them

## [Console] steps before production release
1. **Privacy policy URL**: host `docs/PRIVACY_POLICY.md` publicly, paste URL in Play Console.
2. **Ads declaration**: declare “Contains ads” (AdMob is in the Play build). Replace
   Real AMGPICKZ ad units are already configured (docs/ADMOB.md); register test devices in AdMob
   instead of tapping live ads while testing.
3. **Data Safety form** — declare per the inventory below.
4. **Content rating**: complete the questionnaire honestly — gambling references
   (links to real-money sportsbooks/prediction markets), user messaging/chat,
   ads → expect an Adults/18+ rating. Target audience: 18+. Do **not** target Families.
5. **Gambling declarations**: in Play Console’s gambling/ads declarations, declare
   the app’s relationship accurately (information + linking to licensed operators;
   no wagering inside AMGPICKZ) and only release in countries where you comply with
   local advertising/licensing rules for gambling-related content. If Play requests
   gambling licences, provide the operators’ licensing context as directed in Console —
   if a region requires app-level licensing you don’t hold, exclude that region.
6. **App access (reviewer instructions)**: no server account exists — reviewers can
   create any local username/password at the first gate (3–15 chars, password ≥6).
   Chat works without further setup. Bookmaker pages may geo-block the reviewer’s
   region; Odds linking features should be assessed from the listing screenshots/terms.
7. **Store listing**: feature graphic/icons are original AMGPICKZ artwork; do not use
   bookmaker/league logos in listing screenshots in a way that implies endorsement.
   Keep the 18+ and “stats only, not a sportsbook” disclosures in the short/full description.

## Data Safety inventory (from code audit)
| Data | Collected | Shared | Purpose | Notes |
|---|---|---|---|---|
| Username + password hash, recovery contact (opt.) | On-device only | No | App functionality | Salted SHA-256 on device; never sent to AMGPICKZ servers (none exist) |
| Chat messages, username, reactions, random device ID | Yes | Yes — public relay (ntfy.sh) + other room users | App functionality / UGC | Treat as public by design; filtered pre-send |
| Precise/coarse location | Only if user allows inside a book page | The bookmaker site that requested it | Legal geo-check by that site | AMGPICKZ collects/stores none |
| Advertising ID + ad interaction (Play build) | Yes (AdMob SDK) | Google AdMob | Ads | Sideload build: none. UMP consent where required |
| Bookmaker username/email entered in Oddsmaker | On-device only | No (masked in UI) | Linking convenience | Never the book password/bet/balance |
| Profile photo + favorites + purchases | On-device only | No | App functionality | Photo filtered/resized on-device |

## Residual risks to be aware of (owner decision)
- **Worldwide chat via a public relay** is the largest review risk: controls above
  (filter + report/block + terms) mirror Play’s UGC expectations, but relay content
  is not centrally moderated by AMGPICKZ. Be prepared to respond to reviewer questions
  with the report/block/filter description.
- **“OKC Thunder” shop item name** references a team name. It is nominative/descriptive
  and covered by the trademark disclaimer, but renaming to a generic storm name would
  remove all doubt.
- **ESPN-sourced headlines/photos** are displayed via ESPN’s public endpoints with
  stories opened in the in-app reader; keep attribution and don’t scrape/republish
  full articles.
- **Bot challenges** (FanDuel press-&-hold, theScore Cloudflare) can intermittently
  block WebView sessions depending on IP reputation/WebView version — ensure the
  listing/review notes mention the in-app browser and the Mobile/Desktop toggle.
- This checklist is engineering guidance, not legal advice. For gambling-advertising
  and licensing questions in launch countries, consult qualified counsel.
