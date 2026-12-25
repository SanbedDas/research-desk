"""Research Radar: what is new for this researcher, beyond the arXiv / bioRxiv feed in desk.py.

* Watching: institutions, journals and research topics followed through OpenAlex (people stay in Peers). Their new
  works, and OpenAlex search results for the feed's search terms (journals that are not on arXiv), join each refresh
  as candidates and are ranked like every other paper.
* Projects: the active Research projects are added to the ranking, so a paper can be marked as bearing on one.
* Briefings: a daily or weekly digest written by a model from the papers the feed kept in that period. Each finding
  must quote its paper's abstract and is checked against it (extract.verify_at); paper ids that were not in the period
  are dropped. Findings (from the abstract) and why they matter (the model's reading) are kept apart.
* Trends: how fast the literature on each search term and watched topic is growing, counted by OpenAlex per year.
  No AI: the counts and the query are shown as they are.
"""
import datetime as dt
import json
import re
import uuid

import extract
import journals

SCHEMA = """
CREATE TABLE IF NOT EXISTS radar_watch(id TEXT PRIMARY KEY, kind TEXT NOT NULL, oa_id TEXT NOT NULL, name TEXT NOT NULL,
  hint TEXT DEFAULT '', created TEXT);
CREATE TABLE IF NOT EXISTS radar_briefings(id TEXT PRIMARY KEY, period TEXT, start TEXT, end TEXT, created TEXT,
  model TEXT, data TEXT);
"""
# what can be watched: OpenAlex entity, and the works filter that finds its new papers
KINDS = {"institution": ("institutions", "authorships.institutions.id", "Institution or lab"),
         "source": ("sources", "primary_location.source.id", "Journal"),
         "topic": ("topics", "topics.id", "Research topic")}
SEL = "id,doi,title,publication_date,publication_year,authorships,primary_location,abstract_inverted_index,type"
PER_WATCH, PER_TERM = 12, 10


def init(con):
    con.executescript(SCHEMA)
    cols = [r[1] for r in con.execute("PRAGMA table_info(papers)")]
    if "watch" not in cols:
        con.execute("ALTER TABLE papers ADD COLUMN watch TEXT DEFAULT ''")  # the watched entity that brought it in
    if "project" not in cols:
        con.execute("ALTER TABLE papers ADD COLUMN project TEXT DEFAULT ''")  # the Research project it bears on
    con.commit()


def _wid(u):
    return (u or "").rsplit("/", 1)[-1]


# ---------------------------------------------------------------- watching
def find(cfg, kind, q, n=10):
    """OpenAlex autocomplete for an institution, journal or topic."""
    if kind not in KINDS:
        raise ValueError("Watch an institution, a journal or a topic.")
    d = journals._oa(cfg, "/" + KINDS[kind][0], {"search": q.strip()[:100], "per-page": n})

    def hint(r):
        if kind == "topic":
            return " · ".join(x for x in ((r.get("subfield") or {}).get("display_name"), (r.get("field") or {}).get("display_name")) if x)
        if kind == "institution":
            return " · ".join(x for x in (r.get("type"), r.get("country_code")) if x)
        return " · ".join(x for x in (r.get("host_organization_name"), r.get("issn_l")) if x)
    return [{"id": _wid(r.get("id")), "name": r.get("display_name") or "", "hint": hint(r) or "",
             "works": r.get("works_count")} for r in d.get("results", [])[:n]]


_SUGGEST = {}


