#!/bin/zsh
set -euo pipefail

ROOT="${0:A:h:h}"
APP="$ROOT/dist/Agent Office.app"
CONTENTS="$APP/Contents"
MACOS="$CONTENTS/MacOS"

rm -rf "$APP"
mkdir -p "$MACOS" "$CONTENTS/Resources"

xcrun swiftc \
  -parse-as-library \
  "$ROOT/desktop/AgentOfficeApp.swift" \
  -o "$MACOS/Agent Office" \
  -framework AppKit \
  -framework WebKit

cp "$ROOT/desktop/Info.plist" "$CONTENTS/Info.plist"
touch "$APP"
echo "Built: $APP"
