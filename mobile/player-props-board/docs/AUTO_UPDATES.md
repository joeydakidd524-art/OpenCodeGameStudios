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

## Play Store note
For a Play submission, consider shipping with remote payload fetching
disabled (the downloadable-code policy is aimed at executable code; JS/CSS
payloads serviced from your own repo are the usual gray zone — talk to the
Play policy text at submission time). The bundled `index.html` keeps the app
fully functional offline either way.
