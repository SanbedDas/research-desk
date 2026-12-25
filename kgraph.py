"""Personal Research Knowledge Graph: everything on the desk and how it connects, in one graph.

Nodes: library papers, research projects and their items (questions, hypotheses, claims, results, methods,
concepts…), notes, saved equations, saved talks, manuscripts in Write, topics (tags and talk
topics) and the people you follow. Links come only from what the desk records, never from AI:
- citations between papers (OpenAlex), [[links]] in paper notes, tags, followed peers (as the Library graph);
- the same or a close equation in two papers (Equations across papers);
- a project's items, the typed links between them (supports, contradicts, tests…) and the papers they are about;
- highlights sent to notes or projects, and notes that link to a paper;
- equations saved from a paper, papers cited in a manuscript's .bib, talks on a topic.
The page adds what the graph shows: the most connected things, papers not yet tied to your work, open questions with
nothing linked, and papers that bridge projects.
"""
import os
import re
import urllib.parse

import eqlinks
import library
import writer

KINDS = {"paper": "Paper", "project": "Project", "item": "Project item", "note": "Note", "equation": "Equation",
         "talk": "Talk", "manuscript": "Manuscript", "topic": "Topic", "person": "Person"}
_EQ_CACHE = {"key": None, "pairs": []}


def _q(con, sql, args=()):
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except Exception:  # noqa: BLE001  (a part of the desk not set up yet)
        return []


def _paper_from_url(u):
    m = re.search(r"/(?:library|reader)\?paper=([^&\s)]+)", u or "")
    return urllib.parse.unquote(m.group(1)) if m else ""


def _equation_pairs(con, papers):
    """Pairs of library papers with the same or a close equation (cached until the equations change)."""
    key = tuple(con.execute("SELECT COUNT(*), MAX(fetched) FROM eq_papers").fetchone()) if _q(con, "SELECT 1 FROM eq_papers LIMIT 1") else None
    if not key:
        return []
    if _EQ_CACHE["key"] == key:
        return _EQ_CACHE["pairs"]
    ix, seen = eqlinks.index(con), {}
    for eid, (pid, rows, _f, _u) in ix.eqs.items():
        if pid not in papers:
            continue
        for oid, s in ix.related(rows, skip_paper=pid)[:5]:
            if s < 0.4:
                continue
            other = ix.eqs[oid][0]
            if other in papers and other != pid:
                k = tuple(sorted((pid, other)))
                seen[k] = max(seen.get(k, 0), s)
    _EQ_CACHE.update(key=key, pairs=[(a, b, round(s, 2)) for (a, b), s in seen.items()])
    return _EQ_CACHE["pairs"]


