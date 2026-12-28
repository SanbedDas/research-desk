"""Smoke test for an installed Research Desk (macOS, Linux or Windows). Standard library only.

Run after the installer:  python tests/smoke_test.py
It talks to the server on 127.0.0.1:<port> and to desk.py in the install folder. Checks that need the internet
(arXiv, OpenAlex) only warn, so a flaky network does not fail the run. Feynman is not expected to be installed.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HOME_DIR = os.path.expanduser(os.environ.get("RESEARCH_DESK_HOME", "~/.research-desk"))
APP = os.path.join(HOME_DIR, "app")
PY = os.path.join(HOME_DIR, "venv", "Scripts" if os.name == "nt" else "bin", "python.exe" if os.name == "nt" else "python")
PORT = json.load(open(os.path.join(HOME_DIR, "config.json"), encoding="utf-8")).get("port", 8780)
BASE = "http://127.0.0.1:%d" % PORT
FAILED, WARNED = [], []
try:  # Windows consoles default to cp1252; results can contain any character
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass


def call(path, body=None, raw=False, timeout=120):
    req = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-Desk": "1"})
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        data, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        data, code = e.read(), e.code
    except (TimeoutError, urllib.error.URLError, ConnectionError) as e:  # slow network checks warn, not crash
        data, code = json.dumps({"error": "request failed: %s" % e}).encode(), 599
    return (code, data.decode("utf-8", "replace")) if raw else (code, json.loads(data or b"{}"))


def check(name, ok, detail="", soft=False):
    mark = "ok  " if ok else ("WARN" if soft else "FAIL")
    print("%s %s %s" % (mark, name, detail))
    if not ok:
        (WARNED if soft else FAILED).append(name)


def tiny_pdf(text):
    """A minimal valid one-page PDF containing `text`, built by hand (no libraries)."""
    stream = b"BT /F1 18 Tf 72 720 Td (" + text.encode() + b") Tj ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


# ---------------------------------------------------------------- the installers copy every module
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_mods = sorted(f for f in os.listdir(REPO) if f.endswith(".py"))
for _inst in ("install.sh", "install.ps1"):
    _text = open(os.path.join(REPO, _inst), encoding="utf-8").read()
    _all = '"$SRC"/*.py' in _text or "-Filter '*.py'" in _text  # the installers copy every top-level module
    _missing = [] if _all else [m for m in _mods if m not in _text]
    check("%s copies every module" % _inst, not _missing, "missing: " + ", ".join(_missing))

# ---------------------------------------------------------------- server and pages
for _ in range(60):  # the service may still be starting; call() reports a refused connection as 599, not an exception
    try:
        if call("/api/state")[0] == 200:
            break
    except Exception:
        pass
    time.sleep(1)
code, st = call("/api/state")
check("server answers /api/state", code == 200)
for page, marker in (("/", "Research Desk"), ("/library", "Library"), ("/feynman", "Chat"),
                     ("/theme.css", "--bg0"), ("/common.js", "function md"),
                     ("/help", "Guide"), ("/guide.js", "const GUIDE"), ("/talks", "Talks")):
    c, html = call(page, raw=True)
    check("page %s" % page, c == 200 and marker in html)
if (st.get("profile") or {}).get("current", "").strip() or len(st.get("papers") or []) > 0:
    # the test writes a profile, an example, notes and projects: never run it against someone's real desk
    print("STOP: %s is not a fresh install (it has a profile or papers). Run the smoke test against a throwaway\n"
          "install: set RESEARCH_DESK_HOME to an empty folder, install there and start that server." % HOME_DIR)
    sys.exit(2)
check("fresh install has an empty profile", True)
# the checks below that need Feynman to be absent (as on CI) are skipped where it is installed, so a local run never
# opens chats or installs anything into a real Feynman
NO_FEYNMAN = st.get("feynman") is False
if NO_FEYNMAN:
    check("Feynman absent is reported, not fatal", True)
else:
    print("  skip  Feynman is installed here: the Feynman-absent checks are skipped")

# ---------------------------------------------------------------- what a new user sees: nothing from anyone's field
c, r = call("/api/talks/topics")
check("new install: Talks starts with the general topic only", c == 200 and list(r.get("topics", {})) == ["giving talks"] and not r.get("custom"), str(r)[:150])
c, r = call("/api/talks/items?view=discover")
check("new install: only general starter talks", c == 200 and all(i.get("topics") in ("", "giving talks") for i in r.get("items", []) if i.get("pick")),
      str([i.get("topics") for i in r.get("items", [])][:8]))
c, r = call("/api/fields")
fl = r.get("fields", [])
check("field starter packs offered", c == 200 and len(fl) >= 10 and all(f["arxiv"] or f["biorxiv"] for f in fl) and all(f["sources"] for f in fl), str(len(fl)))

# ---------------------------------------------------------------- first-run set-up and the example
c, r = call("/api/setup", {"first": True, "field": "math", "profile": {"field": "test field", "current": "a question", "methods": "m", "paper": ""},
                           "config": {"arxiv_categories": ["math.PR"], "search_terms": ["random walk"],
                                      "use_biorxiv": False, "lists": {"questions": "Q", "methods": "Methods"}}})
check("set-up saves profile and feed", c == 200 and r.get("ok"))
c2, r2 = call("/api/talks/topics")
c3, r3 = call("/api/talks/sources")
check("first set-up: Talks follows the search terms and the chosen field", r2.get("custom") and "random walk" in r2.get("topics", {}) and "mathematics" in r2.get("topics", {})
      and any(s["name"] == "Institute for Advanced Study" for s in r3.get("sources", [])), str(list(r2.get("topics", {})))[:200])
c, r = call("/api/setup", {"profile": {"field": "test field", "current": "a question", "methods": "m", "paper": ""},
                           "config": {"arxiv_categories": ["cond-mat.soft"], "search_terms": ["active matter"],
                                      "use_biorxiv": False, "lists": {"questions": "Q", "methods": "Methods"}}})
check("set-up saves profile and feed", c == 200 and r.get("ok"))
c, r = call("/api/setup/example", {"name": "cell-mechanics"})
_, st = call("/api/state")
check("example profile loads 10 papers", c == 200 and len(st["papers"]) >= 10, "%d papers" % len(st["papers"]))
doi = "doi:10.1126/science.1116995"
call("/api/paper/" + urllib.parse.quote(doi, safe=""), {"vote": 1})
_, st = call("/api/state")
check("vote on a DOI paper saves (slash in id)", any(p["id"] == doi and p["vote"] == 1 for p in st["papers"]))
c, lib = call("/api/library")
check("library lists core papers", c == 200 and len(lib["papers"]) >= 10, "%d" % len(lib.get("papers", [])))
c, g = call("/api/library/graph")
check("library graph builds", c == 200 and len(g.get("nodes", [])) >= 10)
check("papers carry their DOI", any(p["id"] == doi and p.get("doi") == doi[4:] for p in lib["papers"]))
c, bib = call("/api/library/bibtex", raw=True)
check("BibTeX includes DOIs", c == 200 and "doi = {%s}" % doi[4:] in bib, bib[:120] if c != 200 else "")

# ---------------------------------------------------------------- notes
c, r = call("/api/notes/save", {"title": "Smoke idea", "body": "Try $E=mc^2$", "tags": "test"})
nid = (r.get("note") or {}).get("id")
check("note created", c == 200 and bool(nid), str(r)[:200])
c, r = call("/api/notes/save", {"id": nid, "body": "Edited", "pinned": True})
_, ns = call("/api/notes")
check("note edited and pinned", any(n["id"] == nid and n["body"] == "Edited" and n["pinned"] == 1 for n in ns["notes"]))
c, r = call("/api/notes/folder", {"name": "Smoke folder"})
fid = (r.get("folder") or {}).get("id")
check("note folder created", c == 200 and bool(fid), str(r)[:200])
c, r = call("/api/notes/folder", {"name": "smoke FOLDER"})
check("duplicate folder name refused", c == 400, str(r)[:200])
c, r = call("/api/notes/save", {"id": nid, "folder": fid})
check("note moved into the folder", c == 200 and r["note"]["folder"] == fid, str(r)[:200])
c, r = call("/api/search?q=edited")
check("search finds the note", c == 200 and any(i["url"].endswith(nid) for g in r["groups"] for i in g["items"]), str(r)[:200])
c, r = call("/api/search?q=" + urllib.parse.quote("cell mechanics"))
check("search finds papers", c == 200 and any(g["group"] == "Papers" for g in r["groups"]), str(r)[:200])
call("/api/notes/folder-delete/" + fid, {})
_, ns = call("/api/notes")
check("deleting a folder keeps its notes", not any(f["id"] == fid for f in ns["folders"]) and any(n["id"] == nid and n["folder"] == "" for n in ns["notes"]))
# images and exports (0.15)
PNG = base64.b64encode(bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc0000003010100c9fe92ef0000000049454e44ae426082")).decode()
c, r = call("/api/notes/image", {"note": nid, "data": PNG, "mime": "image/png"})
img = r.get("url", "")
check("image kept with the note", c == 200 and img.startswith("/note-files/" + nid + "/"), str(r)[:200])
c, raw = call(img, raw=True) if img else (0, "")
check("note image served", c == 200, str(c))
c, r = call("/api/notes/image", {"note": nid, "data": base64.b64encode(b"not an image").decode()})
check("non-images refused", c == 400, str(r)[:120])
call("/api/notes/save", {"id": nid, "title": "Export test", "body": "## Heading\n\nInline $E=mc^2$ and **bold**.\n\n$$\n\\int_0^1 x\\,dx = 1/2\n$$\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n![pic](%s)\n" % img})
for fmt, want in (("md", "zip"), ("docx", "docx")):
    c, r = call("/api/notes/export", {"id": nid, "format": fmt})
    c2, data = call(r.get("url", "/none"), raw=True) if r.get("url") else (0, "")
    check("note exports as %s" % fmt, c == 200 and r.get("ext") == want and c2 == 200 and str(data)[:2] == "PK", str(r)[:200])
call("/api/notes/delete/" + nid, {})
_, ns = call("/api/notes")
check("note deleted", not any(n["id"] == nid for n in ns["notes"]))
c, _ = call(img, raw=True) if img else (404, "")
check("a deleted note's images go with it", c == 404, str(c))

# ---------------------------------------------------------------- chat workspace: projects, files, PDFs, skills
c, r = call("/api/fy/project", {"name": "Smoke project", "instructions": "Be brief."})
pid = r.get("id")
check("project created", c == 200 and bool(pid))
c, r = call("/api/fy/project-file", {"project_id": pid, "source": "upload", "name": "notes.md", "text": "# Notes\nhello"})
check("text knowledge file added", c == 200, str(r))
c, r = call("/api/fy/project-file", {"project_id": pid, "source": "upload", "name": "paper.pdf",
                                     "data": base64.b64encode(tiny_pdf("Hello Research Desk")).decode()})
_, pr = call("/api/fy/project/" + pid)
pdf = [f for f in pr.get("files", []) if f["name"] == "paper.pdf"]
check("PDF text extracted (pypdf)", c == 200 and pdf and pdf[0]["chars"] > 5, str(r) if c != 200 else "%d chars" % pdf[0]["chars"])
c, r = call("/api/fy/skill", {"name": "smoke", "description": "test", "body": "Say {{input}}"})
_, sk = call("/api/fy/skills")
check("skill saved", c == 200 and any(k["name"] == "smoke" for k in sk["skills"]))
if NO_FEYNMAN:
    c, r = call("/api/fy/open", {"assistant": "feynman"})
    check("chat without Feynman fails with a clear message", c == 400 and "Feynman" in r.get("error", ""), r.get("error", ""))

# ---------------------------------------------------------------- My research (0.19)
c, r = call("/api/me")
check("My research starts unset", c == 200 and r.get("setup") is False, str(r)[:150])
c, r = call("/api/me/save", {"name": "Test Researcher", "author_ids": ["A5000000001", "not an id!"]})
check("My research saves a name and records", c == 200 and r["settings"]["author_ids"] == ["A5000000001"], str(r)[:200])
c, r = call("/api/me/work", {"id": "W123", "action": "exclude"})
check("a work can be hidden", c == 200 and r["settings"]["exclude"] == ["W123"], str(r)[:200])
c, r = call("/api/me/add", {"ref": "not a paper"})
check("adding a paper needs a DOI or arXiv id", c == 400, str(r)[:120])
call("/api/me/reset", {})

# ---------------------------------------------------------------- chat folders (0.16)
c, r = call("/api/fy/chat-folder", {"name": "Smoke chats"})
cfid = (r.get("folder") or {}).get("id")
check("chat folder created", c == 200 and bool(cfid), str(r)[:200])
c, r = call("/api/fy/chat-folder", {"name": "smoke CHATS"})
check("duplicate chat folder refused", c == 400, str(r)[:120])
c, r = call("/api/fy/chat-folder", {"id": cfid, "name": "Smoke chats 2"})
check("chat folder renamed", c == 200 and any(f["name"] == "Smoke chats 2" for f in r.get("folders", [])), str(r)[:200])
c, r = call("/api/fy/chat-move", {"path": "/etc/passwd", "folder": cfid})
check("only chat files can be filed", c == 400, str(r)[:120])
c, r = call("/api/fy/sessions")
check("chat list carries its folders", c == 200 and any(f["id"] == cfid for f in r.get("folders", [])), str(r)[:200])
c, r = call("/api/fy/chat-folder-delete", {"id": cfid})
check("chat folder deleted", c == 200 and not any(f["id"] == cfid for f in r.get("folders", [])), str(r)[:200])

# ---------------------------------------------------------------- research projects
c, r = call("/api/research/project", {"title": "Smoke project", "question": "Does the smoke test pass?"})
rpid = r.get("id")
check("research project created", c == 200 and bool(rpid), str(r)[:200])
c, r = call("/api/research/item", {"project": rpid, "kind": "hypothesis", "title": "It passes"})
hyp = r.get("id")
c, r = call("/api/research/item", {"project": rpid, "kind": "result", "title": "All checks green", "body": "$x=1$"})
res = r.get("id")
check("research items added", c == 200 and bool(hyp) and bool(res), str(r)[:200])
c, r = call("/api/research/link", {"src": res, "dst": hyp, "rel": "supports"})
check("research link added", c == 200, str(r)[:200])
c, r = call("/api/research/link", {"src": res, "dst": hyp, "rel": "explodes"})
check("unknown link kind refused", c == 400, str(r)[:120])
c, r = call("/api/research/item", {"id": hyp, "status": "supported"})
c, r = call("/api/research/log", {"project": rpid, "text": "Tried it on Tuesday", "at": "2026-01-06"})
check("timeline entry with a past date", c == 200, str(r)[:200])
c, r = call("/api/research/upload", {"project": rpid, "name": "params.json", "data": base64.b64encode(b'{"dt": 0.01}').decode()})
check("file copied into the project folder", c == 200 and r.get("path") == "params.json", str(r)[:200])
c, raw = call("/api/research/file/%s?path=params.json" % rpid, raw=True)
check("project file served", c == 200 and '"dt"' in raw, str(c))
c, raw = call("/api/research/file/%s?path=../config.json" % rpid, raw=True)
check("files outside the project folder refused", c == 400, str(c))
c, r = call("/api/research/project/" + rpid)
check("project holds items, links and timeline", c == 200 and len(r["items"]) == 3 and len(r["links"]) == 1
      and any("marked supported" in e["text"] for e in r["events"]) and any(e["at"].startswith("2026-01-06") for e in r["events"]), str(r)[:300])
c, r = call("/api/search?q=smoke+project")
check("search finds the research project", c == 200 and any(g["group"] == "Research" for g in r["groups"]), str(r)[:200])
c, md = call("/api/research/export/" + rpid, raw=True)
check("project exports as Markdown", c == 200 and "**supports**" in md and "Tried it on Tuesday" in md, md[:200])
c, logo = call("/logo.png", raw=True)
check("the logo is served (the installer copies it)", c == 200 and logo.startswith("\ufffdPNG"), str(c))
c, r = call("/api/talks/topics")
check("Talks: topics listed, with topics made from the profile", c == 200 and "topics" in r and "from_profile" in r, str(r)[:150])
c, r = call("/api/talks/topics", {"topics": {"x": []}})
check("Talks: an empty topic list is refused", c == 400, str(r)[:150])
c, r = call("/api/talks/topics", {"topics": {"Smoke topic": ["smoke test keyword"]}})
c2, r2 = call("/api/talks/topics")
check("Talks: your own topics saved", c == 200 and r2.get("custom") and "Smoke topic" in r2.get("topics", {}), str(r2)[:150])
c, r = call("/api/talks/topics", {"reset": True})
c2, r2 = call("/api/talks/topics")
check("Talks: back to the starter topics", c == 200 and not r2.get("custom"), str(r2)[:150])
c, r = call("/api/radar")
check("Radar: watch list, briefings and settings", c == 200 and r.get("briefing") == "off" and isinstance(r.get("watching"), list), str(r)[:200])
c, r = call("/api/radar/watch", {"kind": "topic", "id": "T10379", "name": "Cellular Mechanics and Interactions"})
c2, r2 = call("/api/radar")
check("Radar: a topic can be watched", c == 200 and any(w["oa_id"] == "T10379" for w in r2.get("watching", [])), str(r2)[:200])
call("/api/radar/unwatch", {"id": next((w["id"] for w in r2.get("watching", []) if w["oa_id"] == "T10379"), "")})
c, r = call("/api/radar/briefing", {"period": "weekly"})
check("Radar: a briefing needs papers from the period", c == 200, str(r)[:200])
c, page = call("/research", raw=True)
check("page /research", c == 200 and "Research" in page)
c, r = call("/api/research/extract", {"project": rpid, "ref": "not a paper"})
check("suggestions need a DOI or arXiv id", c == 400 and "DOI" in r.get("error", ""), str(r)[:150])
c, r = call("/api/research/extract", {"project": rpid, "item": hyp})
check("an item without a DOI cannot be read", c == 400, str(r)[:150])
c, r = call("/api/research/observations/" + rpid)
obs = r.get("observations", [])
check("weak points: the project's own links checked (no AI)", c == 200 and isinstance(obs, list), str(r)[:200])
c, r = call("/api/research/suggestion/accept", {"id": "sg-nothing"})
check("an unknown suggestion is refused", c == 400, str(r)[:150])
c, r = call("/api/research/project-delete", {"id": rpid})
c2, r2 = call("/api/research")
check("research project deleted", c == 200 and not any(p["id"] == rpid for p in r2["projects"]), str(r2)[:200])

# ---------------------------------------------------------------- equation library
c, r = call("/api/equations/save", {"latex": "$$E = mc^2$$", "title": "Smoke", "tags": "test"})
c2, r2 = call("/api/equations/save", {"latex": "E=mc^2"})
check("equation saved, duplicate recognised", c == 200 and r2.get("existed") and r2.get("id") == r.get("id"))
c, r = call("/api/equations/image", {"files": [{"name": "eq.svg", "data": base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"/>').decode()}], "name": "eq"})
c2, raw = call(r.get("url", "/x"), raw=True)
check("equation image handed back for saving", c == 200 and r.get("ext") == "svg" and c2 == 200 and raw.startswith("<svg"), str(r)[:200])
c, r = call("/api/equations/image", {"files": [{"name": "a.svg", "data": base64.b64encode(b"<svg/>").decode()},
                                              {"name": "b.png", "data": base64.b64encode(b"\x89PNG").decode()}], "name": "eqs"})
check("several equation images become a zip", c == 200 and r.get("ext") == "zip", str(r)[:200])
c, r = call("/api/equations/image", {"files": [{"name": "x.exe", "data": "AA=="}]})
check("only PNG and SVG equation images", c == 400, str(r)[:200])
c, tex = call("/api/equations/export", raw=True)
check("equations export as LaTeX", c == 200 and "\\begin{equation*}" in tex and "E = mc^2" in tex)
c, page = call("/equations", raw=True)
check("page /equations", c == 200 and "Equations" in page)
c, page = call("/reader", raw=True)
check("page /reader (the PDF reader)", c == 200 and "textLayer" in page)
c, r = call("/api/reader/state?id=nope:1&fetch=0")
check("reader: an unknown paper is refused", c == 404, str(r)[:200])
c, r = call("/api/reader/note", {"paper": "nope:1", "page": 1, "rects": [[0.1, 0.1, 0.5, 0.02]], "quote": "x"})
check("reader: a highlight needs a real paper", c == 400, str(r)[:200])
c, r = call("/api/reader/local")
check("reader: PDFs on this computer listed", c == 200 and "files" in r and "folders" in r, str(r)[:200])
c, r = call("/api/reader/open", {"path": os.path.join(APP, "desk.py")})
check("reader: only PDFs can be opened from the computer", c == 400, str(r)[:200])
c, r = call("/api/reader/send", {"id": "hl-nope", "to": "note"})
check("reader: sending needs a real highlight", c == 400, str(r)[:200])
c, page = call("/inbox", raw=True)
check("page /inbox", c == 200 and "Reading queue" in page)
c, ib = call("/api/inbox")
check("inbox: papers, talks, waiting suggestions and the queue", c == 200 and all(k in ib for k in ("papers", "talks", "waiting", "queue", "counts")), str(ib)[:200])
c, r = call("/api/inbox", {"kind": "queue", "id": "nope:1", "action": "add"})
check("inbox: only real papers can be queued", c == 400, str(r)[:200])
c, page = call("/journal", raw=True)
check("page /journal", c == 200 and "Export as Markdown" in page)
c, r = call("/api/journal/save", {"body": "Smoke test entry: tried the reader.", "kind": "result"})
eid = (r.get("entry") or {}).get("id", "")
c2, jr = call("/api/journal")
check("journal: an entry is kept and listed with the day's activity", c == 200 and any(e["id"] == eid for e in jr.get("entries", [])) and "activity" in jr, str(r)[:200])
c, r = call("/api/journal/save", {"body": "   "})
check("journal: an empty entry is refused", c == 400, str(r)[:200])
c, r = call("/api/journal/delete", {"id": eid})
c2, jr = call("/api/journal")
check("journal: an entry can be deleted", not any(e["id"] == eid for e in jr.get("entries", [])), str(r)[:200])
# the Agent page and the Studio are gone (0.50, 0.56): their addresses go Home; the private-data setting stays
c, page = call("/studio", raw=True)
check("page /studio goes Home", c == 200 and "New run" not in page)
c, ag = call("/api/agent")
check("private files: online models may not read your PDFs unless you allow it", c == 200 and ag.get("settings", {}).get("private_external") is False, str(ag)[:200])
c, r = call("/api/agent/settings", {"private_external": True})
check("private files: the setting is saved", c == 200 and r.get("settings", {}).get("private_external") is True, str(r)[:200])
call("/api/agent/settings", {"private_external": False})
c, r = call("/api/agent/start", {"workflow": "evidence_extraction", "params": {}})
check("agent: runs can no longer start", c == 404, str(r)[:200])
c, page = call("/citations", raw=True)
check("page /citations", c == 200 and "How it is cited" in page)
c, r = call("/api/citations?id=nope:1")
check("citations: an unknown paper is refused", c == 404, str(r)[:200])
c, page = call("/graph", raw=True)
check("page /graph", c == 200 and "Knowledge graph" in page)
c, kg = call("/api/graph")
check("graph: the desk's things and links, with insights", c == 200 and kg.get("nodes") and "edges" in kg and
      all(k in (kg.get("insights") or {}) for k in ("hubs", "loose", "open", "bridges")), str(kg)[:200])
c, page = call("/settings", raw=True)
check("page /settings (Appearance)", c == 200 and "Accent colour" in page)
c, js = call("/appearance.js", raw=True)
check("appearance.js served (theme and accent before the page paints)", c == 200 and "RDAppearance" in js)
c, r = call("/api/appearance", {"theme": "dark", "light": "#8A3A4A", "dark": "#D49AA6", "strength": "prominent", "rail": "closed"})
c2, ap = call("/api/appearance")
check("appearance kept on the desk", c == 200 and ap.get("saved") and ap["appearance"].get("light") == "#8A3A4A" and ap["appearance"].get("rail") == "closed", str(ap))
c, r = call("/api/appearance", {"theme": "nonsense", "light": "red", "dark": "#91B7A0"})
c2, ap = call("/api/appearance")
check("appearance: bad values refused", ap["appearance"].get("theme") == "system" and "light" not in ap["appearance"], str(ap))
c, up = call("/api/update")
check("updates: status, and a desk run from a source folder does not replace itself", c == 200 and up.get("version") and up.get("phase") == ""
      and (bool(up.get("blocked")) or up.get("latest") is None), str(up)[:200])
c, r = call("/api/update/install", {})
check("updates: installing without having looked is refused", c == 400 and r.get("error"), str(r)[:200])
c, r = call("/api/update/auto", {"on": False})
check("updates: the daily look can be turned off", c == 200 and r.get("auto") is False, str(r)[:200])
call("/api/update/auto", {"on": True})
c, js = call("/motion.js", raw=True)
check("motion.js served", c == 200 and "startViewTransition" in js)
c, r = call("/api/appearance", {"theme": "system", "motion": "off", "backdrop": "contours"})
c2, ap = call("/api/appearance")
c3, r = call("/api/appearance", {"theme": "system", "motion": "x", "backdrop": "<b>"})
c4, ap2 = call("/api/appearance")
check("appearance: motion and Home background kept, bad ones refused", (ap["appearance"].get("motion"), ap["appearance"].get("backdrop")) == ("off", "contours")
      and (ap2["appearance"].get("motion"), ap2["appearance"].get("backdrop")) == ("on", "none"), str((ap, ap2)))
c, page = call("/notes", raw=True)
check("page /notes (Notes has its own page)", c == 200 and 'id="notes"' in page)
try:  # the old Notes tab link goes to the Notes page
    urllib.request.build_opener(type("NoRedirect", (urllib.request.HTTPRedirectHandler,), {"redirect_request": lambda *a: None})).open(BASE + "/?tab=notes&note=x")
    check("old /?tab=notes links open Notes", False, "no redirect")
except urllib.error.HTTPError as e:
    check("old /?tab=notes links open Notes", e.code == 302 and e.headers.get("Location") == "/notes?note=x", str(e.code))
c, page = call("/desk", raw=True)
check("page /desk is the Desk (Home is at /)", c == 200 and 'id="tabs"' in page)
c, hm = call("/api/home")
check("Home: projects, reading, manuscripts, discoveries and open questions",
      c == 200 and all(k in hm for k in ("projects", "reading", "manuscripts", "discoveries", "questions")), str(hm)[:200])
c, es = call("/api/eqlinks/status")
check("equations across papers: status", c == 200 and "arxiv" in es and "equations" in es, str(es)[:200])

# ---------------------------------------------------------------- LaTeX writing: install the engine, compile, SyncTeX
c, page = call("/write", raw=True)
check("page /write", c == 200 and "Write" in page)
c, tp = call("/api/tex/projects")
check("LaTeX projects list", c == 200 and len(tp.get("templates", [])) >= 3)
if not tp.get("engines", {}).get("tectonic"):
    c, r = call("/api/tex/install-engine", {}, timeout=600)
    check("Tectonic installed by the app (checksum verified)", c == 200 and r.get("engines", {}).get("tectonic"), str(r)[:300])
c, r = call("/api/tex/project", {"name": "Smoke paper", "template": "article"})
tid = r.get("id")
check("LaTeX project created from a template", c == 200 and bool(tid))
DOC = (r"\documentclass{article}\usepackage{amsmath}\begin{document}" "\n"
       r"Hello \emph{world}, see Eq.~\eqref{eq:a}." "\n"
       r"\begin{equation}E = mc^2\label{eq:a}\end{equation}" "\n" r"\end{document}" "\n")
call("/api/tex/save", {"p": tid, "path": "main.tex", "text": DOC})
t0 = time.time()
c, r = call("/api/tex/compile", {"p": tid}, timeout=900)
check("LaTeX compiles to PDF", c == 200 and r.get("ok"), "%.0fs %s" % (time.time() - t0, "" if r.get("ok") else json.dumps(r.get("errors"))[:600] + (r.get("output") or "")[-600:]))
c, pdf = call("/api/tex/pdf/" + str(tid), raw=True)
check("PDF served", c == 200 and pdf.startswith("%PDF"))
c, r = call("/api/tex/sync/forward?p=%s&file=main.tex&line=3" % tid)
check("SyncTeX: source line -> PDF position", c == 200 and r.get("page") == 1 and r.get("boxes"), str(r)[:200])
if r.get("boxes"):
    b = r["boxes"][0]
    c, r2 = call("/api/tex/sync/backward?p=%s&page=1&x=%.1f&y=%.1f" % (tid, b["x"] + 2, b["y"] + b["h"] / 2))
    check("SyncTeX: PDF position -> source line", c == 200 and r2.get("file") == "main.tex" and r2.get("line") in (2, 3, 4), str(r2))
call("/api/tex/save", {"p": tid, "path": "main.tex", "text": DOC.replace("Hello", "Hello \\undefinedmacro")})
c, r = call("/api/tex/compile", {"p": tid}, timeout=600)
errs = [e for e in r.get("errors", []) if e["level"] == "error"]
check("LaTeX errors reported with file and line", c == 200 and not r.get("ok") and errs and errs[0].get("line") == 2, json.dumps(errs)[:300])
c, z = call("/api/tex/zip/" + str(tid), raw=True)
check("project downloads as .zip", c == 200)
c, h = call("/api/tex/history?p=" + str(tid))
check("history keeps versions", c == 200 and len(h.get("versions", [])) >= 2)
call("/api/tex/delete", {"p": tid})

# ---------------------------------------------------------------- references without BibTeX (no network needed)
c, r = call("/api/tex/project", {"name": "Thesis smoke", "template": "thesis"})
c, r = call("/api/tex/compile", {"p": r.get("id")}, timeout=600)
check("a thesis with its chapters in a folder compiles", c == 200 and r.get("ok"), json.dumps(r.get("errors"))[:400])
c, r = call("/api/tex/project", {"name": "Refs smoke", "template": "blank"})
rp = r.get("id")
c, st = call("/api/tex/refs?p=" + rp)
check("references panel state", c == 200 and "setup" in st and "entries" in st, str(st)[:200])
ris = "TY  - JOUR\nAU  - Marchetti, M. C.\nTI  - Hydrodynamics of soft active matter\nJO  - Rev. Mod. Phys.\nPY  - 2013\nDO  - 10.1103/RevModPhys.85.1143\nER  - \n"
c, r = call("/api/tex/refs-add", {"p": rp, "text": ris, "name": "mendeley.ris"})
check("RIS export imported as BibTeX", c == 200 and len(r.get("added", [])) == 1, str(r)[:200])
c, r = call("/api/tex/refs-add", {"p": rp, "text": ris})
check("duplicate reference skipped", c == 200 and not r.get("added") and r.get("skipped"), str(r)[:200])
c, r = call("/api/tex/refs-add", {"p": rp, "entries": [{"type": "article", "fields": {"author": "Toner, John and Tu, Yuhai",
                                  "title": "Long-range order in a two-dimensional dynamical XY model", "year": "1995"}}]})
key = (r.get("added") or [""])[0]
check("reference typed into the form", c == 200 and key.startswith("toner1995"), str(r)[:200])
c, r = call("/api/tex/refs-setup", {"p": rp, "style": "unsrt"})
check("reference list added to the paper", c == 200 and r["refs"]["setup"]["ready"], str(r)[:200])
c, r = call("/api/tex/refs-update", {"p": rp, "key": key, "entry": {"type": "article", "key": key,
                                     "fields": {"author": "Toner, John and Tu, Yuhai", "title": "Long-range order", "year": "1995",
                                                "journal": "Physical Review Letters"}}})
check("reference edited", c == 200 and any(e["key"] == key and e["where"] == "Physical Review Letters" for e in r["refs"]["entries"]), str(r)[:200])
c, r = call("/api/tex/refs-delete", {"p": rp, "key": key})
check("reference removed", c == 200 and not any(e["key"] == key for e in r["refs"]["entries"]), str(r)[:200])
c, r = call("/api/tex/zotero/status")
check("Zotero status reported", c == 200 and "local" in r and "web" in r, str(r)[:200])
call("/api/tex/delete", {"p": rp})

# ---------------------------------------------------------------- pdfLaTeX / XeLaTeX / LuaLaTeX via TinyTeX, settings, saving
c, eng = call("/api/tex/engines")
if not any(d["id"] == "app-tinytex" for d in eng.get("distributions", [])):
    c, r = call("/api/tex/install-tinytex", {})
    t0 = time.time()
    while time.time() - t0 < 1500:
        c, stt = call("/api/tex/install-status")
        if stt.get("state") in ("done", "error"):
            break
        time.sleep(5)
    check("TinyTeX installed by the app (checksum verified)", stt.get("state") == "done", "%.0fs %s" % (time.time() - t0, stt.get("error", "")))
c, eng = call("/api/tex/engines")
dist = (eng.get("distributions") or [{}])[0]
check("TinyTeX provides pdfLaTeX, XeLaTeX and LuaLaTeX", set(dist.get("engines", {})) >= {"pdflatex", "xelatex", "lualatex"},
      str(dist.get("engines")))
c, r = call("/api/tex/project", {"name": "Engines", "template": "revtex"})
eid = r.get("id")
for engine in ("pdflatex", "xelatex", "lualatex"):
    call("/api/tex/settings", {"p": eid, "settings": {"engine": engine}})
    t0 = time.time()
    c, r = call("/api/tex/compile", {"p": eid}, timeout=1500)
    check("REVTeX compiles with %s%s" % (engine, " (installs revtex)" if engine == "pdflatex" else ""),
          c == 200 and r.get("ok") and r.get("engine") == engine,
          "%.0fs installed=%s %s" % (time.time() - t0, r.get("installed"),
                                     "" if r.get("ok") else json.dumps([e for e in r.get("errors", []) if e["level"] == "error"])[:500]
                                     + "\n--- output ---\n" + (r.get("output") or "")[-3000:]))
BL = (r"\documentclass{article}\usepackage[backend=biber]{biblatex}\addbibresource{references.bib}" "\n"
      r"\begin{document}Hello \cite{hodgkin1952}.\printbibliography\end{document}" "\n")
call("/api/tex/save", {"p": eid, "path": "bl.tex", "text": BL})
call("/api/tex/settings", {"p": eid, "main": "bl.tex", "settings": {"engine": "pdflatex", "passes": 3}})
c, r = call("/api/tex/compile", {"p": eid}, timeout=1500)
bbl = os.path.join(HOME_DIR, "papers", str(eid), ".out", "bl.bbl")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
try:
    import storage
    _d = storage.place(HOME_DIR, "write", str(eid))
    if _d:
        bbl = os.path.join(_d, ".out", "bl.bbl")
except Exception:
    pass
check("biblatex + Biber (installed on demand)", c == 200 and r.get("ok") and os.path.exists(bbl) and "hodgkin1952" in open(bbl, encoding="utf-8").read(),
      "" if r.get("ok") else json.dumps(r.get("errors"))[:500] + (r.get("output") or "")[-800:])
c, r = call("/api/tex/settings", {"p": eid, "settings": {"extra_args": "-shell-escape"}})
check("unsafe extra options are refused", c == 400)
out_dir = os.path.join(HOME_DIR, "export-test")
os.makedirs(out_dir, exist_ok=True)
call("/api/tex/settings", {"p": eid, "settings": {"output_name": "My paper"}})
c, r = call("/api/tex/export", {"p": eid, "dest": out_dir, "what": ["pdf", "sources"], "subfolder": True})
check("saves PDF and sources to a chosen folder", c == 200 and os.path.exists(os.path.join(out_dir, "My paper", "My paper.pdf"))
      and os.path.exists(os.path.join(out_dir, "My paper", "bl.tex")), str(r)[:300])
c, r = call("/api/tex/export", {"p": eid, "dest": out_dir, "what": ["pdf"], "subfolder": True})
check("asks before replacing files", c == 409 and r.get("conflict"))
c, r = call("/api/tex/export", {"p": eid, "dest": out_dir, "what": ["all"], "format": "zip"})
check("saves the project as a .zip", c == 200 and os.path.exists(os.path.join(out_dir, "My paper.zip")))
call("/api/tex/delete", {"p": eid})
c, tp = call("/api/tex/projects")
check("Typst templates offered", {"typst-article", "typst-paper", "typst-thesis", "typst-slides"} <= {t["id"] for t in tp.get("templates", [])})
c, r = call("/api/tex/project", {"name": "Typst smoke", "template": "typst-article"})
typ_id = r.get("id")
c, r = call("/api/tex/compile", {"p": typ_id}, timeout=300)
check("Typst project compiles, or asks for Typst", c == 200 and (r.get("ok") and r.get("engine") == "typst" or r.get("no_engine") and r.get("typst")),
      json.dumps(r.get("errors"))[:300])
c, r = call("/api/tex/refs-setup", {"p": typ_id, "style": "american-physics-society"})
check("Typst reference list style set", c == 200 and r["refs"]["setup"].get("style") == "american-physics-society" and r["refs"].get("typst"), str(r)[:200])
call("/api/tex/delete", {"p": typ_id})
B64 = lambda t: base64.b64encode(t.encode()).decode()
c, r = call("/api/tex/style-add", {"name": "Smoke style", "files": [{"name": "smokelook.sty", "data": B64(
    "\\ProvidesPackage{smokelook}\n\\RequirePackage{xcolor}\n\\pagecolor{yellow!10}\n")}]})
check("own style uploaded, with a sample page", c == 200 and r.get("sample"), str(r)[:200])
sid = str(r.get("id"))
c, r = call("/api/tex/style-check", {"id": sid}, timeout=600)
check("own style compiles for its picture", c == 200 and r.get("ok") and base64.b64decode(r["pdf"])[:4] == b"%PDF", str(r.get("errors"))[:300])
c, r = call("/api/tex/project", {"name": "Styled smoke", "template": sid})
c2, r2 = call("/api/tex/compile", {"p": r.get("id")}, timeout=600)
check("project made from an own style compiles", c == 200 and r2.get("ok"), str(r2.get("errors"))[:300])
call("/api/tex/delete", {"p": r.get("id")})
c, r = call("/api/tex/delete-template", {"id": sid})
check("own style deleted", c == 200 and sid not in [t["id"] for t in call("/api/tex/projects")[1]["templates"]])
c, r = call("/api/tex/style-add", {"files": [{"name": "../../evil.sty", "data": B64("x")}]})
check("style files cannot leave their folder", c == 400)
check("journal template library", len(tp.get("templates", [])) >= 30, "%d templates" % len(tp.get("templates", [])))
for tid in ("nature", "acs-jacs", "elsevier", "ieee-journal", "mnras", "thesis"):
    c, r = call("/api/tex/project", {"name": tid, "template": tid})
    t0 = time.time()
    c, r2 = call("/api/tex/compile", {"p": r.get("id")}, timeout=1500)
    undefined = [e["message"] for e in r2.get("errors", []) if "undefined" in e["message"].lower() and e["level"] == "warning"]
    check("template %s compiles with references" % tid, c == 200 and r2.get("ok") and not undefined,
          "%.0fs installed=%s %s" % (time.time() - t0, r2.get("installed"),
                                     "" if r2.get("ok") else json.dumps([e for e in r2.get("errors", []) if e["level"] == "error"])[:400]))
    call("/api/tex/delete", {"p": r.get("id")})

# ---------------------------------------------------------------- Academic Research Skills (status only: CI has no Feynman)
c, r = call("/api/ars/status")
if NO_FEYNMAN:
    check("ARS status reported", c == 200 and r.get("installed") is False and r.get("latest_version") and r.get("feynman") is False, str(r)[:200])
    c, r = call("/api/ars/install", {})
    check("ARS install explains that Feynman is needed", c == 400 and "Feynman" in r.get("error", ""), str(r)[:200])

# ---------------------------------------------------------------- Feynman: Research Desk skills and tools, chat export
c, r = call("/api/fy/desk-tools")
check("Research Desk skills listed", c == 200 and len(r.get("skills", [])) >= 14, str(r)[:200])
c, r = call("/api/fy/open", {"assistant": "claude"})
check("only Feynman and Ollama chats remain", c in (400, 404) or "Unknown assistant" in str(r.get("error", "")), str(r)[:200])
mcp = subprocess.run([PY, os.path.join(APP, "deskmcp.py")], input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n" +
                     json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "library_search", "arguments": {"query": ""}}}) + "\n",
                     capture_output=True, text=True, timeout=60, env=dict(os.environ, RESEARCH_DESK_URL=BASE))
replies = [json.loads(l) for l in mcp.stdout.splitlines() if l.strip()]
check("desk tools answer over MCP", len(replies) == 2 and len(replies[0]["result"]["tools"]) >= 12 and not replies[1]["result"].get("isError"),
      (mcp.stdout + mcp.stderr)[:300])
c, r = call("/api/fy/export", {"ext": "tex", "text": "\\documentclass{article}", "name": "chat"})
c2, raw = call(r.get("url", "/x"), raw=True)
check("chat export handed back for saving", c == 200 and c2 == 200 and raw.startswith("\\documentclass"), str(r)[:200])

# ---------------------------------------------------------------- shared projects (a shared folder, Git, comments, project files)
import shutil, tempfile
shared_root = tempfile.mkdtemp(prefix="rd-share-")
c, r = call("/api/tex/share-identity", {"name": "Smoke Tester", "email": "smoke@example.org"})
check("sharing identity saved", c == 200 and r.get("name") == "Smoke Tester", str(r)[:200])
c, r = call("/api/tex/project", {"name": "Shared smoke", "template": "article"})
sa = r.get("id")
c, r = call("/api/tex/share-folder", {"p": sa, "parent": shared_root})
check("project shared into a folder", c == 200 and r.get("share", {}).get("kind") == "folder", str(r)[:300])
target = (r.get("share") or {}).get("target", "")
c, r = call("/api/tex/share-open-folder", {"folder": target})
sb = r.get("id")
check("shared folder opened as a second copy", c == 200 and bool(sb), str(r)[:200])
fa = call("/api/tex/file?p=%s&path=main.tex" % sa)[1].get("text", "")
lines = fa.split("\n"); lines[3] = "% edited in copy A"
call("/api/tex/save", {"p": sa, "path": "main.tex", "text": "\n".join(lines)})
fb = call("/api/tex/file?p=%s&path=main.tex" % sb)[1].get("text", "")
lines = fb.split("\n"); lines[-4] = "% edited in copy B"
call("/api/tex/save", {"p": sb, "path": "main.tex", "text": "\n".join(lines)})
call("/api/tex/share-sync", {"p": sa}); c, r = call("/api/tex/share-sync", {"p": sb}); call("/api/tex/share-sync", {"p": sa})
ta = call("/api/tex/file?p=%s&path=main.tex" % sa)[1].get("text", ""); tb = call("/api/tex/file?p=%s&path=main.tex" % sb)[1].get("text", "")
check("edits in two copies merge", ta == tb and "% edited in copy A" in ta and "% edited in copy B" in ta, str(r)[:300])
c, r = call("/api/tex/comment-add", {"p": sa, "file": "main.tex", "line": 4, "quote": "% edited in copy A", "text": "Smoke comment"})
th = r.get("thread")
call("/api/tex/share-sync", {"p": sa}); call("/api/tex/share-sync", {"p": sb})
c, r = call("/api/tex/comments?p=" + str(sb))
check("comments travel with the project", any(t["thread"] == th for t in r.get("threads", [])), str(r)[:300])
c, raw = call("/api/tex/project-file?p=" + str(sa), raw=True)
check("project file downloads", c == 200)
if shutil.which("git"):
    bare = os.path.join(shared_root, "remote.git")
    subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
    c, r = call("/api/tex/project", {"name": "Git smoke", "template": "blank"})
    ga = r.get("id")
    c, r = call("/api/tex/share-git", {"p": ga, "url": bare})
    check("project pushed to Git", c == 200 and r.get("share", {}).get("kind") == "git", str(r)[:300])
    c, r = call("/api/tex/share-clone", {"url": bare})
    gb = r.get("id")
    check("Git repository cloned as a project", c == 200 and bool(gb), str(r)[:300])
    for pid_ in (sa, sb, ga, gb):
        call("/api/tex/share-unlink", {"p": pid_})
        call("/api/tex/delete", {"p": pid_})
else:
    for pid_ in (sa, sb):
        call("/api/tex/share-unlink", {"p": pid_})
        call("/api/tex/delete", {"p": pid_})
shutil.rmtree(shared_root, ignore_errors=True)

# ---------------------------------------------------------------- Journals (0.12): offline parts
c, page = call("/journals", raw=True)
check("page /journals", c == 200 and "Journals" in page)
c, r = call("/api/journals/save", {"id": "S137773608", "name": "Smoke Journal", "publisher": "Smoke Press", "issn": "0000-0000"})
c2, r2 = call("/api/journals/saved")
check("save a journal", c == 200 and any(j["name"] == "Smoke Journal" for j in r2.get("journals", [])), str(r)[:200])
c, r = call("/api/search?q=smoke+journal")
check("saved journals in search", any(g["group"] == "Saved journals" for g in r.get("groups", [])), str(r)[:200])
c, r = call("/api/journals/unsave/S137773608", {})
check("unsave a journal", c == 200 and not r.get("journals"), str(r)[:200])
c, r = call("/api/journals/settings", {"openalex_api_key": "not a key!"})
check("OpenAlex key format is checked", c == 400, str(c))
c, r = call("/api/journals/settings")
check("no OpenAlex key by default", c == 200 and r.get("has_key") is False, str(r))

# ---------------------------------------------------------------- Talks (0.16): offline parts
c, r = call("/api/talks/state")
check("talks state", c == 200 and r.get("refresh_days") == 7 and r["counts"]["sources"] >= 10, str(r)[:200])
c, r = call("/api/talks/items?view=discover")
picks = [t for t in r.get("items", []) if t["pick"] == 1]
check("talks starter picks (general ones)", c == 200 and len(picks) >= 4, str(len(picks)))
tid = picks[0]["id"] if picks else "none"
c, r = call("/api/talks/item/" + urllib.parse.quote(tid, safe=""), {"saved": 1, "status": "fav", "notes": "Smoke talk note"})
check("save a talk with a note", c == 200 and r.get("saved") == 1 and r.get("status") == "fav", str(r)[:200])
c, r = call("/api/talks/item/" + urllib.parse.quote(tid, safe=""), {"status": "nope"})
check("unknown talk status is refused", c == 400, str(c))
c, r = call("/api/search?q=smoke+talk+note")
check("saved talks in search", any(g["group"] == "Talks" for g in r.get("groups", [])), str(r)[:200])
c, md = call("/api/talks/export", raw=True)
check("talks export as Markdown", c == 200 and md.startswith("# Talks") and "Smoke talk note" in md, md[:100])
# folders for saved talks (0.17)
c, r = call("/api/talks/folder", {"name": "Smoke club"})
tfid = (r.get("folder") or {}).get("id")
check("talk folder created", c == 200 and bool(tfid), str(r)[:200])
c, r = call("/api/talks/folder", {"name": "SMOKE club"})
check("duplicate talk folder refused", c == 400, str(r)[:120])
c, r = call("/api/talks/item/" + urllib.parse.quote(tid, safe=""), {"folder": tfid})
check("talk filed in a folder", c == 200 and r.get("folder") == tfid, str(r)[:200])
c, r = call("/api/talks/item/" + urllib.parse.quote(tid, safe=""), {"folder": "no-such-folder"})
check("filing into a missing folder refused", c == 400, str(r)[:120])
c, md = call("/api/talks/export?folder=" + urllib.parse.quote(tfid or ""), raw=True)
check("one folder exports as Markdown", c == 200 and md.startswith("# Talks: Smoke club") and "Smoke talk note" in md, md[:120])
c, r = call("/api/talks/folder-delete", {"id": tfid})
c2, r2 = call("/api/talks/items?view=library")
check("deleting a talk folder keeps its talks saved", c == 200 and any(x["id"] == tid and x["folder"] == "" for x in r2.get("items", [])), str(r)[:200])
call("/api/talks/item/" + urllib.parse.quote(tid, safe=""), {"saved": 0, "notes": ""})
c, r = call("/api/talks/sources")
check("talk sources listed", c == 200 and any(x["id"] == "ted" for x in r.get("sources", [])), str(r)[:200])
c, r = call("/api/talks/source/ted", {"enabled": False})
c2, r2 = call("/api/talks/sources")
check("pause a talk source", c == 200 and [x["enabled"] for x in r2["sources"] if x["id"] == "ted"] == [0], str(r)[:200])
call("/api/talks/source/ted", {"enabled": True})
c, r = call("/api/talks/add", {"url": "not a link"})
check("a talk link must be a URL", c == 400, str(c))

# ---------------------------------------------------------------- citation checks (0.14): offline parts
out = subprocess.run([PY, os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_offline.py")], cwd=APP, capture_output=True, text=True, timeout=60)
try:
    cj = json.loads(out.stdout.strip().splitlines()[-1])
except (ValueError, IndexError):
    cj = {}
check("check: reference list read, list items ignored", cj.get("refs") == [1], (out.stdout + out.stderr)[-300:])
check("check: DOIs, arXiv ids, [n] and author-year citations found", cj.get("kinds") == ["num", "arxiv", "doi", "author_year"], str(cj.get("kinds")))
check("suggestions: quotes checked against the paper (word for word, close, invented)",
      cj.get("quotes") == ["verbatim", "close", "not found"], str(cj.get("quotes")))
check("weak points: contradictions, mixed evidence, lone assumptions and refuted items found",
      cj.get("obs") == ["assumption", "contradiction", "mixed", "refuted", "status"], str(cj.get("obs")))
nq = cj.get("num_quotes") or []
check("quotes: altered numbers, signs and comparisons never pass as the paper's words; faithful ones still do",
      nq and all(want == got for _, want, got in nq) and cj.get("num_page") == 2, str([x for x in nq if x[1] != x[2]]) or str(cj.get("num_page")))
check("citations: the paper found by first author, co-author and year (not the same author's other paper); cues as whole words",
      cj.get("cites") == ["reference [2]", [["[2]", "contrasting", "in contrast to"], ["[2, 4]", "mentioning", ""]]], str(cj.get("cites")))
check("journal: starts on a desk that still has the old Mentor journal table", cj.get("old_journal") is True, str(cj.get("old_journal")))
eqx = cj.get("eqlinks") or {}
check("equations across papers: environment shortcuts and macros expanded, label and context kept",
      eqx.get("n") == 2 and eqx.get("label") == "eq:a" and eqx.get("expanded") and "conservation law" in eqx.get("context", ""), str(eqx)[:300])
check("equations across papers: the modified form found, the unrelated one not", eqx.get("related") == [["B#1", "close"]], str(eqx.get("related")))
check("equations across papers: papers ordered by arXiv month or year", eqx.get("when") == [[2018, 1], [2013, 0]], str(eqx.get("when")))
check("Typst: citations found, label references ignored", cj.get("typ_cites") == ["discher2005", "bi2015"], str(cj.get("typ_cites")))
check("Typst: the bibliography is added, then its style changed", cj.get("typ_bib") == '#bibliography("references.bib", style: "nature")', str(cj.get("typ_bib")))
check("passages carry their PDF page", cj.get("page") == ["verbatim", 2], str(cj.get("page")))
check("Radar: an arXiv work from OpenAlex keeps its arXiv id", cj.get("radar_ids") == ["arxiv:2401.00001", "doi:10.1039/d4sm00001a"], str(cj.get("radar_ids")))
check("check: the matching passage is found", (cj.get("cov") or 0) >= 0.55, str(cj.get("cov")))
check("notes: built-in Word writer makes a valid document", "word/document.xml" in (cj.get("docx") or []), str(cj.get("docx")))
check("notes: Markdown to LaTeX keeps math and escapes text", cj.get("latex") is True, str(cj.get("latex")))
check("check: LaTeX reduced to plain text", "grow" in (cj.get("tex") or "") and "\\" not in (cj.get("tex") or ""), str(cj.get("tex")))

# ---------------------------------------------------------------- local models and the internet (0.13): offline parts
c, r = call("/api/fy/settings")
check("local models get tools and searches by default", c == 200 and r.get("ollama_tools") is True and r.get("ollama_ground") is True, str(r)[:200])
out = subprocess.run([PY, "-c", "import grounding,json;print(json.dumps(grounding.keywords('What is known about motility-induced "
                      "phase separation in active Brownian particles?')))"], cwd=APP, capture_output=True, text=True, timeout=60)
check("grounding picks the search words", out.returncode == 0 and "motility-induced" in out.stdout and "known" not in out.stdout,
      (out.stdout + out.stderr)[-200:])

# ---------------------------------------------------------------- Mentor (0.6) and the poster canvas (0.9) were removed
for gone in ("/mentor", "/poster"):
    c, _ = call(gone, raw=True)
    check("page %s is gone" % gone, c == 404, str(c))

# ---------------------------------------------------------------- network-dependent (warn only)
c, r = call("/api/library/add", {"ref": "1406.3533"})
check("add paper by arXiv id (network)", c == 200, r.get("title") or r.get("error", ""), soft=True)
c, r = call("/api/library/citers?id=" + urllib.parse.quote(doi, safe=""))
check("cited-by lookup (OpenAlex, network)", c == 200 and r.get("total", 0) > 100, str(r.get("total", r.get("error"))), soft=True)
c, r = call("/api/journals/search?q=physical+review+letters")
check("journal search (OpenAlex, network)", c == 200 and any("Physical Review Letters" == x["name"] for x in r.get("journals", [])),
      str(r)[:200], soft=True)
c, r = call("/api/check/answer", {"text": "A made-up claim cites doi:10.1234/fake.2020.999 for a result."})
jid, res = r.get("id"), None
for _ in range(60):
    c, j = call("/api/check/" + str(jid))
    if j.get("status") != "running":
        res = j.get("result")
        break
    time.sleep(1)
fake = ((res or {}).get("items") or [{}])[0].get("sources", [{}])[0]
check("check flags a made-up DOI (Crossref, network)", fake.get("status") in ("not found", "error"), str(fake)[:200], soft=True)
c, r = call("/api/me/find?q=Marie%20Curie")
check("My research finds an author (OpenAlex, network)", c == 200 and len(r.get("authors", [])) > 0, str(r)[:200], soft=True)
c, r = call("/api/journals/search?q=journal&page=2")
check("journal search page 2 (OpenAlex, network)", c == 200 and len(r.get("journals", [])) > 0, str(r)[:200], soft=True)
c, r = call("/api/journals/by-publisher?q=physics")
check("journals by publisher (OpenAlex, network)", c == 200 and len(r.get("publishers", [])) > 0, str(r)[:200], soft=True)

c, r = call("/api/talks/add", {"url": "https://www.youtube.com/watch?v=Unzc731iCUY"})
check("save a YouTube talk by link (network)", c == 200 and r.get("title") == "How to Speak", str(r)[:200], soft=True)
c, r = call("/api/talks/sources/add", {"ref": "The Joy of Why"})
check("add a podcast source by name (Apple Podcasts, network)", c in (200, 400) and ("joy" in str(r).lower()), str(r)[:200], soft=True)

# ---------------------------------------------------------------- command line: doctor and the window launcher
out = subprocess.run([PY, os.path.join(APP, "desk.py"), "doctor"], capture_output=True, text=True, timeout=60)
check("desk.py doctor runs", out.returncode == 0 and '"platform"' in out.stdout, out.stderr[-200:])
out = subprocess.run([PY, os.path.join(APP, "desk.py"), "open", "--print"], capture_output=True, text=True, timeout=60)
check("window launcher resolves", out.returncode == 0 and out.stdout.strip().startswith("["), out.stdout.strip()[:160])

print("\n%d failed, %d warnings" % (len(FAILED), len(WARNED)))
sys.exit(1 if FAILED else 0)
