#!/bin/bash
# Removes Research Desk's background jobs and app launcher on macOS and Linux (Windows: uninstall.ps1).
# Keeps your data in ~/.research-desk unless you pass --purge.
HOME_DIR="$HOME/.research-desk"
if [ "$(uname)" = Darwin ]; then
  osascript -e 'quit app "Research Desk"' >/dev/null 2>&1 || true
  UID_NUM="$(id -u)"
  for L in server refresh; do
    launchctl bootout "gui/$UID_NUM/com.researchdesk.$L" 2>/dev/null
    rm -f "$HOME/Library/LaunchAgents/com.researchdesk.$L.plist"
  done
  rm -rf "$HOME/Applications/Research Desk.app" "$HOME_DIR/Research Desk Notifier.app"
  [ "${1:-}" = "--purge" ] && security delete-generic-password -s research-desk-anthropic >/dev/null 2>&1
else
  if systemctl --user show-environment >/dev/null 2>&1; then
    systemctl --user disable --now research-desk.service research-desk-refresh.timer >/dev/null 2>&1
    rm -f "$HOME/.config/systemd/user/research-desk.service" "$HOME/.config/systemd/user/research-desk-refresh.service" \
          "$HOME/.config/systemd/user/research-desk-refresh.timer"
    systemctl --user daemon-reload 2>/dev/null
  fi
  if command -v crontab >/dev/null && crontab -l 2>/dev/null | grep -q "# research-desk"; then
    crontab -l 2>/dev/null | grep -v "# research-desk" | crontab -
  fi
  pkill -f "$HOME_DIR/app/desk.py serve" 2>/dev/null
  rm -f "$HOME/.local/bin/research-desk" "$HOME/.local/share/applications/research-desk.desktop"
  if [ "${1:-}" = "--purge" ] && [ -x "$HOME_DIR/venv/bin/python" ]; then
    "$HOME_DIR/venv/bin/python" -c 'import keyring; keyring.delete_password("research-desk-anthropic","default")' 2>/dev/null
  fi
fi
if [ "${1:-}" = "--purge" ]; then
  if [ "$(uname)" = Darwin ]; then  # the device key for sharing projects with a code
    while security delete-generic-password -s research-desk-device-key >/dev/null 2>&1; do :; done
  fi
  rm -rf "$HOME_DIR"
  echo "Removed the app, its data and any stored key."
else
  echo "Removed the app and its schedules. Your library is still in ~/.research-desk (run with --purge to delete it)."
fi
