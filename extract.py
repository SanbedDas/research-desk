"""Suggestions for a research project from a paper: a model reads the paper's open text and proposes claims, results,
methods, assumptions, concepts, equations and open questions, each with a sentence quoted from the paper. Research Desk
then looks for that quote in the paper's own text, without AI. What the page shows is the passage found in the paper,
never the model's quote; a suggestion whose quote is not in the paper is set apart as not found. Nothing joins the
project until the user accepts it, and an accepted item keeps its passage and is linked to the paper it came from."""
import re
import unicodedata
import urllib.parse
import uuid

import checks
import research

KINDS = ("claim", "result", "method", "assumption", "concept", "equation", "question")
MAX_TEXT = 45000  # characters of the paper the model reads (its references cut off first)
MAX_ITEMS = 12

PROMPT = """You help a researcher build the memory of a research project. Read the paper below and pick out what matters
for the project: up to {n} items.

THE PROJECT
Title: {title}
Question: {question}
Hypothesis: {hypothesis}
Already in the project: {have}

THE PAPER: {ptitle}
({kind}{cut})
<<<
{text}
>>>

For each item give:
- "kind": one of claim (something the paper asserts), result (a finding, measurement or number), method (how something
  was done or computed), assumption (something taken for granted), concept (a defined idea or quantity), equation
  (give it in LaTeX in "details"), question (an open problem the paper names).
- "title": one self-contained sentence of at most 25 words, with the numbers and conditions that matter.
- "details": optional, 1 to 3 sentences of context; LaTeX between $...$.
- "quote": 1 to 3 consecutive sentences copied EXACTLY, character for character, from the paper text above, that
  state the item. Do not paraphrase, shorten, fix, or join sentences that are not next to each other. If you cannot
  quote the paper for an item, leave the item out.
- "relevance": a few words on why it matters for the project's question.

Prefer results and methods with numbers and conditions over general statements. Skip anything already in the project.
Return a JSON array of objects with exactly these keys: kind, title, details, quote, relevance."""


def _norm(s):
    """Letters and digits only, lower case, ligatures undone: what a faithful quote keeps (a word hyphenated over a PDF
    line break joins up, since hyphens and line breaks are dropped)."""
    return _mapped(s)[0]


# Symbols that change what a number says. They are kept where they belong to a number, so "3.92" cannot match "39.2",
# nor "p<0.05" match "p>0.05", nor "-0.5" match "0.5"; elsewhere punctuation is ignored as before.
_SIGN = {"\u2212": "-", "\u2013": "-", "\u2014": "-", "\u2010": "-", "\u2011": "-", "\u2012": "-", "-": "-", "+": "+",
         "<": "<", ">": ">", "=": "=", "\u2264": "<=", "\u2265": ">=", "\u00b1": "+-", "\u2248": "~", "~": "~"}


def _near_digit(s, i, step):
    """Is the nearest non-space character from s[i], going one way, a digit?"""
    j = i + step
    while 0 <= j < len(s) and s[j].isspace():  # any whitespace: a PDF line break and a reflowed quote's space read alike
        j += step
    return 0 <= j < len(s) and s[j].isdigit()


def _mapped(s):
    """_norm(s), and for each of its characters the position in s it came from."""
    s = s or ""
    out, at = [], []
    for i, ch in enumerate(s):
        if ch == "," and i > 0 and s[i - 1].isdigit() and re.match(r"\d{3}(?!\d)", s[i + 1:i + 5]):  # 1,000 reads as 1000
            continue
        if ch in ".," and _near_digit(s, i, -1) and _near_digit(s, i, 1):  # 3.92, and the decimal comma 3,92
            out.append(".")
            at.append(i)
            continue
        if ch in _SIGN and _near_digit(s, i, 1):  # -0.5, +2, p<0.05, ≤3, 10–14, ±0.1
            for c in _SIGN[ch]:
                out.append(c)
                at.append(i)
            continue
        if ch == "%" and _near_digit(s, i, -1):
            out.append("%")
            at.append(i)
            continue
        for c in unicodedata.normalize("NFKC", ch).lower():
            if c.isascii() and c.isalnum():
                out.append(c)
                at.append(i)
    return "".join(out), at


_NUM = re.compile(r"(?:[<>=~]|<=|>=|\+-)?[-+]?\d+(?:\.\d+)*%?")


