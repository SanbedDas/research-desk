#!/bin/bash
# Optional extra: context-mode (https://github.com/mksglu/context-mode, Elastic License 2.0, by Mert Koseoglu).
# Keeps large tool outputs (web pages, logs, command output) out of Feynman's context window by running and
# indexing them in a sandbox, which cuts token use in long research sessions. Installed into Feynman's Pi setup.
# Usage: extras/install-context-mode.sh [version]    (default: the version Research Desk was tested with)
set -euo pipefail
VERSION="${1:-1.0.169}"
cd "$(dirname "$0")"
. ./_feynman_pi.sh

command -v node >/dev/null || { echo "context-mode needs Node.js 22.5 or newer: brew install node"; exit 1; }
node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||(a===22&&b>=5)?0:1)' \
  || { echo "context-mode needs Node.js 22.5 or newer (you have $(node -v)): brew upgrade node"; exit 1; }

echo "1/3  Installing context-mode $VERSION (npm, global)"
npm install -g --no-fund --no-audit "context-mode@$VERSION" >/dev/null
CTX="$(command -v context-mode)" || { echo "context-mode did not land on PATH."; exit 1; }

echo "2/3  Adding it to Feynman's Pi packages"
pi install "npm:context-mode@$VERSION" 2>&1 | grep -v "trust settings" | tail -1

echo "3/3  Registering its MCP server with Feynman"
python3 - "$PI_CODING_AGENT_DIR/mcp.json" "$CTX" <<'PY'
import json, os, sys
path, cmd = sys.argv[1], sys.argv[2]
try:
    cfg = json.load(open(path))
except (OSError, ValueError):
    cfg = {}
cfg.setdefault("mcpServers", {})["context-mode"] = {"command": cmd}
os.makedirs(os.path.dirname(path), exist_ok=True)
json.dump(cfg, open(path, "w"), indent=2)
PY
echo "Done. New Feynman chats use context-mode; type 'ctx stats' in one to see the savings."
echo "To remove it: npm uninstall -g context-mode, then delete it from packages in ~/.feynman/agent/settings.json and mcp.json."
