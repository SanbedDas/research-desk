"""The AI pipelines run with a stand-in model: scripted answers, including wrong ones, no network, no real model.
Checks that what the model gets wrong never reaches the researcher as a paper's words or as cited evidence:
invented and altered quotes, quotes from the reference list, points the paper does not back; that model fallbacks and failed or interrupted jobs are recorded;
and that the schema version is set. Run from the app folder: python3 tests/check_pipelines.py. Exits 1 on any failure."""
import json
import logging
import os
import sys
import tempfile
import time

HOME = tempfile.mkdtemp(prefix="rd-pipelines-")
os.environ["RESEARCH_DESK_HOME"] = HOME  # a throwaway desk: never the real one
with open(os.path.join(HOME, "config.json"), "w") as f:
    json.dump({"port": 8899}, f)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aimodels  # noqa: E402
import checks  # noqa: E402
import desk  # noqa: E402
import extract  # noqa: E402
import findings  # noqa: E402
import migrations  # noqa: E402
import research  # noqa: E402

FAILED = []
logging.getLogger("checks").setLevel(logging.CRITICAL)  # the job meant to fail would print its traceback


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  " + str(detail)[:300]))
    if not ok:
        FAILED.append(name)


desk.init_db()
con = desk.db()
NOW = desk.now()
check("schema version set on a new desk", migrations.version(con) == migrations.LATEST, migrations.version(con))

# ---------------------------------------------------------------- two papers, their texts (with pages and references)
A = ("Introduction. Active particles phase separate at high density. We find that the bubble radius saturates at 3.92 "
     "micrometres in the dense phase, with p<0.05 across all samples studied here.\f"
     "Methods. We simulated the continuum model with a timestep of 0.001 and a system size of 512 lattice units throughout.\n"
     "The coarsening exponent was measured to be 0.25 at late times in every run we performed.\n"
     "References\n[1] A. Author, Phys. Rev. Lett. 99, 123456 (2007). The bubble radius never saturates in passive systems.\n")
B = ("Introduction. We study bubbly phase separation in active fluids with a field theory approach. The bubble radius grows "
     "without bound in our simulations of the dense phase over long times.\f"
     "Results. The coarsening exponent was measured to be 0.33 at late times, unlike the passive value reported earlier.\n")
TEXTS = {"10.1000/a": A, "10.1000/b": B}
checks.source_text = lambda con_, rec: {"kind": "full text", "text": TEXTS[rec["doi"]], "url": "https://doi.org/" + rec["doi"], "via": "test"}

pid = research.save_project(con, {"title": "Bubbles", "question": "Does the bubble radius saturate?"}, NOW)
ia = research.save_item(con, {"project": pid, "kind": "paper", "title": "Paper A", "ref_url": "https://doi.org/10.1000/a"}, NOW)
ib = research.save_item(con, {"project": pid, "kind": "paper", "title": "Paper B", "ref_url": "https://doi.org/10.1000/b"}, NOW)
con.commit()


def stub(answer):
    """A stand-in for aimodels.call: returns the scripted answer for the prompt, and a model name."""
    return lambda prompt: (answer(prompt), "stub/model-1")


# ---------------------------------------------------------------- suggestions (extract): every quote checked
EXTRACT = [
    {"kind": "result", "title": "Radius saturates", "quote": "the bubble radius saturates at 3.92 micrometres in the dense phase"},
    {"kind": "result", "title": "Altered number", "quote": "the bubble radius saturates at 39.2 micrometres in the dense phase"},
    {"kind": "result", "title": "Flipped comparison", "quote": "with p>0.05 across all samples studied here"},
    {"kind": "claim", "title": "Invented", "quote": "Our results overturn the standard theory of coarsening in every regime."},
    {"kind": "claim", "title": "From the references", "quote": "The bubble radius never saturates in passive systems."},
    {"kind": "method", "title": "Timestep", "quote": "We simulated the continuum model with a timestep of 0.001 and a system size of 512"},
]
extract.run(con, stub(lambda p: {"items": EXTRACT}), pid, ia, NOW, lambda m: None)
sg = {r["title"]: dict(r) for r in con.execute("SELECT title, verdict, page, model FROM rp_suggestions WHERE project=?", (pid,))}
check("extract: a faithful quote is verbatim, on its page", sg["Radius saturates"]["verdict"] == "verbatim" and sg["Radius saturates"]["page"] == 1, sg["Radius saturates"])
check("extract: page found on page 2", sg["Timestep"]["verdict"] == "verbatim" and sg["Timestep"]["page"] == 2, sg["Timestep"])
check("extract: an altered number is not the paper's words", sg["Altered number"]["verdict"] == "not found", sg["Altered number"])
check("extract: a flipped comparison is not the paper's words", sg["Flipped comparison"]["verdict"] == "not found", sg["Flipped comparison"])
check("extract: an invented quote is not found", sg["Invented"]["verdict"] == "not found", sg["Invented"])
check("extract: a quote from the reference list is not the paper's finding", sg["From the references"]["verdict"] == "not found", sg["From the references"])
check("extract: the model is recorded on each suggestion", all(s["model"] == "stub/model-1" for s in sg.values()))

