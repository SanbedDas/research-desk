"""References for Write without having to know BibTeX: read .bib, RIS (Zotero, Mendeley, EndNote, journals) and CSL JSON
exports into plain entries, write them back as BibTeX, and fetch references from Zotero (the desktop app's local API,
or zotero.org with the user's own API key, kept in the system keychain).

An entry is {"key", "type", "fields": {...}} with BibTeX field names (author is "Last, First and Last, First")."""
import json
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import platforms

TYPES = ["article", "book", "inbook", "incollection", "inproceedings", "phdthesis", "mastersthesis", "techreport",
         "misc", "online", "unpublished"]
FIELD_ORDER = ["author", "editor", "title", "journal", "booktitle", "publisher", "school", "institution", "year", "month",
               "volume", "number", "pages", "edition", "address", "doi", "eprint", "archiveprefix", "isbn", "issn", "url",
               "note", "abstract", "keywords"]


# ---------------------------------------------------------------- BibTeX
def _read_value(text, i):
    """Read one BibTeX field value starting at text[i]; return (value, next index)."""
    n = len(text)
    parts = []
    while i < n:
        while i < n and text[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        c = text[i]
        if c == "{":
            depth, j = 1, i + 1
            while j < n and depth:
                depth += {"{": 1, "}": -1}.get(text[j], 0) if text[j - 1] != "\\" else 0
                j += 1
            parts.append(text[i + 1:j - 1])
            i = j
        elif c == '"':
            j, depth = i + 1, 0
            while j < n and not (text[j] == '"' and depth == 0 and text[j - 1] != "\\"):
                depth += {"{": 1, "}": -1}.get(text[j], 0)
                j += 1
            parts.append(text[i + 1:j])
            i = j + 1
        else:
            m = re.match(r"[^,#}\s]+", text[i:])
            parts.append(m.group(0) if m else "")
            i += len(m.group(0)) if m else 1
        while i < n and text[i] in " \t\r\n":
            i += 1
        if i < n and text[i] == "#":  # concatenation
            i += 1
            continue
        break
    return "".join(parts), i


def parse_bibtex(text):
    out = []
    for m in re.finditer(r"@\s*(\w+)\s*[{(]", text or ""):
        typ = m.group(1).lower()
        if typ in ("comment", "string", "preamble"):
            continue
        i = m.end()
        km = re.match(r"\s*([^,\s{}()]+)\s*,", text[i:])
        if not km:
            continue
        key, i = km.group(1), i + km.end()
        fields = {}
        while i < len(text):
            fm = re.match(r"\s*([A-Za-z][\w:.+-]*)\s*=\s*", text[i:])
            if not fm:
                break
            name, i = fm.group(1).lower(), i + fm.end()
            value, i = _read_value(text, i)
            fields[name] = " ".join(value.split())
            sep = re.match(r"\s*,?", text[i:])
            i += sep.end()
            if re.match(r"\s*[})]", text[i:]):
                break
        out.append({"key": key, "type": typ, "fields": fields, "start": m.start()})
    return out


def _brace(v):
    v = str(v)
    depth = 0
    for ch in v:  # unbalanced braces would break the file: drop them
        depth += {"{": 1, "}": -1}.get(ch, 0)
        if depth < 0:
            break
    if depth:
        v = v.replace("{", "").replace("}", "")
    return v


def to_bibtex(e):
    f = e.get("fields") or {}
    names = sorted(f, key=lambda k: (FIELD_ORDER.index(k) if k in FIELD_ORDER else 99, k))
    body = ",\n".join("  %s = {%s}" % (k, _brace(f[k])) for k in names if str(f[k]).strip())
    return "@%s{%s,\n%s\n}" % (e.get("type") or "misc", e["key"], body)


def make_key(e, used=()):
    f = e.get("fields") or {}
    first = (f.get("author") or f.get("editor") or "").split(" and ")[0]
    last = first.split(",")[0] if "," in first else (first.split() or ["anon"])[-1]
    last = re.sub(r"[^A-Za-z]", "", unicodedata.normalize("NFKD", last).encode("ascii", "ignore").decode()) or "anon"
    word = next((w for w in re.findall(r"[A-Za-z]+", f.get("title") or "") if len(w) > 3
                 and w.lower() not in {"with", "from", "that", "this", "into", "their", "using", "about"}), "")
    base = (last + (re.search(r"\d{4}", f.get("year") or "") or [""])[0] + word).lower() or "ref"
    key, n = base, 1
    used = set(k.lower() for k in used)
    while key.lower() in used:
        n += 1
        key = base + chr(96 + n) if n < 27 else "%s%d" % (base, n)
    return key


def _names(lst):
    """[(last, first)] -> 'Last, First and …'"""
    # an organisation ("Planck Collaboration") goes in braces so BibTeX keeps it whole
    return " and ".join(("%s, %s" % (l, f) if f else ("{%s}" % l if " " in l.strip() and not l.startswith("{") else l))
                        for l, f in lst if l or f)


def display(e):
    """What the References panel shows: authors, title, where, year, DOI."""
    f = e.get("fields") or {}
    authors = []
    for a in re.split(r"\s+and\s+", f.get("author") or f.get("editor") or ""):
        a = a.strip()
        if a.startswith("{") and a.endswith("}"):
            authors.append(a[1:-1])
        elif a:
            authors.append(a.split(",")[0].strip("{} ") if "," in a else a.split()[-1].strip("{}"))
    au = authors[0] + (" et al." if len(authors) > 2 else (" and " + authors[1] if len(authors) == 2 else "")) if authors else ""
    clean = lambda s: re.sub(r"[{}]", "", s or "").replace("\\&", "&")
    return {"key": e["key"], "type": e.get("type"), "authors": au, "title": clean(f.get("title")),
            "where": clean(f.get("journal") or f.get("booktitle") or f.get("publisher") or f.get("school") or
                           ("arXiv:" + f["eprint"] if f.get("eprint") else "")),
            "year": f.get("year", ""), "doi": f.get("doi", ""), "url": f.get("url", ""), "fields": f}


# ---------------------------------------------------------------- RIS
RIS_TYPES = {"JOUR": "article", "JFULL": "article", "MGZN": "article", "NEWS": "article", "EJOUR": "article",
             "BOOK": "book", "EBOOK": "book", "CHAP": "incollection", "ECHAP": "incollection", "CONF": "inproceedings",
             "CPAPER": "inproceedings", "THES": "phdthesis", "RPRT": "techreport", "UNPB": "unpublished",
             "ELEC": "online", "WEB": "online", "GEN": "misc"}


def parse_ris(text):
    out, cur = [], None
    for line in (text or "").splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])  -\s?(.*)$", line.rstrip())
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur = {"type": RIS_TYPES.get(val, "misc"), "authors": [], "editors": [], "f": {}, "kw": []}
        elif cur is None:
            continue
        elif tag == "ER":
            out.append(_ris_entry(cur))
            cur = None
        elif tag in ("AU", "A1"):
            cur["authors"].append(val)
        elif tag in ("A2", "ED"):
            cur["editors"].append(val)
        elif tag == "KW":
            cur["kw"].append(val)
        else:
            cur["f"].setdefault(tag, val)
    if cur:
        out.append(_ris_entry(cur))
    return out


