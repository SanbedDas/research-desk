"""Research Desk tools for Feynman: a small MCP server (JSON-RPC over stdin/stdout, standard library only).

Feynman (Pi) starts it from ~/.feynman/agent/mcp.json once the user installs "Research Desk tools" on the Skills page.
It gives the model two kinds of tools:

* the user's desk, through the local Research Desk server: search the Library, Notes and Equations; add a paper; save
  a note; list LaTeX projects; add text or a reference to a paper. It only ever adds: nothing is deleted or overwritten.
* scholarly sources: OpenAlex, Semantic Scholar, PubMed, Europe PMC and INSPIRE search; paper details from Crossref,
  OpenAlex and Unpaywall; citations both ways; and a citation check that compares a reference with its real record.

Every call is visible in the chat (Activity panel), like any other tool Feynman uses.
"""
import difflib
import time
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1.0"
DESK = os.environ.get("RESEARCH_DESK_URL", "http://127.0.0.1:8780").rstrip("/")
EMAIL = os.environ.get("RESEARCH_DESK_EMAIL", "")
UA = "ResearchDesk/%s (+https://github.com/SanbedDas/research-desk%s)" % (VERSION, "; mailto:" + EMAIL if EMAIL else "")
TIMEOUT = 25


# ---------------------------------------------------------------- HTTP
def http_json(url, data=None, desk=False):
    headers = {"User-Agent": UA, "Accept": "application/json"}
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if desk:
        headers["X-Desk"] = "1"
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise

            time.sleep(2.5)  # rate-limited (Semantic Scholar without a key): one patient retry
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise RuntimeError("%s is limiting requests right now; try again in a minute, or use source=openalex."
                               % urllib.parse.urlsplit(url).netloc)
        try:
            msg = json.loads(e.read() or b"{}").get("error")
        except ValueError:
            msg = None
        raise RuntimeError(msg or "HTTP %d from %s" % (e.code, urllib.parse.urlsplit(url).netloc))
    except urllib.error.URLError as e:
        where = "Research Desk (is the app running?)" if desk else urllib.parse.urlsplit(url).netloc
        raise RuntimeError("Could not reach %s: %s" % (where, getattr(e, "reason", e)))
    return json.loads(raw or b"null")


def desk_get(path):
    return http_json(DESK + path, desk=True)


def desk_post(path, data):
    return http_json(DESK + path, data or {}, desk=True)


def words(q):
    return [w for w in re.split(r"\W+", (q or "").lower()) if w]


def matches(fields, q):
    hay = " ".join(str(f or "") for f in fields).lower()
    return all(w in hay for w in words(q))


def clip(s, n=400):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n] + "…"


# ---------------------------------------------------------------- the desk
def library_search(query="", limit=10):
    papers = desk_get("/api/library").get("papers", [])
    hits = [p for p in papers if matches([p.get("title"), p.get("authors"), p.get("doi"), p.get("tags"), p.get("notes"),
                                           p.get("venue"), p.get("abstract")], query)]
    return [{"id": p["id"], "title": p.get("title"), "authors": p.get("authors"), "year": p.get("year"), "doi": p.get("doi"),
             "venue": p.get("venue"), "url": p.get("url"), "tags": p.get("tags"), "notes": clip(p.get("notes"), 300)}
            for p in hits[:max(1, min(int(limit or 10), 50))]]


def research_projects(query=""):
    ps = desk_get("/api/research").get("projects", [])
    return [{"id": p["id"], "title": p["title"], "question": p.get("question"), "hypothesis": p.get("hypothesis"), "status": p["status"],
             "items": p.get("counts"), "updated": p.get("updated")} for p in ps if matches([p["title"], p.get("question"), p.get("hypothesis")], query)]


def research_project(project):
    ps = desk_get("/api/research").get("projects", [])
    p = next((x for x in ps if x["id"] == project), None) or next((x for x in ps if project.strip().lower() in x["title"].lower()), None)
    if not p:
        raise RuntimeError("No research project matches %r." % project)
    return desk_get("/api/research/context/" + urllib.parse.quote(p["id"]))


