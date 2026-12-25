"""My research: the user's own papers and citation metrics, like a Google Scholar profile, from OpenAlex.
Google Scholar has no API, so the record is OpenAlex's: the works of the user's author record(s), plus works they
confirm (OpenAlex often leaves a paper unlinked to its author, or splits one person into several records), minus
works they hide. Versions of one paper (preprint, published, supporting information) are merged, as Scholar does."""
import datetime as dt
import re
import urllib.parse

import journals

TYPES_PAPER = {"article", "preprint", "review", "book-chapter", "book", "dissertation", "proceedings-article", "letter", "editorial"}
SEL = "id,doi,title,publication_year,publication_date,primary_location,authorships,cited_by_count,counts_by_year,type"


def _wid(u):
    return (u or "").rsplit("/", 1)[-1]


def _norm(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def settings(cfg):
    m = cfg.get("me") or {}
    return {"name": m.get("name", ""), "author_ids": m.get("author_ids", []), "orcid": m.get("orcid", ""),
            "include": m.get("include", []), "exclude": m.get("exclude", []), "interests": m.get("interests", [])}


def find(con, cfg, q):
    """Author records that match a name, with what identifies them, and how many works carry the name unlinked."""
    q = q.strip()[:120]
    d = journals._cached(con, "me-find:" + q.lower(), 86400, lambda: journals._oa(cfg, "/authors", {
        "search": q, "per-page": 12, "select": "id,display_name,orcid,works_count,cited_by_count,last_known_institutions,summary_stats,topics"}))
    out = [{"id": _wid(a["id"]), "name": a["display_name"], "orcid": (a.get("orcid") or "").rsplit("/", 1)[-1],
            "works": a.get("works_count", 0), "citations": a.get("cited_by_count", 0), "h": (a.get("summary_stats") or {}).get("h_index"),
            "institution": ", ".join(i["display_name"] for i in (a.get("last_known_institutions") or [])[:2]),
            "topics": [t["display_name"] for t in (a.get("topics") or [])[:3]]} for a in d.get("results", [])]
    return {"authors": out}


def _fetch(con, cfg, filt):
    items, page = [], 1
    while page <= 10:
        d = journals._cached(con, "me-works:%s:%d" % (filt, page), 86400,
                             lambda: journals._oa(cfg, "/works", {"filter": filt, "per-page": 200, "page": page, "select": SEL}))
        items += d.get("results", [])
        if len(d.get("results", [])) < 200:
            break
        page += 1
    return items


def _paper(w, mine):
    src = ((w.get("primary_location") or {}).get("source") or {})
    aus = w.get("authorships") or []
    names = [a.get("raw_author_name") or (a.get("author") or {}).get("display_name") or "" for a in aus]
    pos = next((i for i, a in enumerate(aus) if _wid((a.get("author") or {}).get("id")) in mine), None)
    return {"id": _wid(w["id"]), "title": w.get("title") or "", "year": w.get("publication_year"), "date": w.get("publication_date") or "",
            "venue": src.get("display_name") or "", "doi": (w.get("doi") or "").replace("https://doi.org/", ""), "type": w.get("type") or "",
            "cited": w.get("cited_by_count") or 0, "authors": names, "me_pos": pos,
            "by_year": {c["year"]: c["cited_by_count"] for c in (w.get("counts_by_year") or [])}}


def profile(con, cfg):
    st = settings(cfg)
    if not st["author_ids"] and not st["include"]:
        return {"setup": False, "settings": st}
    mine = set(st["author_ids"])
    works = {}
    if st["author_ids"]:
        for w in _fetch(con, cfg, "author.id:" + "|".join(st["author_ids"])):
            works[_wid(w["id"])] = w
    extra = [i for i in st["include"] if i not in works]
    for i in range(0, len(extra), 50):
        for w in _fetch(con, cfg, "openalex:" + "|".join(extra[i:i + 50])):
            works[_wid(w["id"])] = w
    items = [_paper(w, mine) for k, w in works.items() if k not in set(st["exclude"])]
    # versions of one paper (a preprint, the published article, its supporting information) become one entry
    groups = {}
    for p in items:
        key = _norm(re.sub(r"^(supporting information|supplementary (information|material))\s*(for)?\s*", "", p["title"], flags=re.I))
        groups.setdefault(key or p["id"], []).append(p)
    rank = lambda p: (p["type"] in ("article", "review", "book-chapter", "book", "proceedings-article"), p["type"] == "preprint", p["cited"], bool(p["doi"]))
    papers, data = [], []
    for key, vs in groups.items():
        vs.sort(key=rank, reverse=True)
        head = dict(vs[0])
        head["versions"] = [{"id": v["id"], "type": v["type"], "venue": v["venue"], "doi": v["doi"], "year": v["year"]} for v in vs[1:]]
        head["cited"] = sum(v["cited"] for v in vs)
        by = {}
        for v in vs:
            for y, n in v["by_year"].items():
                by[y] = by.get(y, 0) + n
        head["by_year"] = by
        (papers if any(v["type"] in TYPES_PAPER for v in vs) and not re.match(r"^(supporting information|supplementary)", head["title"], re.I) else data).append(head)
    papers.sort(key=lambda p: (-(p["year"] or 0), p["title"]))
    cites = sorted((p["cited"] for p in papers), reverse=True)
    h = sum(1 for i, c in enumerate(cites) if c >= i + 1)
    this = dt.date.today().year
    per_year = {}
    for p in papers:
        for y, n in p["by_year"].items():
            per_year[y] = per_year.get(y, 0) + n
    recent = lambda p: sum(n for y, n in p["by_year"].items() if y >= this - 5)
    rc = sorted((recent(p) for p in papers), reverse=True)
    co = {}
    for p in papers:
        for i, n in enumerate(p["authors"]):
            if i != p["me_pos"] and n and not (st["name"] and _norm(n) == _norm(st["name"])):
                co[n] = co.get(n, 0) + 1
    authors = []
    for aid in st["author_ids"]:
        try:
            authors.append(journals._cached(con, "me-author:" + aid, 86400, lambda: journals._oa(cfg, "/authors/" + aid, {})))
        except RuntimeError:
            pass
    a0 = authors[0] if authors else {}
    return {"setup": True, "settings": st, "name": st["name"] or a0.get("display_name", ""),
            "institution": ", ".join(i["display_name"] for i in (a0.get("last_known_institutions") or [])[:2]),
            "orcid": st["orcid"] or (a0.get("orcid") or "").rsplit("/", 1)[-1],
            "topics": [t["display_name"] for t in (a0.get("topics") or [])[:6]],
            "metrics": {"citations": sum(cites), "h": h, "i10": sum(1 for c in cites if c >= 10), "papers": len(papers),
                        "citations_5y": sum(rc), "h_5y": sum(1 for i, c in enumerate(rc) if c >= i + 1), "i10_5y": sum(1 for c in rc if c >= 10),
                        "since": this - 5},
            "per_year": sorted(per_year.items()), "papers": papers, "data": data,
            "coauthors": sorted(co.items(), key=lambda x: -x[1])[:16]}


def suggestions(con, cfg):
    """Works that carry the user's name but are not in the profile: OpenAlex left them unlinked, or on another record."""
    st = settings(cfg)
    if not st["name"]:
        return []
    have = set(st["include"]) | set(st["exclude"])
    mine = set(st["author_ids"])
    out = []
    for w in _fetch(con, cfg, "raw_author_name.search:" + st["name"].replace(",", " ")):
        k = _wid(w["id"])
        if k in have or any(_wid((a.get("author") or {}).get("id")) in mine for a in w.get("authorships") or []):
            continue
        out.append(_paper(w, mine))
    return sorted(out, key=lambda p: -(p["year"] or 0))


def resolve(con, cfg, ref):
    """A DOI, arXiv id or OpenAlex link to an OpenAlex work id."""
    ref = ref.strip()
    m = re.search(r"\b(W\d{6,})\b", ref)
    if m:
        return m.group(1)
    doi = re.search(r"10\.\d{4,9}/[^\s\"'<>]+", ref)
    arx = re.search(r"(\d{4}\.\d{4,5})", ref)
    key = doi.group(0).rstrip(".") if doi else ("10.48550/arXiv." + arx.group(1) if arx else "")
    if not key:
        raise ValueError("Give a DOI, an arXiv id or an OpenAlex link.")
    try:
        w = journals._oa(cfg, "/works/doi:" + urllib.parse.quote(key), {"select": "id,title"})
    except RuntimeError:
        raise ValueError("OpenAlex does not know %s yet. New papers can take a few days to appear." % key)
    return _wid(w["id"])


def bibtex(prof):
    out = []
    for p in prof["papers"]:
        first = (p["authors"][0].split()[-1] if p["authors"] else "anon").lower()
        key = re.sub(r"[^a-z0-9]", "", first) + str(p["year"] or "") + re.sub(r"[^a-z]", "", (_norm(p["title"]).split() or ["x"])[0])
        typ = {"preprint": "misc", "book-chapter": "incollection", "book": "book", "dissertation": "phdthesis"}.get(p["type"], "article")
        f = [("title", "{%s}" % p["title"]), ("author", " and ".join(p["authors"])), ("year", p["year"]),
             ("journal" if typ == "article" else "howpublished" if typ == "misc" else "booktitle", p["venue"]), ("doi", p["doi"])]
        out.append("@%s{%s,\n%s\n}" % (typ, key, ",\n".join("  %s = {%s}" % (k, v) if k != "title" else "  title = %s" % v for k, v in f if v)))
    return "\n\n".join(out) + "\n"


def markdown(prof):
    m = prof["metrics"]
    out = ["# %s: publications" % prof["name"], "", "%d papers, %d citations, h-index %d (OpenAlex, %s)." % (
        m["papers"], m["citations"], m["h"], dt.date.today().isoformat()), ""]
    for p in prof["papers"]:
        out.append("- %s. *%s*. %s (%s)%s%s" % (", ".join(p["authors"]), p["title"], p["venue"], p["year"],
                                               ". doi:%s" % p["doi"] if p["doi"] else "", ". Cited by %d." % p["cited"] if p["cited"] else ""))
    return "\n".join(out) + "\n"