# ---------------------------------------------------------------- main findings (graph): every point's quote checked
con.execute("INSERT INTO papers(id,title,in_library,doi) VALUES('doi:10.1000/a','Paper A',1,'10.1000/a')")
FINDS = [{"point": "The bubble radius saturates at 3.92 micrometres.", "quote": "the bubble radius saturates at 3.92 micrometres in the dense phase"},
         {"point": "It grows without bound.", "quote": "Our results overturn the standard theory of coarsening in every regime."},
         {"point": "Never saturates.", "quote": "The bubble radius never saturates in passive systems."}]
fd = findings.run(con, "doi:10.1000/a", stub(lambda p: {"points": FINDS}), None, lambda: "", NOW, lambda m: None)
check("findings: a point the paper backs is kept, with its page", [x["point"] for x in fd["points"]] == [FINDS[0]["point"]] and fd["points"][0]["page"] == 1, fd["points"])
check("findings: invented and reference-list quotes are set aside", len(fd["set_aside"]) == 2, fd["set_aside"])
check("findings: kept for next time, with the model", findings.get(con, "doi:10.1000/a")["model"] == "stub/model-1")

# ---------------------------------------------------------------- model fallbacks
tried = []


def flaky(prompt, model, json_mode=False):
    tried.append(model)
    if model == "a/first":
        raise RuntimeError("429 rate limit reached")
    return {"ok": True}


out, used = aimodels.call(flaky, {"ai_model": "a/first", "ai_fallbacks": ["b/second"]}, "x", json_mode=True)
check("models: a rate-limited model falls back to the next", used == "b/second" and tried[:2] == ["a/first", "b/second"], (used, tried))
try:
    aimodels.call(lambda p, m, j=False: (_ for _ in ()).throw(RuntimeError("the prompt is malformed")), {"ai_model": "a/first", "ai_fallbacks": []}, "x")
    check("models: any other error stops, not silently retried elsewhere", False, "no error raised")
except RuntimeError as e:
    check("models: any other error stops, not silently retried elsewhere", "malformed" in str(e), e)

# ---------------------------------------------------------------- jobs: failures, large results, interruption
j1 = checks.start(desk.db, "test", "fails", lambda c, progress: (_ for _ in ()).throw(RuntimeError("tool exploded")))
j2 = checks.start(desk.db, "test", "big", lambda c, progress: {"blob": "x" * (checks.MAX_RESULT + 10)})
for _ in range(400):  # until both are finished in the database too (a 2 MB result is written more slowly on Windows)
    rows = {x["label"]: dict(x) for x in con.execute("SELECT label, status, error, result FROM checks WHERE kind='test'")}
    if all((checks.get(j["id"]) or {}).get("status") != "running" for j in (j1, j2)) and \
            all(rows.get(k, {}).get("status") in ("done", "failed") for k in ("fails", "big")):
        break
    time.sleep(0.05)
check("jobs: a failed job is recorded with its error", rows.get("fails", {}).get("status") == "failed" and "tool exploded" in rows["fails"]["error"], rows.get("fails"))
check("jobs: an oversized result is kept as valid JSON", json.loads(rows.get("big", {}).get("result") or "null") == {"truncated": True, "size": checks.MAX_RESULT + 10 + len('{"blob": ""}')}, (rows.get("big") or {}).get("result", "")[:80])
checks.JOBS.clear()
check("jobs: a finished job can be read after a restart", checks.get(j1["id"], desk.db)["status"] == "failed")
con.execute("INSERT INTO checks(id,created,kind,label,result,status) VALUES('j-running', ?, 'test', 'cut short', NULL, 'running')", (NOW,))
checks.mark_interrupted(con)
con.commit()
check("jobs: a job running when the desk stopped reads as interrupted", checks.get("j-running", desk.db)["status"] == "interrupted")

