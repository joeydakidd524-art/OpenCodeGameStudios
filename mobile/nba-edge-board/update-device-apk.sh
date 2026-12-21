#!/bin/sh
# Keep the sideloaded NBA Edge APK on this device in sync with the sources.
#
# Safe to run on a timer: it locks against itself, skips files touched seconds
# ago (still being written), checks that the inline app script parses and that
# the JS core matches Python, and only records a fingerprint after a successful
# build or install. Installs over adb when a device is connected; otherwise it
# just keeps the APK fresh and retries the install on a later run.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$ROOT"
OUT_DIR="$ROOT/build-local"
APK="$OUT_DIR/NBAEdge-debug.apk"
BUILT_STAMP="$OUT_DIR/.built-fingerprint"
INSTALLED_STAMP="$OUT_DIR/.installed-fingerprint"
LOG="$OUT_DIR/update.log"
mkdir -p "$OUT_DIR"

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >>"$LOG"; }

# Keep the log from growing without bound.
if [ -f "$LOG" ] && [ "$(wc -c <"$LOG")" -gt 200000 ]; then
  tail -n 400 "$LOG" >"$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi

# Portable lock (Android's /bin/sh is mksh, where fd-based flock misbehaves).
LOCK_DIR="$OUT_DIR/.update.lock.d"
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  if [ -f "$LOCK_DIR/pid" ] && kill -0 "$(cat "$LOCK_DIR/pid")" 2>/dev/null; then
    exit 0 # another run is in progress
  fi
  rm -rf "$LOCK_DIR" # stale lock from a killed run
  mkdir "$LOCK_DIR" 2>/dev/null || exit 0
fi
printf '%s\n' "$$" >"$LOCK_DIR/pid"
trap 'rm -rf "$LOCK_DIR"' EXIT INT TERM

fingerprint() {
  { find www android-src res -type f; printf '%s\n' build-device-apk.sh; } \
    | LC_ALL=C sort | xargs -d '\n' sha256sum | sha256sum | cut -d' ' -f1
}

FP="$(fingerprint)"

# A file touched seconds ago is probably still being written: wait a cycle.
if find www android-src res build-device-apk.sh -newermt '-20 seconds' 2>/dev/null | grep -q .; then
  exit 0
fi

if [ ! -f "$APK" ] || [ "$(cat "$BUILT_STAMP" 2>/dev/null || true)" != "$FP" ]; then
  # The inline app script must at least parse before it is shipped.
  INLINE="$OUT_DIR/.inline-check.js"
  python3 - "$INLINE" <<'EOF'
import re, sys
html = open("www/index.html").read()
scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
open(sys.argv[1], "w").write(scripts[-1] if scripts else "")
EOF
  if ! node --check "$INLINE"; then
    log "skip: inline app script does not parse"
    exit 1
  fi
  if ! node tests/parity.test.js >>"$LOG" 2>&1; then
    log "skip: parity test failed"
    exit 1
  fi
  if ! ./build-device-apk.sh >>"$LOG" 2>&1; then
    log "skip: APK build failed"
    exit 1
  fi
  printf '%s\n' "$FP" >"$BUILT_STAMP"
  log "built $APK for $FP"
fi

if [ "$(cat "$INSTALLED_STAMP" 2>/dev/null || true)" = "$FP" ]; then
  exit 0
fi

if ! adb get-state >/dev/null 2>&1; then
  log "waiting for adb device (APK built for $FP)"
  exit 0
fi

if adb install -r "$APK" >>"$LOG" 2>&1; then
  printf '%s\n' "$FP" >"$INSTALLED_STAMP"
  log "installed $FP"
else
  log "install failed for $FP"
  exit 1
fi
