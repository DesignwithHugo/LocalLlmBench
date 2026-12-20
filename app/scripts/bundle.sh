#!/bin/bash
# Build LocalLlmBench.app from the Swift package, with the bench code inside it.
# Usage: scripts/bundle.sh [version]. With SPARKLE_ED_PRIVATE_KEY set (release builds), signed updates are switched on.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION="${1:-0.0.0}"; VERSION="${VERSION#v}"
swift build -c release --arch arm64
BINDIR="$(swift build -c release --arch arm64 --show-bin-path)"
APP="build/LocalLlmBench.app"
rm -rf build && mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/bench" "$APP/Contents/Frameworks"
cp "$BINDIR/LocalLlmBench" "$APP/Contents/MacOS/LocalLlmBench"

# The bench code and its test material. Data and config stay in the bench folder (LOCALLLMBENCH_HOME).
# Every file the published harness zip lists (report.py HARNESS_FILES), plus qa.py and the example config.
for f in bench.py lsclient.py tasks.py agent.py summaries.py cloud.py report.py qa.py run.sh README.md config.example.json; do
  cp "../$f" "$APP/Contents/Resources/bench/"
done
cp -R ../assets "$APP/Contents/Resources/bench/assets"
COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"

# Sparkle, for signed updates
cp -R "$BINDIR/Sparkle.framework" "$APP/Contents/Frameworks/"
install_name_tool -add_rpath "@executable_path/../Frameworks" "$APP/Contents/MacOS/LocalLlmBench"

UPDATES=""
if [ -n "${SPARKLE_ED_PRIVATE_KEY:-}" ]; then
  PUB="$(python3 scripts/sparkle_sign.py pubkey)"
  UPDATES="<key>SUFeedURL</key><string>https://github.com/DesignwithHugo/LocalLlmBench/releases/latest/download/appcast.xml</string>
<key>SUPublicEDKey</key><string>${PUB}</string>
<key>SUEnableAutomaticChecks</key><true/>
<key>SUScheduledCheckInterval</key><integer>86400</integer>"
fi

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
<key>LLBCodeCommit</key><string>${COMMIT}</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSHighResolutionCapable</key><true/>
${UPDATES}
</dict></plist>
PLIST
plutil -lint "$APP/Contents/Info.plist"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"
(cd build && ditto -c -k --keepParent LocalLlmBench.app LocalLlmBench.zip)
echo "built $APP ${VERSION} (code ${COMMIT}, updates: $([ -n "$UPDATES" ] && echo on || echo off))"
