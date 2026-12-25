"""Who a followed peer is, and whether each paper under their name is really theirs.

A name is not a person: arXiv's author search finds every "Lucien Moreau". So each peer is tied to one or more
OpenAlex author records (with ORCID when known), and every paper under the peer's name gets a check:

- yes:    OpenAlex links the paper to the peer's record (or ORCID); or you are a co-author; or, for a preprint OpenAlex
          has not indexed yet, it shares co-authors with the peer's confirmed papers.
- no:     OpenAlex links the paper to a different person of that name, and it shares no co-author with the peer's
          confirmed papers. The paper leaves the peer's list (it is not deleted).
- unsure: nothing settles it (no record yet, no co-author in common). Shown with "Is this them? Yes / No".
Your own Yes / No is final and overrides the checks.

The record is chosen automatically when the papers on your desk point clearly to one person, weighting papers you wrote
with them most; otherwise the Peers page asks which researcher you mean, with each one's institution and topics."""
import json
import re
import time

import journals

SCHEMA = """
CREATE TABLE IF NOT EXISTS peer_identity(peer_id TEXT, openalex TEXT, orcid TEXT DEFAULT '', name TEXT DEFAULT '',
  inst TEXT DEFAULT '', how TEXT DEFAULT 'auto', at TEXT, PRIMARY KEY(peer_id, openalex));
CREATE TABLE IF NOT EXISTS peer_checks(peer_id TEXT, paper_id TEXT, status TEXT, reason TEXT DEFAULT '', how TEXT DEFAULT '',
  at TEXT, PRIMARY KEY(peer_id, paper_id));
"""
PAPER_TYPES = {"article", "preprint", "review", "book-chapter", "book", "dissertation", "proceedings-article", "letter", "editorial"}
AUTHOR_SEL = "id,display_name,orcid,works_count,cited_by_count,last_known_institutions,topics"


def init(con):
    con.executescript(SCHEMA)
    con.commit()


def _wid(u):
    return (u or "").rsplit("/", 1)[-1]


def _orcid(u):
    return (u or "").rsplit("/", 1)[-1]


def _get_cached(con, key, ttl, missing_ttl, fetch):
    """journal_cache with a shorter life for "not found" (a new preprint appears in OpenAlex within days)."""
    row = con.execute("SELECT data, fetched FROM journal_cache WHERE key=?", (key,)).fetchone()
    if row:
        data = json.loads(row["data"])
        if time.time() - row["fetched"] < (missing_ttl if data.get("missing") else ttl):
            return data
    try:
        data = fetch()
    except journals.Budget:
        if row:
            return json.loads(row["data"])
        raise
    except RuntimeError as e:
        if re.search(r"not found|HTTP 404", str(e), re.I):
            data = {"missing": True}
        elif row:
            return json.loads(row["data"])
        else:
            raise
    con.execute("INSERT OR REPLACE INTO journal_cache VALUES(?,?,?)", (key, json.dumps(data), time.time()))
    con.commit()
    return data


def _author_card(a):
    return {"openalex": _wid(a.get("id")), "name": a.get("display_name") or "", "orcid": _orcid(a.get("orcid")),
            "inst": ", ".join(i["display_name"] for i in (a.get("last_known_institutions") or [])[:2]),
            "works": a.get("works_count") or 0, "cited": a.get("cited_by_count") or 0,
            "topics": [t["display_name"] for t in (a.get("topics") or [])[:3]],
            "fields": sorted({(t.get("subfield") or {}).get("display_name") or "" for t in (a.get("topics") or [])[:8]} - {""})}


def author(con, cfg, aid):
    d = _get_cached(con, "pid-author:" + aid, 14 * 86400, 86400,
                    lambda: journals._oa(cfg, "/authors/" + aid, {"select": AUTHOR_SEL}))
    return None if d.get("missing") else _author_card(d)


def _arxiv_id(paper):
    pid = paper.get("id") or ""
    if pid.startswith("arxiv:"):
        return re.sub(r"v\d+$", "", pid[6:])
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([\w.\-/]+?)(?:v\d+)?(?:\.pdf)?$", paper.get("url") or "")
    return m.group(1) if m else ""


WORK_SEL = "id,doi,type,authorships,publication_year,publication_date,primary_location,biblio"