# ---------------------------------------------------------------- peers: the same person, however the name is written
for a_, b_, same in (("M. Cristina Bellandi", "Christina M Bellandi", True), ("M. C. Bellandi", "M. Cristina Bellandi", True),
                     ("R. Halden", "Roland G. Halden", True), ("W. Lu", "Weilan Lu", True), ("A. B. Smith", "B. A. Smith", True),
                     ("J. Smith", "Anne J. Smith", False), ("Wei Lu", "Weilan Lu", False), ("Roland Halden", "Robert Halden", False),
                     ("C. Bellandi", "M. Cristina Bellandi", False), ("Moreau, Lucien", "Lucien Moreau", True),
                     ("Adler, Gerhard", "Roland Halden", False)):
    check("peers: %s %s %s" % (a_, "is" if same else "is not", b_), desk.same_person(a_, b_) == same)
con.execute("INSERT INTO papers(id,title,authors,year,venue,url,abstract,source,list,kind,why,status,vote,added,ord) VALUES"
            "('pm1','t','M. Cristina Bellandi, Ann J. Bell',2021,'','','','s','feed','core','','unread',0,?,0)", (NOW,))
desk.journals._oa = lambda cfg, path, params: {"results": []}  # offline: OpenAlex answers nothing
sug = desk.peer_names(con, "christina bellandi")["local"]
check("peers: typing another spelling suggests the desk's", sug and sug[0]["name"] == "M. Cristina Bellandi", sug)
pr = desk.add_peer(con, "Christina M Bellandi")
check("peers: following that spelling still finds the papers", con.execute("SELECT peer_id FROM papers WHERE id='pm1'").fetchone()[0] == pr["id"])
check("peers: the card suggests the desk's spelling", desk.peer_spellings(con, [pr]).get(pr["id"], {}).get("name") == "M. Cristina Bellandi")


# --- peers: is a paper under the name really theirs? (peerid; OpenAlex answers stubbed in its cache, no network)
import peerid  # noqa: E402


def stub(key, data):
    con.execute("INSERT OR REPLACE INTO journal_cache VALUES(?,?,?)", (key, json.dumps(data), time.time()))


def au(aid, orcid, fields, inst=""):
    return {"id": "https://openalex.org/" + aid, "display_name": "Sam Rivera", "orcid": orcid and "https://orcid.org/" + orcid,
            "works_count": 30, "last_known_institutions": [{"display_name": inst}] if inst else [],
            "topics": [{"display_name": f, "subfield": {"display_name": f}} for f in fields]}


def work(wid, aid, orcid, coauthor):
    return {"id": "https://openalex.org/" + wid, "authorships": [
        {"author": {"id": "https://openalex.org/" + aid, "display_name": "Sam Rivera", "orcid": orcid and "https://orcid.org/" + orcid}},
        {"author": {"id": "https://openalex.org/A9", "display_name": coauthor}}]}


stub("pid-author:A1", au("A1", "0000-0000-0000-0001", ["Cell Biology", "Condensed Matter Physics"], "Lab One"))
stub("pid-author:A2", au("A2", "0000-0000-0000-0002", ["Computer Vision"], "Imaging Co"))  # another person: own ORCID
stub("pid-author:A3", au("A3", "", ["Cell Biology"]))  # the same person, split off without an ORCID
for i, (aid, orc, co) in enumerate([("A1", "0000-0000-0000-0001", "Kim Lee"), ("A2", "0000-0000-0000-0002", "Pat Moss"),
                                    ("A3", "", "Ann Bell"), ("A1", "0000-0000-0000-0001", "Kim Lee")]):
    w = work("W%d" % i, aid, orc, co)
    if i == 3:  # published since: OpenAlex merges the versions, the journal one first
        w.update(doi="https://doi.org/10.1038/test.3", type="article", publication_year=2024, biblio={"volume": "20", "first_page": "666", "last_page": "674"},
                 primary_location={"source": {"display_name": "Nature Physics", "type": "journal"}})
    stub("pid-w:10.48550/arxiv.2601.0000%d" % i, w)
    con.execute("INSERT OR IGNORE INTO papers(id,title,authors,year,kind,status,vote,added) VALUES(?,?,?,?,?,?,?,?)",
                ("arxiv:2601.0000%d" % i, "Paper %d" % i, "Sam Rivera, " + co, "2026", "peer", "unread", 0, "2026-01-01"))
