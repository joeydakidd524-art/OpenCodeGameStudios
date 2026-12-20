# AMGPICKZ Privacy Policy (hosting draft)

> Hosted copy: **https://joeydakidd524-art.github.io/OpenCodeGameStudios/privacy.html**
> (deployed from `www/privacy.html` by the Pages workflow). Paste that URL into
> Play Console (Privacy policy) and AdMob. Keep `www/privacy.html` in sync with
> this file. Last reviewed against the app code for build 270.

AMGPICKZ is a sports statistics app. **We operate no account server and collect no
personal data on our own servers.** Your account (username + password) exists only
on your device.

## What stays on your device only

- Username, salted password hash (never the password itself), optional saved-login
  token (only if you tick “Save my username & password”), optional recovery
  email/phone **if you choose to save one**, profile picture (safety-filtered and
  resized on-device), favorites, purchases/badges, chat history (last 50 messages
  per room), language and age-confirmation choices.
- Erasing the app, clearing its storage, or using **Profile → Erase my local data**
  permanently deletes all of the above. There is nothing to recover from us because
  we never received it.

## What leaves your device, and why

- **Live chat (worldwide rooms):** messages, your chosen username, a random
  per-device ID used for presence/reactions/blocking, and emoji reactions are sent
  through a public relay (ntfy.envs.net) so other AMGPICKZ users in the same room can
  see them in real time. **Treat chat as public — never post personal information.**
  Profanity/link/spam content is filtered on-device before sending. Photos shared
  in chat are resized and screened for inappropriate content on your device before
  upload; approved photos are stored on the same relay and expire after about 3
  hours. Tap ··· on any message to report it or block that user on your device.
- **Sports data:** the app fetches public, read-only data from ESPN APIs (scores,
  schedules, rosters, news, injuries). No personal data is sent; standard HTTPS
  request metadata (such as IP address) is visible to ESPN as with any web request.
- **News/live articles and bookmaker sign-in:** tapping a story or a bookmaker opens
  that publisher/bookmaker’s own page inside the app’s built-in browser. Sign-in
  happens on their page; **AMGPICKZ never asks for or stores your bookmaker/social
  passwords, bets, balances, or payment details.** Sessions/cookies for those sites
  are held by the built-in browser on your device.
- **Location (only inside bookmaker pages):** if a bookmaker page requests your
  location for its legal geo-check, you choose whether to allow it. AMGPICKZ itself
  does not collect or store location.
- **Payments (Premium Shop):** checkout is handled by our payment provider’s secure
  hosted page. Card/payment details go to the provider, never to AMGPICKZ.
- **Advertising (Play Store build only):** the Play build integrates Google AdMob.
  AdMob may collect and share the advertising ID and ad-interaction/device data as
  described in Google’s policies (policies.google.com/privacy). The sideload build
  contains no ad SDK calls. Consent (UMP) is requested where required.

## What we never do

- No tracking for cross-app profiles, no sale or sharing of personal data for
  marketing, no ads in the sideload build, no bookmaker passwords/bets/balances
  collection, no server-side accounts.

## Children

AMGPICKZ is an 18+ sports statistics app (it can open licensed sportsbook or
prediction-market pages for optional account features in the sideload build).
It is not directed at children.

## Contact

Questions: contact the app developer via the store listing contact email.
