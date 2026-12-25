"""Citation Context Explorer: how other papers cite a paper, in their own sentences.

For a library paper, the open-access papers that cite it come from OpenAlex. Each one's open text is fetched (arXiv,
then the open copies OpenAlex lists, as the citation checker does) and, without AI:
1. the paper is found in its reference list (its title's words, or the first author's surname and the year), which
   gives its number ([12]) or its author-year form (Smith et al., 2014);
2. every in-text citation of it is found ([12], [10-14], [3, 12], Smith et al. (2014), (Smith and Lee, 2014)…);
3. the sentence it sits in is kept, with its page;
4. the sentence is sorted by the words it uses: supporting ("consistent with", "confirms"), contrasting ("in
   contrast to", "unlike", "fails"), using a method ("following", "we use the method of") or mentioning. The cue that
   decided it is shown, so the label can be judged.
Results are kept per citing paper, so looking again only reads papers not read yet.
"""
import json
import re
import threading
import time
import urllib.parse

import checks
import library

SCHEMA = """
CREATE TABLE IF NOT EXISTS cite_contexts(target TEXT NOT NULL, citing TEXT NOT NULL, data TEXT, fetched REAL,
  PRIMARY KEY(target, citing));
"""
MAX_CITERS = 40
JOBS = {}
CUES = [  # (kind, phrases): the first kind whose phrase is in the sentence wins, in this order
    ("contrasting", ["in contrast to", "in contrast with", "contrary to", "unlike", "disagree", "inconsistent with", "at odds with",
                     "fails to", "failed to", "does not account", "cannot explain", "differs from", "challenge", "contradict",
                     "overestimate", "underestimate", "not supported by", "in conflict with", "however,"]),
    ("supporting", ["consistent with", "in agreement with", "in line with", "agrees with", "agree with", "agreement with", "confirm",
                    "corroborat", "as predicted by", "as found in", "as shown in", "as shown by", "as reported", "supports",
                    "in accordance with", "similar to", "reproduce", "verified", "validates", "matches"]),
    ("method", ["following", "we follow", "we use", "we used", "we adopt", "adopted from", "using the method", "using the approach",
                "using the model", "the method of", "the approach of", "the model of", "the framework of", "as in", "implemented",
                "we employ", "based on the", "we apply", "we extend", "extending"]),
]
STEMS = {"confirm", "corroborat", "reproduce", "challenge", "contradict", "overestimate", "underestimate", "disagree", "implemented"}


def _cue(phrase, low):
    """A cue phrase as whole words ("as in" is not in "has interesting"); stems match their forms (confirm, confirms)."""
    return re.search(r"(?<![a-z])" + re.escape(phrase.rstrip(",")) + ("" if phrase in STEMS else r"(?![a-z])"), low) is not None


KINDS = {"supporting": "Supporting", "contrasting": "Contrasting", "method": "Uses its method", "mentioning": "Mentions"}


def init(con):
    con.executescript(SCHEMA)
    con.commit()


# ---------------------------------------------------------------- the paper being cited
def _target(con, pid):
    r = con.execute("SELECT id,title,authors,year,doi,url FROM papers WHERE id=?", (pid,)).fetchone()
    if not r:
        raise ValueError("No such paper.")
    p = dict(r)
    first = re.split(r",| and ", p["authors"] or "")[0].strip()
    p["surname"] = (first.split()[-1] if first else "").strip(".")
    p["words"] = [w for w in re.findall(r"[a-z]{4,}", (p["title"] or "").lower()) if w not in ("with", "from", "their", "this", "that", "into")]
    names = [a.strip() for a in re.split(r",| and ", p["authors"] or "") if a.strip()]
    p["coauthors"] = [n.split()[-1].strip(".") for n in names[1:4] if len(n.split()[-1]) > 2]
    p["numbers"] = re.findall(r"\b\d{3,6}\b", re.sub(r"\((?:19|20)\d\d\)", "", (con.execute("SELECT venue FROM papers WHERE id=?", (pid,)).fetchone() or [""])[0] or ""))
    try:
        p["year_i"] = int(str(p["year"] or "")[:4])
    except ValueError:
        p["year_i"] = 0
    return p