con.execute("INSERT OR IGNORE INTO papers(id,title,authors,year,kind,status,vote,added) VALUES(?,?,?,?,?,?,?,?)",
            ("arxiv:2601.00009", "Paper 9", "Sam Rivera, Kim Lee", "2026", "peer", "unread", 0, "2026-01-01"))  # not in OpenAlex yet
con.commit()
time.sleep(0.01)  # peer ids are millisecond stamps
sr = desk.add_peer(con, "Sam Rivera")
res = desk.verify_peer(con, sr, network=True)
st = {r[0]: r[1] for r in con.execute("SELECT paper_id, status FROM peer_checks WHERE peer_id=?", (sr["id"],))}
check("peers: the person is chosen from the desk's papers", res["identity"] == ["A1"], res)
check("peers: a paper linked to their record is theirs", st.get("arxiv:2601.00000") == "yes", st)
check("peers: another person with the name (own ORCID, other fields) is left out", st.get("arxiv:2601.00001") == "no", st)
check("peers: a split record without ORCID in their fields is still them", st.get("arxiv:2601.00002") == "yes", st)
check("peers: a preprint not in OpenAlex yet is confirmed by a co-author", st.get("arxiv:2601.00009") == "yes", st)
check("peers: the left-out paper is not in their list", "arxiv:2601.00001" not in desk.peer_papers(con)[sr["id"]])
pub = {r[0]: (r[1], r[2], r[3]) for r in con.execute("SELECT id, doi, venue, year FROM papers WHERE id LIKE 'arxiv:2601.0000%'")}
check("peers: a published preprint shows its journal version", pub["arxiv:2601.00003"] == ("10.1038/test.3", "Nature Physics 20, 666–674", "2024"), pub)
check("peers: a paper still a preprint keeps its arXiv version", pub["arxiv:2601.00000"][1] != "Nature Physics 20, 666–674", pub)
peerid.decide(con, sr["id"], "arxiv:2601.00001", "yes", "2026-01-02")
desk.verify_peer(con, sr, network=True)
check("peers: your own Yes overrides the check", "arxiv:2601.00001" in desk.peer_papers(con)[sr["id"]]
      and con.execute("SELECT status FROM peer_checks WHERE paper_id='arxiv:2601.00001'").fetchone()[0] == "yes")


# --- the library as a citation network (library.citation_graph): one node per paper, lines only from reference lists
import library  # noqa: E402
for pid, title, authors, year, doi in [("arxiv:2001.00001", "Swim pressure in dilute suspensions", "Ann Bell, Kim Lee", "2020", ""),
                                       ("doi:10.1103/test.1", "Swim pressure in dilute suspensions", "A. Bell, K. Lee", "2021", "10.1103/test.1"),
                                       ("doi:10.1103/test.2", "Flocking with no alignment", "Pat Moss, Ann Bell", "2022", "10.1103/test.2"),
                                       ("doi:10.1103/test.3", "Unrelated work by the same authors", "Ann Bell, Kim Lee", "2023", "10.1103/test.3")]:
    con.execute("INSERT OR REPLACE INTO papers(id,title,authors,year,doi,kind,status,vote,added,in_library) VALUES(?,?,?,?,?,?,?,?,?,1)",
                (pid, title, authors, year, doi, "library", "unread", 0, "2026-01-01"))
for pid, selfs, refs in [("arxiv:2001.00001", ["oa:W10"], []), ("doi:10.1103/test.1", ["oa:W11", "doi:10.1103/test.1"], ["oa:W99"]),
                         ("doi:10.1103/test.2", ["oa:W12"], ["oa:W10", "oa:W99"]), ("doi:10.1103/test.3", ["oa:W13"], [])]:
    con.execute("INSERT OR REPLACE INTO refs(paper_id,self_ids,refs,fetched,error,v) VALUES(?,?,?,?,?,?)",
                (pid, json.dumps(selfs), json.dumps(refs), "2026-01-01", "", library.LOOKUP_V))
con.commit()
cg = library.citation_graph(con)
ids = {n["id"]: n for n in cg["nodes"]}
ed = {(e["s"], e["t"]) for e in cg["edges"]}
check("graph: the arXiv and journal versions are one node, shown as the journal paper",
      "doi:10.1103/test.1" in ids and "arxiv:2001.00001" not in ids and set(ids["doi:10.1103/test.1"]["ids"]) == {"arxiv:2001.00001", "doi:10.1103/test.1"}, ids.keys())
