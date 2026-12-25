"""Academic Research Skills (ARS, github.com/Imbad0202/academic-research-skills, CC BY-NC 4.0, by Cheng-I Wu):
install, update and remove it inside Feynman from the app, and report what is installed.

ARS ships a Pi package (its own wrapper loads the original skills and exposes the /ars-* commands); Feynman runs on
Pi, so ARS is installed with Feynman's bundled Pi into ~/.feynman/agent. Two alias skills cover what the wrapper does
not: Feynman ships its own `deep-research` skill, which shadows ARS's, and the wrapper does not load `sr-screener`.
This is the same procedure as extras/install-academic-research-skills.sh, in Python so it also runs on Windows.
"""
import json
import os
import re
import shutil
import subprocess

import platforms

REPO = "github.com/Imbad0202/academic-research-skills"
REF = "v3.23.0"          # the release Research Desk was tested with (a tag: Pi cannot fetch short commit IDs)
VERSION = "3.23.0"       # ARS version at REF
LICENSE = "CC BY-NC 4.0"


def root():
    return os.path.join(platforms.feynman_agent_dir(), "git", *REPO.split("/"))


def _settings():
    try:
        with open(os.path.join(platforms.feynman_agent_dir(), "settings.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _pins():
    return [p for p in _settings().get("packages", []) if isinstance(p, str) and p.startswith("git:" + REPO)]


def installed_version():
    try:
        with open(os.path.join(root(), "README.md"), encoding="utf-8") as f:
            m = re.search(r"badge/version-v([0-9.]+)-", f.read(4000))
        return m.group(1) if m else ""
    except OSError:
        return ""


def commands():
    out = []
    d = os.path.join(root(), "commands")
    if not os.path.isdir(d):
        return out
    for f in sorted(os.listdir(d)):
        if not re.fullmatch(r"ars-[a-z0-9-]+\.md", f):
            continue
        try:
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                m = re.search(r"^description:\s*(.+)$", fh.read(3000), re.M)
        except OSError:
            m = None
        out.append({"name": f[:-3], "description": (m.group(1).strip() if m else "")})
    return out


def status(cfg):
    pins = _pins()
    ref = pins[0].rsplit("@", 1)[-1] if pins and "@" in pins[0] else ""
    ok = bool(pins) and os.path.isdir(root())
    ver = installed_version() if ok else ""
    return {"installed": ok, "ref": ref, "version": ver, "latest_ref": REF, "latest_version": VERSION,
            "update": ok and ref != REF, "license": LICENSE, "repo": "https://" + REPO,
            "aliases": all(os.path.isfile(os.path.join(platforms.feynman_agent_dir(), "skills", a, "SKILL.md"))
                           for a in ("ars-deep-research", "ars-sr-screener")),
            "commands": commands() if ok else [], "feynman": bool(platforms.pi_argv(cfg)),
            "git": bool(shutil.which("git"))}


def _pi(cfg, args, timeout=600):
    pi = platforms.pi_argv(cfg)
    if not pi:
        raise ValueError("Feynman is not installed, so there is nowhere to install Academic Research Skills.")
    env = platforms.child_env()
    env.update(PI_CODING_AGENT_DIR=platforms.feynman_agent_dir(), PI_SKIP_VERSION_CHECK="1")
    r = subprocess.run(pi + args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       env=env, creationflags=platforms.NO_WINDOW)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


ALIAS_NOTE = ("Resolve repository-relative ARS paths (shared/, scripts/, commands/, references/, agents/, templates/, "
              "deep-research/, academic-paper/, academic-paper-reviewer/, academic-pipeline/, sr-screener/) from `{root}`. "
              "Treat Claude Code tool names as capability names and use the equivalent Feynman tools: subagent tools for "
              "multi-agent roles (otherwise run roles sequentially and say so), web_search / fetch_content / alpha_* / "
              "feynman_science_database_search for literature search and verification (never claim a source was verified "
              "without fetching it). Ignore Claude-only `model` metadata and hooks; write-scope rules stay prompt-level.")
ALIASES = {
    "ars-deep-research": ("deep-research", "Academic Research Skills (ARS) deep-research agent team, 8 modes (full research, "
                          "quick brief, paper review, lit-review, fact-check, three-way scan, Socratic guided research, "
                          "systematic review). Use only when the user asks for ARS deep research; Feynman's own "
                          "deep-research skill is separate."),
    "ars-sr-screener": ("sr-screener", "Academic Research Skills (ARS) protocol-driven study screening for systematic, scoping "
                        "and rapid reviews. Use when the user asks to screen studies for a review."),
}


def _write_aliases():
    base = os.path.join(platforms.feynman_agent_dir(), "skills")
    r = root().replace("\\", "/")
    for name, (target, desc) in ALIASES.items():
        os.makedirs(os.path.join(base, name), exist_ok=True)
        with open(os.path.join(base, name, "SKILL.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("---\nname: %s\ndescription: %s\ndisable-model-invocation: true\n---\n\n# %s (alias)\n\n"
                    "Read `%s/%s/SKILL.md` now and follow it exactly: it is the source of truth.\n\n%s\n"
                    % (name, desc, name, r, target, ALIAS_NOTE.format(root=r)))


def install(cfg, ref=REF):
    if not re.fullmatch(r"[0-9a-zA-Z._-]{4,64}", ref or ""):
        raise ValueError("Bad version.")
    if not shutil.which("git"):
        raise ValueError("Git is needed to download Academic Research Skills. Install Git (git-scm.com), then try again.")
    log = []
    for old in _pins():  # one copy at a time: replace an older pin
        if old != "git:%s@%s" % (REPO, ref):
            log.append(_pi(cfg, ["remove", old])[1])
    code, out = _pi(cfg, ["install", "git:%s@%s" % (REPO, ref)])
    log.append(out)
    if code != 0 or not os.path.isdir(root()):
        raise ValueError("Pi could not install Academic Research Skills: " + " ".join(out.split())[-400:])
    _write_aliases()
    return "\n".join(l for l in log if l.strip())[-4000:]


def remove(cfg):
    log = [_pi(cfg, ["remove", p])[1] for p in _pins()]
    for name in ALIASES:
        shutil.rmtree(os.path.join(platforms.feynman_agent_dir(), "skills", name), ignore_errors=True)
    return "\n".join(log)[-2000:]


# ---------------------------------------------------------------- Write: hand a LaTeX project to an ARS mode
WRITE_ACTIONS = {
    "reviewer": ("/ars-reviewer", "Run a simulated peer-review panel on this paper."),
    "citation-check": ("/ars-citation-check", "Check every citation in this paper against its source and the bibliography."),
    "abstract": ("/ars-abstract", "Write the abstract and keywords for this paper."),
    "outline": ("/ars-outline", "Produce a detailed outline and evidence map of this paper."),
    "plan": ("/ars-plan", "Plan this paper chapter by chapter with me, starting from what is already written."),
    "revision-coach": ("/ars-revision-coach", "Turn the reviewer comments into a revision roadmap for this paper."),
    "rebuttal-audit": ("/ars-rebuttal-audit", "Audit my rebuttal draft against the reviewer comments for this paper."),
    "disclosure": ("/ars-disclosure", "Prepare the AI-use disclosure for this paper for the target venue."),
}


def write_prompt(action, proj_dir, main, files):
    """The message that starts a Feynman chat on a Write project: an ARS command plus where the files are."""
    if action not in WRITE_ACTIONS:
        raise ValueError("Unknown ARS action.")
    cmd, ask = WRITE_ACTIONS[action]
    stem = os.path.splitext(os.path.basename(main))[0]
    pdf = os.path.join(proj_dir, ".out", stem + ".pdf")
    lines = [cmd + " " + ask, "", "The paper is a LaTeX project in this folder: " + proj_dir,
             "Main file: " + os.path.join(proj_dir, *main.split("/"))]
    bibs = [f for f in files if f.lower().endswith(".bib")]
    if bibs:
        lines.append("Bibliography: " + ", ".join(os.path.join(proj_dir, *b.split("/")) for b in bibs))
    others = [f for f in files if f.lower().endswith(".tex") and f != main]
    if others:
        lines.append("Other sections: " + ", ".join(others[:20]))
    if os.path.isfile(pdf):
        lines.append("Latest compiled PDF: " + pdf)
    lines.append("Read the files directly. Do not edit them; put any changes in your reply for me to apply.")
    return "\n".join(lines)
