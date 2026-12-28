#!/bin/bash
# Builds the Mac window app (~/Applications/Research Desk.app) and its notifier: build-app.sh SOURCE DATA_FOLDER PORT
# Used by install.sh, and by updater.py when a new version changes mac/. The old app stays until the new one is built.
set -euo pipefail
SRC="$1"; HOME_DIR="$2"; PORT="$3"
DEST="$HOME/Applications/Research Desk.app"
mkdir -p "$HOME/Applications"
WORK="$(mktemp -d "$HOME/Applications/.research-desk.XXXXXX")"; trap 'rm -rf "$WORK"' EXIT
APPDIR="$WORK/Research Desk.app"
# A native window (WebKit) around the local server: its own Dock icon, menus and shortcuts, no browser.
mkdir -p "$APPDIR/Contents/MacOS" "$APPDIR/Contents/Resources"
xcrun swiftc -O -swift-version 5 "$SRC/mac/ResearchDesk.swift" -o "$APPDIR/Contents/MacOS/Research Desk"
TMPI="$(mktemp -d)"
mkdir -p "$TMPI/AppIcon.iconset"
for s in 16 32 128 256 512; do
  sips -z $s $s "$SRC/assets/icon.png" --out "$TMPI/AppIcon.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$SRC/assets/icon.png" --out "$TMPI/AppIcon.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$TMPI/AppIcon.iconset" -o "$APPDIR/Contents/Resources/AppIcon.icns"
rm -rf "$TMPI"
cat > "$APPDIR/Contents/Info.plist" << PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Research Desk</string>
  <key>CFBundleDisplayName</key><string>Research Desk</string>
  <key>CFBundleIdentifier</key><string>com.researchdesk.app</string>
  <key>CFBundleExecutable</key><string>Research Desk</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$(cat "$SRC/VERSION" 2>/dev/null || echo 1.0)</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.education</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>RDURL</key><string>http://127.0.0.1:$PORT</string>
  <key>CFBundleDocumentTypes</key><array><dict>
<key>CFBundleTypeName</key><string>PDF document</string>
<key>CFBundleTypeRole</key><string>Viewer</string>
<key>LSHandlerRank</key><string>Alternate</string>
<key>LSItemContentTypes</key><array><string>com.adobe.pdf</string></array>
  </dict></array>
</dict></plist>
PL
codesign --force --deep -s - "$APPDIR" >/dev/null 2>&1 || true
rm -rf "$DEST"; mv "$APPDIR" "$DEST"; APPDIR="$DEST"
# Notifications in Research Desk's name and icon: a small AppleScript applet next to the data (an osascript
# notification would show Script Editor's icon; see mac/notifier.applescript)
NOTIFIER="$HOME_DIR/Research Desk Notifier.app"
rm -rf "$NOTIFIER"
if osacompile -o "$NOTIFIER" "$SRC/mac/notifier.applescript" >/dev/null 2>&1; then
  cp "$APPDIR/Contents/Resources/AppIcon.icns" "$NOTIFIER/Contents/Resources/applet.icns"
  /usr/libexec/PlistBuddy -c "Set :CFBundleName Research Desk" -c "Add :CFBundleDisplayName string Research Desk" \
    -c "Add :CFBundleIdentifier string com.researchdesk.notifier" -c "Add :LSUIElement bool true" \
    "$NOTIFIER/Contents/Info.plist" >/dev/null 2>&1 || true
  codesign --force --deep -s - "$NOTIFIER" >/dev/null 2>&1 || true
fi
