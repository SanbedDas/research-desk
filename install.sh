#!/bin/bash
# Research Desk installer for macOS and Linux (Windows: install.ps1). Safe to run again: it updates the app and keeps
# your data in ~/.research-desk.
# Options: --reset-key  store a new Anthropic API key     --ci  no prompts and no window (automated tests)
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
HOME_DIR="$HOME/.research-desk"
APP="$HOME_DIR/app"
VENV="$HOME_DIR/venv"
OS="$(uname)"
RESET_KEY=0; CI=0
for a in "$@"; do case "$a" in --reset-key) RESET_KEY=1;; --ci) CI=1;; esac; done

case "$OS" in Darwin|Linux) ;; *) echo "On Windows, run install.ps1 in PowerShell."; exit 1;; esac
command -v python3 >/dev/null || { echo "python3 not found. macOS: xcode-select --install   Linux: install python3 with your package manager"; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Python 3.9 or newer is needed."; exit 1; }
if [ "$OS" = Linux ] && ! python3 -c 'import venv, ensurepip' 2>/dev/null; then
  echo "Python's venv module is missing. On Debian/Ubuntu: sudo apt install python3-venv   (then run this again)"; exit 1
fi
FEYNMAN="$(command -v feynman || ls "$HOME/.local/bin/feynman" 2>/dev/null || true)"
if [ -z "$FEYNMAN" ]; then
  echo "Note: Feynman (the research agent the chat, reports and lessons run on) is not installed."
  echo "      Install it with:  curl -fsSL https://feynman.is/install | bash   then run:  feynman setup"
  echo "      Without it the desk needs an Anthropic API key and the chat page will not work."
  echo
fi

echo "1/6  Copying app to $APP"
mkdir -p "$APP/static" "$APP/examples" "$APP/assets" "$HOME_DIR"
cp "$SRC"/*.py \
   "$SRC"/config.default.json "$SRC"/seed.json "$SRC"/talks.json "$SRC"/fields.json "$APP/"
cp "$SRC"/static/*.html "$SRC"/static/*.js "$SRC"/static/*.css "$SRC"/static/*.png "$APP/static/"
rm -f "$APP/mentor.py" "$APP/static/mentor.html" "$APP/posters.py" "$APP/static/poster.html" "$APP/providers.py"  # removed in 0.6 / 0.9 / 0.11
rm -f "$APP/agentflows.py" "$APP/paperdraft.py" "$APP/crate.py" "$APP/runtime.py" "$APP/tools.py" "$APP/studio.py" "$APP/memory.py" "$APP/runlog.py" "$APP/evidence.py" "$APP/compare.py" "$APP/gaps.py" "$APP/static/agent.html"  # removed in 0.56
cp "$SRC"/examples/*.json "$APP/examples/"
rm -rf "$APP/skills" && cp -R "$SRC/skills" "$APP/skills"
cp "$SRC"/assets/* "$APP/assets/"
rm -rf "$APP/templates" && cp -R "$SRC"/templates "$APP/templates"
rm -rf "$APP/relay" && cp -R "$SRC"/relay "$APP/relay" && cp "$SRC"/COLLABORATION.md "$SRC"/ADDONS.md "$APP/"  # sharing with a code; add-ons
rm -f "$APP/pdftext"  # replaced by pypdf
[ -f "$HOME_DIR/config.json" ] || echo '{}' > "$HOME_DIR/config.json"

echo "2/6  Setting up Python environment"
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
PKGS=("anthropic>=0.40" "pypdf>=4")
[ "$OS" = Linux ] && PKGS+=("keyring>=24")
"$VENV/bin/pip" install --quiet "${PKGS[@]}"
# sharing projects with a code (COLLABORATION.md); optional: the rest works without it
"$VENV/bin/pip" install --quiet "aiortc>=1.9" "websockets>=13" "spake2>=0.9" "cryptography>=42" \
  || echo "  (Sharing with a code was not installed; everything else works. Run install.sh again later to add it.)"

echo "3/6  Anthropic API key (optional)"
have_key() {
  if [ "$OS" = Darwin ]; then security find-generic-password -s research-desk-anthropic -w >/dev/null 2>&1
  else "$VENV/bin/python" -c 'import keyring,sys; sys.exit(0 if keyring.get_password("research-desk-anthropic","default") else 1)' 2>/dev/null \
       || [ -s "$HOME_DIR/anthropic_key" ]; fi
}
if [ "$CI" = 1 ]; then
  echo "     Skipped (--ci)."
elif have_key && [ "$RESET_KEY" = 0 ]; then
  echo "     Key already stored (run ./install.sh --reset-key to replace it)."
elif [ -n "$FEYNMAN" ] && [ "$RESET_KEY" = 0 ]; then
  echo "     No key stored. Model calls go through Feynman's configured provider ($FEYNMAN)."
  echo "     Use API keys there (see THIRD_PARTY_NOTICES.md). To store a key for the desk itself: ./install.sh --reset-key"
elif [ "$OS" = Darwin ]; then
  echo "     Paste your key from https://platform.claude.com when asked. It is stored only in your macOS Keychain."
  security add-generic-password -U -a "$USER" -s research-desk-anthropic -w
else
  read -rsp "     Paste your Anthropic API key (input hidden, Enter to skip): " KEY; echo
  if [ -n "$KEY" ]; then
    if printf '%s' "$KEY" | "$VENV/bin/python" -c 'import sys,keyring; keyring.set_password("research-desk-anthropic","default",sys.stdin.read().strip())' 2>/dev/null; then
      echo "     Stored in your system keyring."
    else  # no Secret Service (e.g. a server without a desktop): a file only you can read
      umask 077; printf '%s' "$KEY" > "$HOME_DIR/anthropic_key"; echo "     Stored in $HOME_DIR/anthropic_key (readable only by you)."
    fi
  fi
  unset KEY
fi

echo "4/6  Creating the database"
"$VENV/bin/python" "$APP/desk.py" init
PORT="$("$VENV/bin/python" -c "import sys;sys.path.insert(0,'$APP');import desk;print(desk.load_config()['port'])")"
TIMES="$("$VENV/bin/python" -c "import sys;sys.path.insert(0,'$APP');import desk;print(' '.join(desk.load_config()['refresh_times']))")"

echo "5/6  Scheduling refreshes and the local server"
start_server_now() {
  if ! (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
    nohup "$VENV/bin/python" "$APP/desk.py" serve >/dev/null 2>>"$HOME_DIR/server.err" &
    sleep 1
  fi
}
if [ "$OS" = Darwin ]; then
  AGENTS="$HOME/Library/LaunchAgents"; UID_NUM="$(id -u)"; mkdir -p "$AGENTS"
  INTERVALS=""
  for t in $TIMES; do INTERVALS="$INTERVALS<dict><key>Hour</key><integer>$((10#${t%%:*}))</integer><key>Minute</key><integer>$((10#${t##*:}))</integer></dict>"; done
  cat > "$AGENTS/com.researchdesk.server.plist" << PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.researchdesk.server</string>
  <key>ProgramArguments</key><array><string>$VENV/bin/python</string><string>$APP/desk.py</string><string>serve</string></array>
  <key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
  <key>StandardErrorPath</key><string>$HOME_DIR/server.err</string>
</dict></plist>
PL
  cat > "$AGENTS/com.researchdesk.refresh.plist" << PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.researchdesk.refresh</string>
  <key>ProgramArguments</key><array><string>$VENV/bin/python</string><string>$APP/desk.py</string><string>refresh</string><string>scheduled</string></array>
  <key>StartCalendarInterval</key><array>$INTERVALS</array>
  <key>StandardErrorPath</key><string>$HOME_DIR/refresh.err</string>
</dict></plist>
PL
  for L in server refresh; do
    launchctl bootout "gui/$UID_NUM/com.researchdesk.$L" 2>/dev/null || true
    # bootout returns before launchd has finished unloading; wait, then retry, or bootstrap fails with an I/O error
    for i in 1 2 3 4 5 6 7 8 9 10; do launchctl print "gui/$UID_NUM/com.researchdesk.$L" >/dev/null 2>&1 || break; sleep 0.5; done
    for i in 1 2 3 4 5; do
      launchctl bootstrap "gui/$UID_NUM" "$AGENTS/com.researchdesk.$L.plist" 2>/dev/null && break
      [ "$i" = 5 ] && { echo "Could not start com.researchdesk.$L. Run ./install.sh again."; exit 1; }
      sleep 1
    done
  done
elif systemctl --user show-environment >/dev/null 2>&1; then
  UNITS="$HOME/.config/systemd/user"; mkdir -p "$UNITS"
  cat > "$UNITS/research-desk.service" << UNIT
[Unit]
Description=Research Desk local server

[Service]
ExecStart="$VENV/bin/python" "$APP/desk.py" serve
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
UNIT
  cat > "$UNITS/research-desk-refresh.service" << UNIT
[Unit]
Description=Research Desk literature refresh

[Service]
Type=oneshot
ExecStart="$VENV/bin/python" "$APP/desk.py" refresh scheduled
UNIT
  { echo "[Unit]"; echo "Description=Research Desk refresh times"; echo; echo "[Timer]"
    for t in $TIMES; do echo "OnCalendar=*-*-* $t:00"; done
    echo "Persistent=true"; echo; echo "[Install]"; echo "WantedBy=timers.target"; } > "$UNITS/research-desk-refresh.timer"
  systemctl --user daemon-reload
  systemctl --user enable --now research-desk.service research-desk-refresh.timer >/dev/null
  systemctl --user restart research-desk.service
  echo "     systemd user services: research-desk.service, research-desk-refresh.timer"
elif command -v crontab >/dev/null; then
  { crontab -l 2>/dev/null | grep -v "# research-desk" || true
    echo "@reboot \"$VENV/bin/python\" \"$APP/desk.py\" serve >/dev/null 2>>\"$HOME_DIR/server.err\" # research-desk"
    for t in $TIMES; do echo "$((10#${t##*:})) $((10#${t%%:*})) * * * \"$VENV/bin/python\" \"$APP/desk.py\" refresh scheduled >/dev/null 2>&1 # research-desk"; done
  } | crontab -
  start_server_now
  echo "     cron: server at login, refreshes at $TIMES"
else
  start_server_now
  echo "     No systemd user session or cron found: the server is running now, but start it after a reboot with:"
  echo "     research-desk open"
fi

echo "6/6  Adding the Research Desk app"
if [ "$OS" = Darwin ]; then
  APPDIR="$HOME/Applications/Research Desk.app"
  mkdir -p "$HOME/Applications"
  osascript -e 'quit app "Research Desk"' >/dev/null 2>&1 || true
  rm -rf "$APPDIR"
  if xcrun --find swiftc >/dev/null 2>&1; then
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
  else
    echo "     Swift tools not found (xcode-select --install), so the app opens in your browser instead."
    osacompile -o "$APPDIR" -e "open location \"http://127.0.0.1:$PORT\""
  fi
  if [ "$CI" = 0 ]; then
    sleep 2
    if [ -d "$HOME_DIR/Research Desk Notifier.app" ]; then
      printf 'Research Desk\nInstalled. Notifications will look like this.\n' > "$HOME_DIR/notify-install.txt"
      open -n -g "$HOME_DIR/Research Desk Notifier.app" || true
    else
      osascript -e 'display notification "Installed. Notifications will look like this." with title "Research Desk"' || true
    fi
    open "$APPDIR"
  fi
  WHERE="~/Applications. Drag it to your Dock, or right-click its Dock icon > Options > Keep in Dock."
else
  mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
  cat > "$HOME/.local/bin/research-desk" << SH
#!/bin/sh
# Research Desk: "research-desk" opens the app; "research-desk refresh|serve|doctor" runs a desk command.
exec "$VENV/bin/python" "$APP/desk.py" "\${@:-open}"
SH
  chmod +x "$HOME/.local/bin/research-desk"
  cat > "$HOME/.local/share/applications/research-desk.desktop" << DESKTOP
[Desktop Entry]
Type=Application
Name=Research Desk
Comment=Research Desk, for the researchers: papers, library, chat, notes and LaTeX writing
Exec="$HOME/.local/bin/research-desk" open
Icon=$APP/assets/icon.png
Terminal=false
Categories=Education;Science;Office;
DESKTOP
  command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
  if [ "$CI" = 0 ]; then
    "$VENV/bin/python" "$APP/desk.py" open || true
    "$VENV/bin/python" -c "import sys;sys.path.insert(0,'$APP');import platforms;platforms.notify('Research Desk','Installed. Notifications will look like this.')" || true
  fi
  WHERE="your applications menu (and as the 'research-desk' command)."
fi

echo
echo "Done. Research Desk is in $WHERE"
echo
echo "About the AI: Research Desk has no AI of its own. Chats, ranking and writing help use Feynman, on the model"
echo "you set up in Feynman (Claude, ChatGPT models, Gemini... with YOUR OWN API key), or a free local model (Ollama)."
echo "Set it up once with:  feynman setup   (use an API key: Claude Pro / ChatGPT Plus logins are for the companies' own apps)."
echo "Optional extras: extras/install-context-mode.sh (smaller context for Feynman),"
echo "                 extras/install-academic-research-skills.sh (/ars-* writing and review workflows)."
echo "Settings: $HOME_DIR/config.json   Log: $HOME_DIR/desk.log"
