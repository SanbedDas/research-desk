"""Journal finder: search and compare journals, from OpenAlex (CC0 data on 250,000+ journals and their publishers),
with founding dates from Wikidata (CC0) and short summaries from Wikipedia (CC BY-SA, shown with attribution).

OpenAlex gives every network a small free daily budget; results are cached here for a day (searches) or a week
(journal pages), and a free OpenAlex key (openalex.org/settings/api) in config raises the budget.
"""
import contextlib
import contextvars
import datetime as dt
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

OA = "https://api.openalex.org"
SCHEMA = """
CREATE TABLE IF NOT EXISTS journal_cache(key TEXT PRIMARY KEY, data TEXT, fetched REAL);
CREATE TABLE IF NOT EXISTS journals_saved(id TEXT PRIMARY KEY, name TEXT, publisher TEXT, issn TEXT, note TEXT DEFAULT '',
  added TEXT);
CREATE TABLE IF NOT EXISTS journal_if(id TEXT PRIMARY KEY, value REAL, year INTEGER, source TEXT DEFAULT '', updated TEXT);
"""
SOURCE_FIELDS = ("id,display_name,issn_l,issn,host_organization,host_organization_name,works_count,cited_by_count,"
                 "summary_stats,is_oa,is_in_doaj,apc_usd,country_code,homepage_url,first_publication_year,"
                 "last_publication_year,counts_by_year,is_core,alternate_titles")
SORTS = {"impact": "summary_stats.2yr_mean_citedness:desc", "h": "summary_stats.h_index:desc", "size": "works_count:desc",
         "citations": "cited_by_count:desc", "name": "display_name:asc", "name_desc": "display_name:desc",
         "newest": "first_publication_year:desc", "oldest": "first_publication_year:asc"}


def init(con):
    con.executescript(SCHEMA)
    con.commit()


class Budget(RuntimeError):
    pass