def _ris_entry(c):
    f, typ = c["f"], c["type"]
    split = lambda a: tuple(x.strip() for x in a.split(",", 1)) if "," in a else ((a.split() or [""])[-1], " ".join(a.split()[:-1]))
    fields = {"author": _names(split(a) for a in c["authors"]), "editor": _names(split(a) for a in c["editors"]),
              "title": f.get("TI") or f.get("T1") or f.get("CT") or "",
              "year": (re.search(r"\d{4}", f.get("PY") or f.get("Y1") or f.get("DA") or "") or [""])[0],
              "volume": f.get("VL", ""), "number": f.get("IS", ""), "doi": re.sub(r"^https?://(dx\.)?doi\.org/", "", f.get("DO", "")),
              "url": f.get("UR", ""), "abstract": f.get("AB") or f.get("N2") or "", "publisher": f.get("PB", ""),
              "address": f.get("CY", ""), "keywords": ", ".join(c["kw"])}
    sp, ep = f.get("SP", ""), f.get("EP", "")
    fields["pages"] = sp + ("--" + ep if ep and ep != sp else "")
    venue = f.get("JO") or f.get("JF") or f.get("T2") or f.get("JA") or f.get("J2") or ""
    if typ in ("incollection", "inproceedings"):
        fields["booktitle"] = f.get("T2") or f.get("BT") or venue
    elif typ == "article":
        fields["journal"] = venue
    if typ in ("book", "incollection") and f.get("SN"):
        fields["isbn"] = f["SN"]
    if typ == "phdthesis":
        fields["school"] = f.get("PB", "")
    return {"type": typ, "fields": {k: v for k, v in fields.items() if v}}


