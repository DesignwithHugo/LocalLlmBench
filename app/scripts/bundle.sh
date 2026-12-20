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
# Every file the published harness zip lists (report.py HARNESS_FILES), plus the example config.
for f in bench.py lsclient.py tasks.py agent.py sandbox.py summaries.py cloud.py report.py qa.py run.sh README.md config.example.json; do
  cp "../$f" "$APP/Contents/Resources/bench/"
done
cp -R ../assets "$APP/Contents/Resources/bench/assets"
# App icon: small master for 16/32 px, full master for the rest
ICONSET="build/AppIcon.iconset"; mkdir -p "$ICONSET"
for spec in "16 icon_16x16 small" "32 icon_16x16@2x small" "32 icon_32x32 small" "64 icon_32x32@2x big" "128 icon_128x128 big" \
            "256 icon_128x128@2x big" "256 icon_256x256 big" "512 icon_256x256@2x big" "512 icon_512x512 big" "1024 icon_512x512@2x big"; do
  set -- $spec; SRC="Icon/AppIcon.png"; [ "$3" = small ] && SRC="Icon/AppIcon-small.png"
  sips -z "$1" "$1" "$SRC" --out "$ICONSET/$2.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"

# Sparkle, for signed updates
cp -R "$BINDIR/Sparkle.framework" "$APP/Contents/Frameworks/"
install_name_tool -add_rpath "@executable_path/../Frameworks" "$APP/Contents/MacOS/LocalLlmBench"

# Release builds get only the public key (SPARKLE_ED_PUBLIC_KEY), so the private key never meets the build tools.
# A private key (CI's throwaway test key) also works: the public key is derived from it.
UPDATES=""
PUB="${SPARKLE_ED_PUBLIC_KEY:-}"
if [ -z "$PUB" ] && [ -n "${SPARKLE_ED_PRIVATE_KEY:-}" ]; then PUB="$("${SIGN_PYTHON:-python3}" scripts/sparkle_sign.py pubkey)"; fi
if [ -n "$PUB" ]; then
  # Updates are taken only from a signed feed that names this app, and each download is checked against the key
  # before it is unpacked. No installer packages, no system profile sent with update checks.
  UPDATES="<key>SUFeedURL</key><string>https://github.com/DesignwithHugo/LocalLlmBench/releases/latest/download/appcast.xml</string>
<key>SUPublicEDKey</key><string>${PUB}</string>
<key>SURequireSignedFeed</key><true/>
<key>SURequireFeedBundleIdentifier</key><true/>
<key>SUVerifyUpdateBeforeExtraction</key><true/>
<key>SUAllowsKeyRotationBeforeExtraction</key><false/>
<key>SUSignedFeedFailureExpirationInterval</key><real>0</real>
<key>SUAllowsPackageUpdates</key><false/>
<key>SUEnableSystemProfiling</key><false/>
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
<key>CFBundleIconFile</key><string>AppIcon</string>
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