def _get(url, ua="ResearchDesk/1.0 (+https://github.com/SanbedDas/research-desk)", timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        if e.code in (402, 429) and "openalex" in url:
            raise Budget("OpenAlex's free daily budget for your network is used up. Add a free OpenAlex key "
                         "(Journals → Settings) or try again tomorrow.")
        try:  # OpenAlex explains its refusals in JSON: pass that on rather than a bare status code
            msg = json.loads(e.read() or b"{}").get("message") or ""
        except (ValueError, OSError, AttributeError):
            msg = ""
        raise RuntimeError(msg or "HTTP %d from %s" % (e.code, urllib.parse.urlsplit(url).netloc))
    except urllib.error.URLError as e:
        raise RuntimeError("Could not reach %s: %s" % (urllib.parse.urlsplit(url).netloc, getattr(e, "reason", e)))


_FRESH = contextvars.ContextVar("journals_fresh", default=False)


@contextlib.contextmanager
def refreshing(on=True):
    """Within this block, ask OpenAlex again instead of using cached answers (the page's Refresh button)."""
    token = _FRESH.set(bool(on))
    try:
        yield
    finally:
        _FRESH.reset(token)


def _cached(con, key, ttl, fetch):
    row = con.execute("SELECT data, fetched FROM journal_cache WHERE key=?", (key,)).fetchone()
    if row and not _FRESH.get() and time.time() - row["fetched"] < ttl:
        return json.loads(row["data"])
    try:
        data = fetch()
    except RuntimeError:
        if row:  # offline or over budget: an older answer beats none
            return json.loads(row["data"])
        raise
    con.execute("INSERT OR REPLACE INTO journal_cache VALUES(?,?,?)", (key, json.dumps(data), time.time()))
    con.commit()
    return data


def _oa(cfg, path, params):
    params = dict(params)
    if cfg.get("openalex_api_key"):
        params["api_key"] = cfg["openalex_api_key"]
    if cfg.get("share_email"):
        params["mailto"] = cfg["share_email"]
    return _get(OA + path + "?" + urllib.parse.urlencode(params))


def _sid(x):
    m = re.search(r"(S\d+)$", str(x or ""))
    if not m:
        raise ValueError("Not a journal id.")
    return m.group(1)


def card(s):
    """The fields a result list needs, from an OpenAlex source."""
    st = s.get("summary_stats") or {}
    years = sorted(s.get("counts_by_year") or [], key=lambda c: c["year"])
    this = dt.date.today().year
    full = [c for c in years if c["year"] < this]  # per_year: best of the last two full years, as indexing lags
    return {"id": _sid(s["id"]), "name": s.get("display_name"), "publisher": s.get("host_organization_name") or "",
            "publisher_id": (s.get("host_organization") or "").rsplit("/", 1)[-1], "issn": s.get("issn_l") or "",
            "issns": s.get("issn") or [], "impact": round(st.get("2yr_mean_citedness") or 0, 2), "h_index": st.get("h_index"),
            "i10_index": st.get("i10_index"), "works": s.get("works_count"), "citations": s.get("cited_by_count"),
            "per_year": max((c["works_count"] for c in full if c["year"] >= this - 2), default=None), "oa": bool(s.get("is_oa")), "doaj": bool(s.get("is_in_doaj")),
            "apc_usd": s.get("apc_usd"), "country": s.get("country_code") or "", "homepage": s.get("homepage_url") or "",
            "first_year": s.get("first_publication_year"), "last_year": s.get("last_publication_year"),
            "core": bool(s.get("is_core")), "also": (s.get("alternate_titles") or [])[:4]}


PER_PAGE = 25
MAX_PAGE = 10000 // PER_PAGE  # plain page numbers reach the first 10,000 results; cursor paging needs a key


def _filters(field="", publisher="", oa=False, doaj=False, active=True):
    f = ["type:journal"]
    if active:  # leave out ceased and tiny journals, whose metrics swing wildly
        f += ["works_count:>200", "last_publication_year:>%d" % (dt.date.today().year - 2)]
    if field:
        f.append("topics.field.id:fields/%d" % int(field))
    if publisher:
        f.append("host_organization_lineage:%s" % re.sub(r"[^P0-9]", "", publisher))
    if oa:
        f.append("is_oa:true")
    if doaj:
        f.append("is_in_doaj:true")
    return ",".join(f)


def search(con, cfg, q="", field="", publisher="", oa=False, doaj=False, sort="", active=True, page=1):
    page = max(1, min(int(page or 1), MAX_PAGE))
    flt = _filters(field, publisher, oa, doaj, active)
    if sort == "oldest":  # OpenAlex dates a few journals from stray records (year 0, 1229…); scientific journals began in 1665
        flt += ",first_publication_year:>1664"
    params = {"filter": flt, "per-page": PER_PAGE, "page": page, "select": SOURCE_FIELDS}
    if q.strip():
        params["search"] = q.strip()[:200]  # (a leading space marks a variant tried by the search below)
    if sort in SORTS:
        params["sort"] = SORTS[sort]
    elif not q.strip():
        params["sort"] = SORTS["h"]  # h-index: steady, unlike a mean over a handful of papers
    key = "search:" + json.dumps(params, sort_keys=True)
    d = _cached(con, key, 86400, lambda: _oa(cfg, "/sources", params))
    cards = [card(s) for s in d.get("results", [])]
    hidden = 0
    if sort == "impact":  # a mean over very few recent papers is noise: keep it out of the ranking
        keep = [c for c in cards if (c["per_year"] or 0) >= 20]
        hidden, cards = len(cards) - len(keep), keep
    count = (d.get("meta") or {}).get("count", 0)
    more = len(d.get("results", [])) == PER_PAGE and page * PER_PAGE < min(count, MAX_PAGE * PER_PAGE)
    if q.strip() and page == 1 and len(cards) < 3 and not q.startswith(" "):  # "communication physics" finds Communications Physics
        have = {c["id"] for c in cards}
        for alt in _other_number(q)[:3]:
            extra = search(con, cfg, " " + alt, field, publisher, oa, doaj, sort, active, 1)  # the leading space: no second round
            add = [c for c in extra.get("journals", []) if c["id"] not in have]
            if add:
                cards += add
                count += len(add)
                break
    return {"count": count, "next": page + 1 if more else None, "journals": cards, "hidden": hidden}

def by_publisher(con, cfg, q="", field="", oa=False, doaj=False, active=True):
    """The publishing houses behind the journals that match, with how many each has, biggest first."""
    params = {"filter": _filters(field, "", oa, doaj, active), "group_by": "host_organization"}
    if q.strip():
        params["search"] = q.strip()[:200]
    d = _cached(con, "bypub:" + json.dumps(params, sort_keys=True), 86400, lambda: _oa(cfg, "/sources", params))
    groups = [{"id": (g.get("key") or "").rsplit("/", 1)[-1], "name": g.get("key_display_name") or "", "count": g.get("count", 0)}
              for g in d.get("group_by", [])]
    known = [g for g in groups if g["id"].startswith("P")]
    return {"publishers": known, "unknown": sum(g["count"] for g in groups if not g["id"].startswith("P")),
            "total": (d.get("meta") or {}).get("groups_count") or len(groups)}


def fields(con, cfg):
    d = _cached(con, "fields", 30 * 86400, lambda: _oa(cfg, "/fields", {"per-page": 50, "select": "id,display_name"}))
    return sorted([{"id": int(x["id"].rsplit("/", 1)[-1]), "name": x["display_name"]} for x in d.get("results", [])],
                  key=lambda x: x["name"])


def publishers(con, cfg, q):
    if len((q or "").strip()) < 2:
        return []
    params = {"search": q.strip()[:100], "per-page": 8, "select": "id,display_name,works_count,country_codes"}
    d = _cached(con, "pub:" + q.strip().lower(), 7 * 86400, lambda: _oa(cfg, "/publishers", params))
    return [{"id": x["id"].rsplit("/", 1)[-1], "name": x["display_name"], "works": x.get("works_count")} for x in d.get("results", [])]


def _wiki(con, qid):
    """Founding year, publisher and a short summary from Wikidata and Wikipedia."""
    ua = "ResearchDesk/1.0 (+https://github.com/SanbedDas/research-desk; journal finder)"

    def fetch():
        e = list(_get("https://www.wikidata.org/wiki/Special:EntityData/%s.json" % qid, ua)["entities"].values())[0]
        claims = e.get("claims") or {}
        years = [int(m.group(1)) for c in claims.get("P571", []) for m in
                 [re.match(r"[+](\d{4})", str(((c.get("mainsnak") or {}).get("datavalue") or {}).get("value", {}).get("time", "")))] if m]
        title = (e.get("sitelinks") or {}).get("enwiki", {}).get("title")
        out = {"founded": min(years) if years else None, "description": (e.get("descriptions") or {}).get("en", {}).get("value", ""),
               "wikidata": "https://www.wikidata.org/wiki/" + qid, "wikipedia": "", "summary": ""}
        if title:
            try:
                s = _get("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_")), ua)
                out["summary"] = s.get("extract") or ""
                out["wikipedia"] = ((s.get("content_urls") or {}).get("desktop") or {}).get("page", "")
            except RuntimeError:
                pass
        return out
    return _cached(con, "wiki:" + qid, 30 * 86400, fetch)


