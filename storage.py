"""Where the desk keeps your files.

Everything goes in one main folder (~/Documents/Research Desk unless you choose another), with a subfolder per kind.
Each kind can be moved on its own in Settings -> Your files.

Real files live there: Write projects, the PDFs the desk saves, and research project folders. Moving a location
moves them.
Readable copies are written there too: equations (.tex), notes, the Logbook, summaries and chats (.md). They are
rewritten when the desk's data changes. Edits made to them outside the desk are not read back, and a copy you have
edited is left as it is.
The database itself stays in the desk's hidden folder, with a daily backup copy in Backups.

locations.json in the desk's folder remembers which folder belongs to which Write or research project, so a
project's folder can be renamed or moved without losing it."""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sqlite3
import threading
import time

DEFAULT_ROOT = "~/Documents/Research Desk"
FALLBACK_ROOT = "~/Research Desk"  # if macOS will not let the desk write in Documents
# key: (subfolder, label, what it holds); real = the files themselves live there and move with the location
KINDS = {
    "write": ("Write", "Write projects", "real"),
    "library": ("Library PDFs", "PDFs the desk saved", "real"),
    "research": ("Research projects", "Research project folders", "real"),
    "equations": ("Equations", "Equations, as .tex", "copy"),
    "notes": ("Notes", "Notes, as Markdown", "copy"),
    "logbook": ("Logbook", "Logbook, a Markdown file a day", "copy"),
    "summaries": ("Summaries", "Paper findings, Radar briefings, project overviews and Feynman reports", "copy"),
    "chats": ("Chats", "Feynman chats, as Markdown", "copy"),
    "addons": ("Add-ons", "Data of add-ons such as Research Travel", "real"),
    "backups": ("Backups", "A daily copy of the database (14 kept)", "backup"),
}
MANIFEST = ".research-desk-copies.json"
KEEP_BACKUPS = 14
LOCK = threading.RLock()
STATE = {"copied": None, "backup": None, "skipped": 0, "error": "", "sig": {}}