def work(con, cfg, paper, network=True):
    """The OpenAlex record of a paper (by its DOI, else its arXiv DOI), or None if OpenAlex does not have it (yet).
    OpenAlex merges a paper's versions: looked up by its arXiv DOI, a published paper comes back as the journal
    version, with the preprint among its locations. network=False: only what is already cached."""
    doi = (paper.get("doi") or "").lower().replace("https://doi.org/", "")
    ax = _arxiv_id(paper)
    for d in [x for x in (doi, "10.48550/arxiv." + ax.lower() if ax else "") if x]:
        if network:
            w = _get_cached(con, "pid-w:" + d, 14 * 86400, 2 * 86400,
                            lambda d=d: journals._oa(cfg, "/works/doi:" + d, {"select": WORK_SEL}))
        else:
            r = con.execute("SELECT data FROM journal_cache WHERE key=?", ("pid-w:" + d,)).fetchone()
            w = json.loads(r["data"]) if r else {"missing": True}
        if not w.get("missing"):
            return w
    return None


def _authors_of(w):
    return None if w is None else [
        ((a.get("author") or {}).get("display_name") or a.get("raw_author_name") or "",
         _wid((a.get("author") or {}).get("id")), _orcid((a.get("author") or {}).get("orcid"))) for a in w.get("authorships") or []]


def work_authors(con, cfg, paper):
    """[(name, openalex id, orcid)] for a paper, or None if OpenAlex does not have it (yet)."""
    return _authors_of(work(con, cfg, paper))


def _preprint_doi(doi):
    return not doi or doi.lower().startswith(("10.48550/", "10.1101/"))  # arXiv, bioRxiv/medRxiv


def _venue(name, biblio, year):
    b = biblio or {}
    pages = "–".join(dict.fromkeys(x for x in (b.get("first_page"), b.get("last_page")) if x))
    return "%s%s%s" % (name, " " + b["volume"] if b.get("volume") else "", ", " + pages if pages else "")  # (the year is shown apart)


def _preprint_venue(v):
    return not v or bool(re.match(r"(arxiv|biorxiv|medrxiv)\b", v.strip(), re.I))


def published(con, cfg, paper, network=True, record=None):
    """The published version of a preprint: {doi, venue, year}, or None while it is only a preprint. From OpenAlex's
    merged record; else, when the published paper has a changed title, from the peer's record (record: works())."""
    if not _preprint_doi((paper.get("doi") or "").replace("https://doi.org/", "")) and not _preprint_venue(paper.get("venue")):
        return None  # already shown as the published version
    w = work(con, cfg, paper, network)
    if w:
        doi = (w.get("doi") or "").replace("https://doi.org/", "")
        src = ((w.get("primary_location") or {}).get("source") or {})
        if doi and not _preprint_doi(doi) and w.get("type") != "preprint" and src.get("type") in ("journal", "conference", "book series"):
            return {"doi": doi, "venue": _venue(src.get("display_name") or "", w.get("biblio"), w.get("publication_year")),
                    "year": str(w.get("publication_year") or "")}
    if record:
        import difflib
        norm = lambda t: re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()
        t = norm(paper.get("title"))
        for x in record:
            if x["doi"] and not _preprint_doi(x["doi"]) and x["type"] != "preprint" and len(t) > 20 \
                    and difflib.SequenceMatcher(None, t, norm(x["title"])).ratio() >= 0.85 \
                    and str(x["year"] or "0") >= str(paper.get("year") or "0"):
                return {"doi": x["doi"], "venue": x["venue"] or "", "year": str(x["year"] or "")}
    return None


def use_published(con, paper_id, pub):
    """Shows the published version: its DOI, journal and year (the preprint's own link stays, for the free PDF).
    Never over a journal DOI the paper already has."""
    con.execute("UPDATE papers SET doi=?, venue=COALESCE(NULLIF(?,''), venue), year=COALESCE(NULLIF(?,''), year) WHERE id=? "
                "AND (doi IS NULL OR doi='' OR doi LIKE '10.48550/%' OR doi LIKE '10.1101/%' OR lower(doi)=lower(?))",
                (pub["doi"], pub["venue"], pub["year"], paper_id, pub["doi"]))


def identity(con, peer_id):
    return [dict(r) for r in con.execute("SELECT * FROM peer_identity WHERE peer_id=? ORDER BY at", (peer_id,))]


