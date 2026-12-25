"""Checking what a text cites, without AI: an answer from a chat, or the references and cited sentences of a LaTeX
manuscript. Nothing here calls a model, so the check cannot invent support that is not there.

For each claim (a sentence that cites something):
1. The citation is resolved to a real record: a DOI at Crossref (or OpenAlex), an arXiv id at arXiv, a numbered
   reference [n] through the reference list, or an author and year through OpenAlex. A reference that resolves to
   nothing is reported as not found; one whose record disagrees with what the text says (year, first author, title)
   is reported as a mismatch.
2. The source's own words are fetched: the open full text where there is one (arXiv, the open-access PDF OpenAlex
   lists, Europe PMC), otherwise the abstract.
3. The passage that shares the most of the claim's distinctive terms is found and shown with the claim, with how much
   of the claim it covers and which numbers in the claim it does not contain.

Matching terms is not the same as supporting the claim: the verdicts say "a passage with these terms was found", and
the reader judges it. What the check can say for certain is when a reference does not exist, when its record differs,
and when the source's available text contains nothing like the claim."""
import difflib
import io
import json
import logging
import math
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

UA = "ResearchDesk/1.0 (+https://github.com/SanbedDas/research-desk)"
TEXT_TTL = 30 * 86400
MAX_PDF = 30 * 1024 * 1024
SCHEMA = """
CREATE TABLE IF NOT EXISTS check_sources(key TEXT PRIMARY KEY, data TEXT, fetched REAL);
CREATE TABLE IF NOT EXISTS checks(id TEXT PRIMARY KEY, created TEXT, kind TEXT, label TEXT, result TEXT);
"""
STOP = set("""a an the and or but if then than that this these those there here of in on at to for from by with without
into onto over under between within about as is are was were be been being am it its it's we our you your they their
them he she his her which who whom whose what when where why how all any each both such more most other some only very
can could may might will would should must shall do does did done has have had having not no nor so also just
however thus therefore hence while whereas although though because since until upon via per et al eg ie e.g i.e
show shows shown showed find found finds demonstrate demonstrates demonstrated report reports reported study studies
paper papers work works result results method approach model models using use used based new recent recently known
two three one first second well high low large small many much further important key provide provides provided""".split())
CLAIM_HINT = re.compile(r"\b(show|shown|showed|find|found|demonstrat|report|observ|predict|measur|increase|decrease|"
                        r"depend|scale|exhibit|cause|lead|leads|suggest|indicat|confirm|establish|prove)\w*|\d", re.I)
log = logging.getLogger("checks")
JOBS = {}
JOBS_LOCK = threading.Lock()
RUNNING = threading.Semaphore(2)


def init(con):
    con.executescript(SCHEMA)
    have = [r[1] for r in con.execute("PRAGMA table_info(checks)")]
    for col, decl in (("status", "TEXT DEFAULT 'done'"), ("error", "TEXT DEFAULT ''"), ("finished", "TEXT")):
        if col not in have:  # jobs are recorded when they start, finish or fail (before 0.36.2: on success only)
            con.execute("ALTER TABLE checks ADD COLUMN %s %s" % (col, decl))
    con.commit()


def mark_interrupted(con):
    """At server start only (the refresh runs in its own process and must not touch the server's jobs)."""
    con.execute("UPDATE checks SET status='interrupted', error='Research Desk restarted while it ran. Run it again.' "
                "WHERE status='running'")


MAX_RESULT = 2000000


def _save(con, job, label):
    """The job's row: its result as valid JSON, or a note of its size when it is too large to keep."""
    data = json.dumps(job["result"]) if job["result"] is not None else None
    if data is not None and len(data) > MAX_RESULT:
        data = json.dumps({"truncated": True, "size": len(data)})
    con.execute("INSERT OR REPLACE INTO checks(id,created,kind,label,result,status,error,finished) VALUES(?,?,?,?,?,?,?,?)",
                (job["id"], job["created"], job["kind"], label[:200], data, job["status"], job["error"][:2000],
                 None if job["status"] == "running" else time.strftime("%Y-%m-%dT%H:%M:%S")))
    con.commit()


