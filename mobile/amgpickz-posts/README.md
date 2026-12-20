# AMGPICKZ Posts

A tiny Android app (one WebView) that opens the drafts gallery written by
`tools/amgpickz-page-learner/breaking.py` at `Download/amgpickz-drafts/cards`.

- One tap from the home screen to the live gallery.
- **Notification** when a new post lands: instantly while the app is open
  (file watcher), and every 5 minutes in the background (alarm, re-armed on
  boot). Tap the notification to open the gallery.
- **Post to Facebook**: the caption goes to the clipboard and the card image
  opens in the Android share sheet (via the `AndroidPosts` JS bridge and a
  read-only `content://` provider for the card files).
- **Save image**: the card is saved to `Download/`.
- Needs *All files access* once, to read the drafts folder - the app shows a
  Grant button that opens the system settings on first launch.
- Needs *notification permission* once on Android 13+.

## Build (on this device)

```bash
sh build-device-apk.sh
# -> build-local/AMGPICKZ-Posts.apk, also copied to /sdcard/Download/AMGPICKZ-Posts.apk
```

Requires `aapt2`, `d8`, `zipalign`, `apksigner`, `javac`, `keytool` and an
`android.jar` (found under `~/android-sdk/platforms`, or set `ANDROID_JAR`).

## Install

1. In My Files, tap `/sdcard/Download/AMGPICKZ-Posts.apk` (allow installs from
   this source once).
2. Open **AMGPICKZ Posts** and grant file access when asked.
3. Long-press the launcher icon -> Add to Home screen if it is not pinned yet.