def _numbers(s):
    """The numbers in a text as they read, with their sign, comparison and percent: {"<0.05", "-0.5", "3.92", "12%"}."""
    return set(_NUM.findall(_mapped(s)[0]))


NEG = re.compile(r"\b(not|no|never|neither|nor|none|cannot|without|unlike|fails?|failed|absent|lack|lacks|lacking)\b|n't\b", re.I)


def _negations(s):
    return {m.group(0).lower().replace("n't", "not") for m in NEG.finditer(s or "")}


def _span(text, start, end):
    """The paper's own words from start to end, widened to the sentence they sit in (within reason). The quoted words
    themselves sit between \x01 and \x02, for the page to highlight."""
    a = text.rfind(". ", max(0, start - 250), start)
    a = max(a + 2 if a >= 0 else start, text.rfind("\f", 0, start) + 1)  # never back onto the previous page
    b = text.find(". ", end - 1, end + 300)
    b = b + 1 if b >= 0 else end
    nxt = text.find("\f", end)
    b = min(b, nxt) if nxt >= 0 else b
    sq = lambda t: " ".join(t.split())
    pre, post = sq(text[a:start]), sq(text[end:b])
    return (("…" if a > 0 else "") + pre + (" " if pre and text[start - 1].isspace() else "") + "\x01" + sq(text[start:end]) + "\x02"
            + (" " if post and text[end:end + 1].isspace() else "") + post + ("…" if b < len(text) else ""))


def page_at(text, pos):
    """The PDF page a position in the text is on (pages are separated by \f), or None for a text without pages."""
    return text.count("\f", 0, max(0, pos)) + 1 if pos is not None and pos >= 0 and "\f" in text else None


def verify(quote, text):
    """Is the model's quote in the paper? -> (verdict, passage from the paper, coverage, note)."""
    v = verify_at(quote, text)
    return v["verdict"], v["passage"], v["coverage"], v["note"]


def verify_at(quote, text):
    """verify(), with the page the passage is on: {verdict, passage, coverage, note, page}."""
    nq = _norm(quote)
    nt, at = _mapped(text)
    if len(nq) >= 25:
        k = nt.find(nq)
        if k >= 0:
            return {"verdict": "verbatim", "passage": _span(text, at[k], at[k + len(nq) - 1] + 1)[:2000], "coverage": 1.0,
                    "note": "The quoted words are in the paper.", "page": page_at(text, at[k]),
                    "start": at[k], "end": at[k + len(nq) - 1] + 1}
    found = checks.best_passages(quote, text, k=1)
    passage, cov = (found[0]["text"], found[0]["coverage"]) if found else ("", 0.0)
    head = _norm(passage)[:60]
    hit = nt.find(head) if head else -1
    page = page_at(text, at[hit]) if hit >= 0 else None
    span = (at[hit], at[hit] + len(passage)) if hit >= 0 else (None, None)  # roughly where the passage is, for an anchor
    if len(nq) < 25:
        return {"verdict": "not found", "passage": passage, "coverage": 0.0, "note": "The model gave no usable quote.", "page": page,
                "start": None, "end": None}
    if cov >= 0.6:
        # sharing the words is not enough when the numbers differ: every number in the quote, with its sign and comparison,
        # must be in the passage or the sentences next to it
        a = at[hit] if hit >= 0 else 0
        around = text[max(0, a - 400):a + len(passage) + 400] if hit >= 0 else passage
        wrong = sorted(_numbers(quote) - _numbers(around), key=len, reverse=True)
        if wrong:
            return {"verdict": "not found", "passage": passage, "coverage": cov, "page": page, "numbers": wrong, "start": None, "end": None,
                    "note": "A passage shares the quote's words, but not its numbers (%s): the quote may misstate the paper. "
                            "Do not rely on it; read the passage." % ", ".join(wrong[:6])}
        # nor when the quote denies what the passage states: a "not", "never" or "without" of the quote must be in the
        # passage itself (15 arXiv papers: 335 of 375 quotes with an inserted "not" rejected, 245 without this; 3 of 835 paraphrases lost)
        flipped = sorted(_negations(quote) - _negations(passage))
        if flipped:
            return {"verdict": "not found", "passage": passage, "coverage": cov, "page": page, "negations": flipped, "start": None,
                    "end": None, "note": "A passage shares the quote's words, but not its “%s”: the quote may say the opposite of the "
                    "paper. Do not rely on it; read the passage." % "”, “".join(flipped)}
        return {"verdict": "close", "passage": passage, "coverage": cov, "page": page, "start": span[0], "end": span[1],
                "note": "The model's quote is not word for word in the paper, but this passage has most of its terms (%d%%). "
                        "Read it to judge." % round(cov * 100)}
    return {"verdict": "not found", "passage": passage, "coverage": cov, "page": page, "start": None, "end": None,
            "note": "The model's quote is not in the paper, and no passage comes close. It may have invented it: do not rely on it."}