# ---------------------------------------------------------------- settings
def _config(data_dir):
    try:
        with open(os.path.join(data_dir, "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def web(data_dir):
    return bool(_config(data_dir).get("web"))


def _conf(data_dir):
    s = _config(data_dir).get("storage")
    return s if isinstance(s, dict) else {}


def _expand(p):
    return os.path.abspath(os.path.expanduser(str(p)))


def main_folder(data_dir):
    if web(data_dir):
        return os.path.join(data_dir, "files")
    return _expand(_conf(data_dir).get("root") or DEFAULT_ROOT)


WRITE_CONFIG = None  # desk.write_config, set by desk.py, so config.json has one writer at a time


def _write_storage(data_dir, s):
    if WRITE_CONFIG:
        WRITE_CONFIG({"storage": s})
        return
    full = _config(data_dir)
    full["storage"] = s
    path = os.path.join(data_dir, "config.json")
    tmp = path + ".tmp-st"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(full, f, indent=2)
    os.replace(tmp, path)


def _writable(d):
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, ".rd-probe")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def settle(data_dir, log=print):
    """The first time: fix the main folder in config.json (Documents/Research Desk, or ~/Research Desk if macOS keeps
    the desk out of Documents), so it never changes by itself later."""
    if web(data_dir) or _conf(data_dir).get("root"):
        return
    s = dict(_conf(data_dir))
    if _writable(_expand(DEFAULT_ROOT)):
        s["root"] = _expand(DEFAULT_ROOT)
    else:
        s["root"] = _expand(FALLBACK_ROOT)
        s["note"] = "macOS did not let the desk write in Documents, so your files are in %s." % FALLBACK_ROOT
        log("Your files: could not write in %s; using %s" % (DEFAULT_ROOT, FALLBACK_ROOT))
    _write_storage(data_dir, s)


def folder(data_dir, kind, make=True):
    if kind not in KINDS:
        raise ValueError("No such kind of file: %r" % kind)
    own = (_conf(data_dir).get("kinds") or {}).get(kind)
    d = _expand(own) if own and not web(data_dir) else os.path.join(main_folder(data_dir), KINDS[kind][0])
    if make:
        os.makedirs(d, exist_ok=True)
    return d


def copies_on(data_dir):
    return not web(data_dir) and _conf(data_dir).get("copies", True) is not False


# ---------------------------------------------------------------- names
def safe_name(text, limit=90):
    t = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", " ", str(text or "")).strip()
    t = re.sub(r"\s+", " ", t).strip(" .")[:limit].strip(" .")
    return t or "Untitled"


def unique(path, keep_ext=True):
    """path, or 'name (2).ext', 'name (3).ext' ... if it is taken."""
    base, ext = os.path.splitext(path) if keep_ext else (path, "")
    n, out = 2, path
    while os.path.exists(out):
        out, n = "%s (%d)%s" % (base, n, ext), n + 1
    return out


def unique_dir(parent, name):
    return unique(os.path.join(parent, name), keep_ext=False)


def paper_label(row):
    """'Author Year - Title' for a paper row (dict with authors, year, title)."""
    first = (row.get("authors") or "").split(",")[0].strip().split()
    who = first[-1] if first else ""
    bits = " ".join(b for b in (who, str(row.get("year") or "")) if b)
    title = (row.get("title") or "").strip()
    return safe_name(("%s - %s" % (bits, title)) if bits else title, 120)


# ---------------------------------------------------------------- which folder is whose
def _reg_path(data_dir):
    return os.path.join(data_dir, "locations.json")


def _load(data_dir):
    try:
        with open(_reg_path(data_dir), encoding="utf-8") as f:
            reg = json.load(f)
        return reg if isinstance(reg, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data_dir, reg):
    tmp = _reg_path(data_dir) + ".tmp-%d" % threading.get_ident()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1)
    os.replace(tmp, _reg_path(data_dir))


def place(data_dir, kind, key):
    """The folder registered for a Write or research project, or None."""
    rel = (_load(data_dir).get(kind) or {}).get(key)
    if not rel:
        return None
    return rel if os.path.isabs(rel) else os.path.join(folder(data_dir, kind, make=False), rel)


def register(data_dir, kind, key, path):
    with LOCK:
        reg = _load(data_dir)
        base = folder(data_dir, kind, make=False)
        rel = os.path.relpath(path, base) if os.path.abspath(path).startswith(base + os.sep) else os.path.abspath(path)
        reg.setdefault(kind, {})[key] = rel
        _save(data_dir, reg)


def unregister(data_dir, kind, key):
    with LOCK:
        reg = _load(data_dir)
        if (reg.get(kind) or {}).pop(key, None) is not None:
            _save(data_dir, reg)


def new_place(data_dir, kind, key, name):
    """Make and register a new folder for a project, named after it."""
    with LOCK:
        d = unique_dir(folder(data_dir, kind), safe_name(name))
        os.makedirs(d)
        register(data_dir, kind, key, d)
        return d


def rename_place(data_dir, kind, key, name):
    """Rename a project's folder after the project, when it sits in the kind's folder. Returns the new path."""
    with LOCK:
        cur = place(data_dir, kind, key)
        if not cur or not os.path.isdir(cur) or os.path.dirname(cur) != folder(data_dir, kind, make=False):
            return cur
        want = safe_name(name)
        if os.path.basename(cur) == want:
            return cur
        new = unique_dir(os.path.dirname(cur), want)
        try:
            os.rename(cur, new)
        except OSError:
            return cur
        register(data_dir, kind, key, new)
        return new