def build(con, data_dir, same_person):
    lib = library.graph(con, same_person)
    nodes, edges, index = [], [], {}

    def node(nid, kind, label, sub="", url=""):
        if nid not in index:
            index[nid] = len(nodes)
            nodes.append({"id": nid, "kind": kind, "label": (label or "")[:300], "sub": (sub or "")[:200], "url": url})
        return nid

    def edge(s, t, rel):
        if s in index and t in index and s != t:
            edges.append({"s": s, "t": t, "rel": rel})

    papers = {}
    for p in lib["nodes"]:
        if p.get("hub") == "tag":
            node(p["id"], "topic", p["title"].lstrip("#"), "tag", "/library")
        elif p.get("hub") == "peer":
            node(p["id"], "person", p["title"], "followed", "/desk?tab=peers")
        elif not p.get("hub"):
            papers[p["id"]] = p
            first = re.split(r",| and ", p.get("authors") or "")[0].strip()
            node(p["id"], "paper", p["title"], "%s%s" % (first + (" et al." if "," in (p.get("authors") or "") else ""),
                                                        (", " + str(p["year"])) if p.get("year") else ""),
                 "/library?paper=" + urllib.parse.quote(p["id"], safe=""))
    for e in lib["edges"]:
        if e["type"] in ("cite", "note", "tag", "peer"):
            edge(e["s"], e["t"], {"cite": "cites", "note": "links to", "tag": "tagged", "peer": "by"}[e["type"]])
    for a, b, s in _equation_pairs(con, papers):
        edge(a, b, "shares an equation")

    # research projects, their items and links
    for pr in _q(con, "SELECT id,title,status,question FROM rp_projects"):
        node("project:" + pr["id"], "project", pr["title"], pr["status"], "/research?p=" + urllib.parse.quote(pr["id"]))
    items = _q(con, "SELECT id,project,kind,title,status,ref_url FROM rp_items")
    import research  # the kinds' names
    for it in items:
        pid = "project:" + it["project"]
        if it["kind"] == "paper":
            target = _paper_from_url(it["ref_url"])
            if target in index:
                edge(pid, target, "includes")
            continue
        nid = node("item:" + it["id"], "item", it["title"], research.KINDS.get(it["kind"], it["kind"]) + (" · " + it["status"] if it["status"] else ""),
                   "/research?p=" + urllib.parse.quote(it["project"]))
        nodes[index[nid]]["item_kind"] = it["kind"]
        nodes[index[nid]]["status"] = it["status"] or ""
        edge(pid, nid, "has")
        target = _paper_from_url(it["ref_url"])
        if target in index:
            edge(nid, target, "from")
    paper_items = {it["id"]: _paper_from_url(it["ref_url"]) for it in items if it["kind"] == "paper"}
    for l in _q(con, "SELECT src,dst,rel FROM rp_links"):
        s = paper_items.get(l["src"]) or "item:" + l["src"]
        t = paper_items.get(l["dst"]) or "item:" + l["dst"]
        edge(s, t, research.RELS.get(l["rel"], l["rel"]))

    # notes: links to papers, and highlights sent to them
    titles = [{"id": p["id"], "title": p["title"]} for p in papers.values()]
    for n in _q(con, "SELECT id,title,body FROM notes"):
        nid = node("note:" + n["id"], "note", n["title"] or "Untitled note", "note", "/notes?note=" + urllib.parse.quote(n["id"]))
        for u in set(re.findall(r"/(?:library|reader)\?paper=[^&\s)]+", n["body"] or "")):
            edge(nid, _paper_from_url(u), "quotes")
        for target in re.findall(r"\[\[([^\]]+)\]\]", n["body"] or ""):
            q = library.match_link(target, titles)
            if q:
                edge(nid, q, "links to")
    for h in _q(con, "SELECT l.kind, l.target, n.paper_id FROM hl_links l JOIN pdf_notes n ON n.id=l.hl_id"):
        edge(("note:" if h["kind"] == "note" else "item:") + h["target"], h["paper_id"], "highlight from")

    # equations saved from a paper
    by_url = {(p.get("url") or "").rstrip("/"): pid for pid, p in papers.items() if p.get("url")}
    for e in _q(con, "SELECT id,title,latex,source,source_url FROM equations"):
        nid = node("eq:" + e["id"], "equation", e["title"] or (e["latex"] or "")[:80], "equation", "/equations#" + e["id"])
        nodes[index[nid]]["latex"] = (e["latex"] or "")[:400]
        target = by_url.get((e["source_url"] or "").rstrip("/")) or _paper_from_url(e["source_url"])
        if target in index:
            edge(nid, target, "from")

    # talks you saved, on their topics
    for t in _q(con, "SELECT id,title,source_name,topics FROM talks WHERE saved=1"):
        nid = node("talk:" + t["id"], "talk", t["title"], t["source_name"] or "talk", "/talks?talk=" + urllib.parse.quote(t["id"]))
        for top in [x.strip() for x in (t["topics"] or "").split(",") if x.strip()][:4]:
            tid = node("tag:" + top.lower(), "topic", top, "topic", "/talks")
            edge(nid, tid, "on")

    # manuscripts: the papers their .bib cites
    by_doi = {(p.get("doi") or "").lower(): pid for pid, p in papers.items() if p.get("doi")}
    by_arxiv = {library.norm_id(pid)[6:]: pid for pid in papers if pid.startswith("arxiv:")}
    for m in _q(con, "SELECT id,name FROM tex_projects"):
        nid = node("ms:" + m["id"], "manuscript", m["name"], "manuscript", "/write#p=" + m["id"])
        bib = ""
        try:
            d = writer.pdir(data_dir, m["id"])
            for f in os.listdir(d):
                if f.endswith(".bib"):
                    with open(os.path.join(d, f), encoding="utf-8", errors="replace") as fh:
                        bib += fh.read(400000)
        except (OSError, ValueError):
            pass
        for doi in set(x.lower().rstrip("}.,") for x in re.findall(r"10\.\d{4,9}/[^\s\"'}]+", bib)):
            if doi in by_doi:
                edge(nid, by_doi[doi], "cites")
            elif doi.startswith("10.48550/arxiv.") and doi[15:] in by_arxiv:
                edge(nid, by_arxiv[doi[15:]], "cites")
        for aid in set(re.findall(r"eprint\s*=\s*[{\"]([\d.]+)", bib)):
            if aid in by_arxiv:
                edge(nid, by_arxiv[aid], "cites")

    # drop topic and person nodes with nothing attached
    deg = {}
    for e in edges:
        deg[e["s"]] = deg.get(e["s"], 0) + 1
        deg[e["t"]] = deg.get(e["t"], 0) + 1
    nodes = [n for n in nodes if n["kind"] not in ("topic", "person") or deg.get(n["id"])]
    for n in nodes:
        n["deg"] = deg.get(n["id"], 0)
    return {"nodes": nodes, "edges": edges, "kinds": KINDS, "insights": insights(nodes, edges)}


def insights(nodes, edges):
    by = {n["id"]: n for n in nodes}
    nb = {}
    for e in edges:
        nb.setdefault(e["s"], []).append((e["t"], e["rel"]))
        nb.setdefault(e["t"], []).append((e["s"], e["rel"]))
    hubs = sorted((n for n in nodes if n["kind"] not in ("topic", "person")), key=lambda n: -n["deg"])[:8]
    # papers tied to nothing but tags, peers and other papers: not yet part of your work
    work = {"project", "item", "note", "equation", "manuscript"}
    loose = [n for n in nodes if n["kind"] == "paper" and not any(by.get(o, {}).get("kind") in work for o, _ in nb.get(n["id"], []))]
    open_q = [n for n in nodes if n["kind"] == "item" and n.get("item_kind") in ("question", "hypothesis")
              and n.get("status", "") in ("", "open", "unsure") and len(nb.get(n["id"], [])) <= 1]

    def projects_of(pid):
        out = set()
        for o, _ in nb.get(pid, []):
            k = by.get(o, {}).get("kind")
            if k == "project":
                out.add(o)
            elif k == "item":
                out |= {x for x, _ in nb.get(o, []) if by.get(x, {}).get("kind") == "project"}
        return out
    bridges = [dict(n, projects=sorted(projects_of(n["id"]))) for n in nodes if n["kind"] == "paper" and len(projects_of(n["id"])) >= 2]
    slim = lambda n: {k: n[k] for k in ("id", "label", "sub", "kind", "deg") if k in n}  # noqa: E731
    return {"hubs": [slim(n) for n in hubs], "loose": [slim(n) for n in loose][:40], "loose_n": len(loose),
            "open": [slim(n) for n in open_q][:20], "bridges": [dict(slim(n), projects=n["projects"]) for n in bridges][:20]}