# ---------------------------------------------------------------- CSL JSON (Zotero / Mendeley "CSL JSON" export)
CSL_TYPES = {"article-journal": "article", "article-magazine": "article", "article-newspaper": "article", "article": "article",
             "book": "book", "chapter": "incollection", "paper-conference": "inproceedings", "thesis": "phdthesis",
             "report": "techreport", "webpage": "online", "post-weblog": "online", "manuscript": "unpublished"}


def parse_csl(data):
    items = data if isinstance(data, list) else data.get("items", []) if isinstance(data, dict) else []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        typ = CSL_TYPES.get(it.get("type"), "misc")
        nm = lambda lst: _names(((p.get("family") or p.get("literal") or ""), p.get("given") or "") for p in lst or [])
        issued = ((it.get("issued") or {}).get("date-parts") or [[None]])[0]
        f = {"author": nm(it.get("author")), "editor": nm(it.get("editor")), "title": it.get("title", ""),
             "year": str(issued[0] or "") if issued else "", "volume": str(it.get("volume", "")), "number": str(it.get("issue", "")),
             "pages": str(it.get("page", "")).replace("-", "--"), "doi": it.get("DOI", ""), "url": it.get("URL", ""),
             "publisher": it.get("publisher", ""), "abstract": it.get("abstract", ""), "isbn": it.get("ISBN", "")}
        venue = it.get("container-title", "")
        f["booktitle" if typ in ("incollection", "inproceedings") else "journal" if typ == "article" else "note"] = venue
        key = it.get("citation-key") or it.get("id")
        key = key if isinstance(key, str) and re.fullmatch(r"[\w:.-]{2,60}", key) and not re.fullmatch(r"(ITEM-)?\d+", key) else None
        out.append({"type": typ, "fields": {k: v for k, v in f.items() if v}, "key": key})
    return out


def parse_any(text, name=""):
    """Entries from a .bib, .ris or CSL .json export, whichever it is."""
    t = (text or "").lstrip("\ufeff")
    low = name.lower()
    if low.endswith(".json") or t.lstrip().startswith(("[", "{")):
        try:
            return parse_csl(json.loads(t))
        except ValueError:
            pass
    if low.endswith((".ris", ".txt")) or re.search(r"^TY  - ", t, re.M):
        got = parse_ris(t)
        if got:
            return got
    got = parse_bibtex(t)
    if got:
        return got
    raise ValueError("No references found. Export them from Zotero or Mendeley as BibTeX (.bib), RIS (.ris) or CSL JSON.")


# ---------------------------------------------------------------- the project's .bib files
def project_entries(d, bibs, read):
    out = []
    for b in bibs:
        try:
            text = read(b)
        except OSError:
            continue
        for e in parse_bibtex(text):
            out.append(dict(display(e), bib=b))
    return out


def merge(existing, new):
    """Give each new entry a free key; skip the ones already there (same key and title, or same DOI)."""
    keys = set(e["key"].lower() for e in existing)
    dois = set((e.get("fields") or {}).get("doi", "").lower() for e in existing) - {""}
    titles = set(re.sub(r"\W", "", (e.get("fields") or {}).get("title", "").lower()) for e in existing) - {""}
    added, skipped = [], []
    for e in new:
        f = e.get("fields") or {}
        doi, title = f.get("doi", "").lower(), re.sub(r"\W", "", f.get("title", "").lower())
        if (doi and doi in dois) or (title and title in titles):
            skipped.append(f.get("title") or e.get("key") or "")
            continue
        key = e.get("key")
        if not key or key.lower() in keys or not re.fullmatch(r"[\w:.+/-]+", key):
            key = make_key(e, keys)
        e = {"key": key, "type": e.get("type") or "misc", "fields": f}
        keys.add(key.lower())
        dois.add(doi)
        titles.add(title)
        added.append(e)
    return added, skipped