def library_add(ref):
    r = desk_post("/api/library/add", {"ref": ref})
    return {"added": True, "id": r.get("id"), "title": r.get("title")}


def notes_search(query="", limit=10):
    d = desk_get("/api/notes")
    folders = {f["id"]: f["name"] for f in d.get("folders", [])}
    hits = [n for n in d.get("notes", []) if matches([n.get("title"), n.get("body"), n.get("tags"), folders.get(n.get("folder"))], query)]
    return [{"id": n["id"], "title": n.get("title"), "folder": folders.get(n.get("folder"), ""), "tags": n.get("tags"),
             "updated": n.get("updated"), "body": clip(n.get("body"), 1200)} for n in hits[:max(1, min(int(limit or 10), 30))]]


def note_save(title, body, folder="", tags=""):
    fid = ""
    if folder:
        d = desk_get("/api/notes")
        f = next((x for x in d.get("folders", []) if x["name"].lower() == folder.strip().lower()), None)
        fid = f["id"] if f else desk_post("/api/notes/folder", {"name": folder.strip()})["folder"]["id"]
    r = desk_post("/api/notes/save", {"title": title, "body": body, "tags": tags, "folder": fid})
    return {"saved": True, "id": r["note"]["id"], "title": r["note"]["title"], "folder": folder or "Unfiled",
            "where": "Desk → Notes"}


def equations_search(query="", limit=10):
    eqs = desk_get("/api/equations").get("equations", [])
    hits = [e for e in eqs if matches([e.get("title"), e.get("latex"), e.get("tags"), e.get("notes")], query)]
    return [{"title": e.get("title"), "latex": e.get("latex"), "tags": e.get("tags"), "notes": clip(e.get("notes"), 300)}
            for e in hits[:max(1, min(int(limit or 10), 50))]]


def write_projects():
    return [{"id": p["id"], "name": p["name"], "main": p.get("main"), "updated": p.get("updated")}
            for p in desk_get("/api/tex/projects").get("projects", [])]


def _project(project):
    ps = desk_get("/api/tex/projects").get("projects", [])
    p = next((x for x in ps if x["id"] == project), None) or next((x for x in ps if x["name"].lower() == str(project).lower()), None)
    if not p:
        raise RuntimeError("No LaTeX project called %r. Use write_projects to list them." % project)
    return p


def write_add_text(project, text, file=""):
    p = _project(project)
    path = file or p.get("main") or "main.tex"
    cur = desk_get("/api/tex/file?p=%s&path=%s" % (urllib.parse.quote(p["id"]), urllib.parse.quote(path))).get("text", "")
    block = "\n%% --- added by Feynman ---\n" + str(text).strip("\n") + "\n"
    i = cur.rfind("\\end{document}")
    new = cur[:i].rstrip("\n") + "\n" + block + "\n" + cur[i:] if i >= 0 else cur.rstrip("\n") + "\n" + block
    desk_post("/api/tex/save", {"p": p["id"], "path": path, "text": new})
    return {"added": True, "project": p["name"], "file": path,
            "where": "before \\end{document}" if i >= 0 else "at the end", "lines": block.count("\n")}


def write_add_reference(project, ref):
    p = _project(project)
    r = desk_post("/api/tex/refs-add", {"p": p["id"], "ref": ref})
    keys = r.get("added") or []
    if not keys and r.get("skipped"):
        return {"added": False, "note": "Already in the paper's references.", "skipped": r["skipped"]}
    return {"added": bool(keys), "cite": "\\cite{%s}" % ",".join(keys), "bib": r.get("bib")}


# ---------------------------------------------------------------- scholarly sources
def _oa_abstract(inv):
    if not inv:
        return ""
    pos = sorted((i, w) for w, idx in inv.items() for i in idx)
    return " ".join(w for _, w in pos)