# ---------------------------------------------------------------- network
def _get(url, accept="application/json", timeout=25, binary=False, limit=MAX_PDF, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(limit + 1)
            if len(data) > limit:
                raise RuntimeError("too large")
            ctype = r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        if e.code in (429, 503) and tries > 1:  # busy: wait as asked (briefly) and try again
            try:
                wait = min(float(e.headers.get("Retry-After") or 0), 8)
            except ValueError:
                wait = 0
            time.sleep(wait or 2 * (4 - tries))
            return _get(url, accept, timeout, binary, limit, tries - 1)
        if e.code == 429:
            raise RuntimeError("%s is limiting requests just now; run the check again in a minute" % urllib.parse.urlsplit(url).netloc)
        raise RuntimeError("HTTP %d from %s" % (e.code, urllib.parse.urlsplit(url).netloc))
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError("could not reach %s (%s)" % (urllib.parse.urlsplit(url).netloc, getattr(e, "reason", e)))
    if binary:
        return data, ctype
    return json.loads(data or b"null") if "json" in accept else data.decode("utf-8", "replace")


def _missing(err):
    """A lookup that the service answered with "no such record", as opposed to one that failed."""
    return "HTTP 404" in str(err) or "has no paper" in str(err)


def _cached(con, key, fetch, ttl=TEXT_TTL, ttl_for=None):
    row = con.execute("SELECT data, fetched FROM check_sources WHERE key=?", (key,)).fetchone()
    if row:
        data = json.loads(row[0])
        if time.time() - row[1] < (ttl_for(data) if ttl_for else ttl):
            return data
    data = fetch()
    con.execute("INSERT OR REPLACE INTO check_sources VALUES(?,?,?)", (key, json.dumps(data), time.time()))
    con.commit()
    return data


# ---------------------------------------------------------------- text helpers
def norm_doi(s):
    m = re.search(r"10\.\d{4,9}/[^\s\"'<>\]\[)(,;]+", s or "")
    return m.group(0).rstrip(".").lower() if m else ""


def arxiv_id(s):
    m = re.search(r"(?:arxiv[:./\s]*(?:abs/|pdf/)?|10\.48550/arxiv\.)(\d{4}\.\d{4,5})(?:v\d+)?", s or "", re.I)
    return m.group(1) if m else ""


def _stem(w):
    for suf in ("ations", "ation", "ating", "ated", "ates", "ate", "ingly", "ings", "ing", "ly", "ies", "ied", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
    return w


def terms(text):
    """Distinctive words of a text, lightly stemmed; hyphenated words count both as parts and whole."""
    out = []
    for w in re.findall(r"[A-Za-z][A-Za-z0-9-]*[A-Za-z0-9]|[A-Za-z]{3,}", (text or "").lower()):
        parts = [w] + (w.split("-") if "-" in w else [])
        for p in parts:
            p = p.strip("-")
            if len(p) >= 3 and p not in STOP:
                out.append(_stem(p))
    return out


def numbers(text):
    return set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", text or ""))


def sentences(text):
    text = re.sub(r"\s+", " ", text or "").strip()
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\[(\"'])", text)
    return [p.strip() for p in parts if len(p.strip()) > 2]


def plain_markdown(md):
    """Markdown to plain sentences, keeping link targets (they may hold DOIs) next to their text."""
    md = re.sub(r"```[\s\S]*?```", " ", md or "")
    md = re.sub(r"\$\$[\s\S]*?\$\$", " [equation] ", md)
    md = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", md)
    md = re.sub(r"[*_`#>]+", "", md)
    return md


def plain_latex(tex):
    tex = re.sub(r"(?<!\\)%.*", "", tex or "")
    tex = re.sub(r"\\begin\{(equation|align|eqnarray|gather|multline)\*?\}[\s\S]*?\\end\{\1\*?\}", " [equation] ", tex)
    tex = re.sub(r"\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]", " [equation] ", tex)
    tex = re.sub(r"\$[^$]*\$", " [math] ", tex)
    tex = re.sub(r"\\(?:emph|textit|textbf|text|mathrm)\{([^{}]*)\}", r"\1", tex)
    tex = re.sub(r"\\(?:label|ref|eqref|url|footnote|bibliography|bibliographystyle|begin|end|input|include)\{[^{}]*\}", " ", tex)
    tex = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?(?=\{)", " ", tex)  # other commands: keep their braced argument
    tex = re.sub(r"[{}~]", " ", tex)
    return re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s+", " ", tex))


# ---------------------------------------------------------------- reference lists and citations in text
def reference_list(text):
    """Numbered references in a text ("[3] Author, Title… doi:…" or "3. …"), as {n: raw}."""
    refs, listed = {}, {}
    in_refs = False
    for line in (text or "").splitlines():
        clean = re.sub(r"[*_`]+", "", line)
        if re.match(r"^\s*#*\s*(references|sources|bibliography|works cited)\s*:?\s*$", clean, re.I):
            in_refs = True
            continue
        m = re.match(r"^\s*(?:[-*]\s*)?\[(\d{1,3})\]\s*(.{12,})$", clean)
        n = None if m else re.match(r"^\s*(\d{1,3})\.\s+(.{12,})$", clean)
        for hit, into in ((m, refs), (n if in_refs else None, listed)):  # "1." counts only under a References heading
            if hit and (norm_doi(hit.group(2)) or arxiv_id(hit.group(2)) or re.search(r"\b(19|20)\d{2}\b", hit.group(2))):
                into.setdefault(int(hit.group(1)), hit.group(2).strip())
    listed.update(refs)
    return listed


AUTHOR_YEAR = re.compile(r"\b([A-Z][A-Za-z'\-]+)(?:\s+(?:et al\.?|and|&)\s*(?:[A-Z][A-Za-z'\-]+)?)?,?\s*\(?((?:19|20)\d{2})[a-z]?\)?")


def citations_in(sentence):
    cites = []
    for d in re.findall(r"10\.\d{4,9}/[^\s\"'<>\]\[)(,;]+", sentence):
        cites.append({"kind": "doi", "id": d.rstrip(".").lower()})
    for a in re.findall(r"(?:arxiv[:./\s]*(?:abs/|pdf/)?)(\d{4}\.\d{4,5})", sentence, re.I):
        cites.append({"kind": "arxiv", "id": a})
    for grp in re.findall(r"\[(\d{1,3}(?:\s*[,–-]\s*\d{1,3})*)\]", sentence):
        for part in re.split(r"\s*,\s*", grp):
            rng = re.split(r"\s*[–-]\s*", part)
            if len(rng) == 2 and rng[0].isdigit() and rng[1].isdigit() and int(rng[1]) - int(rng[0]) < 10:
                cites += [{"kind": "num", "id": str(n)} for n in range(int(rng[0]), int(rng[1]) + 1)]
            elif part.isdigit():
                cites.append({"kind": "num", "id": part})
    if not cites:
        for name, year in AUTHOR_YEAR.findall(sentence):
            if name.lower() not in ("in", "since", "by", "from", "the", "figure", "table", "section", "eq", "ref"):
                cites.append({"kind": "author_year", "id": "%s %s" % (name, year), "author": name, "year": int(year)})
    seen, out = set(), []
    for c in cites:
        k = (c["kind"], c["id"])
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


def claims_in_answer(answer, context=""):
    """The sentences of an answer that cite something, the uncited ones that look like factual claims, and the
    reference list they point into (the answer's own, else the sources the desk attached to the question)."""
    refs = reference_list(context)
    refs.update(reference_list(answer))
    claims, uncited = [], []
    in_refs = False
    for block in plain_markdown(answer).split("\n"):
        line = block.strip()
        if not line:
            continue
        if re.match(r"^(references|sources|bibliography|key references)\s*:?\s*$", line, re.I):
            in_refs = True
            continue
        if in_refs and re.match(r"^(\[\d+\]|\d+\.)\s", line):
            continue
        for s in sentences(line):
            if re.match(r"^\[\d+\]\s", s) and reference_list(s):
                continue  # a reference-list entry, not a claim
            cs = citations_in(s)
            if cs:
                claims.append({"text": s, "cites": cs})
            elif CLAIM_HINT.search(s) and len(terms(s)) >= 4 and not s.endswith("?"):
                uncited.append(s)
    return claims, uncited[:12], refs


# ---------------------------------------------------------------- records
def _crossref(con, doi):
    def fetch():
        m = _get("https://api.crossref.org/works/" + urllib.parse.quote(doi))["message"]
        year = next((m[k]["date-parts"][0][0] for k in ("published-print", "published-online", "issued")
                     if m.get(k, {}).get("date-parts") and m[k]["date-parts"][0][0]), None)
        return {"doi": (m.get("DOI") or doi).lower(), "title": re.sub(r"<[^>]+>", "", (m.get("title") or [""])[0]),
                "year": year, "venue": (m.get("container-title") or [""])[0],
                "authors": [" ".join(x for x in (a.get("given"), a.get("family")) if x) for a in (m.get("author") or [])[:12]],
                "family": [a.get("family") or "" for a in (m.get("author") or [])[:12]],
                "abstract": re.sub(r"<[^>]+>", " ", m.get("abstract") or "").strip(),
                "updates": [u.get("type") for u in m.get("update-to", [])], "type": m.get("type")}
    return _cached(con, "crossref:" + doi, fetch)


def _openalex(con, doi):
    def fetch():
        w = _get("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi))
        inv = w.get("abstract_inverted_index") or {}
        abstract = " ".join(word for _, word in sorted((i, word) for word, idx in inv.items() for i in idx))
        pdfs = [loc.get("pdf_url") for loc in [w.get("best_oa_location") or {}] + (w.get("locations") or []) if loc.get("pdf_url")]
        arx = next((arxiv_id(loc.get("landing_page_url") or "") for loc in (w.get("locations") or [])
                    if "arxiv.org" in (loc.get("landing_page_url") or "")), "")
        return {"title": w.get("title") or "", "year": w.get("publication_year"),
                "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "",
                "authors": [a["author"]["display_name"] for a in (w.get("authorships") or [])[:12] if a.get("author")],
                "abstract": abstract, "pdfs": list(dict.fromkeys(pdfs))[:4], "arxiv": arx, "is_retracted": w.get("is_retracted")}
    return _cached(con, "openalex:" + doi, fetch)


def _arxiv(con, aid):
    def fetch():
        xml = _get("https://export.arxiv.org/api/query?id_list=" + aid, accept="application/atom+xml")
        ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
        e = ET.fromstring(xml).find("a:entry", ns)
        if e is None or e.find("a:title", ns) is None:
            raise RuntimeError("arXiv has no paper %s" % aid)
        doi = e.find("x:doi", ns)
        return {"title": " ".join((e.findtext("a:title", "", ns)).split()), "year": int(e.findtext("a:published", "0000", ns)[:4]),
                "authors": [" ".join(a.findtext("a:name", "", ns).split()) for a in e.findall("a:author", ns)][:12],
                "abstract": " ".join(e.findtext("a:summary", "", ns).split()), "venue": "arXiv",
                "doi": doi.text.lower() if doi is not None else ""}
    return _cached(con, "arxiv:" + aid, fetch)


def _search_title(con, raw):
    """A reference given only as text: the closest record at Crossref, accepted only if its title is in the text."""
    def fetch():
        items = _get("https://api.crossref.org/works?rows=5&query.bibliographic=" + urllib.parse.quote(raw[:300]))["message"].get("items", [])
        return [{"doi": (it.get("DOI") or "").lower(), "title": re.sub(r"<[^>]+>", "", (it.get("title") or [""])[0])} for it in items]
    best, score = None, 0.0
    low = re.sub(r"\W+", " ", raw.lower())
    for it in _cached(con, "crsearch:" + raw[:300].lower(), fetch, ttl=7 * 86400):
        t = re.sub(r"\W+", " ", it["title"].lower()).strip()
        if not t:
            continue
        sc = 1.0 if t in low else difflib.SequenceMatcher(None, t, low[: len(t) + 40]).ratio()
        if sc > score:
            best, score = it, sc
    return (best["doi"], score) if best and score >= 0.8 else ("", score)


def _search_author_year(con, author, year, claim):
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z-]{3,}", claim) if w.lower() not in STOP][:8]

    def fetch():
        url = ("https://api.openalex.org/works?per-page=5&filter=raw_author_name.search:%s,publication_year:%d"
               % (urllib.parse.quote(author), year))
        if words:
            url += "&search=" + urllib.parse.quote(" OR ".join(words))
        return [{"doi": (w.get("doi") or "").replace("https://doi.org/", "").lower(), "title": w.get("title")}
                for w in _get(url).get("results", [])]
    res = [r for r in _cached(con, "ay:%s:%d:%s" % (author.lower(), year, " ".join(words).lower()), fetch, ttl=7 * 86400) if r["doi"]]
    return res[0]["doi"] if res else ""


def resolve(con, cite, refs, claim_text):
    """A citation to a record: {status, record, how, issues}."""
    how, raw, doi, aid = "", "", "", ""
    if cite["kind"] == "doi":
        doi, how = cite["id"], "DOI"
    elif cite["kind"] == "arxiv":
        aid, how = cite["id"], "arXiv id"
    elif cite["kind"] == "num":
        raw = refs.get(int(cite["id"]), "")
        if not raw:
            return {"status": "unlisted", "how": "reference [%s]" % cite["id"],
                    "issues": ["There is no reference [%s] in the answer or the attached sources." % cite["id"]]}
        doi, aid = norm_doi(raw), arxiv_id(raw)
        how = "reference [%s]" % cite["id"]
        if not doi and not aid:
            try:
                doi, score = _search_title(con, raw)
            except RuntimeError as e:
                return {"status": "error", "how": how, "raw": raw, "issues": [str(e)]}
            if not doi:
                return {"status": "not found", "how": how, "raw": raw,
                        "issues": ["No published record matches this reference's text (best title match %.0f%%)." % (score * 100)]}
            how += ", matched by its title"
    elif cite["kind"] == "author_year":
        try:
            doi = _search_author_year(con, cite["author"], cite["year"], claim_text)
        except RuntimeError as e:
            return {"status": "error", "how": cite["id"], "issues": [str(e)]}
        if not doi:
            return {"status": "not found", "how": cite["id"],
                    "issues": ["No %d paper by an author named %s matches this sentence in OpenAlex." % (cite["year"], cite["author"])]}
        how = "%s, guessed from the author and year (check it is the paper meant)" % cite["id"]
    rec, issues = None, []
    try:
        if aid:
            rec = dict(_arxiv(con, aid), arxiv=aid)
            if rec.get("doi"):
                doi = doi or rec["doi"]
        if doi and not doi.startswith("10.48550/"):
            try:
                cr = _crossref(con, doi)
                rec = dict(rec or {}, **{k: v for k, v in cr.items() if v or k not in (rec or {})})
            except RuntimeError as e1:
                if not rec:
                    try:
                        rec = dict(_openalex(con, doi), doi=doi)
                    except RuntimeError as e2:
                        if _missing(e1) and _missing(e2):
                            return {"status": "not found", "how": how, "raw": raw,
                                    "issues": ["The DOI %s has no record at Crossref or OpenAlex: it may be wrong or made up." % doi]}
                        return {"status": "error", "how": how, "raw": raw,
                                "issues": ["Could not look up %s just now (%s)." % (doi, e1 if not _missing(e1) else e2)]}
        elif doi and not rec:
            rec = dict(_arxiv(con, arxiv_id(doi)), arxiv=arxiv_id(doi))
    except RuntimeError as e:
        return {"status": "not found" if "has no paper" in str(e) else "error", "how": how, "raw": raw, "issues": [str(e)]}
    if rec is None:
        return {"status": "not found", "how": how, "raw": raw, "issues": ["Could not resolve this citation."]}
    rec.setdefault("doi", doi)
    # does the text's own description of the reference agree with the record?
    said = raw or claim_text
    if raw:
        years = [int(y) for y in re.findall(r"\b((?:19|20)\d{2})\b", raw)]
        if years and rec.get("year") and all(abs(y - int(rec["year"])) > 1 for y in years):
            issues.append("The reference says %s; the record says %s." % (years[0], rec["year"]))
        fam = [f.lower() for f in (rec.get("family") or [a.split()[-1] for a in rec.get("authors", []) if a])]
        if fam and not any(f and f in said.lower() for f in fam[:6]):
            issues.append("None of the record's first authors (%s) appear in the reference." % ", ".join(rec.get("authors", [])[:3]))
    if cite["kind"] == "author_year" and rec.get("year") and abs(int(rec["year"]) - cite["year"]) > 1:
        issues.append("The text says %d; the record says %s." % (cite["year"], rec["year"]))
    if rec.get("updates") or rec.get("is_retracted"):
        issues.append("The record has %s: check whether it was retracted or corrected." % (", ".join(rec.get("updates") or []) or "a retraction"))
    return {"status": "mismatch" if issues else "found", "how": how, "raw": raw, "record": rec, "issues": issues}


# ---------------------------------------------------------------- the source's own words
def _pdf_text(data, max_pages=60):
    import pypdf  # installed with the app
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = pypdf.PdfReader(io.BytesIO(data))
    return "\f".join((p.extract_text() or "") for p in reader.pages[:max_pages])  # \f between pages: passages know their page


def source_text(con, rec):
    """The fullest open text there is for a record: {kind: full text|abstract|none, text, url, via}."""
    key = "text2:" + (rec.get("doi") or "arxiv:" + rec.get("arxiv", ""))  # text2: PDFs kept with page breaks (\f)

    def fetch():
        tried = []
        doi, aid = rec.get("doi") or "", rec.get("arxiv") or ""
        oa = {}
        if doi and not doi.startswith("10.48550/"):
            try:
                oa = _openalex(con, doi)
            except RuntimeError:
                oa = {}
        aid = aid or oa.get("arxiv") or arxiv_id(doi)
        urls = (["https://arxiv.org/pdf/" + aid] if aid else []) + oa.get("pdfs", [])
        for url in urls[:4]:
            try:
                data, ctype = _get(url, accept="application/pdf", timeout=40, binary=True)
                if not data.startswith(b"%PDF"):
                    tried.append("%s: not a PDF (the publisher may require a browser)" % urllib.parse.urlsplit(url).netloc)
                    continue
                text = _pdf_text(data)
                if len(text) > 2000:
                    return {"kind": "full text", "text": text[:600000], "url": url,
                            "via": "arXiv" if "arxiv.org" in url else urllib.parse.urlsplit(url).netloc}
            except Exception as e:  # noqa: BLE001  (a broken PDF must not end the check)
                tried.append("%s: %s" % (urllib.parse.urlsplit(url).netloc, e))
        if doi and not doi.startswith("10.48550/"):
            try:
                hits = _get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&query=DOI:%s" % urllib.parse.quote('"%s"' % doi))
                pmcid = next((r.get("pmcid") for r in hits.get("resultList", {}).get("result", []) if r.get("pmcid")), "")
                if pmcid:
                    xml = _get("https://www.ebi.ac.uk/europepmc/webservices/rest/%s/fullTextXML" % pmcid, accept="application/xml")
                    text = re.sub(r"<[^>]+>", " ", re.sub(r"<ref-list[\s\S]*?</ref-list>", " ", xml))
                    if len(text) > 2000:
                        return {"kind": "full text", "text": re.sub(r"\s+", " ", text)[:600000],
                                "url": "https://europepmc.org/article/PMC/" + pmcid, "via": "Europe PMC"}
            except RuntimeError as e:
                tried.append("Europe PMC: %s" % e)
        abstract = rec.get("abstract") or oa.get("abstract") or ""
        if len(abstract) > 80:
            return {"kind": "abstract", "text": abstract, "url": "https://doi.org/" + doi if doi else "https://arxiv.org/abs/" + aid,
                    "via": "the abstract", "tried": tried}
        return {"kind": "none", "text": "", "url": "https://doi.org/" + doi if doi else "", "via": "", "tried": tried}
    # a full text keeps for a month; without one, try again after two days (a server may have been down)
    return _cached(con, key, fetch, ttl_for=lambda d: TEXT_TTL if d.get("kind") == "full text" else 2 * 86400)


# ---------------------------------------------------------------- passages
def passages(text):
    """Windows of three sentences over a source's text (a point is often made across a few), without its reference list."""
    text = re.sub(r"-\n(?=[a-z])", "", text)  # words split over PDF line breaks
    cut = re.search(r"\n\s*(References|REFERENCES|Bibliography)\s*\n", text)
    if cut and cut.start() > len(text) * 0.4:
        text = text[: cut.start()]
    ss = sentences(text)
    return [" ".join(ss[i:i + 3]) for i in range(0, max(1, len(ss) - 2))] if ss else []


def best_passages(claim, text, k=2):
    want = list(dict.fromkeys(terms(claim)))
    if not want or not text:
        return []
    wins = passages(text)
    sets = [set(terms(w)) for w in wins]
    n = len(wins) or 1
    df = {t: sum(1 for s in sets if t in s) for t in want}
    idf = {t: math.log(1 + n / (1 + df[t])) for t in want}
    total = sum(idf.values()) or 1
    scored = sorted(((sum(idf[t] for t in want if t in s) / total, i) for i, s in enumerate(sets)), reverse=True)
    out, used = [], set()
    for sc, i in scored:
        if sc <= 0 or len(out) >= k:
            break
        if any(abs(i - j) < 3 for j in used):
            continue
        used.add(i)
        hit = [t for t in want if t in sets[i]]
        out.append({"text": wins[i][:900], "coverage": round(sc, 2), "matched": hit, "missing": [t for t in want if t not in sets[i]][:12]})
    return out


def judge(claim, src):
    """What can honestly be said about one claim against one source."""
    if src["kind"] == "none":
        return {"verdict": "no open text", "note": "Neither the full text nor the abstract is openly available, so the claim "
                "could not be compared with the source. Open it yourself to check."}
    found = best_passages(claim, src["text"])
    top = found[0] if found else None
    cov = top["coverage"] if top else 0
    lacking = sorted(numbers(claim) - (numbers(top["text"]) if top else set()), key=len, reverse=True)
    where = "the full text" if src["kind"] == "full text" else "the abstract (the full text is not openly available)"
    if cov >= 0.55:
        verdict = "passage found" if src["kind"] == "full text" else "abstract only"
        note = "A passage in %s shares most of the claim's distinctive terms. Read it to judge whether it says what the claim says." % where
    elif cov >= 0.3:
        verdict = "partial match"
        note = "The closest passage in %s shares only some of the claim's terms. The source may not say this, or may say it in other words." % where
    else:
        verdict = "not found in source"
        note = ("Nothing in %s resembles this claim. If the claim rests on this source, treat it as unsupported until you find the passage."
                % where)
    if lacking and top:
        note += " Numbers in the claim that this passage does not contain: %s." % ", ".join(lacking[:6])
    return {"verdict": verdict, "note": note, "passages": found}


# ---------------------------------------------------------------- running a check
def check_claims(con, claims, refs, progress):
    out = []
    for i, c in enumerate(claims):
        progress("Claim %d of %d" % (i + 1, len(claims)))
        item = {"text": c["text"], "sources": []}
        for cite in c["cites"][:4]:
            r = resolve(con, cite, refs, c["text"])
            entry = {"cite": cite, "status": r["status"], "how": r.get("how", ""), "issues": r.get("issues", []),
                     "raw": r.get("raw", "")}
            if r.get("record"):
                rec = r["record"]
                entry["record"] = {k: rec.get(k) for k in ("title", "year", "venue", "doi", "arxiv")}
                entry["record"]["authors"] = ", ".join(rec.get("authors", [])[:4]) + (" et al." if len(rec.get("authors", [])) > 4 else "")
                try:
                    src = source_text(con, rec)
                except RuntimeError as e:
                    src = {"kind": "none", "text": "", "url": "", "via": "", "tried": [str(e)]}
                entry["text_kind"], entry["text_url"], entry["text_via"] = src["kind"], src.get("url", ""), src.get("via", "")
                entry.update(judge(c["text"], src))
            item["sources"].append(entry)
        out.append(item)
    return out


def summarize(items, uncited):
    counts = {}
    for it in items:
        for s in it["sources"]:
            key = s.get("verdict") if s["status"] in ("found", "mismatch") else s["status"]
            counts[key] = counts.get(key, 0) + 1
            if s["status"] == "mismatch":
                counts["record differs"] = counts.get("record differs", 0) + 1
    return {"claims": len(items), "uncited": len(uncited), "counts": counts}


def check_answer(con, answer, context, progress):
    claims, uncited, refs = claims_in_answer(answer, context)
    items = check_claims(con, claims[:25], refs, progress)
    return {"items": items, "uncited": uncited, "summary": summarize(items, uncited), "truncated": len(claims) > 25}


# ---------------------------------------------------------------- manuscripts: the bibliography and the cited sentences
CITE = re.compile(r"\\(?:cite|citep|citet|citealp|citeauthor|citeyear|parencite|textcite|autocite)\*?(?:\[[^\]]*\]){0,2}\{([^}]+)\}")


def entry_identifiers(e):
    f = {k.lower(): v for k, v in (e.get("fields") or {}).items()}
    doi = norm_doi(f.get("doi", "")) or norm_doi(f.get("url", ""))
    aid = arxiv_id(" ".join((f.get("eprint", ""), f.get("url", ""), f.get("journal", ""), f.get("note", ""))))
    if not aid and f.get("archiveprefix", "").lower() == "arxiv" and re.match(r"\d{4}\.\d{4,5}", f.get("eprint", "")):
        aid = f["eprint"][:10]
    return f, doi, aid


def verify_entry(con, e):
    """One bibliography entry against its real record."""
    f, doi, aid = entry_identifiers(e)
    title = re.sub(r"[{}\\]", "", f.get("title", ""))
    out = {"key": e.get("key"), "title": title, "issues": []}
    found_by = ""
    if not doi and not aid:
        if not title:
            return dict(out, status="no identifier", issues=["No DOI, arXiv id or title to look it up by."])
        try:
            doi, score = _search_title(con, " ".join(x for x in (title, f.get("author", "")[:80], f.get("year", "")) if x))
        except RuntimeError as e2:
            return dict(out, status="error", issues=[str(e2)])
        if not doi:
            return dict(out, status="not found", issues=["No published record matches this title."])
        found_by = doi
    errs = []
    try:
        rec = dict(_arxiv(con, aid), arxiv=aid) if aid and not doi else _crossref(con, doi)
    except RuntimeError as e1:
        errs.append(e1)
        try:
            rec = dict(_openalex(con, doi), doi=doi) if doi else None
        except RuntimeError as e2:
            errs.append(e2)
            rec = None
    if not rec:
        if errs and not all(_missing(e) for e in errs):
            return dict(out, status="error", issues=["Could not look it up just now (%s)." % next(e for e in errs if not _missing(e))])
        return dict(out, status="not found", issues=["%s has no record at Crossref, OpenAlex or arXiv." % (doi or aid)])
    sim = difflib.SequenceMatcher(None, re.sub(r"\W+", " ", title.lower()), re.sub(r"\W+", " ", (rec.get("title") or "").lower())).ratio() if title else 1
    if title and sim < 0.8:
        out["issues"].append("Title differs from the record: \u201c%s\u201d." % rec.get("title"))
    y = re.search(r"(?:19|20)\d{2}", f.get("year", "") or f.get("date", ""))
    if y and rec.get("year") and abs(int(y.group(0)) - int(rec["year"])) > 1:
        out["issues"].append("Year %s; the record says %s." % (y.group(0), rec["year"]))
    fam = [x.lower() for x in (rec.get("family") or [a.split()[-1] for a in rec.get("authors", []) if a]) if x]
    if fam and f.get("author") and fam[0] not in f["author"].lower():
        out["issues"].append("First author differs: the record lists %s first." % (rec.get("authors") or ["?"])[0])
    if rec.get("updates") or rec.get("is_retracted"):
        out["issues"].append("The record has %s: check for a retraction or correction." % (", ".join(rec.get("updates") or []) or "a retraction"))
    out["record"] = {"title": rec.get("title"), "year": rec.get("year"), "venue": rec.get("venue"), "doi": rec.get("doi") or doi,
                     "authors": ", ".join(rec.get("authors", [])[:4])}
    if found_by:
        out["suggest_doi"] = found_by
        out["issues"].insert(0, "The entry has no DOI; the matching record's DOI is %s." % found_by)
    out["status"] = "mismatch" if any(not i.startswith("The entry has no DOI") for i in out["issues"]) else "verified"
    return out


def typst_as_latex(typ, keys):
    """A Typst source in the shape check_manuscript reads: citations (@key and #cite(<key>) for keys in the
    bibliography; other @refs point at labels) become \\cite{key}, and the rest of the markup is stripped to text."""
    low = {k.lower() for k in keys}
    t = re.sub(r"(?m)//.*$|/\*[\s\S]*?\*/", " ", typ or "")
    t = re.sub(r"#cite\(\s*<([^>]+)>[^)]*\)", lambda m: "\\cite{%s}" % m.group(1), t)
    t = re.sub(r"(?<![\w.])@([\w:.-]*\w)(?:\[[^\]]*\])?", lambda m: "\\cite{%s}" % m.group(1) if m.group(1).lower() in low else " ", t)
    t = re.sub(r"\$[^$]*\$", " [equation] ", t)
    t = re.sub(r"(?m)^\s*=+\s.*$", "\n", t)  # headings
    t = re.sub(r"(?m)^\s*#(set|show|import|let|include|bibliography)\b.*$", "\n", t)
    t = re.sub(r"<[\w:.-]+>", " ", t)  # labels
    t = re.sub(r"[*_]", "", t)
    return "\\begin{document}\n" + t


def check_manuscript(con, entries, tex_files, progress):
    """Every bibliography entry against its record, then every sentence that \\cites against the cited sources."""
    by_key = {e["key"].lower(): e for e in entries if e.get("key")}
    used = []
    claims = []
    for name, tex in tex_files:
        body = tex.split("\\begin{document}", 1)[-1]
        body = re.sub(r"\\begin\{thebibliography\}[\s\S]*?\\end\{thebibliography\}", " ", body)
        for para in re.split(r"\n\s*\n", body):
            if not CITE.search(para):
                continue
            keyed = CITE.sub(lambda m: " [[cite:%s]] " % m.group(1), para)
            for s in sentences(plain_latex(keyed)):
                keys = [k.strip() for grp in re.findall(r"\[\[cite:([^\]]+)\]\]", s) for k in grp.split(",") if k.strip()]
                if keys:
                    used += keys
                    claims.append({"file": name, "text": re.sub(r"\s*\[\[cite:[^\]]+\]\]", "", s).strip(), "keys": keys})
    refs_out = []
    order = list(dict.fromkeys(k.lower() for k in used)) + [k for k in by_key if k not in {u.lower() for u in used}]
    for i, k in enumerate(order[:150]):
        e = by_key.get(k)
        progress("Reference %d of %d" % (i + 1, min(len(order), 150)))
        if not e:
            refs_out.append({"key": k, "status": "missing", "issues": ["Cited in the text but not in any .bib file of the project."]})
            continue
        r = verify_entry(con, e)
        r["cited"] = k in {u.lower() for u in used}
        refs_out.append(r)
    rec_by_key = {r["key"].lower(): r for r in refs_out if r.get("record")}
    items = []
    for i, c in enumerate(claims[:60]):
        progress("Cited sentence %d of %d" % (i + 1, min(len(claims), 60)))
        item = {"text": c["text"], "file": c["file"], "sources": []}
        for k in c["keys"][:4]:
            r = rec_by_key.get(k.lower())
            entry = {"cite": {"kind": "key", "id": k}, "status": "found" if r else "not found", "how": "\\cite{%s}" % k, "issues": []}
            if not r:
                ref = next((x for x in refs_out if x["key"].lower() == k.lower()), None)
                if ref and ref["status"] == "error":
                    entry["status"], entry["issues"] = "error", ["The reference could not be looked up: %s" % "; ".join(ref["issues"])]
                elif ref and ref["status"] == "missing":
                    entry["status"], entry["issues"] = "missing", ["This key is not in any .bib file of the project."]
                else:
                    entry["issues"] = ["This reference has no published record (see References above)."]
                item["sources"].append(entry)
                continue
            rec = dict(r["record"])
            entry["record"] = rec
            _, _, aid = entry_identifiers(by_key.get(k.lower(), {}))
            rec2 = dict(rec, arxiv=aid or arxiv_id(rec.get("doi") or ""))
            try:
                src = source_text(con, rec2)
            except RuntimeError as e:
                src = {"kind": "none", "text": "", "url": "", "via": "", "tried": [str(e)]}
            entry["text_kind"], entry["text_url"], entry["text_via"] = src["kind"], src.get("url", ""), src.get("via", "")
            entry.update(judge(c["text"], src))
            item["sources"].append(entry)
        items.append(item)
    rc = {}
    for r in refs_out:
        rc[r["status"]] = rc.get(r["status"], 0) + 1
    return {"references": refs_out, "items": items, "uncited": [], "summary": dict(summarize(items, []), references=rc),
            "truncated": len(claims) > 60}


# ---------------------------------------------------------------- background jobs
def start(db_factory, kind, label, run):
    """Run a check in the background; the page polls it by id."""
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "kind": kind, "label": label, "status": "running", "progress": "Starting", "result": None, "error": "",
           "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with JOBS_LOCK:
        JOBS[jid] = job
        for old in sorted(JOBS, key=lambda j: JOBS[j].get("t", 0))[:-30]:
            JOBS.pop(old, None)
    job["t"] = time.time()

    def work():
        import ailog
        ailog.set_purpose(kind)  # model calls made by this job are recorded under its kind
        with RUNNING:
            con = db_factory()
            try:
                _save(con, job, label)  # running: if the desk stops now, the row says it was interrupted
                job["result"] = run(con, lambda p: job.__setitem__("progress", p))
                job["status"] = "done"
                _save(con, job, label)
            except Exception as e:  # noqa: BLE001  (reported to the page, and kept)
                log.exception("check failed")
                job["status"], job["error"] = "failed", str(e)
                try:
                    _save(con, job, label)
                except Exception:  # noqa: BLE001
                    pass
            finally:
                con.close()
    threading.Thread(target=work, daemon=True).start()
    return job


def get(jid, db_factory=None):
    """A job by id: from memory while the desk runs, else from its row (finished, failed or interrupted)."""
    job = JOBS.get(jid)
    if job:
        return {k: v for k, v in job.items() if k != "t"}
    if db_factory:
        con = db_factory()
        try:
            r = con.execute("SELECT * FROM checks WHERE id=?", (jid,)).fetchone()
        finally:
            con.close()
        if r:
            try:
                result = json.loads(r["result"]) if r["result"] else None
            except ValueError:  # a row cut short before 0.36.2
                result = None
            return {"id": jid, "kind": r["kind"], "label": r["label"], "status": r["status"] or "done", "progress": "",
                    "result": result, "error": r["error"] or ""}
    raise KeyError("That check is no longer available. Run it again.")
