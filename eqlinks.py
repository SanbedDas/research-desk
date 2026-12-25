"""Cross-paper equations: the display equations of library papers, read from their arXiv LaTeX source, and the
equations in your other library papers that have the same or a close form.

No AI. Each equation's LaTeX is normalised (labels, spacing, font commands and the paper's own macros taken out) and
cut into tokens; two equations are compared by the pieces they share, weighted by how rare each piece is across your
library, the same idea as the citation checker. Symbols must match: a paper that renames the field is not found,
which keeps unrelated equations of the same shape (x = a + b y) out. What it reports is evidence to read:
"earliest in your library" is not "first ever", and a close form does not prove that one paper built on the other,
so the citations between the two papers (OpenAlex, as in the library graph) are shown next to each match.
"""
import gzip
import http.client
import io
import json
import math
import re
import tarfile
import threading
import time
import urllib.request
from collections import Counter

import library

SCHEMA = """
CREATE TABLE IF NOT EXISTS eq_papers(paper_id TEXT PRIMARY KEY, fetched TEXT, status TEXT, n INTEGER DEFAULT 0, error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS eq_items(id TEXT PRIMARY KEY, paper_id TEXT NOT NULL, n INTEGER, latex TEXT, label TEXT DEFAULT '',
  context TEXT DEFAULT '', tokens TEXT DEFAULT '[]');
CREATE INDEX IF NOT EXISTS eq_items_p ON eq_items(paper_id);
"""
UA = {"User-Agent": "research-desk/1.0 (personal literature tracker)"}
MAX_SOURCE = 40 * 1024 * 1024
MAX_EQS = 250
MIN_TOKENS = 8          # shorter equations (x = 0, E = mc^2 style one-liners) match too much to mean anything
SHOW = 0.27             # weakest similarity reported (unrelated papers' equations stay under about 0.23)
JOB = {"running": False, "done": 0, "total": 0, "current": "", "error": ""}
_CACHE = {"key": None, "index": None}

MULTI = {"align": "aligned", "align*": "aligned", "eqnarray": "aligned", "eqnarray*": "aligned", "flalign": "aligned",
         "flalign*": "aligned", "gather": "gathered", "gather*": "gathered", "multline": "gathered", "multline*": "gathered"}
ENVS = ["equation", "equation*", "displaymath", "alignat", "alignat*"] + list(MULTI)


def init(con):
    con.executescript(SCHEMA)
    con.commit()


# ---------------------------------------------------------------- which papers, and when
def arxiv_id(p):
    for s in (p.get("id") or "", p.get("url") or ""):
        m = re.search(r"(?:arxiv:|arxiv\.org/(?:abs|pdf)/)((?:\d{4}\.\d{4,5})|(?:[a-z\-]+(?:\.[A-Z]{2})?/\d{7}))", s, re.I)
        if m:
            return m.group(1)
    return ""


def when(p):
    """(year, month) for ordering papers: the arXiv number gives the month; otherwise the year alone."""
    aid = arxiv_id(p)
    m = re.match(r"(\d{2})(\d{2})[.\d]", aid.split("/")[-1]) if aid else None
    if m:
        yy = int(m.group(1))
        return (2000 + yy if yy < 90 else 1900 + yy, int(m.group(2)))
    try:
        return (int(str(p.get("year") or "")[:4]), 0)
    except ValueError:
        return (9999, 0)


def library_papers(con):
    return {r["id"]: dict(r) for r in con.execute(
        "SELECT id,title,authors,year,url FROM papers WHERE %s AND kind!='core'" % library.IN_LIBRARY)}


def citations(con, papers):
    """{(citer, cited)} between library papers, from the references OpenAlex gave the library graph."""
    by_norm = {library.norm_id(pid): pid for pid in papers}
    refs = {r["paper_id"]: r for r in con.execute("SELECT * FROM refs")}
    for pid in papers:
        for sid in json.loads(refs[pid]["self_ids"] or "[]") if pid in refs else []:
            by_norm.setdefault(sid, pid)
    out = set()
    for pid in papers:
        for ref in json.loads(refs[pid]["refs"] or "[]") if pid in refs else []:
            q = by_norm.get(library.norm_id(ref)) or by_norm.get(ref)
            if q and q != pid:
                out.add((pid, q))
    return out


