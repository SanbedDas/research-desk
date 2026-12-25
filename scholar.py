"""Search the literature, the way Google Scholar does: words, "exact phrases", -excluded words, author:, intitle:,
a year range, sorted by relevance, date or citations; each result with its authors, venue, a snippet, an open PDF,
Cited by, Related articles, All versions, a citation to copy, and Save to your library.

From OpenAlex (250 million works, CC0); when OpenAlex's free daily allowance is used up, from Crossref (the DOI
registry: journal papers, no preprints, no Cited by lists). Google Scholar itself has no API and does not allow
automated searches, so it is not used. Searches are kept for a day."""
import json
import re
import unicodedata
import urllib.parse

import journals
import library
import refs

PER_PAGE = 20
SEL = ("id,doi,title,relevance_score,publication_year,publication_date,authorships,primary_location,best_oa_location,open_access,"
       "cited_by_count,abstract_inverted_index,related_works,ids,type,locations_count")


def parse(q):
    """Scholar's syntax -> (OpenAlex search text, author, title words, plain words for the snippet)."""
    q = " ".join(str(q or "").split())[:400]
    author = title = ""
    m = re.search(r'\bauthor:\s*("([^"]+)"|(\S+))', q, re.I)
    if m:
        author = m.group(2) or m.group(3)
        q = (q[:m.start()] + q[m.end():]).strip()
    m = re.search(r'\bintitle:\s*("([^"]+)"|(\S+))', q, re.I)
    if m:
        title = m.group(2) or m.group(3)
        q = (q[:m.start()] + q[m.end():]).strip()
    q = re.sub(r"(^|\s)-(\"[^\"]+\"|\S+)", r"\1NOT \2", q)  # -word -> NOT word
    q = re.sub(r"\bor\b", "OR", q)
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", re.sub(r"NOT\s+(\"[^\"]+\"|\S+)", "", q + " " + title))
             if w.upper() not in ("AND", "OR", "NOT")]
    return q.strip(), author.strip(), title.strip(), words


# How people write journals in citations, where the words alone would not find them
JOURNALS = {"prl": "Physical Review Letters", "pre": "Physical Review E", "prx": "Physical Review X", "pra": "Physical Review A",
            "prb": "Physical Review B", "prd": "Physical Review D", "prr": "Physical Review Research", "rmp": "Reviews of Modern Physics",
            "pnas": "Proceedings of the National Academy of Sciences", "jacs": "Journal of the American Chemical Society",
            "ncb": "Nature Cell Biology", "jcb": "Journal of Cell Biology", "jfm": "Journal of Fluid Mechanics",
            "jcp": "Journal of Chemical Physics", "njp": "New Journal of Physics", "bpj": "Biophysical Journal",
            "mboc": "Molecular Biology of the Cell", "epl": "Europhysics Letters", "jstat": "Journal of Statistical Mechanics",
            "arcmp": "Annual Review of Condensed Matter Physics", "nar": "Nucleic Acids Research", "plos": "PLoS"}
SMALL = {"a", "an", "the", "of", "in", "on", "and", "for", "to", "by", "with", "at", "from", "et", "al", "is", "are", "vs"}


def fold(t):
    """Lower case without accents: Maître -> maitre."""
    return "".join(c for c in unicodedata.normalize("NFKD", str(t or "")) if not unicodedata.combining(c)).lower()


def citation(q):
    """Read a query written as a citation ("Maître et al., Nat Cell Biol 2015", "Toner Tu 1998 PRL"):
    {authors, year, rest} or None. The rest is journal and title words, told apart later by what they match."""
    q = " ".join(str(q or "").split())
    if not q or re.search(r'\b(author|intitle):|"|(^|\s)-\S|\bOR\b', q):
        return None  # Scholar's own syntax: searched as written
    ym = re.search(r"\(?\b(1[89]\d\d|20\d\d)[a-z]?\b\)?", q)
    etal = re.search(r"\bet\.?\s*al\b\.?", q, re.I)
    if not ym and not etal:
        return None
    year = int(ym.group(1)) if ym else None
    body = (q[:ym.start()] + " " + q[ym.end():]) if ym else q
    name = r"[^\W\d_][\w'’\-]*"
    if etal:
        who, rest = body[:etal.start()], body[etal.end():]
    elif "," in body:
        who, rest = body.split(",", 1)
    elif ym:
        who, rest = q[:ym.start()], q[ym.end():]
    else:
        return None
    authors = [w for w in re.findall(name, who) if w[0].isupper() and fold(w) not in SMALL and not re.fullmatch(r"[A-Z]\.?", w)
               and fold(w) not in JOURNALS]
    rest = (" ".join(w for w in re.findall(name, who) if w not in authors and fold(w) not in SMALL) + " " + rest)
    rest = " ".join(w for w in re.findall(r"[^\W_][\w\-]*", rest) if len(w) > 1 and not w.isdigit())  # no initials, volume, pages
    if not authors or len(authors) > 4:
        return None
    return {"authors": authors, "year": year, "rest": rest.strip()}


