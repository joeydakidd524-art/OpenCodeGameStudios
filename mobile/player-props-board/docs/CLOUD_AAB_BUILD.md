# Building your Play App Bundle (.aab) without a computer

Play requires an **Android App Bundle** (`.aab`) for new apps. It cannot be
built on this phone (the Android SDK's host tools are desktop binaries), but
GitHub Actions can build it in the cloud — you only need your phone browser.

## One-time setup (phone browser)

1. **Push this repo to GitHub** (the workflow must exist on GitHub):
   from the Termux app on this device, run
   `git push origin master` (you’ll be asked for your GitHub username and a
   Personal Access Token — create one at
   github.com → Settings → Developer settings → Fine-grained tokens, with
   Contents: Read and write for this repo; paste it as the password when
   prompted. Don’t share the token with anyone, including in chats.)
2. **Add the signing secrets** — on github.com, open this repo →
   **Settings → Secrets and variables → Actions → New repository secret**,
   three times:
   - `UPLOAD_KEYSTORE_BASE64` → paste the entire contents of
     `congo-upload-keystore.b64.txt` (in your Download folder)
   - `UPLOAD_STORE_PASSWORD` → the password from `congo-upload-key.txt`
   - `UPLOAD_KEY_PASSWORD` → same password again
   (Optional: `UPLOAD_KEY_ALIAS` = `congo-upload`.)

   Your keystore was generated on-device and copied to **Download** as
   `congo-upload.jks` (+ `congo-upload-key.txt` with alias/password).
   **Back these up somewhere safe** (password manager / cloud drive).
   Losing the upload key means asking Play Support for a reset.
   Never commit the `.jks` file to git — it is git-ignored for this reason.

## Build the bundle (each release)

1. On github.com (phone browser) open this repo → **Actions** tab →
   **Build Android App Bundle (AAB)** → **Run workflow** → Run.
2. Wait for the run to go green (a few minutes), open it, and download the
   **`congo-app-release-aab`** artifact (a zip containing
   `app-release.aab`). Unzip it from your Downloads.
3. In **Play Console** (phone browser works): your app
   (`com.congoappdev.app`) → Release → create release → upload the `.aab` →
   submit for review.

Notes:

- The bundle’s `versionCode`/`versionName` come from
  `android/app/build.gradle`. Bump them before each Play release (and keep
  the sideload builder’s version in step). Play rejects uploads whose
  versionCode is not higher than the previous upload.
- Without the secrets above, the workflow still builds an **unsigned**
  bundle (named `app-release-unsigned.aab`) — Play will reject it. That’s
  only useful as a build smoke test.
- Building the bundle on the phone itself (Termux + Android SDK) isn’t
  practical: the SDK host tools are x86_64 desktop binaries that don’t run
  in this environment, which is why we hand-build sideload APKs here and
  bundles in CI.
- Alternatives if GitHub Actions is unavailable: Codemagic or Bitrise
  (connect the same GitHub repo, build the `bundleRelease` task — same
  signing secrets apply), a GitHub Codespace from your phone browser, or a
  freelance Android developer. Avoid random “APK-to-AAB converter” websites
  and never upload your keystore to one.
