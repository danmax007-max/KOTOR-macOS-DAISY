#!/bin/bash
# Package a DAISY-built ARM64 swkotor binary into a native macOS KOTOR.app bundle and ad-hoc codesign it.
# Usage: ./scripts/package_app.sh <path/to/built/swkotor> [output/KOTOR.app]
set -euo pipefail

BIN="${1:?Usage: $0 <path/to/built/swkotor> [output/KOTOR.app]}"
APP="${2:-KOTOR.app}"

if [ ! -f "$BIN" ]; then
  echo "ERROR: binary not found: $BIN" >&2
  exit 1
fi

mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/KOTOR"
chmod +x "$APP/Contents/MacOS/KOTOR"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>KOTOR</string>
<key>CFBundleIdentifier</key><string>com.pe2mac.kotor</string>
<key>CFBundleName</key><string>KOTOR</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>LSAppNapIsDisabled</key><true/>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>LSEnvironment</key><dict><key>MTL_HUD_ENABLED</key><string>1</string></dict>
</dict></plist>
PLIST

codesign --force --deep --sign - "$APP"
echo "Packaged and ad-hoc signed: $APP"