def detail(con, cfg, sid, templates=()):
    sid = _sid(sid)
    s = _cached(con, "source:" + sid, 7 * 86400, lambda: _oa(cfg, "/sources/" + sid, {}))
    c = card(s)
    c["topics"] = [{"name": t["display_name"], "field": (t.get("field") or {}).get("display_name", ""), "count": t.get("count")}
                   for t in (s.get("topics") or [])[:8]]
    c["fields"] = sorted({t["field"] for t in c["topics"] if t["field"]})
    c["listed_in"] = s.get("listed_in") or []
    c["years"] = [{"year": y["year"], "works": y["works_count"], "citations": y["cited_by_count"]}
                  for y in sorted(s.get("counts_by_year") or [], key=lambda y: y["year"])]
    c["openalex"] = "https://openalex.org/sources/" + sid
    c["doaj_url"] = "https://doaj.org/toc/%s" % c["issn"] if c["doaj"] and c["issn"] else ""
    qid = ((s.get("ids") or {}).get("wikidata") or "").rsplit("/", 1)[-1]
    c["wiki"] = {}
    if qid.startswith("Q"):
        try:
            c["wiki"] = _wiki(con, qid)
        except RuntimeError:
            pass
    founded = c["wiki"].get("founded")
    c["founded"], c["founded_source"] = (founded, "Wikidata") if founded else (c["first_year"], "the earliest article OpenAlex has")
    c["age"] = dt.date.today().year - c["founded"] if c["founded"] else None
    names = [c["name"].lower()] + [a.lower() for a in s.get("alternate_titles") or []]
    norm = lambda x: re.sub(r"[^a-z0-9]+", " ", x.lower()).strip()
    names = {norm(n) for n in names}
    c["templates"] = [{"id": t["id"], "name": t["name"]} for t in templates
                      if norm(t["name"].split(" (")[0]) in names or norm(t["name"]) in names][:3]  # a Write template for this journal
    return c


