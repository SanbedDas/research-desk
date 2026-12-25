"""A paper's main findings in a few points, on request: Feynman (your AI model) reads the paper's open text, or its
abstract, or failing those the PDF in your folder, and lists what the paper finds. Every point comes with a quote, and
each quote is looked up in the paper's text without AI, so a point the paper does not back is set apart."""
import json
import re

import checks
import extract
import library

SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_findings(paper_id TEXT PRIMARY KEY, points TEXT, set_aside TEXT, model TEXT,
  text_kind TEXT, via TEXT, url TEXT, made TEXT);
"""
MAX_TEXT = 45000
MAX_POINTS = 6
PROMPT = """Read the paper below and list its MAIN FINDINGS: what this paper itself shows, finds, proposes or concludes.
Leave out background, earlier work and plain method description (unless the method is the contribution).

Give {lo} to {hi} points, the most important first. Each point is one plain sentence of at most 30 words that a
researcher in a neighbouring field understands at a glance; keep the paper's numbers and conditions where they matter.
For each point copy a QUOTE: 15 to 45 consecutive words, word for word from the text below, that supports it.

Answer with JSON only: {{"points": [{{"point": "...", "quote": "..."}}]}}

PAPER: {title}
TEXT ({kind}{cut}):
{text}"""


def init(con):
    con.executescript(SCHEMA)
    con.commit()


def get(con, pid):
    r = con.execute("SELECT * FROM paper_findings WHERE paper_id=?", (pid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["points"], d["set_aside"] = json.loads(d["points"] or "[]"), json.loads(d["set_aside"] or "[]")
    return d


def points_all(con):
    """{paper id: [point, ...]} for every paper summarised, for the graph's hover card."""
    return {r[0]: [p.get("point", "") for p in json.loads(r[1] or "[]")][:MAX_POINTS]
            for r in con.execute("SELECT paper_id, points FROM paper_findings")}


def record(con, pid):
    """{doi, arxiv, title, abstract} of a library paper, for fetching its open text."""
    r = con.execute("SELECT * FROM papers WHERE id=?", (pid,)).fetchone()
    if not r:
        raise ValueError("That paper is not on your desk.")
    r = dict(r)
    doi = checks.norm_doi(library.doi_of(pid, r.get("doi") or "") or "")
    aid = checks.arxiv_id(r.get("url") or "") or checks.arxiv_id(pid) or (doi.split("arxiv.", 1)[1] if doi.startswith("10.48550/arxiv.") else "")
    return {"doi": doi, "arxiv": aid, "title": r.get("title") or "", "abstract": r.get("abstract") or ""}


def _clean(text):
    text = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", " ", text)  # PDFs carry NULs, which a command line cannot
    cut = re.search(r"\n\s*(References|REFERENCES|Bibliography)\s*\n", text)
    return text[:cut.start()] if cut and cut.start() > len(text) * 0.4 else text


def run(con, pid, ask_open, ask_private, local_text, now, progress):
    """The background job. ask_open / ask_private: prompt -> (JSON, model) for open text / for your own PDF's text.
    local_text(): the text of the PDF in your folder, or ''."""
    rec = record(con, pid)
    src, ask = {"kind": "none", "text": ""}, ask_open
    if rec["doi"] or rec["arxiv"]:
        progress("Fetching the paper's open text")
        try:
            src = checks.source_text(con, rec)
        except RuntimeError:
            src = {"kind": "none", "text": ""}
    if src["kind"] == "none" and len(rec["abstract"]) > 200:
        src = {"kind": "abstract", "text": rec["abstract"], "via": "the abstract on your desk", "url": ""}
    if src["kind"] != "full text":
        progress("Reading the PDF in your folder")
        t = local_text()
        if len(t) > 2000:
            if ask_private is None:
                if src["kind"] == "none":
                    raise ValueError("Its only text is the PDF in your folder, which is private: no model on this computer "
                                     "can read it, and online models may not (Settings → Private files).")
            else:
                src, ask = {"kind": "full text", "text": t, "via": "your PDF", "url": ""}, ask_private
    if src["kind"] == "none":
        raise ValueError("There is no text to read: no open full text, no abstract and no PDF of “%s”." % rec["title"][:80])
    body = _clean(src["text"])
    shown = body[:MAX_TEXT]
    lo, hi = (2, 4) if src["kind"] == "abstract" else (3, MAX_POINTS)
    prompt = PROMPT.format(lo=lo, hi=hi, title=rec["title"], kind=src["kind"], text=shown.replace("\f", "\n"),
                           cut=", the first %d of %d characters" % (MAX_TEXT, len(body)) if len(body) > MAX_TEXT else "")
    progress("Feynman is reading it (this can take a minute)")
    try:
        out, model = ask(prompt)
    except ValueError:
        raise RuntimeError("Feynman's answer was not in the form asked for. Try again.")
    if isinstance(out, dict):
        out = out.get("points") or next((v for v in out.values() if isinstance(v, list)), [])
    if not isinstance(out, list):
        raise RuntimeError("Feynman's answer could not be read. Try again.")
    progress("Looking for every quote in the paper")
    points, aside = [], []
    for p in out[:MAX_POINTS + 2]:
        if not isinstance(p, dict) or not str(p.get("point") or "").strip():
            continue
        quote = str(p.get("quote") or "").strip()[:1200]
        v = extract.verify_at(quote, shown)
        row = {"point": str(p["point"]).strip()[:400], "quote": quote, "verdict": v["verdict"],
               "passage": (v["passage"] or "").replace("\x01", "").replace("\x02", "")[:1200], "page": v["page"]}
        (aside if v["verdict"] == "not found" else points).append(row)
    points = points[:MAX_POINTS]
    con.execute("INSERT OR REPLACE INTO paper_findings VALUES(?,?,?,?,?,?,?,?)",
                (pid, json.dumps(points), json.dumps(aside), model, src["kind"], src.get("via") or "", src.get("url") or "", now))
    con.commit()
    return get(con, pid)