def citing_works(con, p):
    """The open-access works OpenAlex says cite the paper, most cited first (cached a week)."""
    def fetch():
        works = library.works_for({"id": p["id"], "title": p["title"]})
        if not works:
            return {"total": 0, "items": []}
        ids = "|".join(w["id"].rsplit("/", 1)[-1] for w in works)
        raw = library.get(library.OA + "?" + urllib.parse.urlencode({
            "filter": "cites:%s,open_access.is_oa:true" % ids, "per-page": MAX_CITERS, "sort": "cited_by_count:desc",
            "select": library.CITE_FIELDS}))
        raw_all = library.get(library.OA + "?" + urllib.parse.urlencode({"filter": "cites:" + ids, "per-page": 1, "select": "id"}))
        data, total = json.loads(raw) if raw else {}, (json.loads(raw_all).get("meta") or {}).get("count", 0) if raw_all else 0
        items = []
        for w in data.get("results") or []:
            doi = (w.get("doi") or "").replace("https://doi.org/", "")
            arxiv = next((re.sub(r"v\d+$", "", u.rsplit("/", 1)[-1]) for u in [(w.get("ids") or {}).get("arxiv") or "",
                          ((w.get("primary_location") or {}).get("landing_page_url") or "")] if "arxiv.org" in u), "")
            names = [a["author"]["display_name"] for a in w.get("authorships") or [] if a.get("author")]
            items.append({"oa": w["id"].rsplit("/", 1)[-1], "title": w.get("title") or "Untitled", "year": w.get("publication_year"),
                          "authors": ", ".join(names[:3]) + (" et al." if len(names) > 3 else ""), "cited": w.get("cited_by_count") or 0,
                          "doi": doi, "arxiv": arxiv, "url": ("https://doi.org/" + doi) if doi else ("https://arxiv.org/abs/" + arxiv if arxiv else w["id"])})
        return {"total": total, "items": items}
    return checks._cached(con, "cite-ctx-works:" + p["id"], fetch, ttl=7 * 86400)


# ---------------------------------------------------------------- finding the citations in a citing paper's text
def _refs_start(text):
    hits = [m.start() for m in re.finditer(r"\n\s*(References|REFERENCES|Bibliography|BIBLIOGRAPHY|Literature Cited|References and Notes)\s*\n", text)]
    hits = [h for h in hits if h > len(text) * 0.35]
    return hits[-1] if hits else -1


def _ref_entries(refs):
    """The reference list cut into entries, with their numbers when it is numbered."""
    flat = refs.replace("\f", "\n")
    numbered = list(re.finditer(r"(?:^|\n)\s*\[?(\d{1,3})[\].)]\s+", flat))
    if len(numbered) >= 5:
        out = []
        for i, m in enumerate(numbered):
            end = numbered[i + 1].start() if i + 1 < len(numbered) else len(flat)
            out.append((int(m.group(1)), re.sub(r"\s+", " ", flat[m.end():end])[:600]))
        return out
    # not numbered: split before lines that begin with a surname and initials
    parts = re.split(r"\n(?=[A-Z][A-Za-z'\-]+,?\s+(?:[A-Z]\.|[A-Z][a-z]+,))", flat)
    return [(None, re.sub(r"\s+", " ", x)[:600]) for x in parts if len(x.strip()) > 20]


def _matches(entry, p):
    """Is this reference-list entry the paper? Its DOI; or most of its title's words with its author or year; or, as
    physics journals cite without titles, its first author at the start of the entry and its year (±1, preprint and
    journal versions)."""
    low = entry.lower()
    if p["doi"] and p["doi"].lower() in low:
        return True
    tw = p["words"]
    title_hit = bool(tw) and sum(w in low for w in tw) >= max(2, 0.6 * len(tw))
    years = [str(y) for y in (p["year_i"], p["year_i"] - 1, p["year_i"] + 1)] if p["year_i"] else []
    year_hit = any(re.search(r"\b%s[a-z]?\b" % y, entry) for y in years)
    sn = re.escape(p["surname"]) if p["surname"] else None
    name_hit = bool(sn and re.search(r"\b%s\b" % sn, entry))
    name_first = bool(sn and re.search(r"\b%s\b" % sn, entry[:45]))
    # without a title, the first author and year are not enough (one author, two papers a year): a co-author or the
    # article number must be there too
    co = any(re.search(r"\b%s\b" % re.escape(c), entry) for c in p["coauthors"])
    num = any(n in entry for n in p["numbers"])
    return (title_hit and (name_hit or year_hit)) or (name_first and year_hit and (co or num or not p["coauthors"]))