def _expand(text):
    return " ".join(JOURNALS.get(fold(w), w) for w in text.split())


def _fit(it, c):
    """How well a paper fits the citation: the share of its words found where they belong (author names, year,
    journal, title), with a little more for the right first author, the exact year and the whole journal."""
    names = [fold(n).replace(",", " ").split() for n in it.get("authors_all") or []]
    sur = [re.split(r"[\s\-]", n[-1]) + [n[-1]] for n in names if n]
    title = re.findall(r"\w+", fold(it.get("title")))
    venue = re.findall(r"\w+", fold(it.get("venue")))
    toks = [fold(a) for a in c["authors"]] + [w for w in re.findall(r"\w+", fold(c["rest"])) if w not in SMALL]
    got, used, bonus = 0.0, set(), 0.0
    for i, t in enumerate(toks):
        if i < len(c["authors"]):
            hit = [k for k, s in enumerate(sur) if t in s]
            got += 2 if hit else 1 if t in title else 0  # a name counts twice; a capitalised title word read as one, once
            it["_who"] = it.get("_who") or bool(hit)
            bonus += 0.15 if i == 0 and hit and hit[0] == 0 else 0
            continue
        if t in JOURNALS:
            full = re.findall(r"\w+", fold(JOURNALS[t]))
            ok = all(f in venue for f in full)
            used.update(full if ok else [])
        else:
            ok = next((v for v in venue if v == t or (len(t) >= 3 and v.startswith(t))), None)
            used.add(ok) if ok else None
            ok = ok or any(w == t or (len(t) >= 4 and w.startswith(t)) for w in title)
        got += 1 if ok else 0
    n = len(toks) + len(c["authors"]) + (1 if c["year"] else 0)
    if c["year"] and it.get("year"):
        d = abs(int(it["year"]) - c["year"])
        got += 1 if d == 0 else 0.5 if d == 1 else 0
        bonus += 0.1 if d == 0 else 0
    if venue and used:
        bonus += 0.1 * len([v for v in venue if v in used and v not in SMALL]) / max(1, len([v for v in venue if v not in SMALL]))
    return (got / max(1, n) + bonus) * (1 if it.get("_who") else 0.6)  # none of the authors named: unlikely the paper


