"""Importing a folder of PDFs (and every folder inside it) into the library, carefully.

Each PDF gets one decision, with how it was made, kept for review:
- paper:     identified as a published paper. By evidence first: a DOI or arXiv id in the PDF (text or metadata), whose
             record (Crossref, arXiv) is accepted only when its title is on the PDF's first pages; else a Crossref title
             search, accepted only when the title and the first author's surname are both on those pages.
- si:        supplementary material (by its file name: SI, ESM, MOESM, mmc, supp…; or its first page: "Supplementary
             Information for…", Fig. S1). Attached to its main paper, never a paper of its own: the paper its DOI or
             title names, else the paper beside it in the same folder with the closest file name.
- duplicate: the same file again, or another file of a paper already imported (an accepted manuscript and the
             journal PDF are one paper).
- unknown:   nothing above identified it. Then the AI may help, carefully: it reads the first page and returns the
             title and authors it sees; that is looked up in Crossref and accepted only on the same checks as above. It
             never supplies a DOI itself. Your PDFs count as private text: they go to a local model unless you allowed
             online models for private data (Settings → Private files). Still unknown: kept as a paper of its own, named from
             the PDF, and listed under "Needs your check".
- skipped:   not a PDF that can be read, or too large.
PDFs stay where they are (nothing is copied); the reader opens them from your folder."""
import difflib
import hashlib
import io
import json
import logging
import os
import re
import threading
import time
import urllib.parse

import checks
import library

SCHEMA = """
CREATE TABLE IF NOT EXISTS pdf_imports(id TEXT PRIMARY KEY, root TEXT, started TEXT, finished TEXT, status TEXT,
  total INTEGER DEFAULT 0, done INTEGER DEFAULT 0, error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS pdf_import_files(import_id TEXT, path TEXT, sha TEXT, size INTEGER, pages INTEGER,
  status TEXT, paper_id TEXT DEFAULT '', si_of TEXT DEFAULT '', how TEXT DEFAULT '', confidence TEXT DEFAULT '',
  reason TEXT DEFAULT '', title TEXT DEFAULT '', checked TEXT DEFAULT '', PRIMARY KEY(import_id, path));
CREATE TABLE IF NOT EXISTS pdf_supp(paper_id TEXT, sha TEXT, path TEXT, label TEXT DEFAULT '', added TEXT,
  PRIMARY KEY(paper_id, sha));
"""
MAX_FILES, MAX_SIZE = 5000, 200 * 1024 * 1024
PAPERISH = {"journal-article", "proceedings-article", "book", "monograph", "edited-book", "reference-book", "book-chapter",
            "posted-content", "report", "dissertation", "book-section", "book-part"}
STATE = {"running": False, "id": "", "done": 0, "total": 0, "current": "", "error": ""}
WATCH = {"every": 15 * 60, "last": "", "added": 0, "error": ""}  # folders you imported, checked for new PDFs
SETTLE = 120  # a PDF changed in the last two minutes may still be downloading or copying: next time
SI_NAME = re.compile(r"(^|[^a-z])(si|esi|sm|supp|suppl|supplement(ary|al)?|supporting|moesm\d*|mmc\d+|sapp|appendix|"
                     r"extended[ _-]?data|movie[ _-]?captions?|video[ _-]?captions?|s\d{1,2})([^a-z]|$)", re.I)
SI_TEXT = re.compile(r"supplementary\s+(information|material|materials|text|note|methods|data)|supplemental\s+material|"
                     r"supporting\s+information|electronic\s+supplementary|extended\s+data|"
                     r"supplementary\s+figures?|\bfig(ure)?\.?\s*s\d", re.I)
ASK = """Below is the start of a PDF found in a researcher's folder of papers. Say what it is, using ONLY what is written
in it. Do not guess a DOI and do not use outside knowledge.

File: {name}
Folder: {folder}
Text of its first pages:
---
{text}
---
Return JSON: {{"kind": "paper" | "si" | "thesis" | "book" | "chapter" | "slides" | "notes" | "other",
"title": "the title as printed (for supplementary material: the title of the main paper it supplements)",
"first_author": "surname of the first author as printed, or empty", "year": "year as printed, or empty"}}"""


def init(con):
    con.executescript(SCHEMA)
    if not STATE["running"]:  # at start-up: an import cut off by a restart (its remaining files come in at the next check)
        con.execute("UPDATE pdf_imports SET status='failed', finished=started, error='Interrupted: the desk restarted. "
                    "The files not yet read are imported at the next folder check.' WHERE status='running'")
    con.commit()