def entry_span(text, key):
    """(start, end) of the entry with this key in a .bib text, or None."""
    m = re.search(r"@\s*\w+\s*([{(])\s*%s\s*," % re.escape(key), text)
    if not m:
        return None
    opener = m.group(1)
    closer = "}" if opener == "{" else ")"
    depth = 0
    for j in range(m.start(1), len(text)):
        depth += 1 if text[j] == opener else -1 if text[j] == closer else 0
        if depth == 0:
            end = j + 1
            while end < len(text) and text[end] in "\r\n":
                end += 1
            return m.start(), end
    return m.start(), len(text)


def bib_setup(tex):
    """What the main .tex does about a bibliography: style, files, and whether it uses biblatex."""
    body = re.sub(r"(?<!\\)%.*", "", tex or "")
    style = (re.search(r"\\bibliographystyle\{([^}]*)\}", body) or [None, ""])[1]
    files = (re.search(r"\\bibliography\{([^}]*)\}", body) or [None, ""])[1]
    biblatex = bool(re.search(r"\\usepackage(\[[^\]]*\])?\{biblatex\}", body))
    res = re.findall(r"\\addbibresource(?:\[[^\]]*\])?\{([^}]*)\}", body)
    manual = "\\begin{thebibliography}" in body
    return {"style": style, "files": [f.strip() for f in files.split(",") if f.strip()] if files else res, "biblatex": biblatex,
            "manual": manual, "ready": bool(files or res or manual)}


STYLES = [("unsrt", "Numbered, in order of citation"), ("plain", "Numbered, sorted by author"),
          ("abbrv", "Numbered, abbreviated names"), ("alpha", "Labels like [Smi20]"),
          ("apsrev4-2", "Physical Review (REVTeX)"), ("naturemag", "Nature"), ("achemso", "ACS journals"),
          ("ieeetr", "IEEE"), ("elsarticle-num", "Elsevier, numbered"), ("unsrtnat", "Numbered, in order (natbib)"),
          ("plainnat", "Author–year (natbib)"),
          ("apalike", "Author–year, APA-like")]


def natbib_style(tex, style):
    """natbib needs its own versions of the classic styles (plainnat, unsrtnat, abbrvnat)."""
    if style in ("plain", "unsrt", "abbrv") and re.search(r"\\usepackage(\[[^\]]*\])?\{[^}]*natbib", tex or ""):
        return style + "nat"
    return style


def add_bibliography(tex, bib="references", style="unsrt"):
    """Put \\bibliographystyle and \\bibliography before \\end{document}."""
    if not re.fullmatch(r"[\w.-]+", style or "") or not re.fullmatch(r"[\w./-]+", bib or ""):
        raise ValueError("Bad style or file name.")
    block = "\\bibliographystyle{%s}\n\\bibliography{%s}\n" % (style, re.sub(r"\.bib$", "", bib))
    if "\\end{document}" not in tex:
        return tex.rstrip("\n") + "\n\n" + block
    i = tex.rindex("\\end{document}")
    return tex[:i].rstrip("\n") + "\n\n" + block + "\n" + tex[i:]


def set_style(tex, style):
    if not re.fullmatch(r"[\w.-]+", style or ""):
        raise ValueError("Bad style name.")
    if re.search(r"\\bibliographystyle\{[^}]*\}", tex):
        return re.sub(r"\\bibliographystyle\{[^}]*\}", lambda m: "\\bibliographystyle{%s}" % style, tex, count=1)
    return re.sub(r"(\\bibliography\{)", lambda m: "\\bibliographystyle{%s}\n%s" % (style, m.group(1)), tex, count=1)


# Typst: the same .bib files, read by #bibliography("references.bib", style: "...") with its own built-in styles
TYPST_STYLES = [("ieee", "IEEE, numbered"), ("american-physics-society", "Physical Review (APS)"), ("nature", "Nature"),
                ("american-chemical-society", "ACS journals"), ("nlm-citation-sequence", "Vancouver (NLM), numbered"),
                ("elsevier-vancouver", "Elsevier, numbered"), ("apa", "APA, author–year"),
                ("chicago-author-date", "Chicago, author–year"), ("elsevier-harvard", "Elsevier Harvard, author–year"),
                ("springer-basic-author-date", "Springer, author–year"), ("mla", "MLA")]