def set_identity(con, cfg, peer_id, ids, how, now):
    """Ties the peer to these OpenAlex author records (replacing earlier ones), and drops the automatic checks so the
    papers are checked again (your own Yes / No stay)."""
    con.execute("DELETE FROM peer_identity WHERE peer_id=?", (peer_id,))
    for aid in ids[:6]:
        if not re.fullmatch(r"A\d+", aid or ""):
            raise ValueError("Not an OpenAlex author id: %s" % aid)
        try:
            a = author(con, cfg, aid) or {"name": "", "orcid": "", "inst": ""}
        except RuntimeError:
            a = {"name": "", "orcid": "", "inst": ""}
        con.execute("INSERT OR REPLACE INTO peer_identity VALUES(?,?,?,?,?,?,?)",
                    (peer_id, aid, a["orcid"], a["name"], a["inst"], how, now))
    con.execute("DELETE FROM peer_checks WHERE peer_id=? AND how!='you'", (peer_id,))
    con.commit()  # before any further network call


def candidates(con, cfg, peer, same, papers):
    """The OpenAlex researchers with this peer's name, each with how many of the peer's papers on your desk OpenAlex
    links to them."""
    d = journals._cached(con, "pid-find:" + peer["name"].lower(), 7 * 86400, lambda: journals._oa(
        cfg, "/authors", {"search": peer["name"], "per-page": 15, "select": AUTHOR_SEL}))
    out = [_author_card(a) for a in d.get("results", []) if same(a.get("display_name") or "", peer["name"])]
    counts = _desk_votes(con, cfg, peer, same, papers, network=False)
    for c in out:
        c["on_desk"] = counts.get(c["openalex"], (0, 0))[1]
    chosen = {r["openalex"] for r in identity(con, peer["id"])}
    for aid in chosen - {c["openalex"] for c in out}:  # a chosen record the name search does not return
        try:
            a = author(con, cfg, aid)
        except RuntimeError:
            a = None
        if a:
            out.append(dict(a, on_desk=counts.get(aid, (0, 0))[1]))
    for c in out:
        c["chosen"] = c["openalex"] in chosen
    return sorted(out, key=lambda c: (-c["chosen"], -c["on_desk"], -c["works"]))


def _peer_author(auths, peer_name, same):
    return next((a for a in auths or [] if same(a[0], peer_name)), None)


def _desk_votes(con, cfg, peer, same, papers, network=True):
    """{openalex id: (weight, papers)} for the person behind the peer's name on the desk's papers; papers you wrote with
    them weigh 3, others 1. network=False uses only what is already cached."""
    me = (cfg.get("me") or {})
    my_ids = set(me.get("author_ids") or [])
    votes = {}
    for p in papers:
        if network:
            try:
                auths = work_authors(con, cfg, p)
            except RuntimeError:
                auths = None
        else:
            auths = _cached_authors(con, p)
        hit = _peer_author(auths, peer["name"], same)
        if not hit or not hit[1]:
            continue
        w = 3 if any(a[1] in my_ids for a in auths) else 1
        v = votes.get(hit[1], (0, 0))
        votes[hit[1]] = (v[0] + w, v[1] + 1)
    return votes


def _cached_authors(con, p):
    return _authors_of(work(con, None, p, network=False))


def auto_identity(con, cfg, peer, same, papers, now):
    """Chooses the peer's record when the desk's papers point clearly to one person: the top record carries at least
    2 (a paper written with you counts 3) and twice the next. Returns the chosen ids, or [] when it stays open."""
    if identity(con, peer["id"]):
        return [r["openalex"] for r in identity(con, peer["id"])]
    votes = sorted(_desk_votes(con, cfg, peer, same, papers).items(), key=lambda kv: -kv[1][0])
    if not votes or votes[0][1][0] < 2 or len(votes) > 1 and votes[0][1][0] < 2 * votes[1][1][0]:
        return []
    top = votes[0][0]
    ids = [top]
    try:  # one person split into several records: the same ORCID
        orc = (author(con, cfg, top) or {}).get("orcid")
        if orc:
            ids += [aid for aid, _ in votes[1:] if (author(con, cfg, aid) or {}).get("orcid") == orc]
    except RuntimeError:
        pass
    set_identity(con, cfg, peer["id"], ids, "auto", now)
    return ids


def _coauthors(authors_text, peer_name, me_name, same):
    return [a.strip() for a in (authors_text or "").split(",") if a.strip() and not same(a.strip(), peer_name)
            and not (me_name and same(a.strip(), me_name))]