def _expand(group):
    """'3, 7-9, 12' -> {3, 7, 8, 9, 12}"""
    out = set()
    for part in re.split(r"\s*,\s*", group):
        m = re.match(r"(\d+)\s*[-–]\s*(\d+)$", part)
        if m and int(m.group(2)) - int(m.group(1)) < 40:
            out |= set(range(int(m.group(1)), int(m.group(2)) + 1))
        elif part.strip().isdigit():
            out.add(int(part))
    return out


def _sentence(body, i, j):
    """The sentence around body[i:j], with the one before it when it is very short."""
    starts = [m.end() for m in re.finditer(r"[.!?]\s+(?=[A-Z(\[])", body[max(0, i - 1200):i])]
    s0 = max(0, i - 1200) + (starts[-1] if starts else 0)
    m = re.search(r"[.!?](?=\s+[A-Z(]|\s*$)", body[j:j + 900])
    s1 = j + (m.end() if m else min(400, len(body) - j))
    if s1 - s0 < 60 and len(starts) > 1:
        s0 = max(0, i - 1200) + starts[-2]
    return s0, s1


def _numbered(text, p):
    """A numbered reference list, wherever it is (two-column journals put it mid-text, often with no heading):
    entries "[12] …" or "12. …"; the paper's number in it, the style, and where its entry is."""
    for style, rx in (("bracket", r"(?:^|\n)\s*\[(\d{1,3})\]\s+"), ("dot", r"(?:^|\n)\s*(\d{1,3})\.\s+(?=[A-Z])")):
        ent = list(re.finditer(rx, text))
        if len(ent) < 5:
            continue
        for i, m in enumerate(ent):
            end = min(ent[i + 1].start() if i + 1 < len(ent) else len(text), m.end() + 500)
            if _matches(text[m.end():end], p):
                return int(m.group(1)), style, (m.start(), end)
        return None, style, None
    return None, None, None


def _author_year_entry(text, p):
    """In an author-year reference list (no numbers), a line-window naming the paper."""
    rs = _refs_start(text)
    start = rs if rs >= 0 else int(len(text) * 0.5)
    for e in _ref_entries(text[start:]):
        if _matches(e[1], p):
            return True
    return False


def contexts(text, p):
    """Where a citing paper's text cites p: [{text, marker, page, kind, cue}], and how it was found."""
    text = text or ""
    num, style, entry = _numbered(text, p)
    spans = []
    if num is not None:
        brackets = len(re.findall(r"\[\d{1,3}(?:\s*[-–,]\s*\d{1,3})*\]", text))
        rx = r"\[(\d{1,3}(?:\s*[-–,]\s*\d{1,3})*)\]" if style == "bracket" or brackets >= 5 else r"\((\d{1,3}(?:\s*[-–,]\s*\d{1,3})*)\)"
        for m in re.finditer(rx, text):
            if entry[0] <= m.start() < entry[1]:
                continue
            if num in _expand(m.group(1)):
                spans.append((m.start(), m.end()))
        how = "reference %s" % ("[%d]" % num if rx.startswith("\\[") else "(%d)" % num)
    elif p["surname"] and _author_year_entry(text, p):
        sn, years = re.escape(p["surname"]), "|".join(str(y) for y in (p["year_i"], p["year_i"] + 1, p["year_i"] - 1))
        rx = r"\b%s(?:\s+et\s*\.?\s*al\.?|\s+(?:and|&)\s+[A-Z][A-Za-z'\-]+)?\s*,?\s*[(\[]?\s*(?:%s)[a-z]?\b" % (sn, years)
        spans = [(m.start(), m.end()) for m in re.finditer(rx, text)]
        how = "%s (%s)" % (p["surname"], p["year_i"])
    else:
        return [], ("not found in its reference list" if style or _refs_start(text) >= 0 else "no reference list found")
    rs = _refs_start(text)
    out, seen = [], set()
    for i, j in spans:
        if rs >= 0 and i >= rs:  # in the reference list itself
            continue
        s0, s1 = _sentence(text, i, j)
        sent = re.sub(r"\s+", " ", text[s0:s1].replace("\f", " ")).strip()
        if len(sent) < 25 or sent in seen:
            continue
        seen.add(sent)
        low = sent.lower()
        kind, cue = "mentioning", ""
        for k, phrases in CUES:
            c = next((ph for ph in phrases if _cue(ph, low)), "")
            if c:
                kind, cue = k, c.strip(",")
                break
        out.append({"text": sent[:1200], "marker": re.sub(r"\s+", " ", text[i:j]), "page": text[:i].count("\f") + 1,
                    "kind": kind, "cue": cue})
    return out[:12], how