TYPST_BIB = re.compile(r'#bibliography\(\s*(\(?[^)]*?)(?:,\s*style:\s*"([^"]*)")?\s*\)')


def typst_bib_setup(typ):
    """What the main .typ does about a bibliography: its files and style."""
    body = re.sub(r"(?m)//.*$", "", typ or "")
    m = TYPST_BIB.search(body)
    files = re.findall(r'"([^"]+\.(?:bib|ya?ml))"', m.group(1)) if m else []
    return {"style": (m.group(2) or "") if m else "", "files": files, "biblatex": False, "manual": False,
            "ready": bool(m), "typst": True}


def typst_set_bibliography(typ, bib="references.bib", style="ieee"):
    """Add #bibliography(...) at the end of the main .typ, or change the style of the one there."""
    if not re.fullmatch(r"[\w-]+", style or "") or not re.fullmatch(r"[\w./-]+", bib or ""):
        raise ValueError("Bad style or file name.")
    bib = bib if bib.endswith((".bib", ".yml", ".yaml")) else bib + ".bib"
    m = TYPST_BIB.search(typ)
    if m:
        return typ[:m.start()] + '#bibliography(%s, style: "%s")' % (m.group(1).strip().rstrip(","), style) + typ[m.end():]
    return typ.rstrip("\n") + '\n\n#bibliography("%s", style: "%s")\n' % (bib, style)


# ---------------------------------------------------------------- Zotero
ZOTERO_LOCAL = os.environ.get("ZOTERO_LOCAL_URL", "http://127.0.0.1:23119/api")
ZOTERO_WEB = "https://api.zotero.org"
KEY_SERVICE = "research-desk-zotero"


