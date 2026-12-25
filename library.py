"""Research Desk library: the papers you keep, their notes and tags, BibTeX, and a graph of how they connect.

A paper is in the library when you saved it, marked it Read or Useful, or it is one of the core papers from your
own work, unless you removed it (in_library = -1). Graph links come from four places: citations between library
papers (looked up once per paper on OpenAlex and cached), shared authors, [[links]] in your notes, and
shared tags. Followed peers can be shown as hub nodes. Citations come from OpenAlex (openalex.org).
"""
import datetime as dt
import html
import http.client
import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

IN_LIBRARY = "(in_library=1 OR (in_library=0 AND (status='read' OR vote=1 OR kind='core')))"
ATOM = {"a": "http://www.w3.org/2005/Atom"}
UA = {"User-Agent": "research-desk/1.0 (personal literature tracker)"}
LINKER = {"running": False, "done": 0, "total": 0, "error": ""}


def get(url, tries=6, accept=None):
    headers = dict(UA, **({"Accept": accept} if accept else {}))
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if (e.code != 429 and e.code < 500) or attempt == tries - 1:
                raise
            if e.code == 429 and "openalex" in url:  # a daily allowance, not a brief limit: no point waiting
                raise
            # the scholarly APIs rate-limit anonymous use; this runs in the background, so wait it out
            wait = e.headers.get("Retry-After") if e.headers else None
            time.sleep(min(30.0, float(wait)) if wait and wait.isdigit() else 8 * (attempt + 1))  # never hours
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError, http.client.HTTPException):
            if attempt == tries - 1:
                raise
            time.sleep(3 * (attempt + 1))


def norm_id(pid):
    """Comparable form of a paper id: arxiv ids without version, DOIs lower-case."""
    pid = (pid or "").strip()
    if pid.lower().startswith("arxiv:"):
        return "arxiv:" + re.sub(r"v\d+$", "", pid[6:])
    if pid.lower().startswith("doi:"):
        return "doi:" + pid[4:].lower()
    return pid


def doi_of(pid, known=""):
    """A paper's DOI: its own for doi: ids; for arXiv the journal version's when known, else arXiv's DataCite DOI."""
    pid = (pid or "").strip()
    if known:
        return known.strip()
    if pid.lower().startswith("doi:"):
        return pid[4:]
    if pid.lower().startswith("arxiv:"):
        return "10.48550/arXiv." + re.sub(r"v\d+$", "", pid[6:])
    return ""


def fill_dois(con):
    """Give every paper without a DOI the one its id implies (cheap: only rows still missing one)."""
    todo = con.execute("SELECT id FROM papers WHERE doi IS NULL OR doi=''").fetchall()
    for r in todo:
        d = doi_of(r["id"])
        if d:
            con.execute("UPDATE papers SET doi=? WHERE id=?", (d, r["id"]))
    if todo:
        con.commit()


def set_journal_doi(con, pid, doi):
    """Record an arXiv paper's journal DOI over the arXiv one (never over a DOI the paper already had)."""
    if doi:
        con.execute("UPDATE papers SET doi=? WHERE id=? AND (doi IS NULL OR doi='' OR doi LIKE '10.48550/%')", (doi.strip(), pid))


# ---------------------------------------------------------------- adding papers by arXiv id or DOI
def parse_ref(text):
    t = (text or "").strip()
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([\w.\-/]+?)(?:v\d+)?(?:\.pdf)?/?$", t, re.I) or \
        re.match(r"^(?:arxiv:)?\s*(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?$", t, re.I)
    if m:
        return "arxiv", m.group(1)
    m = re.search(r"(10\.\d{4,9}/[^\s\"<>]+)", t)
    if m:
        return "doi", m.group(1).rstrip(".")
    raise ValueError("Paste an arXiv link or id (e.g. 1412.3952) or a DOI (e.g. 10.1103/PhysRevLett.75.1226).")


def fetch_arxiv(aid):
    raw = get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"id_list": aid}))
    entries = ET.fromstring(raw).findall("a:entry", ATOM) if raw else []
    if not entries or not entries[0].findtext("a:title", "", ATOM).strip() or entries[0].findtext("a:title", "", ATOM) == "Error":
        raise ValueError("arXiv has no paper %s." % aid)
    e = entries[0]
    names = [a.findtext("a:name", "", ATOM) for a in e.findall("a:author", ATOM)]
    doi = e.findtext("{http://arxiv.org/schemas/atom}doi", "") or ""
    journal = e.findtext("{http://arxiv.org/schemas/atom}journal_ref", "") or ""
    return {"id": "arxiv:" + aid, "title": " ".join(e.findtext("a:title", "", ATOM).split()),
            "abstract": " ".join(e.findtext("a:summary", "", ATOM).split()), "authors": ", ".join(names),
            "year": e.findtext("a:published", "", ATOM)[:4], "venue": journal or "arXiv " + aid,
            "url": "https://arxiv.org/abs/" + aid, "source": "arxiv", "doi": doi}


