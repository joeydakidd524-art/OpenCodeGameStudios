# Play Console forms - prepared answers (AMGPICKZ)

Paste-ready answers for the Play Console "App content" and store-listing forms.
Derived from the code (build 270) and `docs/PRIVACY_POLICY.md`. Items marked
**CONFIRM** depend on choices only the owner can make in the console.

## 1. Privacy policy

- URL: **https://joeydakidd524-art.github.io/OpenCodeGameStudios/privacy.html**
- Hosted from `www/privacy.html` (deployed by the Pages workflow). Keep it in sync with
  `docs/PRIVACY_POLICY.md`.

## 2. Ads declaration

- **Yes, contains ads** (Google AdMob banner + interstitial in the Play build).
- The sideload build contains no ad SDK, but the declaration applies to the published
  Play build, so answer **Yes**.

## 3. Content rating (IARC questionnaire)

Key answers for this app:

| Question area | Answer |
|---|---|
| References to real gambling / betting | **Yes** - sports-betting stats and links to real-money sportsbooks (Oddsmaker) |
| Simulated gambling | **No** (the app never places bets or moves money) |
| User-generated content / chat | **Yes** - live chat with text and shared photos |
| Users can share location | **No** (location is only forwarded inside bookmaker pages, on request) |
| Violence, drugs, sexual content | No (chat has profanity filtering and photo screening) |
| Age gate present | Yes (18+ gate before Oddsmaker) |

Expected result: **Adults only (18+)** or **Mature 17+** depending on the gambling
answers - CONFIRM in the questionnaire preview. Do not request a family-friendly rating.

## 4. Data safety

Data leaving the device (see privacy policy): chat content over the ntfy.sh relay,
a random per-device ID, and AdMob advertising data. No account server exists.

| Data type | Collected | Shared | Purposes |
|---|---|---|---|
| Messages (chat text, replies) | Yes | No | App functionality |
| Photos or videos (photos shared in chat) | Yes | No | App functionality |
| User IDs (chosen chat username) | Yes | No | App functionality |
| Device or other IDs (random device ID; AdMob advertising ID) | Yes | **Yes - Google AdMob** | App functionality, Advertising or marketing |
| App interactions (ad interactions via AdMob) | Yes | Yes - Google AdMob | Advertising or marketing |

Additional answers:

- **Encrypted in transit:** Yes (HTTPS/WSS).
- **Optional:** chat messages, photos and username are optional (chat is optional);
  ad-related IDs are not optional in the Play build.
- **Deletion request:** Yes - in-app **Profile → Erase my local data**, and relay
  content expires automatically (chat cache ~12h, photos ~3h). Use the privacy
  policy URL as the deletion instructions link.
- **Not collected:** precise/approximate location by the app itself, contacts,
  email/phone (only stored locally if the user saves a recovery contact), payment
  card details (handled by the payment provider), browsing history, health data.
  **CONFIRM** approximate location: the AdMob SDK may derive coarse location from
  IP - follow Google's official Data safety guidance for the Mobile Ads SDK.

## 5. Other "App content" declarations

- **Target audience:** 18+ only (do not select child age groups).
- **App access:** no login required to review - a local profile (name + optional
  password) is created on-device; chat needs no account. Provide review notes:
  "No server account needed. Pick any name to use the app."
- **Location permissions:** declared for bookmaker geo-checks inside the in-app
  browser only. Explain this in the permission declaration.
- **Financial features:** declare the gambling-related content (sports betting
  stats/links). Money features (badges, tips, marketplace, balance) must follow
  Play's payments policy - the Play build gates these (see the compliance-gating
  work in `MainActivity`/`index.html`); CONFIRM the final gating before uploading.
- **News app:** No (category: Sports).
- **Government app:** No.

## 6. AdMob side (after creating real units)

See `docs/ADMOB.md` for the exact IDs to replace. The privacy URL above must also
be entered in AdMob (app settings).