def _zget(url, key=None, timeout=12):
    req = urllib.request.Request(url, headers=dict({"Zotero-API-Version": "3", "User-Agent": "ResearchDesk"},
                                                   **({"Zotero-API-Key": key} if key else {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"null"), dict(r.headers)


def _keychain_get():
    try:
        if platforms.IS_MAC:
            import subprocess
            r = subprocess.run(["security", "find-generic-password", "-s", KEY_SERVICE, "-a", "research-desk", "-w"],
                               capture_output=True, text=True, timeout=10)
            return r.stdout.strip() if r.returncode == 0 else ""
        import keyring
        return keyring.get_password(KEY_SERVICE, "research-desk") or ""
    except Exception:
        return ""


def _keychain_set(key):
    if platforms.IS_MAC:
        import subprocess
        line = 'add-generic-password -U -s "%s" -a "research-desk" -w "%s"\n' % (KEY_SERVICE, key)
        r = subprocess.run(["security", "-i"], input=line, capture_output=True, text=True, timeout=20)
        if r.returncode != 0 or "error" in (r.stderr or "").lower():
            raise ValueError("Could not save the key in the Keychain.")
        return
    try:
        import keyring
        keyring.set_password(KEY_SERVICE, "research-desk", key)
    except Exception:
        raise ValueError("There is no system keychain here to keep the Zotero key in.")


def _keychain_delete():
    try:
        if platforms.IS_MAC:
            import subprocess
            subprocess.run(["security", "delete-generic-password", "-s", KEY_SERVICE, "-a", "research-desk"],
                           capture_output=True, timeout=10)
        else:
            import keyring
            keyring.delete_password(KEY_SERVICE, "research-desk")
    except Exception:
        pass


def zotero_status(cfg):
    """Is the Zotero app's local API on? Is a zotero.org library connected?"""
    out = {"local": False, "local_error": "", "web": bool(cfg.get("zotero_user")), "user": cfg.get("zotero_user") or ""}
    try:
        _zget(ZOTERO_LOCAL + "/users/0/items/top?limit=1&format=json", timeout=3)
        out["local"] = True
    except urllib.error.HTTPError as e:
        out["local_error"] = "off" if e.code in (403, 404) else "HTTP %d" % e.code
    except Exception:
        out["local_error"] = "closed"
    return out


def _base(cfg, source):
    if source == "local":
        return ZOTERO_LOCAL + "/users/0", None
    user = cfg.get("zotero_user")
    key = _keychain_get()
    if not user or not key:
        raise ValueError("Connect your zotero.org library first.")
    return "%s/users/%s" % (ZOTERO_WEB, urllib.parse.quote(str(user))), key


def zotero_collections(cfg, source):
    base, key = _base(cfg, source)
    data, _ = _zget(base + "/collections?limit=100&format=json", key)
    cols = [{"key": c["key"], "name": (c.get("data") or {}).get("name", ""), "parent": (c.get("data") or {}).get("parentCollection") or ""}
            for c in data or []]
    return sorted(cols, key=lambda c: c["name"].lower())


def zotero_items(cfg, source, q="", collection=""):
    base, key = _base(cfg, source)
    path = "/collections/%s/items/top" % urllib.parse.quote(collection) if collection else "/items/top"
    qs = {"limit": 100, "format": "json", "sort": "dateModified", "direction": "desc"}
    if q:
        qs.update(q=q, qmode="titleCreatorYear")
    data, _ = _zget(base + path + "?" + urllib.parse.urlencode(qs), key)
    out = []
    for it in data or []:
        e = zotero_entry(it.get("data") or {})
        if e:
            out.append(dict(display(dict(e, key=e.get("key") or "")), zkey=it.get("key"), entry=e))
    return out


ZOTERO_TYPES = {"journalArticle": "article", "magazineArticle": "article", "newspaperArticle": "article", "preprint": "misc",
                "book": "book", "bookSection": "incollection", "conferencePaper": "inproceedings", "thesis": "phdthesis",
                "report": "techreport", "webpage": "online", "blogPost": "online", "manuscript": "unpublished"}


def zotero_entry(d):
    """A Zotero item's data as an entry (None for notes and attachments)."""
    t = d.get("itemType")
    if not t or t in ("note", "attachment", "annotation"):
        return None
    typ = ZOTERO_TYPES.get(t, "misc")
    who = lambda kind: _names(((c.get("lastName") or c.get("name") or ""), c.get("firstName") or "")
                              for c in d.get("creators") or [] if c.get("creatorType") == kind)
    f = {"author": who("author"), "editor": who("editor"), "title": d.get("title", ""),
         "year": (re.search(r"\d{4}", d.get("date") or "") or [""])[0], "volume": d.get("volume", ""),
         "number": d.get("issue", ""), "pages": (d.get("pages") or "").replace("-", "--").replace("----", "--"),
         "doi": d.get("DOI", ""), "url": d.get("url", ""), "publisher": d.get("publisher", ""),
         "isbn": d.get("ISBN", ""), "abstract": d.get("abstractNote", ""), "school": d.get("university", "")}
    venue = d.get("publicationTitle") or d.get("bookTitle") or d.get("proceedingsTitle") or d.get("websiteTitle") or ""
    f["booktitle" if typ in ("incollection", "inproceedings") else "journal" if typ == "article" else "note"] = venue
    if t == "preprint":
        f["note"] = d.get("repository") or "Preprint"
        m = re.search(r"arXiv[:\s]*(\d{4}\.\d{4,5})", (d.get("archiveID") or "") + " " + (d.get("url") or ""))
        if m:
            f.update(eprint=m.group(1), archiveprefix="arXiv")
    key = d.get("citationKey") or (re.search(r"Citation Key:\s*(\S+)", d.get("extra") or "") or [None, None])[1]
    return {"type": typ, "fields": {k: v for k, v in f.items() if v}, "key": key}


def zotero_connect(cfg_write, user, key):
    user, key = str(user or "").strip(), str(key or "").strip()
    if not re.fullmatch(r"\d{1,12}", user):
        raise ValueError("Your Zotero user ID is a number, shown at zotero.org/settings/keys.")
    if not re.fullmatch(r"[A-Za-z0-9]{10,64}", key):
        raise ValueError("That does not look like a Zotero API key.")
    try:
        _zget("%s/users/%s/items/top?limit=1&format=json" % (ZOTERO_WEB, user), key)
    except urllib.error.HTTPError as e:
        raise ValueError("Zotero refused the key (HTTP %d). Check the user ID and that the key can read your library." % e.code)
    _keychain_set(key)
    cfg_write({"zotero_user": user})


def zotero_disconnect(cfg_write):
    _keychain_delete()
    cfg_write({"zotero_user": ""})
