#!/bin/bash
# Build LocalLlmBench.app from the Swift package. Usage: scripts/bundle.sh [version]
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION="${1:-0.1.0}"
swift build -c release --arch arm64
BIN="$(swift build -c release --arch arm64 --show-bin-path)/LocalLlmBench"
APP="build/LocalLlmBench.app"
rm -rf build && mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/LocalLlmBench"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>LocalLlmBench</string>
<key>CFBundleDisplayName</key><string>LocalLlmBench</string>
<key>CFBundleIdentifier</key><string>io.github.designwithhugo.localllmbench</string>
<key>CFBundleExecutable</key><string>LocalLlmBench</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>${VERSION}</string>
<key>CFBundleVersion</key><string>${VERSION}</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --sign - "$APP"
(cd build && ditto -c -k --keepParent LocalLlmBench.app LocalLlmBench.zip)
echo "built $APP"