def fetch_doi(doi):
    raw = get("https://api.crossref.org/works/" + urllib.parse.quote(doi))
    if not raw:
        raise ValueError("No record for DOI %s." % doi)
    w = json.loads(raw)["message"]
    names = [" ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name", "") for a in w.get("author", [])]
    year = next((str(w[k]["date-parts"][0][0]) for k in ("published-print", "published-online", "issued", "created")
                 if w.get(k, {}).get("date-parts") and w[k]["date-parts"][0][0]), "")
    abstract = re.sub(r"<[^>]+>", " ", w.get("abstract") or "")
    title = (w.get("title") or [""])[0]  # Crossref titles can carry MathML: keep each formula's text as one word
    title = re.sub(r"<(?:mml:)?math\b.*?</(?:mml:)?math>", lambda m: " %s " % re.sub(r"<[^>]+>", "", m.group(0)), title, flags=re.S)
    title = re.sub(r"<[^>]+>", "", title)
    return {"id": "doi:" + doi, "title": " ".join(html.unescape(title).split()),
            "abstract": " ".join(html.unescape(abstract).split()), "authors": ", ".join(names), "year": year,
            "venue": (w.get("container-title") or [""])[0] or w.get("publisher", ""), "url": "https://doi.org/" + doi,
            "source": "doi", "doi": doi}


def resolve(text):
    kind, ident = parse_ref(text)
    return fetch_arxiv(ident) if kind == "arxiv" else fetch_doi(ident)


