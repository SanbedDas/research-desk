"""Search everything on the desk at once: papers, research projects, talks, notes, equations, chats, LaTeX projects,
chat projects and skills. Used by the ⌘K / Ctrl+K palette on every page."""
import re
import urllib.parse

PER_GROUP = 8


def _q(s):
    return urllib.parse.quote(str(s or ""), safe="")


def _snip(text, words, width=110):
    """A short piece of `text` around the first matching word."""
    t = " ".join(str(text or "").split())
    if not t:
        return ""
    low = t.lower()
    at = min([i for i in (low.find(w) for w in words) if i >= 0] or [0])
    start = max(0, at - width // 3)
    out = t[start:start + width]
    return ("…" if start else "") + out + ("…" if start + width < len(t) else "")


def _score(fields, words):
    """Title hits count most; every word must appear somewhere."""
    hay = [str(f or "").lower() for f in fields]
    if not all(any(w in h for h in hay) for w in words):
        return 0
    title = hay[0]
    s = sum(3 if w in title else 1 for w in words)
    return s + (3 if title.startswith(words[0]) else 0) + (2 if " ".join(words) in title else 0)


def _rows(con, sql):
    try:
        return [dict(r) for r in con.execute(sql)]
    except Exception:  # a table from a module that is not set up yet
        return []


def search(con, query, sessions=(), in_library_sql="in_library=1"):
    words = [w for w in re.split(r"\s+", (query or "").strip().lower()) if w][:8]
    if not words:
        return {"query": query, "groups": []}
    groups = []

    def add(name, items):
        items = sorted((i for i in items if i["_s"] > 0), key=lambda i: -i["_s"])[:PER_GROUP]
        if items:
            groups.append({"group": name, "items": items, "_best": items[0]["_s"]})

    papers = _rows(con, "SELECT id,title,authors,year,venue,doi,tags,notes,url,abstract,(%s) AS lib FROM papers" % in_library_sql)
    def paper_score(p):
        s = _score([p["title"], p["authors"], p["doi"], p["tags"], p["notes"], p["venue"], p["abstract"]], words)
        return s + 1 if s and p["lib"] else s

    add("Papers", [{"_s": paper_score(p),
                    "title": p["title"], "sub": ", ".join(x for x in ((p["authors"] or "").split(",")[0].strip(), p["year"] or "",
                                                                     ("doi:" + p["doi"]) if p["doi"] else "") if x),
                    "snip": _snip(p["notes"] or p["abstract"], words) if not any(w in (p["title"] or "").lower() for w in words) else "",
                    "where": "Library" if p["lib"] else "Desk",
                    "url": ("/library?paper=" + _q(p["id"])) if p["lib"] else (p["url"] or "/"), "external": not p["lib"]}
                   for p in papers])
    add("Research", [{"_s": _score([p["title"], p["question"], p["hypothesis"], p["summary"]], words) + 1, "title": p["title"],
                      "sub": "Research project", "snip": _snip(p["question"], words), "where": "Research", "url": "/research?p=" + _q(p["id"])}
                     for p in _rows(con, "SELECT * FROM rp_projects")]
        + [{"_s": _score([i["title"], i["body"], i["ptitle"]], words), "title": i["title"], "sub": i["kind"].capitalize() + " · " + i["ptitle"],
            "snip": _snip(i["body"], words), "where": "Research", "url": "/research?p=" + _q(i["project"])}
           for i in _rows(con, "SELECT i.*, p.title AS ptitle FROM rp_items i JOIN rp_projects p ON p.id=i.project WHERE i.kind NOT IN "
                               "('paper','note','talk','chat','writing','link')")])
    add("Talks", [{"_s": _score([t["title"], t["speaker"], t["source_name"], t["tags"], t["notes"], t["topics"], t["summary"]], words)
                   + (1 if t["saved"] else 0), "title": t["title"],
                   "sub": " · ".join(x for x in (t["speaker"], t["source_name"]) if x),
                   "snip": _snip(t["notes"] or t["summary"], words) if not any(w in (t["title"] or "").lower() for w in words) else "",
                   "where": "Talks · Saved" if t["saved"] else "Talks", "url": "/talks?talk=" + _q(t["id"])}
                  for t in _rows(con, "SELECT id,title,speaker,source_name,tags,notes,topics,summary,saved FROM talks WHERE hidden=0 OR saved=1")])
    add("Notes", [{"_s": _score([n["title"], n["body"], n["tags"], n.get("fname")], words), "title": n["title"] or "Untitled idea",
                   "sub": ("▸ " + n["fname"]) if n.get("fname") else "Notes", "snip": _snip(n["body"], words), "where": "Notes",
                   "url": "/notes?note=" + _q(n["id"])}
                  for n in _rows(con, "SELECT n.*, f.name AS fname FROM notes n LEFT JOIN note_folders f ON f.id=n.folder")])
    add("Equations", [{"_s": _score([e["title"], e["latex"], e["tags"], e["notes"], e["source"]], words),
                       "title": e["title"] or e["latex"][:80], "sub": e["source"] or "Equations", "latex": e["latex"][:300],
                       "where": "Equations", "url": "/equations#" + _q(e["id"])}
                      for e in _rows(con, "SELECT * FROM equations")])
    add("Chats", [{"_s": _score([s.get("name") or s.get("title"), s.get("title")], words),
                   "title": s.get("name") or s.get("title") or "Chat", "sub": s.get("brand") or "", "where": "Chat",
                   "url": "/feynman?session=" + _q(s.get("path"))} for s in sessions])
    add("LaTeX projects", [{"_s": _score([t["name"], t["main"]], words), "title": t["name"], "sub": t["main"], "where": "Write",
                            "url": "/write#p=" + t["id"]} for t in _rows(con, "SELECT * FROM tex_projects")])
    add("Saved journals", [{"_s": _score([j["name"], j["publisher"], j["issn"], j["note"]], words), "title": j["name"],
                            "sub": ", ".join(x for x in (j["publisher"], j["issn"] and "ISSN " + j["issn"]) if x), "where": "Journals",
                            "url": "/journals?id=" + _q(j["id"])} for j in _rows(con, "SELECT * FROM journals_saved")])
    add("Chat projects and skills", [{"_s": _score([p["name"], p["description"], p["instructions"]], words), "title": p["name"],
                                      "sub": "Project", "where": "Chat", "url": "/feynman?project=" + _q(p["id"])}
                                     for p in _rows(con, "SELECT * FROM projects")]
        + [{"_s": _score([k["name"], k["description"]], words), "title": "/" + k["name"], "sub": k["description"] or "Skill",
            "where": "Chat", "url": "/feynman?view=skills"} for k in _rows(con, "SELECT * FROM skills")])
    groups.sort(key=lambda g: -g.pop("_best"))  # the group with the best match first
    for g in groups:
        for i in g["items"]:
            i.pop("_s")
    return {"query": query, "groups": groups}