def _openalex_work(w):
    loc = w.get("best_oa_location") or {}
    return {"title": w.get("title"), "year": w.get("publication_year"),
            "authors": ", ".join(a["author"]["display_name"] for a in (w.get("authorships") or [])[:6] if a.get("author")),
            "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name"),
            "doi": (w.get("doi") or "").replace("https://doi.org/", "") or None, "openalex": w.get("id"),
            "cited_by": w.get("cited_by_count"), "open_access_url": loc.get("pdf_url") or loc.get("landing_page_url"),
            "abstract": clip(_oa_abstract(w.get("abstract_inverted_index")), 700)}


def scholarly_search(query, source="openalex", limit=8, year_from=None):
    n = max(1, min(int(limit or 8), 25))
    q = urllib.parse.quote(query)
    source = (source or "openalex").lower().replace(" ", "_")
    if source == "openalex":
        url = "https://api.openalex.org/works?search=%s&per-page=%d" % (q, n)
        if year_from:
            url += "&filter=from_publication_date:%d-01-01" % int(year_from)
        if EMAIL:
            url += "&mailto=" + urllib.parse.quote(EMAIL)
        return [_openalex_work(w) for w in http_json(url).get("results", [])]
    if source == "semantic_scholar":
        url = ("https://api.semanticscholar.org/graph/v1/paper/search?query=%s&limit=%d&fields=title,authors,year,venue,"
               "externalIds,citationCount,abstract,openAccessPdf,url" % (q, n))
        if year_from:
            url += "&year=%d-" % int(year_from)
        out = []
        for p in http_json(url).get("data", []) or []:
            ids = p.get("externalIds") or {}
            out.append({"title": p.get("title"), "year": p.get("year"), "venue": p.get("venue"),
                        "authors": ", ".join(a.get("name", "") for a in (p.get("authors") or [])[:6]),
                        "doi": ids.get("DOI"), "arxiv": ids.get("ArXiv"), "cited_by": p.get("citationCount"),
                        "open_access_url": (p.get("openAccessPdf") or {}).get("url"), "url": p.get("url"),
                        "abstract": clip(p.get("abstract"), 700)})
        return out
    if source == "pubmed":
        term = query + (" AND %d:3000[dp]" % int(year_from) if year_from else "")
        ids = http_json("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&retmode=json&retmax=%d&term=%s"
                        % (n, urllib.parse.quote(term)))["esearchresult"].get("idlist", [])
        if not ids:
            return []
        res = http_json("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id=" + ",".join(ids))["result"]
        out = []
        for i in ids:
            r = res.get(i) or {}
            doi = next((a["value"] for a in r.get("articleids", []) if a.get("idtype") == "doi"), None)
            out.append({"title": r.get("title"), "year": (r.get("pubdate") or "")[:4], "venue": r.get("fulljournalname"),
                        "authors": ", ".join(a.get("name", "") for a in (r.get("authors") or [])[:6]), "doi": doi,
                        "pmid": i, "url": "https://pubmed.ncbi.nlm.nih.gov/%s/" % i})
        return out
    if source == "europepmc":
        term = query + (" AND PUB_YEAR:[%d TO 3000]" % int(year_from) if year_from else "")
        d = http_json("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=core&pageSize=%d&query=%s"
                      % (n, urllib.parse.quote(term)))
        return [{"title": r.get("title"), "year": r.get("pubYear"), "venue": r.get("journalTitle"), "authors": clip(r.get("authorString"), 200),
                 "doi": r.get("doi"), "pmid": r.get("pmid"), "cited_by": r.get("citedByCount"),
                 "open_access_url": next((u["url"] for u in ((r.get("fullTextUrlList") or {}).get("fullTextUrl") or [])
                                          if u.get("availabilityCode") == "OA"), None),
                 "abstract": clip(r.get("abstractText"), 700)} for r in (d.get("resultList") or {}).get("result", [])]
    if source == "inspire":
        d = http_json("https://inspirehep.net/api/literature?size=%d&q=%s&fields=titles,authors.full_name,dois,arxiv_eprints,"
                      "citation_count,publication_info,abstracts" % (n, q))
        out = []
        for h in (d.get("hits") or {}).get("hits", []):
            m = h.get("metadata") or {}
            out.append({"title": ((m.get("titles") or [{}])[0]).get("title"),
                        "authors": ", ".join(a.get("full_name", "") for a in (m.get("authors") or [])[:6]),
                        "year": ((m.get("publication_info") or [{}])[0]).get("year"),
                        "doi": ((m.get("dois") or [{}])[0]).get("value"), "arxiv": ((m.get("arxiv_eprints") or [{}])[0]).get("value"),
                        "cited_by": m.get("citation_count"), "abstract": clip(((m.get("abstracts") or [{}])[0]).get("value"), 700),
                        "url": "https://inspirehep.net/literature/%s" % h.get("id")})
        return out
    raise RuntimeError("Unknown source %r. Use openalex, semantic_scholar, pubmed, europepmc or inspire." % source)