def add(con, text, tags="", now=""):
    meta = resolve(text)
    if meta["doi"] and meta["id"].startswith("arxiv:"):
        dup = con.execute("SELECT id FROM papers WHERE lower(id)=?", ("doi:" + meta["doi"].lower(),)).fetchone()
        if dup:
            meta["id"] = dup["id"]
    row = con.execute("SELECT id FROM papers WHERE id=?", (meta["id"],)).fetchone()
    if row:
        con.execute("UPDATE papers SET in_library=1, lib_added=COALESCE(lib_added, ?) WHERE id=?", (now, meta["id"]))
    else:
        con.execute("""INSERT INTO papers(id,title,authors,year,venue,url,abstract,source,list,kind,why,status,vote,added,
            ord,in_library,tags,notes,lib_added,doi) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (meta["id"], meta["title"], meta["authors"], meta["year"], meta["venue"], meta["url"], meta["abstract"],
                     meta["source"], "library", "library", "", "unread", 0, now, time.time(), 1, tags, "", now,
                     doi_of(meta["id"], meta.get("doi"))))
    set_journal_doi(con, meta["id"], meta.get("doi") if meta["id"].startswith("arxiv:") else "")
    meta["doi"] = doi_of(meta["id"], meta.get("doi"))
    return meta


# ---------------------------------------------------------------- BibTeX
def bibtex(papers):
    return "\n\n".join(e["text"] for e in bibtex_entries(papers)) + "\n"


def bibtex_entries(papers):
    """One BibTeX entry per paper: [{key, id, title, authors, year, text}]."""
    out, used = [], set()
    for p in papers:
        names = [a.strip() for a in (p["authors"] or "").split(",") if a.strip()]
        first = re.sub(r"[^A-Za-z]", "", unicodedata.normalize("NFKD", names[0].split()[-1] if names else "anon")
                       .encode("ascii", "ignore").decode()) or "anon"
        word = next((w for w in re.findall(r"[A-Za-z]+", p["title"] or "") if len(w) > 3), "paper")
        key = base = (first + (p["year"] or "") + word).lower()
        n = 1
        while key in used:
            n += 1
            key = base + chr(96 + n)
        used.add(key)
        fields = [("title", "{%s}" % p["title"]), ("author", " and ".join(names)), ("year", p["year"] or "")]
        pid = p["id"]
        if pid.startswith("arxiv:"):
            fields += [("eprint", pid[6:]), ("archivePrefix", "arXiv")]
        doi = p.get("doi") or doi_of(pid)
        if doi:
            fields.append(("doi", doi))
        if p["venue"] and not p["venue"].startswith("arXiv "):
            fields.append(("journal", p["venue"]))
        if p["url"]:
            fields.append(("url", p["url"]))
        if p.get("tags"):
            fields.append(("keywords", p["tags"]))
        body = ",\n".join("  %s = {%s}" % (k, v) for k, v in fields if v)
        out.append({"key": key, "id": pid, "title": p["title"], "authors": p["authors"] or "", "year": p["year"] or "",
                    "doi": doi, "text": "@article{%s,\n%s\n}" % (key, body)})
    return out


# ---------------------------------------------------------------- citation links (OpenAlex)
OA = "https://api.openalex.org/works"
OA_FIELDS = "id,doi,title,referenced_works,referenced_works_count,publication_year,authorships"
LOOKUP_V = 2  # (years, kept since 0.44.2, are filled in from Crossref for papers looked up before)  # how papers are looked up; a paper looked up by an older rule is looked up again


def simple(t):
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()).strip()


def _surname_set(names):
    names = [re.sub(r"\bet\.?\s*al\.?|\band others\b", "", n, flags=re.I) for n in names]  # "Morley et al." is Morley
    return {x[0] for x in surnames(", ".join(n for n in names if n.strip()))}


def _same_work(p, w):
    """Is OpenAlex record w this paper? The same title, and (when known) a year within two and an author in common:
    two papers can share a title, never all three."""
    if simple(w.get("title")) != simple(p.get("title")):
        return False
    y = str(p.get("year") or "")[:4]
    if y.isdigit() and w.get("publication_year") and abs(int(y) - int(w["publication_year"])) > 2:
        return False
    mine = _surname_set((p.get("authors") or "").split(","))
    theirs = _surname_set([(a.get("author") or {}).get("display_name") or a.get("raw_author_name") or ""
                           for a in w.get("authorships") or []])
    return not mine or not theirs or bool(mine & theirs)


def _oa_doi(d):
    raw = get(OA + "/doi:" + urllib.parse.quote(d, safe="/") + "?select=" + OA_FIELDS)
    return json.loads(raw) if raw else None


def openalex_versions(p):
    """Every OpenAlex record of a library paper and the one with its reference list. Exact identifiers first: the
    paper's DOI, its arXiv DOI (OpenAlex merges a preprint into its published record when it can), the journal DOI
    arXiv knows; then records with the same title, year and an author, since OpenAlex sometimes keeps the preprint
    and the journal version apart. Returns (best record or None, [every record])."""
    pid = norm_id(p["id"])
    dois = []
    if pid.startswith("doi:"):
        dois.append(pid[4:])
    if p.get("doi"):
        dois.append(p["doi"].lower().replace("https://doi.org/", ""))
    if pid.startswith("arxiv:"):
        dois.append("10.48550/arxiv." + pid[6:].lower())
    found = {}
    for d in dict.fromkeys(dois):
        w = _oa_doi(d)
        if w and w.get("id"):
            found[w["id"]] = w
    if pid.startswith("arxiv:") and not any(w.get("referenced_works") for w in found.values()):
        try:
            jd = fetch_arxiv(pid[6:]).get("doi")  # the journal version arXiv knows about, often under another title
        except (ValueError, OSError, ET.ParseError):
            jd = ""
        if jd and jd.lower() not in dois:
            w = _oa_doi(jd)
            if w and w.get("id"):
                found[w["id"]] = w
    if p.get("title"):
        raw = get(OA + "?" + urllib.parse.urlencode({"filter": "title.search:" + re.sub(r"[,:|]", " ", p["title"] or "")[:200],
                                                     "per-page": 10, "select": OA_FIELDS}))
        for w in (json.loads(raw).get("results") or [] if raw else []):
            if _same_work(p, w):
                found[w["id"]] = w
    works = list(found.values())
    best = max(works, key=lambda w: w.get("referenced_works_count") or len(w.get("referenced_works") or [])) if works else None
    return best, works


def openalex_lookup(p):
    return openalex_versions(p)[0]


def oa_ids(work):
    out = ["oa:" + work["id"].rsplit("/", 1)[-1]] if work and work.get("id") else []
    if work and work.get("doi"):
        out.append("doi:" + work["doi"].replace("https://doi.org/", "").lower())
    return out


def crossref_year(doi):
    """The year a DOI was published, from Crossref (the DOI registry; not limited like OpenAlex), or None."""
    raw = get("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"), tries=2)
    if not raw:
        return None
    m = json.loads(raw).get("message") or {}
    for k in ("published-print", "published", "issued", "published-online"):
        parts = ((m.get(k) or {}).get("date-parts") or [[None]])[0]
        if parts and parts[0]:
            return int(parts[0])
    return None


def publication_year(works, self_ids):
    """When the paper came out: the journal version's year (Crossref, by its DOI), else the earliest OpenAlex record's.
    A preprint posted years after the paper (old papers put on arXiv later) does not make it newer."""
    journal = [i[4:] for i in self_ids if i.startswith("doi:") and not _preprint(i[4:])]
    for d in journal[:2]:
        try:
            y = crossref_year(d)
        except Exception:  # noqa: BLE001  (offline: OpenAlex's years below)
            y = None
        if y:
            return y
    ys = [w.get("publication_year") for w in works if w.get("publication_year")]
    return min(ys) if ys else None


def _journal_doi(p, self_ids=()):
    pid = norm_id(p["id"])
    for d in [pid[4:] if pid.startswith("doi:") else "", (p.get("doi") or "").lower()] + [i[4:] for i in self_ids if i.startswith("doi:")]:
        if d and not _preprint(d):
            return d
    return ""


def crossref_refs(doi):
    """(cited DOIs, year) from Crossref: the reference list the publisher deposited with the DOI (APS, Elsevier, IOP,
    EPL and most others share it). None when Crossref has no record."""
    raw = get("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"), tries=2)
    if not raw:
        return None
    m = json.loads(raw).get("message") or {}
    refs = sorted({"doi:" + r["DOI"].lower() for r in m.get("reference") or [] if r.get("DOI")})
    year = None
    for k in ("published-print", "published", "issued", "published-online"):
        parts = ((m.get(k) or {}).get("date-parts") or [[None]])[0]
        if parts and parts[0]:
            year = int(parts[0])
            break
    return refs, year


# ---------------------------------------------------------------- a paper connects the moment it is added
S2 = "https://api.semanticscholar.org/graph/v1/paper/"
_S2_LOCK = threading.Lock()
_S2_LAST = [0.0]
LIVE = {"running": False, "busy": "", "done": 0, "error": "", "event": threading.Event()}


def _s2(path):
    """Semantic Scholar, one request at a time and about one a second (its limit for use without a key)."""
    with _S2_LOCK:
        wait = 1.1 - (time.time() - _S2_LAST[0])
        if wait > 0:
            time.sleep(wait)
        try:
            raw = get(S2 + path, tries=4)
        finally:
            _S2_LAST[0] = time.time()
    return json.loads(raw) if raw else None


def _s2_keys(ext):
    ext = ext or {}
    out = []
    if ext.get("DOI"):
        out.append("doi:" + ext["DOI"].lower())
    if ext.get("ArXiv"):
        out.append("arxiv:" + re.sub(r"v\d+$", "", ext["ArXiv"]))
    return out


def refs_now(con, p):
    """One library paper's reference list keyed by DOI and arXiv id, and its own other ids, looked up at once:
    Crossref (the list its publisher deposited) for a journal or bioRxiv DOI; Semantic Scholar for an arXiv paper
    (which also gives the journal DOI it was published under) and when a publisher deposited no list. Stored beside
    OpenAlex's list; the graph draws a line when either list cites another library paper."""
    r = con.execute("SELECT * FROM refs WHERE paper_id=?", (p["id"],)).fetchone()
    selfs = set(json.loads(r["self_ids"] or "[]")) if r else set()
    pid = norm_id(p["id"])
    ax = pid[6:] if pid.startswith("arxiv:") else ""
    year, xr = None, set()
    jd = _journal_doi(p, list(selfs))
    if ax and not jd:  # an arXiv paper: Semantic Scholar knows its journal DOI, if it was published
        info = _s2("arXiv:%s?fields=externalIds,year" % ax)
        if info:
            selfs |= set(_s2_keys(info.get("externalIds")))
            year = info.get("year")
            jd = next((k[4:] for k in _s2_keys(info.get("externalIds")) if k.startswith("doi:") and not _preprint(k[4:])), "")
    cr = jd or next((i[4:] for i in [("doi:" + (p.get("doi") or "").lower())] + list(selfs) if i.startswith("doi:10.1101/")), "")
    if cr:
        selfs.add("doi:" + cr)
        got = crossref_refs(cr)
        if got:
            xr |= set(got[0])
            year = got[1] or year
    if not xr:  # no list from Crossref: Semantic Scholar's
        key = ("arXiv:" + ax) if ax else ("DOI:" + (jd or (p.get("doi") or "")) if (jd or p.get("doi")) else "")
        if key:
            d = _s2("%s/references?fields=externalIds&limit=1000" % urllib.parse.quote(key, safe=":/"))
            for it in (d or {}).get("data") or []:
                xr |= set(_s2_keys((it.get("citedPaper") or {}).get("externalIds")))
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    if r:
        con.execute("UPDATE refs SET self_ids=?, xrefs=?, year=COALESCE(NULLIF(year,0), ?), xtried=? WHERE paper_id=?",
                    (json.dumps(sorted(selfs)), json.dumps(sorted(xr)), year, stamp, p["id"]))
    else:
        con.execute("INSERT INTO refs(paper_id,self_ids,refs,fetched,error,v,year,xrefs,xtried) VALUES(?,?,?,?,?,?,?,?,?)",
                    (p["id"], json.dumps(sorted(selfs)), "[]", "", "", 1, year, json.dumps(sorted(xr)), stamp))
    con.commit()
    return len(xr)


def lookup_now(db, pid):
    """Look one paper up straight away, in its own thread (the watcher would reach it within seconds anyway)."""
    def run():
        con = db()
        try:
            r = con.execute("SELECT id, doi, title FROM papers WHERE id=?", (pid,)).fetchone()
            if r:
                LIVE["busy"] = r["title"] or pid
                refs_now(con, dict(r))
        except Exception as e:  # noqa: BLE001  (the watcher tries again)
            LIVE["error"] = str(e)[:200]
        finally:
            LIVE["busy"] = ""
            con.close()
    threading.Thread(target=run, daemon=True).start()


def kick():
    """A paper was just added: look it up now rather than at the watcher's next round."""
    LIVE["event"].set()


def watch(db):
    """In the background, for as long as the desk runs: every library paper not yet looked up this way (a new one
    within seconds, however it was added: Add, Read, the reader, a folder import, the Inbox, Feynman) gets its
    reference list and ids, newest first."""
    if LIVE["running"]:
        return
    LIVE["running"] = True

    def loop():
        while True:
            LIVE["event"].wait(8)
            LIVE["event"].clear()
            con = db()
            try:
                todo = [dict(x) for x in con.execute(
                    "SELECT p.id, p.doi, p.title FROM papers p LEFT JOIN refs r ON r.paper_id=p.id WHERE %s AND "
                    "(r.paper_id IS NULL OR r.xtried IS NULL) ORDER BY p.lib_added DESC, p.added DESC LIMIT 25" % IN_LIBRARY)]
                for p in todo:
                    LIVE["busy"] = p["title"] or p["id"]
                    try:
                        refs_now(con, p)
                    except Exception as e:  # noqa: BLE001  (marked tried; the graph's own lookup tries again)
                        LIVE["error"] = str(e)[:200]
                        con.execute("UPDATE refs SET xtried=? WHERE paper_id=?", (dt.datetime.now().isoformat(timespec="seconds"), p["id"]))
                        con.commit()
                    LIVE["done"] += 1
                if len(todo) == 25:
                    LIVE["event"].set()  # more to do: straight on
            except Exception as e:  # noqa: BLE001
                LIVE["error"] = str(e)[:200]
            finally:
                LIVE["busy"] = ""
                con.close()
    threading.Thread(target=loop, daemon=True).start()


def graph_stamp(con):
    """Changes whenever the library or a reference list changes: the graph page reloads when it does."""
    a = con.execute("SELECT COUNT(*) FROM papers WHERE %s" % IN_LIBRARY).fetchone()[0]
    b = con.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(refs)),0), COALESCE(SUM(LENGTH(xrefs)),0), COALESCE(SUM(LENGTH(self_ids)),0), "
                    "COALESCE(SUM(year),0) FROM refs").fetchone()
    return "%d:%s" % (a, ":".join(str(x) for x in b))


