# Shared by the extras installers: locate Feynman's bundled Node and Pi CLI, so Pi packages install into
# Feynman's agent directory (~/.feynman/agent) rather than a separate Pi setup.
FEYNMAN_BIN="$(command -v feynman || echo "$HOME/.local/bin/feynman")"
[ -x "$FEYNMAN_BIN" ] || { echo "Feynman is not installed. See https://github.com/companion-inc/feynman"; exit 1; }
target="$FEYNMAN_BIN"
for _ in 1 2 3; do
  if grep -q 'ROOT=' "$target" 2>/dev/null; then break; fi
  next="$(sed -n 's/^exec "\(.*\)" "\$@"$/\1/p' "$target" | head -1)"
  [ -n "$next" ] || break
  target="$next"
done
FEYNMAN_ROOT="$(cd "$(dirname "$target")" && pwd)"
PI_NODE="$FEYNMAN_ROOT/node/bin/node"
PI_CLI="$FEYNMAN_ROOT/app/node_modules/@earendil-works/pi-coding-agent/dist/cli.js"
[ -x "$PI_NODE" ] && [ -f "$PI_CLI" ] || { echo "Could not find the Pi runtime inside Feynman ($FEYNMAN_ROOT)."; exit 1; }
export PI_CODING_AGENT_DIR="$HOME/.feynman/agent" PI_SKIP_VERSION_CHECK=1
pi() { "$PI_NODE" "$PI_CLI" "$@"; }
