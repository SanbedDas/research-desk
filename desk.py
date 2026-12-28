#!/usr/bin/env python3
"""Research Desk: a local research companion for macOS, Linux and Windows.

Commands:
  desk.py serve            run the local web app on 127.0.0.1:<port>
  desk.py refresh          fetch new papers, rank them with Claude, notify
  desk.py init             create the database and load seed.json (safe to re-run)
  desk.py open             open the app window (starting the server if needed)
  desk.py doctor           show how Feynman and the app window were found on this computer
  desk.py talks            check the Talks sources now (the scheduled refresh does it once a week)
  desk.py talks-rescore    score the talks again after changing their topics in config.json

Python 3.9+.
"""
import base64
import datetime as dt
import functools
import http.client
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fychat  # noqa: E402  (chat bridge, next to this file)
import library  # noqa: E402  (library, BibTeX and paper graph)
import equations  # noqa: E402  (saved LaTeX equations)
import eqlinks  # noqa: E402  (equations of library papers and the same or close forms in other papers)
import reader  # noqa: E402  (the PDF reader: a paper's open PDF, highlights and notes, references)
import inbox  # noqa: E402  (the Research Inbox and the reading queue)
import journal  # noqa: E402  (the Research Journal)
import citectx  # noqa: E402  (the Citation Context Explorer)
import kgraph  # noqa: E402  (the Personal Research Knowledge Graph)
import home  # noqa: E402  (the Home screen: projects, reading, manuscripts, discoveries, open questions)
import peerid  # noqa: E402  (who a followed peer is; is each paper under their name theirs)
import scholar  # noqa: E402  (searching the literature like Google Scholar: OpenAlex, else Crossref)
import pdfimport  # noqa: E402  (importing a folder of PDFs, carefully: papers, supplementary files, duplicates)
import myresearch  # noqa: E402  (My research: the user's own papers and metrics)
import noteexport  # noqa: E402  (a note as Markdown, PDF or Word, and its images)
import notes  # noqa: E402  (notes and ideas on the desk)
import research  # noqa: E402  (research projects: memory, knowledge graph, timeline)
import storage  # noqa: E402  (where your files go: Settings -> Your files)
import collab  # noqa: E402  (shared projects with a code: collab*.py)
import radar  # noqa: E402  (Research Radar: watched institutions, journals and topics; briefings; trends)
import discover  # noqa: E402  (weak points in a research project, from its own links: no AI)
import extract  # noqa: E402  (suggestions for a research project from a paper, each quote checked against the paper)
import findings  # noqa: E402  (a paper's main findings in points, by Feynman, each quote checked against the paper)
import search  # noqa: E402  (search everything: the ⌘K palette)
import checks  # noqa: E402  (checking what an answer or a manuscript cites, without AI)
import addons  # noqa: E402  (separate apps the desk installs and runs, such as Research Travel)
import talks  # noqa: E402  (talks, lectures and podcasts on your topics, checked weekly)
import grounding  # noqa: E402  (sources for local models without tools)
import journals  # noqa: E402  (journal finder: OpenAlex, Wikidata, Wikipedia)
import deskskills  # noqa: E402  (Research Desk skills and tools, installed into Feynman)
import exports  # noqa: E402  (files made in a page, handed back for the save dialog)
import sharing  # noqa: E402  (shared projects: folder sync, Git, comments, project files)
import refs  # noqa: E402  (references for Write: .bib/RIS/CSL JSON, Zotero, Mendeley exports)
import platforms  # noqa: E402  (macOS / Linux / Windows differences)
import workspace  # noqa: E402  (chat projects, skills and custom instructions)
import migrations  # noqa: E402  (schema version and the numbered steps that update an older desk)
import ailog  # noqa: E402  (every model call recorded: purpose, model, outcome, time)
import aimodels  # noqa: E402  (model calls with fallbacks for the AI helpers)
import router as agentrouter  # noqa: E402  (which models may read your own PDFs: local ones unless you allowed online ones)
import writer  # noqa: E402  (LaTeX projects, compiling, SyncTeX)
import ars  # noqa: E402  (Academic Research Skills inside Feynman)
import updater  # noqa: E402  (Settings -> Updates)
import texengines  # noqa: E402  (pdfLaTeX / XeLaTeX / LuaLaTeX / Tectonic, TinyTeX)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.expanduser(os.environ.get("RESEARCH_DESK_HOME", "~/.research-desk"))
DB_PATH = os.path.join(DATA_DIR, "desk.sqlite3")
LOCK_PATH = os.path.join(DATA_DIR, "refresh.lock")
LOG_PATH = os.path.join(DATA_DIR, "desk.log")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
FEYNMAN_DIR = os.path.join(DATA_DIR, "feynman")
DEFAULT_LISTS = {"questions": "My questions", "methods": "Methods", "field": "My field", "background": "Background"}


def feed_lists(cfg):
    """The feed's categories, {key: label}; set in config.json as "lists" (setup suggests them)."""
    lists = cfg.get("lists") or DEFAULT_LISTS
    return lists if isinstance(lists, dict) and lists else DEFAULT_LISTS


# ---------------------------------------------------------------- utilities
def now():
    return dt.datetime.now().replace(microsecond=0).isoformat()


def log(msg):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (now(), msg))