check("graph: a citation of the preprint record reaches the paper", ("doi:10.1103/test.2", "doi:10.1103/test.1") in ed, ed)
check("graph: shared authors draw no line", not any("doi:10.1103/test.3" in e for e in ed), ed)
check("graph: a reference outside the library draws no line", len([e for e in ed if "doi:10.1103/test.2" == e[0]]) == 1, ed)
check("graph: 'Morley et al.' is Morley", library._surname_set(["Morley et al."]) == {"morley"})
con.execute("UPDATE refs SET year=2010 WHERE paper_id='doi:10.1103/test.2'")  # the citing paper is far older than the cited one:
con.execute("UPDATE refs SET year=2021 WHERE paper_id IN ('doi:10.1103/test.1','arxiv:2001.00001')")  # a wrong match
con.commit()
cg2 = library.citation_graph(con)
check("graph: no arrow from a paper to one published years later", not cg2["edges"] and len(cg2["dropped"]) == 1, cg2["edges"])
check("graph: a paper's year is its publication year, not its arXiv posting", {n["id"]: n["year"] for n in cg2["nodes"]}["doi:10.1103/test.1"] == 2021)
con.execute("UPDATE refs SET year=NULL, xrefs=? WHERE paper_id='doi:10.1103/test.3'", (json.dumps(["doi:10.1103/test.1"]),))  # Crossref's list
con.commit()
cg3 = library.citation_graph(con)
check("graph: a citation in the publisher's Crossref list draws an arrow too", ("doi:10.1103/test.3", "doi:10.1103/test.1") in {(e["s"], e["t"]) for e in cg3["edges"]}, cg3["edges"])
# a paper connects the moment it is added (library.refs_now): stubbed Crossref and Semantic Scholar, no network
_cr0, _s20 = library.crossref_refs, library._s2
library.crossref_refs = lambda doi: (["doi:10.1103/test.1"], 2024) if doi == "10.1103/new.journal" else ([], 2023)
library._s2 = lambda path: ({"externalIds": {"DOI": "10.1103/new.journal", "ArXiv": "2401.00002"}, "year": 2024} if path.startswith("arXiv:2401.00002?")
                            else {"data": [{"citedPaper": {"externalIds": {"ArXiv": "2001.00001"}}}]} if "references" in path else None)
stamp0 = library.graph_stamp(con)
con.execute("INSERT OR REPLACE INTO papers(id,title,authors,year,doi,kind,status,vote,added,in_library) VALUES(?,?,?,?,?,?,?,?,?,1)",
            ("arxiv:2401.00002", "A new preprint", "Kim Lee", "2024", "10.48550/arXiv.2401.00002", "library", "unread", 0, "2026-01-01"))
con.execute("INSERT OR REPLACE INTO papers(id,title,authors,year,doi,kind,status,vote,added,in_library) VALUES(?,?,?,?,?,?,?,?,?,1)",
            ("doi:10.1103/test.9", "A paper with no deposited list", "Zed Q", "2025", "10.1103/test.9", "library", "unread", 0, "2026-01-01"))
con.commit()
n1 = library.refs_now(con, {"id": "arxiv:2401.00002", "doi": "10.48550/arXiv.2401.00002", "title": "A new preprint"})
n2 = library.refs_now(con, {"id": "doi:10.1103/test.9", "doi": "10.1103/test.9", "title": "x"})
cg4 = library.citation_graph(con)
e4 = {(e["s"], e["t"]) for e in cg4["edges"]}
check("live: an arXiv paper gets its journal version's reference list at once", n1 == 1 and ("arxiv:2401.00002", "doi:10.1103/test.1") in e4, e4)
check("live: with no list from Crossref, Semantic Scholar's is used (keyed by arXiv id)", n2 == 1 and ("doi:10.1103/test.9", "doi:10.1103/test.1") in e4, e4)
check("live: the graph's stamp changes when a paper and its references arrive", library.graph_stamp(con) != stamp0)
library.crossref_refs, library._s2 = _cr0, _s20
check("graph: a same-titled record from another year and authors is not this paper",
      not library._same_work({"title": "Active matter", "year": "2010", "authors": "Ann Bell"},
                             {"title": "Active Matter", "publication_year": 2021, "authorships": [{"author": {"display_name": "Zed Quinn"}}]}))