def fill_crossref(con):
    """Each library paper with a journal DOI gets the reference list its publisher deposited in Crossref, kept beside
    OpenAlex's (the graph uses both). Crossref only: works when OpenAlex's allowance is used up."""
    have = {r["paper_id"]: r for r in con.execute("SELECT paper_id, self_ids, xrefs FROM refs")}
    for p in [dict(r) for r in con.execute("SELECT id, doi FROM papers WHERE %s" % IN_LIBRARY)]:
        r = have.get(p["id"])
        if r and r["xrefs"] is not None:
            continue
        ids = json.loads(r["self_ids"] or "[]") if r else []
        d = _journal_doi(p, ids) or next((x for x in [(p.get("doi") or "").lower()] + [i[4:] for i in ids if i.startswith("doi:")]
                                           if x.startswith("10.1101/")), "")  # bioRxiv deposits its reference lists too (arXiv does not)
        if not d:
            continue
        try:
            got = crossref_refs(d)
        except Exception:  # noqa: BLE001  (offline: tried again next time)
            continue
        xr, year = got if got else ([], None)
        if r:
            con.execute("UPDATE refs SET xrefs=?, year=COALESCE(NULLIF(year,0), ?) WHERE paper_id=?", (json.dumps(xr), year, p["id"]))
        else:  # not looked up in OpenAlex yet (v=1: still to do), but its own DOI and Crossref's references are known
            con.execute("INSERT INTO refs(paper_id,self_ids,refs,fetched,error,v,year,xrefs) VALUES(?,?,?,?,?,?,?,?)",
                        (p["id"], json.dumps(["doi:" + d]), "[]", "", "", 1, year, json.dumps(xr)))
        con.commit()
        time.sleep(0.1)