def _words(t):
    return re.findall(r"[a-z]{4,}", (t or "").lower())


def _title_on(title, text):
    tw = _words(title)
    words = set(_words(text))
    if bool(tw) and sum(w in words for w in tw) >= max(2, 0.6 * len(tw)):
        return True
    glued = re.sub(r"[^a-z0-9]", "", (title or "").lower())  # PDF text with the spaces lost ("Collectivemotion")
    return len(glued) >= 12 and glued in re.sub(r"[^a-z0-9]", "", (text or "")[:6000].lower())


def _norm(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def read_pdf(path):
    """(text of the first three pages, page count, DOIs and arXiv ids in the PDF's metadata, metadata title)."""
    import pypdf  # installed with the app
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    with open(path, "rb") as f:
        data = f.read()
    r = pypdf.PdfReader(io.BytesIO(data))
    import unicodedata
    text = unicodedata.normalize("NFKC", "\n".join((p.extract_text() or "") for p in r.pages[:3]))  # "ﬂuids" is "fluids"
    meta = r.metadata or {}
    flat = " ".join(str(v) for v in meta.values())
    try:  # XMP (prism:doi, dc:identifier), where publishers put the DOI
        raw = r.trailer["/Root"].get("/Metadata")
        flat += " " + (raw.get_object().get_data().decode("utf-8", "ignore") if raw else "")
    except Exception:  # noqa: BLE001
        pass
    ids = [checks.norm_doi(flat)] if checks.norm_doi(flat) else []
    return text, len(r.pages), ids, str(meta.get("/Title") or "").strip(), data


def is_si(name, text):
    """Supplementary material: titled so at the very top of its first page, or named so with supplementary captions
    in it. A main paper that points to its supplementary material ("see Supplemental Material for…", "SI Appendix,
    Fig. S2") is not one: what counts are captions at the start of a line ("FIG. S1.", "Movie S2:")."""
    stem = os.path.splitext(name)[0]
    top = re.sub(r"\s+", " ", (text or "")[:400]).strip()
    by_name = bool(SI_NAME.search(stem.replace(".", " ")))
    titled = bool(re.match(r"\W*(\S+\s+){0,4}?(supplementary|supplemental|supporting|electronic supplementary)\s+"
                           r"(information|material|materials|text|data|notes?|appendix|figures|methods|movies?|video)", top, re.I))
    captions = len(re.findall(r"(?im)^\s*(fig(ure)?\.?|table|movie|video|supplementary\s+(fig(ure)?|table|movie|video))\s*s?\d+\s*[.:|]",
                              text or "")) if re.search(r"(?i)\b(fig(ure)?\.?|table|movie|video)\s*s\d", text or "") else 0
    titled = titled or bool(re.match(r"\W*(supplementary\s+)?(movie|video)s?\s+(captions?|legends?|descriptions?)\b", top, re.I))
    return titled or (by_name and (captions >= 1 or bool(SI_TEXT.search(top))))


def candidates(text, meta_ids):
    """DOIs and arXiv ids found in the PDF, the likeliest its own first: metadata, then the first page's."""
    out = []
    stamp = re.search(r"arXiv:\s*((?:\d{4}\.\d{4,5})|(?:[a-z\-]+(?:\.[A-Z]{2})?/\d{7}))v\d+\s*\[[a-z\-.]+\]", text or "", re.I)
    if stamp:  # arXiv's own stamp in the margin ("arXiv:1412.3952v3 [cond-mat.stat-mech] 16 Dec 2015"): this paper
        out.append("arXiv:" + stamp.group(1))
    out += [d for d in meta_ids if d not in out]
    first = (text or "")[:4000]
    for d in re.findall(r"10\.\d{4,9}/[^\s\"'<>\]\[)(,;]+", first):
        d = d.rstrip(".").lower()
        if d not in out and not re.search(r"\.(png|jpg|gif)$", d):
            out.append(d)
    ax = checks.arxiv_id(first) or (re.search(r"arXiv:\s*((?:\d{4}\.\d{4,5})|(?:[a-z\-]+(?:\.[A-Z]{2})?/\d{7}))", first, re.I) or [None, None])[1]
    if ax:
        out.append("arXiv:" + ax)
    return out[:6]


def name_dois(name):
    """DOIs written into a file name, where / and . cannot appear as such: "doi 10_1063-1_447358" (Anna's Archive and
    similar) -> 10.1063/1.447358, and the form as written."""
    out = []
    for pre, rest in re.findall(r"(?<![\w.])10[._](\d{4,9})[-_/]([^\s/]+?)(?=\s|$)", os.path.splitext(name)[0]):
        for r in (rest.replace("_", "."), rest):
            d = ("10.%s/%s" % (pre, r)).lower().rstrip(".")
            if d not in out:
                out.append(d)
    return out[:4]


def by_name(name):
    """The record a DOI in the file name points to, when its title is in the file name too (for scans with no text)."""
    words = re.sub(r"[_\-]+", " ", os.path.splitext(name)[0])
    for d in name_dois(name):
        try:
            m = library.resolve(d)
        except Exception:  # noqa: BLE001
            continue
        if m and _title_on(m.get("title"), words):
            return d, m
    return None, None


def by_evidence(text, ids):
    """The record a DOI or arXiv id in the PDF points to, when its title is on the PDF's pages."""
    for ref in ids:
        try:
            m = library.resolve(ref)
        except Exception:  # noqa: BLE001  (unknown id, offline)
            continue
        if _title_on(m.get("title"), text):
            return ref, m
    return None, None


def by_title(title, author, text):
    """A Crossref record found by title (and author), accepted only when its title and its first author's surname are
    both on the PDF's pages."""
    if len(_words(title)) < 3:
        return None
    q = (title + " " + (author or ""))[:300]
    raw = library.get("https://api.crossref.org/works?" + urllib.parse.urlencode(
        {"rows": 8, "query.bibliographic": q, "select": "DOI,title,author,issued,type"}), tries=2)
    low = (text or "").lower()
    glued_low = re.sub(r"[^a-z0-9]", "", low)
    for it in (json.loads(raw)["message"]["items"] if raw else []):
        if it.get("type") not in PAPERISH:  # not a dataset, figure, peer review or component that shares the title
            continue
        t = (it.get("title") or [""])[0]
        fam = ((it.get("author") or [{}])[0].get("family") or "").lower()
        a, b = _norm(t), _norm(title)
        ga, gb = a.replace(" ", ""), b.replace(" ", "")
        close = difflib.SequenceMatcher(None, a, b).ratio() >= 0.9 or (len(b) >= 25 and (a.startswith(b) or b.startswith(a))) \
            or (len(gb) >= 12 and ga == gb)
        if close and _title_on(t, text) and fam and (fam in low or fam.replace(" ", "") in glued_low):  # (a title read shortened still matches its start)
            return it["DOI"].lower()
    return None


def _title_guess(text, meta_title, name):
    if len(meta_title) > 8 and not re.match(r"(microsoft word|untitled|\S+\.(docx?|tex|pdf)$|doi:|10\.)", meta_title, re.I):
        return meta_title
    lines = [l.strip() for l in (text or "").splitlines() if 15 <= len(l.strip()) <= 200
             and not re.search(r"arxiv|doi|journal|vol\.|©|copyright|http|received|accepted|published|licen", l, re.I)]
    return lines[0] if lines else re.sub(r"[_-]+", " ", os.path.splitext(name)[0])


def _add(con, ref, tags, now):
    """library.add, but a paper already in the library under another version (its arXiv entry carrying the journal
    DOI, or the journal entry) is that paper, not a second entry."""
    r = str(ref).lower()
    if r.startswith("10."):
        row = con.execute("SELECT id, title FROM papers WHERE lower(id)=? OR lower(doi)=?", ("doi:" + r, r)).fetchone()
        if row:
            con.execute("UPDATE papers SET in_library=1 WHERE id=?", (row["id"],))
            return {"id": row["id"], "title": row["title"]}
    return library.add(con, ref, tags=tags, now=now)


def _local_paper(con, sha, title, text, now):
    pid = "pdf:" + sha[:12]
    if not con.execute("SELECT 1 FROM papers WHERE id=?", (pid,)).fetchone():
        year = (re.search(r"\b(19[5-9]\d|20[0-4]\d)\b", text or "") or [""])[0]
        con.execute("""INSERT INTO papers(id,title,authors,year,venue,url,abstract,source,list,kind,why,status,vote,added,ord,
                       in_library,tags,notes,lib_added,doi) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (pid, title[:300], "", year, "", "", "", "pdf", "library", "library", "", "unread", 0, now, time.time(), 1,
                     "", "", now, ""))
    return pid


def _attach_pdf(con, pid, path, sha, now):
    """The paper's PDF is this file, read from where it is (a paper that has a PDF keeps it)."""
    have = con.execute("SELECT file, origin FROM pdf_files WHERE paper_id=?", (pid,)).fetchone()
    if not have:
        con.execute("INSERT INTO pdf_files(paper_id,file,source,url,fetched,error,origin,sha) VALUES(?,?,?,?,?,?,?,?)",
                    (pid, "", "your folder", "", now, "", path, sha))
    elif not have["file"] and not have["origin"]:
        con.execute("UPDATE pdf_files SET origin=?, sha=?, source='your folder' WHERE paper_id=?", (path, sha, pid))


def _record(con, imp, f, **kw):
    cols = ["import_id", "path", "sha", "size", "pages", "status", "paper_id", "si_of", "how", "confidence", "reason", "title"]
    row = dict({"paper_id": "", "si_of": "", "how": "", "confidence": "", "reason": "", "title": "", "pages": 0, "sha": "", "size": 0},
               import_id=imp, path=f, **kw)
    con.execute("INSERT OR REPLACE INTO pdf_import_files(%s) VALUES(%s)" % (",".join(cols), ",".join("?" * len(cols))),
                [row[c] for c in cols])
    con.commit()


def scan(root):
    out = []
    for d, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x != "__MACOSX")
        for n in sorted(files):
            if n.lower().endswith(".pdf") and not n.startswith("."):
                out.append(os.path.join(d, n))
                if len(out) >= MAX_FILES:
                    return out
    return out


def _begin(db, now, root, files, prefix="imp"):
    if STATE["running"]:
        raise RuntimeError("An import is already running.")
    imp = "%s%d" % (prefix, time.time() * 1000)
    con = db()
    con.execute("INSERT INTO pdf_imports(id,root,started,status,total) VALUES(?,?,?,?,?)", (imp, root, now(), "running", len(files)))
    con.commit()
    con.close()
    STATE.update(running=True, id=imp, done=0, total=len(files), current="", error="")
    return imp


def _finish(db, cfg_fn, ai_fn, now, imp, files, tags):
    con = db()
    try:
        _work(con, cfg_fn(), ai_fn, now, imp, files, tags)
        con.execute("UPDATE pdf_imports SET status='done', finished=?, done=? WHERE id=?", (now(), STATE["done"], imp))
    except Exception as e:  # noqa: BLE001
        STATE["error"] = str(e)[:300]
        con.execute("UPDATE pdf_imports SET status='failed', error=?, finished=? WHERE id=?", (STATE["error"], now(), imp))
    finally:
        con.commit()
        con.close()
        STATE.update(running=False, current="")


def run(db, cfg_fn, ai_fn, now, root, tags=""):
    """Start importing root and every folder inside it, in the background. ai_fn(prompt) -> (json or None, model).
    The folder is then watched: new PDFs put in it are imported on their own (check_folders)."""
    root = os.path.abspath(os.path.expanduser(root))
    if not os.path.isdir(root):
        raise ValueError("That folder does not exist.")
    files = scan(root)
    imp = _begin(db, now, root, files)
    threading.Thread(target=_finish, args=(db, cfg_fn, ai_fn, now, imp, files, tags), daemon=True).start()
    return imp


def watched(con, off=()):
    """The folders you imported (each with the folders inside it) that still exist and that you did not stop watching."""
    off = {os.path.abspath(os.path.expanduser(f)) for f in off}
    roots = sorted({r[0] for r in con.execute("SELECT root FROM pdf_imports WHERE id LIKE 'imp%'")}, key=len)
    out = []
    for root in roots:  # a folder inside another watched one is already covered by it
        if root not in off and os.path.isdir(root) and not any(root.startswith(r + os.sep) for r in out):
            out.append(root)
    return out


def new_files(con, root, now_ts=None):
    """PDFs in root (and the folders inside it) that no import has looked at, left alone while still being written."""
    seen = {r[0] for r in con.execute("SELECT path FROM pdf_import_files")}
    seen |= {r[0] for r in con.execute("SELECT origin FROM pdf_files WHERE origin!=''")}
    now_ts = now_ts or time.time()
    out = []
    for f in scan(root):
        try:
            if f not in seen and now_ts - os.path.getmtime(f) >= SETTLE:
                out.append(f)
        except OSError:
            continue
    return out


def check_folders(db, cfg_fn, ai_fn, now, off=()):
    """Look in every watched folder for PDFs added since; import them (synchronously). Returns {root: [paper ids]}."""
    if STATE["running"]:
        return {}
    con = db()
    try:
        todo = [(r, new_files(con, r)) for r in watched(con, off)]
    finally:
        con.close()
    out = {}
    for root, files in todo:
        if not files:
            continue
        imp = _begin(db, now, root, files, prefix="auto")
        _finish(db, cfg_fn, ai_fn, now, imp, files, "")
        con = db()
        out[root] = [r[0] for r in con.execute("SELECT DISTINCT paper_id FROM pdf_import_files WHERE import_id=? AND paper_id!='' "
                                                "AND status='paper'", (imp,))]
        con.close()
    WATCH.update(last=now(), added=sum(len(v) for v in out.values()), error="")
    return out


def _work(con, cfg, ai_fn, now, imp, files, tags):
    by_sha, sis = {}, []
    known = {r["sha"]: r["paper_id"] for r in con.execute("SELECT sha, paper_id FROM pdf_files WHERE sha!=''")}
    for path in files:
        STATE["current"] = path
        name = os.path.basename(path)
        try:
            size = os.path.getsize(path)
            if size > MAX_SIZE:
                _record(con, imp, path, status="skipped", size=size, reason="Larger than 200 MB.")
                continue
            text, pages, meta_ids, meta_title, data = read_pdf(path)
            sha = hashlib.sha1(data).hexdigest()
        except Exception as e:  # noqa: BLE001
            _record(con, imp, path, status="skipped", reason="Could not be read as a PDF: %s" % str(e)[:150])
            continue
        finally:
            STATE["done"] += 1
            if STATE["done"] % 10 == 0:
                con.execute("UPDATE pdf_imports SET done=? WHERE id=?", (STATE["done"], imp))
                con.commit()
        base = dict(sha=sha, size=size, pages=pages)
        if sha in by_sha:
            _record(con, imp, path, status="duplicate", paper_id=by_sha[sha], how="same file", confidence="high",
                    reason="The same file as %s." % os.path.basename(by_sha.get("path:" + sha, "")), **base)
            continue
        by_sha["path:" + sha] = path
        if sha in known and con.execute("SELECT 1 FROM papers WHERE id=?", (known[sha],)).fetchone():
            by_sha[sha] = known[sha]
            con.execute("UPDATE papers SET in_library=1 WHERE id=?", (known[sha],))
            _record(con, imp, path, status="paper", paper_id=known[sha], how="already on your desk", confidence="high",
                    reason="This PDF was opened on your desk before.", **base)
            continue
        si = is_si(name, text)
        ids = candidates(text, meta_ids)
        ref, m = by_evidence(text, ids)
        how, conf, title = ("DOI or arXiv id in the PDF, title checked", "high", m["title"]) if m else ("", "", "")
        if not m and not si:  # a scan with no text (or none that names it): the DOI written in the file name, if any
            ref, m = by_name(name)
            if m:
                how, conf, title = "DOI in the file name, its title in the file name too", "medium", m["title"]
        if not m and not si:
            guess = _title_guess(text, meta_title, name)
            try:
                d = by_title(guess, "", text)
            except Exception:  # noqa: BLE001
                d = None
            if d:
                ref, how, conf, title = d, "title found in Crossref, title and author checked", "medium", guess
        if not m and si:  # supplementary material naming its paper's title: found in Crossref like a paper
            try:
                d = by_title(_title_guess(re.sub(r"(?is)^.*?(supplementary|supplemental|supporting)\s+\w+\s+(for|to)\s*:?", "", text[:600]), "", "")
                             if re.search(r"(supplementary|supplemental|supporting)\s+\w+\s+(for|to)", text[:600], re.I) else "", "", text)
            except Exception:  # noqa: BLE001
                d = None
            if d:
                ref, how, conf = d, "names its paper's title, found in Crossref and checked", "high"
        ai = None
        if not ref and ai_fn:  # the AI reads the first page; what it says is checked against Crossref and the PDF
            ai, model = ai_fn(ASK.format(name=name, folder=os.path.basename(os.path.dirname(path)), text=text[:3500]))
            if isinstance(ai, dict):
                si = si or ai.get("kind") == "si"
                try:
                    d = by_title(str(ai.get("title") or ""), str(ai.get("first_author") or ""), text)
                except Exception:  # noqa: BLE001
                    d = None
                if d:
                    ref, how, conf, title = d, "read by AI (%s), found in Crossref, title and author checked" % model, "medium", ai.get("title")
                elif ai.get("kind") in ("slides", "notes", "other"):
                    _record(con, imp, path, status="skipped", how="read by AI (%s)" % model, confidence="low",
                            reason="Looks like %s, not a paper. Add it yourself if it is one." % ai["kind"], title=str(ai.get("title") or "")[:300], **base)
                    continue
        if si:
            named = title or (str(ai.get("title") or "") if isinstance(ai, dict) else "")
            sis.append((path, sha, base, ref, named, text, how))
            continue
        if ref:
            try:
                meta = _add(con, ref, tags, now())
            except Exception:  # noqa: BLE001  (the record could not be fetched: named from the PDF below)
                ref, meta = None, None
        if ref and meta:
            pid = meta["id"]
            if pid in by_sha.values():
                _record(con, imp, path, status="duplicate", paper_id=pid, how=how, confidence=conf,
                        reason="Another file of a paper already imported (a preprint or manuscript version?).", title=meta["title"], **base)
                _supp(con, pid, path, sha, "other version", now)
                continue
            by_sha[sha] = pid
            _attach_pdf(con, pid, path, sha, now())
            _record(con, imp, path, status="paper", paper_id=pid, how=how, confidence=conf, title=meta["title"], **base)
        else:
            guess = str((ai or {}).get("title") or "") if isinstance(ai, dict) else ""
            guess = guess or _title_guess(text, meta_title, name)
            pid = _local_paper(con, sha, guess, text, now())
            con.execute("UPDATE papers SET tags=CASE WHEN tags='' THEN ? ELSE tags END WHERE id=?", (tags, pid))
            by_sha[sha] = pid
            _attach_pdf(con, pid, path, sha, now())
            _record(con, imp, path, status="unknown", paper_id=pid, how="named from the PDF" + (" (AI)" if guess and ai else ""),
                    confidence="low", reason="No DOI or arXiv id in it, and no Crossref record matched its title and author. "
                                             "Give its DOI, or keep it as it is.", title=guess, **base)
        con.commit()
    _place_si(con, imp, sis, by_sha, now)


def _supp(con, pid, path, sha, label, now):
    con.execute("INSERT OR IGNORE INTO pdf_supp(paper_id,sha,path,label,added) VALUES(?,?,?,?,?)", (pid, sha, path, label, now()))


def _stem(name):
    s = os.path.splitext(name)[0].lower()
    return re.sub(r"[^a-z0-9]+", " ", SI_NAME.sub(" ", s)).strip()


def _place_si(con, imp, sis, by_sha, now):
    """Supplementary files go with their main paper: the one their DOI or title names; else, in the same folder, the
    paper whose file name is closest, or the only paper there."""
    papers_in = {}
    for r in con.execute("SELECT path, paper_id FROM pdf_import_files WHERE import_id=? AND status IN ('paper','unknown')", (imp,)):
        papers_in.setdefault(os.path.dirname(r["path"]), []).append((os.path.basename(r["path"]), r["paper_id"]))
    lib = [(r["id"], r["title"]) for r in con.execute("SELECT id, title FROM papers WHERE in_library=1")]
    for path, sha, base, ref, title, text, found in sis:
        pid, how, conf = "", "", ""
        if ref:  # the main paper, by a DOI on the SI's first page (title checked) or its title found in Crossref
            try:
                meta = _add(con, ref, "", now())
                pid, how, conf = meta["id"], found or "the main paper's DOI is in it, title checked", "high" if "AI" not in (found or "") else "medium"
            except Exception:  # noqa: BLE001
                pid = ""
        if not pid and title:
            hit = max(lib, key=lambda x: difflib.SequenceMatcher(None, _norm(x[1]), _norm(title)).ratio(), default=None)
            if hit and difflib.SequenceMatcher(None, _norm(hit[1]), _norm(title)).ratio() >= 0.9:
                pid, how, conf = hit[0], "names the main paper's title", "high"
        if not pid:
            here = papers_in.get(os.path.dirname(path), [])
            st = _stem(os.path.basename(path))
            best = max(here, key=lambda x: difflib.SequenceMatcher(None, _stem(x[0]), st).ratio(), default=None)
            if best and st and difflib.SequenceMatcher(None, _stem(best[0]), st).ratio() >= 0.8:
                pid, how, conf = best[1], "file name matches the paper beside it", "medium"
            elif len(here) == 1:
                pid, how, conf = here[0][1], "the only paper in its folder", "medium"
        if pid:
            _supp(con, pid, path, sha, "supplementary", now)
            _record(con, imp, path, status="si", paper_id=pid, si_of=pid, how=how, confidence=conf, title=title or "", **base)
        else:
            _record(con, imp, path, status="si", how="supplementary, main paper not found", confidence="low",
                    reason="Supplementary material, but which paper it belongs to is not clear. Choose the paper.", title=title or "", **base)
    con.commit()


def status(con, imp=""):
    r = con.execute("SELECT * FROM pdf_imports WHERE id=?" if imp else "SELECT * FROM pdf_imports ORDER BY started DESC LIMIT 1",
                    (imp,) if imp else ()).fetchone()
    if not r:
        return {"import": None, "state": STATE}
    files = [dict(x) for x in con.execute("SELECT f.*, p.title AS paper_title FROM pdf_import_files f LEFT JOIN papers p "
                                          "ON p.id=f.paper_id WHERE import_id=? ORDER BY path", (r["id"],))]
    counts = {}
    for f in files:
        counts[f["status"]] = counts.get(f["status"], 0) + 1
    review = [f for f in files if not f["checked"] and (f["confidence"] == "low" or f["status"] in ("unknown", "skipped"))]
    return {"import": dict(r, auto=r["id"].startswith("auto")), "state": STATE, "counts": counts, "review": review[:300],
            "si_attached": sum(1 for f in files if f["status"] == "si" and f["si_of"]), "files": len(files)}


def fix(con, imp, path, action, value, now):
    """Your decision for one file: doi (it is this paper), si_of (supplementary of this library paper), paper (it is a
    paper of its own, as named), ignore."""
    f = con.execute("SELECT * FROM pdf_import_files WHERE import_id=? AND path=?", (imp, path)).fetchone()
    if not f:
        raise ValueError("No such file in this import.")
    if action == "doi":
        ref = str(value or "").strip()
        meta = library.add(con, ref, now=now())
        if f["paper_id"].startswith("pdf:") and f["status"] == "unknown":  # the stand-in paper made for it goes
            con.execute("DELETE FROM pdf_files WHERE paper_id=? AND file=''", (f["paper_id"],))
            con.execute("DELETE FROM papers WHERE id=? AND source='pdf' AND notes='' AND vote=0", (f["paper_id"],))
        _attach_pdf(con, meta["id"], path, f["sha"], now())
        con.execute("UPDATE pdf_import_files SET status='paper', paper_id=?, how='DOI given by you', confidence='high', reason='', "
                    "title=?, checked=? WHERE import_id=? AND path=?", (meta["id"], meta["title"], now(), imp, path))
    elif action == "si_of":
        if not con.execute("SELECT 1 FROM papers WHERE id=?", (value,)).fetchone():
            raise ValueError("No such paper.")
        if f["status"] == "unknown" and f["paper_id"].startswith("pdf:"):
            con.execute("DELETE FROM pdf_files WHERE paper_id=? AND file=''", (f["paper_id"],))
            con.execute("DELETE FROM papers WHERE id=? AND source='pdf' AND notes='' AND vote=0", (f["paper_id"],))
        _supp(con, value, path, f["sha"], "supplementary", now)
        con.execute("UPDATE pdf_import_files SET status='si', si_of=?, paper_id=?, how='chosen by you', confidence='high', reason='', "
                    "checked=? WHERE import_id=? AND path=?", (value, value, now(), imp, path))
    elif action in ("paper", "ignore"):
        if action == "ignore" and f["paper_id"].startswith("pdf:") and f["status"] == "unknown":
            con.execute("UPDATE papers SET in_library=0 WHERE id=? AND source='pdf'", (f["paper_id"],))
        con.execute("UPDATE pdf_import_files SET checked=?, reason=? WHERE import_id=? AND path=?",
                    (now(), "kept as it is" if action == "paper" else "ignored", imp, path))
    else:
        raise ValueError("action: doi, si_of, paper or ignore")
    con.commit()