# --- finding a person to follow: a place in the text, and the AI choosing only among real researchers
_place0, _isname0 = peerid._place, peerid._is_a_name
PLACES = {"ethz": {"id": "I1", "name": "ETH Zurich"}, "zurich": {"id": "I1", "name": "ETH Zurich"},
          "eth zurich": {"id": "I1", "name": "ETH Zurich"}, "halden": {"id": "I9", "name": "Halden Family Foundation"},
          "berlin": {"id": "I7", "name": "Humboldt University of Berlin"}}
peerid._place = lambda con, cfg, t: PLACES.get(t.lower())
peerid._is_a_name = lambda con, cfg, q: q.lower() == "anna berlin"
for q, want in [("Lena Vogel ETHZ", "Lena Vogel"), ("Lena Vogel Zurich", "Lena Vogel"), ("Lena Vogel, ETH Zurich", "Lena Vogel")]:
    nm, pl = peerid.split_query(con, {}, q, lambda h, t: False)
    check("peers search: '%s' is %s at ETH Zurich" % (q, want), nm == want and pl and pl["id"] == "I1", (nm, pl))
for q in ["Roland G Halden", "Anna Berlin", "M Cristina Bellandi"]:
    check("peers search: '%s' is a name, not a place" % q, peerid.split_query(con, {}, q, lambda h, t: False) == (q, None))
_find0, _claude0 = peerid.find_people, desk.Claude
peerid.find_people = lambda con, cfg, name, place=None, n=12: [
    {"openalex": "A1", "name": "Lena Vogel", "inst": "ETH Zurich", "topics": ["Micro and Nano Robotics"], "works": 54, "orcid": "", "fields": []},
    {"openalex": "A2", "name": "Lena Vogel", "inst": "Some Hospital", "topics": ["Surgery"], "works": 214, "orcid": "", "fields": []}]


class FakeAI:
    def __init__(self, cfg):
        pass

    def ask_json(self, prompt, **kw):
        assert "ETHZ" in prompt and "A1" in prompt and "A2" in prompt
        return {"matches": [{"id": "A9", "why": "invented"}, {"id": "A1", "why": "ETHZ is ETH Zurich; works on active matter."}], "reading": "Lena Vogel at ETH Zurich"}


desk.Claude = FakeAI
r = desk.peer_names_ai(con, "Lena Vogel ETHZ")
check("peers search: the AI's pick is a researcher OpenAlex listed", [m["id"] for m in r["matches"]] == ["A1"], r)
check("peers search: an id the AI invented is dropped", "A9" not in [m["id"] for m in r["matches"]])
desk.Claude, peerid.find_people, peerid._place, peerid._is_a_name = _claude0, _find0, _place0, _isname0


# --- importing a folder of PDFs (pdfimport): supplementary files, the paper's own arXiv stamp, pairing by file name
import pdfimport  # noqa: E402
check("import: a file named _SI with Fig. S1 is supplementary", pdfimport.is_si("Solon2015_pressure_SI.pdf", "Supplementary Information for\nPressure... Fig. S1 Fig. S2"))
check("import: Springer's MOESM file is supplementary", pdfimport.is_si("41567_2023_2372_MOESM1_ESM.pdf", "Supplementary Information\nSupplementary Figure 1"))
check("import: a paper is not supplementary", not pdfimport.is_si("Cates_MIPS_review.pdf", "Motility-Induced Phase Separation\nMichael E. Cates\nAbstract ... Fig. 1 shows"))
check("import: a paper citing supplementary material of others is not supplementary",
      not pdfimport.is_si("smith2020.pdf", "Active flocks\nAnn Smith\nAs shown in the supplementary material of [3], ..."))
txt = "Pressure is not a state function\nAuthors\n... body ...\narXiv:1412.3952v3  [cond-mat.stat-mech]  16 Dec 2015\n... see arXiv:1004.1933 ..."
check("import: a PNAS paper pointing to its SI Appendix is not supplementary",
      not pdfimport.is_si("Theory of epithelial sheet morphology_PNAS.pdf", "Theory of epithelial sheet morphology\nA. Author\nAbstract\n... (SI Appendix, Fig. S2) ... see Supplementary Information for details; Fig. S1, Fig. S3, Fig. S4, Fig. S5"))