def suggest(cfg, kind, q):
    """Suggestions as you type: OpenAlex's autocomplete (names that start like the text: "syracuse", "ncbs"), then its
    search (words anywhere: "max planck dynamics"), without repeats. Kept for the session."""
    if kind not in KINDS:
        raise ValueError("Watch an institution, a journal or a topic.")
    q = " ".join(q.split())[:100]
    key = (kind, q.lower())
    if key not in _SUGGEST:
        out, errors = [], []

        def add(rows):
            seen = {x["id"] for x in out}
            out.extend(x for x in rows if x["id"] not in seen)

        def safe(f):  # one slow or refused lookup must not hide what the others found
            try:
                return f()
            except (RuntimeError, ValueError) as e:
                errors.append(str(e))
                return []
        if kind != "topic":  # a topic's autocomplete hint is a paragraph; its search gives the field instead
            add(safe(lambda: [{"id": _wid(r.get("id")), "name": r.get("display_name") or "", "hint": r.get("hint") or "",
                               "works": r.get("works_count")}
                              for r in journals._oa(cfg, "/autocomplete/" + KINDS[kind][0], {"q": q}).get("results", [])[:6]]))
        add(safe(lambda: find(cfg, kind, q)))
        words = q.split()
        if len(out) < 3 and len(words) >= 2:  # the last word is still being typed ("max planck dyn"): search without it
            part = words[-1].lower()
            add([x for x in safe(lambda: find(cfg, kind, " ".join(words[:-1]), 50))
                 if any(w.lower().startswith(part) for w in re.findall(r"\w+", x["name"]))])
        if not out and errors:
            raise RuntimeError(errors[0])
        _SUGGEST[key] = out[:10]
    return _SUGGEST[key]


def watching(con):
    return [dict(r) for r in con.execute("SELECT * FROM radar_watch ORDER BY kind, name")]


def watch(con, body, now):
    kind, oa = str(body.get("kind") or ""), re.sub(r"[^A-Za-z0-9]", "", str(body.get("id") or ""))
    if kind not in KINDS or not oa:
        raise ValueError("Pick something to watch.")
    if con.execute("SELECT 1 FROM radar_watch WHERE kind=? AND oa_id=?", (kind, oa)).fetchone():
        return
    con.execute("INSERT INTO radar_watch VALUES(?,?,?,?,?,?)", ("w-" + uuid.uuid4().hex[:10], kind, oa,
                                                                str(body.get("name") or oa)[:200], str(body.get("hint") or "")[:200], now))


def unwatch(con, wid):
    con.execute("DELETE FROM radar_watch WHERE id=?", (wid,))


def _abstract(w):
    inv = w.get("abstract_inverted_index") or {}
    return " ".join(word for _, word in sorted((i, word) for word, idx in inv.items() for i in idx))


def candidate(w, watch_id=""):
    """An OpenAlex work in the shape the feed ranks (desk.refresh). arXiv works keep their arXiv id, so the same
    preprint coming from arXiv and from OpenAlex is one paper."""
    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
    m = re.match(r"10\.48550/arxiv\.(.+)", doi)
    pid = "arxiv:" + m.group(1) if m else "doi:" + doi if doi else "openalex:" + _wid(w.get("id"))
    names = [(a.get("author") or {}).get("display_name") or a.get("raw_author_name") or "" for a in w.get("authorships") or []]
    src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
    return {"id": pid, "title": " ".join((w.get("title") or "").split()), "abstract": _abstract(w),
            "authors": ", ".join(names[:6]), "all_authors": names, "year": str(w.get("publication_year") or ""),
            "venue": src, "url": "https://doi.org/" + doi if doi else w.get("id") or "", "source": "openalex",
            "doi": "" if m else doi, "topic_id": None, "watch": watch_id}


def watch_candidates(con, cfg, days=14):
    """New works from every watched institution, journal and topic, and OpenAlex results for the search terms."""
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    out, errors = [], []
    for w in watching(con):
        _, field, _ = KINDS[w["kind"]]
        try:
            d = journals._oa(cfg, "/works", {"filter": "%s:%s,from_publication_date:%s,has_abstract:true" % (field, w["oa_id"], since),
                                             "sort": "publication_date:desc", "per-page": PER_WATCH, "select": SEL})
            out += [candidate(x, w["name"]) for x in d.get("results", [])]
        except RuntimeError as e:
            errors.append("OpenAlex (%s): %s" % (w["name"], e))
    if cfg.get("use_openalex", True):
        for t in (cfg.get("search_terms") or [])[:6]:
            try:
                d = journals._oa(cfg, "/works", {"search": t, "filter": "from_publication_date:%s,has_abstract:true" % since,
                                                 "sort": "publication_date:desc", "per-page": PER_TERM, "select": SEL})
                out += [candidate(x) for x in d.get("results", []) if not (x.get("doi") or "").lower().count("10.48550/arxiv")]
            except RuntimeError as e:
                errors.append("OpenAlex search '%s': %s" % (t, e))
    return [c for c in out if c["title"] and len(c["abstract"]) > 80], errors