def check(con, cfg, peer, paper, same, confirmed, network=True):
    """(status, reason, how) for one paper under the peer's name. confirmed: the peer's papers already checked yes
    (for co-authors in common)."""
    me = cfg.get("me") or {}
    me_name, my_ids = me.get("name") or "", set(me.get("author_ids") or [])
    names = [a.strip() for a in (paper.get("authors") or "").split(",")]
    ids = identity(con, peer["id"])
    rec, orcids = {r["openalex"] for r in ids}, {r["orcid"] for r in ids if r["orcid"]}
    if me_name and any(same(a, me_name) for a in names):
        return "yes", "You are a co-author.", "with-you"
    try:
        auths = work_authors(con, cfg, paper) if network else _cached_authors(con, paper)
    except RuntimeError:
        auths = None
    if auths and any(a[1] in my_ids for a in auths):
        return "yes", "You are a co-author.", "with-you"
    hit = _peer_author(auths, peer["name"], same)
    mine = set(_coauthors(paper.get("authors"), peer["name"], me_name, same))
    shared = sorted({a for c in confirmed for a in _coauthors(c.get("authors"), peer["name"], me_name, same)
                     if any(same(a, m) for m in mine)})
    if hit and rec and (hit[1] in rec or hit[2] and hit[2] in orcids):
        return "yes", "OpenAlex links this paper to the %s you follow%s." % (
            peer["name"], " (ORCID %s)" % hit[2] if hit[2] else ""), "openalex"
    if hit and rec and hit[1]:
        # A different OpenAlex record. OpenAlex often splits one researcher into several records; the extra ones have
        # no ORCID and the same fields. Another person with the name has their own ORCID, or other fields.
        other = None
        try:
            other = author(con, cfg, hit[1]) if network else None
        except RuntimeError:
            pass
        mine_fields = set()
        for r in ids:
            try:
                mine_fields |= set(((author(con, cfg, r["openalex"]) if network else None) or {}).get("fields") or [])
            except RuntimeError:
                pass
        o_orcid = hit[2] or (other or {}).get("orcid") or ""
        same_fields = sorted(set((other or {}).get("fields") or []) & mine_fields)
        tag = "; ".join(x for x in ((other or {}).get("inst") or "", "ORCID " + o_orcid if o_orcid else "") if x)
        who = "another %s%s" % (peer["name"], " (%s)" % tag if tag else "")
        if o_orcid and orcids and o_orcid not in orcids:  # their own ORCID: a different person
            if shared:
                return "unsure", "OpenAlex gives this paper to %s, but it shares co-authors with their confirmed papers (%s)." % (
                    who, ", ".join(shared[:3])), "openalex"
            return "no", "OpenAlex gives this paper to %s, a different researcher (their own ORCID); no co-author in common." % who, "openalex"
        if not o_orcid and (same_fields or shared):
            return "yes", "OpenAlex files this paper under a second record for them (no ORCID%s%s)." % (
                "; same fields: " + ", ".join(same_fields[:2]) if same_fields else "",
                "; co-authors in common: " + ", ".join(shared[:2]) if shared else ""), "openalex"
        if other and not same_fields and not shared:
            return ("no" if o_orcid else "unsure"), "OpenAlex gives this paper to %s, who works in other fields (%s)." % (
                who, ", ".join(other["fields"][:2]) or "unknown"), "openalex"
    if shared:
        return "yes", "Shares co-authors with their confirmed papers: %s." % ", ".join(shared[:3]), "coauthors"
    if not rec:
        return "unsure", "Not checked yet: choose which %s you follow." % peer["name"], "none"
    return "unsure", ("OpenAlex does not have this paper yet, and it shares no co-author with their confirmed papers."
                      if auths is None else "OpenAlex does not link this paper to anyone of that name."), "none"