def trash(path):
    """Put a folder in the Trash (macOS), else delete it."""
    if not os.path.exists(path):
        return
    bin_ = os.path.expanduser("~/.Trash")
    if os.path.isdir(bin_):
        try:
            shutil.move(path, unique(os.path.join(bin_, os.path.basename(path)), os.path.isfile(path)))
            return
        except OSError:
            pass
    shutil.rmtree(path, ignore_errors=True)


# ---------------------------------------------------------------- moving locations
def _inside(a, b):
    a, b = os.path.realpath(a), os.path.realpath(b)
    return a == b or a.startswith(b + os.sep)


def _move_tree(src, dst, log):
    """Move every entry of folder src into dst; a name already used in dst gets a number. Returns how many moved."""
    if not os.path.isdir(src):
        return 0
    os.makedirs(dst, exist_ok=True)
    n = 0
    for name in os.listdir(src):
        if name == MANIFEST:
            continue
        s = os.path.join(src, name)
        d = unique(os.path.join(dst, name), os.path.isfile(s))
        shutil.move(s, d)
        n += 1
        if os.path.basename(d) != name:
            log("Your files: %s was moved as %s (the name was taken)" % (s, d))
    return n


def set_locations(con, data_dir, root=None, kinds=None, log=print):
    """Change the main folder and/or kinds' folders ({kind: path, or "" to put it back in the main folder}). Write
    projects, desk PDFs and research folders move to the new place; copies are written afresh there (the old copies
    are left where they were)."""
    if web(data_dir):
        raise ValueError("The web version keeps its files in the browser.")
    kinds = kinds or {}
    before = {k: folder(data_dir, k, make=False) for k in KINDS}
    s = dict(_conf(data_dir))
    if root is not None:
        root = _expand(root) if str(root).strip() else _expand(DEFAULT_ROOT)
        if _inside(root, data_dir):
            raise ValueError("Choose a folder outside the desk's own hidden folder.")
        s["root"] = root
        s.pop("note", None)
    own = dict(s.get("kinds") or {})
    for k, p in kinds.items():
        if k not in KINDS:
            raise ValueError("No such kind of file: %r" % k)
        if str(p or "").strip():
            p = _expand(p)
            if _inside(p, data_dir):
                raise ValueError("Choose a folder outside the desk's own hidden folder.")
            own[k] = p
        else:
            own.pop(k, None)
    s["kinds"] = own
    after = dict(before)
    for k in KINDS:  # what the new settings would give, before writing them
        p = own.get(k)
        after[k] = _expand(p) if p else os.path.join(_expand(s.get("root") or DEFAULT_ROOT), KINDS[k][0])
        if KINDS[k][2] == "real" and after[k] != before[k] and _inside(after[k], before[k]):
            raise ValueError("%s: choose a folder that is not inside the one they are in now." % KINDS[k][1])
    with LOCK:
        _write_storage(data_dir, s)
        moved = {}
        for k in KINDS:
            if KINDS[k][2] == "real" and os.path.realpath(after[k]) != os.path.realpath(before[k]):
                moved[k] = _move_tree(before[k], after[k], log)
                if moved[k]:
                    log("Your files: moved %d item(s) of %s from %s to %s" % (moved[k], KINDS[k][1], before[k], after[k]))
                try:
                    os.rmdir(before[k])  # only if it is now empty
                except OSError:
                    pass
        STATE["sig"] = {}
    return moved


def overview(data_dir):
    s = _conf(data_dir)
    own = s.get("kinds") or {}
    return {"web": web(data_dir), "root": main_folder(data_dir), "custom_root": main_folder(data_dir) != _expand(DEFAULT_ROOT),
            "default_root": _expand(DEFAULT_ROOT), "copies": copies_on(data_dir), "note": s.get("note", ""),
            "kinds": [{"key": k, "label": v[1], "what": v[2], "path": folder(data_dir, k, make=False),
                       "custom": bool(own.get(k)), "sub": v[0]} for k, v in KINDS.items()],
            "copied": STATE["copied"], "backup": STATE["backup"] or _last_backup(data_dir),
            "skipped": STATE["skipped"], "error": STATE["error"]}


