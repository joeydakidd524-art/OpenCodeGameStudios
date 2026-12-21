#!/bin/sh
# Build a sideloadable debug APK on this Android device (aapt2/d8/zipalign/apksigner
# come from Termux packages). This APK is for installing/testing on THIS device -
# it is NOT the Play Store .aab (build that with Android Studio/Gradle via Capacitor).
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
ANDROID_JAR="${ANDROID_JAR:-$HOME/android-sdk/platforms/android-36/android.jar}"
PKG="com.opencodegamestudios.nbaedge"
PKG_PATH="com/opencodegamestudios/nbaedge"
OUT_DIR="$ROOT/build-local"
VERSION_CODE="${VERSION_CODE:-1}"
VERSION_NAME="${VERSION_NAME:-0.1.0}"

if [ ! -f "$ANDROID_JAR" ]; then
  echo "android.jar not found at $ANDROID_JAR - set ANDROID_JAR to your SDK's jar" >&2
  exit 1
fi

mkdir -p "$OUT_DIR" "$WORK/src/$PKG_PATH" "$WORK/assets" "$WORK/classes" "$WORK/dex"
cp "$ROOT/android-src/$PKG_PATH/MainActivity.java" "$WORK/src/$PKG_PATH/"
cp -r "$ROOT/www" "$WORK/assets/www"
# Embed the model as a script: fetch() of local files is blocked on file://.
{
  printf 'window.NBA_EDGE_MODEL = '
  cat "$ROOT/www/data/model.json"
  printf ';\n'
} > "$WORK/assets/www/data/model.js"

cat > "$WORK/AndroidManifest.xml" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="$PKG">
    <uses-permission android:name="android.permission.INTERNET" />
    <application android:label="@string/app_name" android:icon="@mipmap/ic_launcher"
        android:theme="@style/AppTheme" android:allowBackup="true">
        <activity android:name=".MainActivity" android:exported="true"
            android:configChanges="orientation|screenSize|keyboardHidden">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
EOF

javac -cp "$ANDROID_JAR" -d "$WORK/classes" "$WORK/src/$PKG_PATH/MainActivity.java"
d8 --lib "$ANDROID_JAR" --output "$WORK/dex" $(find "$WORK/classes" -name '*.class')
aapt2 compile --dir "$ROOT/res" -o "$WORK/res.zip"
aapt2 link -o "$WORK/app-unsigned.apk" \
  --version-code "$VERSION_CODE" --version-name "$VERSION_NAME" \
  -I "$ANDROID_JAR" --manifest "$WORK/AndroidManifest.xml" \
  -A "$WORK/assets" --min-sdk-version 26 --target-sdk-version 36 \
  --auto-add-overlay "$WORK/res.zip"
(cd "$WORK/dex" && zip -q "$WORK/app-unsigned.apk" classes.dex)

KS="$OUT_DIR/debug.keystore"
if [ ! -f "$KS" ]; then
  keytool -genkeypair -keystore "$KS" -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass android -keypass android -dname "CN=Android Debug,O=NBAEdge,C=US" >/dev/null 2>&1
fi
zipalign -f -p 4 "$WORK/app-unsigned.apk" "$WORK/app-aligned.apk"
apksigner sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
  --out "$OUT_DIR/NBAEdge-debug.apk" "$WORK/app-aligned.apk"
apksigner verify --print-certs "$OUT_DIR/NBAEdge-debug.apk" | head -3
echo "Built: $OUT_DIR/NBAEdge-debug.apk"
