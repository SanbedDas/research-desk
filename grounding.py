"""Sources for local models that cannot call tools: before each message, the desk searches OpenAlex and the user's
own library and notes, and attaches the best matches in a <desk-sources> block that the model is told to cite.

The search is the same "any of these words, most relevant first" query the journal finder uses, since OpenAlex wants
every word of a plain search to match and a chat message rarely does. Nothing here calls a model."""
import re

import journals
import search

TAG = "desk-sources"
CHAT_STOP = set("""please tell explain know think want need like could would give make help find what which when where
why how does did doing done is are was were be been being am i me my you your it its this that these those there here
about some any much many more most very really just also than then them they their our we us can cannot should
might will shall may must one two three paper papers research recent latest new current good best known""".split())


def keywords(text, limit=12):
    out, seen = [], set()
    for w in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", text or ""):
        lw = w.lower()
        if lw in journals.STOP or lw in CHAT_STOP or lw in seen:
            continue
        seen.add(lw)
        out.append(w)
    return out[:limit]


def _openalex(con, cfg, words, limit):
    q = " OR ".join('"%s"' % w if "-" in w else w for w in words)
    params = {"search": q, "per-page": limit,
              "select": "title,publication_year,authorships,primary_location,doi,abstract_inverted_index,cited_by_count"}
    d = journals._cached(con, "ground:" + q.lower(), 86400, lambda: journals._oa(cfg, "/works", params))
    out = []
    for w in d.get("results", []):
        inv = w.get("abstract_inverted_index") or {}
        pos = sorted((i, word) for word, idx in inv.items() for i in idx)
        abstract = " ".join(word for _, word in pos)
        authors = [a.get("author", {}).get("display_name", "") for a in (w.get("authorships") or [])[:3]]
        out.append({"title": w.get("title") or "", "year": w.get("publication_year"),
                    "authors": ", ".join(a for a in authors if a) + (" et al." if len(w.get("authorships") or []) > 3 else ""),
                    "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "",
                    "doi": (w.get("doi") or "").replace("https://doi.org/", ""), "cited": w.get("cited_by_count"),
                    "abstract": abstract[:700], "from": "OpenAlex"})
    return out


def gather(con, cfg, text, scholarly=6, own=4):
    """Up to `scholarly` OpenAlex works and `own` items from the user's library and notes for this message."""
    words = keywords(text)
    if len(words) < 2 or text.strip().startswith("/"):
        return {"query": " ".join(words), "items": [], "skipped": True}
    items, errors = [], []
    found = search.search(con, " ".join(words[:6]))
    for g in found.get("groups", []):
        if g["group"] in ("Papers", "Notes"):
            for i in g["items"][:own]:
                items.append({"title": i.get("title") or "", "sub": i.get("sub") or "", "abstract": (i.get("snip") or "")[:500],
                              "from": "Your notes" if g["group"] == "Notes" else "Your library"})
    items = items[:own]
    try:
        items += _openalex(con, cfg, words, scholarly)
    except RuntimeError as e:
        errors.append(str(e))
    return {"query": " ".join(words), "items": items, "errors": errors}


def block(found):
    """The text attached to the message: numbered sources the model may cite."""
    if not found["items"]:
        return ""
    lines = ["The desk searched OpenAlex and the user's library for this message (words: %s). Use these when relevant "
             "and cite them as [n] with their DOI. If they do not answer the question, say so. Do not invent sources."
             % found["query"]]
    for n, i in enumerate(found["items"], 1):
        head = "[%d] %s" % (n, i["title"])
        meta = [str(i.get("year") or ""), i.get("authors") or i.get("sub") or "", i.get("venue") or "",
                ("doi:" + i["doi"]) if i.get("doi") else "", i["from"]]
        lines.append(head + " (" + "; ".join(m for m in meta if m) + ")" + ("\n    " + i["abstract"] if i.get("abstract") else ""))
    return "<%s>\n%s\n</%s>" % (TAG, "\n".join(lines), TAG)


def summary(found):
    """What the page shows under the message (no abstracts)."""
    return {"query": found["query"], "errors": found.get("errors", []),
            "items": [{k: i.get(k) for k in ("title", "year", "authors", "venue", "doi", "from", "sub")} for i in found["items"]]}