STOP = set("""the and for with from that this these those into onto over under between within without about using use used
via our we are was were has have had its their they them than then also which while where when what how why can could may
might will would should not but all any each both such more most other some only very well here there show shows shown
study studies paper results result new based two three one approach method methods model models data analysis""".split())


def suggest(con, cfg, text):
    """Journals that publish papers like this text: where the 200 most similar recent papers in OpenAlex appeared."""
    words, seen = [], set()
    for w in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", text or ""):
        if w.lower() not in STOP and w.lower() not in seen:
            seen.add(w.lower())
            words.append(w)
    if len(words) < 3:
        raise ValueError("Paste a title and abstract (a few sentences at least).")
    # OpenAlex wants every word of a plain search to match, so a whole abstract finds nothing. Ask for papers with any
    # of its words instead: the relevance ranking puts those sharing the most terms first, and the venues of the top
    # 200 are the answer
    q = " OR ".join('"%s"' % w if "-" in w else w for w in words[:30])
    params = {"search": q, "per-page": 200, "select": "primary_location",
              "filter": "publication_year:>%d" % (dt.date.today().year - 8)}
    res = _cached(con, "suggest2:" + q.lower(), 86400, lambda: _oa(cfg, "/works", params)).get("results", [])
    counts = {}
    for w in res:
        src = ((w.get("primary_location") or {}).get("source") or {}).get("id")
        if src:
            k = src.rsplit("/", 1)[-1]
            counts[k] = counts.get(k, 0) + 1
    ids = sorted(counts, key=lambda k: -counts[k])[:20]
    if not ids:
        return []
    sp = {"filter": "openalex:" + "|".join(ids), "per-page": 25, "select": SOURCE_FIELDS + ",type,is_preprint_repository"}
    d = _cached(con, "srcs:" + ",".join(ids), 7 * 86400, lambda: _oa(cfg, "/sources", sp))
    out = []
    for s in d.get("results", []):
        if s.get("type") == "ebook platform":
            continue
        c = card(s)
        c["matches"] = counts.get(c["id"], 0)
        c["preprint"] = bool(s.get("is_preprint_repository")) or s.get("type") == "repository"
        out.append(c)
    return sorted(out, key=lambda c: (c["preprint"], -c["matches"]))


def from_library(con):
    """The journals the user's own library papers appeared in, most common first (no network)."""
    rows = con.execute("SELECT venue FROM papers WHERE venue != '' AND venue NOT LIKE 'arXiv %' AND venue != 'bioRxiv'").fetchall()
    counts = {}
    for r in rows:
        v = re.sub(r"\s+\d.*$", "", r["venue"]).strip()  # "Annual Review ... 6, 219-244 (2015)" -> the journal name
        if len(v) > 2:
            counts[v] = counts.get(v, 0) + 1
    return [{"name": k, "papers": v} for k, v in sorted(counts.items(), key=lambda kv: -kv[1])[:12]]