check("import: a file of movie captions is supplementary", pdfimport.is_si("jet_PRF_2022_Movie Captions.pdf", "Movie Captions\nMovie 1. Clustering instability\nMovie 2. Waving"))
check("import: SI with captions at the start of lines is supplementary", pdfimport.is_si("paper_SI.pdf", "Pearling instabilities\nFIG. S1. The thread\nFIG. S2. Beads"))
check("import: arXiv's stamp is the paper's own id, not one it cites", pdfimport.candidates(txt, [])[0] == "arXiv:1412.3952", pdfimport.candidates(txt, []))
check("import: an SI pairs with the paper whose file name it shares", pdfimport._stem("Solon2015_pressure_SI.pdf") == pdfimport._stem("Solon2015_pressure.pdf"))
check("import: a title read shortened is not accepted without its words on the page", not pdfimport._title_on("Dynamic clustering in active colloids", "Unrelated text about flocks"))


# --- The feed's refresh: every new paper is judged in time, none lost (stand-in arXiv, bioRxiv and model)
import radar  # noqa: E402

_saved = (desk.arxiv_search, desk.http_get, desk.Claude, desk.notify, radar.watch_candidates, desk.load_config)
ARX = [{"id": "arxiv:2612.%05d" % i, "title": "Active matter paper %d" % i, "abstract": "active matter self-propelled", "authors": "A B",
        "all_authors": ["A B"], "cats": ["cond-mat.soft"], "year": "2026", "venue": "arXiv", "url": "u", "source": "arxiv", "doi": ""}
       for i in range(25)]