# ---------------------------------------------------------------- projects in the ranking
def projects_text(con):
    """The active Research projects, for the ranking prompt: their ids, questions, hypotheses and open questions."""
    try:
        ps = [dict(r) for r in con.execute("SELECT * FROM rp_projects WHERE status='active' ORDER BY updated DESC LIMIT 8")]
    except Exception:  # Research not set up yet
        return "", set()
    if not ps:
        return "", set()
    lines = ["ACTIVE RESEARCH PROJECTS (id: title; question; hypothesis; open questions)"]
    for p in ps:
        opens = [r[0] for r in con.execute("SELECT title FROM rp_items WHERE project=? AND kind IN ('question','hypothesis') "
                                           "AND status IN ('','open','unsure') LIMIT 5", (p["id"],))]
        lines.append("%s: %s; %s; %s; %s" % (p["id"], p["title"], p["question"] or "-", p["hypothesis"] or "-", " | ".join(opens) or "-"))
    return "\n".join(lines), {p["id"] for p in ps}


# ---------------------------------------------------------------- briefings
BRIEF_PROMPT = """{profile}
{projects}

Below are the papers the researcher's feed kept {span}, with the reason each was kept. Write their research briefing:
what is new and why it matters to them. Judge only from the titles and abstracts; never add results that are not in
an abstract.

<<<
{papers}
>>>

Return a JSON object:
"headline": one sentence on the most important development of the period.
"highlights": up to {n} papers worth their time, most important first. Each: {{"paper": "<id>", "finding": "<what the
  paper reports, one sentence, faithful to the abstract>", "evidence": "<one sentence copied EXACTLY from its abstract
  that states the finding>", "why": "<why it matters to this researcher: your interpretation>", "project": "<id of the
  project it bears on, or empty>"}}
"themes": up to 4 topics several papers share. Each: {{"title": ..., "note": "<one or two sentences>", "papers": [ids]}}
"methods": new or spreading methods, tools or datasets. Each: {{"name": ..., "note": ..., "papers": [ids]}}
"connections": links between fields: a method or idea from one area showing up in another. Each: {{"note": ...,
  "papers": [ids]}}
Use only ids from the list. Leave a list empty rather than stretch."""


def period_bounds(period, today=None):
    today = today or dt.date.today()
    if period == "weekly":
        start = today - dt.timedelta(days=today.weekday())
        return start, start + dt.timedelta(days=6)
    return today, today


def briefing_papers(con, start, end, cap=30):
    """The papers the feed kept in the period, best first. A daily briefing on a quiet day reaches back three days."""
    q = ("SELECT id,title,authors,venue,year,abstract,why,closeness,transfer,watch,project,peer_id,url FROM papers "
         "WHERE added >= ? AND added < ? AND kind IN ('feed','peer','topic') AND vote != -1 "
         "ORDER BY closeness+transfer DESC, added DESC LIMIT ?")
    rows = [dict(r) for r in con.execute(q, (start.isoformat(), (end + dt.timedelta(days=1)).isoformat(), cap))]
    if len(rows) < 3 and start == end:
        rows = [dict(r) for r in con.execute(q, ((start - dt.timedelta(days=3)).isoformat(),
                                                 (end + dt.timedelta(days=1)).isoformat(), cap))]
    return rows