def _crossref(doi):
    m = http_json("https://api.crossref.org/works/" + urllib.parse.quote(doi))["message"]
    year = next((m[k]["date-parts"][0][0] for k in ("published-print", "published-online", "issued") if m.get(k, {}).get("date-parts")), None)
    return {"doi": m.get("DOI"), "title": re.sub(r"<[^>]+>", "", (m.get("title") or [""])[0]), "year": year,
            "journal": (m.get("container-title") or [""])[0], "volume": m.get("volume"), "issue": m.get("issue"),
            "pages": m.get("page"), "publisher": m.get("publisher"), "type": m.get("type"),
            "authors": ", ".join(" ".join(x for x in (a.get("given"), a.get("family")) if x) for a in (m.get("author") or [])[:10]),
            "retracted_or_updated": [u.get("type") for u in m.get("update-to", [])] or None}


def _doi_of(identifier):
    s = str(identifier or "").strip()
    m = re.search(r"(10\.\d{4,9}/\S+)", s)
    if m:
        return m.group(1).rstrip(".")
    m = re.search(r"(\d{4}\.\d{4,5})", s)
    if m:
        return "10.48550/arXiv." + m.group(1)
    return None


def paper_details(identifier):
    doi = _doi_of(identifier)
    if not doi:
        raise RuntimeError("Give a DOI (10.…) or an arXiv id (e.g. 2401.01234).")
    out = {"doi": doi}
    try:
        out.update(_crossref(doi))
    except RuntimeError as e:
        out["crossref"] = str(e)
    try:
        w = http_json("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi))
        ow = _openalex_work(w)
        out.update({k: v for k, v in ow.items() if v and not out.get(k)})
        out["cited_by"] = ow["cited_by"]
    except RuntimeError:
        pass
    if EMAIL:
        try:
            u = http_json("https://api.unpaywall.org/v2/%s?email=%s" % (urllib.parse.quote(doi), urllib.parse.quote(EMAIL)))
            best = u.get("best_oa_location") or {}
            out["open_access_url"] = best.get("url_for_pdf") or best.get("url") or out.get("open_access_url")
            out["oa_status"] = u.get("oa_status")
        except RuntimeError:
            pass
    return out


def citations(identifier, direction="cited_by", limit=10):
    doi = _doi_of(identifier)
    if not doi:
        raise RuntimeError("Give a DOI or an arXiv id.")
    w = http_json("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi))
    wid = w["id"].rsplit("/", 1)[-1]
    n = max(1, min(int(limit or 10), 25))
    if direction == "references":
        ids = [r.rsplit("/", 1)[-1] for r in (w.get("referenced_works") or [])[:n]]
        if not ids:
            return []
        res = http_json("https://api.openalex.org/works?filter=openalex:%s&per-page=%d" % ("|".join(ids), n)).get("results", [])
    else:
        res = http_json("https://api.openalex.org/works?filter=cites:%s&sort=cited_by_count:desc&per-page=%d" % (wid, n)).get("results", [])
    return [_openalex_work(x) for x in res]


def _sim(a, b):
    na = re.sub(r"\W+", " ", (a or "").lower()).strip()
    nb = re.sub(r"\W+", " ", (b or "").lower()).strip()
    return difflib.SequenceMatcher(None, na, nb).ratio() if na and nb else 0.0


def verify_citation(doi="", title="", first_author="", year=None):
    """Compare a reference with the real record. verified / mismatch / not found, with what differs."""
    if doi:
        d = _doi_of(doi)
        try:
            rec = _crossref(d)
        except RuntimeError:
            return {"verdict": "not found", "reason": "No record for DOI %s at Crossref." % d}
        issues = []
        if title and _sim(title, rec["title"]) < 0.8:
            issues.append("title differs: the DOI belongs to %r" % rec["title"])
        if year and rec["year"] and abs(int(year) - int(rec["year"])) > 1:
            issues.append("year differs: the record says %s" % rec["year"])
        if first_author and first_author.split()[-1].lower() not in rec["authors"].lower():
            issues.append("first author not found among %s" % clip(rec["authors"], 120))
        if rec.get("retracted_or_updated"):
            issues.append("the record has updates: %s (check for retraction or correction)" % rec["retracted_or_updated"])
        return {"verdict": "mismatch" if issues else "verified", "issues": issues, "record": rec}
    if not title:
        raise RuntimeError("Give a DOI, or at least a title.")
    cands = []  # (title, doi) from Crossref and OpenAlex: each search misses papers the other finds
    q = urllib.parse.quote(" ".join(x for x in (title, first_author) if x))
    try:
        cands += [((it.get("title") or [""])[0], it.get("DOI")) for it in
                  http_json("https://api.crossref.org/works?rows=10&query.bibliographic=" + q)["message"].get("items", [])]
    except RuntimeError:
        pass
    try:
        url = "https://api.openalex.org/works?per-page=8&filter=title.search:" + urllib.parse.quote(re.sub(r"[,:|]", " ", title))
        if year:
            url += ",publication_year:%d-%d" % (int(year) - 1, int(year) + 1)
        cands += [(w.get("title"), (w.get("doi") or "").replace("https://doi.org/", "")) for w in http_json(url).get("results", [])]
    except RuntimeError:
        pass
    best, score = None, 0.0
    for t, d in cands:
        sc = _sim(title, t)
        if d and sc > score:
            best, score = d, sc
    if not best or score < 0.75:
        return {"verdict": "not found", "reason": "No record matches this title closely (best similarity %.2f)." % score}
    rec = _crossref(best)
    issues = []
    if year and rec["year"] and abs(int(year) - int(rec["year"])) > 1:
        issues.append("year differs: the record says %s" % rec["year"])
    return {"verdict": "mismatch" if issues else "verified", "match_similarity": round(score, 2), "issues": issues, "record": rec}


# ---------------------------------------------------------------- MCP plumbing
S = lambda **p: {"type": "object", "properties": p, "additionalProperties": False}
STR = lambda d: {"type": "string", "description": d}
INT = lambda d: {"type": "integer", "description": d}
TOOLS = {
    "library_search": (library_search, "Search the user's Research Desk Library (papers they saved, with their notes and tags). Empty query lists recent papers.",
                       S(query=STR("Words to look for in title, authors, DOI, tags, notes"), limit=INT("Max results (default 10)"))),
    "library_add": (library_add, "Add a paper to the user's Library by DOI, arXiv id or link. Only when the user wants it saved.",
                    dict(S(ref=STR("DOI, arXiv id or URL")), required=["ref"])),
    "notes_search": (notes_search, "Search the user's Notes (their own ideas and plans, in folders).",
                     S(query=STR("Words to look for"), limit=INT("Max results (default 10)"))),
    "note_save": (note_save, "Save a new note in the user's Notes (Markdown with LaTeX). Only when the user asks to save or keep something.",
                  dict(S(title=STR("Note title"), body=STR("Note text in Markdown"), folder=STR("Folder name (created if missing); optional"),
                         tags=STR("Comma-separated tags; optional")), required=["title", "body"])),
    "equations_search": (equations_search, "Search the user's saved Equations library (LaTeX).",
                         S(query=STR("Words or LaTeX to look for"), limit=INT("Max results"))),
    "research_projects": (research_projects, "List the user's research projects (Research page): title, question, hypothesis, status, item counts.",
                          S(query=STR("Words to look for; empty lists all"))),
    "research_project": (research_project, "One research project in full: question, hypothesis, claims, results, methods, assumptions, open questions, files, how they link (supports, contradicts...) and the recent timeline. Read it before advising on the project.",
                         dict(S(project=STR("Project title (or part of it) or id")), required=["project"])),
    "write_projects": (write_projects, "List the user's LaTeX papers in Research Desk Write.", S()),
    "write_add_text": (write_add_text, "Add LaTeX text to one of the user's papers (inserted before \\end{document}, or at the end of another file). Only when the user asks.",
                       dict(S(project=STR("Project name or id"), text=STR("LaTeX to add"), file=STR("File in the project; default the main file")),
                            required=["project", "text"])),
    "write_add_reference": (write_add_reference, "Add a reference (DOI or arXiv id) to one of the user's papers; returns the \\cite command.",
                            dict(S(project=STR("Project name or id"), ref=STR("DOI or arXiv id")), required=["project", "ref"])),
    "scholarly_search": (scholarly_search, "Search scholarly literature. Sources: openalex (default, broad), semantic_scholar (influence), pubmed and europepmc (biomedicine), inspire (high-energy physics). Returns titles, authors, years, DOIs, citation counts, abstracts, open-access links.",
                         dict(S(query=STR("Search terms"), source=STR("openalex | semantic_scholar | pubmed | europepmc | inspire"),
                                limit=INT("Max results (default 8, max 25)"), year_from=INT("Only papers from this year on")), required=["query"])),
    "paper_details": (paper_details, "Full record for a paper by DOI or arXiv id: Crossref metadata, citation count, abstract and an open-access link if one exists.",
                      dict(S(identifier=STR("DOI or arXiv id")), required=["identifier"])),
    "citations": (citations, "Papers that cite a paper (cited_by, most cited first) or that it cites (references), from OpenAlex.",
                  dict(S(identifier=STR("DOI or arXiv id"), direction=STR("cited_by (default) or references"), limit=INT("Max results")),
                       required=["identifier"])),
    "verify_citation": (verify_citation, "Check a reference against its real record (Crossref). Give a DOI, or a title with first author and year. Returns verified / mismatch / not found and what differs. Use before citing anything.",
                        S(doi=STR("DOI, if known"), title=STR("Title as cited"), first_author=STR("First author's surname"), year=INT("Year as cited"))),
}
INSTRUCTIONS = ("Research Desk tools: the user's own Library, Notes, Equations, research projects and LaTeX papers, plus scholarly databases and a "
                "citation checker. Prefer these over general web search for papers; verify references with verify_citation "
                "before citing them; only save or add to the user's desk when they ask.")


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        pv = (msg.get("params") or {}).get("protocolVersion") or "2025-06-18"
        return {"protocolVersion": pv, "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "research-desk", "version": VERSION}, "instructions": INSTRUCTIONS}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": n, "description": d, "inputSchema": s} for n, (_, d, s) in TOOLS.items()]}
    if method == "tools/call":
        p = msg.get("params") or {}
        name, args = p.get("name"), p.get("arguments") or {}
        if name not in TOOLS:
            return {"content": [{"type": "text", "text": "Unknown tool %r." % name}], "isError": True}
        try:
            out = TOOLS[name][0](**args)
            return {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=1)}]}
        except TypeError as e:
            return {"content": [{"type": "text", "text": "Bad arguments: %s" % e}], "isError": True}
        except Exception as e:  # network trouble, desk not running, bad DOI: tell the model plainly
            return {"content": [{"type": "text", "text": "Error: %s" % e}], "isError": True}
    if mid is None:
        return None  # a notification
    raise LookupError(method)


def main():
    out = sys.stdout.buffer
    for line in sys.stdin.buffer:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except ValueError:
            continue
        mid = msg.get("id")
        try:
            res = handle(msg)
            if mid is None:
                continue
            reply = {"jsonrpc": "2.0", "id": mid, "result": res}
        except LookupError:
            reply = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}}
        except Exception as e:
            reply = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}}
        out.write((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
        out.flush()


if __name__ == "__main__":
    main()
