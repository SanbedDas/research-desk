"""Calling a model for the app's own AI helpers (Write's AI panel), with fallbacks when one is out of quota or not
signed in: the configured model, then `ai_fallbacks`, then local Ollama models."""
import json
import os
import re

LIMIT_RE = re.compile(r"limit|quota|rate|429|exceed|usage|capacity|overload|credit|billing|insufficient", re.I)
DEFAULT = "anthropic/claude-sonnet-5-5"


def local_models():
    """General-purpose Ollama models registered in Feynman's models.json (see fychat.sync_ollama)."""
    try:
        with open(os.path.expanduser("~/.feynman/agent/models.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        ids = [m["id"] for m in cfg.get("providers", {}).get("ollama", {}).get("models", [])]
    except (OSError, ValueError):
        return []
    return ["ollama/" + i for i in ids if not re.search(r"coder|code|embed", i)] + ["ollama/" + i for i in ids if re.search(r"coder|code", i)]


def call(ask, cfg, prompt, json_mode=False, model=None):
    """ask(prompt, model, json_mode) with each model in turn. Returns (text_or_obj, model)."""
    first = model or cfg.get("ai_model") or cfg.get("teach_model") or DEFAULT  # teach_*: settings from before 0.6
    chain = [first] + list(cfg.get("ai_fallbacks") or cfg.get("teach_fallbacks") or []) + local_models()
    seen, last = set(), None
    for m in chain:
        if m in seen:
            continue
        seen.add(m)
        try:
            return ask(prompt, m, json_mode), m
        except Exception as e:  # move on when a provider is out of quota or not signed in; stop on other errors
            last = e
            if not LIMIT_RE.search(str(e)) and not re.search(r"not found|no api key|unauthor|login|auth", str(e), re.I):
                raise
    raise RuntimeError("Every model failed: %s" % last)