# ---------------------------------------------------------------- moving old desks into the folders
def adopt(con, data_dir, log=print):
    """Once: move Write projects, research folders and the desk's PDFs from the hidden folder into the main folder."""
    reg = _load(data_dir)
    if reg.get("adopted"):
        return
    moved = 0
    old = os.path.join(data_dir, "papers")
    for r in con.execute("SELECT id, name FROM tex_projects"):
        src = os.path.join(old, r["id"])
        if place(data_dir, "write", r["id"]) or not os.path.isdir(src):
            continue
        dst = unique_dir(folder(data_dir, "write"), safe_name(r["name"]))
        shutil.move(src, dst)
        register(data_dir, "write", r["id"], dst)
        log("Your files: Write project %r moved to %s" % (r["name"], dst))
        moved += 1
    old = os.path.join(data_dir, "research")
    for r in con.execute("SELECT id, title FROM rp_projects WHERE COALESCE(folder,'')=''"):
        src = os.path.join(old, r["id"])
        if place(data_dir, "research", r["id"]) or not os.path.isdir(src):
            continue
        dst = unique_dir(folder(data_dir, "research"), safe_name(r["title"]))
        shutil.move(src, dst)
        register(data_dir, "research", r["id"], dst)
        log("Your files: research project %r moved to %s" % (r["title"], dst))
        moved += 1
    old = os.path.join(data_dir, "pdfs")
    lib = folder(data_dir, "library")
    for r in con.execute("SELECT f.paper_id, f.file, p.title, p.authors, p.year FROM pdf_files f LEFT JOIN papers p "
                         "ON p.id=f.paper_id WHERE COALESCE(f.file,'')!=''").fetchall():
        src = os.path.join(old, r["file"])
        if os.path.dirname(r["file"]) or not os.path.isfile(src):
            continue
        dst = unique(os.path.join(lib, paper_label(dict(r)) + ".pdf"))
        shutil.move(src, dst)
        con.execute("UPDATE pdf_files SET file=? WHERE paper_id=?", (os.path.basename(dst), r["paper_id"]))
        moved += 1
    con.commit()
    for d in ("papers", "research", "pdfs"):
        try:
            os.rmdir(os.path.join(data_dir, d))
        except OSError:
            pass
    with LOCK:
        reg = _load(data_dir)
        reg["adopted"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _save(data_dir, reg)
    if moved:
        log("Your files: moved %d project(s) and PDF(s) into %s" % (moved, main_folder(data_dir)))


# ---------------------------------------------------------------- readable copies
def _sha(b):
    return hashlib.sha1(b).hexdigest()


def sync_copies(base, files):
    """Make folder base hold exactly the copies in files ({relative path: bytes}). Only files the desk wrote and
    nobody has changed since are ever replaced or removed; anything else in the folder is left alone. Returns the
    number of copies left as they are because they were edited."""
    man_path = os.path.join(base, MANIFEST)
    try:
        with open(man_path, encoding="utf-8") as f:
            man = json.load(f)
    except (OSError, ValueError):
        man = {}
    os.makedirs(base, exist_ok=True)
    skipped, new_man = 0, {}
    for rel, data in files.items():
        path = os.path.join(base, *rel.split("/"))
        h = _sha(data)
        if os.path.exists(path):
            try:
                with open(path, "rb") as f:
                    cur = _sha(f.read())
            except OSError:
                continue
            if cur == h:
                new_man[rel] = h
                continue
            if man.get(rel) != cur:  # not ours, or edited since we wrote it
                skipped += 1
                if rel in man:
                    new_man[rel] = man[rel]
                continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".rd-tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        new_man[rel] = h
    for rel, h in man.items():  # copies of things removed or renamed in the desk
        if rel in files:
            continue
        path = os.path.join(base, *rel.split("/"))
        try:
            with open(path, "rb") as f:
                if _sha(f.read()) != h:
                    continue
            os.remove(path)
        except OSError:
            continue
        d = os.path.dirname(path)
        while d.startswith(base + os.sep):
            try:
                os.rmdir(d)
            except OSError:
                break
            d = os.path.dirname(d)
    tmp = man_path + ".rd-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(new_man, f, indent=0, sort_keys=True)
    os.replace(tmp, man_path)
    return skipped


class Names:
    """Unique, readable file paths inside one folder set."""

    def __init__(self):
        self.taken = set()

    def __call__(self, *parts, ext=""):
        parts = [safe_name(p) for p in parts if p not in (None, "")]
        rel = "/".join(parts) + ext
        base, n = "/".join(parts), 2
        while rel.lower() in self.taken:
            rel, n = "%s (%d)%s" % (base, n, ext), n + 1
        self.taken.add(rel.lower())
        return rel


def _q(con, sql, args=()):
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except sqlite3.Error:
        return []


def _folders(con, table):
    return {r["id"]: r["name"] for r in _q(con, "SELECT id, name FROM %s" % table)}


def equation_files(con):
    fold = _folders(con, "eq_folders")
    name, out, everything = Names(), {}, []
    rows = _q(con, "SELECT * FROM equations ORDER BY folder, COALESCE(title,''), created")
    for e in rows:
        title = (e.get("title") or "").strip()
        label = title or re.sub(r"\s+", " ", e.get("latex") or "")[:50] or e["id"]
        head = ["%% %s" % title] if title else []
        for k, lab in (("tags", "Tags"), ("source", "Source"), ("source_url", "Link")):
            if (e.get(k) or "").strip():
                head.append("%% %s: %s" % (lab, " ".join(e[k].split())))
        for line in (e.get("notes") or "").strip().splitlines():
            head.append("%% " + line)
        latex = (e.get("latex") or "").strip()
        body = ("\\begin{equation}\n%s\n\\end{equation}" % latex) if e.get("display", 1) else ("$%s$" % latex)
        text = "\n".join(head + [body]) + "\n"
        out[name(fold.get(e.get("folder")) or "", label, ext=".tex")] = text.encode("utf-8")
        everything.append((fold.get(e.get("folder")) or "", text))
    if rows:
        doc = ["\\documentclass{article}", "\\usepackage{amsmath,amssymb,amsfonts,bm}", "\\begin{document}"]
        last = None
        for f, text in everything:
            if f != last:
                doc.append("\\section*{%s}" % re.sub(r"([#$%&_{}])", r"\\\1", f or "Equations"))
                last = f
            doc.append(text)
        doc.append("\\end{document}")
        out["All equations.tex"] = "\n".join(doc).encode("utf-8")
    return out


def note_files(con, data_dir):
    import noteexport  # noqa: PLC0415
    fold = _folders(con, "note_folders")
    name, out = Names(), {}
    for n in _q(con, "SELECT * FROM notes ORDER BY folder, title, created"):
        title = (n.get("title") or "").strip() or "Untitled note"
        rel = name(fold.get(n.get("folder")) or "", title, ext=".md")
        body = n.get("body") or ""
        text = ("# %s\n\n" % title if not body.lstrip().startswith("#") else "") + body
        imgs = noteexport.used_images(data_dir, body)
        if imgs:
            stem = rel[:-3]
            for ref, p in imgs:
                img_rel = "%s images/%s" % (os.path.basename(stem), os.path.basename(p))
                text = text.replace("(%s)" % ref, "(<%s>)" % img_rel)
                with open(p, "rb") as f:
                    out[os.path.dirname(rel) + "/" + img_rel if os.path.dirname(rel) else img_rel] = f.read()
        out[rel] = text.encode("utf-8")
    return out


def logbook_files(con):
    days = {}
    for r in _q(con, "SELECT * FROM research_journal ORDER BY day, at, created"):
        days.setdefault(r.get("day") or (r.get("created") or "")[:10], []).append(r)
    out = {}
    for day, rows in days.items():
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day or ""):
            continue
        lines = ["# " + dt.date.fromisoformat(day).strftime("%A %d %B %Y"), ""]
        for r in rows:
            at = (r.get("at") or "")[11:16] or (r.get("at") or "")[:5]
            lines.append("## %s" % " · ".join(x for x in (at, r.get("kind") or "") if x))
            lines += ["", (r.get("body") or "").strip(), ""]
        out["%s/%s.md" % (day[:4], day)] = "\n".join(lines).encode("utf-8")
    return out


