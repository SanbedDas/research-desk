#!/bin/bash
# Optional extra: Academic Research Skills (https://github.com/Imbad0202/academic-research-skills, CC BY-NC 4.0,
# by Cheng-I Wu): /ars-* research, writing and peer-review workflows inside Feynman chats.
# Usage: extras/install-academic-research-skills.sh [commit]   (default: the commit Research Desk was tested with)
set -euo pipefail
REF="${1:-v3.23.0}"   # a release tag (Pi cannot re-fetch short commit IDs)
cd "$(dirname "$0")"
. ./_feynman_pi.sh

echo "1/2  Installing Academic Research Skills @ $REF into Feynman"
# replace any earlier pin, so only one copy of ARS is loaded
for old in $(grep -o 'git:github.com/Imbad0202/academic-research-skills@[0-9a-zA-Z._-]*' "$PI_CODING_AGENT_DIR/settings.json" 2>/dev/null | sort -u); do
  [ "$old" = "git:github.com/Imbad0202/academic-research-skills@$REF" ] || pi remove "$old" >/dev/null 2>&1 || true
done
pi install "git:github.com/Imbad0202/academic-research-skills@$REF" 2>&1 | grep -v "trust settings" | tail -1

# Feynman ships its own `deep-research` skill, which shadows ARS's; these aliases reach the ARS versions.
echo "2/2  Adding alias skills (ars-deep-research, ars-sr-screener)"
R="$PI_CODING_AGENT_DIR/git/github.com/Imbad0202/academic-research-skills"
S="$PI_CODING_AGENT_DIR/skills"
NOTE="Resolve repository-relative ARS paths (shared/, scripts/, commands/, references/, agents/, templates/, deep-research/, academic-paper/, academic-paper-reviewer/, academic-pipeline/, sr-screener/) from \`$R\`. Treat Claude Code tool names as capability names and use the equivalent Feynman tools: subagent tools for multi-agent roles (otherwise run roles sequentially and say so), web_search / fetch_content / alpha_* / feynman_science_database_search for literature search and verification (never claim a source was verified without fetching it). Ignore Claude-only \`model\` metadata and hooks; write-scope rules stay prompt-level."
alias_skill() {  # name, upstream skill dir, description
  mkdir -p "$S/$1"
  cat > "$S/$1/SKILL.md" <<EOF
---
name: $1
description: $3
disable-model-invocation: true
---

# $1 (alias)

Read \`$R/$2/SKILL.md\` now and follow it exactly: it is the source of truth.

$NOTE
EOF
}
alias_skill ars-deep-research deep-research "Academic Research Skills (ARS) deep-research agent team, 8 modes (full research, quick brief, paper review, lit-review, fact-check, three-way scan, Socratic guided research, systematic review). Use only when the user asks for ARS deep research; Feynman's own deep-research skill is separate."
alias_skill ars-sr-screener sr-screener "Academic Research Skills (ARS) protocol-driven study screening for systematic, scoping and rapid reviews. Use when the user asks to screen studies for a review."
echo "Done. In a Feynman chat, type / and look under Academic Research Skills (start with /ars-plan)."
