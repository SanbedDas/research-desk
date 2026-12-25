"""Offline checks of checks.py's parsing and matching (no network). Run from the app folder; prints one JSON line."""
import json
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import checks  # noqa: E402
import io  # noqa: E402
import noteexport  # noqa: E402
import extract  # noqa: E402
import radar  # noqa: E402
import refs as refmod  # noqa: E402
import discover  # noqa: E402
import research  # noqa: E402
import eqlinks  # noqa: E402
import journal  # noqa: E402
import citectx  # noqa: E402
import sqlite3  # noqa: E402
import zipfile  # noqa: E402

ANSWER = """MIPS arises from a positive feedback [1]. Run-and-tumble and active Brownian particles are equivalent (arXiv:1206.1805).
A made-up claim cites doi:10.1234/fake.2020.999. Active nematics flow spontaneously (Doostmohammadi et al., 2018).

1. A list item, not a reference (2024)

References
[1] Cates & Tailleur. Motility-Induced Phase Separation (2015). doi:10.1146/annurev-conmatphys-031214-014710"""
SOURCE = ("Particles accumulate where they move more slowly. They slow down at high density. This creates positive "
          "feedback that leads to phase separation. Unrelated text about rheology follows here.")

claims, uncited, refs = checks.claims_in_answer(ANSWER)
best = checks.best_passages("Particles accumulate where they are slow, a positive feedback leading to phase separation", SOURCE)
docx = noteexport.simple_docx(".", "T", "# H\n\nText $x$ **b**\n\n| a | b |\n|---|---|\n| 1 | 2 |")
PAPER = ("We measured the shape index on gels of two stiff-\nnesses. On 30 kPa gels the mean shape index was 3.92, above "
         "the threshold of 3.81. Cells were segmented with Cellpose and tracked for 12 hours.")
quotes = [extract.verify(q, PAPER)[0] for q in ("We measured the shape index on gels of two stiffnesses.",
                                               "On 30 kPa gels, the mean shape index was 3.92, above the threshold of 3.81 for unjamming.",
                                               "Traction forces doubled when cadherin was knocked down.")]
rcon = sqlite3.connect(":memory:")
rcon.row_factory = sqlite3.Row
research.init(rcon)
NOW = "2026-10-24T10:00:00"
rp = research.save_project(rcon, {"title": "P"}, NOW)
it = {t: research.save_item(rcon, {"project": rp, "kind": k, "title": t, "status": s}, NOW) for k, t, s in (
    ("hypothesis", "H", "open"), ("result", "R1", ""), ("result", "R2", ""), ("assumption", "A", ""), ("method", "M", ""),
    ("claim", "X", "refuted"), ("method", "Y", ""))}
for a, rel, b in (("R1", "supports", "H"), ("R2", "contradicts", "H"), ("M", "assumes", "A"), ("Y", "uses", "X"), ("M", "tests", "H")):
    research.save_link(rcon, {"src": it[a], "dst": it[b], "rel": rel}, NOW)
obs = sorted({o["kind"] for o in discover.observations(rcon, rp)})
typ = checks.typst_as_latex("= Intro\nCells sense stiffness @discher2005, see @fig1 and #cite(<bi2015>). // x\n", {"discher2005", "bi2015"})
typbib = refmod.typst_set_bibliography(refmod.typst_set_bibliography("Text.\n", "references.bib", "ieee"), "references.bib", "nature")
paged = extract.verify_at("On 30 kPa gels the mean shape index was 3.92.", "Intro.\fWe used gels. On 30 kPa gels the mean shape index was 3.92.\fEnd.")
rad = [radar.candidate({"id": "https://openalex.org/W1", "doi": "https://doi.org/10.48550/arXiv.2401.00001", "title": "T"})["id"],
       radar.candidate({"id": "https://openalex.org/W2", "doi": "https://doi.org/10.1039/D4SM00001A", "title": "T"})["id"]]
tex = noteexport.to_latex("T", "A $x_1$ & 50% *e*\n\n$$\na=b\n$$", lambda s: "")
# equations across papers: shortcuts and macros expanded, lines compared, an unrelated form left out
EQSRC = r"""\documentclass{article}\newcommand{\qq}{\begin{eqnarray}}\newcommand{\pd}[2]{\frac{\partial #1}{\partial #2}}
\begin{document}\section{Model} The density obeys a conservation law. Namely,
\qq \pd{\phi}{t} &=& -\nabla\cdot\mathbf{J}, \label{eq:a}\\ \mathbf{J} &=& -\nabla\mu + \sqrt{2D}\Lambda \end{eqnarray}
and \[ \mu = -\phi + \phi^3 - \nabla^2\phi + \lambda|\nabla\phi|^2 \]\end{document}"""
eqs_a = eqlinks.extract(EQSRC)
eq_items = [{"id": "A#1", "paper_id": "A", "tokens": json.dumps(eqlinks.rows(r"\mu = -\phi + \phi^3 - \nabla^2\phi + \lambda|\nabla\phi|^2"))},
            {"id": "B#1", "paper_id": "B", "tokens": json.dumps(eqlinks.rows(r"\mu = -\phi + \phi^3 - \nabla^2\phi + \lambda|\nabla\phi|^2 + \zeta(\nabla^2\phi)\nabla\phi"))},
            {"id": "C#1", "paper_id": "C", "tokens": json.dumps(eqlinks.rows(r"H(t) = H_0 + \lambda(t) H_i + \frac{\Delta}{2}\sigma_x"))}]