def fill_years(con):
    """Publication years for papers looked up before years were kept (Crossref only: no OpenAlex calls)."""
    for r in con.execute("SELECT paper_id, self_ids FROM refs WHERE year IS NULL AND self_ids LIKE '%doi:%'").fetchall():
        y = publication_year([], json.loads(r["self_ids"] or "[]"))
        con.execute("UPDATE refs SET year=? WHERE paper_id=?", (y or 0, r["paper_id"]))  # 0: looked for, none found
        con.commit()


def link_citations(db, now):
    """Background job: look up each library paper's records and references in OpenAlex, for papers never looked up,
    looked up by an older rule, or whose lookup failed or found no references more than two weeks ago."""
    if LINKER["running"]:
        return
    LINKER.update(running=True, done=0, error="")

    def run():
        con = db()
        try:
            for step in (fill_years, fill_crossref):
                try:
                    step(con)
                except Exception as e:  # noqa: BLE001
                    LINKER["error"] = str(e)[:200]
            stale = (dt.datetime.now() - dt.timedelta(days=14)).isoformat(timespec="seconds")
            todo = [dict(r) for r in con.execute(
                "SELECT id,title,authors,year,doi FROM papers WHERE %s AND id NOT IN (SELECT paper_id FROM refs WHERE "
                "COALESCE(v,1)>=? AND (error='' OR error='not found') AND (refs!='[]' OR fetched>?))" % IN_LIBRARY, (LOOKUP_V, stale))]
            LINKER["total"] = len(todo)
            for p in todo:
                try:
                    best, works = openalex_versions(p)
                    self_ids = sorted({i for w in works for i in oa_ids(w)})
                    refs = ["oa:" + w.rsplit("/", 1)[-1] for w in (best or {}).get("referenced_works") or []]
                    con.execute("INSERT INTO refs(paper_id,self_ids,refs,fetched,error,v,year) VALUES(?,?,?,?,?,?,?) ON CONFLICT(paper_id) "
                                "DO UPDATE SET self_ids=excluded.self_ids, refs=excluded.refs, fetched=excluded.fetched, error=excluded.error, "
                                "v=excluded.v, year=COALESCE(NULLIF(excluded.year,0), refs.year)",
                                (p["id"], json.dumps(self_ids), json.dumps(refs), now(), "" if best else "not found", LOOKUP_V,
                                 publication_year(works, self_ids) or 0))
                except Exception as e:  # noqa: BLE001  (recorded; looked up again next time)
                    LINKER["error"] = str(e)[:200]
                    if getattr(e, "code", 0) in (402, 429):  # OpenAlex's daily allowance is used up: stop, try again later
                        LINKER["error"] = "OpenAlex's free daily allowance is used up; the rest are looked up later."
                        break
                    # a failed lookup never wipes references found before; it is only marked to be tried again
                    if not con.execute("SELECT 1 FROM refs WHERE paper_id=? AND refs!='[]'", (p["id"],)).fetchone():
                        con.execute("INSERT INTO refs(paper_id,self_ids,refs,fetched,error,v) VALUES(?,?,?,?,?,?) ON CONFLICT(paper_id) "
                                    "DO UPDATE SET fetched=excluded.fetched, error=excluded.error, v=excluded.v",
                                    (p["id"], "[]", "[]", now(), str(e)[:200], LOOKUP_V))
                con.commit()
                LINKER["done"] += 1
                time.sleep(0.25)
        finally:
            con.close()
            LINKER["running"] = False
    threading.Thread(target=run, daemon=True).start()