def _cite_search(con, cfg, q, c, words, ylo, yhi, oa, sort, page, plain):
    """Find a paper from its citation, as Google Scholar does: ask Crossref (made for matching references) with the
    author, year and journal in their own fields and with the whole line, add the ordinary search, then rank every
    paper by how well its author, year, journal and title fit."""
    lo = int(ylo) if str(ylo).isdigit() else (c["year"] - 1 if c["year"] else None)
    hi = int(yhi) if str(yhi).isdigit() else (c["year"] + 1 if c["year"] else None)
    f = ",".join(x for x in ("from-pub-date:%s" % lo if lo else "", "until-pub-date:%s" % hi if hi else "") if x)
    sel = "DOI,title,author,container-title,issued,published,published-print,is-referenced-by-count,abstract,type,publisher"
    asks = [{"query.author": " ".join(c["authors"]), "rows": 20}, {"query.bibliographic": _expand(q), "rows": 10}]
    if c["rest"]:
        asks[0]["query.bibliographic"] = _expand(c["rest"])
    cr = {}
    for a in asks:
        a.update(select=sel, **({"filter": f} if f else {}))
        url = "https://api.crossref.org/works?" + urllib.parse.urlencode(a)
        try:
            d = journals._cached(con, "sch-cr:" + url, 86400, lambda: json.loads(library.get(url, tries=2) or b"{}"))
        except Exception:
            continue
        for m in (d.get("message") or {}).get("items") or []:
            cr.setdefault((m.get("DOI") or "").lower(), m)
    cr.pop("", None)
    found, source = {}, "Crossref"
    if cr:
        try:
            d = journals._cached(con, "sch-dois:" + "|".join(sorted(cr)), 86400, lambda: journals._oa(
                cfg, "/works", {"filter": "doi:" + "|".join(sorted(cr)), "per-page": 50, "select": SEL}))
            for w in d.get("results") or []:
                it = _from_openalex(w, words)
                found[it["doi"].lower()] = it
            source = "OpenAlex and Crossref"
        except (journals.Budget, RuntimeError):
            pass
    out = list(found.values()) + [_from_crossref(m, words) for k, m in cr.items() if k not in found]
    seen = {it["doi"].lower() for it in out if it["doi"]} | {fold(it["title"]) for it in out}
    out += [it for it in plain if (it["doi"].lower() or fold(it["title"])) not in seen and fold(it["title"]) not in seen]
    if oa:
        out = [it for it in out if it["pdf"]]
    for it in out:
        it["_fit"] = _fit(it, c)
    best = max([it["_fit"] for it in out] or [0])
    out = [it for it in out if it["_fit"] >= (best * 0.7 if sort in ("date", "cited") else min(0.34, best * 0.5))]
    who = bool(out) and max(out, key=lambda it: it["_fit"]).get("_who")
    key = {"date": lambda it: (it["year"] or 0), "cited": lambda it: it["cited"]}.get(sort, lambda it: (round(it["_fit"], 3), it["cited"]))
    out.sort(key=key, reverse=True)
    for it in out:
        it.pop("_fit")
    bits = ["author " + ", ".join(c["authors"])] + (["year %d" % c["year"]] if c["year"] else []) + \
           (["journal or title words: " + c["rest"]] if c["rest"] else [])
    note = "Read as a citation (%s): the papers that fit it best come first." % "; ".join(bits) if who else ""
    for it in out:
        it.pop("_who", None)
    return out[(page - 1) * PER_PAGE:page * PER_PAGE], len(out), source, note


def _abstract(inv):
    if not inv:
        return ""
    pos = {}
    for w, idx in inv.items():
        for i in idx:
            pos[i] = w
    return " ".join(pos[i] for i in sorted(pos))


def snippet(text, words, width=260):
    t = " ".join(str(text or "").split())
    if not t:
        return ""
    low = t.lower()
    hits = [low.find(w) for w in words if low.find(w) >= 0]
    at = min(hits) if hits else 0
    start = max(0, at - 60)
    if start:
        sp = t.find(" ", start)
        start = sp + 1 if 0 <= sp < at else start
    out = t[start:start + width]
    return ("… " if start else "") + out + (" …" if start + width < len(t) else "")


def _bib(it):
    names = it["authors_all"]
    f = {"title": it["title"], "author": " and ".join(names), "year": str(it["year"] or ""), "journal": it["venue"],
         "doi": it["doi"]}
    if it["arxiv"] and not it["doi"]:
        f.update(eprint=it["arxiv"], archiveprefix="arXiv")
    e = {"type": "article" if it["venue"] and it["kind"] in ("article", "journal-article", "review", "letter") else "misc", "fields": f}
    e["key"] = refs.make_key(e, [])
    return refs.to_bibtex(e)


def _cite(it):
    a = it["authors_all"]
    who = (a[0] + (" et al." if len(a) > 2 else (" and " + a[1] if len(a) == 2 else ""))) if a else ""
    return "%s, %s, %s (%s)%s." % (who, it["title"], it["venue"] or "", it["year"] or "", (", doi:" + it["doi"]) if it["doi"] else "")