eq_ix = eqlinks.Index(eq_items)
eq_rel = [(e, eqlinks.kind_of(sv)) for e, sv in eq_ix.related(json.loads(eq_items[0]["tokens"]), skip_paper="A")]
# a desk from before 0.9 has the Mentor's own "journal" table: the Research Journal must start beside it
old = sqlite3.connect(":memory:")
old.execute("CREATE TABLE journal(id TEXT PRIMARY KEY, created TEXT, text TEXT)")
try:
    journal.init(old)
    old_journal = old.execute("SELECT COUNT(*) FROM research_journal").fetchone()[0] == 0
except Exception as e:  # noqa: BLE001
    old_journal = str(e)
# Citation contexts: a numbered list with no titles, a same-author paper of the next year that must not match, and cues
CP = {"id": "x", "doi": "", "surname": "Wittkowski", "words": ["scalar", "field", "theory", "active", "particle", "phase", "separation"],
      "year_i": 2013, "coauthors": ["Tiribocchi", "Stenhammar"], "numbers": ["4351"]}
CT = ("Active field theories are common. In contrast to equilibrium, the coarsening is arrested [2]. "
      "Following the approach of Ref. [3], we write the free energy. This term has interesting consequences [2, 4].\f"
      "\n[1] A. Other, Phys. Rev. Lett. 1, 2 (2010).\n[2] R. Wittkowski, A. Tiribocchi, J. Stenhammar, Nat. Commun. 5, 4351 (2014)."
      "\n[3] R. Wittkowski and H. Lowen, Phys. Rev. E 85, 021406 (2014).\n[4] B. Third, J. Chem. Phys. 3, 4 (2011).\n[5] C. Fourth, Soft Matter 5, 6 (2012).\n")
cc, chow = citectx.contexts(CT, CP)
# Quotes with altered numbers must never pass as the paper's words (audit: 39.2 for 3.92 and p>0.05 for p<0.05 did)
NT = ("Introduction. The measured exponent was 3.92 for the dense phase, and p<0.05 in every sample we analysed here. "
      "The coupling was -0.5 in units of kT. Bubbles grew over 10–14 days at 300 K, a 12% change in size across 1,000 cells.\f"
      "A second page starts here with more text about the method used.")
NQ = [("The measured exponent was 3.92 for the dense phase", "verbatim"), ("The measured exponent was 39.2 for the dense phase", "not found"),
      ("and p<0.05 in every sample we analysed here", "verbatim"), ("and p>0.05 in every sample we analysed here", "not found"),
      ("The coupling was 0.5 in units of kT.", "not found"), ("The coupling was −0.5 in units of kT", "verbatim"),
      ("Bubbles grew over 10-14 days at 300 K", "verbatim"), ("Bubbles grew over 10–15 days at 300 K", "not found"),
      ("a 12% change in size across 1000 cells", "verbatim"), ("a 21% change in size and bubbles grew over many days", "not found"),
      ("the measured exponent was 3.92 in the dense phase for every sample", "close"),
      ("A second page starts here with more text\nabout the method used", "verbatim")]
num_quotes = [[q, want, extract.verify_at(q, NT)["verdict"]] for q, want in NQ]
num_page = extract.verify_at("A second page starts here with more text about the method used", NT)["page"]
print(json.dumps({"refs": sorted(refs), "old_journal": old_journal, "num_quotes": num_quotes, "num_page": num_page, "cites": [chow, [(c["marker"], c["kind"], c["cue"]) for c in cc]],
                  "kinds": [c["cites"][0]["kind"] for c in claims],
                  "cov": best[0]["coverage"] if best else 0, "quotes": quotes, "page": [paged["verdict"], paged["page"]], "radar_ids": rad, "typ_cites": re.findall(r"\\cite\{([^}]+)\}", typ), "typ_bib": typbib.strip().splitlines()[-1], "obs": obs,
                  "tex": checks.plain_latex(r"Flows \emph{grow} fast~\cite{x} $a=b$."),
                  "docx": sorted(zipfile.ZipFile(io.BytesIO(docx)).namelist()),
                  "eqlinks": {"n": len(eqs_a), "label": eqs_a[0][1] if eqs_a else "", "expanded": bool(eqs_a) and "\\partial" in eqs_a[0][0],
                              "context": eqs_a[0][2] if eqs_a else "", "related": eq_rel,
                              "when": [eqlinks.when({"id": "arxiv:1801.07687"}), eqlinks.when({"id": "doi:x", "year": "2013"})]},
                  "latex": "$x_1$" in tex and "50\\%" in tex and "\\&" in tex and "\\[" in tex}))