def _preprint(doi):
    return (doi or "").lower().startswith(("10.48550/", "10.1101/"))


def citation_graph(con):
    """The library as a citation network: one node per paper (its arXiv and journal versions, kept as separate library
    entries, are one node), and an arrow from a paper to each library paper in its OpenAlex reference list. Nothing
    else draws a line: no shared authors, tags or AI guesses."""
    papers = [dict(r) for r in con.execute(
        "SELECT id,title,authors,year,venue,doi,list,kind,tags FROM papers WHERE %s" % IN_LIBRARY)]
    refs = {r["paper_id"]: dict(r) for r in con.execute("SELECT * FROM refs")}
    parent = {p["id"]: p["id"] for p in papers}

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    keys = {}
    for p in papers:
        r = refs.get(p["id"])
        ks = set(json.loads(r["self_ids"] or "[]")) if r else set()
        nid = norm_id(p["id"])
        if nid.startswith("doi:"):
            ks.add(nid)
        if p["doi"]:
            ks.add("doi:" + p["doi"].lower())
        if nid.startswith("arxiv:"):
            ks.add("doi:10.48550/arxiv." + nid[6:].lower())
            ks.add(nid)
        p["keys"] = ks
        for k in ks:
            if k in keys:
                parent[root(p["id"])] = root(keys[k])
            else:
                keys[k] = p["id"]
    for i, a in enumerate(papers):  # versions OpenAlex keeps apart, also kept apart in the library: title, year, author
        for b in papers[i + 1:]:
            if root(a["id"]) != root(b["id"]) and simple(a["title"]) and simple(a["title"]) == simple(b["title"]) \
                    and _same_work(a, {"title": b["title"], "publication_year": int(str(b["year"])[:4]) if str(b["year"] or "")[:4].isdigit() else None,
                                       "authorships": [{"author": {"display_name": n}} for n in (b["authors"] or "").split(",")]}):
                parent[root(a["id"])] = root(b["id"])
    groups = {}
    for p in papers:
        groups.setdefault(root(p["id"]), []).append(p)
    nodes, of = [], {}
    for g in groups.values():
        main = sorted(g, key=lambda p: (_preprint(p["doi"]) or not p["doi"], norm_id(p["id"]).startswith("arxiv:"), -len(p["title"] or "")))[0]
        rs = [refs.get(p["id"]) for p in g]
        out = set()
        for r in rs:  # OpenAlex's reference list and the one the publisher deposited in Crossref
            out |= (set(json.loads(r["refs"] or "[]")) | set(json.loads(r.get("xrefs") or "[]"))) if r else set()
        known = [r["year"] for r in rs if r and r.get("year")]
        lib_year = int(str(main["year"])[:4]) if str(main["year"] or "")[:4].isdigit() else None
        node = {"id": main["id"], "ids": [p["id"] for p in g], "title": main["title"], "authors": main["authors"],
                "year": min(known) if known else lib_year, "year_checked": bool(known), "lib_year": lib_year, "venue": main["venue"], "doi": main["doi"], "list": main["list"], "tags": main["tags"],
                "refs_n": len(out), "checked": any(r and not r["error"] or r and r["error"] == "not found" for r in rs),
                "found": any(r and (json.loads(r["self_ids"] or "[]") or json.loads(r.get("xrefs") or "[]")) for r in rs), "_refs": out}
        nodes.append(node)
        for p in g:
            for k in p["keys"]:
                of[k] = node["id"]
            of[p["id"]] = node["id"]
    edges, seen, dropped = [], set(), []
    by = {n["id"]: n for n in nodes}
    for n in nodes:
        for ref in n.pop("_refs"):
            t = of.get(ref)
            if t and t != n["id"] and (n["id"], t) not in seen:
                seen.add((n["id"], t))
                a, b = n, by[t]
                if a["year_checked"] and b["year_checked"] and a["year"] and b["year"] and a["year"] < b["year"] - 1:
                    dropped.append({"s": a["id"], "t": t})  # a paper cannot cite one published years later: a wrong match
                    continue
                edges.append({"s": n["id"], "t": t})
    pending = len(papers) - sum(1 for p in papers if p["id"] in refs and (refs[p["id"]].get("v") or 1) >= LOOKUP_V)
    return {"nodes": nodes, "edges": edges, "dropped": dropped, "linker": dict(LINKER, pending=pending), "source": "OpenAlex"}