def verify(con, cfg, peer, same, papers, now, network=True):
    """Checks every paper under the peer's name (your own Yes / No are kept). Papers checked yes go first, so their
    co-authors can confirm the rest. Returns {status: count, identity: [...], open: bool}."""
    ids = auto_identity(con, cfg, peer, same, papers, now) if network else [r["openalex"] for r in identity(con, peer["id"])]
    mine = {r["paper_id"]: r["status"] for r in con.execute(
        "SELECT paper_id, status FROM peer_checks WHERE peer_id=? AND how='you'", (peer["id"],))}
    results, confirmed = {}, [p for p in papers if mine.get(p["id"]) == "yes"]
    todo = [p for p in papers if p["id"] not in mine]
    for _ in range(2):  # a second pass: papers confirmed in the first can vouch for co-authors in the rest
        for p in todo:
            if results.get(p["id"], ("",))[0] == "yes":
                continue
            results[p["id"]] = check(con, cfg, peer, p, same, confirmed, network)
            if results[p["id"]][0] == "yes":
                confirmed.append(p)
    for pid, (st, why, how) in results.items():
        con.execute("INSERT OR REPLACE INTO peer_checks VALUES(?,?,?,?,?,?)", (peer["id"], pid, st, why, how, now))
        if st == "no":
            con.execute("UPDATE papers SET peer_id=NULL WHERE id=? AND peer_id=?", (pid, peer["id"]))
    con.commit()
    record = None  # preprints that have since been published: show the published version
    for p in papers:
        if (_preprint_doi((p.get("doi") or "").replace("https://doi.org/", "")) or _preprint_venue(p.get("venue"))) \
                and results.get(p["id"], ("",))[0] != "no":
            if record is None and ids and network:
                try:
                    record = works(con, cfg, peer["id"])["works"]
                except RuntimeError:
                    record = []
            try:
                pub = published(con, cfg, p, network, record)
            except RuntimeError:
                pub = None
            if pub:
                use_published(con, p["id"], pub)
    con.commit()
    counts = {}
    for st in list(mine.values()) + [r[0] for r in results.values()]:
        counts[st] = counts.get(st, 0) + 1
    return dict(counts, identity=ids, open=not ids)


def decide(con, peer_id, paper_id, verdict, now):
    """Your own answer for one paper: yes, no, or clear (back to the automatic check)."""
    if verdict == "clear":
        con.execute("DELETE FROM peer_checks WHERE peer_id=? AND paper_id=?", (peer_id, paper_id))
        return
    if verdict not in ("yes", "no"):
        raise ValueError("verdict: yes, no or clear")
    con.execute("INSERT OR REPLACE INTO peer_checks VALUES(?,?,?,?,?,?)",
                (peer_id, paper_id, verdict, "You said this is %sthem." % ("" if verdict == "yes" else "not "), "you", now))
    if verdict == "no":
        con.execute("UPDATE papers SET peer_id=NULL WHERE id=? AND peer_id=?", (paper_id, peer_id))
    else:
        con.execute("UPDATE papers SET peer_id=? WHERE id=? AND peer_id IS NULL", (peer_id, paper_id))


def checks(con):
    """{peer id: {paper id: {status, reason, how}}} for the page."""
    out = {}
    for r in con.execute("SELECT * FROM peer_checks"):
        out.setdefault(r["peer_id"], {})[r["paper_id"]] = {"status": r["status"], "reason": r["reason"], "how": r["how"]}
    return out


def rejected(con, peer_id):
    return {r[0] for r in con.execute("SELECT paper_id FROM peer_checks WHERE peer_id=? AND status='no'", (peer_id,))}


def works(con, cfg, peer_id, since=0, desk=()):
    """Every paper of the peer's OpenAlex record(s), newest first (since: from that year; 0 = all), up to 1000, each
    marked with the desk paper it already is, if any. desk: [(id, doi, title)]."""
    ids = [r["openalex"] for r in identity(con, peer_id)]
    if not ids:
        return {"identity": False, "works": [], "count": 0}
    flt = "author.id:" + "|".join(ids) + (",publication_year:>%d" % (int(since) - 1) if since else "")
    out, page, count = [], 1, 0
    while page <= 5:
        d = journals._cached(con, "pid-works:%s:%d" % (flt, page), 86400, lambda: journals._oa(cfg, "/works", {
            "filter": flt, "sort": "publication_date:desc", "per-page": 200, "page": page,
            "select": "id,doi,title,publication_year,publication_date,primary_location,authorships,type,cited_by_count,ids"}))
        count = (d.get("meta") or {}).get("count", 0)
        out += d.get("results", [])
        if len(d.get("results", [])) < 200:
            break
        page += 1
    norm = lambda t: re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()
    by_doi = {(x[1] or "").lower(): x[0] for x in desk if x[1]}
    by_title = {norm(x[2]): x[0] for x in desk if x[2] and len(norm(x[2])) > 20}
    seen, res = set(), []
    for w in out:
        t = w.get("title") or ""
        if not t or norm(t) in seen or (w.get("type") or "article") not in PAPER_TYPES:  # papers only; versions once
            continue
        seen.add(norm(t))
        doi = (w.get("doi") or "").replace("https://doi.org/", "")
        src = ((w.get("primary_location") or {}).get("source") or {})
        aus = [(a.get("author") or {}).get("display_name") or a.get("raw_author_name") or "" for a in w.get("authorships") or []]
        res.append({"title": t, "year": w.get("publication_year"), "date": w.get("publication_date") or "", "doi": doi,
                    "venue": src.get("display_name") or "", "type": w.get("type") or "", "cited": w.get("cited_by_count") or 0,
                    "authors": ", ".join(aus[:6]) + (" et al." if len(aus) > 6 else ""), "openalex": _wid(w.get("id")),
                    "desk_id": by_doi.get(doi.lower()) or by_title.get(norm(t)) or ""})
    return {"identity": True, "works": res, "count": count, "capped": count > len(out)}