def _from_openalex(w, words):
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    best = w.get("best_oa_location") or {}
    names = [(a.get("author") or {}).get("display_name") or a.get("raw_author_name") or "" for a in w.get("authorships") or []]
    doi = (w.get("doi") or "").replace("https://doi.org/", "")
    arxiv = ((w.get("ids") or {}).get("arxiv") or "")
    arxiv = re.sub(r"v\d+$", "", arxiv.rsplit("/", 1)[-1]) if arxiv else ""
    if not arxiv:
        for u in (loc.get("landing_page_url") or "", best.get("landing_page_url") or ""):
            m = re.search(r"arxiv\.org/abs/([\w.\-/]+?)(?:v\d+)?$", u)
            if m:
                arxiv = m.group(1)
    if doi.lower().startswith("10.48550/arxiv."):
        arxiv, doi = arxiv or doi[15:], ""
    it = {"id": w["id"].rsplit("/", 1)[-1], "title": w.get("title") or "Untitled", "year": w.get("publication_year"),
          "authors": ", ".join(names[:4]) + (", …" if len(names) > 4 else ""), "authors_all": names,
          "venue": src.get("display_name") or "", "publisher": src.get("host_organization_name") or "",
          "doi": doi, "arxiv": arxiv, "url": ("https://doi.org/" + doi) if doi else (loc.get("landing_page_url") or w["id"]),
          "pdf": best.get("pdf_url") or (w.get("open_access") or {}).get("oa_url") or "",
          "cited": w.get("cited_by_count") or 0, "related": len(w.get("related_works") or []),
          "versions": w.get("locations_count") or 1, "kind": w.get("type") or "",
          "snippet": snippet(_abstract(w.get("abstract_inverted_index")), words), "source": "OpenAlex"}
    it["ids"] = [x for x in ("doi:" + doi.lower() if doi else "", "arxiv:" + arxiv if arxiv else "") if x]
    return it


def _from_crossref(m, words):
    names = [" ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name", "") for a in m.get("author") or []]
    doi = m.get("DOI", "").lower()
    year = next(((m.get(k) or {}).get("date-parts", [[None]])[0][0] for k in ("published-print", "published", "issued")
                 if (m.get(k) or {}).get("date-parts", [[None]])[0][0]), None)
    pdf = next((l.get("URL") for l in m.get("link") or [] if "pdf" in (l.get("content-type") or "")), "")
    it = {"id": "", "title": (m.get("title") or ["Untitled"])[0], "year": year, "authors": ", ".join(names[:4]) + (", …" if len(names) > 4 else ""),
          "authors_all": names, "venue": (m.get("container-title") or [""])[0], "publisher": m.get("publisher") or "",
          "doi": doi, "arxiv": "", "url": "https://doi.org/" + doi, "pdf": "", "cited": m.get("is-referenced-by-count") or 0,
          "related": 0, "versions": 1, "kind": m.get("type") or "", "source": "Crossref",
          "snippet": snippet(re.sub(r"<[^>]+>", " ", m.get("abstract") or ""), words)}
    it["ids"] = ["doi:" + doi] if doi else []
    _ = pdf  # publisher links usually need a subscription: not offered as an open PDF
    return it


