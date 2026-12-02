#!/bin/bash
# Build Audio Studio.app next to this project.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/Audio Studio.app"
SDK="$(xcrun --show-sdk-path)"

"$ROOT/.venv/bin/python" "$ROOT/macos/make_icon.py" "$ROOT/macos/AppIcon.icns"

xcrun swiftc -O -sdk "$SDK" -target arm64-apple-macosx14.0 \
  -framework Cocoa -framework WebKit \
  -o "$ROOT/macos/AudioStudio" \
  "$ROOT/macos/AudioStudioApp.swift"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$ROOT/macos/AudioStudio" "$APP/Contents/MacOS/AudioStudio"
cp "$ROOT/macos/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns"
chmod +x "$APP/Contents/MacOS/AudioStudio"

"$ROOT/.venv/bin/python" - "$APP/Contents/Info.plist" "$ROOT" <<'PY'
import plistlib
import sys
from pathlib import Path

plist, root = sys.argv[1:]
Path(plist).write_bytes(plistlib.dumps({
    "CFBundleName": "Audio Studio",
    "CFBundleDisplayName": "Audio Studio",
    "CFBundleIdentifier": "local.audio-studio",
    "CFBundleVersion": "1",
    "CFBundleShortVersionString": "1.0",
    "CFBundleExecutable": "AudioStudio",
    "CFBundleIconFile": "AppIcon",
    "CFBundlePackageType": "APPL",
    "CFBundleInfoDictionaryVersion": "6.0",
    "LSMinimumSystemVersion": "14.0",
    "NSHighResolutionCapable": True,
    "NSPrincipalClass": "NSApplication",
    "NSHumanReadableCopyright": "Runs on this Mac",
    "AudioStudioRepo": root,
    "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
}, fmt=plistlib.FMT_XML))
PY

codesign --force --sign - "$APP"
xattr -cr "$APP"
echo "Built $APP"
