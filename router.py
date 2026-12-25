"""Which models may read what: the private-data rule for the desk's own AI steps.

- A model id "ollama/..." runs on this computer (local); every other id is an online service.
- "public" text (open papers, metadata) may go to any configured model. "private" text (PDFs you added yourself) goes
  only to local models, unless you allowed online models for private data in Settings → Private files.
- The order: the model chosen in the settings, else the desk's AI model, then its fallbacks, then local models."""
import json
import re

import aimodels

DEFAULTS = {"model": "", "private_external": False}


def settings(cfg):
    a = cfg.get("agent") if isinstance(cfg.get("agent"), dict) else {}
    return dict(DEFAULTS, **{k: v for k, v in a.items() if k in DEFAULTS})


def is_local(model):
    return str(model).startswith("ollama/")


def desk_model(cfg):
    """The AI you set up for the desk, called through Feynman (for example Claude)."""
    return cfg.get("ai_model") or aimodels.DEFAULT


def chain(cfg, data_class):
    """The models a call carrying data_class ("public" or "private") may use, in order: the model saved in the settings
    ("" or "feynman": your desk's AI through Feynman; "local" or a local model: local models only), else your desk's AI,
    then its fallbacks, then local models."""
    s = settings(cfg)
    locals_ = list(aimodels.local_models())
    prefer = s["model"]
    if prefer == "local":
        order = locals_
    elif prefer and prefer != "feynman" and is_local(prefer):
        order = [prefer] + locals_
    elif prefer and prefer != "feynman":
        order = [prefer] + list(cfg.get("ai_fallbacks") or []) + locals_
    else:
        order = [desk_model(cfg)] + list(cfg.get("ai_fallbacks") or []) + locals_
    out = []
    for m in order:
        if m and m not in out and (data_class != "private" or is_local(m) or s["private_external"]):
            out.append(m)
    return out


# ---------------------------------------------------------------- JSON replies
def parse_json(text):
    t = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M).strip()
    m = re.search(r"(\[.*\]|\{.*\})", t, re.S)
    return json.loads(m.group(1) if m else t)

