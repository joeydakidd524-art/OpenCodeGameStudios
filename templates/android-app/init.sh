#!/bin/sh
# Renames the template's package and app name.
# Usage: ./init.sh <package> <app-name>
# Example: ./init.sh com.mick.notes "Notes"
set -eu
PKG="${1:?usage: ./init.sh <package> <app-name>}"
APP_NAME="${2:?usage: ./init.sh <package> <app-name>}"
OLD_PKG="com.example.template"
OLD_DIR="app/src/main/java/com/example/template"
NEW_DIR="app/src/main/java/$(printf '%s' "$PKG" | tr '.' '/')"

[ -d "$OLD_DIR" ] || { echo "Template already initialized (no $OLD_DIR)" >&2; exit 1; }
mkdir -p "$(dirname "$NEW_DIR")"
mv "$OLD_DIR" "$NEW_DIR"
find "$NEW_DIR" -name '*.java' -exec sed -i "s/$(printf '%s' "$OLD_PKG" | sed 's/\./\\./g')/$PKG/g" {} +
sed -i "s/$(printf '%s' "$OLD_PKG" | sed 's/\./\\./g')/$PKG/g" app/build.gradle
sed -i "s/<string name=\"app_name\">Template</<string name=\"app_name\">$APP_NAME</" app/src/main/res/values/strings.xml
printf 'Initialized %s as "%s".\n' "$PKG" "$APP_NAME"
