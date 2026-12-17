# Android App Template

Minimal Gradle Android app that builds **on this device** (Termux/aarch64), verified with
AGP 8.7.3, Gradle 8.9 and `compileSdk 34`.

## Requirements

- Java 17+ (Java 21 installed here)
- Android SDK at `$HOME/android-sdk` (`ANDROID_HOME` is exported in `~/.zshrc`)
  - `platforms;android-34`, `build-tools;34.0.0`
- Termux-native `aapt2` (installed as a Termux package)

Google's `build-tools` binaries are x86_64-only on Linux, so `gradle.properties`
points AGP at Termux's native aapt2:

```properties
android.aapt2FromMavenOverride=/data/user/0/ai.antigem/files/usr/bin/aapt2
```

Remove that line when building on a desktop machine with a real Android SDK.

## Quick start

```sh
cp -r templates/android-app ~/my-new-app
cd ~/my-new-app
./init.sh com.yourorg.myapp "My App"          # rename package + app label
printf 'sdk.dir=%s\n' "$HOME/android-sdk" > local.properties
./gradlew assembleDebug                       # APK in app/build/outputs/apk/debug/
```

`local.properties` is gitignored and machine-specific; with `ANDROID_HOME` set
you can skip it.

Install the APK on this device:

```sh
adb install -r app/build/outputs/apk/debug/app-debug.apk   # Termux adb, not SDK platform-tools
```

or open the APK file from a file manager.

## Layout

```text
android-app/
├── init.sh                     # package/app-name renamer
├── settings.gradle             # repos + :app module
├── build.gradle                # AGP version
├── gradle.properties           # aapt2 override (Termux)
├── gradlew, gradle/wrapper/    # Gradle 8.9 wrapper
└── app/
    ├── build.gradle            # namespace, SDK levels, build types
    └── src/main/
        ├── AndroidManifest.xml
        ├── java/com/example/template/MainActivity.java
        └── res/values/strings.xml
```

## Notes

- Debug builds are signed automatically with the debug keystore.
- For Play Store releases, add a `signingConfigs.release` block fed by environment
  variables or `local.properties`, then `./gradlew bundleRelease`.
- Bump `compileSdk`/`targetSdk` after installing newer platforms with
  `sdkmanager "platforms;android-XX"`.
- `sdkmanager` lives at `$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager`.
- The emulator cannot run in this environment (x86_64 + KVM required).