# ---------------------------------------------------------------- the job, and the page's data
def _read_one(con, p, w):
    rec = {"doi": checks.norm_doi(w["doi"] or ""), "arxiv": w["arxiv"] or "", "title": w["title"], "abstract": ""}
    try:
        src = checks.source_text(con, rec)
    except Exception as e:  # noqa: BLE001  (one paper failing must not stop the rest)
        return {"status": "error", "how": str(e)[:200], "contexts": []}
    if src["kind"] != "full text":
        return {"status": "no text", "how": "no open full text", "contexts": []}
    ctx, how = contexts(src["text"], p)
    return {"status": "ok" if ctx else "none", "how": how, "contexts": ctx, "via": src.get("via") or ""}


def explore(db, pid, now):
    """Background: read the citing papers not read yet. Progress in JOBS[pid]."""
    if JOBS.get(pid, {}).get("running"):
        return
    JOBS[pid] = {"running": True, "done": 0, "total": 0, "current": ""}

    def run():
        con = db()
        try:
            p = _target(con, pid)
            works = citing_works(con, p)["items"]
            have = {r[0] for r in con.execute("SELECT citing FROM cite_contexts WHERE target=?", (pid,))}
            todo = [w for w in works if w["oa"] not in have]
            JOBS[pid]["total"] = len(todo)
            for w in todo:
                JOBS[pid]["current"] = w["title"][:80]
                r = _read_one(con, p, w)
                con.execute("INSERT OR REPLACE INTO cite_contexts VALUES(?,?,?,?)", (pid, w["oa"], json.dumps(r), time.time()))
                con.commit()
                JOBS[pid]["done"] += 1
        except Exception as e:  # noqa: BLE001
            JOBS[pid]["error"] = str(e)[:300]
        finally:
            con.close()
            JOBS[pid]["running"] = False
    threading.Thread(target=run, daemon=True).start()


def get(con, pid):
    p = _target(con, pid)
    try:
        works = citing_works(con, p)
    except Exception as e:  # noqa: BLE001  (offline)
        works = {"total": 0, "items": [], "error": str(e)[:200]}
    got = {r["citing"]: json.loads(r["data"]) for r in con.execute("SELECT citing, data FROM cite_contexts WHERE target=?", (pid,))}
    lib = library.mark_library(con, {"items": [dict(w, ids=[x for x in ("doi:" + w["doi"].lower() if w["doi"] else "",
                                                                         "arxiv:" + w["arxiv"] if w["arxiv"] else "") if x])
                                                   for w in works["items"]]})["items"]
    items = []
    for w, lw in zip(works["items"], lib):
        r = got.get(w["oa"])
        items.append(dict(w, read=bool(r), status=(r or {}).get("status", ""), how=(r or {}).get("how", ""),
                          contexts=(r or {}).get("contexts", []), library=lw.get("in_library") or lw.get("library") or ""))
    counts = {k: sum(1 for w in items for c in w["contexts"] if c["kind"] == k) for k in KINDS}
    return {"paper": {k: p[k] for k in ("id", "title", "authors", "year", "doi", "url")}, "total": works.get("total", 0),
            "items": items, "counts": counts, "kinds": KINDS, "job": JOBS.get(pid) or {}, "error": works.get("error", "")}