# ---------------------------------------------------------------- reading the LaTeX source
def fetch_source(aid):
    """{filename: text} of the .tex files in a paper's arXiv source; {} when arXiv has only a PDF."""
    for attempt in range(3):
        with urllib.request.urlopen(urllib.request.Request("https://arxiv.org/src/" + aid, headers=UA), timeout=90) as r:
            want, raw = int(r.headers.get("Content-Length") or 0), bytearray()
            if want > MAX_SOURCE:
                raise ValueError("source larger than 40 MB")
            try:
                while len(raw) <= MAX_SOURCE:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    raw += chunk
            except http.client.IncompleteRead:
                pass
        if not want or len(raw) == want:  # a download cut short is tried again
            return unpack(bytes(raw))
        time.sleep(3 + 3 * attempt)
    raise OSError("arXiv sent an incomplete file; try again later")


def _text(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def unpack(raw):
    for data in (raw, _gunzip(raw)):
        if data is None:
            continue
        try:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tf:
                out = {}
                for m in tf.getmembers():
                    if m.isfile() and m.name.lower().endswith((".tex", ".ltx")) and m.size < 5_000_000:
                        out[m.name] = _text(tf.extractfile(m).read())
                return out
        except (tarfile.TarError, EOFError, OSError):
            pass
    data = _gunzip(raw) or raw
    if data[:5] == b"%PDF-":
        return {}
    t = _text(data)
    return {"main.tex": t} if "\\begin" in t or "\\documentclass" in t else {}


def _gunzip(raw):
    try:
        return gzip.decompress(raw)
    except (OSError, EOFError):
        return None


def strip_comments(t):
    return re.sub(r"(?<!\\)%.*", "", t)


def assemble(files):
    """The paper as one text: the main file with its \\input and \\include files put in place."""
    files = {k: strip_comments(v) for k, v in files.items()}
    mains = [k for k, v in files.items() if "\\documentclass" in v and "\\begin{document}" in v] or \
            [k for k, v in files.items() if "\\documentclass" in v]
    if not mains:
        return "\n".join(files.values())
    by_stem = {}
    for k in files:
        by_stem.setdefault(re.sub(r"\.(tex|ltx)$", "", k, flags=re.I), k)
        by_stem.setdefault(re.sub(r"\.(tex|ltx)$", "", k.rsplit("/", 1)[-1], flags=re.I), k)

    def inline(text, depth):
        if depth > 6:
            return text
        return re.sub(r"\\(?:input|include|subfile)\s*\{([^}]+)\}",
                      lambda m: inline(files.get(by_stem.get(re.sub(r"\.(tex|ltx)$", "", m.group(1).strip().lstrip("./"), flags=re.I), ""), ""), depth + 1),
                      text)
    return inline(files[sorted(mains, key=lambda k: -len(files[k]))[0]], 0)


def braced(s, i):
    """(content, index after) of the {...} group at s[i], skipping spaces; (None, i) if there is none."""
    while i < len(s) and s[i] in " \t\n":
        i += 1
    if i >= len(s) or s[i] != "{":
        return None, i
    depth, j = 0, i
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    return None, i


def macros(text):
    """The paper's own commands, {name: (number of arguments, body)}, from \\newcommand, \\def and \\DeclareMathOperator."""
    out = {}
    for m in re.finditer(r"\\(?:re|provide)?newcommand\*?\s*(\{\s*\\([A-Za-z]+)\s*\}|\\([A-Za-z]+))\s*(?:\[(\d)\])?\s*(\[[^\]]*\])?", text):
        name, n = m.group(2) or m.group(3), int(m.group(4) or 0)
        body, _ = braced(text, m.end())
        if body is not None and not m.group(5):
            out[name] = (n, body)
    for m in re.finditer(r"\\def\s*\\([A-Za-z]+)((?:#\d)*)\s*(?=\{)", text):
        body, _ = braced(text, m.end())
        if body is not None:
            out[m.group(1)] = (len(m.group(2)) // 2, body)
    for m in re.finditer(r"\\DeclareMathOperator(\*?)\s*\{\s*\\([A-Za-z]+)\s*\}", text):
        body, _ = braced(text, m.end())
        if body is not None:
            out[m.group(2)] = (0, "\\operatorname%s{%s}" % (m.group(1), body))
    return {k: v for k, v in out.items() if "@" not in v[1] and k not in SECTIONING}  # class internals stay as they are


SECTIONING = {"section", "subsection", "subsubsection", "paragraph", "chapter", "caption", "title", "author", "maketitle",
              "cite", "ref", "label", "footnote", "emph", "textbf", "textit", "item"}


def expand(tex, defs, passes=6, limit=20000):
    if not defs:
        return tex
    rx = re.compile(r"\\(%s)(?![A-Za-z])" % "|".join(sorted(map(re.escape, defs), key=len, reverse=True)))
    for _ in range(passes):
        out, i, changed = [], 0, False
        for m in rx.finditer(tex):
            if m.start() < i:
                continue
            n, body = defs[m.group(1)]
            j, args = m.end(), []
            for _k in range(n):
                a, j2 = braced(tex, j)
                if a is None:  # a single-token argument: \cmd x
                    mm = re.match(r"\s*(\\[A-Za-z]+|.)", tex[j:])
                    a, j2 = (mm.group(1), j + mm.end()) if mm else ("", j)
                args.append(a)
                j = j2
            for k, a in enumerate(args, 1):
                body = body.replace("#%d" % k, a)
            out += [tex[i:m.start()], "{" + body + "}" if n else body]
            i, changed = j, True
        tex = "".join(out) + tex[i:]
        if not changed:
            break
    return tex[:limit]


def plain(t):
    """Readable text of the sentence before an equation: citations dropped, simple commands unwrapped."""
    t = re.sub(r"\\(?:cite[a-z]*|label)\s*(\[[^\]]*\])?\{[^}]*\}", "", t)
    t = re.sub(r"\\(?:eq)?ref\{[^}]*\}", "(…)", t)
    t = re.sub(r"\\(?:sub)*(?:section|paragraph)\*?\{([^}]*)\}", r"\1.", t)
    t = re.sub(r"\\(?:emph|textit|textbf|text|mathrm|textrm)\{([^}]*)\}", r"\1", t)
    t = re.sub(r"\\(?:begin|end)\{[^}]*\}|\\(?:item|noindent|par|medskip|bigskip|smallskip|newline)\b|\\\\", " ", t)
    t = re.sub(r"~", " ", t)
    # outside $...$, leftover commands and braces ({\allowdisplaybreaks, \centering) are layout, not words
    t = "".join(x if x.startswith("$") else re.sub(r"\\[A-Za-z@]+\*?|[{}]", " ", x)
                for x in re.split(r"(\$\$.*?\$\$|\$[^$]*\$)", t, flags=re.S))
    return re.sub(r"\s+", " ", t).strip()


def extract(text):
    """[(latex for display, label, context)] for the paper's display equations, in order."""
    defs = macros(text)
    # shortcuts such as \be ... \ee or \qq for \begin{equation} / \begin{eqnarray}: put the real environment in place
    envs = {k: v for k, v in defs.items() if v[0] == 0 and re.search(r"\\(?:begin|end)\s*\{", v[1])}
    text = expand(text, envs, passes=2, limit=len(text) * 2)
    defs = {k: v for k, v in defs.items() if k not in envs}
    body = text
    b = text.find("\\begin{document}")
    if b >= 0:
        body = text[b:]
        e = body.find("\\end{document}")
        body = body[:e] if e > 0 else body
    found = []
    env_rx = "|".join(re.escape(e) for e in ENVS)
    for m in re.finditer(r"\\begin\{(%s)\}(.*?)\\end\{\1\}" % env_rx, body, re.S):
        found.append((m.start(), m.end(), m.group(1), m.group(2)))
    for m in re.finditer(r"\\\[(.*?)\\\]|(?<!\\)\$\$(.*?)\$\$", body, re.S):
        found.append((m.start(), m.end(), "", m.group(1) if m.group(1) is not None else m.group(2)))
    found.sort()
    kept, last = [], -1
    for f in found:
        if f[0] >= last:  # not inside one already taken
            kept.append(f)
            last = f[1]
    # the text with each equation replaced by "(eq. n)", so the sentence before one does not quote the last
    pieces, starts, pos = [], [], 0
    for n, (start, end, _e, _i) in enumerate(kept, 1):
        pieces.append(body[pos:start])
        starts.append(sum(map(len, pieces)))
        pieces.append(" (eq. %d) " % n)
        pos = end
    masked = "".join(pieces)
    out = []
    for (start, end, env, inner), mstart in zip(kept, starts):
        labels = re.findall(r"\\label\{([^}]*)\}", inner)
        tex = re.sub(r"\\label\{[^}]*\}|\\nonumber\b|\\notag\b|\\tag\*?\{[^}]*\}", "", inner).strip()
        if env.startswith("alignat"):
            n, after = braced(tex, 0)
            tex = "\\begin{alignedat}{%s}%s\\end{alignedat}" % (n or "2", tex[after:] if n is not None else tex)
        elif env in MULTI:
            if env.startswith("eqnarray"):
                tex = re.sub(r"&\s*(=|<|>|\\[a-z]+)\s*&", r"&\1", tex)
            tex = "\\begin{%s}%s\\end{%s}" % (MULTI[env], tex, MULTI[env])
        tex = expand(tex, defs).replace("\\ensuremath", "").replace("\\xspace", "")
        if not re.sub(r"\s|\\\\|&", "", tex):
            continue
        before = plain(expand(masked[max(0, mstart - 600):mstart], defs, limit=4000))
        s = re.split(r"(?<=[.!?:])\s+(?=[A-Z\\$])", before)
        ctx = s[-1] if s else before
        if len(ctx) < 80 and len(s) > 1:  # "Namely," alone says nothing: take the sentence before too
            ctx = s[-2] + " " + ctx
        if len(ctx) > 300:  # cut at a word, not inside one
            ctx = "…" + ctx[-300:].split(" ", 1)[-1]
        out.append((tex.strip(), labels[0] if labels else "", ctx))
        if len(out) >= MAX_EQS:
            break
    return out


# ---------------------------------------------------------------- comparing equations
SYN = {"\\dfrac": "\\frac", "\\tfrac": "\\frac", "\\le": "\\leq", "\\ge": "\\geq", "\\ne": "\\neq", "\\to": "\\rightarrow",
       "\\varepsilon": "\\epsilon", "\\varphi": "\\phi", "\\vartheta": "\\theta", "\\varrho": "\\rho", "\\leqslant": "\\leq",
       "\\geqslant": "\\geq", "\\over": "\\frac", "\\lbrack": "[", "\\rbrack": "]", "\\{": "{", "\\}": "}", "\\lvert": "|",
       "\\rvert": "|", "\\vert": "|", "\\langle": "<", "\\rangle": ">", "\\ln": "\\log"}
DROP = re.compile(r"\\(?:label|tag|eqref|ref|text|textrm|mbox|textnormal|hspace|vspace)\*?\{[^}]*\}|\\[,;:!> ]|"
                  r"\\(?:begin|end)\{[a-z*]+\}(?:\{\d\})?|\\(?:nonumber|notag|displaystyle|textstyle|scriptstyle|left|right|"
                  r"[bB]igg?[lr]?|middle|quad|qquad|limits|nolimits|mathrm|mathbf|mathit|mathsf|mathbb|boldsymbol|bm|vec|"
                  r"operatorname\*?|rm|bf|it|cal|phantom)(?![A-Za-z])|&|\\\\|~")
TOKEN = re.compile(r"\\[A-Za-z]+|\\.|[A-Za-z]|\d+(?:\.\d+)?|[^\s{}]")


def tokens(tex):
    toks = []
    for t in TOKEN.findall(DROP.sub(" ", tex)):
        t = SYN.get(t, t)
        toks += ["\\partial", "_", "t"] if t == "\\dot" else [t]  # \dot\phi and \partial_t\phi are the same thing
    while toks and toks[-1] in (",", ".", ";"):
        toks.pop()
    return toks


def rows(tex):
    """The equation's lines (an aligned derivation compares line by line), each as tokens; short lines go."""
    lines = [tokens(x) for x in re.split(r"\\\\(?:\[[^\]]*\])?", tex) if x.strip()]
    long = [x for x in lines if len(x) >= MIN_TOKENS]
    if long:
        return long
    whole = tokens(tex)
    return [whole] if len(whole) >= MIN_TOKENS else []


def features(toks):
    """Single tokens, pairs and triples: triples carry the structure (a term such as "\\lambda ( \\nabla \\phi ) ^ 2")."""
    c = Counter(toks)
    c.update(" ".join(toks[i:i + 2]) for i in range(len(toks) - 1))
    c.update(" ".join(toks[i:i + 3]) for i in range(len(toks) - 2))
    return c


class Index:
    """All equations of the library, with an inverted index of their pieces, for fast look-ups.
    Similarity of two equations: the best pair of their lines, by the weighted share of pieces they have in common
    (Dice), each piece weighted by how rare it is across the library. Calibrated on related papers (Active Model B
    and B+: 0.45 to 0.52 for the modified equations, 0.25 to 0.3 for shared terms) against unrelated ones (under 0.23)."""

    def __init__(self, items):
        self.eqs = {}
        df = Counter()
        for r in items:
            rs = json.loads(r["tokens"] or "[]")
            if not rs or not isinstance(rs[0], list):
                continue
            fs = [features(x) for x in rs]
            union = set().union(*fs)
            self.eqs[r["id"]] = (r["paper_id"], rs, fs, union)
            df.update(union)
        n = max(len(self.eqs), 1)
        self.n = n
        self.idf = {t: math.log(1 + n / c) for t, c in df.items()}
        cap = max(25, n // 5)  # pieces in a fifth of all equations say nothing alone
        self.inv = {}
        for eid, (_, _, _, union) in self.eqs.items():
            for t in union:
                if df[t] <= cap:
                    self.inv.setdefault(t, []).append(eid)

    def w(self, t):
        return self.idf.get(t, math.log(1 + self.n))

    def dice(self, fa, fb):
        num = sum(min(fa[t], fb[t]) * self.w(t) for t in fa.keys() & fb.keys())
        den = sum(c * self.w(t) for t, c in fa.items()) + sum(c * self.w(t) for t, c in fb.items())
        return 2 * num / den if den else 0.0

    def sim(self, fs_a, fs_b):
        return max((self.dice(a, b) for a in fs_a for b in fs_b), default=0.0)

    def related(self, rs, skip_paper=None):
        """[(eq id, similarity)] for an equation's lines, best first."""
        if not rs:
            return []
        fs = [features(x) for x in rs]
        acc = Counter()
        for t in set().union(*fs):
            for eid in self.inv.get(t, ()):
                acc[eid] += self.w(t)
        out = []
        for eid, _ in acc.most_common(80):
            if self.eqs[eid][0] == skip_paper:
                continue
            s = self.sim(fs, self.eqs[eid][2])
            if s >= SHOW:
                out.append((eid, s))
        return sorted(out, key=lambda x: -x[1])


def index(con):
    key = tuple(con.execute("SELECT COUNT(*), MAX(fetched) FROM eq_papers").fetchone())
    if _CACHE["key"] != key:
        _CACHE["index"] = Index(con.execute("SELECT id, paper_id, tokens FROM eq_items").fetchall())
        _CACHE["key"] = key
    return _CACHE["index"]


STRUCT = {"\\frac", "\\sqrt", "\\mathcal", "\\mathscr", "\\mathfrak", "\\hat", "\\tilde", "\\bar", "\\overline",
          "\\underline", "\\underbrace", "\\overbrace", "\\ddot", "\\widehat", "\\widetilde", "\\binom", "\\cdots",
          "\\ldots", "\\dots"}


def differs(a, b):
    """What the other equation has that this one lacks, and the reverse: symbols and commands only."""
    keep = lambda t: (t.startswith("\\") and t not in STRUCT) or t.isalnum()
    a, b = [t for r in a for t in r], [t for r in b for t in r]
    ca, cb = Counter(t for t in a if keep(t)), Counter(t for t in b if keep(t))
    return list((cb - ca).keys())[:10], list((ca - cb).keys())[:10]


def kind_of(s):
    return "same" if s >= 0.85 else "close" if s >= 0.4 else "part"


# ---------------------------------------------------------------- reading papers and answering the page
def read(con, pid, now):
    """Fetch and store one paper's equations. Returns its status."""
    p = con.execute("SELECT id,url FROM papers WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ValueError("No such paper.")
    aid = arxiv_id(dict(p))
    status, err, eqs = "ok", "", []
    if not aid:
        status = "not-arxiv"
    else:
        try:
            files = fetch_source(aid)
            if not files:
                status = "no-source"
            else:
                eqs = extract(assemble(files))
        except Exception as e:  # network, a broken archive: try again later
            status, err = "error", str(e)[:200]
    con.execute("DELETE FROM eq_items WHERE paper_id=?", (pid,))
    for n, (tex, label, ctx) in enumerate(eqs, 1):
        con.execute("INSERT INTO eq_items VALUES(?,?,?,?,?,?,?)",
                    ("%s#%d" % (pid, n), pid, n, tex, label, ctx, json.dumps(rows(tex))))
    con.execute("INSERT OR REPLACE INTO eq_papers VALUES(?,?,?,?,?)", (pid, now(), status, len(eqs), err))
    con.commit()
    return status


def pending(con):
    papers = library_papers(con)
    done = {r[0] for r in con.execute("SELECT paper_id FROM eq_papers WHERE status!='error'")}
    return [pid for pid, p in papers.items() if pid not in done and arxiv_id(p)]


def read_all(db, now, limit=None):
    """Background job: read every library paper on arXiv not read yet, one every three seconds (arXiv's request)."""
    if JOB["running"]:
        return
    JOB.update(running=True, done=0, total=0, error="", current="")

    def run():
        con = db()
        try:
            todo = pending(con)[:limit]
            JOB["total"] = len(todo)
            for pid in todo:
                JOB["current"] = pid
                try:
                    read(con, pid, now)
                except Exception as e:
                    JOB["error"] = str(e)[:200]
                JOB["done"] += 1
                time.sleep(3)
        finally:
            con.close()
            JOB.update(running=False, current="")
    threading.Thread(target=run, daemon=True).start()


def status(con):
    papers = library_papers(con)
    arx = [pid for pid, p in papers.items() if arxiv_id(p)]
    rows = {r["paper_id"]: r for r in con.execute("SELECT * FROM eq_papers")}
    return {"library": len(papers), "arxiv": len(arx), "read": sum(1 for pid in arx if pid in rows and rows[pid]["status"] != "error"),
            "equations": con.execute("SELECT COUNT(*) FROM eq_items").fetchone()[0], "job": dict(JOB)}


def _match_rows(con, ix, toks, this_pid, papers, cites, limit=12):
    out = []
    for eid, s in ix.related(toks, skip_paper=this_pid)[:limit * 3]:
        pid = ix.eqs[eid][0]
        p = papers.get(pid)
        if not p:
            continue
        r = con.execute("SELECT * FROM eq_items WHERE id=?", (eid,)).fetchone()
        adds, drops = differs(toks, ix.eqs[eid][1])
        row = {"eq": eid, "n": r["n"], "latex": r["latex"], "label": r["label"], "context": r["context"],
               "sim": round(s, 2), "kind": kind_of(s), "adds": adds, "drops": drops,
               "paper": {k: p[k] for k in ("id", "title", "authors", "year", "url")}, "date": list(when(p))}
        if this_pid:
            here = when(papers[this_pid]) if this_pid in papers else (9999, 0)
            there = when(p)
            row["when"] = "same" if here == there or (0 in (here[1], there[1]) and here[0] == there[0]) else \
                "earlier" if there < here else "later"
            row["cites"] = "this-cites" if (this_pid, pid) in cites else "cites-this" if (pid, this_pid) in cites else ""
        out.append(row)
        if len(out) >= limit:
            break
    return out


def paper(con, pid):
    """A paper's equations, each with its matches in the other library papers."""
    papers = library_papers(con)
    row = con.execute("SELECT * FROM eq_papers WHERE paper_id=?", (pid,)).fetchone()
    p = con.execute("SELECT id,url FROM papers WHERE id=?", (pid,)).fetchone()
    base = {"status": row["status"] if row else ("unread" if p and arxiv_id(dict(p)) else "not-arxiv"),
            "error": row["error"] if row else "", "summary": status(con)}
    if not row or row["status"] != "ok":
        return dict(base, equations=[])
    ix, cites = index(con), citations(con, papers)
    eqs = []
    for r in con.execute("SELECT * FROM eq_items WHERE paper_id=? ORDER BY n", (pid,)):
        toks = json.loads(r["tokens"] or "[]")
        rel = _match_rows(con, ix, toks, pid, papers, cites)
        strong = [x for x in rel if x["kind"] != "part"]
        earlier = sorted((x for x in strong if x["when"] == "earlier"), key=lambda x: x["date"])
        eqs.append({"id": r["id"], "n": r["n"], "latex": r["latex"], "label": r["label"], "context": r["context"],
                    "short": not toks, "related": rel,
                    "earliest": earlier[0]["paper"]["id"] if earlier else ""})
    return dict(base, equations=eqs)


def match(con, latex):
    """Library equations like a LaTeX equation typed or saved elsewhere (the Equations page)."""
    papers = library_papers(con)
    from equations import strip_delims
    toks = rows(strip_delims(latex)[0])
    return {"too_short": not toks, "related": _match_rows(con, index(con), toks, None, papers, set(), 10),
            "summary": status(con)}
