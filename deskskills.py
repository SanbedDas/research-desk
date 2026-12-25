"""Research Desk for Feynman: install, update and remove the desk's research skills (skills/rd-*) and its tools
(deskmcp.py, registered in Feynman's mcp.json as "research-desk"). Nothing changes in Feynman until the user presses
Install on the Skills page; Remove takes out exactly what Install put in."""
import json
import os
import re
import shutil
import sys

import platforms

APP = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(APP, "skills")
NAME = "research-desk"


def _agent(agent_dir=None):
    return agent_dir or platforms.feynman_agent_dir()


def bundled():
    if not os.path.isdir(SRC):
        return []
    out = []
    for d in sorted(os.listdir(SRC)):
        f = os.path.join(SRC, d, "SKILL.md")
        if os.path.isfile(f):
            with open(f, encoding="utf-8") as fh:
                m = re.search(r"^description:\s*(.+)$", fh.read(2000), re.M)
            desc = m.group(1).strip() if m else ""
            out.append({"name": d, "description": json.loads(desc) if desc.startswith('"') else desc})
    return out


def _mcp_path(agent_dir=None):
    return os.path.join(_agent(agent_dir), "mcp.json")


def _read_mcp(agent_dir=None):
    try:
        with open(_mcp_path(agent_dir), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _python():
    # the Windows server runs under pythonw.exe; the tools need a console Python to talk over stdin/stdout
    return re.sub(r"pythonw(\.exe)?$", lambda m: "python" + (m.group(1) or ""), sys.executable, flags=re.I)


def status(agent_dir=None):
    skills_dir = os.path.join(_agent(agent_dir), "skills")
    have = [s for s in bundled() if os.path.isfile(os.path.join(skills_dir, s["name"], "SKILL.md"))]
    entry = (_read_mcp(agent_dir).get("mcpServers") or {}).get(NAME)
    current = bool(entry) and os.path.abspath((entry.get("args") or [""])[0]) == os.path.join(APP, "deskmcp.py")
    return {"skills": bundled(), "installed_skills": len(have), "tools": bool(entry), "tools_current": current,
            "installed": bool(have) and bool(entry), "update": bool(entry) and (not current or len(have) < len(bundled()))}


def install(port, email="", agent_dir=None):
    agent = _agent(agent_dir)
    skills_dir = os.path.join(agent, "skills")
    os.makedirs(skills_dir, exist_ok=True)
    for s in bundled():
        dst = os.path.join(skills_dir, s["name"])
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(os.path.join(SRC, s["name"]), dst)
    cfg = _read_mcp(agent_dir)
    servers = cfg.setdefault("mcpServers", {})
    env = {"RESEARCH_DESK_URL": "http://127.0.0.1:%d" % int(port)}
    if email:
        env["RESEARCH_DESK_EMAIL"] = email  # polite-pool contact for OpenAlex, Crossref and Unpaywall
    servers[NAME] = {"command": _python(), "args": [os.path.join(APP, "deskmcp.py")], "env": env, "exposure": "direct",
                     "timeout": 60,
                     "description": "Research Desk: the user's Library, Notes, Equations and LaTeX papers, plus scholarly "
                                    "search (OpenAlex, Semantic Scholar, PubMed, Europe PMC, INSPIRE), paper details and "
                                    "citation checks."}
    os.makedirs(agent, exist_ok=True)
    tmp = _mcp_path(agent_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, _mcp_path(agent_dir))
    return status(agent_dir)


def remove(agent_dir=None):
    skills_dir = os.path.join(_agent(agent_dir), "skills")
    for s in bundled():
        shutil.rmtree(os.path.join(skills_dir, s["name"]), ignore_errors=True)
    cfg = _read_mcp(agent_dir)
    if NAME in (cfg.get("mcpServers") or {}):
        del cfg["mcpServers"][NAME]
        with open(_mcp_path(agent_dir), "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    return status(agent_dir)