# ---------------------------------------------------------------- who cites a paper (OpenAlex)
CITERS_TTL = 7 * 86400
CITE_FIELDS = "id,doi,title,publication_year,authorships,cited_by_count,ids,primary_location"


def works_for(p):
    """Every OpenAlex record of a paper: its DOI, arXiv's DOI, and exact-title matches (preprint and journal
    versions are separate records, each with its own citations)."""
    pid, found = norm_id(p["id"]), {}
    dois = [pid[4:]] if pid.startswith("doi:") else []
    if pid.startswith("arxiv:"):
        dois.append("10.48550/arxiv." + pid[6:])
    for d in dois:
        raw = get(OA + "/doi:" + urllib.parse.quote(d, safe="/") + "?select=id,title,cited_by_count")
        if raw:
            w = json.loads(raw)
            found[w["id"]] = w
    if p.get("title"):
        raw = get(OA + "?" + urllib.parse.urlencode({"filter": "title.search:" + re.sub(r"[,:|]", " ", p["title"])[:200],
                                                     "per-page": 10, "select": "id,title,cited_by_count"}))
        for w in (json.loads(raw).get("results") or [] if raw else []):
            if simple(w.get("title")) == simple(p["title"]):
                found[w["id"]] = w
    return list(found.values())


def citers(con, paper_id, sort="cited"):
    hit = con.execute("SELECT data, fetched FROM citers WHERE paper_id=? AND sort=?", (paper_id, sort)).fetchone()
    if hit and time.time() - hit["fetched"] < CITERS_TTL:
        return mark_library(con, json.loads(hit["data"]))
    p = con.execute("SELECT id, title FROM papers WHERE id=?", (paper_id,)).fetchone()
    if not p:
        raise ValueError("No such paper.")
    works = works_for(dict(p))
    out = {"total": 0, "items": [], "found": bool(works), "source": "OpenAlex"}
    if works:
        ids = "|".join(w["id"].rsplit("/", 1)[-1] for w in works)
        raw = get(OA + "?" + urllib.parse.urlencode({
            "filter": "cites:" + ids, "per-page": 25, "select": CITE_FIELDS,
            "sort": "publication_date:desc" if sort == "new" else "cited_by_count:desc"}))
        data = json.loads(raw) if raw else {}
        out["total"] = (data.get("meta") or {}).get("count", 0)
        out["openalex"] = "https://openalex.org/works?filter=cites:" + ids
        for w in data.get("results") or []:
            doi = (w.get("doi") or "").replace("https://doi.org/", "")
            arxiv = next((re.sub(r"v\d+$", "", u.rsplit("/", 1)[-1]) for u in [(w.get("ids") or {}).get("arxiv") or "",
                          ((w.get("primary_location") or {}).get("landing_page_url") or "")] if "arxiv.org" in u), "")
            ref = doi or (arxiv and "arxiv:" + arxiv) or ""
            url = ("https://doi.org/" + doi) if doi else ("https://arxiv.org/abs/" + arxiv if arxiv else w["id"])
            names = [a["author"]["display_name"] for a in w.get("authorships") or [] if a.get("author")]
            out["items"].append({"title": w.get("title") or "Untitled", "year": w.get("publication_year"),
                                 "authors": ", ".join(names[:3]) + (" et al." if len(names) > 3 else ""),
                                 "cited": w.get("cited_by_count") or 0, "url": url, "ref": ref, "doi": doi,
                                 "ids": [x for x in ("doi:" + doi.lower() if doi else "", "arxiv:" + arxiv if arxiv else "") if x]})
    con.execute("INSERT OR REPLACE INTO citers VALUES(?,?,?,?)", (paper_id, sort, json.dumps(out), time.time()))
    con.commit()
    return mark_library(con, out)