def _md_list(items, key="note"):
    out = []
    for it in items or []:
        if isinstance(it, dict):
            t = (it.get("title") or "").strip()
            body = (it.get(key) or it.get("finding") or "").strip()
            out.append("- " + ("**%s.** " % t if t else "") + body)
        elif it:
            out.append("- %s" % it)
    return out


def summary_files(con, feynman_dir):
    out, name = {}, Names()
    papers = {}
    for r in _q(con, "SELECT f.*, p.title, p.authors, p.year, p.venue, p.url AS paper_url FROM paper_findings f "
                     "LEFT JOIN papers p ON p.id=f.paper_id ORDER BY p.title"):
        try:
            pts = json.loads(r.get("points") or "[]")
        except ValueError:
            pts = []
        lines = ["# %s" % (r.get("title") or r["paper_id"]), ""]
        meta = ", ".join(str(x) for x in (r.get("authors"), r.get("venue"), r.get("year")) if x)
        if meta:
            lines += [meta, ""]
        if r.get("paper_url"):
            lines += [r["paper_url"], ""]
        lines.append("## Findings")
        lines.append("")
        for p in pts if isinstance(pts, list) else []:
            if isinstance(p, dict):
                lines.append("- %s" % (p.get("point") or "").strip())
                if p.get("quote"):
                    lines.append("  > %s" % " ".join(str(p["quote"]).split()))
        lines += ["", "_Made %s%s._" % ((r.get("made") or "")[:10], " with " + r["model"] if r.get("model") else "")]
        out[name("Paper findings", paper_label(r), ext=".md")] = "\n".join(lines).encode("utf-8")
    for r in _q(con, "SELECT * FROM radar_briefings ORDER BY start"):
        try:
            d = json.loads(r.get("data") or "{}")
        except ValueError:
            continue
        titles = {p.get("id"): p for p in d.get("papers") or [] if isinstance(p, dict)}
        lines = ["# Radar briefing, %s %s" % (r.get("period") or "", r.get("start") or "")
                 + (" to %s" % r["end"] if r.get("end") and r["end"] != r.get("start") else ""), ""]
        if d.get("headline"):
            lines += [d["headline"], ""]
        if d.get("highlights"):
            lines += ["## Highlights", ""]
            for h in d["highlights"]:
                if isinstance(h, dict):
                    p = titles.get(h.get("paper")) or {}
                    lines.append("- **%s**: %s" % (p.get("title") or h.get("paper") or "", h.get("finding") or ""))
                    if h.get("why"):
                        lines.append("  %s" % h["why"])
            lines.append("")
        for key, head in (("themes", "Themes"), ("methods", "Methods"), ("connections", "Connections to your work")):
            if d.get(key):
                lines += ["## " + head, ""] + _md_list(d[key]) + [""]
        if titles:
            lines += ["## Papers", ""]
            for p in titles.values():
                lines.append("- %s (%s). %s" % (p.get("title") or "", ", ".join(str(x) for x in (p.get("authors"), p.get("year")) if x),
                                                p.get("url") or ""))
        out[name("Radar briefings", "%s %s" % (r.get("start") or "", r.get("period") or ""), ext=".md")] = "\n".join(lines).encode("utf-8")
    for p in _q(con, "SELECT * FROM rp_projects ORDER BY title"):
        lines = ["# %s" % (p.get("title") or "Research project"), "", "Status: %s" % (p.get("status") or ""), ""]
        for k, head in (("question", "Question"), ("hypothesis", "Hypothesis"), ("summary", "Summary")):
            if (p.get(k) or "").strip():
                lines += ["## " + head, "", p[k].strip(), ""]
        items = _q(con, "SELECT kind, title, body, ref_url FROM rp_items WHERE project=? ORDER BY kind, created", (p["id"],))
        last = None
        for it in items:
            if it["kind"] != last:
                lines += ["## %s" % (it["kind"] or "").capitalize(), ""]
                last = it["kind"]
            lines.append("- %s%s" % (it.get("title") or "", (": " + " ".join((it.get("body") or "").split())[:400]) if it.get("body") else ""))
        out[name("Research projects", p.get("title") or p["id"], ext=".md")] = "\n".join(lines).encode("utf-8")
    rep = os.path.join(feynman_dir, "outputs")
    if os.path.isdir(rep):
        for n in sorted(os.listdir(rep)):
            p = os.path.join(rep, n)
            if n.endswith(".md") and not n.startswith(".") and os.path.isfile(p):
                with open(p, "rb") as f:
                    out[name("Feynman reports", n[:-3], ext=".md")] = f.read()
    return out


