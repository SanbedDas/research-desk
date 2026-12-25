"""Research projects: a project's memory, kept by hand. Its question and hypothesis; typed items (claims, methods,
assumptions, equations, results, concepts, open questions, files, and links to papers, notes, equations, talks, chats
and Write projects on the desk); typed links between items, which make the project's knowledge graph; and a dated
timeline of what was added, decided and tried. Nothing here is written by AI, so nothing here can be invented.

Each project has a folder on disk for its own files (code, parameters, outputs, figures). By default it lives under the
desk's data folder; the user can point it at any folder they already work in. Research Desk lists and opens those files
and copies uploads into the folder, but never deletes or changes them."""
import base64
import datetime as dt
import os
import re
import uuid

import storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS rp_projects(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, question TEXT DEFAULT '', hypothesis TEXT DEFAULT '', summary TEXT DEFAULT '',
  status TEXT DEFAULT 'active', folder TEXT DEFAULT '', created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS rp_items(
  id TEXT PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT DEFAULT '',
  status TEXT DEFAULT '', ref_url TEXT DEFAULT '', ref_where TEXT DEFAULT '', created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS rp_links(
  id TEXT PRIMARY KEY, project TEXT NOT NULL, src TEXT NOT NULL, dst TEXT NOT NULL, rel TEXT NOT NULL, note TEXT DEFAULT '',
  created TEXT);
CREATE TABLE IF NOT EXISTS rp_events(
  id TEXT PRIMARY KEY, project TEXT NOT NULL, at TEXT NOT NULL, kind TEXT DEFAULT 'auto', text TEXT NOT NULL,
  item TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS rp_suggestions(
  id TEXT PRIMARY KEY, project TEXT NOT NULL, source TEXT NOT NULL, source_title TEXT DEFAULT '', kind TEXT NOT NULL,
  title TEXT NOT NULL, details TEXT DEFAULT '', relevance TEXT DEFAULT '', quote TEXT DEFAULT '', passage TEXT DEFAULT '',
  verdict TEXT NOT NULL, note TEXT DEFAULT '', model TEXT DEFAULT '', text_kind TEXT DEFAULT '', url TEXT DEFAULT '',
  status TEXT DEFAULT 'pending', item TEXT DEFAULT '', created TEXT, decided TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS rp_suggestions_p ON rp_suggestions(project, status);
CREATE TABLE IF NOT EXISTS rp_discoveries(
  id TEXT PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, details TEXT DEFAULT '{}',
  refs TEXT DEFAULT '[]', literature TEXT DEFAULT '', model TEXT DEFAULT '', status TEXT DEFAULT 'pending', item TEXT DEFAULT '',
  created TEXT, decided TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS rp_comparisons(
  id TEXT PRIMARY KEY, project TEXT NOT NULL, created TEXT, model TEXT DEFAULT '', items TEXT DEFAULT '[]', data TEXT,
  review TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS rp_items_p ON rp_items(project);
CREATE INDEX IF NOT EXISTS rp_links_p ON rp_links(project);
CREATE INDEX IF NOT EXISTS rp_events_p ON rp_events(project, at);
"""
KINDS = {"question": "Open question", "hypothesis": "Hypothesis", "claim": "Claim", "result": "Result", "method": "Method",
         "assumption": "Assumption", "concept": "Concept", "equation": "Equation", "file": "File", "paper": "Paper",
         "note": "Note", "talk": "Talk", "chat": "Chat", "writing": "Write project", "link": "Link"}
STATUSES = {"", "open", "supported", "refuted", "unsure", "answered", "done"}
RELS = {"supports": "supports", "contradicts": "contradicts", "uses": "uses", "derived_from": "is derived from",
        "tests": "tests", "assumes": "assumes", "states": "states", "answers": "answers", "related": "is related to"}
PROJECT_STATUS = {"active", "paused", "done"}
MAX_UPLOAD = 60 * 1024 * 1024
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".ipynb_checkpoints"}


def init(con):
    con.executescript(SCHEMA)
    if "page" not in [r[1] for r in con.execute("PRAGMA table_info(rp_suggestions)")]:  # 0.24: the passage's PDF page
        con.execute("ALTER TABLE rp_suggestions ADD COLUMN page INTEGER")
    con.commit()


def _id(prefix):
    return prefix + uuid.uuid4().hex[:12]


def _clip(s, n):
    return str(s or "").strip()[:n]


def _event(con, pid, now, text, item="", kind="auto", at=None):
    con.execute("INSERT INTO rp_events VALUES(?,?,?,?,?,?)", (_id("ev-"), pid, at or now, kind, text[:2000], item))
    con.execute("UPDATE rp_projects SET updated=? WHERE id=?", (now, pid))


def _project(con, pid):
    r = con.execute("SELECT * FROM rp_projects WHERE id=?", (pid,)).fetchone()
    if not r:
        raise ValueError("No such research project.")
    return dict(r)


def _item(con, iid):
    r = con.execute("SELECT * FROM rp_items WHERE id=?", (iid,)).fetchone()
    if not r:
        raise ValueError("No such item.")
    return dict(r)


def folder_of(data_dir, p):
    """The project's folder: the one you chose for it, else its own folder in Research projects (Settings -> Your
    files), made the first time it is needed."""
    if p.get("folder"):
        return os.path.expanduser(p["folder"])
    d = storage.place(data_dir, "research", p["id"])
    if d:
        return d
    old = os.path.join(data_dir, "research", p["id"])  # before 0.58
    if os.path.isdir(old):
        return old
    return storage.new_place(data_dir, "research", p["id"], p.get("title") or "Research project")


def listing(con):
    out = []
    for p in con.execute("SELECT * FROM rp_projects ORDER BY status='done', COALESCE(updated,created) DESC"):
        p = dict(p)
        p["counts"] = {r[0]: r[1] for r in con.execute("SELECT kind, COUNT(*) FROM rp_items WHERE project=? GROUP BY kind", (p["id"],))}
        p["links"] = con.execute("SELECT COUNT(*) FROM rp_links WHERE project=?", (p["id"],)).fetchone()[0]
        p["last"] = list(con.execute("SELECT text, at FROM rp_events WHERE project=? ORDER BY at DESC LIMIT 1", (p["id"],)).fetchone() or ["", ""])
        out.append(p)
    return out


def full(con, data_dir, pid):
    p = _project(con, pid)
    p["path"] = folder_of(data_dir, p)
    return {"project": p,
            "items": [dict(r) for r in con.execute("SELECT * FROM rp_items WHERE project=? ORDER BY created", (pid,))],
            "links": [dict(r) for r in con.execute("SELECT * FROM rp_links WHERE project=? ORDER BY created", (pid,))],
            "events": [dict(r) for r in con.execute("SELECT * FROM rp_events WHERE project=? ORDER BY at DESC, rowid DESC", (pid,))],
            "suggestions": [dict(r) for r in con.execute(  # from extract.py: AI suggestions waiting for a decision
                "SELECT * FROM rp_suggestions WHERE project=? AND status='pending' ORDER BY "
                "CASE verdict WHEN 'verbatim' THEN 0 WHEN 'close' THEN 1 ELSE 2 END, created", (pid,))],
            "kinds": KINDS, "rels": RELS}


def save_project(con, body, now):
    vals = {k: _clip(body[k], n) for k, n in (("title", 300), ("question", 4000), ("hypothesis", 4000), ("summary", 20000),
                                                ("folder", 1000)) if k in body}
    if "status" in body:
        if body["status"] not in PROJECT_STATUS:
            raise ValueError("Unknown status.")
        vals["status"] = body["status"]
    if vals.get("folder"):
        f = os.path.expanduser(vals["folder"])
        if not os.path.isabs(f) or not os.path.isdir(f):
            raise ValueError("That folder does not exist. Give the full path of a folder on this computer.")
    pid = str(body.get("id") or "")
    if pid:
        old = _project(con, pid)
        if "title" in vals and not vals["title"]:
            raise ValueError("The project needs a title.")
        changed = [k for k in vals if vals[k] != (old.get(k) or "")]
        if changed:
            con.execute("UPDATE rp_projects SET %s, updated=? WHERE id=?" % ",".join("%s=?" % k for k in changed),
                        [vals[k] for k in changed] + [now, pid])
            for k in changed:
                if k in ("question", "hypothesis") and vals[k]:
                    _event(con, pid, now, "%s changed to: %s" % (k.capitalize(), vals[k]), kind="change")
                elif k == "status":
                    _event(con, pid, now, "Project marked %s." % vals[k], kind="change")
        return pid
    if not vals.get("title"):
        raise ValueError("The project needs a title.")
    pid = _id("rp-")
    vals.update(id=pid, created=now, updated=now)
    con.execute("INSERT INTO rp_projects(%s) VALUES(%s)" % (",".join(vals), ",".join("?" * len(vals))), list(vals.values()))
    _event(con, pid, now, "Project started." + (" Question: " + vals["question"] if vals.get("question") else ""), kind="milestone")
    return pid


def delete_project(con, pid):
    """The project's records go; its folder and files on disk stay where they are."""
    for t in ("rp_events", "rp_links", "rp_items", "rp_suggestions", "rp_discoveries", "rp_comparisons"):
        con.execute("DELETE FROM %s WHERE project=?" % t, (pid,))
    con.execute("DELETE FROM rp_projects WHERE id=?", (pid,))


def save_item(con, body, now):
    vals = {k: _clip(body[k], n) for k, n in (("title", 500), ("body", 50000), ("ref_url", 2000), ("ref_where", 100)) if k in body}
    if "kind" in body:
        if body["kind"] not in KINDS:
            raise ValueError("Unknown kind of item.")
        vals["kind"] = body["kind"]
    if "status" in body:
        if body["status"] not in STATUSES:
            raise ValueError("Unknown status.")
        vals["status"] = body["status"]
    iid = str(body.get("id") or "")
    if iid:
        old = _item(con, iid)
        if "title" in vals and not vals["title"]:
            raise ValueError("The item needs a title.")
        changed = [k for k in vals if vals[k] != (old.get(k) or "")]
        if changed:
            con.execute("UPDATE rp_items SET %s, updated=? WHERE id=?" % ",".join("%s=?" % k for k in changed),
                        [vals[k] for k in changed] + [now, iid])
            label = KINDS.get(vals.get("kind", old["kind"]), "Item")
            if "status" in changed:
                _event(con, old["project"], now, "%s “%s” marked %s." % (label, vals.get("title", old["title"]), vals["status"] or "without a status"),
                       iid, kind="change")
            elif "title" in changed or "body" in changed:
                _event(con, old["project"], now, "%s “%s” edited." % (label, vals.get("title", old["title"])), iid)
        return iid
    pid = str(body.get("project") or "")
    _project(con, pid)
    if not vals.get("title"):
        raise ValueError("The item needs a title.")
    vals.setdefault("kind", "claim")
    if vals["kind"] in ("question", "hypothesis") and "status" not in vals:
        vals["status"] = "open"
    if vals.get("ref_url"):  # one desk item, or one file, is added to a project once
        r = con.execute("SELECT id FROM rp_items WHERE project=? AND ref_url=?", (pid, vals["ref_url"])).fetchone()
        if r:
            return r[0]
    iid = _id("it-")
    vals.update(id=iid, project=pid, created=now, updated=now)
    con.execute("INSERT INTO rp_items(%s) VALUES(%s)" % (",".join(vals), ",".join("?" * len(vals))), list(vals.values()))
    _event(con, pid, now, "%s added: %s" % (KINDS[vals["kind"]], vals["title"]), iid)
    return iid


def delete_item(con, iid, now):
    it = _item(con, iid)
    con.execute("DELETE FROM rp_links WHERE src=? OR dst=?", (iid, iid))
    con.execute("DELETE FROM rp_suggestions WHERE source=? AND status='pending'", (iid,))
    con.execute("DELETE FROM rp_items WHERE id=?", (iid,))
    _event(con, it["project"], now, "%s removed: %s" % (KINDS.get(it["kind"], "Item"), it["title"]))


def save_link(con, body, now):
    src, dst, rel = str(body.get("src") or ""), str(body.get("dst") or ""), str(body.get("rel") or "")
    if rel not in RELS:
        raise ValueError("Unknown kind of link.")
    a, b = _item(con, src), _item(con, dst)
    if src == dst:
        raise ValueError("An item cannot link to itself.")
    if a["project"] != b["project"]:
        raise ValueError("Both items must be in the same project.")
    r = con.execute("SELECT id FROM rp_links WHERE src=? AND dst=? AND rel=?", (src, dst, rel)).fetchone()
    if r:
        return r[0]
    lid = _id("ln-")
    con.execute("INSERT INTO rp_links VALUES(?,?,?,?,?,?,?)", (lid, a["project"], src, dst, rel, _clip(body.get("note"), 2000), now))
    _event(con, a["project"], now, "“%s” %s “%s”." % (a["title"], RELS[rel], b["title"]), src, kind="link")
    return lid


def delete_link(con, lid, now):
    r = con.execute("SELECT l.*, a.title AS at, b.title AS bt FROM rp_links l JOIN rp_items a ON a.id=l.src JOIN rp_items b ON b.id=l.dst "
                    "WHERE l.id=?", (lid,)).fetchone()
    if not r:
        raise ValueError("No such link.")
    con.execute("DELETE FROM rp_links WHERE id=?", (lid,))
    _event(con, r["project"], now, "Link removed: “%s” %s “%s”." % (r["at"], RELS.get(r["rel"], r["rel"]), r["bt"]), kind="link")


def log(con, body, now):
    """A dated entry the user writes: what was tried, decided or found. A date in the past can be given."""
    pid = str(body.get("project") or "")
    _project(con, pid)
    text = _clip(body.get("text"), 2000)
    if not text:
        raise ValueError("Write what happened.")
    at = str(body.get("at") or "")
    if at:
        try:
            day = dt.date.fromisoformat(at[:10]).isoformat()
            at = now if day == now[:10] else day + "T12:00:00"
        except ValueError:
            raise ValueError("The date should look like 2026-10-24.")
    _event(con, pid, now, text, str(body.get("item") or ""), "milestone" if body.get("milestone") else "log", at or now)


def delete_event(con, eid):
    con.execute("DELETE FROM rp_events WHERE id=? AND kind IN ('log','milestone')", (eid,))


# ---------------------------------------------------------------- the project's own files
def files(data_dir, p, limit=600):
    root = folder_of(data_dir, p)
    out = []
    if not os.path.isdir(root):
        return {"path": root, "exists": False, "files": []}
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith("."))
        if d[len(root):].count(os.sep) >= 4:
            dirs[:] = []
        for n in sorted(names):
            if n.startswith("."):
                continue
            full_path = os.path.join(d, n)
            try:
                st = os.stat(full_path)
            except OSError:
                continue
            out.append({"path": os.path.relpath(full_path, root).replace(os.sep, "/"), "size": st.st_size,
                        "modified": dt.datetime.fromtimestamp(st.st_mtime).replace(microsecond=0).isoformat()})
            if len(out) >= limit:
                return {"path": root, "exists": True, "files": out, "more": True}
    return {"path": root, "exists": True, "files": out}


def file_path(data_dir, p, rel):
    """A file inside the project's folder, never outside it."""
    root = os.path.realpath(folder_of(data_dir, p))
    path = os.path.realpath(os.path.join(root, str(rel or "")))
    if not path.startswith(root + os.sep) or not os.path.isfile(path):
        raise ValueError("No such file in this project's folder.")
    return path


def upload(con, data_dir, body, now):
    p = _project(con, str(body.get("project") or ""))
    name = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", os.path.basename(str(body.get("name") or ""))).strip(" .")
    if not name:
        raise ValueError("The file has no name.")
    try:
        data = base64.b64decode(str(body.get("data") or "").split(",", 1)[-1], validate=False)
    except ValueError:
        raise ValueError("The file could not be read.")
    if len(data) > MAX_UPLOAD:
        raise ValueError("Files over 60 MB are better kept in the project folder directly.")
    root = folder_of(data_dir, p)
    os.makedirs(root, exist_ok=True)
    base, ext = os.path.splitext(name)
    path, n = os.path.join(root, name), 2
    while os.path.exists(path):  # never overwrite the user's file
        path, n = os.path.join(root, "%s (%d)%s" % (base, n, ext)), n + 1
    with open(path, "wb") as f:
        f.write(data)
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    iid = save_item(con, {"project": p["id"], "kind": "file", "title": rel, "ref_url": "file:" + rel, "ref_where": "Files",
                          "body": _clip(body.get("note"), 2000)}, now)
    return {"path": rel, "item": iid}


# ---------------------------------------------------------------- the project as text
def markdown(con, data_dir, pid, limit=None):
    d = full(con, data_dir, pid)
    p, items = d["project"], d["items"]
    by = {i["id"]: i for i in items}
    out = ["# " + p["title"], ""]
    if p["question"]:
        out += ["**Question.** " + p["question"], ""]
    if p["hypothesis"]:
        out += ["**Hypothesis.** " + p["hypothesis"], ""]
    if p["summary"]:
        out += [p["summary"], ""]
    out += ["Status: %s. Started %s; last change %s." % (p["status"], (p["created"] or "")[:10], (p["updated"] or "")[:10]), ""]
    for k, label in KINDS.items():
        ks = [i for i in items if i["kind"] == k]
        if not ks:
            continue
        out += ["## " + (label if len(ks) == 1 else "Hypotheses" if k == "hypothesis" else label + "s"), ""]
        for i in ks:
            line = "- **%s**" % i["title"] + (" (%s)" % i["status"] if i["status"] else "")
            if i["ref_url"]:  # a file, a web link, or what identifies a desk item (its DOI, its source)
                line += " [%s]" % (i["ref_url"][5:] if i["ref_url"].startswith("file:") else i["ref_where"] if i["ref_url"].startswith("/") else i["ref_url"])
            out.append(line)
            if i["body"]:
                out += ["  " + x for x in i["body"].strip().splitlines()]
        out.append("")
    if d["links"]:
        out += ["## How they connect", ""]
        for l in d["links"]:
            if l["src"] in by and l["dst"] in by:
                out.append("- %s **%s** %s%s" % (by[l["src"]]["title"], RELS.get(l["rel"], l["rel"]), by[l["dst"]]["title"],
                                                  " (%s)" % l["note"] if l["note"] else ""))
        out.append("")
    ev = d["events"][:limit] if limit else d["events"]
    if ev:
        out += ["## Timeline", ""] + ["- %s: %s" % (e["at"][:10], e["text"]) for e in ev] + [""]
    return "\n".join(out)


def context(con, data_dir, pid, cap=12000):
    """The project, for a chat: what it asks, what is known, what is open. Long timelines are cut first."""
    text = markdown(con, data_dir, pid, limit=25)
    if len(text) > cap:
        text = text[:cap] + "\n\n[cut: the project is longer than this]"
    return text


# ---------------------------------------------------------------- HTTP (desk.py hands over /api/research/...)
def get(con, data_dir, seg, query):
    """-> (code, body). File downloads are served by desk.py."""
    if not seg:
        return 200, {"projects": listing(con), "kinds": KINDS, "rels": RELS}
    if seg[0] == "project" and len(seg) == 2:
        return 200, full(con, data_dir, seg[1])
    if seg[0] == "files" and len(seg) == 2:
        return 200, files(data_dir, _project(con, seg[1]))
    if seg[0] == "context" and len(seg) == 2:
        p = _project(con, seg[1])
        return 200, {"title": p["title"], "text": context(con, data_dir, seg[1])}
    return 404, {"error": "not found"}


def post(con, data_dir, seg, body, now):
    act = seg[0] if seg else ""
    if act == "project":
        pid = save_project(con, body, now)
        con.commit()
        if body.get("id") and str(body.get("title") or "").strip():  # its folder in Research projects follows the title
            storage.rename_place(data_dir, "research", pid, str(body["title"]).strip()[:300])
        return 200, {"ok": True, "id": pid}
    if act == "project-delete":
        delete_project(con, str(body.get("id") or ""))
    elif act == "item":
        iid = save_item(con, body, now)
        con.commit()
        return 200, {"ok": True, "id": iid}
    elif act == "item-delete":
        delete_item(con, str(body.get("id") or ""), now)
    elif act == "link":
        lid = save_link(con, body, now)
        con.commit()
        return 200, {"ok": True, "id": lid}
    elif act == "link-delete":
        delete_link(con, str(body.get("id") or ""), now)
    elif act == "log":
        log(con, body, now)
    elif act == "log-delete":
        delete_event(con, str(body.get("id") or ""))
    elif act == "upload":
        r = upload(con, data_dir, body, now)
        con.commit()
        return 200, dict(r, ok=True)
    else:
        return 404, {"error": "not found"}
    con.commit()
    return 200, {"ok": True}