def record_for(con, item):
    """What identifies a project's paper item: {doi, arxiv, title, abstract}."""
    rec = {"doi": "", "arxiv": "", "title": item["title"], "abstract": ""}
    m = re.match(r"/library\?paper=(.+)", item.get("ref_url") or "")
    if m:
        r = con.execute("SELECT * FROM papers WHERE id=?", (urllib.parse.unquote(m.group(1)),)).fetchone()
        if r:
            r = dict(r)
            rec.update(doi=checks.norm_doi(r.get("doi") or "") or checks.norm_doi(r["id"]), title=r.get("title") or item["title"],
                       abstract=r.get("abstract") or "", arxiv=checks.arxiv_id(r.get("url") or "") or checks.arxiv_id(r["id"]))
    for s in (item.get("ref_url"), item.get("ref_where"), item.get("body")):
        rec["doi"] = rec["doi"] or checks.norm_doi(s or "")
        rec["arxiv"] = rec["arxiv"] or checks.arxiv_id(s or "") or (re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", s or "") or [None, ""])[1]
    if rec["doi"].startswith("10.48550/arxiv."):
        rec["arxiv"] = rec["arxiv"] or rec["doi"].split("arxiv.", 1)[1]
    if not rec["doi"] and not rec["arxiv"]:
        raise ValueError("“%s” has no DOI or arXiv id, so its text cannot be fetched." % item["title"][:80])
    return rec


def paper_item(con, pid, ref, now):
    """A paper given by DOI, arXiv id or link becomes (or already is) a paper item in the project."""
    doi, aid = checks.norm_doi(ref), checks.arxiv_id(ref) or (re.search(r"\b(\d{4}\.\d{4,5})\b", ref or "") or [None, ""])[1]
    if doi.startswith("10.48550/arxiv."):
        aid, doi = doi.split("arxiv.", 1)[1], ""
    if not doi and not aid:
        raise ValueError("Give a DOI, an arXiv id or a link to the paper.")
    try:
        meta = checks._crossref(con, doi) if doi else checks._arxiv(con, aid)
    except RuntimeError as e:
        raise ValueError("Could not find that paper: %s" % e)
    first = (meta.get("authors") or [""])[0].split(" ")[-1]
    where = ", ".join(x for x in (first, str(meta.get("year") or ""), "doi:" + doi if doi else "arXiv:" + aid) if x)
    return research.save_item(con, {"project": pid, "kind": "paper", "title": (meta.get("title") or ref)[:500],
                                    "ref_url": "https://doi.org/" + doi if doi else "https://arxiv.org/abs/" + aid,
                                    "ref_where": where[:100]}, now)


def run(con, ask, pid, iid, now, progress):
    """The background job: fetch the paper's text, ask the model, check every quote, keep the suggestions."""
    p, item = research._project(con, pid), research._item(con, iid)
    rec = record_for(con, item)
    progress("Fetching the paper's open text")
    src = checks.source_text(con, rec)
    if src["kind"] == "none":
        raise ValueError("Neither the full text nor the abstract of “%s” is openly available, so there is nothing to "
                         "read. Add its claims by hand." % item["title"][:80])
    # PDFs carry NULs, which a command line cannot; \f (page breaks) stays, so each quote keeps its page
    text = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", " ", src["text"])
    cut = re.search(r"\n\s*(References|REFERENCES|Bibliography)\s*\n", text)
    body = text[:cut.start()] if cut and cut.start() > len(text) * 0.4 else text
    shown = body[:MAX_TEXT]
    have = [r[0] for r in con.execute("SELECT title FROM rp_items WHERE project=? AND kind IN (%s) LIMIT 40"
                                      % ",".join("?" * len(KINDS)), (pid,) + KINDS)]
    prompt = PROMPT.format(n=MAX_ITEMS, title=p["title"], question=p["question"] or "(not given)",
                           hypothesis=p["hypothesis"] or "(not given)", have="; ".join(have) or "nothing yet",
                           ptitle=item["title"], kind=src["kind"], text=shown.replace("\f", "\n"),
                           cut=", the first %d of %d characters" % (MAX_TEXT, len(body)) if len(body) > MAX_TEXT else "")
    progress("Asking the model to read it (this can take a minute or two)")
    try:
        out, model = ask(prompt)
    except ValueError:  # not JSON, even when asked again
        raise RuntimeError("The model's answer was not in the form asked for. Try again; a different model can be set as "
                           "\"ai_model\" in the desk's config.json.")
    if isinstance(out, dict):
        out = out.get("items") or next((v for v in out.values() if isinstance(v, list)), [])
    if not isinstance(out, list):
        raise RuntimeError("The model's answer could not be read. Try again.")
    progress("Looking for every quote in the paper")
    con.execute("DELETE FROM rp_suggestions WHERE project=? AND source=? AND status='pending'", (pid, iid))
    counts = {"verbatim": 0, "close": 0, "not found": 0}
    for s in out[:MAX_ITEMS + 4]:
        if not isinstance(s, dict) or not str(s.get("title") or "").strip():
            continue
        kind = s.get("kind") if s.get("kind") in KINDS else "claim"
        v = verify_at(str(s.get("quote") or ""), shown)  # only the text the model was given: not the reference list
        verdict, passage, note = v["verdict"], v["passage"], v["note"]
        counts[verdict] += 1
        con.execute("INSERT INTO rp_suggestions(id,project,source,source_title,kind,title,details,relevance,quote,passage,verdict,"
                    "note,model,text_kind,url,created,page) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    ("sg-" + uuid.uuid4().hex[:12], pid, iid, item["title"], kind, str(s["title"]).strip()[:500],
                     str(s.get("details") or "").strip()[:4000], str(s.get("relevance") or "").strip()[:500],
                     str(s.get("quote") or "").strip()[:2000], passage, verdict, note, model, src["kind"], src.get("url") or "", now, v["page"]))
    research._event(con, pid, now, "Suggestions from “%s” by %s: %d quoted word for word, %d close, %d not found in the paper."
                    % (item["title"], model, counts["verbatim"], counts["close"], counts["not found"]), iid, kind="auto")
    con.commit()
    return dict(counts, project=pid, source=iid, text_kind=src["kind"], via=src.get("via"), model=model)


