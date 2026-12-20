# Auto-updates — chat → app tie-in

Goal: when the user asks for a change "here" (in the OpenCode/Antigem chat),
the change lands in the installed phone app with **no APK reinstall**.

## How it works
1. `www/index.html` is a tiny bootstrapper. On launch it checks
   `localStorage` for a cached remote payload (`pb_remote_html` /
   `pb_remote_build`). If that build is newer than the bundled build, it
   `document.write`s the cached payload; otherwise it writes the bundled
   `www/index.html`.
2. `www/index.html` (the full app) carries `const APP_BUILD = N;` and, on load,
   fetches the manifest at
   `https://raw.githubusercontent.com/striderZA/OpenCodeGameStudios/master/mobile/player-props-board/updates.json`.
   If `manifest.build > APP_BUILD`, it downloads `manifest.url`, verifies the
   payload contains `APP_BUILD = <build>`, caches it in localStorage, and
   reloads through the bootstrapper. Offline/fetch failure = keep running the
   cached/bundled version silently.
3. The APK therefore only changes when native code (MainActivity, icons,
   permissions) changes. All HTML/CSS/JS/theme/content updates flow remotely.

## Storage origin (do not change)

The WebView serves the bundled app from `https://joeydakidd524-art.github.io`
(`server.hostname` in `capacitor.config.json`, `androidScheme: https`) rather
than the default `https://localhost`. Web storage is per-origin: this hostname
is the identity of every `pb_*` localStorage key (profile, chat history, cards,
favorites). It was pinned to the old GitHub Pages origin when the app stopped
loading the remote site, so existing installs kept their data - and it must
never change again. Changing it (or the repo/owner in the hostname) wipes the
user's visible data on the next install.

## Publishing an update (agent workflow, from chat)
1. Edit `www/index.html` (the payload — NOT `www/index.html`, and not the
   standalone snapshot in `tools/player-props-app/`).
2. Bump `APP_BUILD` in `index.html` **and** `build` in `updates.json` to the
   same new integer. Optionally update `version`/`notes`.
3. `git add www/index.html updates.json && git commit && git push`.
4. Verify: `curl https://raw.githubusercontent.com/striderZA/OpenCodeGameStudios/master/mobile/player-props-board/updates.json`
5. Tell the user: "open the app — it will update itself on launch."
   (No APK, no tap-Install. If the app is already open, force-close/reopen.)

## One-time blocker (2026-12-13)
The device's git has no GitHub credentials (`gh auth status`: not logged in,
no credential helper, no SSH key), so the first push failed with
"could not read Username". Fix once, permanently:

```sh
gh auth login          # github.com → HTTPS → browser flow
gh auth setup-git      # let git use the gh token
```

After that, chat-requested updates can be pushed by the agent directly.
Until the first successful push, the local commit exists on `master` but the
manifest URL serves the previous/absent state — the app simply keeps using
its bundled payload, so nothing breaks.

## Security (signed updates, build 128+)

Remote payloads are accepted **only** when all of these hold (fail-closed —
any failure keeps the bundled app):

1. `updates.json.url` exactly equals the pinned payload URL
   (`raw.githubusercontent.com/striderZA/OpenCodeGameStudios/master/mobile/player-props-board/www/index.html`)
2. SHA-256 of the fetched HTML equals `updates.json.sha256`
3. ECDSA-P256 signature over `"<build>\n<url>\n<sha256>"` verifies against the
   public key embedded in `www/index.html` (bootstrapper/updater)

Signing (required after **every** `www/index.html` change, including build bumps):

```sh
node mobile/player-props-board/sign-update.mjs
```

The private key lives outside the repo at `~/.congo-update-signing.pem`
(override with `AMGPICKZ_SIGN_KEY`). **Never commit it.** If it is lost, remote
updates stop verifying until a new public key is shipped in an APK update;
the bundled app keeps working either way. Verified payloads are cached under
`pb_remote_html_v2` / `pb_remote_build_v2`; legacy unsigned cache keys are
deleted on sight.

## Play Store note
For a Play submission, consider shipping with remote payload fetching
disabled (the downloadable-code policy is aimed at executable code; JS/CSS
payloads serviced from your own repo are the usual gray zone — talk to the
Play policy text at submission time). The bundled `index.html` keeps the app
fully functional offline either way.
