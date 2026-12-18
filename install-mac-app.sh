#!/bin/bash
# Build a local macOS menu-bar app for the Agent Voice Inbox history.
set -euo pipefail

if [ "$(uname)" != "Darwin" ]; then
  echo "This installer is for macOS."
  exit 1
fi

cd "$(dirname "$0")"
swift build --configuration release --package-path app

bundle="$HOME/Applications/AgentVoiceInbox.app"
binary="app/.build/release/AgentVoiceInbox"
pkill -x AgentVoiceInbox 2>/dev/null || true
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
cp "$binary" "$bundle/Contents/MacOS/AgentVoiceInbox"
cp "app/Resources/AppIcon.icns" "$bundle/Contents/Resources/AppIcon.icns"
cat > "$bundle/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>AgentVoiceInbox</string>
  <key>CFBundleIdentifier</key><string>local.agentvoiceinbox.app</string>
  <key>CFBundleName</key><string>Agent Voice Inbox</string>
  <key>CFBundleIconFile</key><string>AppIcon.icns</string>
  <key>CFBundleVersion</key><string>2</string>
  <key>CFBundleShortVersionString</key><string>0.2.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSUIElement</key><true/>
</dict></plist>
EOF
touch "$bundle"
lsregister="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
if [ -x "$lsregister" ]; then
  "$lsregister" -f "$bundle"
fi
open "$bundle"
echo "Installed Agent Voice Inbox in $bundle"