# ---------------------------------------------------------------- finding a person to follow
def _place(con, cfg, text):
    """An institution from free text ("ETHZ", "Zurich", "ETH Zurich", "MIT"), by OpenAlex's institution search, or None."""
    t = " ".join(text.split())[:80]
    if len(t) < 2:
        return None
    d = journals._cached(con, "pid-inst:" + t.lower(), 30 * 86400,
                         lambda: journals._oa(cfg, "/autocomplete/institutions", {"q": t}))
    r = (d.get("results") or [])[:1]
    return {"id": _wid(r[0]["id"]), "name": r[0].get("display_name") or ""} if r else None


def split_query(con, cfg, q, name_ok):
    """(name, place or None): "Lena Vogel, ETH Zurich", "Lena Vogel ETHZ", "Lena Vogel Zurich". The words after a
    comma are the place; without a comma, trailing words are tried as a place while at least two words stay for the name
    and name_ok(name words) does not already explain them (a surname is not taken for a city)."""
    q = " ".join(q.split())[:120]
    if "," in q:
        name, place = [x.strip() for x in q.split(",", 1)]
        return name, (_place(con, cfg, place) if place else None)
    words = q.split()
    for k in range(min(3, len(words) - 2), 0, -1):
        tail = " ".join(words[-k:])
        head = words[:-k]
        if len(re.sub(r"[^A-Za-z]", "", head[-1])) < 2 or name_ok(head, words[-k:]):  # "Roland G Halden": Halden is the surname
            continue
        pl = _place(con, cfg, tail)
        if pl and (tail.isupper() or tail.lower().split()[0][:4] in pl["name"].lower()):  # "ETHZ", or a word of the name
            if not tail.isupper() and _is_a_name(con, cfg, q):  # someone is really called that: not a place
                continue
            return " ".join(head), pl
    return q, None


def _is_a_name(con, cfg, q):
    """Does OpenAlex have a researcher whose name is all the typed words ("Anna Berlin" is a person, not Anna in Berlin)?"""
    d = journals._cached(con, "pid-isname:" + q.lower(), 30 * 86400,
                         lambda: journals._oa(cfg, "/autocomplete/authors", {"q": q}))
    want = sorted(w.lower() for w in re.findall(r"[A-Za-z]+", q))
    return any(sorted(w.lower() for w in re.findall(r"[A-Za-z]+", a.get("display_name") or "")) == want for a in d.get("results") or [])


def _my_fields(con, cfg):
    out = set()
    for aid in ((cfg.get("me") or {}).get("author_ids") or [])[:3]:
        try:
            out |= set((author(con, cfg, aid) or {}).get("fields") or [])
        except RuntimeError:
            pass
    return out


def find_people(con, cfg, name, place=None, n=12):
    """Researchers named like this (OpenAlex's author search, not just its eight most-published matches), at the place
    when one is given, closest to your own fields first."""
    params = {"search": name, "per-page": 25, "select": AUTHOR_SEL}
    if place:
        params["filter"] = "affiliations.institution.id:" + place["id"]
    d = journals._cached(con, "pid-people:" + json.dumps(params, sort_keys=True).lower(), 7 * 86400,
                         lambda: journals._oa(cfg, "/authors", params))
    mine = _my_fields(con, cfg)
    terms = [t.lower() for t in cfg.get("search_terms") or []]
    out = []
    for a in d.get("results") or []:
        c = _author_card(a)
        topics = " ".join(c["topics"] + c["fields"]).lower()
        c["near"] = sorted(set(c["fields"]) & mine)
        c["score"] = 3 * len(c["near"]) + sum(1 for t in terms if t and t in topics) + min(c["works"], 400) ** .5 / 10
        out.append(c)
    return sorted(out, key=lambda c: -c["score"])[:n]
