"""PDF reader: a library paper's PDF, its highlights and notes, and its references.

The PDF is the paper's open copy (arXiv first, then the open-access copies OpenAlex lists, the same order as the
citation checker), fetched once and kept in the Library PDFs folder (Settings -> Your files). A paper with no open copy can be given a PDF
from your computer. Paywalled publisher pages are never fetched. Highlights are stored as rectangles in page
fractions, so they sit in the right place at any zoom. References come from OpenAlex, with the papers already in your
library marked. No AI anywhere.
"""
import base64
import hashlib
import io
import json
import logging
import os
import re
import time
import urllib.parse

import checks
import eqlinks
import library
import notes as notes_mod
import research
import storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS pdf_files(paper_id TEXT PRIMARY KEY, file TEXT, source TEXT, url TEXT, fetched TEXT, error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS pdf_notes(id TEXT PRIMARY KEY, paper_id TEXT NOT NULL, page INTEGER, color TEXT DEFAULT 'yellow',
  rects TEXT DEFAULT '[]', quote TEXT DEFAULT '', note TEXT DEFAULT '', created TEXT, updated TEXT);
CREATE INDEX IF NOT EXISTS pdf_notes_p ON pdf_notes(paper_id, page);
CREATE TABLE IF NOT EXISTS hl_links(hl_id TEXT NOT NULL, kind TEXT NOT NULL, target TEXT NOT NULL, created TEXT,
  PRIMARY KEY(hl_id, kind, target));
"""
COLORS = ("yellow", "green", "blue", "pink")
MAX_UPLOAD = 80 * 1024 * 1024


def init(con):
    con.executescript(SCHEMA)
    have = [r[1] for r in con.execute("PRAGMA table_info(pdf_files)")]
    for col in ("origin", "sha"):  # a PDF opened from the computer: where it was, and its fingerprint
        if col not in have:
            con.execute("ALTER TABLE pdf_files ADD COLUMN %s TEXT DEFAULT ''" % col)
    con.commit()


def _folder(data_dir):
    """The Library PDFs folder (Settings -> Your files)."""
    return storage.folder(data_dir, "library")


def _file_for(con, data_dir, pid):
    """The file name the paper's PDF is saved under: the one it already has, else 'Author Year - Title.pdf'."""
    r = con.execute("SELECT file FROM pdf_files WHERE paper_id=?", (pid,)).fetchone()
    if r and r["file"] and os.path.isfile(os.path.join(_folder(data_dir), r["file"])):
        return r["file"]
    p = con.execute("SELECT title, authors, year FROM papers WHERE id=?", (pid,)).fetchone()
    name = storage.paper_label(dict(p)) if p else hashlib.sha1(pid.encode()).hexdigest()[:20]
    return os.path.basename(storage.unique(os.path.join(_folder(data_dir), name + ".pdf")))


def _paper(con, pid):
    r = con.execute("SELECT id,title,authors,year,venue,url,doi FROM papers WHERE id=?", (pid,)).fetchone()
    if not r:
        raise ValueError("No such paper.")
    return dict(r)


def _queued(con, pid):
    try:
        return bool(con.execute("SELECT 1 FROM reading_queue WHERE paper_id=?", (pid,)).fetchone())
    except Exception:  # noqa: BLE001  (before the inbox tables exist)
        return False


def path_of(con, data_dir, pid):
    """The paper's PDF: the desk's copy, else the file in your folder it was imported from (read where it is)."""
    r = con.execute("SELECT file, origin, source FROM pdf_files WHERE paper_id=?", (pid,)).fetchone()
    if r and r["file"]:
        for d in (_folder(data_dir), os.path.join(data_dir, "pdfs")):  # pdfs/: where the desk kept them before 0.58
            p = os.path.join(d, r["file"])
            if os.path.exists(p):
                return p
    if r and not r["file"] and r["origin"] and r["source"] == "your folder" and os.path.isfile(r["origin"]):
        return r["origin"]
    return None


def state(con, data_dir, pid, now, fetch=True):
    """Where the paper's PDF stands, fetching its open copy the first time: {ok, source, url, tried, paper}."""
    p = _paper(con, pid)
    row = con.execute("SELECT * FROM pdf_files WHERE paper_id=?", (pid,)).fetchone()
    if path_of(con, data_dir, pid):
        return {"ok": True, "source": row["source"], "url": row["url"], "paper": p, "queued": _queued(con, pid)}
    if row and not fetch:
        return {"ok": False, "tried": json.loads(row["error"] or "[]"), "paper": p}
    doi = library.doi_of(pid, p.get("doi"))
    aid = eqlinks.arxiv_id(p)
    urls, tried = (["https://arxiv.org/pdf/" + aid] if aid else []), []
    if doi and not doi.lower().startswith("10.48550/"):
        try:
            urls += checks._openalex(con, doi).get("pdfs", [])
        except RuntimeError as e:
            tried.append("OpenAlex: %s" % e)
    for url in list(dict.fromkeys(urls))[:5]:
        host = urllib.parse.urlsplit(url).netloc
        try:
            data, _ = checks._get(url, accept="application/pdf", timeout=60, binary=True, limit=MAX_UPLOAD)
        except Exception as e:  # noqa: BLE001  (one copy failing must not stop the next)
            tried.append("%s: %s" % (host, e))
            continue
        if not data.startswith(b"%PDF"):
            tried.append("%s: not a PDF (the publisher may require a browser)" % host)
            continue
        fname = _file_for(con, data_dir, pid)
        with open(os.path.join(_folder(data_dir), fname), "wb") as f:
            f.write(data)
        src = "arXiv" if "arxiv.org" in url else host
        con.execute("INSERT OR REPLACE INTO pdf_files(paper_id,file,source,url,fetched,error) VALUES(?,?,?,?,?,?)", (pid, fname, src, url, now(), ""))
        con.commit()
        return {"ok": True, "source": src, "url": url, "paper": p, "queued": _queued(con, pid)}
    if not urls:
        tried.append("No arXiv copy and no open-access copy is listed for it.")
    con.execute("INSERT OR REPLACE INTO pdf_files(paper_id,file,source,url,fetched,error) VALUES(?,?,?,?,?,?)", (pid, "", "", "", now(), json.dumps(tried)))
    con.commit()
    return {"ok": False, "tried": tried, "paper": p, "queued": _queued(con, pid)}


def upload(con, data_dir, pid, b64, now):
    """A PDF the user adds for a paper (one with no open copy, or a version they prefer)."""
    _paper(con, pid)
    data = base64.b64decode(str(b64 or "").split(",", 1)[-1])
    if len(data) > MAX_UPLOAD:
        raise ValueError("That PDF is larger than 80 MB.")
    if not data.startswith(b"%PDF"):
        raise ValueError("That file is not a PDF.")
    fname = _file_for(con, data_dir, pid)
    with open(os.path.join(_folder(data_dir), fname), "wb") as f:
        f.write(data)
    con.execute("INSERT OR REPLACE INTO pdf_files(paper_id,file,source,url,fetched,error,sha) VALUES(?,?,?,?,?,?,?)",
                (pid, fname, "your file", "", now(), "", hashlib.sha1(data).hexdigest()))
    con.commit()


# ---------------------------------------------------------------- PDFs from the computer
def _first_pages(data):
    """Text of the first two pages and the PDF's own title, author and date."""
    import pypdf  # installed with the app
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    r = pypdf.PdfReader(io.BytesIO(data))
    text = "\n".join((p.extract_text() or "") for p in r.pages[:2])
    meta = r.metadata or {}
    return text, {"title": str(meta.get("/Title") or "").strip(), "author": str(meta.get("/Author") or "").strip(),
                  "date": str(meta.get("/CreationDate") or "")}


def _words(t):
    return [w for w in re.findall(r"[a-z]{4,}", (t or "").lower())]


def identify(con, data, filename, now):
    """Which paper a PDF is: an arXiv id or DOI on its first pages, looked up and accepted only when the record's title
    is on those pages; otherwise a paper of its own, named from the PDF. Returns the paper id."""
    try:
        text, meta = _first_pages(data)
    except Exception:  # noqa: BLE001  (an odd PDF can still be read by PDF.js)
        text, meta = "", {"title": "", "author": "", "date": ""}
    words = set(_words(text))
    refs = ["arXiv:" + m for m in re.findall(r"arXiv:\s*((?:\d{4}\.\d{4,5})|(?:[a-z\-]+(?:\.[A-Z]{2})?/\d{7}))", text, re.I)[:1]]
    doi = checks.norm_doi(text)
    refs += [doi] if doi else []
    for ref in refs:
        try:
            m = library.resolve(ref)
        except Exception:  # noqa: BLE001  (offline, or the id is not known: name it from the PDF instead)
            continue
        tw = _words(m.get("title"))
        if tw and sum(w in words for w in tw) >= 0.6 * len(tw):  # the record is this PDF, not a paper it cites
            return library.add(con, ref, now=now())["id"]
    sha = hashlib.sha1(data).hexdigest()
    pid = "pdf:" + sha[:12]
    if not con.execute("SELECT 1 FROM papers WHERE id=?", (pid,)).fetchone():
        title = meta["title"] if len(meta["title"]) > 8 and not re.match(r"(microsoft word|untitled|\S+\.(docx?|tex|pdf)$)", meta["title"], re.I) else ""
        if not title:
            lines = [l.strip() for l in text.splitlines() if 15 <= len(l.strip()) <= 200 and not re.search(r"arxiv|doi|journal|vol\.|©|copyright|http", l, re.I)]
            title = lines[0] if lines else re.sub(r"[_-]+", " ", os.path.splitext(filename or "Untitled PDF")[0])
        year = (re.search(r"(19|20)\d\d", meta["date"]) or re.search(r"\b(19|20)\d\d\b", text) or [""])[0]
        con.execute("""INSERT INTO papers(id,title,authors,year,venue,url,abstract,source,list,kind,why,status,vote,added,ord,in_library,tags,notes,lib_added,doi)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (pid, title[:300], meta["author"][:300], year, "", "", "", "pdf", "library", "library", "", "unread", 0, now(),
                     time.time(), 1, "", "", now(), ""))
    return pid


def open_file(con, data_dir, now, path=None, data=None, name=""):
    """Open a PDF from this computer in the reader: from a path (Finder's Open With, the Downloads list) or the
    file's bytes (a file chosen or dropped in a page). The paper it is goes into the library with the PDF attached;
    a PDF opened before goes straight back to its paper. Returns the paper id."""
    if path:
        path = os.path.abspath(os.path.expanduser(path))
        if not path.lower().endswith(".pdf") or not os.path.isfile(path):
            raise ValueError("Not a PDF file.")
        if os.path.getsize(path) > MAX_UPLOAD:
            raise ValueError("That PDF is larger than 80 MB.")
        with open(path, "rb") as f:
            data = f.read()
        name = os.path.basename(path)
    else:
        data = base64.b64decode(str(data or "").split(",", 1)[-1])
        if len(data) > MAX_UPLOAD:
            raise ValueError("That PDF is larger than 80 MB.")
    if not data.startswith(b"%PDF"):
        raise ValueError("That file is not a PDF.")
    sha = hashlib.sha1(data).hexdigest()
    seen = con.execute("SELECT paper_id FROM pdf_files WHERE sha=? AND file!=''", (sha,)).fetchone()
    if seen and path_of(con, data_dir, seen[0]):
        if path:
            con.execute("UPDATE pdf_files SET origin=? WHERE paper_id=?", (path, seen[0]))
            con.commit()
        return seen[0]
    pid = identify(con, data, name, now)
    con.execute("UPDATE papers SET in_library=1, lib_added=COALESCE(lib_added, ?) WHERE id=?", (now(), pid))
    if not path_of(con, data_dir, pid):  # a paper that already has its PDF keeps it, so its highlights stay in place
        fname = _file_for(con, data_dir, pid)
        with open(os.path.join(_folder(data_dir), fname), "wb") as f:
            f.write(data)
        con.execute("INSERT OR REPLACE INTO pdf_files(paper_id,file,source,url,fetched,error,origin,sha) VALUES(?,?,?,?,?,?,?,?)",
                    (pid, fname, "your file", "", now(), "", path or "", sha))
    elif path:
        con.execute("UPDATE pdf_files SET origin=COALESCE(NULLIF(origin,''), ?) WHERE paper_id=?", (path, pid))
    con.commit()
    return pid


def folders(cfg):
    return [f for f in (cfg.get("reader_folders") or ["~/Downloads"]) if isinstance(f, str)][:8]


def local_pdfs(con, cfg, limit=300):
    """The newest PDFs in the folders you read from (Downloads by default) and the folders inside them, with the paper
    each was opened or imported as."""
    out = []
    for folder in folders(cfg):
        d = os.path.expanduser(folder)
        for root, dirs, files in os.walk(d):  # and every folder inside it
            dirs[:] = [x for x in dirs if not x.startswith(".") and x != "__MACOSX"]
            for n in files:
                if n.lower().endswith(".pdf") and not n.startswith("."):
                    p = os.path.join(root, n)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    out.append({"name": n, "path": p, "folder": folder, "sub": os.path.relpath(root, d) if root != d else "",
                                "size": st.st_size, "mtime": st.st_mtime})
    out.sort(key=lambda x: -x["mtime"])
    out = out[:limit]
    opened = {r["origin"]: r for r in con.execute("SELECT f.origin, p.id, p.title FROM pdf_files f JOIN papers p ON p.id=f.paper_id WHERE f.origin!=''")}
    try:  # files brought in by a folder import, supplementary ones and second copies included
        for r in con.execute("SELECT f.path AS origin, p.id, p.title FROM pdf_import_files f JOIN papers p ON p.id=f.paper_id"):
            opened.setdefault(r["origin"], r)
    except Exception:  # noqa: BLE001  (before the import tables exist)
        pass
    for x in out:
        r = opened.get(x["path"])
        x["paper"], x["title"] = (r["id"], r["title"]) if r else ("", "")
    return {"folders": folders(cfg), "files": out}


# ---------------------------------------------------------------- highlights and notes
def notes(con, pid):
    """A paper's highlights, each with where it was sent: the notes and Research project items made from it."""
    out = [dict(r, rects=json.loads(r["rects"] or "[]"), links=[]) for r in
           con.execute("SELECT * FROM pdf_notes WHERE paper_id=? ORDER BY page, created", (pid,))]
    by = {h["id"]: h for h in out}
    for l in con.execute("SELECT * FROM hl_links WHERE hl_id IN (%s)" % ",".join("?" * len(by)), list(by)) if by else []:
        if l["kind"] == "note":
            n = con.execute("SELECT id, title FROM notes WHERE id=?", (l["target"],)).fetchone()
            if n:
                by[l["hl_id"]]["links"].append({"kind": "note", "id": n["id"], "title": n["title"] or "Untitled note"})
        else:
            i = con.execute("SELECT i.id, i.kind, i.title, p.id AS pid, p.title AS ptitle FROM rp_items i JOIN rp_projects p ON p.id=i.project "
                            "WHERE i.id=?", (l["target"],)).fetchone()
            if i:
                by[l["hl_id"]]["links"].append({"kind": "item", "id": i["id"], "project": i["pid"], "title": i["ptitle"],
                                                "as": research.KINDS.get(i["kind"], "Item")})
    return out


def _cite(p):
    first = re.split(r",| and ", p.get("authors") or "")[0].strip()
    surname = first.split()[-1] if first else ""
    many = bool(re.search(r",| and ", p.get("authors") or ""))
    return (surname + (" et al." if many else "")).strip() + ((", " + str(p["year"])) if p.get("year") else "") or (p.get("title") or "")[:60]


def _block(h, p):
    """A highlight as Markdown: the passage, a link back to it in the reader, then your note on it."""
    link = "/reader?paper=%s&hl=%s" % (urllib.parse.quote(h["paper_id"], safe=""), h["id"])
    quote = "\n> ".join((h["quote"] or "").splitlines()) or "(highlight)"
    out = "> %s\n>\n> [%s, p. %d](%s)" % (quote, _cite(p), h["page"], link)
    return out + ("\n\n" + h["note"].strip() if (h["note"] or "").strip() else ""), link


def send(con, body, now):
    """Send highlights to Notes or to a Research project, each keeping a link back to its passage.
    to=note: one highlight (id) or all of a paper's (paper, all=true) into a new note, or appended to note_id.
    to=project: one highlight into a project as an item of the kind chosen (claim, result, method…)."""
    to = body.get("to")
    if body.get("all"):
        hs = [dict(r) for r in con.execute("SELECT * FROM pdf_notes WHERE paper_id=? ORDER BY page, created", (str(body.get("paper") or ""),))]
        if not hs:
            raise ValueError("This paper has no highlights yet.")
    else:
        r = con.execute("SELECT * FROM pdf_notes WHERE id=?", (str(body.get("id") or ""),)).fetchone()
        if not r:
            raise ValueError("No such highlight.")
        hs = [dict(r)]
    p = _paper(con, hs[0]["paper_id"])
    if to == "note":
        blocks = [_block(h, p)[0] for h in hs]
        nid = str(body.get("note_id") or "")
        if nid:
            old = con.execute("SELECT body FROM notes WHERE id=?", (nid,)).fetchone()
            if not old:
                raise ValueError("No such note.")
            note = notes_mod.save(con, {"id": nid, "body": (old["body"].rstrip() + "\n\n" if old["body"].strip() else "") + "\n\n".join(blocks)}, now())
        else:
            title = ("Notes on " + (p["title"] or "a paper")) if len(hs) > 1 else \
                    ((hs[0]["note"] or "").strip().splitlines() or ["From " + _cite(p)])[0][:200]
            head = "From **%s** (%s).\n\n" % (p["title"] or "a paper", _cite(p))
            note = notes_mod.save(con, {"title": title, "body": head + "\n\n".join(blocks)}, now())
        for h in hs:
            con.execute("INSERT OR IGNORE INTO hl_links VALUES(?,?,?,?)", (h["id"], "note", note["id"], now()))
        con.commit()
        return {"ok": True, "note": {"id": note["id"], "title": note["title"]}}
    if to == "project":
        h = hs[0]
        block, link = _block(h, p)
        kind = body.get("kind") if body.get("kind") in research.KINDS else "claim"
        title = ((h["note"] or "").strip().splitlines() or [h["quote"] or "Highlight"])[0][:300]
        iid = research.save_item(con, {"project": str(body.get("project") or ""), "kind": kind, "title": title, "body": block,
                                       "ref_url": link, "ref_where": "%s, p. %d" % (_cite(p), h["page"])}, now())
        con.execute("INSERT OR IGNORE INTO hl_links VALUES(?,?,?,?)", (h["id"], "item", iid, now()))
        con.commit()
        return {"ok": True, "item": iid}
    raise ValueError("Send it to a note or a project.")


def save_note(con, body, now):
    nid = str(body.get("id") or "")
    color = body.get("color") if body.get("color") in COLORS else None
    if nid:
        old = con.execute("SELECT * FROM pdf_notes WHERE id=?", (nid,)).fetchone()
        if not old:
            raise ValueError("No such highlight.")
        con.execute("UPDATE pdf_notes SET color=?, note=?, updated=? WHERE id=?",
                    (color or old["color"], str(body.get("note", old["note"]) or "")[:20000], now(), nid))
    else:
        pid = str(body.get("paper") or "")
        _paper(con, pid)
        rects = [[round(float(x), 5) for x in r[:4]] for r in (body.get("rects") or [])[:200] if len(r) >= 4]
        nid = "hl-" + os.urandom(5).hex()
        con.execute("INSERT INTO pdf_notes VALUES(?,?,?,?,?,?,?,?,?)",
                    (nid, pid, int(body.get("page") or 1), color or "yellow", json.dumps(rects), str(body.get("quote") or "")[:5000],
                     str(body.get("note") or "")[:20000], now(), now()))
    con.commit()
    return dict(con.execute("SELECT * FROM pdf_notes WHERE id=?", (nid,)).fetchone())


def delete_note(con, nid):
    con.execute("DELETE FROM pdf_notes WHERE id=?", (nid,))
    con.execute("DELETE FROM hl_links WHERE hl_id=?", (nid,))  # the notes and items made from it stay
    con.commit()


def markdown(con, pid):
    p = _paper(con, pid)
    out = ["# Notes on " + (p["title"] or pid), "", "%s%s" % (p["authors"] or "", (", " + p["year"]) if p.get("year") else ""), ""]
    for n in notes(con, pid):
        if n["quote"]:
            out.append("> " + n["quote"].replace("\n", " ") + " (p. %d)" % n["page"])
        if n["note"]:
            out += ["", n["note"]]
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- references (OpenAlex)
def references(con, pid):
    """The papers this one cites, from OpenAlex, oldest first, with those in your library marked."""
    p = _paper(con, pid)

    def fetch():
        r = con.execute("SELECT refs FROM refs WHERE paper_id=?", (pid,)).fetchone()
        ids = [x[3:] for x in json.loads(r[0] or "[]")] if r else []
        if not ids:
            w = library.openalex_lookup(p) or {}
            ids = [u.rsplit("/", 1)[-1] for u in w.get("referenced_works") or []]
        out = []
        for i in range(0, min(len(ids), 400), 50):
            raw = library.get("https://api.openalex.org/works?" + urllib.parse.urlencode(
                {"filter": "openalex:" + "|".join(ids[i:i + 50]), "per-page": 50,
                 "select": "id,title,publication_year,doi,authorships,primary_location"}))
            for w in (json.loads(raw).get("results") or []) if raw else []:
                out.append({"oa": w["id"].rsplit("/", 1)[-1], "title": w.get("title") or "", "year": w.get("publication_year"),
                            "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
                            "authors": ", ".join(a["author"]["display_name"] for a in (w.get("authorships") or [])[:3] if a.get("author"))
                                       + (" et al." if len(w.get("authorships") or []) > 3 else ""),
                            "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""})
        return sorted(out, key=lambda x: (x["year"] or 9999, x["title"]))
    refs = checks._cached(con, "reader-refs:" + pid, fetch, ttl=30 * 86400)
    mine, by_oa = {}, {}
    for r in con.execute("SELECT id,doi FROM papers WHERE %s" % library.IN_LIBRARY):
        if r["doi"]:
            mine[r["doi"].lower()] = r["id"]
        mine[library.norm_id(r["id"])] = r["id"]
    for r in con.execute("SELECT paper_id, self_ids FROM refs"):
        for sid in json.loads(r["self_ids"] or "[]"):
            by_oa[sid] = r["paper_id"]
    for x in refs:
        x["library"] = by_oa.get("oa:" + x["oa"]) or mine.get((x["doi"] or "").lower()) or mine.get("doi:" + (x["doi"] or "").lower()) or ""
    return refs
