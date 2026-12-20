#!/bin/sh
# Build the sideloadable "AMGPICKZ Posts" APK on this Android device
# (aapt2/d8/zipalign/apksigner come from the local Termux toolchain).
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

ANDROID_JAR="${ANDROID_JAR:-}"
if [ -z "$ANDROID_JAR" ]; then
  for j in "$HOME"/android-sdk/platforms/android-3*/android.jar \
           /data/user/0/ai.antigem/files/usr/tmp/android-sdk/sdk/platforms/android-3*/android.jar; do
    [ -f "$j" ] && ANDROID_JAR="$j" && break
  done
fi
[ -n "${ANDROID_JAR:-}" ] && [ -f "$ANDROID_JAR" ] || {
  echo "android.jar not found - set ANDROID_JAR" >&2
  exit 1
}

OUT_DIR="$ROOT/build-local"
mkdir -p "$OUT_DIR" "$WORK/classes" "$WORK/dex" "$WORK/gen"

aapt2 compile --dir "$ROOT/res" -o "$WORK/res.zip"
aapt2 link -o "$WORK/app-unsigned.apk" --version-code 3 --version-name 1.2 \
  -I "$ANDROID_JAR" --manifest "$ROOT/AndroidManifest.xml" \
  --min-sdk-version 26 --target-sdk-version 34 --auto-add-overlay \
  --java "$WORK/gen" "$WORK/res.zip"

javac -cp "$ANDROID_JAR" -d "$WORK/classes" \
  $(find "$ROOT/src" -name '*.java') $(find "$WORK/gen" -name '*.java')
d8 --lib "$ANDROID_JAR" --output "$WORK/dex" $(find "$WORK/classes" -name '*.class')
(cd "$WORK/dex" && zip -q "$WORK/app-unsigned.apk" classes.dex)

KS="$OUT_DIR/debug.keystore"
if [ ! -f "$KS" ]; then
  keytool -genkeypair -keystore "$KS" -alias androiddebugkey -keyalg RSA -keysize 2048 \
    -validity 10000 -storepass android -keypass android \
    -dname "CN=Android Debug,O=AMGPICKZ,C=US" >/dev/null 2>&1
fi

zipalign -f -p 4 "$WORK/app-unsigned.apk" "$WORK/app-aligned.apk"
apksigner sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
  --out "$OUT_DIR/AMGPICKZ-Posts.apk" "$WORK/app-aligned.apk"
apksigner verify "$OUT_DIR/AMGPICKZ-Posts.apk"

if [ -d /sdcard/Download ]; then
  cp "$OUT_DIR/AMGPICKZ-Posts.apk" /sdcard/Download/AMGPICKZ-Posts.apk
  echo "Built: $OUT_DIR/AMGPICKZ-Posts.apk (install copy: /sdcard/Download/AMGPICKZ-Posts.apk)"
else
  echo "Built: $OUT_DIR/AMGPICKZ-Posts.apk"
fi