def mark_library(con, out):
    """Flag citing papers already in the library, by id or by title (arXiv and journal versions differ in id)."""
    ids, titles = set(), set()
    for r in con.execute("SELECT id, title FROM papers WHERE %s" % IN_LIBRARY):
        ids.add(norm_id(r["id"]).lower())
        titles.add(simple(r["title"]))
    for it in out.get("items", []):
        it["in_library"] = any(i.lower() in ids for i in it.get("ids", [])) or simple(it["title"]) in titles
    return out


# ---------------------------------------------------------------- graph
def surnames(authors):
    out = []
    for a in (authors or "").split(","):
        parts = re.findall(r"[a-z][a-z'\-]*", unicodedata.normalize("NFKD", a).encode("ascii", "ignore").decode().lower())
        if parts:
            out.append((parts[-1], parts[0][0] if len(parts) > 1 else ""))
    return out


def same_author(a, b):
    # "Halden" (seed lists give surnames only) matches "R. G. Halden"; two initials must agree when both exist
    return a[0] == b[0] and (not a[1] or not b[1] or a[1] == b[1])


def match_link(target, papers, exclude=None):
    """[[target]] -> paper id: exact id or title first, then a title that starts with it, then one that contains it."""
    t = simple(target)
    others = [x for x in papers if x["id"] != exclude]
    for test in (lambda x: x["id"].lower() == target.strip().lower() or simple(x["title"]) == t,
                 lambda x: simple(x["title"]).startswith(t), lambda x: t in simple(x["title"])):
        hit = next((x["id"] for x in others if test(x)), None)
        if hit:
            return hit
    return None


def graph(con, same_person):
    papers = [dict(r) for r in con.execute(
        "SELECT id,title,authors,year,venue,url,list,kind,status,vote,tags,notes,peer_id,doi FROM papers WHERE %s" % IN_LIBRARY)]
    by_norm = {norm_id(p["id"]): p["id"] for p in papers}
    edges = []
    # citations
    refs = {r["paper_id"]: r for r in con.execute("SELECT * FROM refs")}
    for p in papers:
        r = refs.get(p["id"])
        if r:
            for self_id in json.loads(r["self_ids"] or "[]"):
                by_norm.setdefault(self_id, p["id"])
    for p in papers:
        r = refs.get(p["id"])
        for ref in json.loads(r["refs"]) if r else []:
            q = by_norm.get(norm_id(ref)) or by_norm.get(ref)
            if q and q != p["id"]:
                edges.append({"s": p["id"], "t": q, "type": "cite"})
    # shared authors
    names = {p["id"]: surnames(p["authors"]) for p in papers}
    for i, a in enumerate(papers):
        for b in papers[i + 1:]:
            shared = sorted({x[0] for x in names[a["id"]] for y in names[b["id"]] if same_author(x, y)})
            if shared:
                edges.append({"s": a["id"], "t": b["id"], "type": "author", "label": ", ".join(s.title() for s in shared[:3]),
                              "w": len(shared)})
    # [[links]] in notes, matched to a library paper by id or by title fragment
    for p in papers:
        for target in re.findall(r"\[\[([^\]]+)\]\]", p["notes"] or ""):
            q = match_link(target, papers, p["id"])
            if q:
                edges.append({"s": p["id"], "t": q, "type": "note"})
    # hubs: tags and followed peers
    hubs = []
    tags = {}
    for p in papers:
        for t in [x.strip() for x in (p["tags"] or "").split(",") if x.strip()]:
            tags.setdefault(t.lower(), t)
            edges.append({"s": p["id"], "t": "tag:" + t.lower(), "type": "tag"})
    hubs += [{"id": "tag:" + k, "title": "#" + v, "hub": "tag"} for k, v in tags.items()]
    for pr in con.execute("SELECT id,name FROM peers"):
        linked = [p["id"] for p in papers if p["peer_id"] == pr["id"] or
                  any(same_person(a.strip(), pr["name"]) for a in (p["authors"] or "").split(","))]
        if linked:
            hubs.append({"id": "peer:" + pr["id"], "title": pr["name"], "hub": "peer"})
            edges += [{"s": pid, "t": "peer:" + pr["id"], "type": "peer"} for pid in linked]
    pending = len(papers) - sum(1 for p in papers if p["id"] in refs)
    return {"nodes": papers + hubs, "edges": edges, "linker": dict(LINKER, pending=pending)}