def search(con, cfg, q="", page=1, sort="", ylo="", yhi="", oa=False, cites="", related=""):
    """One page of results: {total, page, results, source, note}. cites: an OpenAlex work id (its Cited by list);
    related: an OpenAlex work id (its Related articles)."""
    page = max(1, min(int(page or 1), 50))
    text, author, title, words = parse(q)
    flt = []
    if author:
        flt.append("raw_author_name.search:" + author.replace(",", " "))
    if title:
        flt.append("title.search:" + title.replace(",", " "))
    if ylo or yhi:
        flt.append("publication_year:%s-%s" % (int(ylo) if str(ylo).isdigit() else "", int(yhi) if str(yhi).isdigit() else ""))
    if oa:
        flt.append("is_oa:true")
    if cites:
        flt.append("cites:" + re.sub(r"[^W0-9]", "", cites))
    params = {"per-page": PER_PAGE, "page": page, "select": SEL}
    if related:
        w = journals._cached(con, "sch-work:" + related, 7 * 86400,
                             lambda: journals._oa(cfg, "/works/" + re.sub(r"[^W0-9]", "", related), {"select": "id,related_works,title"}))
        ids = [x.rsplit("/", 1)[-1] for x in w.get("related_works") or []][:50]
        if not ids:
            return {"total": 0, "page": 1, "results": [], "source": "OpenAlex", "note": "OpenAlex lists no related articles for it."}
        flt.append("openalex_id:" + "|".join(ids))
    if text:
        params["search"] = text
    if flt:
        params["filter"] = ",".join(flt)
    local = bool(text) and sort in ("date", "cited")  # the most cited (or newest) of the 200 most relevant, as Scholar would
    if local:
        params.update({"per-page": 200, "page": 1})
    elif sort == "date":
        params["sort"] = "publication_date:desc"
    elif sort == "cited" or (not text and not related):
        params["sort"] = "cited_by_count:desc"
    if not text and not flt:
        return {"total": 0, "page": 1, "results": [], "source": "", "note": ""}
    note = ""
    try:  # (note may be set below)
        d = journals._cached(con, "sch:" + json.dumps(params, sort_keys=True), 86400, lambda: journals._oa(cfg, "/works", params))
        rows = d.get("results") or []
        total, source = (d.get("meta") or {}).get("count", 0), "OpenAlex"
        if local:  # every word typed must be in the title or abstract (word forms allowed: instability, instabilities)
            pre = [w[:max(4, len(w) - 2)] for w in words if len(w) >= 4]
            every = [w for w in rows if all(re.search(r"\b" + re.escape(x), ((w.get("title") or "") + " " + _abstract(
                w.get("abstract_inverted_index"))).lower()) for x in pre)] if pre else rows
            top = max([w.get("relevance_score") or 0 for w in rows] or [0]) or 1
            if len(every) >= 10:
                rows, why = every, "those with all your words in their title or abstract"
            else:  # few papers have every word: the clearly relevant ones instead
                rows, why = [w for w in rows if (w.get("relevance_score") or 0) >= 0.5 * top], "the most relevant"
            key = (lambda w: w.get("cited_by_count") or 0) if sort == "cited" else (lambda w: w.get("publication_date") or "")
            rows = sorted(rows, key=key, reverse=True)
            total = min(total, len(rows))
            rows = rows[(page - 1) * PER_PAGE:page * PER_PAGE]
            note = "Sorted %s: %s (%d)." % ("by citations" if sort == "cited" else "by date", why, total)
        out = [_from_openalex(w, words) for w in rows]
    except (journals.Budget, RuntimeError) as e:
        if cites or related:
            raise
        out, total = _crossref(con, q, author, title, ylo, yhi, sort, page, words)
        source = "Crossref"
        note = ("OpenAlex's free daily allowance is used up, so these results are from Crossref: journal papers only, "
                "without preprints or Cited by lists. A free OpenAlex key (Journals → Settings) gives many more searches."
                if isinstance(e, journals.Budget) else "OpenAlex did not answer, so these results are from Crossref.")
    c = citation(q) if not (cites or related) else None
    if c:
        out, total, source, note = _cite_search(con, cfg, q, c, words, ylo, yhi, oa, sort, page, out if page == 1 else [])
    library.mark_library(con, {"items": out})
    for it in out:
        it["bib"], it["cite"] = _bib(it), _cite(it)
        it.pop("authors_all", None)
    return {"total": total, "page": page, "results": out, "source": source, "note": note, "words": words}


def _crossref(con, q, author, title, ylo, yhi, sort, page, words):
    text = re.sub(r'\b(author|intitle):\s*("[^"]+"|\S+)', "", q)
    text = re.sub(r"(^|\s)-(\"[^\"]+\"|\S+)", " ", text).replace('"', " ").strip()
    p = {"rows": PER_PAGE, "offset": (page - 1) * PER_PAGE,
         "select": "DOI,title,author,container-title,issued,published,published-print,is-referenced-by-count,abstract,type,publisher,link"}
    if text or title:
        p["query.bibliographic"] = (text + " " + title).strip()
    if author:
        p["query.author"] = author
    f = []
    if str(ylo).isdigit():
        f.append("from-pub-date:%s" % ylo)
    if str(yhi).isdigit():
        f.append("until-pub-date:%s" % yhi)
    if f:
        p["filter"] = ",".join(f)
    if sort == "date":
        p.update(sort="published", order="desc")
    elif sort == "cited":
        p.update(sort="is-referenced-by-count", order="desc")
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(p)
    d = journals._cached(con, "sch-cr:" + url, 86400, lambda: json.loads(library.get(url, tries=2) or b"{}"))
    msg = d.get("message") or {}
    return [_from_crossref(m, words) for m in msg.get("items") or []], msg.get("total-results", 0)