def saved(con):
    return [dict(r) for r in con.execute("SELECT * FROM journals_saved ORDER BY added DESC")]


def save(con, body, now):
    sid = _sid(body.get("id"))
    con.execute("INSERT OR REPLACE INTO journals_saved(id,name,publisher,issn,note,added) VALUES(?,?,?,?,?,?)",
                (sid, str(body.get("name") or "")[:300], str(body.get("publisher") or "")[:300], str(body.get("issn") or "")[:20],
                 str(body.get("note") or "")[:2000], now))


def unsave(con, sid):
    con.execute("DELETE FROM journals_saved WHERE id=?", (_sid(sid),))


def with_jif(con, items):
    """Adds the official Journal Impact Factor the user entered (Clarivate's figure is licensed, so the desk cannot fetch
    it) to each journal dict that has one, as "jif": {value, year, source}."""
    ids = [i["id"] for i in items if isinstance(i, dict) and i.get("id")]
    if not ids:
        return items
    rows = {r["id"]: r for r in con.execute("SELECT * FROM journal_if WHERE id IN (%s)" % ",".join("?" * len(ids)), ids)}
    for i in items:
        r = rows.get(i.get("id")) if isinstance(i, dict) else None
        if r:
            i["jif"] = {"value": r["value"], "year": r["year"], "source": r["source"] or ""}
    return items


def set_jif(con, body, now):
    """Stores (or, with no value, clears) the official Impact Factor for one journal."""
    sid = _sid(body.get("id"))
    raw = str(body.get("value") if body.get("value") is not None else "").strip().replace(",", ".")
    if not raw:
        con.execute("DELETE FROM journal_if WHERE id=?", (sid,))
        return None
    try:
        value = float(raw)
    except ValueError:
        raise ValueError("The Impact Factor should be a number, for example 5.4.")
    if not 0 <= value < 1000:
        raise ValueError("The Impact Factor should be between 0 and 1000.")
    year = str(body.get("year") or "").strip()
    this = dt.date.today().year
    if not year.isdigit() or not 1975 <= int(year) <= this:
        raise ValueError("Give the year of the Impact Factor (the JCR year), 1975 to %d." % this)
    source = str(body.get("source") or "").strip()[:500]
    if source and not re.match(r"https?://", source):
        raise ValueError("The source should be a web link (https://...), or left empty.")
    con.execute("INSERT OR REPLACE INTO journal_if(id,value,year,source,updated) VALUES(?,?,?,?,?)",
                (sid, round(value, 3), int(year), source, now))
    return {"value": round(value, 3), "year": int(year), "source": source}


def _other_number(q):
    """The query with one word at a time in the other number (communication ⇄ communications, letter ⇄ letters,
    review ⇄ reviews), since a journal's name may use either: the variants to try, most likely first."""
    words = q.strip().split()
    keep = {"physics", "mathematics", "economics", "genetics", "dynamics", "mechanics", "optics", "series", "analysis", "of", "and",
            "the", "for", "in", "on"}
    out = []
    for i, w in enumerate(words):
        lw = w.lower()
        if len(lw) <= 3 or not lw.isalpha() or lw in keep:
            continue
        if lw.endswith("ies"):
            v = w[:-3] + "y"
        elif lw.endswith("s") and not lw.endswith("ss"):
            v = w[:-1]
        elif lw.endswith("y") and lw[-2:-1] not in "aeiou":
            v = w[:-1] + "ies"
        elif lw.endswith(("al", "ic", "ar")) and lw not in ("journal", "material", "signal", "annal", "mechanic", "seminar", "topic",
                                                            "clinic", "polymer", "letter"):  # adjectives (physical, chemical) take no plural
            continue
        else:
            v = w + "s"
        out.append(" ".join(words[:i] + [v] + words[i + 1:]))
    return out