def chat_files(feynman_dir):
    try:
        import fychat  # noqa: PLC0415
        sessions = fychat.list_sessions(feynman_dir)
    except Exception:  # noqa: BLE001  (no Feynman, or its sessions cannot be read: no chat copies)
        return {}
    out, name = {}, Names()
    for s in sessions:
        lines = []
        title = " ".join(re.sub(r"[#*_`>\[\]]+", " ", s.get("name") or s.get("title") or "Chat").split()) or "Chat"
        try:
            with open(s["path"], encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if rec.get("type") != "message":
                        continue
                    m = rec.get("message") or {}
                    role = m.get("role")
                    if role not in ("user", "assistant"):
                        continue
                    text = fychat.text_of(m.get("content"))
                    if role == "user":
                        text = fychat.strip_profile(text)
                    if text.strip():
                        lines += ["## %s" % ("You" if role == "user" else "Feynman"), "", text.strip(), ""]
        except OSError:
            continue
        if not lines:
            continue
        day = (s.get("created") or "")[:10] or time.strftime("%Y-%m-%d", time.localtime(s.get("updated") or 0))
        out[name("%s %s" % (day, title[:70]), ext=".md")] = ("# %s\n\n" % title + "\n".join(lines)).encode("utf-8")
    return out


def _signature(con, feynman_dir, kind):
    one = lambda sql: tuple(con.execute(sql).fetchone() or ())  # noqa: E731
    try:
        if kind == "equations":
            return one("SELECT COUNT(*), MAX(updated), MAX(created) FROM equations") + one("SELECT COUNT(*), GROUP_CONCAT(name) FROM eq_folders")
        if kind == "notes":
            return one("SELECT COUNT(*), MAX(updated) FROM notes") + one("SELECT COUNT(*), GROUP_CONCAT(name) FROM note_folders")
        if kind == "logbook":
            return one("SELECT COUNT(*), MAX(updated), MAX(created) FROM research_journal")
        if kind == "summaries":
            rep = os.path.join(feynman_dir, "outputs")
            files = sorted((n, os.path.getmtime(os.path.join(rep, n))) for n in os.listdir(rep)) if os.path.isdir(rep) else []
            return (one("SELECT COUNT(*), MAX(made) FROM paper_findings") + one("SELECT COUNT(*), MAX(created) FROM radar_briefings")
                    + one("SELECT COUNT(*), MAX(updated) FROM rp_projects") + one("SELECT COUNT(*), MAX(updated), MAX(created) FROM rp_items")
                    + (tuple(files),))
        if kind == "chats":
            import fychat  # noqa: PLC0415
            import glob  # noqa: PLC0415
            return tuple(sorted((p, os.path.getmtime(p)) for d in fychat.DIRS.values() for p in glob.glob(os.path.join(d, "*.jsonl"))))
    except (sqlite3.Error, OSError, ImportError):
        return None
    return None


def write_copies(con, data_dir, feynman_dir, force=False, log=print):
    """Rewrite the readable copies of whatever changed since last time."""
    if not copies_on(data_dir):
        return
    skipped = 0
    makers = {"equations": lambda: equation_files(con), "notes": lambda: note_files(con, data_dir),
              "logbook": lambda: logbook_files(con), "summaries": lambda: summary_files(con, feynman_dir),
              "chats": lambda: chat_files(feynman_dir)}
    with LOCK:
        for kind, make in makers.items():
            sig = (_signature(con, feynman_dir, kind), folder(data_dir, kind, make=False))
            if not force and STATE["sig"].get(kind) == sig:
                continue
            try:
                n = sync_copies(folder(data_dir, kind), make())
                skipped += n
                STATE["sig"][kind] = sig
            except (OSError, sqlite3.Error, ValueError) as e:
                STATE["error"] = "%s: %s" % (KINDS[kind][1], e)
                log("Your files: copies of %s failed: %s" % (kind, e))
        STATE["copied"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        if force or skipped:
            STATE["skipped"] = skipped


# ---------------------------------------------------------------- backups
def _last_backup(data_dir):
    try:
        d = folder(data_dir, "backups", make=False)
        names = sorted(n for n in os.listdir(d) if re.fullmatch(r"desk-\d{4}-\d{2}-\d{2}\.sqlite3", n))
    except OSError:
        return None
    return names[-1][5:15] if names else None


def backup(db_path, data_dir, force=False, log=print):
    """A copy of the database in Backups, once a day; the newest 14 are kept."""
    if web(data_dir):
        return None
    d = folder(data_dir, "backups")
    day = time.strftime("%Y-%m-%d")
    dest = os.path.join(d, "desk-%s.sqlite3" % day)
    if os.path.exists(dest) and not force:
        STATE["backup"] = day
        return dest
    tmp = dest + ".part"
    src = sqlite3.connect(db_path)
    try:
        out = sqlite3.connect(tmp)
        with out:
            src.backup(out)
        out.close()
    finally:
        src.close()
    os.replace(tmp, dest)
    STATE["backup"] = day
    olds = sorted(n for n in os.listdir(d) if re.fullmatch(r"desk-\d{4}-\d{2}-\d{2}\.sqlite3", n))
    for n in olds[:-KEEP_BACKUPS]:
        try:
            os.remove(os.path.join(d, n))
        except OSError:
            pass
    log("Your files: database backed up to %s" % dest)
    return dest


def worker(db_factory, db_path, data_dir, feynman_dir, log=print, every=60):
    """The background loop. First, once: settle the main folder and move an older desk's files into it. Then the
    copies every minute when something changed, and the daily backup."""
    if not web(data_dir):
        try:
            settle(data_dir, log)
            con = db_factory()
            try:
                adopt(con, data_dir, log)
            finally:
                con.close()
        except Exception as e:  # noqa: BLE001  (tried again at the next start)
            STATE["error"] = "Moving your files into %s: %s" % (main_folder(data_dir), e)
            log("Your files: could not move the files into your folder yet: %s" % e)
    while True:
        try:
            con = db_factory()
            try:
                write_copies(con, data_dir, feynman_dir, log=log)
            finally:
                con.close()
            backup(db_path, data_dir, log=log)
        except Exception as e:  # noqa: BLE001  (never let the loop die)
            STATE["error"] = str(e)
            log("Your files: %s" % e)
        time.sleep(every)