def make_briefing(con, cfg, ask, profile, period, now, progress=lambda m: None):
    start, end = period_bounds(period)
    papers = briefing_papers(con, start, end)
    if not papers:
        raise ValueError("The feed kept no papers %s yet. Refresh the feed first." % ("today" if period == "daily" else "this week"))
    ptxt, pids = projects_text(con)
    listing = "\n\n".join("id: %s\ntitle: %s\nauthors: %s\nvenue: %s\nkept because: %s\nabstract: %s" % (
        p["id"], p["title"], p["authors"], p["venue"], p["why"] or "-", (p["abstract"] or "")[:1500]) for p in papers)
    progress("Asking the model to write the briefing")
    try:
        out, model = ask(BRIEF_PROMPT.format(profile=profile, projects=ptxt, papers=listing, n=6,
                                             span="today" if period == "daily" else "this week"))
    except ValueError:
        raise RuntimeError("The model's answer was not in the form asked for. Try again.")
    if not isinstance(out, dict):
        raise RuntimeError("The model's answer could not be read. Try again.")
    by = {p["id"]: p for p in papers}
    ids = lambda xs: [x for x in (xs or []) if x in by]
    progress("Checking every finding against its abstract")
    highlights, dropped = [], 0
    for h in (out.get("highlights") or [])[:8]:
        p = by.get(str(h.get("paper") or ""))
        if not p or not str(h.get("finding") or "").strip():
            dropped += 1  # a paper that was not in the period
            continue
        v = extract.verify_at(str(h.get("evidence") or ""), p["abstract"] or "")
        highlights.append({"paper": p["id"], "finding": str(h["finding"])[:600], "why": str(h.get("why") or "")[:600],
                           "evidence": v["passage"], "verdict": v["verdict"],
                           "project": h.get("project") if h.get("project") in pids else ""})
    groups = {k: [dict(note=str(g.get("note") or "")[:600], title=str(g.get("title") or g.get("name") or "")[:200], papers=ids(g.get("papers")))
                  for g in (out.get(k) or [])[:5] if ids(g.get("papers"))] for k in ("themes", "methods", "connections")}
    data = {"headline": str(out.get("headline") or "")[:400], "highlights": highlights, "dropped": dropped,
            "papers": [{k: p[k] for k in ("id", "title", "authors", "venue", "year", "url", "watch", "project")} for p in papers],
            "trends": growth(con, cfg), **groups}
    bid = "br-" + uuid.uuid4().hex[:10]
    con.execute("INSERT INTO radar_briefings VALUES(?,?,?,?,?,?,?)", (bid, period, start.isoformat(), end.isoformat(), now, model,
                                                                      json.dumps(data)))
    con.commit()
    return {"id": bid, "period": period, "highlights": len(highlights), "model": model}


def briefings(con, limit=12):
    return [dict(r, data=json.loads(r["data"])) for r in con.execute("SELECT * FROM radar_briefings ORDER BY created DESC LIMIT ?", (limit,))]


def due(con, cfg):
    """The briefing period that is due and has none yet, by the user's setting (radar_briefing: off, daily, weekly)."""
    period = cfg.get("radar_briefing") or "off"
    if period not in ("daily", "weekly"):
        return None
    start, _ = period_bounds(period)
    have = con.execute("SELECT 1 FROM radar_briefings WHERE period=? AND start=?", (period, start.isoformat())).fetchone()
    return None if have else period


# ---------------------------------------------------------------- trends (no AI)
def growth(con, cfg):
    """Works per year for each search term and watched topic (OpenAlex), and how the last full year compares with three
    years before. A count, not a judgement: wording and indexing change counts too."""
    this = dt.date.today().year
    years = list(range(this - 5, this))
    rows = []
    items = [("term", t, {"search": t}) for t in (cfg.get("search_terms") or [])[:6]]
    items += [("topic", w["name"], {"filter": "topics.id:" + w["oa_id"]}) for w in watching(con) if w["kind"] == "topic"][:6]
    for kind, label, params in items:
        flt = "publication_year:%d-%d" % (years[0], years[-1])
        p = dict(params, group_by="publication_year")
        p["filter"] = ",".join(x for x in (p.get("filter"), flt) if x)
        try:
            d = journals._cached(con, "radar-growth:%s:%s" % (this, json.dumps(p, sort_keys=True)), 7 * 86400,
                                 lambda: journals._oa(cfg, "/works", p))
        except RuntimeError:
            continue
        counts = {int(g["key"]): g["count"] for g in d.get("group_by", []) if str(g.get("key", "")).isdigit()}
        last, base = counts.get(years[-1], 0), counts.get(years[-4], 0)
        rows.append({"kind": kind, "label": label, "counts": [counts.get(y, 0) for y in years], "years": years,
                     "change": round((last - base) / base * 100) if base else None,
                     "query": p.get("search") or label})
    return rows