BIO = [{"doi": "10.1101/b%d" % i, "title": "Cell paper %d" % i, "abstract": "x", "authors": "Doe, J.", "date": "2026-12-0%d" % (1 + i // 30),
        "category": "cell biology"} for i in range(75)]
_pages = []


def _bio_get(url, *a, **k):  # bioRxiv sends 30 a page, oldest first, with the total in messages
    cur = int(url.rsplit("/", 1)[1])
    _pages.append(cur)
    return json.dumps({"messages": [{"total": len(BIO), "count": 30}], "collection": BIO[cur:cur + 30]}).encode()


class RankAll:
    def __init__(self, cfg):
        self.calls = 0

    def ask_json(self, prompt, **kw):
        self.calls += 1
        ids = [l[4:] for l in prompt.splitlines() if l.startswith("id: ")]
        return [{"id": i, "closeness": 3, "transfer": 2, "list": "methods", "why": "w", "method": ""} for i in ids]


_cfg0 = desk.load_config
desk.load_config = lambda: dict(_cfg0(), arxiv_categories=["cond-mat.soft"], search_terms=["active matter"], use_biorxiv=False,
                                max_papers_per_refresh=10, max_candidates_per_refresh=10)
desk.arxiv_search, desk.Claude, desk.notify = (lambda q, n: [dict(x) for x in ARX]), RankAll, (lambda *a: None)
radar.watch_candidates = lambda con, cfg, days=14: ([], [])
desk.refresh("test")
n1 = con.execute("SELECT COUNT(*) FROM papers WHERE id LIKE 'arxiv:2612.%'").fetchone()[0]
unseen = sum(not con.execute("SELECT 1 FROM seen WHERE id=?", (x["id"],)).fetchone() for x in ARX)
check("feed: a refresh ranks at most its batch and leaves the rest unseen", n1 == 10 and unseen == 15, (n1, unseen))
desk.refresh("test")
desk.refresh("test")
n3 = con.execute("SELECT COUNT(*) FROM papers WHERE id LIKE 'arxiv:2612.%'").fetchone()[0]
check("feed: papers that did not fit come in with the next refreshes", n3 == 25, n3)


class Fails(RankAll):
    def ask_json(self, prompt, **kw):
        raise RuntimeError("out of quota")


ARX[:] = [dict(ARX[0], id="arxiv:2612.90001", title="Later paper")]
desk.Claude = Fails
desk.refresh("test")
check("feed: a paper whose ranking failed is still added, by your search terms",
      con.execute("SELECT 1 FROM papers WHERE id='arxiv:2612.90001'").fetchone() is not None)
desk.http_get = _bio_get
got = desk.biorxiv_recent({"biorxiv_categories": ["cell biology"]})
check("feed: bioRxiv is read to the end of its window, 30 a page", len(got) == 75 and _pages == [0, 30, 60], (len(got), _pages))
desk.arxiv_search, desk.http_get, desk.Claude, desk.notify, radar.watch_candidates, desk.load_config = _saved

# --- Folders you imported are watched: a PDF put there later is imported once, after it has finished copying
import pdfimport  # noqa: E402

WD = tempfile.mkdtemp(prefix="rd-watch-")
os.makedirs(os.path.join(WD, "sub"))
old = os.path.join(WD, "old.pdf")
open(old, "wb").write(b"%PDF-1.4 not really")
con.execute("INSERT INTO pdf_imports(id,root,started,status,total) VALUES('imp1',?,?,'done',1)", (WD, NOW))
con.execute("INSERT INTO pdf_import_files(import_id,path,status) VALUES('imp1',?,'skipped')", (old,))
con.execute("INSERT INTO pdf_imports(id,root,started,status,total) VALUES('imp2',?,?,'done',0)", (os.path.join(WD, "sub"), NOW))
con.commit()
check("watch: the folders you imported are watched (one inside another once)", pdfimport.watched(con) == [WD], pdfimport.watched(con))
new = os.path.join(WD, "sub", "new.pdf")
open(new, "wb").write(b"%PDF-1.4 also not really")
check("watch: a PDF still being copied waits", pdfimport.new_files(con, WD) == [])
os.utime(new, (time.time() - 600, time.time() - 600))
check("watch: a new PDF is found, the old one is not", pdfimport.new_files(con, WD) == [new], pdfimport.new_files(con, WD))
pdfimport.check_folders(desk.db, desk.load_config, None, desk.now)
r = con.execute("SELECT import_id, status FROM pdf_import_files WHERE path=?", (new,)).fetchone()
check("watch: the new PDF is imported, on its own", r and r[0].startswith("auto"), r and tuple(r))
check("watch: and not again", pdfimport.new_files(con, WD) == [])
check("watch: a DOI written in a file name is read", pdfimport.name_dois("Liquid drops -- Thompson -- doi 10_1063-1_447358 -- 894e -- Archive.pdf")[0] == "10.1063/1.447358")
check("watch: a file name without a DOI gives none", pdfimport.name_dois("Mesoscale perspective on the Tolman length_PRE_2022.pdf") == [])
check("watch: a folder you stopped watching is not checked", pdfimport.watched(con, [WD]) == [os.path.join(WD, "sub")], pdfimport.watched(con, [WD]))

# --- Search papers: a query written as a citation (scholar)
import scholar  # noqa: E402

c = scholar.citation("Maître et al., Nat Cell Biol 2015")
check("search: a citation is read as author, year and journal", c == {"authors": ["Maître"], "year": 2015, "rest": "Nat Cell Biol"}, c)
c2 = scholar.citation("Toner and Tu, Phys. Rev. Lett. 75, 4326 (1995)")
check("search: two authors, volume and pages are read", c2 and c2["authors"] == ["Toner", "Tu"] and c2["year"] == 1995 and c2["rest"] == "Phys Rev Lett", c2)
check("search: a title is not a citation", scholar.citation("Asymmetric division of contractile domains couples cell positioning") is None)
check("search: Scholar's own syntax is searched as written", scholar.citation("author:Toner flocking 1995") is None)
_p = lambda t, a, v, y: {"title": t, "authors_all": a, "venue": v, "year": y}
ncb = _p("Pulsatile cell-autonomous contractility drives compaction", ["Jean-Léon Maître", "Ritsuya Niwayama"], "Nature Cell Biology", 2015)
nat = _p("Asymmetric division of contractile domains", ["Jean-Léon Maître", "Hervé Turlier"], "Nature", 2016)
other = _p("A mammalian pexophagy target", ["Suresh Subramani"], "Nature Cell Biology", 2015)
check("search: the paper that fits author, journal and year comes first", scholar._fit(ncb, c) > scholar._fit(nat, c) > scholar._fit(other, c))
c3 = scholar.citation("Maître et al., Nature 2016")
check("search: 'Nature' prefers Nature over Nature Cell Biology", scholar._fit(nat, c3) > scholar._fit(ncb, c3))
check("search: PRL is Physical Review Letters", scholar._fit(_p("Sound waves in flocks", ["Weilan Lu", "John Toner"], "Physical Review Letters", 1998),
      scholar.citation("Toner Tu 1998 PRL")) > scholar._fit(_p("Flocks, herds", ["John Toner", "Weilan Lu"], "Physical Review E", 1998), scholar.citation("Toner Tu 1998 PRL")))

print("pipelines: %d failed" % len(FAILED))
sys.exit(1 if FAILED else 0)