def app_version():
    try:
        with open(os.path.join(APP_DIR, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0"


addons.setup(DATA_DIR, app_version(), log, storage)


def busy_now():
    """What would be cut short by a restart, or ''."""
    if any(c.streaming for c in list(fychat.CHATS.values())):
        return "A chat is still answering. Update when it has finished."
    with closing(db()) as con:
        r = con.execute("SELECT label, kind FROM jobs WHERE status IN ('queued','running')").fetchone()
    if r:
        return "“%s” is still running. Update when it has finished." % (r[0] or r[1])
    lock = platforms.FileLock(LOCK_PATH)
    free = lock.acquire()
    lock.release() if free else lock.f.close()
    return "" if free else "The feed is being refreshed. Update when it has finished."


def load_config():
    with open(os.path.join(APP_DIR, "config.default.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


def api_key():
    """The optional Anthropic key stored by the installer (Keychain / Credential Manager / Secret Service), else the
    environment."""
    return platforms.get_api_key()


def notify(title, body):
    platforms.notify(title, body, log)


def http_get(url, timeout=30, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": "research-desk/1.0 (personal literature tracker)"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (http.client.IncompleteRead, ConnectionError, TimeoutError, urllib.error.URLError) as e:
            if attempt == tries - 1 or getattr(e, "code", 0) in (400, 401, 403, 404):
                raise
            time.sleep(3 * (attempt + 1))  # arXiv drops connections under load; back off and retry


# ---------------------------------------------------------------- database
SCHEMA = """
CREATE TABLE IF NOT EXISTS papers(
  id TEXT PRIMARY KEY, title TEXT, authors TEXT, year TEXT, venue TEXT, url TEXT,
  abstract TEXT, source TEXT, list TEXT, kind TEXT, topic_id TEXT,
  closeness INTEGER DEFAULT 0, transfer INTEGER DEFAULT 0, why TEXT, method TEXT,
  status TEXT DEFAULT 'unread', vote INTEGER DEFAULT 0, added TEXT, expires TEXT, ord REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS seen(id TEXT PRIMARY KEY, at TEXT);
CREATE TABLE IF NOT EXISTS topics(id TEXT PRIMARY KEY, name TEXT, query TEXT, created TEXT, expires TEXT);
CREATE TABLE IF NOT EXISTS lessons(
  id TEXT PRIMARY KEY, title TEXT, source TEXT, problem TEXT, method TEXT, exercise TEXT,
  snippet TEXT, status TEXT DEFAULT 'todo', origin TEXT, paper_id TEXT, created TEXT, ord REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS flags(id TEXT PRIMARY KEY, title TEXT, body TEXT, resolved INTEGER DEFAULT 0, ord REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS profile(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS learnlog(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, trigger TEXT,
  fetched INTEGER, ranked INTEGER, added INTEGER, lessons INTEGER, calls INTEGER, error TEXT);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, kind TEXT, target TEXT, label TEXT, ref TEXT,
  status TEXT, created TEXT, started TEXT, finished TEXT, report TEXT, report_path TEXT, message TEXT, error TEXT,
  session_path TEXT);
CREATE TABLE IF NOT EXISTS peers(id TEXT PRIMARY KEY, name TEXT, note TEXT, query TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS refs(paper_id TEXT PRIMARY KEY, self_ids TEXT, refs TEXT, fetched TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS citers(paper_id TEXT, sort TEXT, data TEXT, fetched REAL, PRIMARY KEY(paper_id, sort));
"""


def db():
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


talks._DB = db  # the Talks check runs in its own thread with its own connection


def init_db():
    con = db()
    con.executescript(SCHEMA)
    if "peer_id" not in [r["name"] for r in con.execute("PRAGMA table_info(papers)")]:
        con.execute("ALTER TABLE papers ADD COLUMN peer_id TEXT")
    if "v" not in [r["name"] for r in con.execute("PRAGMA table_info(refs)")]:  # which lookup rule found the references
        con.execute("ALTER TABLE refs ADD COLUMN v INTEGER DEFAULT 1")
    if "year" not in [r["name"] for r in con.execute("PRAGMA table_info(refs)")]:  # when the paper was published (Crossref)
        con.execute("ALTER TABLE refs ADD COLUMN year INTEGER")
    if "xrefs" not in [r["name"] for r in con.execute("PRAGMA table_info(refs)")]:  # the publisher's reference list (Crossref)
        con.execute("ALTER TABLE refs ADD COLUMN xrefs TEXT")
    if "xtried" not in [r["name"] for r in con.execute("PRAGMA table_info(refs)")]:  # when refs_now last looked it up
        con.execute("ALTER TABLE refs ADD COLUMN xtried TEXT")
    if "session_path" not in [r["name"] for r in con.execute("PRAGMA table_info(jobs)")]:
        con.execute("ALTER TABLE jobs ADD COLUMN session_path TEXT")
    have = [r["name"] for r in con.execute("PRAGMA table_info(papers)")]
    for col, decl in (("in_library", "INTEGER DEFAULT 0"), ("tags", "TEXT DEFAULT ''"), ("notes", "TEXT DEFAULT ''"),
                      ("lib_added", "TEXT"), ("doi", "TEXT DEFAULT ''")):
        if col not in have:
            con.execute("ALTER TABLE papers ADD COLUMN %s %s" % (col, decl))
    con.execute("UPDATE papers SET list='library' WHERE kind='library' AND list!='library'")
    con.commit()
    library.fill_dois(con)
    peerid.init(con)  # (before the peers are matched again: it holds the papers checked as someone else's)
    for pr in rows(con, "SELECT id, name FROM peers"):  # match again with the current name rule (any order, spellings)
        tag_library(con, pr)
    con.commit()
    workspace.init(con, now())
    equations.init(con)
    eqlinks.init(con)
    reader.init(con)
    findings.init(con)
    pdfimport.init(con)
    ailog.init(con)
    inbox.init(con)
    journal.init(con)
    citectx.init(con)
    notes.init(con)
    journals.init(con)
    checks.init(con)
    talks.init(con)
    research.init(con)
    collab.init(con)
    radar.init(con)
    writer.init(con)
    con.commit()
    migrations.run(con, log)
    if con.execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 0:
        with open(os.path.join(APP_DIR, "seed.json"), encoding="utf-8") as f:
            seed = json.load(f)
        for k, v in seed["profile"].items():
            con.execute("INSERT INTO profile VALUES(?,?)", (k, v))
        for i, p in enumerate(seed["papers"]):
            con.execute("""INSERT OR IGNORE INTO papers(id,title,authors,year,venue,url,abstract,source,list,kind,
                why,status,vote,added,ord) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (p["id"], p["title"], p["authors"], p["year"], p["venue"], p["url"], "", "seed",
                         p["list"], "core", p["why"], "unread", 0, now(), i))
        for i, l in enumerate(seed["lessons"]):
            con.execute("""INSERT OR IGNORE INTO lessons(id,title,source,problem,method,exercise,snippet,status,origin,created,ord)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (l["id"], l["title"], l["source"], l["problem"], l["method"],
                                                  l["exercise"], "", "todo", "seed", now(), i))
        for i, f_ in enumerate(seed["flags"]):
            con.execute("INSERT OR IGNORE INTO flags VALUES(?,?,?,?,?)", (f_["id"], f_["title"], f_["body"], 0, i))
        con.commit()
    con.close()


def rows(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def profile_dict(con):
    p = {r["key"]: r["value"] for r in con.execute("SELECT * FROM profile")}
    p["log"] = [r["text"] for r in con.execute("SELECT text FROM learnlog ORDER BY id DESC LIMIT 8")]
    return p


def profile_text(con):
    p = profile_dict(con)
    return ("RESEARCHER PROFILE\nField: %s\nPublished work / background: %s\nCurrent questions: %s\nMethods they use: %s\n"
            "Recently learned: %s\nPapers they marked useful: %s\nPapers they marked not useful: %s") % (
        p.get("field", ""), p.get("paper", ""), p.get("current", ""), p.get("methods", ""), " | ".join(p["log"]),
        "; ".join(r["title"] for r in con.execute("SELECT title FROM papers WHERE vote=1 ORDER BY rowid DESC LIMIT 10")),
        "; ".join(r["title"] for r in con.execute("SELECT title FROM papers WHERE vote=-1 ORDER BY rowid DESC LIMIT 10")))


# ---------------------------------------------------------------- Claude
class Claude:
    """Talks to Claude through the Anthropic API when a key is stored, else through the Feynman CLI's own sign-in."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.calls = 0
        backend = cfg.get("claude_backend", "auto")
        key = api_key() if backend in ("auto", "api") else ""
        if key:
            import anthropic  # installed into the app's venv by install.sh
            self.client = anthropic.Anthropic(api_key=key)
        elif backend != "api" and feynman_bin(cfg):
            self.client = None
        else:
            raise RuntimeError("No Anthropic API key found and Feynman is not installed. Run install.sh again, "
                               "or install Feynman (github.com/companion-inc/feynman).")

    def ask(self, prompt, model=None, max_tokens=2000, system=None, messages=None):
        """One model call, recorded in ai_calls (ailog) whether it works or not."""
        self.calls += 1
        messages = messages or [{"role": "user", "content": prompt}]
        model = model or self.cfg["model_fast"]
        sent = "\n\n".join(([system] if system else []) + [str(m.get("content") or "") for m in messages])
        backend = "feynman" if self.client is None or ("/" in model and not model.startswith("anthropic/")) else "anthropic-api"
        t0 = time.time()
        try:
            if backend == "feynman":
                text = self._ask_feynman(model, system, messages)
            else:
                kw = dict(model=model.split("/", 1)[-1] or self.cfg["model_fast"], max_tokens=max_tokens, messages=messages)
                if system:
                    kw["system"] = system
                r = self.client.messages.create(**kw)
                text = "".join(getattr(b, "text", "") for b in r.content)
        except Exception as e:
            ailog.record(db, model, backend, sent, error=e, started=t0)
            raise
        ailog.record(db, model, backend, sent, reply=text, started=t0)
        return text

    def _ask_feynman(self, model, system, messages):
        parts = ["Answer directly from the text below. Do not use any tools, do not search, do not read or write files."]
        if system:
            parts.append("INSTRUCTIONS:\n" + system)
        if len(messages) == 1:
            parts.append(messages[0]["content"])
        else:
            parts.append("CONVERSATION SO FAR:\n" + "\n\n".join(
                "%s: %s" % ("USER" if m["role"] == "user" else "YOU", m["content"]) for m in messages)
                + "\n\nWrite your next reply to the USER's last message. Output only the reply.")
        os.makedirs(os.path.join(FEYNMAN_DIR, "calls"), exist_ok=True)
        model = model if "/" in model else "anthropic/" + model  # "google/...", "ollama/..." pass straight through
        p = subprocess.run(platforms.feynman_argv(self.cfg) + ["--no-session", "--model", model, "--thinking", "off",
                            "--prompt", "\n\n".join(parts)], cwd=os.path.join(FEYNMAN_DIR, "calls"),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, env=feynman_env(), timeout=600,
                           encoding="utf-8", errors="replace", creationflags=platforms.NO_WINDOW)
        text = clean_output(p.stdout)
        if p.returncode != 0 or not text:
            raise RuntimeError("Feynman call failed: " + (clean_output(p.stderr)[-300:] or "empty reply"))
        return text

    def ask_json(self, prompt, retry=True, **kw):
        text = self.ask(prompt + "\n\nRespond with JSON only, no prose, no code fences.", **kw)
        text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
        m = re.search(r"(\[.*\]|\{.*\})", text, re.S)
        try:
            return json.loads(m.group(1) if m else text)
        except ValueError:
            if not retry:
                raise
            return self.ask_json(prompt + "\n\nYour previous reply was not valid JSON. Escape every double quote "
                                 "and newline inside string values.", retry=False, **kw)


def calls_today(con):
    day = dt.date.today().isoformat()
    r = con.execute("SELECT COALESCE(SUM(calls),0) FROM runs WHERE at >= ?", (day,)).fetchone()[0]
    return r or 0


# ---------------------------------------------------------------- sources
ATOM = {"a": "http://www.w3.org/2005/Atom"}


def arxiv_search(query, max_results):
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({
        "search_query": query, "sortBy": "submittedDate", "sortOrder": "descending",
        "start": 0, "max_results": max_results})
    root = ET.fromstring(http_get(url))
    out = []
    for e in root.findall("a:entry", ATOM):
        aid = (e.findtext("a:id", "", ATOM) or "").rsplit("/abs/", 1)[-1]
        aid = re.sub(r"v\d+$", "", aid)
        if not aid:
            continue
        names = [a.findtext("a:name", "", ATOM) for a in e.findall("a:author", ATOM)]
        out.append({
            "id": "arxiv:" + aid,
            "title": " ".join((e.findtext("a:title", "", ATOM) or "").split()),
            "abstract": " ".join((e.findtext("a:summary", "", ATOM) or "").split()),
            "authors": ", ".join(names[:6]), "all_authors": names,
            "cats": [c.get("term", "") for c in e.findall("a:category", ATOM)],
            "year": (e.findtext("a:published", "", ATOM) or "")[:4],
            "venue": "arXiv " + aid, "url": "https://arxiv.org/abs/" + aid, "source": "arxiv",
            "doi": (e.findtext("{http://arxiv.org/schemas/atom}doi", "") or "").strip()})
    return out


def arxiv_core_query(cfg):
    cats = " OR ".join("cat:" + c for c in cfg.get("arxiv_categories") or [])
    terms = " OR ".join('abs:"%s"' % t for t in cfg.get("search_terms") or [])
    if cats and terms:
        return "(%s) AND (%s)" % (cats, terms)
    return "(%s)" % (cats or terms) if (cats or terms) else ""


def arxiv_topic_query(text):
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", text) if w.lower() not in
             {"the", "and", "for", "with", "from", "into", "that", "this", "how", "what", "are"}]
    return " AND ".join("all:%s" % w for w in words[:6]) or 'all:"%s"' % text


def biorxiv_recent(cfg, days=3):
    end = dt.date.today()
    start = end - dt.timedelta(days=days)
    out, cursor = [], 0
    cats = set(c.lower() for c in cfg["biorxiv_categories"])
    for _ in range(60):  # the whole window: bioRxiv lists oldest first, so stopping early would miss the newest
        url = "https://api.biorxiv.org/details/biorxiv/%s/%s/%d" % (start.isoformat(), end.isoformat(), cursor)
        data = json.loads(http_get(url))
        coll = data.get("collection", [])
        msg = (data.get("messages") or [{}])[0]
        for p in coll:
            if (p.get("category") or "").lower() not in cats:
                continue
            doi = p.get("doi", "")
            # bioRxiv lists authors as "Surname, F.; Surname, F."; store them as "F. Surname"
            names = [" ".join(reversed([x.strip() for x in a.split(",", 1)])) for a in (p.get("authors") or "").split(";") if a.strip()]
            out.append({"id": "doi:" + doi, "title": p.get("title", ""), "abstract": p.get("abstract", ""),
                        "authors": ", ".join(names[:6]), "all_authors": names,
                        "year": (p.get("date") or "")[:4], "venue": "bioRxiv",
                        "url": "https://doi.org/" + doi, "source": "biorxiv"})
        cursor += len(coll)
        if not coll or cursor >= int(msg.get("total") or 0):
            break
        time.sleep(0.5)
    return out


@functools.lru_cache(maxsize=16384)
def _name_parts(name):
    if name.count(",") == 1:  # "Moreau, Lucien" (surname first, as some records write it) is "Lucien Moreau"
        last, first = name.split(",")
        if first.strip() and last.strip():
            name = first.strip() + " " + last.strip()
    n = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return tuple(re.findall(r"[a-z][a-z'\-]*", n.replace(".", " ")))


def name_parts(name):
    return list(_name_parts(name or ""))


def name_key(name):
    """(surname, first initial) for matching "Roland G. Halden" with "R. G. Halden"."""
    parts = name_parts(name)
    return (parts[-1], parts[0][0]) if len(parts) >= 2 else ("", "")


def _given_match(x, y):
    """One given name against another: the same, an initial of it, or the same name spelt a little differently
    (Cristina, Christina)."""
    if x == y:
        return "full" if len(x) > 1 else "initial"
    if len(x) == 1 or len(y) == 1:
        return "initial" if x[0] == y[0] else None
    import difflib
    return "full" if x[0] == y[0] and difflib.SequenceMatcher(None, x, y).ratio() >= 0.85 else None


def same_person(author, peer_name):
    """The surnames agree, and the given names agree in any order: each given name of the shorter list matches one of
    the other (the same, an initial of it, or a small spelling difference). With different numbers of given names,
    either the first ones must match or two full names must: "M. Cristina Bellandi" is "Christina M. Bellandi" and
    "R. Halden" is "Roland G. Halden", but "J. Smith" is not "Anne J. Smith", and Weilan Lu is not Wei Lu."""
    a, p = _name_parts(author or ""), _name_parts(peer_name or "")
    if len(a) < 2 or len(p) < 2 or a[-1] != p[-1]:
        return False
    ga, gp = a[:-1], p[:-1]
    short, long_ = (ga, gp) if len(ga) <= len(gp) else (gp, ga)
    import itertools
    for perm in itertools.permutations(range(len(long_)), len(short)):
        kinds = [_given_match(short[i], long_[j]) for i, j in enumerate(perm)]
        if all(kinds) and (len(short) == len(long_) or perm[0] == 0 or "full" in kinds):
            return True
    return False


def by_peer(author_names, peer_name):
    return any(same_person(a, peer_name) for a in author_names)


def peer_query(name):
    # The exact name finds most papers; Surname_F_M catches "J. F. Brady". A bare Surname_F drowns in homonyms,
    # so it is only added when middle initials make it specific.
    n = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    parts = re.findall(r"[A-Za-z][A-Za-z'\-]*", n.replace(".", " "))
    if len(parts) < 3:
        return 'au:"%s"' % " ".join(n.split())
    return 'au:"%s" OR au:%s_%s' % (" ".join(n.split()), parts[-1].replace("'", ""), "_".join(p[0] for p in parts[:-1]))


def peer_search(peer, cfg):
    """A peer's recent arXiv papers: author search, then keep exact name matches in the researcher's fields
    from the last few years."""
    cats = set(cfg.get("arxiv_categories") or []) | set(cfg.get("peer_categories") or [])
    n = int(cfg.get("peer_since_years", 3) or 0)
    since = dt.date.today().year - n if n > 0 else 0  # 0: any time (Peers → Recent means)
    return [c for c in arxiv_search(peer["query"], cfg.get("peer_max_results", 40))
            if by_peer(c["all_authors"], peer["name"]) and (c["year"] or "0") >= str(since)
            and (not cats or any(x in cats or x.split(".")[0] in cats for x in c["cats"]))]


def keyword_score(p, terms):
    text = (p["title"] + " " + p["abstract"]).lower()
    return sum(text.count(t.lower()) for t in terms) + 2 * sum(t.lower() in p["title"].lower() for t in terms)


def keyword_rank(con, cfg, batch, terms, why_no_ai="set up Feynman for reasons written to you"):
    """The feed without a model: papers that name the search terms (and every followed peer's paper) are added, scored
    by how many terms they name, with a plain reason. Used when Feynman or an API key is not set up."""
    lists = feed_lists(cfg)
    lst = next(iter(lists), "questions")
    added = []
    for c in batch:
        text = (c["title"] + " " + (c.get("abstract") or "")).lower()
        hits = [t for t in terms if t.lower() in text]
        if not hits and not c.get("peer_id"):
            continue
        cl = min(3, len(hits) + (1 if any(t.lower() in c["title"].lower() for t in hits) else 0))
        why = ("Names your search terms: %s. Ranked without AI: %s." % (", ".join(hits[:4]), why_no_ai)
               if hits else "A paper by someone you follow.")
        con.execute("""INSERT OR IGNORE INTO papers(id,title,authors,year,venue,url,abstract,source,list,kind,topic_id,peer_id,
            closeness,transfer,why,method,status,vote,added,expires,ord,watch,project) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (c["id"], c["title"], c["authors"], c["year"], c["venue"], c["url"], c.get("abstract") or "", c["source"], lst,
                     "peer" if c.get("peer_id") else ("topic" if c.get("topic_id") else "feed"), None if c.get("peer_id") else c.get("topic_id"),
                     c.get("peer_id"), cl, 0, why, "", "unread", 0, now(), None, time.time(), c.get("watch") or "", ""))
        library.set_journal_doi(con, c["id"], c.get("doi") or "")
        added.append(dict(c, closeness=cl, transfer=0, method=""))
    con.commit()
    return added


# ---------------------------------------------------------------- refresh
RANK_PROMPT = """{profile}

Below are new papers. Judge each ONLY from its title and abstract; do not invent details.
For each, score:
- closeness 0-3: how directly it bears on the researcher's CURRENT questions
- transfer 0-3: whether it contains a method, analysis or tool they could reuse (even from another field)
Also give:
- list: the best-fitting category key, one of: {lists}
- why: one sentence written to this researcher, concrete, no hype
- method: short name of the reusable method if transfer >= 2, else ""
- project: the id of the active research project it bears on most directly, or "" (see the projects above, if any)
Return a JSON array of objects with keys id, closeness, transfer, list, why, method, project. Include every id.

PAPERS:
{papers}"""


def refresh(trigger="manual"):
    ailog.set_purpose("feed ranking")
    os.makedirs(DATA_DIR, exist_ok=True)
    lock = platforms.FileLock(LOCK_PATH)
    if not lock.acquire():
        lock.f.close()
        return {"ok": False, "error": "A refresh is already running."}
    cfg = load_config()
    con = db()
    stats = {"fetched": 0, "ranked": 0, "added": 0, "lessons": 0, "calls": 0, "error": ""}
    try:
        if calls_today(con) >= cfg["max_claude_calls_per_day"]:
            raise RuntimeError("Daily Claude call limit reached (%d). Raise max_claude_calls_per_day in config."
                               % cfg["max_claude_calls_per_day"])
        candidates, errors = [], []
        # core feed
        if not arxiv_core_query(cfg):
            errors.append("Set up your interests first (Profile > Feed set-up).")
        else:
            try:
                candidates += [dict(c, topic_id=None) for c in arxiv_search(arxiv_core_query(cfg), cfg["arxiv_max_results"])]
            except Exception as e:
                errors.append("arXiv: %s" % e)
        # topic feeds
        con.execute("DELETE FROM topics WHERE expires < ?", (now(),))
        con.commit()  # never hold a write open across the network calls below: the server and the pages wait on it
        for t in rows(con, "SELECT * FROM topics"):
            time.sleep(3)  # arXiv asks for a pause between API calls
            try:
                candidates += [dict(c, topic_id=t["id"]) for c in arxiv_search(t["query"], 30)]
            except Exception as e:
                errors.append("arXiv topic '%s': %s" % (t["name"], e))
        if cfg.get("use_biorxiv"):
            try:
                candidates += [dict(c, topic_id=None) for c in biorxiv_recent(cfg)]
            except Exception as e:
                errors.append("bioRxiv: %s" % e)
        # Radar: watched institutions, journals and topics, and journals beyond arXiv for the search terms (OpenAlex)
        try:
            found, problems = radar.watch_candidates(con, cfg)
            candidates += found
            errors += problems
        except Exception as e:
            errors.append("OpenAlex: %s" % e)
        # peers: their recent papers, checked against the library rather than `seen`, so a newly followed
        # peer's earlier papers are picked up even if a past refresh skipped them
        peers = rows(con, "SELECT * FROM peers")
        peer_cands = []
        for pr in peers:
            time.sleep(3)
            try:
                found = [c for c in peer_search(pr, cfg) if not con.execute("SELECT 1 FROM papers WHERE id=?", (c["id"],)).fetchone()]
                if found:  # is it this person, or someone else with the name? (peerid: OpenAlex record, co-authors)
                    no = peerid.rejected(con, pr["id"])
                    confirmed = [dict(r) for r in con.execute(
                        "SELECT p.id, p.authors FROM papers p JOIN peer_checks c ON c.paper_id=p.id WHERE c.peer_id=? AND c.status='yes'", (pr["id"],))]
                    for c in found:
                        if c["id"] in no:
                            continue
                        st, why, how = peerid.check(con, cfg, dict(pr), dict(c, authors=", ".join(c["all_authors"])), same_person, confirmed)
                        con.execute("INSERT OR REPLACE INTO peer_checks VALUES(?,?,?,?,?,?)", (pr["id"], c["id"], st, why, how, now()))
                        con.commit()  # no write held open across the next network call
                        if st != "no":
                            try:  # published since? then the journal version: its DOI, journal and year
                                pub = peerid.published(con, cfg, c)
                            except RuntimeError:
                                pub = None
                            if pub:
                                c = dict(c, doi=pub["doi"], venue=pub["venue"] or c["venue"], year=pub["year"] or c["year"])
                            peer_cands.append(dict(c, topic_id=None, peer_id=pr["id"]))
            except Exception as e:
                errors.append("arXiv peer '%s': %s" % (pr["name"], e))
        stats["fetched"] = len(candidates) + len(peer_cands)

        # drop anything seen before; dedupe within this batch
        fresh, ids = [], set()
        for c in peer_cands + candidates:
            if c["id"] in ids or (not c.get("peer_id") and con.execute("SELECT 1 FROM seen WHERE id=?", (c["id"],)).fetchone()):
                continue
            ids.add(c["id"])
            if not c.get("peer_id"):
                c["peer_id"] = next((pr["id"] for pr in peers if by_peer(c.get("all_authors", []), pr["name"])
                                     and c["id"] not in peerid.rejected(con, pr["id"])), None)
            fresh.append(c)
        terms = cfg["search_terms"]
        # take peers' papers round-robin (each list is newest first) so one prolific peer cannot crowd out the rest
        by_pid = {}
        for c in fresh:
            if c["peer_id"]:
                by_pid.setdefault(c["peer_id"], []).append(c)
        peer = [c for rnd in range(max(map(len, by_pid.values()), default=0)) for lst in by_pid.values() if rnd < len(lst)
                for c in [lst[rnd]]]
        core = sorted([c for c in fresh if not c["topic_id"] and not c["peer_id"] and not c.get("watch")], key=lambda c: -keyword_score(c, terms))
        topic = [c for c in fresh if c["topic_id"] and not c["peer_id"]]
        watched = sorted([c for c in fresh if c.get("watch") and not c["topic_id"] and not c["peer_id"]], key=lambda c: -keyword_score(c, terms))
        # at most max_papers_per_refresh in total: peers and topics get a small share, the main feed fills the rest
        total = int(cfg.get("max_papers_per_refresh", 10))
        batch = (peer[:cfg.get("max_peer_candidates_per_refresh", 4)] + watched[:cfg.get("max_watch_candidates_per_refresh", 3)]
                 + topic[:cfg["max_topic_candidates_per_refresh"]])
        batch = batch[:total] + core[:max(0, min(cfg["max_candidates_per_refresh"], total - len(batch)))]
        judged = set()  # seen = judged (ranked, or ranked by the search terms), not merely fetched: papers that did not
        # fit in this refresh's batch, or whose ranking call failed, are considered again next time

        added = []
        try:
            claude = Claude(cfg) if batch else None
        except RuntimeError as e:  # no model signed in: keep the feed going, ranked by the search terms alone
            claude = None
            added = keyword_rank(con, cfg, batch, terms)
            judged.update(c["id"] for c in batch)
            stats["ranked"] = stats["added"] = len(added)
            errors.append("Ranked by your search terms only (no AI): %s" % e)
        if batch and claude:
            projtxt, project_ids = radar.projects_text(con)
            ptxt = profile_text(con) + ("\n\n" + projtxt if projtxt else "")
            for i in range(0, len(batch), 15):
                chunk = batch[i:i + 15]
                listing = "\n\n".join("id: %s\ntitle: %s\nabstract: %s" % (c["id"], c["title"], c["abstract"][:1400])
                                      for c in chunk)
                try:
                    lists = ", ".join('"%s" (%s)' % kv for kv in feed_lists(cfg).items())
                    scored = claude.ask_json(RANK_PROMPT.format(profile=ptxt, papers=listing, lists=lists), max_tokens=3000)
                except Exception as e:
                    errors.append("ranking: %s" % e)
                    continue
                judged.update(c["id"] for c in chunk)
                by_id = {c["id"]: c for c in chunk}
                if isinstance(scored, dict):  # some models wrap the list: {"papers": [...]}
                    scored = next((v for v in scored.values() if isinstance(v, list)), [scored] if "id" in scored else [])
                for s in scored if isinstance(scored, list) else []:
                    c = by_id.get(s.get("id"))
                    if not c:
                        continue
                    stats["ranked"] += 1
                    cl, tr = int(s.get("closeness", 0) or 0), int(s.get("transfer", 0) or 0)
                    if cl + tr < cfg["min_score_to_keep"] and not c["peer_id"]:  # a followed peer's papers are always kept
                        continue
                    lists = feed_lists(cfg)
                    lst = s.get("list") if s.get("list") in lists else ("methods" if "methods" in lists else list(lists)[-1])
                    topic_row = con.execute("SELECT expires FROM topics WHERE id=?", (c["topic_id"],)).fetchone() if c["topic_id"] else None
                    con.execute("""INSERT OR IGNORE INTO papers(id,title,authors,year,venue,url,abstract,source,list,kind,
                        topic_id,peer_id,closeness,transfer,why,method,status,vote,added,expires,ord,watch,project)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                (c["id"], c["title"], c["authors"], c["year"], c["venue"], c["url"], c["abstract"],
                                 c["source"], lst, "peer" if c["peer_id"] else ("topic" if c["topic_id"] else "feed"),
                                 None if c["peer_id"] else c["topic_id"], c["peer_id"], cl, tr,
                                 str(s.get("why", "")), str(s.get("method", "")), "unread", 0, now(),
                                 topic_row["expires"] if topic_row and not c["peer_id"] else None, time.time(),
                                 c.get("watch") or "", s.get("project") if s.get("project") in project_ids else ""))
                    library.set_journal_doi(con, c["id"], c.get("doi") or "")
                    added.append(dict(c, closeness=cl, transfer=tr, method=str(s.get("method", ""))))
                con.commit()
            stats["added"] = len(added)
            if not stats["ranked"] and any(e.startswith("ranking:") for e in errors):
                # every ranking call failed (signed out, out of quota, offline): the feed still gets the papers
                added = keyword_rank(con, cfg, batch, terms, "the AI model could not be reached (sign in to Feynman again)")
                judged.update(c["id"] for c in batch)
                stats["added"] = len(added)
                errors.append("Ranked by your search terms only: the AI model could not be reached.")

            con.commit()
            stats["calls"] = claude.calls
        for i in judged:
            con.execute("INSERT OR IGNORE INTO seen VALUES(?,?)", (i, now()))
        con.commit()

        stats["error"] = "; ".join(errors)
        if stats["added"] or stats["lessons"]:
            best = max(added, key=lambda a: a["closeness"] + a["transfer"]) if added else None
            body = "%d new paper%s" % (stats["added"], "" if stats["added"] == 1 else "s")
            if best:
                body += ". Top: " + best["title"]
            notify("Research Desk", body)
        elif trigger == "manual":
            notify("Research Desk", "Nothing new worth your time." + (" Errors: " + stats["error"] if stats["error"] else ""))
        elif stats["error"]:
            notify("Research Desk", "Refresh had problems: " + stats["error"][:150])
        period = radar.due(con, cfg) if stats["added"] else None
        if period:  # the daily or weekly briefing, when the user asked for one and this period has none yet
            try:
                ailog.set_purpose("briefing")
                r = radar.make_briefing(con, cfg, lambda prompt: aimodels.call(ai_ask, cfg, prompt, json_mode=True),
                                        profile_text(con), period, now())
                notify("Research Desk", "Your %s research briefing is ready." % ("daily" if period == "daily" else "weekly"))
                log("briefing %s" % json.dumps(r))
            except Exception as e:
                log("briefing failed: %s" % e)
    except Exception as e:
        stats["error"] = str(e)
        notify("Research Desk", "Refresh failed: " + str(e)[:180])
    finally:
        con.execute("INSERT INTO runs(at,trigger,fetched,ranked,added,lessons,calls,error) VALUES(?,?,?,?,?,?,?,?)",
                    (now(), trigger, stats["fetched"], stats["ranked"], stats["added"], stats["lessons"], stats["calls"], stats["error"]))
        con.commit()
        con.close()
        log("refresh %s %s" % (trigger, json.dumps(stats)))
        lock.release()
    stats["ok"] = not stats["error"]
    return stats


# ---------------------------------------------------------------- peers
PEER_PROMPT = """{profile}

Below are papers in this researcher's library, with their authors. Suggest up to 8 researchers (group leaders or
frequent authors) whose own research programme most closely parallels this researcher's: similar systems, models or
questions, so that following all of their new papers would be worthwhile.
Rules: only people who appear in the author lists below. Not the authors of the researcher's own published paper
(that is the researcher and their collaborators). Not these people, who are already followed: {followed}.
Return a JSON array of objects with keys:
- name: the person's full name as usually written on papers (e.g. "Roland G. Halden"); the surname must match the list below
- why: one sentence written to this researcher on how that person's work parallels theirs, concrete, no hype
- papers: ids of papers below that they authored

PAPERS:
{papers}"""


def tag_library(con, peer):
    no = peerid.rejected(con, peer["id"])
    for r in rows(con, "SELECT id, authors FROM papers WHERE peer_id IS NULL"):
        if r["id"] not in no and by_peer((r["authors"] or "").split(", "), peer["name"]):
            con.execute("UPDATE papers SET peer_id=? WHERE id=?", (peer["id"], r["id"]))


def add_peer(con, name, note="", openalex=""):
    name = " ".join(name.split())[:120]
    if not name_key(name)[0]:
        raise ValueError("Give a full name, e.g. Roland G. Halden.")
    for r in rows(con, "SELECT name FROM peers"):
        if name_key(r["name"]) == name_key(name) or same_person(r["name"], name):
            raise ValueError("You already follow %s." % r["name"])
    peer = {"id": "p%d" % (time.time() * 1000), "name": name, "note": note[:600], "query": peer_query(name)}
    con.execute("INSERT INTO peers VALUES(?,?,?,?,?)", (peer["id"], name, peer["note"], peer["query"], now()))
    if re.fullmatch(r"A\d+", openalex or ""):  # picked from OpenAlex's list as you typed: that person, not just the name
        try:
            peerid.set_identity(con, load_config(), peer["id"], [openalex], "you", now())
        except (ValueError, RuntimeError):
            pass
    tag_library(con, peer)
    return peer


PEER_NAMES = {}  # OpenAlex answers per typed text, for this session


def peer_names(con, q):
    """Names to follow as you type: authors of papers already on your desk first (no network), then researchers from
    OpenAlex (the typed text is sent to OpenAlex). The text may name a place: "Lena Vogel ETHZ", "Lena Vogel Zurich",
    "Lena Vogel, ETH Zurich": then only researchers who worked there. OpenAlex's people are ranked by how close their
    fields are to yours, so the namesake in your field comes first. Names you already follow are left out."""
    q = " ".join(q.split())[:120]
    if not name_parts(q):
        return {"local": [], "openalex": [], "error": "", "place": None, "name": q}
    followed = [r["name"] for r in rows(con, "SELECT name FROM peers")]
    import difflib

    def word_ok(t, parts):  # a typed word starts a word of the name, or is that word spelt a little differently
        return any(w.startswith(t) or len(t) >= 4 and len(w) >= 4 and t[0] == w[0] and difflib.SequenceMatcher(None, t, w).ratio() >= 0.8
                   for w in parts)

    def on_desk(text):
        typed = name_parts(text)
        if not typed:
            return []
        groups = []  # [{name (most used spelling), papers, spellings{}}], one per person
        longest = max(typed, key=len)
        for r in con.execute("SELECT authors FROM papers WHERE authors LIKE ? OR authors LIKE ?", ("%" + longest[:3] + "%", "%" + typed[-1][:3] + "%")):
            for a in (r[0] or "").split(","):
                a = " ".join(a.split())
                parts = name_parts(a)
                # every typed word, in any order: "halden r" finds Roland G. Halden, "christina bellandi" M. Cristina Bellandi
                if len(parts) < 2 or not all(word_ok(t, parts) for t in typed):
                    continue
                g = next((g for g in groups if same_person(a, g["first"])), None)
                if not g:
                    g = {"first": a, "papers": 0, "spellings": {}}
                    groups.append(g)
                g["papers"] += 1
                g["spellings"][a] = g["spellings"].get(a, 0) + 1
        out = []
        for g in sorted(groups, key=lambda g: -g["papers"]):
            if any(same_person(g["first"], f) for f in followed):
                continue
            sp = sorted(g["spellings"].items(), key=lambda x: (-x[1], -len(x[0])))
            out.append({"name": sp[0][0], "papers": g["papers"], "also": [x[0] for x in sp[1:4]]})
            if len(out) >= 6:
                break
        return out

    cfg, err, place, name = load_config(), "", None, q
    local = on_desk(q)
    if not local and len(q.split()) >= 3 or "," in q:  # "Lena Vogel ETHZ": a name, then a place
        try:
            name, place = peerid.split_query(con, cfg, q, lambda head, tail: bool(on_desk(" ".join(head + tail))))
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]
        if name != q:
            local = on_desk(name)
    oa = []
    if len(name) >= 3:
        typed = name_parts(name)
        try:
            people = peerid.find_people(con, cfg, name, place) if len(typed) >= 2 else []
            if not place:  # what OpenAlex suggests while a word is still being typed ("Lena Vo")
                key = name.lower()
                if key not in PEER_NAMES:
                    res = journals._oa(cfg, "/autocomplete/authors", {"q": name}).get("results") or []
                    PEER_NAMES[key] = [{"openalex": (x.get("id") or "").rsplit("/", 1)[-1], "name": x.get("display_name") or "",
                                        "inst": x.get("hint") or "", "works": x.get("works_count") or 0, "topics": [], "near": []}
                                       for x in res[:8] if x.get("display_name")]
                ids = {p["openalex"] for p in people}
                people += [x for x in PEER_NAMES[key] if x["openalex"] not in ids]
        except Exception as e:  # noqa: BLE001  (offline, or OpenAlex's budget used up: the desk's own names still show)
            err = str(e)[:200]
            people = []
        have = [x["name"] for x in local] + followed
        for x in people:
            parts = name_parts(x["name"])
            if not all(word_ok(t, parts) for t in typed) or any(same_person(x["name"], h) for h in have):
                continue
            oa.append({"id": x["openalex"], "name": x["name"], "hint": x.get("inst") or "", "works": x.get("works"),
                       "topics": x.get("topics") or [], "near": bool(x.get("near"))})
            if len(oa) >= 8:
                break
    return {"local": local, "openalex": oa, "error": err, "place": place, "name": name}


PEER_AI_PROMPT = """A researcher wants to follow someone and typed: "{text}"

About the researcher (to judge whose work is relevant to them):
{profile}

Researchers OpenAlex lists with that name{where}, each with an id, institution, topics and number of works:
{cands}

Which of these is the person they most likely mean? Use every clue in what they typed (a place, an abbreviation such as
ETHZ for ETH Zurich, a field, a co-author) and how close each person's work is to theirs. Choose only from the ids
above; never invent a person. If none fits, return no matches.
Return JSON: {{"matches": [{{"id": "A...", "why": "one short sentence"}}], "reading": "how you read what they typed, in a few words"}}
with at most 3 matches, the best first."""


def peer_names_ai(con, q):
    """The AI (through Feynman) picks, among OpenAlex's researchers with the name, the one the typed text means. It
    sees the text, your profile and the candidates' public records, and may only choose among them."""
    ailog.set_purpose("finding a peer")
    cfg = load_config()
    if calls_today(con) >= cfg["max_claude_calls_per_day"]:
        raise RuntimeError("Daily AI call limit reached.")
    q = " ".join(q.split())[:200]
    name, place = peerid.split_query(con, cfg, q, lambda head, tail: False)
    cands = peerid.find_people(con, cfg, name, place, n=15)
    if place and len(cands) < 3:  # the place may be read wrongly: also everyone with the name
        ids = {c["openalex"] for c in cands}
        cands += [c for c in peerid.find_people(con, cfg, name, None, n=15) if c["openalex"] not in ids]
    if not cands:
        return {"matches": [], "reading": "No researcher with that name in OpenAlex.", "model": ""}
    lines = "\n".join("- %s: %s | %s | %s | %d works" % (c["openalex"], c["name"], c["inst"] or "institution unknown",
                                                          ", ".join(c["topics"]), c["works"]) for c in cands[:15])
    c = Claude(cfg)
    out = c.ask_json(PEER_AI_PROMPT.format(text=q, profile=profile_text(con)[:2500], cands=lines,
                                           where=" at %s" % place["name"] if place else ""), model=cfg["model_fast"], max_tokens=800)
    by = {x["openalex"]: x for x in cands}
    matches = []
    for m in (out.get("matches") if isinstance(out, dict) else None) or []:
        x = by.get(str(m.get("id") or ""))
        if x and x["openalex"] not in [y["id"] for y in matches]:  # only people OpenAlex listed
            matches.append({"id": x["openalex"], "name": x["name"], "hint": x["inst"], "works": x["works"], "topics": x["topics"],
                            "orcid": x["orcid"], "why": str(m.get("why") or "")[:300]})
    return {"matches": matches[:3], "reading": str((out or {}).get("reading") or "")[:200] if isinstance(out, dict) else "",
            "model": cfg["model_fast"]}


def peer_shared(con):
    """Your own papers (My research, from OpenAlex) written with each peer: {setup, by_peer: {peer id: [paper]}}.
    A library paper that is one of yours but has no authors (a PDF that could not be identified) gets its authors,
    year, DOI and venue from your record: empty fields only, nothing is overwritten."""
    cfg = load_config()
    try:
        prof = myresearch.profile(con, cfg)
    except (RuntimeError, ValueError) as e:
        return {"setup": True, "by_peer": {}, "error": str(e)[:200]}
    if not prof.get("setup"):
        return {"setup": False, "by_peer": {}}
    norm = lambda t: re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()
    desk_by_title, desk_by_doi = {}, {}
    for r in con.execute("SELECT id, title, authors, doi, year, venue FROM papers"):
        desk_by_title.setdefault(norm(r["title"]), dict(r))
        if r["doi"]:
            desk_by_doi[r["doi"].lower()] = dict(r)
    filled = 0
    works = []
    for w in prof["papers"]:
        d = desk_by_doi.get((w.get("doi") or "").lower()) if w.get("doi") else None
        if not d:
            t = norm(w["title"])
            d = desk_by_title.get(t) or next((v for k, v in desk_by_title.items() if len(k) > 30 and (k.startswith(t) or t.startswith(k))), None)
        if d and not (d["authors"] or "").strip():
            con.execute("UPDATE papers SET authors=?, year=COALESCE(NULLIF(year,''), ?), doi=COALESCE(NULLIF(doi,''), ?), "
                        "venue=COALESCE(NULLIF(venue,''), ?) WHERE id=?", (", ".join(w["authors"]), w["year"], w["doi"] or "", w["venue"] or "", d["id"]))
            filled += 1
        works.append(dict(w, desk_id=d["id"] if d else ""))
    if filled:
        con.commit()
        for pr in rows(con, "SELECT id, name FROM peers"):
            tag_library(con, pr)
        con.commit()
    out = {}
    for pr in rows(con, "SELECT id, name FROM peers"):
        mine = [{"title": w["title"], "year": w["year"], "venue": w["venue"], "doi": w["doi"], "desk_id": w["desk_id"]}
                for w in works if any(same_person(a, pr["name"]) for a in w["authors"])]
        if mine:
            out[pr["id"]] = sorted(mine, key=lambda x: -(x["year"] or 0))
    return {"setup": True, "by_peer": out, "filled": filled}


def peer_papers(con):
    """{peer id: [paper ids]}: every paper on the desk a peer is an author of, co-authored ones included (a paper's
    peer_id names only one peer)."""
    peers = rows(con, "SELECT id, name FROM peers")
    out = {p["id"]: [] for p in peers}
    if not peers:
        return out
    by_surname = {}
    for p in peers:
        by_surname.setdefault((name_parts(p["name"])[-1:] or [""])[0], []).append(p)
    no = {(r[0], r[1]) for r in con.execute("SELECT peer_id, paper_id FROM peer_checks WHERE status='no'")}
    for r in con.execute("SELECT id, authors, peer_id FROM papers"):
        if r["peer_id"] in out:
            out[r["peer_id"]].append(r["id"])
        found = set()
        for a in (r["authors"] or "").split(","):
            for p in by_surname.get((_name_parts(a.strip())[-1:] or ("",))[0], ()):  # only a namesake can be the peer
                if p["id"] not in found and r["peer_id"] != p["id"] and (p["id"], r["id"]) not in no and same_person(a.strip(), p["name"]):
                    found.add(p["id"])
                    out[p["id"]].append(r["id"])
    return out


def peer_desk_papers(con, pr):
    """Every paper on the desk under this peer's name (tagged to them, or with a matching author), for checking."""
    ids = set(peer_papers(con).get(pr["id"], [])) | peerid.rejected(con, pr["id"])
    ids |= {r[0] for r in con.execute("SELECT paper_id FROM peer_checks WHERE peer_id=?", (pr["id"],))}
    return [dict(r) for r in con.execute("SELECT id, title, authors, doi, url, year, venue, peer_id FROM papers WHERE id IN (%s)"
                                         % ",".join("?" * len(ids)), list(ids))] if ids else []


def verify_peer(con, pr, network=True):
    return peerid.verify(con, load_config(), dict(pr), same_person, peer_desk_papers(con, pr), now(), network)


def peer_spellings(con, peers):
    """For each peer, how the desk's papers write their name, when most of them write it differently from the name you
    followed: {peer id: {name, papers, yours}}. Following the usual spelling makes the arXiv search find more."""
    out = {}
    for pr in peers:
        twin = next((q for q in peers if q["id"] != pr["id"] and same_person(q["name"], pr["name"])), None)
        if twin:  # followed twice under two spellings: the papers went to one of them
            mine = con.execute("SELECT COUNT(*) FROM papers WHERE peer_id=?", (pr["id"],)).fetchone()[0]
            theirs = con.execute("SELECT COUNT(*) FROM papers WHERE peer_id=?", (twin["id"],)).fetchone()[0]
            if mine < theirs or mine == theirs and pr["id"] > twin["id"]:
                out[pr["id"]] = {"duplicate_of": twin["name"], "papers": theirs}
            continue
        sur = name_parts(pr["name"])[-1:] or [""]
        sp = {}
        for r in con.execute("SELECT authors FROM papers WHERE authors LIKE ?", ("%" + sur[0][:4] + "%",)):
            for a in (r[0] or "").split(","):
                a = " ".join(a.split())
                if same_person(a, pr["name"]):
                    sp[a] = sp.get(a, 0) + 1
        if sp:
            best = max(sp.items(), key=lambda x: (x[1], len(x[0])))
            if name_parts(best[0]) != name_parts(pr["name"]) and best[1] > sp.get(pr["name"], 0):  # not just accents
                out[pr["id"]] = {"name": best[0], "papers": best[1], "yours": sp.get(pr["name"], 0)}
    return out


def suggest_peers():
    ailog.set_purpose("peer suggestions")
    cfg = load_config()
    con = db()
    try:
        if calls_today(con) >= cfg["max_claude_calls_per_day"]:
            raise RuntimeError("Daily Claude call limit reached.")
        papers = rows(con, "SELECT id,title,authors FROM papers WHERE kind!='topic' OR vote=1 "
                           "ORDER BY vote DESC, kind='core' DESC, closeness+transfer DESC LIMIT 80")
        followed = [r["name"] for r in rows(con, "SELECT name FROM peers")]
        c = Claude(cfg)
        out = c.ask_json(PEER_PROMPT.format(profile=profile_text(con), followed=", ".join(followed) or "nobody yet",
                                            papers="\n".join("%s | %s | %s" % (p["id"], p["title"], p["authors"]) for p in papers)),
                         model=cfg["model_teacher"], max_tokens=2500)
        con.execute("INSERT INTO runs(at,trigger,fetched,ranked,added,lessons,calls,error) VALUES(?,?,?,?,?,?,?,?)",
                    (now(), "chat", 0, 0, 0, 0, c.calls, ""))
        authors = " ".join((p["authors"] or "") for p in papers).lower()
        titles = {p["id"]: p["title"] for p in papers}
        keep = []
        for sug in out if isinstance(out, list) else []:
            name = str(sug.get("name", "")).strip()
            surname = name_key(name)[0]
            if not surname or surname not in unicodedata.normalize("NFKD", authors).encode("ascii", "ignore").decode():
                continue  # not in the library: drop rather than trust the model
            if any(name_key(f) == name_key(name) for f in followed):
                continue
            cited = [titles[i] for i in sug.get("papers", []) if i in titles]
            if cited:  # every suggestion must point at papers actually in the library
                keep.append({"name": name, "why": str(sug.get("why", ""))[:400], "papers": cited[:4]})
        con.execute("INSERT OR REPLACE INTO profile VALUES(?,?)", ("peer_suggestions", json.dumps(keep)))
        con.commit()
        return keep
    finally:
        con.close()


# ---------------------------------------------------------------- Feynman
# Feynman (github.com/companion-inc/feynman) is a research agent CLI. Its workflows run headless, print a
# final message and write markdown reports to outputs/ (drafts to papers/) under the working directory.
FEYNMAN_KINDS = ("summarize", "review", "lit", "deepresearch", "compare")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
FEYNMAN_SLOTS = None


def feynman_bin(cfg):
    return platforms.feynman_bin(cfg)


def feynman_env():
    # services start with a bare PATH; Feynman's tools (pandoc, python, git) live in the usual places
    return platforms.child_env()


def clean_output(text):
    text = ANSI_RE.sub("", text or "")
    return "\n".join(l for l in text.splitlines() if "failed to copy trust settings" not in l).strip()


def newest_report(since):
    best = None
    for sub in ("outputs", "papers"):
        for root, dirs, files in os.walk(os.path.join(FEYNMAN_DIR, sub)):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                path = os.path.join(root, f)
                if f.endswith(".md") and not f.startswith(".") and os.path.getmtime(path) >= since:
                    if not best or os.path.getmtime(path) > os.path.getmtime(best):
                        best = path
    return best


def run_feynman_job(jid):
    global FEYNMAN_SLOTS
    cfg = load_config()
    if FEYNMAN_SLOTS is None:
        FEYNMAN_SLOTS = threading.BoundedSemaphore(max(1, int(cfg.get("feynman_parallel", 1))))
    with FEYNMAN_SLOTS:
        con = db()
        try:
            job = dict(con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone())
            con.execute("UPDATE jobs SET status='running', started=? WHERE id=?", (now(), jid))
            con.commit()
            os.makedirs(FEYNMAN_DIR, exist_ok=True)
            since = time.time() - 1
            report, path, message, error = "", "", "", ""
            try:
                p = subprocess.run(platforms.feynman_argv(cfg) + [job["kind"], job["target"]], cwd=FEYNMAN_DIR,
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, env=feynman_env(),
                                   encoding="utf-8", errors="replace", creationflags=platforms.NO_WINDOW,
                                   timeout=int(cfg.get("feynman_timeout_minutes", 60)) * 60)
                message = clean_output(p.stdout)
                if p.returncode != 0:
                    error = clean_output(p.stderr)[-1500:] or "Feynman exited with code %d" % p.returncode
            except subprocess.TimeoutExpired:
                error = "Timed out after %s minutes (feynman_timeout_minutes in config)." % cfg.get("feynman_timeout_minutes", 60)
            except Exception as e:
                error = str(e)
            path = newest_report(since) or ""
            if path:
                with open(path, encoding="utf-8", errors="replace") as f:
                    report = f.read()
            status = "done" if report or (message and not error) else "failed"
            session = fychat.session_for_run(FEYNMAN_DIR, since, job["target"])
            con.execute("UPDATE jobs SET status=?, finished=?, report=?, report_path=?, message=?, error=?, session_path=? WHERE id=?",
                        (status, now(), report or message, path, message, error, session, jid))
            con.commit()
            log("feynman %s %s %s %s" % (job["kind"], status, path, error[:200]))
            notify("Research Desk", ("Feynman finished: " if status == "done" else "Feynman failed: ") + job["label"])
        finally:
            con.close()


def start_feynman(con, kind, target, label, ref):
    jid = "j%d" % (time.time() * 1000)
    con.execute("INSERT INTO jobs(id,kind,target,label,ref,status,created) VALUES(?,?,?,?,?,?,?)",
                (jid, kind, target, label, ref, "queued", now()))
    con.commit()
    threading.Thread(target=run_feynman_job, args=(jid,), daemon=True).start()
    return jid


# ---------------------------------------------------------------- first-run set-up
SUGGEST_PROMPT = """A researcher describes their work:
Field: {field}
Current questions: {current}
Methods and tools: {methods}
Background / published work: {paper}

Set up their daily literature feed. Return JSON only:
- arxiv_categories: 2-6 arXiv category codes that cover their work (e.g. "cond-mat.soft", "q-bio.CB", "cs.LG"); [] if arXiv is
  not used in their field
- search_terms: 10-20 specific phrases that appear in abstracts of papers they would want (not generic words)
- use_biorxiv: true if bioRxiv preprints matter for them
- biorxiv_categories: bioRxiv subject collections if use_biorxiv (e.g. "biophysics", "cell biology"), else []
- lists: an object with exactly 4 keys (short lowercase ids) mapping to short labels, the categories their feed should be
  sorted into, e.g. {{"questions": "My questions", "methods": "Methods", ...}}; include a "methods" key"""


CONFIG_LOCK = threading.Lock()


def write_config(updates):
    """Merge updates into config.json. One writer at a time, and the file is replaced in one step (a temporary file,
    then os.replace), so two saves at once cannot interleave and a reader never sees half a file. A config.json that
    cannot be read is kept beside it, not overwritten."""
    with CONFIG_LOCK:
        cur = {}
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, encoding="utf-8") as f:
                    cur = json.load(f)
            except ValueError:
                keep = CONFIG_PATH + ".unreadable-" + time.strftime("%Y%m%d-%H%M%S")
                shutil.copy2(CONFIG_PATH, keep)
                log("config.json could not be read; kept as %s" % os.path.basename(keep))
        cur.update(updates)
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = CONFIG_PATH + ".tmp-%d" % threading.get_ident()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cur, f, indent=2)
        os.replace(tmp, CONFIG_PATH)


storage.WRITE_CONFIG = write_config


def clean_setup(cfg):
    out = {}
    if isinstance(cfg.get("arxiv_categories"), list):
        out["arxiv_categories"] = [c.strip() for c in cfg["arxiv_categories"] if re.match(r"^[a-z\-]+(\.[A-Za-z\-]+)?$", str(c).strip())][:12]
    if isinstance(cfg.get("search_terms"), list):
        out["search_terms"] = [str(t).strip()[:80] for t in cfg["search_terms"] if str(t).strip()][:40]
    if "use_biorxiv" in cfg:
        out["use_biorxiv"] = bool(cfg["use_biorxiv"])
    if isinstance(cfg.get("biorxiv_categories"), list):
        out["biorxiv_categories"] = [str(c).strip().lower()[:60] for c in cfg["biorxiv_categories"] if str(c).strip()][:12]
    if isinstance(cfg.get("lists"), dict) and cfg["lists"]:
        out["lists"] = {re.sub(r"[^a-z0-9_]", "", str(k).lower())[:20] or "c%d" % i: str(v)[:40]
                        for i, (k, v) in enumerate(list(cfg["lists"].items())[:6])}
    return out


def setup(con, body):
    for k in ("field", "current", "methods", "paper"):
        if k in (body.get("profile") or {}):
            con.execute("INSERT OR REPLACE INTO profile VALUES(?,?)", (k, str(body["profile"][k])[:8000]))
    con.commit()
    cfg = clean_setup(body.get("config") or {})
    if cfg:
        write_config(cfg)
    full = load_config()
    fid = str(body.get("field") or "")
    if fid:  # a field starter pack: its lecture channels join Talks
        talks.add_field_sources(con, fid)
    if body.get("first") and not talks.custom(full) and (full.get("search_terms") or fid):
        # a new install: Talks follows this researcher's search terms (and field), not the topics it ships with
        topics = dict(talks.profile_topics(full), **(talks.field_topics(fid) if fid else {}))
        write_config({"talks": dict(full.get("talks") or {}, topics=topics)})
        talks.own_topics(con)
        talks.rescore(con, load_config())
        talks.post(con, load_config(), ["check"], {}, log)  # fetch talks on these topics now, not in a week
    return 200, {"ok": True, "config": cfg}


def setup_suggest(con, body):
    ailog.set_purpose("setup suggestions")
    try:
        out = Claude(load_config()).ask_json(SUGGEST_PROMPT.format(**{k: str(body.get(k) or "")[:3000] for k in
                                                                     ("field", "current", "methods", "paper")}),
                                             model=load_config()["model_teacher"], max_tokens=2000)
    except Exception as e:
        return 400, {"error": "Could not get suggestions: %s" % e}
    return 200, {"suggestion": clean_setup(out if isinstance(out, dict) else {})}


def load_example(con, name):
    path = os.path.join(APP_DIR, "examples", re.sub(r"[^a-z0-9\-]", "", name) + ".json")
    if not os.path.exists(path):
        return 404, {"error": "No such example."}
    ex = json.load(open(path, encoding="utf-8"))
    for k, v in ex.get("profile", {}).items():
        con.execute("INSERT OR REPLACE INTO profile VALUES(?,?)", (k, v))
    for i, p in enumerate(ex.get("papers", [])):
        con.execute("""INSERT OR IGNORE INTO papers(id,title,authors,year,venue,url,abstract,source,list,kind,
            why,status,vote,added,ord) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (p["id"], p["title"], p["authors"], p["year"], p["venue"], p["url"], "", "seed",
                     p["list"], "core", p["why"], "unread", 0, now(), i))
    for i, l in enumerate(ex.get("lessons", [])):
        con.execute("""INSERT OR IGNORE INTO lessons(id,title,source,problem,method,exercise,snippet,status,origin,created,ord)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (l["id"], l["title"], l["source"], l["problem"], l["method"],
                                              l["exercise"], "", "todo", "seed", now(), i))
    con.commit()
    write_config(clean_setup(ex.get("config", {})))
    return 200, {"ok": True}


# ---------------------------------------------------------------- the AI helpers' model calls
def ai_ask(prompt, model, json_mode=False):
    c = Claude(load_config())
    return c.ask_json(prompt, model=model, max_tokens=8000) if json_mode else c.ask(prompt, model=model, max_tokens=8000)


# ---------------------------------------------------------------- web server
STATE = {"refreshing": False}


def state(only=None):
    """What the Desk page shows. `only` names the parts wanted ("jobs,feynman"): the whole is about 1 MB, mostly papers."""
    con, cfg = db(), load_config()

    def papers():
        con.execute("DELETE FROM papers WHERE kind='topic' AND expires IS NOT NULL AND expires < ? AND status!='read' AND vote<1", (now(),))
        con.commit()
        library.fill_dois(con)
        return rows(con, "SELECT id,title,authors,year,venue,url,source,list,kind,topic_id,peer_id,closeness,transfer,why,method,"
                         "status,vote,added,expires,tags,doi,watch,project,%s AS in_lib FROM papers "
                         "ORDER BY CASE kind WHEN 'core' THEN 0 ELSE 1 END, ord DESC" % library.IN_LIBRARY)

    def identity():
        out = {}
        for r in con.execute("SELECT peer_id, openalex, orcid, name, inst, how FROM peer_identity"):
            out.setdefault(r["peer_id"], []).append({k: r[k] for k in ("openalex", "orcid", "name", "inst", "how")})
        return out
    parts = {
        "papers": papers,
        "topics": lambda: rows(con, "SELECT * FROM topics ORDER BY created DESC"),
        "peers": lambda: rows(con, "SELECT * FROM peers ORDER BY name"),
        "peer_spellings": lambda: peer_spellings(con, rows(con, "SELECT id, name FROM peers")),
        "peer_papers": lambda: peer_papers(con),
        "peer_checks": lambda: peerid.checks(con),
        "peer_identity": identity,
        "peer_since_years": lambda: int(cfg.get("peer_since_years", 3) or 0),
        "lessons": lambda: rows(con, "SELECT * FROM lessons ORDER BY CASE origin WHEN 'seed' THEN 0 ELSE 1 END, ord"),
        "flags": lambda: rows(con, "SELECT * FROM flags ORDER BY ord"),
        "profile": lambda: profile_dict(con),
        "lastRun": lambda: (rows(con, "SELECT * FROM runs WHERE trigger!='chat' ORDER BY id DESC LIMIT 1") or [None])[0],
        "callsToday": lambda: calls_today(con),
        "config": lambda: dict({k: v for k, v in cfg.items() if k in ("refresh_times", "max_claude_calls_per_day", "arxiv_categories",
                                                                      "search_terms", "use_biorxiv", "biorxiv_categories")},
                               lists=feed_lists(cfg)),
        "refreshing": lambda: STATE["refreshing"],
        "feynman": lambda: bool(feynman_bin(cfg)),
        "jobs": lambda: rows(con, "SELECT id,kind,target,label,ref,status,created,started,finished,report_path,error,session_path,"
                                  "report IS NOT NULL AND report!='' AS has_report FROM jobs ORDER BY created DESC LIMIT 200"),
    }
    want = set(only.split(",")) if only else parts
    try:
        return {k: f() for k, f in parts.items() if k in want}
    finally:
        con.close()


def run_refresh_bg():
    if STATE["refreshing"]:
        return
    STATE["refreshing"] = True

    def go():
        try:
            refresh("manual")
        finally:
            STATE["refreshing"] = False
    threading.Thread(target=go, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _ok_host(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._ok_host():
            return self._send(403, {"error": "forbidden"})
        url = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        if url.path in ("/studio", "/studio.html", "/agent", "/agent.html"):  # the Agent page and the Studio were removed
            self.send_response(302)                                         # in 0.50 and 0.56; old links go Home
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if url.path == "/" and query.get("tab") == "notes":  # Notes was a Desk tab until 0.28.1: old links still work
            rest = urllib.parse.urlencode({k: v for k, v in query.items() if k != "tab"})
            self.send_response(302)
            self.send_header("Location", "/notes" + ("?" + rest if rest else ""))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        static = {"/": "index.html" if url.query else "home.html", "/notes": "index.html", "/home": "home.html", "/settings": "settings.html", "/reader": "reader.html", "/inbox": "inbox.html", "/journal": "journal.html", "/citations": "citations.html", "/graph": "graph.html", "/appearance.js": "appearance.js", "/desk": "index.html", "/index.html": "index.html", "/feynman": "feynman.html", "/common.js": "common.js",
                  "/theme.css": "theme.css", "/library": "library.html",
                  "/equations": "equations.html", "/write": "write.html", "/help": "help.html", "/journals": "journals.html", "/scholar": "scholar.html", "/talks": "talks.html", "/research": "research.html",
                  "/guide.js": "guide.js", "/typewriter.js": "typewriter.js", "/motion.js": "motion.js"}
        types = {"js": "application/javascript", "css": "text/css", "html": "text/html"}
        if url.path in ("/logo.png", "/favicon.ico"):  # the logo, also the pages' icon (assets/make_icons.py)
            try:
                with open(os.path.join(APP_DIR, "static", "logo.png"), "rb") as f:
                    return self._send(200, f.read(), "image/png")
            except OSError:
                return self._send(404, {"error": "No logo file."})
        if url.path not in static and re.fullmatch(r"/[a-z][a-z0-9-]{1,40}", url.path) and addons.by_path(url.path):
            with open(os.path.join(APP_DIR, "static", "addon.html"), "rb") as f:  # an add-on's page, in a frame
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if url.path == "/api/update":  # Settings -> Updates (updater.py)
            return self._send(200, {"web": True} if load_config().get("web") else updater.status())
        if url.path == "/api/addons":
            if load_config().get("web"):
                return self._send(200, {"web": True, "addons": []})
            return self._send(200, {"addons": addons.listing(with_cards=query.get("cards") == "1"),
                                    "folder": storage.folder(DATA_DIR, "addons", make=False), "index": load_config().get("addon_index", "")})
        if url.path == "/api/addons/log":
            return self._send(200, {"log": addons.log_tail(query.get("id", ""))})
        if url.path in static:
            name = static[url.path]
            with open(os.path.join(APP_DIR, "static", name), "rb") as f:
                return self._send(200, f.read(), types[name.rsplit(".", 1)[1]] + "; charset=utf-8")
        if url.path == "/api/appearance":  # theme, accent colours, sidebar: kept with the desk (static/appearance.js)
            a = load_config().get("appearance")
            return self._send(200, {"saved": isinstance(a, dict), "appearance": a if isinstance(a, dict) else {}})
        if url.path.startswith("/api/reader/"):  # the PDF reader (reader.py)
            pid, what = query.get("id", ""), url.path.split("/")[3]
            with closing(db()) as con:
                try:
                    if what == "state":
                        return self._send(200, reader.state(con, DATA_DIR, pid, now, fetch=query.get("fetch") != "0"))
                    if what == "pdf":
                        path = reader.path_of(con, DATA_DIR, pid)
                        if not path:
                            return self._send(404, {"error": "No PDF for this paper yet."})
                        with open(path, "rb") as f:
                            return self._file(f.read(), "application/pdf")
                    if what == "notes":
                        return self._send(200, {"notes": reader.notes(con, pid)})
                    if what == "notes.md":
                        return self._file(reader.markdown(con, pid).encode(), "text/markdown; charset=utf-8", "notes.md", inline=False)
                    if what == "refs":
                        return self._send(200, {"refs": reader.references(con, pid)})
                    if what == "local":  # the newest PDFs in Downloads (or the folders chosen)
                        return self._send(200, reader.local_pdfs(con, load_config()))
                except ValueError as e:
                    return self._send(404, {"error": str(e)})
                except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                    return self._send(502, {"error": "OpenAlex did not answer: %s" % e})
            return self._send(404, {"error": "not found"})
        if url.path == "/api/graph/stamp":  # changes when the library or a reference list does (the graph reloads)
            with closing(db()) as con:
                return self._send(200, {"stamp": library.graph_stamp(con), "busy": library.LIVE["busy"]})
        if url.path == "/api/graph" and query.get("view") == "papers":  # the library as a citation network
            with closing(db()) as con:
                g = library.citation_graph(con)
            with closing(db()) as con2:
                no_xrefs = con2.execute("SELECT 1 FROM papers p LEFT JOIN refs r ON r.paper_id=p.id WHERE %s AND r.xrefs IS NULL "
                                        "AND (p.id LIKE 'doi:%%' OR (p.doi!='' AND p.doi NOT LIKE '10.48550/%%'))" % library.IN_LIBRARY).fetchone()
            missing_years = no_xrefs or any(not n["year_checked"] for n in g["nodes"] if n["found"])
            if (g["linker"]["pending"] or missing_years) and not g["linker"]["running"] and query.get("link") != "0":
                library.link_citations(db, now)  # look up the papers not yet checked (in the background)
                g["linker"] = dict(library.LINKER, pending=g["linker"]["pending"])
            return self._send(200, g)
        if url.path == "/api/graph":  # the whole desk as one graph (kgraph.py)
            with closing(db()) as con:
                return self._send(200, kgraph.build(con, DATA_DIR, same_person))
        if url.path == "/api/citations":  # how other papers cite a paper (citectx.py)
            with closing(db()) as con:
                try:
                    return self._send(200, citectx.get(con, query.get("id", "")))
                except ValueError as e:
                    return self._send(404, {"error": str(e)})
        if url.path in ("/api/journal", "/api/journal/export"):
            with closing(db()) as con:
                if url.path.endswith("export"):
                    s, e = query.get("start", ""), query.get("end", "")
                    return self._file(journal.markdown(con, s, e).encode(), "text/markdown; charset=utf-8",
                                      "research-journal-%s-to-%s.md" % (s[:10], e[:10]), inline=False)
                return self._send(200, journal.get(con, query))
        if url.path in ("/api/inbox", "/api/inbox/counts"):
            with closing(db()) as con:
                return self._send(200, inbox.counts(con) if url.path.endswith("counts") else inbox.get(con))
        if url.path.startswith("/api/agent"):  # the one Agent setting left: Settings → Private files
            return self._agent_get(url.path, query)
        if url.path == "/api/models":  # Settings → AI models: what Feynman can use, and what the desk uses for what
            cfg = load_config()
            return self._send(200, dict(feynman_models(query.get("fresh") == "1"), current={k: cfg.get(k) or "" for k in MODEL_ROLES},
                                        fallbacks=cfg.get("ai_fallbacks") or []))
        if url.path == "/api/ai-calls":  # the model calls the desk made (ailog)
            with closing(db()) as con:
                return self._send(200, ailog.recent(con, int(query.get("limit") or 200)))
        if url.path == "/api/peer-shared":  # your papers written with each peer (Peers)
            with closing(db()) as con:
                return self._send(200, peer_shared(con))
        if url.path == "/api/peer-status":  # is this author followed? (the author menu on papers)
            name = " ".join(query.get("name", "").split())[:120]
            with closing(db()) as con:
                pr = next((dict(r) for r in rows(con, "SELECT id, name FROM peers") if same_person(name, r["name"])), None)
                sur = (name_parts(name)[-1:] or [""])[0]
                n = sum(1 for r in con.execute("SELECT authors FROM papers WHERE authors LIKE ?", ("%" + sur[:4] + "%",))
                        if any(same_person(a.strip(), name) for a in (r[0] or "").split(","))) if sur else 0
            return self._send(200, {"name": name, "peer": pr, "papers": n, "followable": bool(name_key(name)[0])})
        if url.path.startswith("/api/peer-candidates/"):  # the researchers with a peer's name: which one do you follow?
            with closing(db()) as con:
                pr = con.execute("SELECT * FROM peers WHERE id=?", (url.path.rsplit("/", 1)[-1],)).fetchone()
                if not pr:
                    return self._send(404, {"error": "No such peer."})
                try:
                    return self._send(200, {"candidates": peerid.candidates(con, load_config(), dict(pr), same_person, peer_desk_papers(con, pr))})
                except RuntimeError as e:
                    return self._send(502, {"error": str(e)[:300]})
        if url.path.startswith("/api/peer-works/"):  # all of a peer's papers, from their verified OpenAlex record
            with closing(db()) as con, journals.refreshing(query.get("fresh") == "1"):
                since = int(query.get("since") or 0) if (query.get("since") or "0").isdigit() else 0
                desk = [(r[0], r[1], r[2]) for r in con.execute("SELECT id, doi, title FROM papers")]
                try:
                    return self._send(200, peerid.works(con, load_config(), url.path.rsplit("/", 1)[-1], since, desk))
                except RuntimeError as e:
                    return self._send(502, {"error": str(e)[:300]})
        if url.path == "/api/scholar":  # search the literature, like Google Scholar (scholar.py: OpenAlex, else Crossref)
            with closing(db()) as con, journals.refreshing(query.get("fresh") == "1"):
                try:
                    return self._send(200, scholar.search(con, load_config(), query.get("q", ""), query.get("page") or 1, query.get("sort", ""),
                                                          query.get("ylo", ""), query.get("yhi", ""), query.get("oa") == "1",
                                                          query.get("cites", ""), query.get("related", "")))
                except journals.Budget as e:
                    return self._send(429, {"error": str(e)})
                except (RuntimeError, ValueError) as e:
                    return self._send(502, {"error": str(e)[:300]})
        if url.path == "/api/peer-names":  # suggestions as you type a peer's name
            with closing(db()) as con:
                return self._send(200, peer_names(con, query.get("q", "")))
        if url.path == "/api/home":
            with closing(db()) as con:
                return self._send(200, dict(home.get(con), user_name=user_name()))
        if url.path in ("/api/eqlinks/paper", "/api/eqlinks/status"):
            with closing(db()) as con:
                if url.path.endswith("status"):
                    return self._send(200, eqlinks.status(con))
                return self._send(200, eqlinks.paper(con, query.get("id", "")))
        if url.path == "/api/me" or url.path.startswith("/api/me/"):
            cfg, seg = load_config(), url.path.split("/")[3:]
            try:
                with closing(db()) as con, journals.refreshing(query.get("fresh") == "1"):
                    if not seg:
                        return self._send(200, myresearch.profile(con, cfg))
                    if seg == ["find"]:
                        return self._send(200, myresearch.find(con, cfg, query.get("q", "")))
                    if seg == ["suggestions"]:
                        return self._send(200, {"works": myresearch.suggestions(con, cfg)})
                    if seg == ["export"]:
                        prof = myresearch.profile(con, cfg)
                        if query.get("fmt") == "bib":
                            return self._file(myresearch.bibtex(prof).encode(), "application/x-bibtex; charset=utf-8", "my-papers.bib", inline=False)
                        return self._file(myresearch.markdown(prof).encode(), "text/markdown; charset=utf-8", "my-papers.md", inline=False)
            except (RuntimeError, ValueError) as e:
                return self._send(429 if isinstance(e, journals.Budget) else 400, {"error": str(e)})
            return self._send(404, {"error": "not found"})
        if url.path == "/api/fields":  # field starter packs for set-up and Talks (fields.json)
            return self._send(200, {"fields": [{k: f[k] for k in ("id", "name", "arxiv", "biorxiv", "terms")}
                                               | {"topics": list(f["topics"]), "sources": [s["name"] for s in f["sources"]]} for f in talks.fields()]})
        if url.path == "/api/radar" or url.path.startswith("/api/radar/"):
            cfg, seg = load_config(), url.path.split("/")[3:]
            try:
                with closing(db()) as con, journals.refreshing(query.get("fresh") == "1"):
                    if not seg:
                        projects = [dict(r) for r in con.execute("SELECT id,title FROM rp_projects WHERE status!='done' ORDER BY updated DESC")]
                        return self._send(200, {"watching": radar.watching(con), "briefings": radar.briefings(con),
                                                "briefing": cfg.get("radar_briefing") or "off", "projects": projects,
                                                "kinds": {k: v[2] for k, v in radar.KINDS.items()},
                                                "openalex": cfg.get("use_openalex", True)})
                    if seg == ["suggest"]:
                        return self._send(200, {"results": radar.suggest(cfg, query.get("kind", ""), query.get("q", ""))})
                    if seg == ["find"]:
                        return self._send(200, {"results": radar.find(cfg, query.get("kind", ""), query.get("q", ""))})
                    if seg == ["trends"]:
                        return self._send(200, {"trends": radar.growth(con, cfg)})
            except (RuntimeError, ValueError) as e:
                return self._send(429 if isinstance(e, journals.Budget) else 400, {"error": str(e)})
            return self._send(404, {"error": "not found"})
        if url.path == "/api/research" or url.path.startswith("/api/research/"):
            seg = [urllib.parse.unquote(x) for x in url.path.split("/")[3:]]
            try:
                with closing(db()) as con:
                    if seg[:1] in (["file"], ["export"]) and len(seg) == 2:
                        if seg[0] == "export":
                            p = research._project(con, seg[1])
                            return self._file(research.markdown(con, DATA_DIR, seg[1]).encode(), "text/markdown; charset=utf-8",
                                              (p["title"][:80] or "project") + ".md", inline=False)
                        path = research.file_path(DATA_DIR, research._project(con, seg[1]), query.get("path", ""))
                        with open(path, "rb") as f:
                            data = f.read()
                        return self._file(data, mimetypes.guess_type(path)[0] or "application/octet-stream", os.path.basename(path),
                                          inline=query.get("download") != "1")
                    if seg[:1] == ["observations"] and len(seg) == 2:
                        research._project(con, seg[1])
                        return self._send(200, {"observations": discover.observations(con, seg[1])})
                    return self._send(*research.get(con, DATA_DIR, seg, query))
            except (ValueError, OSError) as e:
                return self._send(400, {"error": str(e)})
        if url.path.startswith("/api/collab/"):  # shared projects with a code (collab.py)
            try:
                collab.WEB = bool(load_config().get("web"))
                return self._send(*collab.api_get(url.path.split("/")[3:], query))
            except (ValueError, OSError, TimeoutError) as e:
                return self._send(400, {"error": str(e)})
        if url.path == "/api/storage":  # Settings -> Your files
            return self._send(200, storage.overview(DATA_DIR))
        if url.path == "/api/version":  # changes when the pages' code changes, so an open page can offer a reload
            st = os.path.join(APP_DIR, "static")
            with closing(db()) as con:
                schema = migrations.version(con)
            return self._send(200, {"v": "%s-%d" % (open(os.path.join(APP_DIR, "VERSION")).read().strip() if os.path.isfile(os.path.join(APP_DIR, "VERSION")) else "",
                                                     max(os.path.getmtime(os.path.join(st, f)) for f in os.listdir(st))),
                                    "schema": schema, "update": "" if load_config().get("web") else (updater.latest() or {}).get("version", "")})
        if url.path.startswith("/note-files/"):
            try:
                path = noteexport.image_path(DATA_DIR, url.path)
                with open(path, "rb") as f:
                    data = f.read()
            except (ValueError, OSError):
                return self._send(404, {"error": "No such image."})
            ext = path.rsplit(".", 1)[-1]
            return self._send(200, data, {v: k for k, v in noteexport.IMG_TYPES.items()}.get(ext, "application/octet-stream"))
        if url.path.startswith("/api/library"):
            con = db()
            try:
                if url.path == "/api/library":
                    papers = rows(con, "SELECT id,title,authors,year,venue,url,abstract,source,list,kind,status,vote,tags,notes,"
                                       "peer_id,doi,COALESCE(lib_added,added) AS lib_added,in_library FROM papers WHERE %s "
                                       "ORDER BY COALESCE(lib_added,added) DESC" % library.IN_LIBRARY)
                    return self._send(200, {"papers": papers, "feynman": bool(feynman_bin(load_config())),
                                            "peers": rows(con, "SELECT id,name FROM peers ORDER BY name")})
                if url.path == "/api/library/citers":
                    try:
                        return self._send(200, library.citers(con, query.get("id", ""), "new" if query.get("sort") == "new" else "cited"))
                    except ValueError as e:
                        return self._send(404, {"error": str(e)})
                    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                        return self._send(502, {"error": "OpenAlex did not answer: %s" % e})
                if url.path == "/api/library/import":  # the latest folder import: progress, counts, files to check
                    cfg = load_config()
                    return self._send(200, dict(pdfimport.status(con, query.get("id", "")), watch=dict(
                        pdfimport.WATCH, on=cfg.get("watch_pdf_folders", True), folders=pdfimport.watched(con, cfg.get("pdf_watch_off") or []))))
                if url.path == "/api/library/supp":  # a paper's supplementary files (and other versions)
                    return self._send(200, {"files": [dict(r) for r in con.execute(
                        "SELECT sha, path, label, added FROM pdf_supp WHERE paper_id=? ORDER BY label, path", (query.get("paper", ""),))]})
                if url.path == "/api/library/supp-file":
                    r = con.execute("SELECT path FROM pdf_supp WHERE paper_id=? AND sha=?", (query.get("paper", ""), query.get("sha", ""))).fetchone()
                    if not r or not os.path.isfile(r["path"]):
                        return self._send(404, {"error": "That file is no longer in its folder."})
                    with open(r["path"], "rb") as f:
                        return self._file(f.read(), "application/pdf")
                if url.path == "/api/library/graph":
                    return self._send(200, library.graph(con, same_person))
                if url.path == "/api/library/bibtex":
                    papers = rows(con, "SELECT * FROM papers WHERE %s ORDER BY year, title" % library.IN_LIBRARY)
                    data = library.bibtex(papers).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-bibtex; charset=utf-8")
                    self.send_header("Content-Disposition", 'attachment; filename="research-desk-library.bib"')
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    return self.wfile.write(data)
            finally:
                con.close()
        if url.path.startswith("/api/talks/"):
            with closing(db()) as con:
                code, body = talks.get(con, load_config(), url.path.split("/")[3:], query)
            if isinstance(body, str):
                return self._file(body.encode(), "text/markdown; charset=utf-8", "research-desk-talks.md", inline=False)
            return self._send(code, body)
        if url.path == "/api/ars/status":
            return self._send(200, ars.status(load_config()))
        if url.path.startswith("/api/tex/"):
            return self._tex_get([urllib.parse.unquote(x) for x in url.path.split("/")[3:]], query)
        if url.path == "/api/search":
            try:
                sessions = fychat.list_sessions(FEYNMAN_DIR)
            except Exception:
                sessions = []
            with closing(db()) as con:
                return self._send(200, search.search(con, query.get("q", ""), sessions, library.IN_LIBRARY))
        if url.path == "/api/findings/all":  # every summarised paper's points, for the graph's hover card
            with closing(db()) as con:
                return self._send(200, {"points": findings.points_all(con)})
        if url.path == "/api/findings":  # a paper's main findings, if Feynman summarised them before
            with closing(db()) as con:
                return self._send(200, {"findings": findings.get(con, query.get("paper", ""))})
        if url.path.startswith("/api/check/"):
            try:
                return self._send(200, checks.get(url.path.rsplit("/", 1)[-1], db))
            except KeyError as e:
                return self._send(404, {"error": str(e).strip("'\"")})
        if url.path.startswith("/api/journals/"):
            seg, cfg = url.path.split("/")[3:], load_config()
            try:
                with closing(db()) as con, journals.refreshing(query.get("fresh") == "1"):
                    if seg == ["search"]:
                        r = journals.search(con, cfg, query.get("q", ""), query.get("field", ""),
                                                               query.get("publisher", ""), query.get("oa") == "1", query.get("doaj") == "1",
                                                               query.get("sort", ""), query.get("active", "1") == "1",
                                                               int(query.get("page") or 1) if (query.get("page") or "1").isdigit() else 1)
                        return self._send(200, dict(r, journals=journals.with_jif(con, r["journals"])))
                    if seg == ["by-publisher"]:
                        return self._send(200, journals.by_publisher(con, cfg, query.get("q", ""), query.get("field", ""),
                                                                     query.get("oa") == "1", query.get("doaj") == "1",
                                                                     query.get("active", "1") == "1"))
                    if seg == ["fields"]:
                        return self._send(200, {"fields": journals.fields(con, cfg)})
                    if seg == ["publishers"]:
                        return self._send(200, {"publishers": journals.publishers(con, cfg, query.get("q", ""))})
                    if seg[:1] == ["source"] and len(seg) == 2:
                        return self._send(200, journals.with_jif(con, [journals.detail(con, cfg, seg[1], writer.templates(DATA_DIR))])[0])
                    if seg == ["library"]:
                        return self._send(200, {"journals": journals.from_library(con)})
                    if seg == ["saved"]:
                        return self._send(200, {"journals": journals.with_jif(con, journals.saved(con))})
                    if seg == ["settings"]:
                        return self._send(200, {"has_key": bool(cfg.get("openalex_api_key"))})
            except journals.Budget as e:
                return self._send(429, {"error": str(e)})
            except (ValueError, RuntimeError) as e:
                return self._send(502 if isinstance(e, RuntimeError) else 400, {"error": str(e)})
            return self._send(404, {"error": "not found"})
        if url.path == "/api/notes":
            with closing(db()) as con:
                return self._send(200, {"notes": notes.listing(con), "folders": notes.folders(con)})
        if url.path.startswith("/api/equations/image/"):
            name = url.path.rsplit("/", 1)[-1]
            try:
                token, ext = name.split(".", 1)
                data, ctype = equations.get_image(DATA_DIR, token, ext)
            except ValueError as e:
                return self._send(404, {"error": str(e)})
            fname = re.sub(r"[^\w .()+-]", "_", query.get("name") or "equation")[:120] + "." + ext
            return self._file(data, ctype, fname, inline=not query.get("download"))
        if url.path in ("/api/equations", "/api/equations/export"):
            con = db()
            try:
                eqs, fos = equations.listing(con), equations.folders(con)
            finally:
                con.close()
            if url.path == "/api/equations":
                return self._send(200, {"equations": eqs, "folders": fos})
            heading = ""
            if query.get("folder"):  # one folder ("__none" = the equations in no folder)
                fid = "" if query["folder"] == "__none" else query["folder"]
                eqs = [e for e in eqs if (e.get("folder") or "") == fid]
                heading = next((f["name"] for f in fos if f["id"] == fid), "not in a folder")
            data = equations.export_tex(eqs, heading).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/x-tex; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="research-desk-equations.tex"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if url.path.startswith("/api/fy/"):
            return self._fy_get(url.path.split("/")[3:], query)
        if url.path == "/api/state":
            return self._send(200, state(query.get("only")))
        if self.path.startswith("/api/job/"):
            con = db()
            try:
                r = con.execute("SELECT * FROM jobs WHERE id=?", (self.path.rsplit("/", 1)[1],)).fetchone()
            finally:
                con.close()
            return self._send(200, dict(r)) if r else self._send(404, {"error": "not found"})
        self._send(404, {"error": "not found"})

    def _agent_get(self, path, query):
        if path == "/api/agent":  # Settings → Private files: may online models read text from your own PDFs
            return self._send(200, {"settings": router_settings()})
        return self._send(404, {"error": "not found"})

    def _agent_post(self, what, body):
        if what != "settings":
            return self._send(404, {"error": "not found"})
        try:
            cur = dict(load_config().get("agent") or {})
            for k, d in agentrouter.DEFAULTS.items():
                if k in body:
                    cur[k] = type(d)(body[k]) if not isinstance(d, bool) else bool(body[k])
            write_config({"agent": cur})
            return self._send(200, {"ok": True, "settings": router_settings()})
        except (ValueError, TypeError) as e:
            return self._send(400, {"error": str(e)})

    def do_POST(self):
        # The custom header blocks other websites from posting to this server (no CORS preflight is ever approved).
        if not self._ok_host() or self.headers.get("X-Desk") != "1":
            return self._send(403, {"error": "forbidden"})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        # split first, then decode, so ids such as "doi:10.3389/fphy..." (sent as %2F) stay one segment
        parts = [urllib.parse.unquote(x) for x in urllib.parse.urlsplit(self.path).path.strip("/").split("/")]
        if parts[:2] in (["api", "library"], ["api", "paper"], ["api", "inbox"], ["api", "reader"], ["api", "mcp"]):
            threading.Timer(0.6, library.kick).start()  # a paper may have joined the library: its references, at once
        if parts[:2] == ["api", "update"] and len(parts) == 3:
            if load_config().get("web"):
                return self._send(400, {"error": "The web version is always the latest."})
            do = {"look": updater.look, "install": updater.install, "back": updater.go_back, "auto": lambda: updater.set_auto(body.get("on"))}.get(parts[2])
            try:
                return self._send(200, do()) if do else self._send(404, {"error": "not found"})
            except (ValueError, OSError) as e:
                return self._send(400, {"error": str(e)})
        if parts[:2] == ["api", "addons"] and len(parts) == 3:
            if load_config().get("web"):
                return self._send(400, {"error": "Add-ons run only in the installed app."})
            try:
                what, aid = parts[2], str(body.get("id") or "")
                if what == "install":
                    if body.get("zip"):
                        return self._send(200, addons.install_zip(base64.b64decode(body["zip"]), body.get("sha256") or ""))
                    if body.get("folder"):
                        return self._send(200, addons.install_folder(body["folder"]))
                    return self._send(200, addons.install_url(str(body.get("url") or ""), str(body.get("sha256") or "")))
                if what == "check":  # the add-on list (config addon_index): what is available and newer
                    idx = str(body.get("index") or load_config().get("addon_index", "")).strip()
                    found = addons.available(idx)
                    if idx != load_config().get("addon_index", ""):
                        write_config({"addon_index": idx})
                    return self._send(200, {"available": found})
                if what == "remove":
                    return self._send(200, addons.remove(aid))
                if what == "enable":
                    addons.enable(aid, bool(body.get("on")))
                    return self._send(200, {"ok": True})
                if what == "restart":
                    addons.stop(aid)
                    addons.start(aid)
                    return self._send(200, {"ok": True})
                if what == "run":
                    addons.run_job(aid, str(body.get("job") or ""), "by hand")
                    return self._send(200, {"ok": True})
                return self._send(404, {"error": "not found"})
            except (ValueError, OSError, urllib.error.URLError) as e:
                return self._send(400, {"error": str(getattr(e, "reason", "") or e)})
        if parts[:2] == ["api", "fy"]:
            return self._fy_post(parts[2:], body)
        if parts[:2] == ["api", "reader"] and len(parts) == 3:  # the PDF reader (reader.py)
            with closing(db()) as con:
                try:
                    if parts[2] == "upload":
                        reader.upload(con, DATA_DIR, str(body.get("id") or ""), body.get("data"), now)
                        return self._send(200, reader.state(con, DATA_DIR, str(body.get("id") or ""), now, fetch=False))
                    if parts[2] == "note":
                        return self._send(200, reader.save_note(con, body, now))
                    if parts[2] == "open":  # a PDF from this computer: a path (Finder, the Downloads list) or the file itself
                        return self._send(200, {"ok": True, "id": reader.open_file(con, DATA_DIR, now, path=body.get("path"),
                                                                                  data=body.get("data"), name=str(body.get("name") or ""))})
                    if parts[2] == "folders":
                        fs = [str(f).strip() for f in (body.get("folders") or []) if str(f).strip()][:8]
                        write_config({"reader_folders": fs or ["~/Downloads"]})
                        return self._send(200, reader.local_pdfs(con, load_config()))
                    if parts[2] == "send":  # a highlight (or all of a paper's) to a note or a Research project
                        return self._send(200, reader.send(con, body, now))
                    if parts[2] == "note-delete":
                        reader.delete_note(con, str(body.get("id") or ""))
                        return self._send(200, {"ok": True})
                except (ValueError, TypeError, base64.binascii.Error) as e:
                    return self._send(400, {"error": str(e)})
            return self._send(404, {"error": "not found"})
        if parts[:2] == ["api", "agent"] and len(parts) in (3, 4):
            return self._agent_post("/".join(parts[2:]), body)
        if parts == ["api", "home", "name"]:  # the name Home greets you by
            name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:60]
            write_config({"user_name": name})
            return self._send(200, {"ok": True, "user_name": user_name()})
        if parts == ["api", "citations", "explore"]:
            with closing(db()) as con:
                try:
                    citectx._target(con, str(body.get("id") or ""))
                except ValueError as e:
                    return self._send(404, {"error": str(e)})
            citectx.explore(db, str(body.get("id") or ""), now)
            return self._send(200, {"ok": True})
        if parts[:2] == ["api", "journal"] and len(parts) == 3:  # Research Journal entries (journal.py)
            with closing(db()) as con:
                try:
                    if parts[2] == "save":
                        return self._send(200, {"ok": True, "entry": journal.save(con, body, now())})
                    if parts[2] == "delete":
                        journal.delete(con, str(body.get("id") or ""))
                        return self._send(200, {"ok": True})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            return self._send(404, {"error": "not found"})
        if parts == ["api", "inbox"]:  # a decision on an inbox item, or a change to the reading queue
            with closing(db()) as con:
                try:
                    return self._send(200, inbox.act(con, body, now()))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
        if parts == ["api", "models"]:  # Settings → AI models
            upd = {}
            for k in MODEL_ROLES:
                if k in body:
                    v = str(body[k] or "").strip()
                    if not MODEL_ID.match(v):
                        return self._send(400, {"error": "Not a model id (provider/model): %s" % v[:80]})
                    upd[k] = v
            if "ai_fallbacks" in body:
                fb = [str(x).strip() for x in body["ai_fallbacks"] or [] if str(x).strip()]
                bad = [x for x in fb if not MODEL_ID.match(x)]
                if bad:
                    return self._send(400, {"error": "Not a model id: %s" % bad[0][:80]})
                upd["ai_fallbacks"] = fb[:6]
            write_config(upd)
            return self._send(200, {"ok": True})
        if parts == ["api", "appearance"]:
            hexrx = re.compile(r"^#[0-9A-Fa-f]{6}$")
            a = {"theme": body.get("theme") if body.get("theme") in ("light", "dark", "system") else "system",
                 "light": body.get("light") if hexrx.match(str(body.get("light") or "")) else None,
                 "dark": body.get("dark") if hexrx.match(str(body.get("dark") or "")) else None,
                 "strength": "prominent" if body.get("strength") == "prominent" else "subtle",
                 "rail": "closed" if body.get("rail") == "closed" else "open", "black": body.get("black") is True,
                 "motion": "off" if body.get("motion") == "off" else "on",
                 "backdrop": body.get("backdrop") if body.get("backdrop") in ("contours", "stars", "dots") else "none"}
            write_config({"appearance": {k: v for k, v in a.items() if v is not None}})
            return self._send(200, {"ok": True})
        if parts[:2] == ["api", "eqlinks"]:  # equations of library papers (eqlinks.py)
            with closing(db()) as con:
                if parts[2:] == ["read"]:
                    try:
                        eqlinks.read(con, str(body.get("id") or ""), now)
                    except ValueError as e:
                        return self._send(404, {"error": str(e)})
                    return self._send(200, eqlinks.paper(con, str(body.get("id") or "")))
                if parts[2:] == ["read-all"]:
                    library.link_citations(db, now)  # citations between the papers, shown next to each match
                    eqlinks.read_all(db, now, body.get("limit"))
                    return self._send(200, eqlinks.status(con))
                if parts[2:] == ["match"]:
                    return self._send(200, eqlinks.match(con, str(body.get("latex") or "")[:20000]))
            return self._send(404, {"error": "not found"})
        if parts[:3] == ["api", "talks", "field"]:  # a field's channels (and, if asked, its topics) for Talks
            cfg = load_config()
            try:
                fid = str(body.get("id") or "")
                with closing(db()) as con:
                    added = talks.add_field_sources(con, fid)
                    if body.get("topics"):
                        mine = talks.settings(cfg)["topics"] if talks.custom(cfg) else talks.profile_topics(cfg)
                        if not talks.custom(cfg):
                            talks.own_topics(con)
                        write_config({"talks": dict(cfg.get("talks") or {}, topics=dict(mine, **talks.field_topics(fid)))})
                        talks.rescore(con, load_config())
                    talks.post(con, load_config(), ["check"], {}, log)
                return self._send(200, {"ok": True, "added": added})
            except ValueError as e:
                return self._send(400, {"error": str(e)})
        if parts[:3] == ["api", "talks", "topics"]:  # the user's own topics: what Talks keeps (no AI; see talks.score)
            cfg = load_config()
            try:
                t = dict(cfg.get("talks") or {})
                first_own = not talks.custom(cfg) and not body.get("reset")
                if body.get("reset"):
                    t.pop("topics", None)
                else:
                    t["topics"] = talks.clean_topics(body.get("topics"))
                write_config({"talks": t})
                with closing(db()) as con:
                    if first_own:
                        talks.own_topics(con)
                    r = talks.rescore(con, load_config())
                return self._send(200, dict(r, ok=True))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
        if parts[:2] == ["api", "talks"]:
            with closing(db()) as con:
                return self._send(*talks.post(con, load_config(), parts[2:], body, log))
        if parts[:2] == ["api", "radar"]:
            cfg = load_config()
            try:
                with closing(db()) as con:
                    act = parts[2] if len(parts) > 2 else ""
                    if act == "watch":
                        radar.watch(con, body, now())
                    elif act == "unwatch":
                        radar.unwatch(con, str(body.get("id") or ""))
                    elif act == "settings":
                        upd = {}
                        if "briefing" in body:
                            if body["briefing"] not in ("off", "daily", "weekly"):
                                raise ValueError("Choose off, daily or weekly.")
                            upd["radar_briefing"] = body["briefing"]
                        if "openalex" in body:
                            upd["use_openalex"] = bool(body["openalex"])
                        write_config(upd)
                    elif act == "briefing":
                        period = body.get("period") if body.get("period") in ("daily", "weekly") else "daily"
                        ptxt = profile_text(con)
                        job = checks.start(db, "briefing", period, lambda c, progress: radar.make_briefing(
                            c, cfg, lambda prompt: aimodels.call(ai_ask, cfg, prompt, json_mode=True), ptxt, period, now(), progress))
                        return self._send(200, checks.get(job["id"]))
                    elif act == "to-project":  # a paper from the feed, a briefing or the library joins a Research project
                        p = con.execute("SELECT *, %s AS lib FROM papers WHERE id=?" % library.IN_LIBRARY, (str(body.get("paper") or ""),)).fetchone()
                        if not p:
                            raise ValueError("No such paper.")
                        p = dict(p)
                        first = (p["authors"] or "").split(",")[0].strip().split(" ")[-1]
                        ident = ("doi:" + p["doi"]) if p.get("doi") else p["id"]
                        iid = research.save_item(con, {"project": str(body.get("project") or ""), "kind": "paper", "title": p["title"][:500],
                                                       "ref_url": "/library?paper=" + urllib.parse.quote(p["id"], safe="") if p["lib"] else p["url"],
                                                       "ref_where": ", ".join(x for x in (first, p["year"] or "", ident) if x)[:100],
                                                       "body": (p["why"] or "")[:2000]}, now())
                        con.commit()
                        return self._send(200, {"ok": True, "item": iid})
                    else:
                        return self._send(404, {"error": "not found"})
                    con.commit()
                return self._send(200, {"ok": True})
            except (RuntimeError, ValueError) as e:
                return self._send(400, {"error": str(e)})
        if parts == ["api", "findings", "start"]:  # you asked: Feynman reads the paper, its quotes are checked
            cfg, pid = load_config(), str(body.get("paper") or "")
            try:
                with closing(db()) as con:
                    rec = findings.record(con, pid)
                    pdf = reader.path_of(con, DATA_DIR, pid)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            private = agentrouter.chain(cfg, "private")  # your own PDF: local models unless you allowed online ones

            def ask_private(prompt):
                last = None
                for m in private[:3]:
                    try:
                        return Claude(cfg).ask_json(prompt, model=m, max_tokens=8000), m
                    except Exception as e:  # noqa: BLE001  (this model cannot answer now: the next)
                        last = e
                raise RuntimeError("No model could read your PDF: %s" % last)

            def local_text():
                if not pdf:
                    return ""
                try:
                    with open(pdf, "rb") as f:
                        return checks._pdf_text(f.read())
                except Exception:  # noqa: BLE001  (an unreadable PDF: go on without it)
                    return ""
            job = checks.start(db, "paper findings", rec["title"] or pid, lambda con, progress: findings.run(
                con, pid, lambda prompt: aimodels.call(ai_ask, cfg, prompt, json_mode=True), ask_private if private else None,
                local_text, now(), progress))
            return self._send(200, checks.get(job["id"]))
        if parts[:3] == ["api", "research", "extract"]:  # a model reads a paper; its quotes are checked in the background
            cfg = load_config()
            try:
                with closing(db()) as con:
                    pid = str(body.get("project") or "")
                    research._project(con, pid)
                    iid = str(body.get("item") or "") or extract.paper_item(con, pid, str(body.get("ref") or ""), now())
                    extract.record_for(con, research._item(con, iid))
                    con.commit()
                    label = research._item(con, iid)["title"]
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            job = checks.start(db, "extract", label, lambda con, progress: extract.run(
                con, lambda prompt: aimodels.call(ai_ask, cfg, prompt, json_mode=True), pid, iid, now(), progress))
            return self._send(200, dict(checks.get(job["id"]), item=iid))
        if parts[:3] == ["api", "research", "suggestion"] and len(parts) == 4:
            try:
                with closing(db()) as con:
                    sid, act = str(body.get("id") or ""), parts[3]
                    if act == "accept":
                        out = {"ok": True, "item": extract.accept(con, sid, body, now())}
                    elif act == "reject":
                        extract.reject(con, sid, now())
                        out = {"ok": True}
                    elif act == "reject-all":
                        extract.reject_all(con, str(body.get("project") or ""), str(body.get("source") or ""), now())
                        out = {"ok": True}
                    else:
                        return self._send(404, {"error": "not found"})
                    con.commit()
                    return self._send(200, out)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
        if parts[:2] == ["api", "research"]:
            try:
                with closing(db()) as con:
                    return self._send(*research.post(con, DATA_DIR, parts[2:], body, now()))
            except (ValueError, OSError) as e:
                return self._send(400, {"error": str(e)})
        if parts[:2] == ["api", "me"]:
            cfg = load_config()
            st = myresearch.settings(cfg)
            try:
                if parts == ["api", "me", "save"]:
                    st.update(name=" ".join(str(body.get("name") or st["name"]).split())[:120],
                              author_ids=[a for a in (re.sub(r"[^A0-9]", "", str(x)) for x in body.get("author_ids", st["author_ids"])) if a][:10],
                              orcid=re.sub(r"[^0-9X-]", "", str(body.get("orcid") or st["orcid"]))[:19],
                              interests=[" ".join(str(x).split())[:60] for x in body.get("interests", st["interests"]) if str(x).strip()][:12])
                elif parts == ["api", "me", "work"]:
                    wid, act = re.sub(r"[^W0-9]", "", str(body.get("id") or "")), str(body.get("action") or "")
                    st["include"] = [x for x in st["include"] if x != wid] + ([wid] if act == "include" else [])
                    st["exclude"] = [x for x in st["exclude"] if x != wid] + ([wid] if act == "exclude" else [])
                elif parts == ["api", "me", "add"]:
                    with closing(db()) as con:
                        wid = myresearch.resolve(con, cfg, str(body.get("ref") or ""))
                    st["include"] = [x for x in st["include"] if x != wid] + [wid]
                    st["exclude"] = [x for x in st["exclude"] if x != wid]
                elif parts == ["api", "me", "reset"]:
                    st = {}
                else:
                    return self._send(404, {"error": "not found"})
            except (RuntimeError, ValueError) as e:
                return self._send(400, {"error": str(e)})
            write_config({"me": st})
            return self._send(200, {"ok": True, "settings": myresearch.settings(load_config())})
        if parts == ["api", "notes", "image"]:
            # an image pasted, dropped or picked into a note, or one in a pasted web page (copied so the note keeps it)
            try:
                nid = str(body.get("note") or "")
                if body.get("url", "").startswith("data:"):
                    data, mime = noteexport.data_url_bytes(body["url"])
                    rel = noteexport.save_image(DATA_DIR, nid, data, mime)
                elif body.get("url"):
                    rel = noteexport.save_image(DATA_DIR, nid, url=str(body["url"]))
                else:
                    rel = noteexport.save_image(DATA_DIR, nid, base64.b64decode(body.get("data") or ""), str(body.get("mime") or ""))
            except (ValueError, OSError, urllib.error.URLError) as e:
                return self._send(400, {"error": str(getattr(e, "reason", e))})
            return self._send(200, {"ok": True, "url": rel})
        if parts == ["api", "notes", "export"]:
            fmt = str(body.get("format") or "")
            with closing(db()) as con:
                n = con.execute("SELECT * FROM notes WHERE id=?", (str(body.get("id") or ""),)).fetchone()
            if not n:
                return self._send(404, {"error": "No such note."})
            title, text, how = n["title"] or "", n["body"] or "", ""
            try:
                if fmt == "md":
                    data, ext = noteexport.markdown_export(DATA_DIR, title, text)
                elif fmt == "docx":
                    (data, how), ext = noteexport.docx_export(DATA_DIR, title, text), "docx"
                elif fmt == "pdf":
                    data, errors = noteexport.pdf_export(load_config(), DATA_DIR, writer, n["id"], title, text)
                    if data is None:
                        return self._send(400, {"error": "The note did not compile to PDF.", "errors": errors[:8]})
                    ext, how = "pdf", (errors[0]["message"] if errors else "")
                else:
                    return self._send(400, {"error": "Choose PDF, Word or Markdown."})
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                return self._send(400, {"error": str(e)})
            token = exports.put(DATA_DIR, ext, data)
            name = re.sub(r"[^\w .()+-]", "_", title or "note")[:100] or "note"
            return self._send(200, {"ok": True, "how": how, "ext": ext, "name": name + "." + ext,
                                    "url": "/api/fy/export/%s.%s?name=%s&download=1" % (token, ext, urllib.parse.quote(name))})
        if parts == ["api", "check", "answer"]:
            text, context = str(body.get("text") or "")[:200000], str(body.get("context") or "")[:200000]
            if not text.strip():
                return self._send(400, {"error": "Nothing to check."})
            job = checks.start(db, "answer", str(body.get("label") or text[:80]),
                               lambda con, progress: checks.check_answer(con, text, context, progress))
            return self._send(200, checks.get(job["id"]))
        if parts == ["api", "check", "manuscript"]:
            try:
                with closing(db()) as con:
                    proj = writer.get(con, str(body.get("p") or ""))
            except (KeyError, ValueError) as e:
                return self._send(400, {"error": str(e).strip("'\"")})
            d = writer.pdir(DATA_DIR, proj["id"])
            files = writer.all_files(d)

            def read(rel):
                with open(writer.safe(d, rel), encoding="utf-8", errors="replace") as f:
                    return f.read()
            entries = refs.project_entries(d, [f for f in files if f.lower().endswith(".bib")], read)
            tex = [(f, read(f) if f.lower().endswith(".tex") else checks.typst_as_latex(read(f), {e["key"] for e in entries if e.get("key")}))
                   for f in files if f.lower().endswith((".tex", ".typ"))][:40]
            job = checks.start(db, "manuscript", proj["name"],
                               lambda con, progress: checks.check_manuscript(con, entries, tex, progress))
            return self._send(200, checks.get(job["id"]))
        if parts[:2] == ["api", "tex"]:
            return self._tex_post(parts[2:], body)
        if parts[:2] == ["api", "ars"] and len(parts) == 3 and parts[2] in ("install", "remove"):
            cfg = load_config()
            try:
                out = ars.install(cfg) if parts[2] == "install" else ars.remove(cfg)
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                return self._send(400, {"error": str(e)})
            fychat.CACHE["commands"] = None  # the / menu lists ARS commands from the next Feynman chat on
            return self._send(200, {"ok": True, "output": out, "status": ars.status(cfg)})
        if parts[:2] == ["api", "collab"]:
            try:
                return self._send(*collab.api_post(parts[2:], body, write_config))
            except (ValueError, OSError, TimeoutError) as e:
                return self._send(400, {"error": str(e)})
        if parts == ["api", "storage"]:  # change where your files go; real files move, copies are written afresh
            try:
                with closing(db()) as con:
                    moved = storage.set_locations(con, DATA_DIR, body.get("root"), body.get("kinds") or {}, log)
            except (ValueError, OSError) as e:
                return self._send(400, {"error": str(e)})
            def copy_all():
                with closing(db()) as c:
                    storage.write_copies(c, DATA_DIR, FEYNMAN_DIR, True, log)
            threading.Thread(target=copy_all, daemon=True).start()
            return self._send(200, dict(storage.overview(DATA_DIR), moved=moved))
        if parts == ["api", "storage", "copy"]:  # "Copy now": every copy and a backup, at once
            try:
                with closing(db()) as con:
                    storage.write_copies(con, DATA_DIR, FEYNMAN_DIR, True, log)
                storage.backup(DB_PATH, DATA_DIR, True, log)
            except (OSError, sqlite3.Error) as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, storage.overview(DATA_DIR))
        if parts == ["api", "reveal"]:
            try:
                platforms.reveal(str(body.get("path") or ""))
            except (ValueError, OSError) as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, {"ok": True})
        if parts == ["api", "pick-folder"]:
            start = str(body.get("start") or load_config().get("last_save_dir") or "")
            path = platforms.choose_folder(str(body.get("title") or "Choose a folder")[:200], start)
            return self._send(200, {"unavailable": True} if path is None else {"path": path})
        con = db()
        try:
            if parts == ["api", "refresh"]:
                run_refresh_bg()
                return self._send(200, {"ok": True})
            if parts[:2] == ["api", "paper"] and len(parts) == 3:
                allowed = {k: body[k] for k in ("status", "vote", "kind", "list", "expires", "in_library", "tags", "notes")
                           if k in body}
                for k, cap in (("tags", 500), ("notes", 50000)):
                    if k in allowed:
                        allowed[k] = str(allowed[k] or "")[:cap]
                if allowed:
                    con.execute("UPDATE papers SET %s WHERE id=?" % ",".join("%s=?" % k for k in allowed),
                                list(allowed.values()) + [parts[2]])
                    con.execute("UPDATE papers SET lib_added=? WHERE id=? AND lib_added IS NULL AND %s" % library.IN_LIBRARY,
                                (now(), parts[2]))
            elif parts == ["api", "library", "import", "watch"]:  # stop (or resume) watching a folder you imported
                f = os.path.abspath(os.path.expanduser(str(body.get("folder") or "")))
                off = [x for x in (load_config().get("pdf_watch_off") or []) if x != f]
                write_config({"pdf_watch_off": off if body.get("on") else off + [f]})
                return self._send(200, {"ok": True, "folders": pdfimport.watched(con, load_config().get("pdf_watch_off") or [])})
            elif parts == ["api", "library", "import", "check"]:  # look in the watched folders now
                if pdfimport.STATE["running"]:
                    return self._send(409, {"error": "An import is running; the folders are checked when it ends."})
                cfg = load_config()
                threading.Thread(target=pdfimport.check_folders, args=(db, load_config, import_ai, now, cfg.get("pdf_watch_off") or []),
                                 daemon=True).start()
                return self._send(200, {"ok": True})
            elif parts == ["api", "library", "import"]:  # import a folder of PDFs and every folder inside it
                f = os.path.abspath(os.path.expanduser(str(body.get("folder") or "")))
                if f in (load_config().get("pdf_watch_off") or []):  # imported again: watched again
                    write_config({"pdf_watch_off": [x for x in load_config()["pdf_watch_off"] if x != f]})
                try:
                    imp = pdfimport.run(db, load_config, import_ai if body.get("ai", True) else None, now,
                                        str(body.get("folder") or ""), str(body.get("tags") or "")[:200])
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)})
                return self._send(200, {"ok": True, "id": imp, "total": pdfimport.STATE["total"]})
            elif parts == ["api", "library", "import", "fix"]:  # your decision for one file
                try:
                    pdfimport.fix(con, str(body.get("import") or ""), str(body.get("path") or ""), str(body.get("action") or ""),
                                  str(body.get("value") or ""), now)
                except (ValueError, RuntimeError, urllib.error.URLError, OSError) as e:
                    return self._send(400, {"error": str(e)[:300]})
                return self._send(200, dict(pdfimport.status(con, str(body.get("import") or "")), ok=True))
            elif parts == ["api", "library", "add"]:
                try:
                    meta = library.add(con, str(body.get("ref") or ""), str(body.get("tags") or "")[:500], now())
                except (ValueError, urllib.error.URLError, OSError) as e:
                    return self._send(400, {"error": str(e)})
                con.commit()
                library.lookup_now(db, meta["id"])  # its references at once, not at the watcher's next round
                return self._send(200, {"ok": True, "id": meta["id"], "title": meta["title"]})
            elif parts == ["api", "equations", "save"]:
                try:
                    r = equations.save(con, body, now())
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                con.commit()
                return self._send(200, dict(r, ok=True))
            elif parts == ["api", "notes", "save"]:
                try:
                    note = notes.save(con, body, now())
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                con.commit()
                return self._send(200, {"ok": True, "note": note})
            elif parts[:3] == ["api", "notes", "delete"] and len(parts) == 4:
                notes.delete(con, parts[3])
                noteexport.remove_files(DATA_DIR, parts[3])
            elif parts[:2] == ["api", "journals"]:
                try:
                    if parts == ["api", "journals", "suggest"]:
                        with journals.refreshing(bool(body.get("fresh"))):
                            return self._send(200, {"journals": journals.with_jif(con, journals.suggest(con, load_config(), str(body.get("text") or "")))})
                    if parts == ["api", "journals", "impact-factor"]:
                        jif = journals.set_jif(con, body, now())
                        con.commit()
                        return self._send(200, {"ok": True, "jif": jif})
                    if parts == ["api", "journals", "save"]:
                        journals.save(con, body, now())
                    elif parts[:3] == ["api", "journals", "unsave"] and len(parts) == 4:
                        journals.unsave(con, parts[3])
                    elif parts == ["api", "journals", "settings"]:
                        key = str(body.get("openalex_api_key") or "").strip()
                        if key and not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", key):
                            raise ValueError("That does not look like an OpenAlex key.")
                        write_config({"openalex_api_key": key})
                        return self._send(200, {"ok": True, "has_key": bool(key)})
                    else:
                        return self._send(404, {"error": "unknown endpoint"})
                except journals.Budget as e:
                    return self._send(429, {"error": str(e)})
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)})
                con.commit()
                return self._send(200, {"ok": True, "journals": journals.with_jif(con, journals.saved(con))})
            elif parts == ["api", "notes", "folder"]:
                try:
                    folder = notes.save_folder(con, body, now())
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                con.commit()
                return self._send(200, {"ok": True, "folder": folder})
            elif parts[:3] == ["api", "notes", "folder-delete"] and len(parts) == 4:
                notes.delete_folder(con, parts[3])
            elif parts == ["api", "equations", "image"]:
                try:
                    token, ext = equations.put_images(DATA_DIR, body.get("files"))
                except (ValueError, TypeError, base64.binascii.Error) as e:
                    return self._send(400, {"error": str(e)})
                return self._send(200, {"ok": True, "ext": ext, "url": "/api/equations/image/%s.%s?name=%s" % (
                    token, ext, urllib.parse.quote(str(body.get("name") or "equation")[:120]))})
            elif parts[:3] == ["api", "equations", "delete"] and len(parts) == 4:
                equations.delete(con, parts[3])
            elif parts in (["api", "equations", "folder"], ["api", "equations", "folder-delete"]):
                try:
                    if parts[2] == "folder":
                        f = equations.save_folder(con, body, now())
                    else:
                        equations.delete_folder(con, str(body.get("id") or ""))
                        f = None
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                con.commit()
                return self._send(200, {"ok": True, "folder": f, "folders": equations.folders(con)})
            elif parts == ["api", "library", "link"]:
                library.link_citations(db, now)
            elif parts[:2] == ["api", "lesson"] and len(parts) == 3 and "status" in body:
                con.execute("UPDATE lessons SET status=? WHERE id=?", (body["status"], parts[2]))
            elif parts[:2] == ["api", "flag"] and len(parts) == 3 and "resolved" in body:
                con.execute("UPDATE flags SET resolved=? WHERE id=?", (1 if body["resolved"] else 0, parts[2]))
            elif parts == ["api", "flag"] and body.get("title"):
                con.execute("INSERT INTO flags VALUES(?,?,?,?,?)", ("f%d" % time.time(), body["title"][:200],
                                                                   body.get("body", "")[:4000], 0, time.time()))
            elif parts == ["api", "topic"] and body.get("name"):
                name = body["name"].strip()[:120]
                exp = (dt.datetime.now() + dt.timedelta(days=load_config()["topic_days"])).replace(microsecond=0).isoformat()
                con.execute("INSERT INTO topics VALUES(?,?,?,?,?)", ("t%d" % (time.time() * 1000), name,
                                                                     body.get("query") or arxiv_topic_query(name), now(), exp))
            elif parts[:2] == ["api", "topic-delete"] and len(parts) == 3:
                con.execute("DELETE FROM topics WHERE id=?", (parts[2],))
                con.execute("DELETE FROM papers WHERE topic_id=? AND kind='topic' AND vote<1 AND status!='read'", (parts[2],))
            elif parts == ["api", "setup"]:
                return self._send(*setup(con, body))
            elif parts == ["api", "setup", "suggest"]:
                return self._send(*setup_suggest(con, body))
            elif parts == ["api", "setup", "example"]:
                return self._send(*load_example(con, body.get("name") or "cell-mechanics"))
            elif parts == ["api", "profile"]:
                for k in ("paper", "current", "methods", "field"):
                    if k in body:
                        con.execute("INSERT OR REPLACE INTO profile VALUES(?,?)", (k, str(body[k])[:8000]))
            elif parts == ["api", "feynman"]:
                kind, target = body.get("kind"), str(body.get("target") or "").strip()[:6000]
                if kind not in FEYNMAN_KINDS or not target:
                    return self._send(400, {"error": "bad Feynman request"})
                if not feynman_bin(load_config()):
                    return self._send(400, {"error": "Feynman not found. Install it, or set feynman_bin in config.json."})
                jid = start_feynman(con, kind, target, str(body.get("label") or target)[:200], str(body.get("ref") or "")[:300])
                return self._send(200, {"ok": True, "id": jid})
            elif parts == ["api", "peer"] and body.get("name"):
                try:
                    name, note = str(body["name"]), str(body.get("note") or "")
                    if not body.get("openalex") and (len(name.split()) >= 3 or "," in name):  # "Lena Vogel ETHZ": the name, at a place
                        try:
                            head, place = peerid.split_query(con, load_config(), name, lambda h, t: False)
                        except Exception:  # noqa: BLE001  (offline: follow the name as typed)
                            head, place = name, None
                        if place:
                            name, note = head, note or place["name"]
                    add_peer(con, name, note, str(body.get("openalex") or ""))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            elif parts == ["api", "peers", "settings"]:  # what "recent" means for peers: the last N years, 0 for any time
                n = int(body.get("since_years") if body.get("since_years") is not None else 3)
                if n not in (0, 1, 2, 3, 5, 10):
                    return self._send(400, {"error": "Choose 1, 2, 3, 5 or 10 years, or any time."})
                write_config({"peer_since_years": n})
            elif parts[:2] == ["api", "peer-rename"] and len(parts) == 3:  # follow the spelling the papers use
                name = " ".join(str(body.get("name") or "").split())[:120]
                pr = con.execute("SELECT * FROM peers WHERE id=?", (parts[2],)).fetchone()
                if not pr or not name_key(name)[0] or not same_person(name, pr["name"]):
                    return self._send(400, {"error": "That is not the same person's name."})
                con.execute("UPDATE peers SET name=?, query=? WHERE id=?", (name, peer_query(name), pr["id"]))
                tag_library(con, {"id": pr["id"], "name": name})
            elif parts[:2] in (["api", "peer-verify"], ["api", "peer-identity"], ["api", "peer-check"]) and len(parts) == 3:
                pr = con.execute("SELECT * FROM peers WHERE id=?", (parts[2],)).fetchone()
                if not pr:
                    return self._send(404, {"error": "No such peer."})
                try:
                    if parts[1] == "peer-identity":  # you chose which researcher this is
                        ids = [str(x) for x in body.get("ids") or []]
                        if not ids:
                            con.execute("DELETE FROM peer_identity WHERE peer_id=?", (pr["id"],))
                            con.execute("DELETE FROM peer_checks WHERE peer_id=? AND how!='you'", (pr["id"],))
                        else:
                            peerid.set_identity(con, load_config(), pr["id"], ids, "you", now())
                    elif parts[1] == "peer-check":  # your own answer for one paper
                        peerid.decide(con, pr["id"], str(body.get("paper") or ""), str(body.get("verdict") or ""), now())
                        con.commit()
                        return self._send(200, {"ok": True})
                    con.commit()
                    return self._send(200, dict(verify_peer(con, pr), ok=True))
                except journals.Budget as e:
                    return self._send(429, {"error": str(e)})
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)[:300]})
            elif parts[:2] == ["api", "peer-delete"] and len(parts) == 3:
                con.execute("DELETE FROM peer_identity WHERE peer_id=?", (parts[2],))
                con.execute("DELETE FROM peer_checks WHERE peer_id=?", (parts[2],))
                con.execute("DELETE FROM peers WHERE id=?", (parts[2],))
                con.execute("DELETE FROM papers WHERE peer_id=? AND kind='peer' AND vote<1 AND status!='read'", (parts[2],))
                con.execute("UPDATE papers SET peer_id=NULL, kind=CASE kind WHEN 'peer' THEN 'core' ELSE kind END WHERE peer_id=?", (parts[2],))
            elif parts == ["api", "peer-names-ai"]:  # the AI picks which researcher the typed text means
                try:
                    return self._send(200, peer_names_ai(con, str(body.get("q") or "")))
                except journals.Budget as e:
                    return self._send(429, {"error": str(e)})
                except Exception as e:  # noqa: BLE001
                    return self._send(200, {"error": "Could not ask the AI: %s" % str(e)[:300]})
            elif parts == ["api", "peer-suggest"]:
                con.close()
                try:
                    return self._send(200, {"suggestions": suggest_peers()})
                except Exception as e:
                    return self._send(200, {"error": "Could not get suggestions: %s" % e})
            elif parts[:2] == ["api", "job-delete"] and len(parts) == 3:
                con.execute("DELETE FROM jobs WHERE id=? AND status NOT IN ('queued','running')", (parts[2],))
            elif parts == ["api", "log"] and body.get("text"):
                con.execute("INSERT INTO learnlog(text,at) VALUES(?,?)", (body["text"][:500], now()))
            else:
                return self._send(404, {"error": "unknown endpoint"})
            con.commit()
            return self._send(200, {"ok": True})
        finally:
            try:
                con.close()
            except Exception:
                pass


    # ---------------------------------------------------------------- Feynman chat
    def _fy_get(self, parts, query):
        try:
            if parts == ["sessions"]:
                sessions = fychat.list_sessions(FEYNMAN_DIR)
                with closing(db()) as con:
                    meta = {r["session_path"]: r["project_id"] for r in con.execute("SELECT * FROM chat_meta")}
                    names = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM projects")}
                    infolder, folders = workspace.chat_folder_of(con), workspace.chat_folders(con)
                known = {f["id"] for f in folders}
                for x in sessions:
                    x["project_id"] = meta.get(os.path.realpath(x["path"])) or meta.get(x["path"])
                    x["project"] = names.get(x["project_id"], "")
                    fid = infolder.get(os.path.realpath(x["path"]), "")
                    x["folder"] = fid if fid in known else ""
                return self._send(200, {"sessions": sessions, "folders": folders})
            if parts == ["catalog"]:  # every Feynman skill and workflow, and the Research Desk skills (fychat.catalog)
                return self._send(200, {"items": fychat.catalog(), "feynman": bool(feynman_bin(load_config()))})
            if parts in (["projects"], ["skills"], ["settings"]) or parts[:1] == ["project"]:
                with closing(db()) as con:
                    if parts == ["projects"]:
                        return self._send(200, {"projects": rows(con, """SELECT p.*, (SELECT COUNT(*) FROM project_files f
                            WHERE f.project_id=p.id) AS files, (SELECT COUNT(*) FROM chat_meta c WHERE c.project_id=p.id) AS chats
                            FROM projects p ORDER BY updated DESC""")})
                    if parts == ["skills"]:
                        return self._send(200, {"skills": rows(con, "SELECT * FROM skills ORDER BY name")})
                    if parts == ["settings"]:
                        c = load_config()
                        return self._send(200, {"instructions": profile_dict(con).get("chat_instructions", ""),
                                                "ollama_tools": c.get("ollama_tools", True), "ollama_ground": c.get("ollama_ground", True)})
                    pr = con.execute("SELECT * FROM projects WHERE id=?", (parts[1] if len(parts) > 1 else "",)).fetchone()
                    if not pr:
                        return self._send(404, {"error": "No such project."})
                    files = rows(con, "SELECT id,name,kind,ref,chars,added FROM project_files WHERE project_id=? ORDER BY added",
                                 (pr["id"],))
                    return self._send(200, {"project": dict(pr), "files": files})
            if parts == ["files"]:
                return self._send(200, {"files": fychat.list_files(FEYNMAN_DIR)})
            if parts == ["file"]:
                return self._send(200, {"path": query.get("path"), "text": fychat.read_file(FEYNMAN_DIR, query.get("path"))})
            if parts == ["desk-tools"]:
                return self._send(200, deskskills.status())
            if parts[:1] == ["export"] and len(parts) == 2 and "." in parts[1]:
                token, ext = parts[1].split(".", 1)
                data, ctype = exports.get(DATA_DIR, token, ext)
                name = re.sub(r"[^\w .()+-]", "_", query.get("name") or "chat")[:120] + "." + ext
                return self._file(data, ctype, name, inline=not query.get("download"))
            if parts[:1] == ["stats"] and len(parts) == 2:  # tokens, cost and context use for the whole chat
                chat = fychat.get(parts[1])
                return self._send(200, chat.request({"type": "get_session_stats"}, timeout=15) or {})
            if parts[:1] == ["stream"] and len(parts) == 2:
                return self._fy_stream(fychat.get(parts[1]), int(query.get("after") or 0))
        except (KeyError, ValueError) as e:
            return self._send(404, {"error": str(e).strip("'\"")})
        return self._send(404, {"error": "not found"})

    # ------------------------------------------------------------ LaTeX writing (write.html)
    def _file(self, data, ctype, name=None, inline=True):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        if name:
            self.send_header("Content-Disposition", '%s; filename="%s"' % ("inline" if inline else "attachment",
                                                                          re.sub(r'[^\w.\- ]', "_", name)))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _tex_get(self, parts, query):
        cfg = load_config()
        try:
            with closing(db()) as con:
                if parts == ["projects"]:
                    eng = writer.engines(cfg, DATA_DIR)
                    return self._send(200, {"projects": writer.listing(con), "engines": eng,
                                            "can_install": (__import__("platform").system(), __import__("platform").machine())
                                            in writer.TECTONIC_ASSETS,
                                            "templates": writer.templates(DATA_DIR)})
                if parts == ["engines"]:
                    return self._send(200, writer.engines_info(cfg, DATA_DIR))
                if parts == ["template-preview"]:
                    path = writer.preview_path(DATA_DIR, query.get("id", ""))
                    if not os.path.isfile(path):
                        return self._send(404, {"error": "No preview."})
                    with open(path, "rb") as f:
                        return self._file(f.read(), "image/jpeg", "preview.jpg", inline=True)
                if parts == ["install-status"]:
                    return self._send(200, dict(texengines.INSTALL))
                if parts == ["share-identity"]:
                    return self._send(200, self._who(cfg))
                if parts[:1] == ["zotero"]:
                    try:
                        if parts == ["zotero", "status"]:
                            return self._send(200, refs.zotero_status(cfg))
                        if parts == ["zotero", "collections"]:
                            return self._send(200, {"collections": refs.zotero_collections(cfg, query.get("source", "local"))})
                        if parts == ["zotero", "items"]:
                            return self._send(200, {"items": refs.zotero_items(cfg, query.get("source", "local"), query.get("q", ""),
                                                                               query.get("collection", ""))})
                    except urllib.error.HTTPError as e:
                        return self._send(502, {"error": "Zotero answered HTTP %d." % e.code})
                    except (urllib.error.URLError, OSError) as e:
                        return self._send(502, {"error": "Could not reach Zotero: %s" % getattr(e, "reason", e)})
                pid = query.get("p") or (parts[1] if len(parts) > 1 else "")
                if parts == ["bib"]:
                    papers = rows(con, "SELECT * FROM papers WHERE %s ORDER BY COALESCE(lib_added,added) DESC" % library.IN_LIBRARY)
                    return self._send(200, {"entries": library.bibtex_entries(papers)})
                proj = writer.get(con, pid)
                d = writer.pdir(DATA_DIR, pid)
                if parts[0] == "p":
                    return self._send(200, dict(proj, settings=writer.project_settings(cfg, proj), **writer.tree(d)))
                if parts == ["file"]:
                    path = writer.safe(d, query.get("path"))
                    if not os.path.isfile(path):
                        return self._send(404, {"error": "No such file."})
                    if writer.kind_of(path) == "text" and not query.get("raw"):
                        with open(path, encoding="utf-8", errors="replace") as f:
                            return self._send(200, {"text": f.read(), "mtime": os.path.getmtime(path)})
                    with open(path, "rb") as f:
                        data = f.read()
                    ext = os.path.splitext(path)[1].lower()
                    ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
                             ".svg": "image/svg+xml", ".webp": "image/webp", ".pdf": "application/pdf"}.get(ext, "application/octet-stream")
                    return self._file(data, ctype, os.path.basename(path), inline=not query.get("download"))
                if parts[0] == "pdf":
                    stem = os.path.splitext(proj["main"])[0].rsplit("/", 1)[-1]
                    path = os.path.join(d, ".out", stem + ".pdf")
                    if not os.path.isfile(path):
                        return self._send(404, {"error": "Not compiled yet."})
                    with open(path, "rb") as f:
                        return self._file(f.read(), "application/pdf", writer.base_name(proj, writer.project_settings(cfg, proj)) + ".pdf",
                                          inline=not query.get("download"))
                if parts[0] == "zip":
                    return self._file(writer.export_zip(d), "application/zip", proj["name"] + ".zip", inline=False)
                if parts == ["refs"]:
                    return self._send(200, self._refs_state(d, proj))
                if parts == ["share"]:
                    return self._send(200, dict(sharing.public_state(DATA_DIR, pid, d), who=self._who(cfg)))
                if parts == ["comments"]:
                    return self._send(200, {"threads": sharing.comments(d), "who": self._who(cfg)})
                if parts == ["conflict"]:
                    return self._send(200, sharing.conflict_detail(DATA_DIR, pid, query.get("path", "")))
                if parts == ["project-file"]:
                    return self._file(sharing.export_project_file(con, pid, d), "application/zip", proj["name"] + ".zip",
                                      inline=not query.get("download"))
                if parts == ["history"]:
                    return self._send(200, {"versions": writer.history(con, pid, query.get("path"))})
                if parts == ["version"]:
                    return self._send(200, writer.version(con, pid, int(query.get("id") or 0)))
                if parts == ["ars-prompt"]:
                    files = [f["path"] for f in writer.tree(d)["files"]]
                    return self._send(200, {"text": ars.write_prompt(query.get("action", ""), d, proj["main"], files),
                                            "installed": ars.status(cfg)["installed"]})
                if parts == ["sync", "forward"]:
                    r = writer.forward(d, proj["main"], query.get("file", ""), int(query.get("line") or 1))
                    return self._send(200, r or {"none": True})
                if parts == ["sync", "backward"]:
                    r = writer.backward(d, proj["main"], int(query.get("page") or 1), float(query.get("x") or 0),
                                        float(query.get("y") or 0))
                    return self._send(200, r or {"none": True})
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        return self._send(404, {"error": "not found"})

    @staticmethod
    def _who(cfg):
        name = (cfg.get("share_name") or "").strip()
        if not name:
            try:
                import getpass
                name = getpass.getuser()
            except Exception:
                name = ""
        return {"name": name or "Research Desk user", "email": (cfg.get("share_email") or "").strip(), "set": bool(cfg.get("share_name"))}

    @staticmethod
    def _refs_state(d, proj):
        bibs = [f for f in writer.all_files(d) if f.lower().endswith(".bib")]

        def read(rel):
            with open(writer.safe(d, rel), encoding="utf-8", errors="replace") as f:
                return f.read()
        try:
            main = read(proj["main"])
        except OSError:
            main = ""
        typ = writer.is_typst(proj)
        return {"entries": refs.project_entries(d, bibs, read), "bibs": bibs,
                "setup": refs.typst_bib_setup(main) if typ else refs.bib_setup(main), "main": proj["main"], "typst": typ,
                "styles": [{"id": a, "label": b} for a, b in (refs.TYPST_STYLES if typ else refs.STYLES)]}

    @staticmethod
    def _paper_entry(meta):
        """A library/arXiv/Crossref record (library.resolve) as a reference entry."""
        names = [n.strip() for n in (meta.get("authors") or "").split(",") if n.strip()]
        author = " and ".join(("%s, %s" % (n.split()[-1], " ".join(n.split()[:-1])) if len(n.split()) > 1 else n) for n in names)
        f = {"author": author, "title": meta.get("title", ""), "year": meta.get("year", ""), "doi": meta.get("doi", ""),
             "url": meta.get("url", "")}
        pid = meta.get("id", "")
        if pid.startswith("arxiv:"):
            f.update(eprint=pid[6:], archiveprefix="arXiv")
        venue = meta.get("venue", "")
        if venue and not venue.startswith("arXiv "):
            f["journal"] = venue
        return {"type": "article" if f.get("journal") else "misc", "fields": {k: v for k, v in f.items() if v}}

    def _tex_post(self, parts, body):
        cfg = load_config()
        action = parts[0] if parts else ""
        try:
            if action == "install-tinytex":
                texengines.install_tinytex_bg(DATA_DIR)
                return self._send(200, {"ok": True})
            if action == "remove-tinytex":
                texengines.remove_tinytex(DATA_DIR)
                return self._send(200, {"ok": True})
            if action == "packages":
                pk = [p for p in re.split(r"[\s,]+", str(body.get("packages") or "")) if p]
                dists = [x for x in texengines.distributions(cfg, DATA_DIR) if x["can_install_packages"]]
                dist = next((x for x in dists if x["id"] == body.get("dist")), dists[0] if dists else None)
                if not dist:
                    return self._send(400, {"error": "No TeX installation here can install packages. Install TinyTeX first."})
                code, out = texengines.install_packages(dist, pk)
                return self._send(200 if code == 0 else 400, {"ok": code == 0, "output": out[-6000:],
                                                             **({} if code == 0 else {"error": "tlmgr failed: " + out[-400:]})})
            if action == "defaults":
                st = texengines.merge(body.get("settings") or {})
                texengines.extra_args(st["extra_args"])
                st.pop("sync_dir", None)
                st.pop("output_name", None)
                write_config({"tex_defaults": st})
                return self._send(200, {"ok": True, "defaults": st})
            if action == "delete-template":
                writer.delete_template(DATA_DIR, str(body.get("id") or ""))
                return self._send(200, {"ok": True})
            if action == "style-add":
                return self._send(200, dict(writer.add_style(DATA_DIR, str(body.get("name") or ""), str(body.get("description") or ""),
                                                             body.get("files") or []), ok=True))
            if action == "style-check":
                return self._send(200, writer.check_style(cfg, DATA_DIR, str(body.get("id") or "")))
            if action == "style-preview":
                writer.set_preview(DATA_DIR, str(body.get("id") or ""), body.get("data"))
                return self._send(200, {"ok": True})
            if action == "share-identity":
                name = " ".join(str(body.get("name") or "").split())[:80]
                if not name:
                    raise ValueError("Give your name: collaborators see it on your edits and comments.")
                write_config({"share_name": name, "share_email": str(body.get("email") or "").strip()[:120]})
                return self._send(200, dict(self._who(load_config()), ok=True))
            if action in ("share-open-folder", "share-clone"):
                with closing(db()) as con:
                    if action == "share-open-folder":
                        pid = sharing.open_folder(con, DATA_DIR, body.get("folder"), now(), self._who(cfg))
                    else:
                        pid = sharing.clone_git(con, DATA_DIR, body.get("url"), now(), self._who(cfg))
                    con.commit()
                return self._send(200, {"ok": True, "id": pid})
            if action == "zotero-connect":
                refs.zotero_connect(write_config, body.get("user"), body.get("key"))
                return self._send(200, dict(refs.zotero_status(load_config()), ok=True))
            if action == "zotero-disconnect":
                refs.zotero_disconnect(write_config)
                return self._send(200, dict(refs.zotero_status(load_config()), ok=True))
            if action == "install-engine":
                path = writer.install_typst(DATA_DIR) if body.get("engine") == "typst" else writer.install_tectonic(DATA_DIR)
                return self._send(200, {"ok": True, "path": path, "engines": writer.engines(cfg, DATA_DIR)})
            if action == "ai":
                prompt = writer.ai_prompt(body.get("action", ""), str(body.get("text") or ""), str(body.get("instruction") or ""),
                                          str(body.get("error") or ""), str(body.get("context") or ""), bool(body.get("typst")))
                ailog.set_purpose("write")
                text, model = aimodels.call(ai_ask, cfg, prompt)
                return self._send(200, {"text": writer.clean_ai(text), "model": model})
            with closing(db()) as con:
                if action == "project":
                    pid = writer.create(con, DATA_DIR, body.get("name"), body.get("template"), now(), cfg)
                    con.commit()
                    return self._send(200, {"ok": True, "id": pid})
                if action == "import":
                    pid = writer.import_zip(con, DATA_DIR, str(body.get("name") or ""), base64.b64decode(body.get("data") or ""), now())
                    sharing.import_meta(con, pid, writer.pdir(DATA_DIR, pid))  # a project file keeps its comments and main file
                    con.commit()
                    return self._send(200, {"ok": True, "id": pid})
                pid = str(body.get("p") or "")
                proj = writer.get(con, pid)
                d = writer.pdir(DATA_DIR, pid)
                result = {"ok": True}
                if action == "rename":
                    writer.rename(con, DATA_DIR, pid, str(body.get("name") or "").strip()[:200] or proj["name"])
                elif action == "settings":
                    if "main" in body:
                        writer.safe(d, body["main"])
                        con.execute("UPDATE tex_projects SET main=? WHERE id=?", (body["main"], pid))
                    if isinstance(body.get("settings"), dict):
                        try:
                            own = json.loads(proj.get("settings") or "{}")
                        except ValueError:
                            own = {}
                        own.update({k: v for k, v in body["settings"].items() if k in texengines.DEFAULTS})
                        own = {k: v for k, v in texengines.clean(texengines.merge(own)).items() if k in own}
                        texengines.extra_args(own.get("extra_args", ""))
                        if own.get("sync_dir"):
                            own["sync_dir"] = os.path.abspath(os.path.expanduser(own["sync_dir"]))
                            if not os.path.isdir(own["sync_dir"]):
                                return self._send(400, {"error": "The folder to keep updated does not exist."})
                        con.execute("UPDATE tex_projects SET settings=? WHERE id=?", (json.dumps(own), pid))
                        result["settings"] = writer.project_settings(cfg, dict(proj, settings=json.dumps(own)))
                    if body.get("compiler") in ("pdflatex", "xelatex", "lualatex"):
                        con.execute("UPDATE tex_projects SET compiler=? WHERE id=?", (body["compiler"], pid))
                elif action == "save-template":
                    result["id"] = writer.save_as_template(DATA_DIR, d, proj, str(body.get("name") or ""),
                                                           str(body.get("description") or ""))
                elif action == "export":
                    try:
                        st = writer.project_settings(cfg, proj)
                        written = writer.export(d, proj, st, body.get("dest"), set(body.get("what") or ["pdf"]),
                                                "zip" if body.get("format") == "zip" else "folder", bool(body.get("subfolder")),
                                                bool(body.get("overwrite")))
                    except FileExistsError as e:
                        return self._send(409, {"error": "Some files already exist.", "conflict": e.args[0][:50]})
                    result["written"] = written
                    write_config({"last_save_dir": os.path.abspath(os.path.expanduser(str(body.get("dest"))))})
                elif action == "duplicate":
                    result["id"] = writer.duplicate(con, DATA_DIR, pid, now())
                elif action == "delete":
                    collab.write_deleted(pid)  # shared with a code: the owner stops sharing, a member leaves
                    writer.remove(con, DATA_DIR, pid)
                elif action == "save":
                    path = writer.safe(d, body.get("path"))
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    text = str(body.get("text") or "")
                    base = body.get("base")  # the text this editor last read or saved
                    if isinstance(base, str) and os.path.isfile(path):
                        with open(path, encoding="utf-8", errors="replace") as f:
                            disk = f.read()
                        if disk not in (base, text):  # changed on disk meanwhile (a collaborator's change arrived)
                            merged, n = sharing.merge3(base, text, disk)
                            if n == 0:
                                text = result["merged"] = merged
                            else:  # the same lines: yours is saved, theirs is kept beside it
                                rel = os.path.relpath(path, d).replace(os.sep, "/")
                                copy = collab.conflict_copy(pid, rel)
                                cpath = writer.safe(d, copy)
                                with open(cpath + ".rd-tmp", "w", encoding="utf-8", newline="") as f:
                                    f.write(disk)
                                os.replace(cpath + ".rd-tmp", cpath)
                                result["copy"] = copy
                                collab.saved_copy(pid, copy)
                    tmp = path + ".rd-tmp"
                    with open(tmp, "w", encoding="utf-8", newline="") as f:
                        f.write(text)
                    os.replace(tmp, path)
                    result["mtime"] = os.path.getmtime(path)
                    writer.touch(con, pid, now())
                elif action == "new-file":
                    path = writer.safe(d, body.get("path"))
                    if os.path.exists(path):
                        return self._send(400, {"error": "A file with that name already exists."})
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "w", encoding="utf-8", newline="\n") as f:
                        f.write(str(body.get("text") or ""))
                elif action == "new-folder":
                    os.makedirs(writer.safe(d, body.get("path")), exist_ok=True)
                elif action == "upload":
                    rel = str(body.get("path") or "")
                    if os.path.exists(writer.safe(d, rel)):
                        writer.snapshot(con, pid, d, now(), only=rel)
                    result["size"] = writer.save_upload(d, rel, body.get("data"))
                elif action == "move":
                    src, dst = writer.safe(d, body.get("from")), writer.safe(d, body.get("to"))
                    if not os.path.exists(src):
                        return self._send(400, {"error": "No such file."})
                    if os.path.exists(dst):
                        return self._send(400, {"error": "Something with that name already exists."})
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    os.replace(src, dst)
                    old, new = body["from"].strip("/"), body["to"].strip("/")
                    con.execute("UPDATE tex_history SET path=? || substr(path, ?) WHERE project_id=? AND (path=? OR path LIKE ?)",
                                (new, len(old) + 1, pid, old, old + "/%"))
                    if proj["main"] == old or proj["main"].startswith(old + "/"):
                        con.execute("UPDATE tex_projects SET main=? WHERE id=?", (new + proj["main"][len(old):], pid))
                elif action == "delete-file":
                    rel = str(body.get("path") or "")
                    path = writer.safe(d, rel)
                    if os.path.isdir(path):
                        for f in writer.all_files(path):
                            writer.snapshot(con, pid, d, now(), only=rel.strip("/") + "/" + f)
                        shutil.rmtree(path)
                    elif os.path.isfile(path):
                        writer.snapshot(con, pid, d, now(), only=rel)
                        os.remove(path)
                elif action == "compile":
                    if body.get("clean"):
                        shutil.rmtree(os.path.join(d, ".out"), ignore_errors=True)
                    writer.snapshot(con, pid, d, now())
                    con.commit()
                    result = writer.compile_project(cfg, DATA_DIR, proj)
                    if result.get("fresh"):
                        con.execute("UPDATE tex_projects SET compiled=? WHERE id=?", (now(), pid))
                elif action == "restore":
                    v = writer.version(con, pid, int(body.get("id") or 0))
                    path = writer.safe(d, v["path"])
                    writer.snapshot(con, pid, d, now(), only=v["path"]) if os.path.exists(path) else None
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "w", encoding="utf-8", newline="") as f:
                        f.write(v["text"])
                    result["path"] = v["path"]
                elif action.startswith("share-") or action.startswith("comment-"):
                    who = self._who(cfg)
                    if action == "share-folder":
                        result.update(sharing.link_folder(con, DATA_DIR, pid, body.get("parent"), proj["name"], who))
                    elif action == "share-git":
                        result.update(sharing.link_git(con, DATA_DIR, pid, body.get("url"), who))
                    elif action == "share-sync":
                        result.update(sharing.sync(con, DATA_DIR, pid, who, str(body.get("message") or "").strip()[:300] or None))
                    elif action == "share-unlink":
                        sharing.unlink(DATA_DIR, pid)
                    elif action == "share-auto":
                        sharing.set_auto(DATA_DIR, pid, body.get("on"))
                    elif action == "share-resolve":
                        result.update(sharing.resolve(con, DATA_DIR, pid, str(body.get("path") or ""), body.get("choice"),
                                                      body.get("text"), who) or {})
                    elif action == "comment-add":
                        result["thread"] = sharing.add_comment(d, who, str(body.get("file") or ""), body.get("line"),
                                                               body.get("quote"), body.get("text"))
                    elif action == "comment-reply":
                        sharing.reply(d, who, str(body.get("thread") or ""), body.get("text"))
                    elif action == "comment-resolve":
                        sharing.reply(d, who, str(body.get("thread") or ""), "", "resolve" if body.get("resolved") else "reopen")
                    elif action == "comment-delete":
                        sharing.reply(d, who, str(body.get("thread") or ""), "", "delete")
                    else:
                        return self._send(404, {"error": "unknown endpoint"})
                    for rel in result.get("changed") or []:  # what collaborators changed is in History too
                        writer.snapshot(con, pid, d, now(), only=rel)
                    if action.startswith("comment-"):
                        result["threads"] = sharing.comments(d)
                    result["share"] = sharing.public_state(DATA_DIR, pid, d)
                elif action in ("refs-add", "refs-update", "refs-delete", "refs-setup"):
                    bibs = [f for f in writer.all_files(d) if f.lower().endswith(".bib")]
                    target = str(body.get("bib") or "") or (bibs[0] if bibs else "references.bib")
                    if not target.lower().endswith(".bib"):
                        raise ValueError("References go into a .bib file.")
                    path = writer.safe(d, target)
                    have = open(path, encoding="utf-8", errors="replace").read() if os.path.exists(path) else ""
                    if action == "refs-add":
                        new = []
                        if isinstance(body.get("entries"), list):
                            new += [e for e in body["entries"] if isinstance(e, dict) and isinstance(e.get("fields"), dict)]
                        if body.get("text"):
                            new += refs.parse_any(str(body["text"]), str(body.get("name") or ""))
                        if body.get("ref"):
                            try:
                                new.append(self._paper_entry(library.resolve(str(body["ref"]))))
                            except urllib.error.URLError as e:
                                raise ValueError("Could not look that up: %s" % getattr(e, "reason", e))
                        if body.get("library"):
                            papers = rows(con, "SELECT * FROM papers WHERE %s" % library.IN_LIBRARY)
                            want = set(map(str, body["library"]))
                            new += [dict(refs.parse_bibtex(x["text"])[0], key=x["key"]) for x in library.bibtex_entries(papers)
                                    if x["id"] in want or x["key"] in want]
                        if not new:
                            raise ValueError("Nothing to add.")
                        existing = []
                        for b in bibs:
                            existing += refs.parse_bibtex(open(writer.safe(d, b), encoding="utf-8", errors="replace").read())
                        added, skipped = refs.merge(existing, new)
                        if added:
                            os.makedirs(os.path.dirname(path), exist_ok=True)
                            with open(path, "a", encoding="utf-8", newline="\n") as f:
                                f.write(("\n" if have and not have.endswith("\n") else "") + ("\n" if have else "")
                                        + "\n\n".join(refs.to_bibtex(e) for e in added) + "\n")
                        result.update(added=[e["key"] for e in added], skipped=skipped, created=not have and bool(added))
                    elif action in ("refs-update", "refs-delete"):
                        key = str(body.get("key") or "")
                        span = refs.entry_span(have, key)
                        if not span:
                            raise ValueError("That reference is no longer in %s." % target)
                        if action == "refs-delete":
                            text = have[:span[0]] + have[span[1]:]
                        else:
                            e = body.get("entry") or {}
                            newkey = str(e.get("key") or key).strip()
                            if not re.fullmatch(r"[\w:.+/-]+", newkey):
                                raise ValueError("A citation key can use letters, digits and : . - _ only.")
                            if newkey.lower() != key.lower():
                                for b in bibs:
                                    other = open(writer.safe(d, b), encoding="utf-8", errors="replace").read()
                                    if any(x["key"].lower() == newkey.lower() for x in refs.parse_bibtex(other)):
                                        raise ValueError("Another reference already uses the key %s." % newkey)
                            if e.get("type") not in refs.TYPES:
                                e["type"] = "misc"
                            fields = {str(k).lower(): str(v) for k, v in (e.get("fields") or {}).items()
                                      if re.fullmatch(r"[A-Za-z][\w-]*", str(k)) and str(v).strip()}
                            text = have[:span[0]] + refs.to_bibtex({"key": newkey, "type": e["type"], "fields": fields}) + "\n" + have[span[1]:]
                            result["key"] = newkey
                        with open(path, "w", encoding="utf-8", newline="\n") as f:
                            f.write(text)
                    else:  # refs-setup: make the main file print the bibliography, or change its style
                        mpath = writer.safe(d, proj["main"])
                        tex = open(mpath, encoding="utf-8", errors="replace").read()
                        if writer.is_typst(proj):
                            tex = refs.typst_set_bibliography(tex, target, str(body.get("style") or "ieee"))
                        else:
                            st = refs.bib_setup(tex)
                            style = refs.natbib_style(tex, str(body.get("style") or "unsrt"))
                            if st["manual"]:
                                raise ValueError("This paper types its reference list by hand (thebibliography); edit it there.")
                            if st["biblatex"]:
                                raise ValueError("This paper uses biblatex: choose the style in its \\usepackage[style=…]{biblatex} line.")
                            tex = refs.set_style(tex, style) if st["ready"] and not st["manual"] else refs.add_bibliography(tex, target, style)
                        with open(mpath, "w", encoding="utf-8", newline="") as f:
                            f.write(tex)
                        result["main"] = proj["main"]
                    result.update(bib=target, refs=self._refs_state(d, proj))
                elif action == "add-bib":
                    keys = [str(k) for k in body.get("keys") or []]
                    papers = rows(con, "SELECT * FROM papers WHERE %s ORDER BY COALESCE(lib_added,added) DESC" % library.IN_LIBRARY)
                    entries = {e["key"]: e for e in library.bibtex_entries(papers)}
                    bibs = [f for f in writer.all_files(d) if f.lower().endswith(".bib")]
                    target = str(body.get("bib") or "") or (bibs[0] if bibs else "references.bib")
                    path = writer.safe(d, target)
                    have = open(path, encoding="utf-8", errors="replace").read() if os.path.exists(path) else ""
                    add = [entries[k]["text"] for k in keys if k in entries
                           and not re.search(r"@\w+\s*\{\s*%s\s*," % re.escape(k), have)]
                    if add:
                        with open(path, "a", encoding="utf-8", newline="\n") as f:
                            f.write(("\n" if have and not have.endswith("\n") else "") + "\n" + "\n\n".join(add) + "\n")
                    result.update(bib=target, added=len(add), created=not have)
                else:
                    return self._send(404, {"error": "unknown endpoint"})
                if action not in ("delete", "save"):
                    writer.touch(con, pid, now())
                con.commit()
                return self._send(200, result)
        except (ValueError, OSError, zipfile.BadZipFile) as e:
            return self._send(400, {"error": str(e)})
        except urllib.error.URLError as e:
            return self._send(502, {"error": "Download failed: %s" % e})
        except Exception as e:  # model errors from the AI helper
            return self._send(500, {"error": str(e)})

    def _workspace_post(self, parts, body):
        with closing(db()) as con:
            action = parts[0]
            if action == "settings":
                if "instructions" in body:
                    con.execute("INSERT OR REPLACE INTO profile VALUES('chat_instructions',?)", (str(body.get("instructions") or "")[:20000],))
                local = {k: bool(body[k]) for k in ("ollama_tools", "ollama_ground") if k in body}
                if local:
                    write_config(local)  # takes effect when a local chat next starts or switches model
            elif action == "project":
                pid = body.get("id") or workspace.new_id("p")
                name = str(body.get("name") or "").strip()[:120] or "Untitled project"
                if con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
                    con.execute("UPDATE projects SET name=?, description=?, instructions=?, updated=? WHERE id=?",
                                (name, str(body.get("description") or "")[:2000], str(body.get("instructions") or "")[:40000], now(), pid))
                else:
                    con.execute("INSERT INTO projects VALUES(?,?,?,?,?,?)", (pid, name, str(body.get("description") or "")[:2000],
                                                                             str(body.get("instructions") or "")[:40000], now(), now()))
                con.commit()
                return self._send(200, {"ok": True, "id": pid})
            elif action == "project-delete" and len(parts) == 2:
                con.execute("DELETE FROM projects WHERE id=?", (parts[1],))
                con.execute("DELETE FROM project_files WHERE project_id=?", (parts[1],))
                con.execute("DELETE FROM chat_meta WHERE project_id=?", (parts[1],))  # the chats themselves are kept
            elif action == "project-file":
                pid, src = body.get("project_id"), body.get("source")
                if not con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
                    return self._send(404, {"error": "No such project."})
                if src == "paper":
                    p = con.execute("SELECT * FROM papers WHERE id=?", (body.get("paper_id"),)).fetchone()
                    if not p:
                        return self._send(404, {"error": "No such paper."})
                    name, ref, text = p["title"], p["id"], workspace.paper_text(p)
                elif src == "report":
                    name, ref = os.path.basename(body.get("path") or ""), body.get("path")
                    text = fychat.read_file(FEYNMAN_DIR, ref)
                else:
                    name, ref = os.path.basename(str(body.get("name") or "file"))[:200], ""
                    if name.lower().endswith(".pdf"):
                        import base64
                        text = workspace.pdf_text(base64.b64decode(body.get("data") or ""))
                    elif name.lower().endswith(workspace.TEXT_EXT) or body.get("text") is not None:
                        text = str(body.get("text") or "")
                    else:
                        return self._send(400, {"error": "Add text files (.md, .txt, .tex, .bib, code) or PDFs."})
                text = text[:2_000_000]
                con.execute("INSERT INTO project_files VALUES(?,?,?,?,?,?,?,?)",
                            (workspace.new_id("f"), pid, name, src or "upload", ref, text, len(text), now()))
                con.execute("UPDATE projects SET updated=? WHERE id=?", (now(), pid))
            elif action == "project-file-delete" and len(parts) == 2:
                con.execute("DELETE FROM project_files WHERE id=?", (parts[1],))
            elif action == "skill":
                name = workspace.slug(body.get("name"))
                if not name or not str(body.get("body") or "").strip():
                    return self._send(400, {"error": "A skill needs a name and instructions."})
                sid = body.get("id") or workspace.new_id("s")
                clash = con.execute("SELECT id FROM skills WHERE name=? AND id!=?", (name, sid)).fetchone()
                if clash:
                    return self._send(400, {"error": "You already have a skill called /%s." % name})
                con.execute("INSERT OR REPLACE INTO skills VALUES(?,?,?,?,?,COALESCE((SELECT created FROM skills WHERE id=?),?))",
                            (sid, name, str(body.get("description") or "")[:300], str(body["body"])[:40000],
                             1 if body.get("auto") else 0, sid, now()))
            elif action == "skill-delete" and len(parts) == 2:
                con.execute("DELETE FROM skills WHERE id=?", (parts[1],))
            else:
                return self._send(404, {"error": "unknown endpoint"})
            con.commit()
        return self._send(200, {"ok": True})

    def _fy_stream(self, chat, after):
        """Server-Sent Events: replay the chat's events after `after`, then follow live until the client leaves."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            while True:
                gap, events = chat.events_after(after)
                if gap:
                    self.wfile.write(b'data: {"type":"_resync"}\n\n')
                for seq, rec in events:
                    self.wfile.write(b"id: %d\ndata: %s\n\n" % (seq, json.dumps(rec).encode()))
                    after = seq
                if not events:
                    self.wfile.write(b": keep-alive\n\n")
                self.wfile.flush()
                if not chat.alive and not events:
                    return
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _fy_post(self, parts, body):
        cfg = load_config()
        try:
            if parts == ["open"]:
                if not feynman_bin(cfg):
                    return self._send(400, {"error": "Feynman not found. Install it, or set feynman_bin in config.json."})
                prefs = {"ollama": cfg.get("ollama_model"), "feynman-local": cfg.get("feynman_local_model")}
                try:
                    snap = fychat.open_chat(cfg, feynman_env(), FEYNMAN_DIR, body.get("session"),
                                            body.get("assistant") or "feynman", prefs)
                except fychat.NeedsLogin as e:
                    return self._send(409, {"error": str(e), "login": e.command})
                with closing(db()) as con:
                    path = os.path.realpath(snap["state"]["sessionFile"] or "")
                    if body.get("project_id") and not body.get("session"):
                        con.execute("INSERT OR REPLACE INTO chat_meta VALUES(?,?)", (path, body["project_id"]))
                        con.commit()
                    if body.get("folder") and not body.get("session") and path:
                        try:  # a new chat started while a folder is open goes into it
                            workspace.move_chat(con, path, str(body["folder"]))
                            con.commit()
                        except ValueError:
                            pass
                    row = con.execute("SELECT c.project_id, p.name FROM chat_meta c JOIN projects p ON p.id=c.project_id "
                                      "WHERE c.session_path=?", (path,)).fetchone()
                snap["project"] = {"id": row["project_id"], "name": row["name"]} if row else None
                return self._send(200, snap)
            if parts and parts[0] in ("project", "project-delete", "project-file", "project-file-delete", "skill",
                                      "skill-delete", "settings"):
                return self._workspace_post(parts, body)
            if parts in (["desk-tools-install"], ["desk-tools-remove"]):
                st = deskskills.install(cfg["port"], cfg.get("share_email") or "") if parts == ["desk-tools-install"] else deskskills.remove()
                fychat.CACHE["commands"] = None  # the / menu picks up the skills on the next chat
                return self._send(200, dict(st, ok=True))
            if parts == ["export"]:
                ext = str(body.get("ext") or "")
                token = exports.put(DATA_DIR, ext, body.get("text"))
                return self._send(200, {"ok": True, "url": "/api/fy/export/%s.%s?name=%s" % (
                    token, ext, urllib.parse.quote(str(body.get("name") or "chat")[:120]))})
            if parts == ["rename-session"]:
                return self._send(200, {"ok": True, "name": fychat.rename_session(body.get("path"), body.get("name"))})
            if parts == ["delete"]:
                fychat.delete_session(body.get("path"))
                with closing(db()) as con:
                    workspace.move_chat(con, str(body.get("path") or ""), "")
                    con.commit()
                return self._send(200, {"ok": True})
            if parts and parts[0] in ("chat-folder", "chat-folder-delete", "chat-move"):
                with closing(db()) as con:
                    if parts[0] == "chat-folder":
                        out = {"folder": workspace.save_chat_folder(con, body, now())}
                    elif parts[0] == "chat-folder-delete":
                        workspace.delete_chat_folder(con, str(body.get("id") or ""))
                        out = {}
                    else:
                        fychat.safe_session_path(str(body.get("path") or ""))  # only real chat files
                        workspace.move_chat(con, str(body.get("path")), str(body.get("folder") or ""))
                        out = {}
                    con.commit()
                    return self._send(200, dict(out, ok=True, folders=workspace.chat_folders(con)))
            if len(parts) != 2:
                return self._send(404, {"error": "unknown endpoint"})
            action, chat = parts[0], fychat.get(parts[1])
            if action == "send":
                msg = str(body.get("message") or "").strip()
                if not msg:
                    return self._send(400, {"error": "Empty message."})
                typed, sent_ctx = msg, None
                with closing(db()) as con:
                    msg = workspace.expand_skill(con, msg)
                    if chat.kind == "feynman":
                        msg = workspace.ars_route(msg)
                    # extension commands (e.g. /ars-pi-doctor) run inside Feynman without the model and must arrive as typed;
                    # they add no user message, so the context still rides on the next one
                    ext = re.match(r"^/([\w:.-]+)\s*$", msg)
                    ext = bool(ext) and any(c["name"] == ext.group(1) and c["source"] == "extension"
                                            for c in (fychat.CACHE["commands"] or []))
                    if body.get("first") and not ext:  # project, instructions, always-on skills and profile ride on the first message
                        p = profile_dict(con)
                        ctx = workspace.build_context(con, body.get("project_id"), p if body.get("profile") else None,
                                                      p.get("chat_instructions", ""))
                        if ctx:
                            # a Feynman /workflow must stay at the start of the message to be recognised
                            msg = msg + "\n\n" + ctx if msg.startswith("/") else ctx + "\n\n" + msg
                        sent_ctx = {"chars": len(ctx), "project": bool(body.get("project_id")), "profile": bool(body.get("profile")),
                                    "instructions": bool(p.get("chat_instructions", "").strip())} if ctx else None
                found = None
                if chat.mode == "grounded" and cfg.get("ollama_ground", True) and not ext:
                    # a local model without tools: the desk searches first and attaches what it found
                    with closing(db()) as con:
                        found = grounding.gather(con, cfg, typed)
                    extra = grounding.block(found)
                    if extra:
                        msg = msg + "\n\n" + extra
                result = fychat.send(chat, msg, body.get("images"), body.get("behavior", "steer")) or {}
                if found is not None:
                    result["grounding"] = grounding.summary(found)
                if sent_ctx:
                    result["context"] = sent_ctx  # shown in the Activity panel: what rode along with the message
                if body.get("first"):  # name the chat after what was typed, not the expanded skill or context
                    try:
                        chat.request({"type": "set_session_name", "name": " ".join(typed.split())[:80]})
                    except Exception:
                        pass
                return self._send(200, result)
            if action == "rewind":  # edit or resend one of your messages: the chat branches just before it
                try:
                    return self._send(200, fychat.rewind(chat, int(body.get("n") or 0)))
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)})
            if action == "abort":
                chat.request({"type": "clear_queue"})
                chat.request({"type": "abort"}, timeout=120)
                return self._send(200, {"ok": True})
            if action == "ui":
                reply = {"type": "extension_ui_response", "id": body.get("id")}
                reply.update({k: body[k] for k in ("value", "confirmed", "cancelled") if k in body})
                chat.send(reply)
                return self._send(200, {"ok": True})
            if action == "set":
                return self._send(200, fychat.set_options(chat, body.get("model"), body.get("thinking"), cfg, feynman_env()))
            if action == "rename":
                chat.request({"type": "set_session_name", "name": str(body.get("name") or "")[:120]})
                return self._send(200, {"ok": True})
            if action == "close":
                chat.close()
                fychat.CHATS.pop(chat.id, None)
                return self._send(200, {"ok": True})
        except (KeyError, ValueError, RuntimeError, OSError) as e:
            return self._send(400, {"error": str(e).strip("'\"")})
        return self._send(404, {"error": "unknown endpoint"})


def talks_weekly(why="scheduled"):
    """The weekly Talks check: run by the scheduled refresh (and at start-up) when the last one is a week old."""
    cfg = load_config()
    with closing(db()) as con:
        if not talks.due(con, cfg):
            return None
        r = talks.check(con, cfg, why, log)
    if r.get("new"):
        notify("Research Desk · Talks", "%d new talk%s and episode%s on your topics." % (r["new"], "" if r["new"] == 1 else "s", "" if r["new"] == 1 else "s"))
    return r


def server_up(port):
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def open_app(dry_run=False):
    """Open the desk in its own window, starting the server first if the background service is not running."""
    cfg = load_config()
    if not server_up(cfg["port"]) and not dry_run:
        kw = {"creationflags": platforms.NO_WINDOW | 0x00000008} if platforms.IS_WIN else {"start_new_session": True}
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=open(os.path.join(DATA_DIR, "server.err"), "a"), **kw)
        for _ in range(40):
            if server_up(cfg["port"]):
                break
            time.sleep(0.25)
    cmd = platforms.open_window("http://127.0.0.1:%d" % cfg["port"], os.path.join(DATA_DIR, "window-profile"), dry_run)
    if dry_run:
        print(json.dumps(cmd))


def user_name():
    """The name Home greets you by: the one you set there, else the first name from Me (My research)."""
    cfg = load_config()
    if cfg.get("user_name") is not None:
        return cfg["user_name"]
    return ((cfg.get("me") or {}).get("name") or "").split(" ")[0]


MODELS_CACHE = {"at": 0, "list": None}
MODEL_ROLES = ("ai_model", "model_fast", "model_teacher")
MODEL_ID = re.compile(r"^[a-z0-9][\w.-]*/[\w.:@-]+$", re.I)


def feynman_models(fresh=False):
    """The models Feynman can use now (`feynman model list`: the providers it is signed in to, and Ollama's), grouped
    by provider. Cached for ten minutes."""
    if MODELS_CACHE["list"] is not None and not fresh and time.time() - MODELS_CACHE["at"] < 600:
        return MODELS_CACHE["list"]
    out, err = [], ""
    cfg = load_config()
    if not feynman_bin(cfg):
        err = "Feynman is not installed."
    else:
        try:
            p = subprocess.run(platforms.feynman_argv(cfg) + ["model", "list"], capture_output=True, text=True, timeout=60,
                               stdin=subprocess.DEVNULL, env=feynman_env(), encoding="utf-8", errors="replace",
                               creationflags=platforms.NO_WINDOW)
            text = re.sub(r"\x1b\[[0-9;]*m", "", p.stdout or "")
            seen = set()
            for line in text.splitlines():
                m = re.match(r"\s+([a-z0-9][\w.-]*/[\w.:@-]+)(\s+\((.*)\))?\s*$", line, re.I)
                if m and m.group(1) not in seen:
                    seen.add(m.group(1))
                    out.append({"id": m.group(1), "provider": m.group(1).split("/")[0], "note": m.group(3) or ""})
            if not out:
                err = clean_output(p.stderr)[-300:] or "Feynman listed no models: run `feynman setup` in a terminal."
        except (OSError, subprocess.SubprocessError) as e:
            err = str(e)
    MODELS_CACHE.update(at=time.time(), list={"models": out, "error": err})
    return MODELS_CACHE["list"]


def router_settings():
    cfg = load_config()
    return dict(agentrouter.settings(cfg), local_models=aimodels.local_models(), desk_model=agentrouter.desk_model(cfg))


def watch_pdf_folders():
    """Every 15 minutes (and a minute after start-up), the folders you imported are checked for new PDFs, which are
    imported like the rest: identified with checks, supplementary files attached, the unclear ones listed for you."""
    time.sleep(60)
    while True:
        try:
            cfg = load_config()
            if cfg.get("watch_pdf_folders", True):
                got = pdfimport.check_folders(db, load_config, import_ai, now, cfg.get("pdf_watch_off") or [])
                n = sum(len(v) for v in got.values())
                if n:
                    log("folder watch: %d new paper(s) from %s" % (n, ", ".join(got)))
                    notify("Research Desk", "%d new paper%s from your folder%s added to your library." % (
                        n, "" if n == 1 else "s", "" if len(got) == 1 else "s"))
        except Exception as e:  # noqa: BLE001  (a folder on a disk that is not mounted, a database busy: next time)
            pdfimport.WATCH["error"] = str(e)[:200]
            log("folder watch: %s" % e)
        time.sleep(pdfimport.WATCH["every"])


def import_ai(prompt):
    """The AI step of a folder import: text from your own PDFs is private, so it goes to the models the private-data
    rule allows (local ones unless you allowed online models for private data). Returns (JSON or None, model)."""
    ailog.set_purpose("identifying a PDF")
    cfg = load_config()
    for m in agentrouter.chain(cfg, "private")[:3]:
        try:
            return agentrouter.parse_json(Claude(cfg).ask(prompt, model=m, max_tokens=400)), m
        except Exception:  # noqa: BLE001  (this model cannot answer now: the next, else no AI)
            continue
    return None, ""


def serve():
    cfg = load_config()
    for attempt in range(20):  # a refresh running in its own process may hold the database for a moment
        try:
            init_db()
            con = db()
            con.execute("UPDATE jobs SET status='failed', error='Interrupted: the server restarted.' WHERE status IN ('queued','running')")
            checks.mark_interrupted(con)
            con.commit()
            con.close()
            break
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) or attempt == 19:
                raise
            log("database busy at start-up, waiting")
            time.sleep(5)
    if os.environ.get("RESEARCH_DESK_TRIAL"):  # an update trying this version out: the pages and the database, no background work
        return ThreadingHTTPServer(("127.0.0.1", cfg["port"]), Handler).serve_forever()
    # your folder (Settings -> Your files): the first time, Write projects, research folders and saved PDFs move into it;
    # then readable copies and the daily backup. In its own thread, so the pages answer even while macOS asks about Documents
    collab.start(db, DATA_DIR, load_config, lambda: Handler._who(load_config())["name"], log, notify)
    threading.Thread(target=storage.worker, args=(db, DB_PATH, DATA_DIR, FEYNMAN_DIR, log), daemon=True).start()
    fychat.configure(DATA_DIR)
    fychat.start_reaper()
    library.watch(db)  # a paper added to the library gets its references within seconds, however it was added
    threading.Thread(target=watch_pdf_folders, daemon=True).start()  # new PDFs in the folders you imported
    threading.Thread(target=talks_weekly, args=("catch-up",), daemon=True).start()  # a week passed while the computer was off
    addons.CTX["desk_port"] = cfg["port"]
    if not cfg.get("web"):
        threading.Thread(target=addons.supervise, daemon=True).start()  # add-ons: keep them running, run their jobs
        threading.Thread(target=updater.daily, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", cfg["port"]), Handler)
    threading.Thread(target=updater.came_up, daemon=True).start()
    updater.CTX["server"] = srv
    log("serving on 127.0.0.1:%d" % cfg["port"])
    srv.serve_forever()
    time.sleep(300)  # stopped by before_restart: the updater's thread ends this process when the next one is up


def cli_update(check=False):
    base = "http://127.0.0.1:%d" % load_config()["port"]

    def call(path, post=False):
        r = urllib.request.Request(base + path, b"{}" if post else None, {"X-Desk": "1", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as f:
                return json.loads(f.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            sys.exit(json.loads(e.read().decode("utf-8")).get("error") or str(e))
        except OSError:
            return None
    s = call("/api/update/look", True)
    if s is None:
        sys.exit("The desk is not running. Open Research Desk first.")
    if not s["latest"]:
        return print("Research Desk %s is the latest version." % s["version"])
    want = s["latest"]["version"]
    print("Research Desk %s is available (you have %s)." % (want, s["version"]))
    if check:
        return
    call("/api/update/install", True)
    shown, end = "", time.time() + 1200
    while time.time() < end:
        time.sleep(1)
        s = call("/api/update")
        if s and s["version"] == want:
            return print("Updated to %s." % want)
        if s and s["error"]:
            sys.exit(s["error"])
        if s and s["phase"].split(" ")[0] != shown:
            shown = s["phase"].split(" ")[0]
            print("  " + s["phase"])
    sys.exit("The update is taking too long. See desk.log.")


def before_restart():
    addons.stop_all()
    srv = updater.CTX.get("server")
    if srv:
        srv.shutdown()
        srv.server_close()


updater.setup(APP_DIR, DATA_DIR, DB_PATH, app_version(), log, notify, load_config, busy_now, before_restart)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if cmd == "init":
        init_db()
        print("Database ready at", DB_PATH)
    elif cmd == "refresh":
        init_db()
        print(json.dumps(refresh(sys.argv[2] if len(sys.argv) > 2 else "scheduled"), indent=2))
        try:
            talks_weekly()
        except Exception as e:  # the paper refresh above has finished; a talks problem must not hide it
            log("talks: weekly check failed: %s" % e)
    elif cmd == "talks":
        init_db()
        with closing(db()) as con:
            print(json.dumps(talks.check(con, load_config(), "manual", log)))
    elif cmd == "talks-rescore":
        init_db()
        with closing(db()) as con:
            print(json.dumps(talks.rescore(con, load_config())))
    elif cmd == "serve":
        updater.boot()
        serve()
    elif cmd == "update":  # the same as Settings -> Updates -> Update now, from a terminal; "update --check" only looks
        cli_update("--check" in sys.argv)
    elif cmd == "open":  # what the Start-menu / applications-menu launcher runs
        open_app("--print" in sys.argv)
    elif cmd == "doctor":
        print(json.dumps(platforms.describe(load_config()), indent=2))
    else:
        print(__doc__)