def accept(con, sid, body, now):
    """The suggestion becomes an item that keeps the passage from the paper, linked to the paper: paper states item."""
    s = con.execute("SELECT * FROM rp_suggestions WHERE id=? AND status='pending'", (sid,)).fetchone()
    if not s:
        raise ValueError("That suggestion was already decided.")
    s = dict(s)
    kind = body.get("kind") if body.get("kind") in KINDS else s["kind"]
    title = str(body.get("title") or s["title"]).strip()[:500]
    passage = s["passage"].replace("\n", " ").replace("\x01", "**").replace("\x02", "**")
    text = "\n\n".join(x for x in (s["details"], "> " + passage if passage else "",
                                       "From “%s”%s. Suggested by %s; %s." % (
                                           s["source_title"], " (" + s["text_kind"] + ")" if s["text_kind"] else "", s["model"] or "a model",
                                           {"verbatim": "the quote was found word for word in the paper",
                                            "close": "a close passage was found in the paper",
                                            "not found": "its quote was NOT found in the paper"}[s["verdict"]])) if x)
    iid = research.save_item(con, {"project": s["project"], "kind": kind, "title": title, "body": text}, now)
    try:
        research.save_link(con, {"src": s["source"], "dst": iid, "rel": "states"}, now)
    except ValueError:  # the paper item was removed since
        pass
    con.execute("UPDATE rp_suggestions SET status='accepted', item=?, decided=? WHERE id=?", (iid, now, sid))
    return iid


def reject(con, sid, now):
    con.execute("UPDATE rp_suggestions SET status='rejected', decided=? WHERE id=? AND status='pending'", (now, sid))


def reject_all(con, pid, source, now):
    con.execute("UPDATE rp_suggestions SET status='rejected', decided=? WHERE project=? AND status='pending'%s"
                % (" AND source=?" if source else ""), (now, pid) + ((source,) if source else ()))
