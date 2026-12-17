#!/usr/bin/env bash
# Baut die Mac-App „Phosphor.app“ (Fenster mit Webansicht um die Steuer-Oberfläche) mit dem Swift-Compiler von Xcode.
# Aufruf:  tools/build_mac_app.sh [Ziel.app]        (Standard: Phosphor.app im Projektordner)
# Python:  der erste `python3` im PATH, oder PHOSPHOR_PYTHON=/pfad/zu/python3 tools/build_mac_app.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="${1:-$ROOT/Phosphor.app}"
SRC="$ROOT/tools/mac_app"
PY="${PHOSPHOR_PYTHON:-$(command -v python3 || true)}"

[ "$(uname)" = "Darwin" ] || { echo "Die App lässt sich nur auf dem Mac bauen." >&2; exit 1; }
command -v swiftc >/dev/null || { echo "swiftc fehlt. Installiere Xcode oder die Command Line Tools (xcode-select --install)." >&2; exit 1; }
[ -n "$PY" ] || { echo "python3 nicht gefunden." >&2; exit 1; }
PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")"
PYTHONPATH="$ROOT" "$PY" -c "import phosphor" 2>/dev/null || { echo "$PY kann das Paket phosphor nicht laden." >&2; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "Übersetze die App …"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O -swift-version 5 -o "$APP/Contents/MacOS/Phosphor" "$SRC/main.swift" -framework Cocoa -framework WebKit

echo "Zeichne das Symbol …"
swiftc -O -swift-version 5 -o "$TMP/icon" "$SRC/icon.swift" -framework Cocoa
"$TMP/icon" "$TMP/AppIcon.iconset"
iconutil -c icns "$TMP/AppIcon.iconset" -o "$APP/Contents/Resources/AppIcon.icns"

printf '%s\n' "$ROOT" > "$APP/Contents/Resources/phosphor_home.txt"
printf '%s\n' "$PY" > "$APP/Contents/Resources/phosphor_python.txt"
VERSION="$(PYTHONPATH="$ROOT" "$PY" -c 'import phosphor; print(phosphor.__version__)')"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Phosphor BBS</string>
  <key>CFBundleDisplayName</key><string>Phosphor BBS</string>
  <key>CFBundleIdentifier</key><string>local.phosphor.bbs.steuerung</string>
  <key>CFBundleExecutable</key><string>Phosphor</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSPrincipalClass</key><string>NSApplication</string>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict>
</plist>
PLIST

codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || echo "Hinweis: codesign nicht möglich, die App startet vielleicht nur nach Rechtsklick ▸ Öffnen."
echo "Fertig: $APP"
echo "Starten: open \"$APP\"   (Python: $PY)"
