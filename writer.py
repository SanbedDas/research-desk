"""LaTeX writing: projects as plain folders in ~/.research-desk/papers, compiled locally with Tectonic (or latexmk when
TeX Live is installed). Also parses compile logs, maps between the source and the PDF with SyncTeX, keeps a version
history of text files, and imports/exports projects as .zip (so projects move to and from other LaTeX editors)."""
import base64
import gzip
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile

import platforms
import storage
import texengines

SCHEMA = """
CREATE TABLE IF NOT EXISTS tex_projects(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, main TEXT DEFAULT 'main.tex', compiler TEXT DEFAULT 'xelatex',
  created TEXT, updated TEXT, compiled TEXT);
CREATE TABLE IF NOT EXISTS tex_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT, path TEXT, at TEXT, text TEXT, size INTEGER);
CREATE INDEX IF NOT EXISTS tex_history_pp ON tex_history(project_id, path, id);
"""
TEXT_EXT = {".tex", ".typ", ".bib", ".cls", ".sty", ".bst", ".bbx", ".cbx", ".txt", ".md", ".csv", ".dat", ".tikz", ".pgf",
            ".latexmkrc", ".def", ".cfg", ".clo", ".ltx", ".dtx", ".ins", ".json", ".yaml", ".yml", ".py", ".m", ".r", ".gp"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
HIDDEN = {".out", ".history", ".git", "__MACOSX", ".DS_Store", ".rdshare"}  # .rdshare: comments and sharing data (sharing.py)
MAX_FILE = 50 * 1024 * 1024
LOCKS, LOCKS_GUARD = {}, threading.Lock()

# Tectonic 0.17.0 release files (MIT licence), with the SHA-256 digests GitHub publishes for them.
TECTONIC_VERSION = "0.17.0"
TECTONIC_ASSETS = {
    ("Darwin", "arm64"): ("aarch64-apple-darwin.tar.gz", "a3f1cac7c5678f01661a92212f58480ae3b0634115d880dbc59e2953ded45667"),
    ("Darwin", "x86_64"): ("x86_64-apple-darwin.tar.gz", "7c90ef5b6ddb1eb1937e4337add5237b79338e4b9676459fa91187d24d6cdf80"),
    ("Linux", "x86_64"): ("x86_64-unknown-linux-musl.tar.gz", "8533d07f9ccbd7a65824b9e0459041bca34af1eb33daba48f59215593753a3b7"),
    ("Linux", "aarch64"): ("aarch64-unknown-linux-musl.tar.gz", "b10954a95404f3ab2328d2fa59a5ebab8e657f893fab096f98be8db7c0c979b8"),
    ("Windows", "AMD64"): ("x86_64-pc-windows-msvc.zip", "f61ce51f0b0ade1015b7de7ef368541c5424e9756ecbd0d7af97d6d48030845f"),
}

# Typst 0.15.1 release files (Apache-2.0 licence), with the SHA-256 digests GitHub publishes for them. A project whose
# main file is a .typ compiles with Typst instead of LaTeX.
TYPST_VERSION = "0.15.1"
TYPST_ASSETS = {
    ("Darwin", "arm64"): ("aarch64-apple-darwin.tar.xz", "48f62ed034aa3a7978309579ac6ca00045e2ef0da73114e8af27cfd8e74dc05a"),
    ("Darwin", "x86_64"): ("x86_64-apple-darwin.tar.xz", "7f9fdd9584866245de9a79e0add8f9236fae6f40a8a45e2c4771ccc14db4e0fa"),
    ("Linux", "x86_64"): ("x86_64-unknown-linux-musl.tar.xz", "a6d077d0a95eed5a2eba715b2dae06be954f624ccbf85758a03f389ded33118c"),
    ("Linux", "aarch64"): ("aarch64-unknown-linux-musl.tar.xz", "5aa8d74a3d906e60ea12a66ac2f37f8eef1b14cbad7182a745e393a10c23dcee"),
    ("Windows", "AMD64"): ("x86_64-pc-windows-msvc.zip", "19ce3551153c2fe7ee9fa2f95208310c8f4d3209fedb699e0333faf8913f6736"),
    ("Windows", "ARM64"): ("aarch64-pc-windows-msvc.zip", "4ab28e1b71ec3184d38d580ab797f499b6770d952b6b19167be5cea5c2662e14"),
}


def is_typst(proj_or_main):
    main = proj_or_main.get("main") if isinstance(proj_or_main, dict) else proj_or_main
    return (main or "").lower().endswith(".typ")


def init(con):
    con.executescript(SCHEMA)
    if "settings" not in [r[1] for r in con.execute("PRAGMA table_info(tex_projects)")]:
        con.execute("ALTER TABLE tex_projects ADD COLUMN settings TEXT DEFAULT '{}'")
    con.commit()


def root(data_dir):
    """Where scratch projects go (and where Write kept projects before 0.58), inside the desk's hidden folder."""
    d = os.path.join(data_dir, "papers")
    os.makedirs(d, exist_ok=True)
    return d


def pdir(data_dir, pid):
    """The project's folder: the one registered for it (in the Write folder, Settings -> Your files), else the old
    place in the desk's hidden folder."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", pid or ""):
        raise ValueError("Bad project id.")
    d = storage.place(data_dir, "write", pid) or os.path.join(data_dir, "papers", pid)
    if not os.path.isdir(d):
        raise ValueError("No such project.")
    return d


def new_dir(data_dir, pid, name):
    """A new, empty folder for a project, named after it, in the Write folder."""
    return storage.new_place(data_dir, "write", pid, name or "Untitled paper")


def rename(con, data_dir, pid, name):
    con.execute("UPDATE tex_projects SET name=? WHERE id=?", (name, pid))
    with lock_for(pid):
        storage.rename_place(data_dir, "write", pid, name)


def safe(base, rel):
    """Absolute path of `rel` inside `base`; refuses anything that would step outside it."""
    rel = (rel or "").replace("\\", "/").strip("/")
    if not rel or any(p in ("", ".", "..") for p in rel.split("/")) or rel.split("/")[0] in HIDDEN:
        raise ValueError("Bad file name: %r" % rel)
    full = os.path.realpath(os.path.join(base, *rel.split("/")))
    if not full.startswith(os.path.realpath(base) + os.sep):
        raise ValueError("Bad file name: %r" % rel)
    return full


def kind_of(name):
    ext = os.path.splitext(name.lower())[1]
    if ext in TEXT_EXT or name in ("latexmkrc", "Makefile", "README"):
        return "text"
    if ext in IMAGE_EXT:
        return "image"
    if ext == ".pdf":
        return "pdf"
    return "other"


# ---------------------------------------------------------------- engines
def engines(cfg, data_dir):
    """Available LaTeX engines: {'tectonic': path, 'latexmk': path} (either may be missing)."""
    exe = ".exe" if platforms.IS_WIN else ""
    found = {}
    cands = [cfg.get("tectonic_bin") or "", os.path.join(data_dir, "bin", "tectonic" + exe), shutil.which("tectonic") or "",
             os.path.expanduser("~/.local/bin/tectonic" + exe), "/opt/homebrew/bin/tectonic", "/usr/local/bin/tectonic"]
    best = None
    for c in cands:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            v = tectonic_version(c)
            if v and (best is None or v > best[1]):
                best = (c, v)
            if c == cfg.get("tectonic_bin"):
                best = (c, v or (0,))
                break
    if best:
        found["tectonic"] = best[0]
        found["tectonic_version"] = ".".join(map(str, best[1]))
    lm = cfg.get("latexmk_bin") or shutil.which("latexmk") or next(
        (p for p in ("/Library/TeX/texbin/latexmk", "/usr/bin/latexmk", "/usr/local/bin/latexmk") if os.path.isfile(p)), None)
    if lm:
        found["latexmk"] = lm
    ty = typst_bin(cfg, data_dir)
    if ty:
        found["typst"], found["typst_version"] = ty, ".".join(map(str, tectonic_version(ty) or ()))
    return found


def typst_bin(cfg, data_dir):
    """The Typst compiler: the one set in config ("typst_bin"), the one Research Desk installed, or one on the PATH."""
    exe = ".exe" if platforms.IS_WIN else ""
    for c in (cfg.get("typst_bin") or "", os.path.join(data_dir, "bin", "typst" + exe), shutil.which("typst") or "",
              os.path.expanduser("~/.cargo/bin/typst" + exe), "/opt/homebrew/bin/typst", "/usr/local/bin/typst"):
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


_VERSIONS = {}


def tectonic_version(path):
    if path not in _VERSIONS:
        try:
            out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=20,
                                 creationflags=platforms.NO_WINDOW).stdout
            m = re.search(r"(\d+)\.(\d+)\.(\d+)", out)
            _VERSIONS[path] = tuple(int(x) for x in m.groups()) if m else None
        except (OSError, subprocess.SubprocessError):
            _VERSIONS[path] = None
    return _VERSIONS[path]


def install_tectonic(data_dir):
    """Download the pinned Tectonic release for this computer into ~/.research-desk/bin, checking its SHA-256."""
    key = (platform.system(), platform.machine())
    if key not in TECTONIC_ASSETS:
        raise ValueError("No Tectonic build for %s %s; install it yourself (https://tectonic-typesetting.github.io)." % key)
    asset, digest = TECTONIC_ASSETS[key]
    url = ("https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%%40%s/tectonic-%s-%s"
           % (TECTONIC_VERSION, TECTONIC_VERSION, asset))
    return _install_binary(data_dir, url, asset, digest, "tectonic")


def install_typst(data_dir):
    """Download the pinned Typst release for this computer into ~/.research-desk/bin, checking its SHA-256."""
    key = (platform.system(), platform.machine())
    if key not in TYPST_ASSETS:
        raise ValueError("No Typst build for %s %s; install it yourself (https://github.com/typst/typst)." % key)
    asset, digest = TYPST_ASSETS[key]
    url = "https://github.com/typst/typst/releases/download/v%s/typst-%s" % (TYPST_VERSION, asset)
    return _install_binary(data_dir, url, asset, digest, "typst")


def _install_binary(data_dir, url, asset, digest, name):
    req = urllib.request.Request(url, headers={"User-Agent": "research-desk"})
    for attempt in range(3):  # a dropped connection is worth another try
        try:
            data = urllib.request.urlopen(req, timeout=300).read()
            break
        except (OSError, urllib.error.URLError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("The download did not match the published checksum; nothing was installed.")
    exe = name + (".exe" if platforms.IS_WIN else "")
    if asset.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            blob = z.read(next(n for n in z.namelist() if n.rsplit("/", 1)[-1] == exe))
    else:
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            blob = t.extractfile(next(m for m in t.getmembers() if m.name.rsplit("/", 1)[-1] == exe)).read()
    bindir = os.path.join(data_dir, "bin")
    os.makedirs(bindir, exist_ok=True)
    dest = os.path.join(bindir, exe)
    with open(dest + ".part", "wb") as f:
        f.write(blob)
    os.chmod(dest + ".part", 0o755)
    os.replace(dest + ".part", dest)
    _VERSIONS.pop(dest, None)
    return dest


# ---------------------------------------------------------------- projects
# ---------------------------------------------------------------- templates
# Built-in templates live in templates/<id>/ next to this file; the user's own in ~/.research-desk/templates/<id>/.
# Each folder has template.json (name, category, description, main) and the files a new project starts with. The picture
# of a built-in style is preview.jpg; of the user's own it is .preview.jpg, so a file of theirs is never mistaken for it.
APP_TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
ALIASES = {"revtex": "aps-pre"}
YOURS = "Your styles"


def _template_dirs(data_dir):
    return [(APP_TEMPLATES, False), (os.path.join(data_dir, "templates"), True)]


def templates(data_dir):
    out = []
    for base, own in _template_dirs(data_dir):
        if not os.path.isdir(base):
            continue
        for tid in sorted(os.listdir(base)):
            if tid.startswith("."):  # an upload in progress
                continue
            meta_path = os.path.join(base, tid, "template.json")
            try:
                with open(meta_path, encoding="utf-8") as f:
                    meta = json.load(f)
            except (OSError, ValueError):
                continue
            out.append({"id": ("my-" if own else "") + tid, "name": meta.get("name") or tid,
                        "category": YOURS if own else meta.get("category", "General"),
                        "description": meta.get("description", ""), "package": meta.get("package", ""),
                        "order": meta.get("order", 50), "own": own, "fonts": meta.get("fonts", ""),
                        "style": own or bool(meta.get("style")),
                        "preview": os.path.isfile(os.path.join(base, tid, ".preview.jpg" if own else "preview.jpg"))})
    return sorted(out, key=lambda t: (t["own"], t["order"], t["name"]))


def template_dir(data_dir, tid):
    tid = ALIASES.get(tid or "article", tid or "article")
    own = tid.startswith("my-")
    name = tid[3:] if own else tid
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
        raise ValueError("No such template.")
    d = os.path.join(data_dir, "templates", name) if own else os.path.join(APP_TEMPLATES, name)
    if not os.path.isfile(os.path.join(d, "template.json")):
        raise ValueError("No such template.")
    return d


def preview_path(data_dir, tid):
    return os.path.join(template_dir(data_dir, tid), ".preview.jpg" if tid.startswith("my-") else "preview.jpg")


def _finish_style(data_dir, src, name, description, main, package=""):
    """Turn the folder `src` (inside the templates folder) into one of the user's styles. Returns its id."""
    with open(os.path.join(src, "template.json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "category": YOURS, "description": (description or "").strip()[:300], "main": main,
                   "package": package}, f, indent=2)
    tid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "style"
    base = os.path.join(data_dir, "templates")
    dest, n = os.path.join(base, tid), 2
    while os.path.exists(dest):
        dest, n = os.path.join(base, "%s-%d" % (tid, n)), n + 1
    os.replace(src, dest)
    return "my-" + os.path.basename(dest)


def _new_style_dir(data_dir):
    base = os.path.join(data_dir, "templates")
    os.makedirs(base, exist_ok=True)
    d = tempfile.mkdtemp(prefix=".new-", dir=base)
    os.chmod(d, 0o755)
    return d


def save_as_template(data_dir, src_dir, proj, name, description):
    d = _new_style_dir(data_dir)
    try:
        shutil.copytree(src_dir, d, ignore=shutil.ignore_patterns(".out", ".history", ".git", ".DS_Store", ".rdshare"), dirs_exist_ok=True)
        return _finish_style(data_dir, d, (name or proj["name"]).strip()[:120], description, proj["main"])
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise


SAMPLE = r"""
\title{%s}
\author{Your Name}
\date{\today}
\begin{document}
\maketitle
\section{Introduction}
Every movement you make begins with an electrical pulse that runs along a nerve. This page shows how your style sets
ordinary text, so you can judge it before you write in it.
\subsection{The question}
How can a membrane at rest produce a pulse that always has the same height?
\begin{itemize}
  \item A small push opens sodium channels.
  \item The open channels push further.
\end{itemize}
\section{Model}
The membrane voltage $V$ follows from a balance of currents,
\begin{equation}
  C\,\frac{dV}{dt} = I - g\,(V - E).
\end{equation}
\begin{table}[h]
  \centering
  \caption{Example values.}
  \begin{tabular}{lr}
    \hline
    Channel & Conductance \\
    \hline
    Sodium & 120 \\
    Potassium & 36 \\
    \hline
  \end{tabular}
\end{table}
\section{Results}
Replace this text with your own.
\end{document}
"""
SAMPLE_SLIDES = r"""
\title{%s}
\author{Your Name}
\date{\today}
\begin{document}
\begin{frame}
  \titlepage
\end{frame}
\begin{frame}{The question}
  How can a membrane at rest produce a pulse that always has the same height?
  \begin{itemize}
    \item A small push opens sodium channels.
    \item The open channels push further.
  \end{itemize}
  \[ C\,\frac{dV}{dt} = I - g\,(V - E) \]
\end{frame}
\end{document}
"""


def _style_main(d, name):
    """The style's main file. A style without a document (only a .sty, a .cls, a Beamer theme or a preamble) gets a
    short sample document that uses it. Returns (main, whether it was written here)."""
    names = all_files(d)
    text = {}
    for n in names:
        if n.lower().endswith((".tex", ".sty", ".cls")):
            text[n] = re.sub(r"(?<!\\)%.*", "", texengines._read(os.path.join(d, *n.split("/"))))
    docs = [n for n in text if n.lower().endswith(".tex") and re.search(r"\\document(class|style)\b", text[n])]
    if docs:
        first = ("main.tex", "paper.tex", "manuscript.tex", "thesis.tex", "template.tex")
        return min(docs, key=lambda n: (n.count("/"), first.index(n.lower()) if n.lower() in first else 9, n)), False
    if any(n.lower().endswith(".typ") for n in names):
        return find_main(d), False
    stems = {n: os.path.splitext(n)[0] for n in text}
    classes = [n for n in text if n.lower().endswith(".cls")]
    packs = [n for n in text if n.lower().endswith(".sty")]
    pre = [n for n in text if n.lower().endswith(".tex")
           and re.search(r"\\(usepackage|RequirePackage|newcommand|definecolor|titleformat|geometry|setmainfont)\b", text[n])]
    if not (classes or packs or pre):
        raise ValueError("No LaTeX style found in these files. Add a .sty, a .cls, or a .tex that starts with \\documentclass."
                         + (" A .dtx is only the source: run LaTeX on its .ins file to get the .sty."
                            if any(n.lower().endswith((".dtx", ".ins")) for n in names) else ""))
    if any(re.search(r"\s", n) for n in classes + packs + pre):
        raise ValueError("LaTeX cannot load a style whose file or folder name has a space in it. Rename it and add it again.")

    def used(n):  # loaded by another of these files, so the sample must not load it again
        base = re.escape(stems[n].rsplit("/", 1)[-1])
        return any(o != n and re.search(r"\\(usepackage|RequirePackage(WithOptions)?|LoadClass(WithOptions)?|documentclass|input)\s*"
                                        r"(\[[^\]]*\])?\s*\{[^}]*\b%s\b[^}]*\}" % base, text[o]) for o in text)
    themes = [n for n in packs if stems[n].rsplit("/", 1)[-1].startswith("beamer")]
    theme = next((n for n in themes if stems[n].rsplit("/", 1)[-1].startswith("beamertheme")), None)
    slides = bool(themes) and not classes
    cls = next((n for n in sorted(classes) if not used(n)), None) or (sorted(classes) or [None])[0]
    head = ["\\documentclass{%s}" % (stems[cls] if cls else "beamer" if slides else "article")]
    head += ["\\usepackage{%s}" % stems[n] for n in sorted(packs) if not used(n) and (n not in themes or not theme or n == theme)]
    head += ["\\input{%s}" % stems[n] for n in sorted(pre) if not used(n)]
    title = re.sub(r"[\\{}$&#^_~%]", " ", name)
    main = "main.tex" if "main.tex" not in names else "sample.tex"
    with open(os.path.join(d, main), "w", encoding="utf-8") as f:
        f.write("\n".join(head) + (SAMPLE_SLIDES if slides else SAMPLE) % title)
    return main, True


def add_style(data_dir, name, description, files):
    """Save uploaded LaTeX (or Typst) files as one of the user's styles. `files` is [{"name", "data" (base64)}]; a .zip
    is unpacked. Returns {"id", "main", "sample"}."""
    if not files:
        raise ValueError("Choose the style's files first.")
    d = _new_style_dir(data_dir)
    try:
        tops = {str(f.get("name") or "").split("/", 1)[0] for f in files}
        strip = len(tops) == 1 and all("/" in str(f.get("name")) for f in files)  # one dropped folder
        for f in files:
            rel = str(f.get("name") or "")
            rel, data = rel.split("/", 1)[1] if strip else rel, base64.b64decode(f.get("data") or "")
            if rel.lower().endswith(".zip"):
                unzip(d, data)
                continue
            dest = safe(d, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as out:
                out.write(data)
        shutil.rmtree(os.path.join(d, ".rdshare"), ignore_errors=True)  # comments of a shared project
        stem = os.path.splitext(str(files[0].get("name") or "").rsplit("/", 1)[-1])[0]
        name = " ".join((name or stem or "My style").split())[:120]
        main, sample = _style_main(d, name)
        parts = [n.rsplit("/", 1)[-1] for n in all_files(d) if n.lower().endswith((".cls", ".sty"))]
        tid = _finish_style(data_dir, d, name, description, main, ", ".join(parts[:6]) + ("…" if len(parts) > 6 else ""))
        return {"id": tid, "main": main, "sample": sample}
    except zipfile.BadZipFile:
        shutil.rmtree(d, ignore_errors=True)
        raise ValueError("This .zip cannot be read. Make it again and retry.")
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise


def check_style(cfg, data_dir, tid):
    """Compile a copy of one of the user's styles, never with shell escape. Returns {"ok", "errors", "pdf" (base64)}."""
    src = template_dir(data_dir, tid)
    with open(os.path.join(src, "template.json"), encoding="utf-8") as f:
        meta = json.load(f)
    tmp, data = tempfile.mkdtemp(prefix="rd-style-"), ""
    try:
        d, main = os.path.join(tmp, "p"), meta.get("main") or "main.tex"
        shutil.copytree(src, d)
        res = compile_project(cfg, data_dir, {"id": "style-" + tid, "name": meta.get("name") or tid, "main": main,
                                              "settings": json.dumps({"shell_escape": "off", "extra_args": "", "sync_dir": ""})}, d=d)
        pdf = os.path.join(d, ".out", os.path.splitext(main)[0].rsplit("/", 1)[-1] + ".pdf")
        if res.get("pdf") and os.path.getsize(pdf) < MAX_FILE:
            with open(pdf, "rb") as f:
                data = base64.b64encode(f.read()).decode()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"ok": bool(res.get("ok")), "no_engine": bool(res.get("no_engine")), "engine": res.get("engine_name", ""),
            "errors": [e for e in res.get("errors", []) if e["level"] == "error"][:5], "pdf": data}


def set_preview(data_dir, tid, data):
    if not tid.startswith("my-"):
        raise ValueError("Only your own styles can get a new picture.")
    raw = base64.b64decode(data or "")
    if not raw.startswith(b"\xff\xd8\xff") or len(raw) > 5 * 1024 * 1024:
        raise ValueError("The picture must be a JPEG under 5 MB.")
    with open(preview_path(data_dir, tid), "wb") as f:
        f.write(raw)


def delete_template(data_dir, tid):
    if not tid.startswith("my-"):
        raise ValueError("Only your own styles can be deleted.")
    storage.trash(template_dir(data_dir, tid))


def listing(con):
    return [dict(r) for r in con.execute("SELECT * FROM tex_projects ORDER BY COALESCE(updated,created) DESC")]


def get(con, pid):
    r = con.execute("SELECT * FROM tex_projects WHERE id=?", (pid,)).fetchone()
    if not r:
        raise ValueError("No such project.")
    return dict(r)


def new_id():
    return "tx-" + uuid.uuid4().hex[:10]


def create(con, data_dir, name, template, now, cfg=None):
    name = (name or "").strip()[:200] or "Untitled paper"
    src = template_dir(data_dir, template)
    with open(os.path.join(src, "template.json"), encoding="utf-8") as f:
        meta = json.load(f)
    pid = new_id()
    d = new_dir(data_dir, pid, name)
    skip = ("template.json", ".preview.jpg", ".out", ".history") + (("preview.jpg",) if meta.get("style") else ())  # its picture in the style library
    shutil.copytree(src, d, ignore=shutil.ignore_patterns(*skip), dirs_exist_ok=True)
    settings = {}
    if meta.get("engine") in texengines.ENGINES and any(meta["engine"] in x["engines"]
                                                        for x in texengines.distributions(cfg or {}, data_dir)):
        settings["engine"] = meta["engine"]  # the template's recommended engine, when it is installed
    con.execute("INSERT INTO tex_projects(id,name,main,created,updated,settings) VALUES(?,?,?,?,?,?)",
                (pid, name, meta.get("main") or "main.tex", now, now, json.dumps(settings)))
    return pid


def find_main(d):
    names = [n for n in all_files(d) if n.lower().endswith(".tex")]
    if not names:  # a Typst project
        typ = sorted((n for n in all_files(d) if n.lower().endswith(".typ")), key=lambda n: (n != "main.typ", n.count("/"), n))
        return typ[0] if typ else "main.tex"
    for pref in ("main.tex", "paper.tex", "manuscript.tex"):
        if pref in names:
            return pref
    for n in sorted(names, key=lambda n: (n.count("/"), n)):
        try:
            with open(os.path.join(d, n), encoding="utf-8", errors="replace") as f:
                if re.search(r"^\s*\\documentclass", f.read(20000), re.M):
                    return n
        except OSError:
            pass
    return names[0] if names else "main.tex"


def unzip(d, data):
    """Unpack a project's .zip into folder `d`; nothing may land outside it."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members = [m for m in z.infolist() if not m.is_dir() and "__MACOSX" not in m.filename
                   and not m.filename.rsplit("/", 1)[-1].startswith("._")]
        # drop a single top-level folder that holds everything (common when zipping a folder)
        tops = {m.filename.split("/", 1)[0] for m in members}
        strip = len(tops) == 1 and all("/" in m.filename for m in members)
        total = 0
        for m in members:
            rel = m.filename.split("/", 1)[1] if strip else m.filename
            total += m.file_size
            if total > 500 * 1024 * 1024:
                raise ValueError("The zip is larger than 500 MB unpacked.")
            if rel.startswith(".rdshare/"):  # comments and project settings from a shared project file
                if ".." in rel.split("/") or not re.fullmatch(r"[\w./-]+", rel):
                    continue
                dest = os.path.join(d, *rel.split("/"))
            else:
                dest = safe(d, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(m) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)


def import_zip(con, data_dir, name, data, now):
    pid = new_id()
    d = new_dir(data_dir, pid, name or "Imported paper")
    try:
        unzip(d, data)
    except (zipfile.BadZipFile, ValueError):
        shutil.rmtree(d, ignore_errors=True)
        storage.unregister(data_dir, "write", pid)
        raise
    con.execute("INSERT INTO tex_projects(id,name,main,created,updated) VALUES(?,?,?,?,?)",
                (pid, (name or "Imported paper")[:200], find_main(d), now, now))
    return pid


def export_zip(d):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in all_files(d):
            z.write(os.path.join(d, *rel.split("/")), rel)
    return buf.getvalue()


def duplicate(con, data_dir, pid, now):
    src = get(con, pid)
    new = new_id()
    shutil.copytree(pdir(data_dir, pid), new_dir(data_dir, new, "Copy of " + src["name"]),
                    ignore=shutil.ignore_patterns(".out", ".history"), dirs_exist_ok=True)
    con.execute("INSERT INTO tex_projects(id,name,main,compiler,created,updated,settings) VALUES(?,?,?,?,?,?,?)",
                (new, ("Copy of " + src["name"])[:200], src["main"], src["compiler"], now, now, src.get("settings") or "{}"))
    return new


def remove(con, data_dir, pid):
    d = pdir(data_dir, pid)
    con.execute("DELETE FROM tex_projects WHERE id=?", (pid,))
    con.execute("DELETE FROM tex_history WHERE project_id=?", (pid,))
    storage.trash(d)  # in the Trash, not gone
    storage.unregister(data_dir, "write", pid)


def all_files(d):
    out = []
    for base, dirs, files in os.walk(d):
        dirs[:] = sorted(x for x in dirs if x not in HIDDEN)
        for f in sorted(files):
            if f in HIDDEN or f.startswith("._"):
                continue
            out.append(os.path.relpath(os.path.join(base, f), d).replace(os.sep, "/"))
    return out


def tree(d):
    files = [{"path": p, "kind": kind_of(p), "size": os.path.getsize(os.path.join(d, *p.split("/")))} for p in all_files(d)]
    folders = []
    for base, dirs, _ in os.walk(d):
        dirs[:] = [x for x in dirs if x not in HIDDEN]
        for x in dirs:
            folders.append(os.path.relpath(os.path.join(base, x), d).replace(os.sep, "/"))
    return {"files": files, "folders": sorted(folders)}


def touch(con, pid, now):
    con.execute("UPDATE tex_projects SET updated=? WHERE id=?", (now, pid))


# ---------------------------------------------------------------- history
def snapshot(con, pid, d, now, only=None):
    """Store a version of every text file that changed since its last stored version. Returns how many were stored."""
    n = 0
    for rel in ([only] if only else all_files(d)):
        if kind_of(rel) != "text":
            continue
        try:
            path = os.path.join(d, *rel.split("/"))
            if os.path.getsize(path) > 2 * 1024 * 1024:
                continue
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        last = con.execute("SELECT text FROM tex_history WHERE project_id=? AND path=? ORDER BY id DESC LIMIT 1",
                           (pid, rel)).fetchone()
        if last and last["text"] == text:
            continue
        con.execute("INSERT INTO tex_history(project_id,path,at,text,size) VALUES(?,?,?,?,?)", (pid, rel, now, text, len(text)))
        con.execute("""DELETE FROM tex_history WHERE project_id=? AND path=? AND id NOT IN
                       (SELECT id FROM tex_history WHERE project_id=? AND path=? ORDER BY id DESC LIMIT 200)""",
                    (pid, rel, pid, rel))
        n += 1
    return n


def history(con, pid, path=None):
    if path:
        return [dict(r) for r in con.execute("SELECT id,path,at,size FROM tex_history WHERE project_id=? AND path=? "
                                             "ORDER BY id DESC", (pid, path))]
    return [dict(r) for r in con.execute("SELECT id,path,at,size FROM tex_history WHERE project_id=? ORDER BY id DESC LIMIT 400",
                                         (pid,))]


def version(con, pid, vid):
    r = con.execute("SELECT * FROM tex_history WHERE project_id=? AND id=?", (pid, vid)).fetchone()
    if not r:
        raise ValueError("No such version.")
    return dict(r)


# ---------------------------------------------------------------- compile
def lock_for(pid):
    with LOCKS_GUARD:
        return LOCKS.setdefault(pid, threading.Lock())


def project_settings(cfg, proj):
    """A project's compiler settings: app defaults (config.json "tex_defaults"), then the project's own choices."""
    try:
        own = json.loads(proj.get("settings") or "{}")
    except ValueError:
        own = {}
    return texengines.merge(cfg.get("tex_defaults") or {}, own)


def compile_project(cfg, data_dir, proj, status=None, d=None):
    d = d or pdir(data_dir, proj["id"])
    main = proj["main"] or "main.tex"
    if not os.path.isfile(os.path.join(d, *main.split("/"))):
        return {"ok": False, "errors": [{"level": "error", "file": main, "line": None,
                                         "message": "The main file %s does not exist. Choose another main file." % main}],
                "pdf": False}
    if is_typst(main):
        return compile_typst(cfg, data_dir, proj, d, main)
    st = project_settings(cfg, proj)
    tect = engines(cfg, data_dir).get("tectonic")
    try:
        engine, dist = texengines.pick(cfg, data_dir, st, tect)
        texengines.extra_args(st["extra_args"])
    except ValueError as e:
        return {"ok": False, "no_engine": True, "pdf": False,
                "errors": [{"level": "error", "file": None, "line": None, "message": str(e)}]}
    out = os.path.join(d, ".out")
    os.makedirs(out, exist_ok=True)
    stem = os.path.splitext(main)[0].rsplit("/", 1)[-1]
    lock = lock_for(proj["id"])
    if not lock.acquire(timeout=1):
        return {"ok": False, "busy": True, "pdf": False, "errors": []}
    t0, installed, problems, stdout = time.time(), [], [], ""
    try:
        try:
            if engine == "tectonic":
                texengines.mirror_folders(d)
                argv = [tect, "-X", "compile", main, "--outdir", ".out", "--keep-logs", "--keep-intermediates"]
                if st["synctex"]:
                    argv.append("--synctex")
                # --untrusted: no shell escape or other risky features, whatever an imported project asks for
                argv += ["-Z", "shell-escape"] if st["shell_escape"] == "on" else ["--untrusted"]
                env = platforms.child_env()
                env.pop("TEXMFHOME", None)
                r = subprocess.run(argv, cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=st["timeout"], env=env, creationflags=platforms.NO_WINDOW)
                stdout, stderr, code = r.stdout, r.stderr, r.returncode
            else:
                ran = texengines.run(d, main, engine, dist, st, status)
                code, stderr, installed, problems = ran["code"], ran["console"], ran["installed"], ran["problems"]
        except subprocess.TimeoutExpired:
            stderr, code = "error: the compile took longer than %ss and was stopped." % st["timeout"], -1
    finally:
        lock.release()
    log = texengines._read(os.path.join(out, stem + ".log"))
    pdf = os.path.join(out, stem + ".pdf")
    has_pdf = os.path.isfile(pdf) and os.path.getmtime(pdf) >= t0 - 1
    entries = parse_log(log, d, main) + (parse_tectonic(stderr) if engine == "tectonic" else [])
    entries = [{"level": "error", "file": None, "line": None, "message": m} for m in problems] + dedupe(entries)
    if code != 0 and not any(e["level"] == "error" for e in entries):
        tail = "\n".join(l for l in (stderr or stdout).strip().splitlines()[-6:])
        entries.insert(0, {"level": "error", "file": None, "line": None, "message": tail or "The compile failed."})
    if engine == "tectonic" and any(re.search(r"File `[^']+\.(cls|sty)' not found", e["message"]) for e in entries):
        entries.insert(0, {"level": "error", "file": None, "line": None,
                           "message": "Tectonic's package bundle does not have a file this document needs. Switch the engine "
                                      "to pdfLaTeX (install TinyTeX from LaTeX engines if you have no TeX installation)."})
    res = {"ok": code == 0 and has_pdf, "pdf": os.path.isfile(pdf), "fresh": has_pdf, "engine": engine,
           "engine_name": texengines.ENGINE_NAMES[engine], "dist": dist["label"] if dist else "",
           "installed": installed, "seconds": round(time.time() - t0, 1), "errors": entries,
           "log": log[-400000:], "output": (stderr or "")[-20000:]}
    if has_pdf and st["sync_dir"]:
        try:
            done = export(d, proj, st, st["sync_dir"], {st["sync_what"]} | {"pdf"}, "folder", False, True)
            res["synced"] = {"dir": st["sync_dir"], "files": len(done)}
        except (OSError, ValueError) as e:
            res["synced"] = {"dir": st["sync_dir"], "error": str(e)}
    return res


TYPST_DIAG = re.compile(r"^(?:\./)?([^\s:][^:\n]*?\.typ):(\d+):(\d+): (error|warning): (.*)$", re.M)


def compile_typst(cfg, data_dir, proj, d, main):
    """Compile a Typst project: `typst compile`, its diagnostics as errors and warnings with file and line."""
    ty = typst_bin(cfg, data_dir)
    if not ty:
        return {"ok": False, "no_engine": True, "pdf": False, "typst": True,
                "errors": [{"level": "error", "file": None, "line": None,
                            "message": "Typst is not installed. Open Engines and install it (a 15 to 22 MB download)."}]}
    st = project_settings(cfg, proj)
    out = os.path.join(d, ".out")
    os.makedirs(out, exist_ok=True)
    stem = os.path.splitext(main)[0].rsplit("/", 1)[-1]
    pdf = os.path.join(out, stem + ".pdf")
    lock = lock_for(proj["id"])
    if not lock.acquire(timeout=1):
        return {"ok": False, "busy": True, "pdf": False, "errors": []}
    t0 = time.time()
    try:
        # --root: files outside the project cannot be read; packages from @preview are fetched (and cached) by Typst
        r = subprocess.run([ty, "compile", "--root", ".", "--diagnostic-format", "short", main, pdf], cwd=d,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=st["timeout"],
                           env=platforms.child_env(), creationflags=platforms.NO_WINDOW)
        code, stderr = r.returncode, r.stderr or ""
    except subprocess.TimeoutExpired:
        code, stderr = -1, "error: the compile took longer than %ss and was stopped." % st["timeout"]
    finally:
        lock.release()
    entries = [{"level": m.group(4), "file": m.group(1).replace("\\", "/"), "line": int(m.group(2)), "column": int(m.group(3)),
                "message": m.group(5).strip()} for m in TYPST_DIAG.finditer(stderr)]
    has_pdf = os.path.isfile(pdf) and os.path.getmtime(pdf) >= t0 - 1
    if code != 0 and not any(e["level"] == "error" for e in entries):
        tail = "\n".join(stderr.strip().splitlines()[-6:])
        entries.insert(0, {"level": "error", "file": None, "line": None, "message": tail or "The compile failed."})
    res = {"ok": code == 0 and has_pdf, "pdf": os.path.isfile(pdf), "fresh": has_pdf, "engine": "typst", "typst": True,
           "engine_name": "Typst " + ".".join(map(str, tectonic_version(ty) or ())), "dist": "", "installed": [],
           "seconds": round(time.time() - t0, 1), "errors": dedupe(entries), "log": stderr[-400000:], "output": stderr[-20000:]}
    if has_pdf and st["sync_dir"]:
        try:
            done = export(d, proj, st, st["sync_dir"], {st["sync_what"]} | {"pdf"}, "folder", False, True)
            res["synced"] = {"dir": st["sync_dir"], "files": len(done)}
        except (OSError, ValueError) as e:
            res["synced"] = {"dir": st["sync_dir"], "error": str(e)}
    return res


# ---------------------------------------------------------------- saving to a folder the user chooses
SOURCE_EXT = {".tex", ".typ", ".yml", ".bib", ".cls", ".sty", ".bst", ".bbx", ".cbx", ".def", ".cfg", ".clo", ".ltx", ".latexmkrc"}


def base_name(proj, st):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", st.get("output_name") or proj["name"]).strip()[:120] or "paper"


def export(d, proj, st, dest, what, fmt="folder", subfolder=False, overwrite=False):
    """Copy the PDF and/or project files into `dest`. `what` holds any of pdf, sources, all.
    Returns the paths written. Raises FileExistsError (with the clashing paths) unless overwrite is set."""
    dest = os.path.abspath(os.path.expanduser(str(dest or "").strip()))
    if not str(dest).strip() or not os.path.isdir(os.path.dirname(dest.rstrip(os.sep)) or dest):
        raise ValueError("Choose a folder that exists.")
    os.makedirs(dest, exist_ok=True)
    name = base_name(proj, st)
    stem = os.path.splitext(proj["main"])[0].rsplit("/", 1)[-1]
    pdf = os.path.join(d, ".out", stem + ".pdf")
    items = []  # (absolute source, relative name)
    if "pdf" in what:
        if not os.path.isfile(pdf):
            raise ValueError("There is no PDF yet. Compile first.")
        items.append((pdf, name + ".pdf"))
    for rel in all_files(d):
        ext = os.path.splitext(rel.lower())[1]
        if "all" in what or ("sources" in what and (ext in SOURCE_EXT)):
            items.append((os.path.join(d, *rel.split("/")), rel))
    if not items:
        raise ValueError("Nothing to save. Tick at least one kind of file.")
    if fmt == "zip":
        target = os.path.join(dest, name + ".zip")
        if os.path.exists(target) and not overwrite:
            raise FileExistsError([target])
        tmp = target + ".part"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for src, rel in items:
                z.write(src, rel)
        os.replace(tmp, target)
        return [target]
    root_dir = os.path.join(dest, name) if subfolder else dest
    targets = [(src, os.path.join(root_dir, *rel.split("/"))) for src, rel in items]
    clash = [t for _, t in targets if os.path.exists(t)]
    if clash and not overwrite:
        raise FileExistsError(clash)
    for src, t in targets:
        os.makedirs(os.path.dirname(t), exist_ok=True)
        shutil.copy2(src, t)
    return [t for _, t in targets]


def engines_info(cfg, data_dir):
    eng = engines(cfg, data_dir)
    return {"tectonic": {"path": eng.get("tectonic"), "version": eng.get("tectonic_version")} if eng.get("tectonic") else None,
            "distributions": texengines.distributions(cfg, data_dir),
            "install": dict(texengines.INSTALL), "tinytex_home": texengines.tinytex_home(data_dir),
            "typst": {"path": eng.get("typst"), "version": eng.get("typst_version")} if eng.get("typst") else None,
            "typst_pinned": TYPST_VERSION,
            "can_install": {"tinytex": texengines.can_install_tinytex(),
                            "tectonic": (platform.system(), platform.machine()) in TECTONIC_ASSETS,
                            "typst": (platform.system(), platform.machine()) in TYPST_ASSETS},
            "defaults": texengines.merge(cfg.get("tex_defaults") or {}), "names": texengines.ENGINE_NAMES,
            "last_save_dir": cfg.get("last_save_dir") or os.path.expanduser("~/Documents")}


FILE_LINE = re.compile(r"^(?:\./)?([^\s:][^:\n]*?\.(?:tex|sty|cls|bib|bbl|ltx)):(\d+): (.*)$", re.M)


def parse_log(log, d, main):
    """Errors and warnings from a TeX log, with the source file and line when TeX gives them."""
    out = []
    lines = log.splitlines()
    for i, l in enumerate(lines):
        m = FILE_LINE.match(l)
        if m:
            msg = m.group(3)
            if re.fullmatch(r"(LaTeX|Package \S+|Class \S+) Error:\s*", msg):  # some classes print the text below
                more = [x.strip() for x in lines[i + 1:i + 12] if x.strip() and x.strip() != "."]
                msg += " " + " ".join(more[:3])[:400]
            ctx = " ".join(x.strip() for x in lines[i + 1:i + 3] if x.strip() and not x.startswith("l."))[:200]
            out.append({"level": "error", "file": _rel(m.group(1), d), "line": int(m.group(2)), "message": msg,
                        "context": ctx})
            continue
        if l.startswith("! "):
            line = None
            for nxt in lines[i + 1:i + 12]:
                mm = re.match(r"l\.(\d+)", nxt)
                if mm:
                    line = int(mm.group(1))
                    break
            out.append({"level": "error", "file": main, "line": line, "message": l[2:].strip()})
            continue
        m = re.match(r"(?:LaTeX|Package (\S+)|Class (\S+)) Warning: (.*)", l)
        if m:
            msg, prev = m.group(3), l
            for nxt in lines[i + 1:i + 6]:  # TeX wraps long messages at 79 characters; packages indent with "(name)"
                if not nxt.strip() or (len(prev) < 79 and not nxt.startswith("(")):
                    break
                part = re.sub(r"^\(\S+\)\s*", "", nxt).strip()
                msg += part if len(prev) >= 79 and not nxt.startswith("(") else " " + part  # a hard wrap splits words
                prev = nxt
            ml = re.search(r"on input line (\d+)", msg)
            out.append({"level": "warning", "file": main, "line": int(ml.group(1)) if ml else None,
                        "message": ((m.group(1) or m.group(2) or "LaTeX") + ": " + msg).strip()})
            continue
        if re.match(r"(Overfull|Underfull) \\[hv]box", l):
            ml = re.search(r"at lines? (\d+)", l)
            out.append({"level": "typesetting", "file": main, "line": int(ml.group(1)) if ml else None, "message": l.strip()})
    return out


def parse_tectonic(stderr):
    out = []
    for l in (stderr or "").splitlines():
        m = re.match(r"(error|warning): (?:([^\s:][^:]*?\.(?:tex|sty|cls|bib|bbl|ltx)):(\d+): )?(.*)$", l)
        if not m or m.group(4).startswith(("the external tool", "halted on potentially", "Writing ", "Rerunning",
                                             "warnings were issued by the TeX engine")):
            continue
        msg = re.sub(r"^!\s*", "", m.group(4))
        if re.match(r"(Overfull|Underfull) \\[hv]box", msg):
            level = "typesetting"
        else:
            level = m.group(1)
        out.append({"level": level, "file": m.group(2), "line": int(m.group(3)) if m.group(3) else None, "message": msg,
                    "exact": bool(m.group(2))})
    return out


GENERIC = re.compile(r"something bad happened inside|engine had an unrecoverable error|its output follows|halted on potentially")


def dedupe(entries):
    specific = any(e["level"] == "error" and not GENERIC.search(e["message"]) for e in entries)
    norm = lambda m: re.sub(r"[\s.]+$", "", re.sub(r"\s+", " ", re.sub(r"^!\s*", "", m)))[:120]
    located = {(e["level"], norm(e["message"])) for e in entries if e.get("line") or e.get("file")}
    seen, out = {}, []
    for e in entries:
        if specific and GENERIC.search(e["message"]):
            continue  # "XeTeX had an error" adds nothing when the error itself is listed
        if not e.get("line") and not e.get("file") and (e["level"], norm(e["message"])) in located:
            continue  # the same message, already listed with its file
        k = (e["level"], None if e["level"] == "typesetting" else e.get("line"), norm(e["message"]))
        if k in seen:
            if e.get("exact"):  # Tectonic names the real file (e.g. main.bbl) where the log only guessed the main file
                seen[k].update(file=e["file"], line=e["line"])
            continue
        seen[k] = e
        out.append(e)
    order = {"error": 0, "warning": 1, "typesetting": 2}
    return sorted(out, key=lambda e: order.get(e["level"], 3))


def _rel(path, d):
    path = path.replace("\\", "/")
    if os.path.isabs(path):
        try:
            return os.path.relpath(os.path.realpath(path), os.path.realpath(d)).replace(os.sep, "/")
        except ValueError:
            return path
    return path[2:] if path.startswith("./") else path


# ---------------------------------------------------------------- SyncTeX (source <-> PDF)
SP_PER_BP = 65781.76  # TeX scaled points per PDF point
REC = re.compile(r"^([\[(hvkgx$])(\d+),(\d+):(-?\d+),(-?\d+)(?::(-?\d+),(-?\d+),(-?\d+))?")
_SYNC_CACHE = {}


def synctex(d, main):
    stem = os.path.splitext(main)[0].rsplit("/", 1)[-1]
    path = os.path.join(d, ".out", stem + ".synctex.gz")
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return None
    hit = _SYNC_CACHE.get(path)
    if hit and hit[0] == mt:
        return hit[1]
    inputs, recs, page = {}, [], 0
    mag, unit, xo, yo = 1000.0, 1.0, 0.0, 0.0
    real = os.path.realpath(d)
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            c = line[:1]
            if c == "{":
                page = int(line[1:])
                continue
            if c in "[(hvkgx$":
                m = REC.match(line)
                if m and page:
                    t, tag, ln, x, y, w, h, dp = m.groups()
                    recs.append((page, int(tag), int(ln), int(x), int(y), int(w or 0), int(h or 0), int(dp or 0), t))
                continue
            if line.startswith("Input:"):
                _, tag, name = line.rstrip("\n").split(":", 2)
                if name:
                    p = os.path.realpath(name if os.path.isabs(name) else os.path.join(d, name))
                    inputs[int(tag)] = os.path.relpath(p, real).replace(os.sep, "/") if p.startswith(real + os.sep) else None
            elif line.startswith("Magnification:"):
                mag = float(line.split(":")[1] or 1000)
            elif line.startswith("Unit:"):
                unit = float(line.split(":")[1] or 1)
            elif line.startswith("X Offset:"):
                xo = float(line.split(":")[1] or 0)
            elif line.startswith("Y Offset:"):
                yo = float(line.split(":")[1] or 0)
    k = unit * mag / 1000.0 / SP_PER_BP
    data = {"inputs": inputs, "recs": recs, "k": k, "xo": xo, "yo": yo}
    _SYNC_CACHE[path] = (mt, data)
    return data


def forward(d, main, file, line):
    """Source line -> boxes on a PDF page, in PDF points from the page's top-left."""
    s = synctex(d, main)
    if not s or not s["recs"]:
        return None
    tags = [t for t, n in s["inputs"].items() if n == file]
    if not tags:
        return None
    lines = sorted({r[2] for r in s["recs"] if r[1] in tags})
    if not lines:
        return None
    target = min(lines, key=lambda ln: (ln < line, abs(ln - line)))
    hits = [r for r in s["recs"] if r[1] in tags and r[2] == target]
    page = hits[0][0]
    k, boxes = s["k"], []
    for r in hits:
        if r[0] != page:
            continue
        x, y, w, h, dp = (r[3] + s["xo"]) * k, (r[4] + s["yo"]) * k, r[5] * k, r[6] * k, r[7] * k
        if r[8] in "([":
            if w > 0:
                boxes.append({"x": x, "y": y - h, "w": w, "h": max(h + dp, 8)})
        else:
            boxes.append({"x": x, "y": y - 9, "w": 4, "h": 11})
    if not any(b["w"] > 4 for b in boxes):
        # only points (common for display maths): show the line box that holds them instead
        lines_ = []
        for b in boxes:
            px, py = b["x"], b["y"] + 9
            best = None
            for r in s["recs"]:
                if r[0] != page or r[8] != "(" or r[5] <= 0:
                    continue
                x, y, w, h, dp = (r[3] + s["xo"]) * k, (r[4] + s["yo"]) * k, r[5] * k, r[6] * k, r[7] * k
                if x - 1 <= px <= x + w + 1 and y - h - 2 <= py <= y + dp + 2 and (best is None or w * (h + dp) < best[0]):
                    best = (w * (h + dp), {"x": x, "y": y - h, "w": w, "h": max(h + dp, 8)})
            if best:
                lines_.append(best[1])
        boxes = lines_ or boxes
    hb = [b for b in boxes if b["w"] > 4] or boxes
    # nested boxes repeat: keep the smallest ones that are not inside another kept box
    hb.sort(key=lambda b: b["w"] * b["h"])
    keep = []
    for b in hb:
        if not any(abs(b["x"] - o["x"]) < 1 and abs(b["y"] - o["y"]) < 1 for o in keep):
            keep.append(b)
    return {"page": page, "line": target, "boxes": keep[:12]}


def backward(d, main, page, x, y):
    """A point on a PDF page (PDF points from the top-left) -> (file, line) in the source.
    Finds the text line (hbox) under or nearest the point, then the word-level record on that line nearest to the
    left of the point, which carries the most precise source line."""
    s = synctex(d, main)
    if not s or not s["recs"]:
        return None
    k, known = s["k"], {t for t, n in s["inputs"].items() if n}
    best, best_score = None, None
    for r in s["recs"]:
        if r[0] != page or r[8] != "(" or r[5] <= 0 or r[1] not in known:
            continue
        rx, ry, w, h, dp = (r[3] + s["xo"]) * k, (r[4] + s["yo"]) * k, r[5] * k, r[6] * k, r[7] * k
        dx = max(rx - x, 0, x - (rx + w))
        dy = max(ry - max(h, 6) - y, 0, y - (ry + dp))
        score = (dx * dx + 9 * dy * dy, w * (h + dp))
        if best_score is None or score < best_score:
            best, best_score = (r, rx, ry, w), score
    if not best:
        return None
    r, rx, ry, w = best
    pts = [p for p in s["recs"] if p[0] == page and p[8] in "xkg$h" and p[1] in known
           and abs((p[4] + s["yo"]) * k - ry) <= 1.5 and rx - 1 <= (p[3] + s["xo"]) * k <= rx + w + 1]
    if pts:
        left = [p for p in pts if (p[3] + s["xo"]) * k <= x + 2]
        p = max(left, key=lambda p: p[3]) if left else min(pts, key=lambda p: p[3])
        return {"file": s["inputs"][p[1]], "line": p[2]}
    return {"file": s["inputs"][r[1]], "line": r[2]}


# ---------------------------------------------------------------- AI help
AI_PROMPTS = {
    "polish": "Improve the clarity, flow and grammar of this passage from a physics research paper. Keep the meaning, "
              "the author's voice, every citation, label, reference and equation exactly as they are. Do not add claims.",
    "shorten": "Make this passage from a research paper about 30% shorter without losing any technical content. Keep all "
               "LaTeX commands, citations, labels and equations intact.",
    "expand": "Expand this passage from a research paper into fuller, well-argued prose. Mark any statement that needs a "
              "citation with \\cite{TODO}. Keep existing LaTeX intact. Do not invent results or numbers.",
    "latex": "Convert this into correct, idiomatic LaTeX (amsmath). Use equation/align environments for display maths, "
             "\\mathbf or \\bm for vectors, and \\label{} for numbered equations.",
    "fix": "This LaTeX does not compile. Using the error message, return a corrected version of the snippet with the "
           "smallest change that fixes it.",
    "explain": "Explain, briefly and concretely, what this LaTeX error means and how to fix it.",
}


TYPST_PROMPTS = {
    "latex": "Convert this into correct, idiomatic Typst markup. Use $ ... $ with spaces inside for display maths, "
             "bold vectors with bold(v), and a <label> after a numbered equation.",
    "fix": "This Typst does not compile. Using the error message, return a corrected version of the snippet with the "
           "smallest change that fixes it.",
    "explain": "Explain, briefly and concretely, what this Typst error means and how to fix it.",
}


def ai_prompt(action, text, instruction="", error="", context="", typst=False):
    if action not in AI_PROMPTS and not instruction:
        raise ValueError("Unknown action.")
    task = (TYPST_PROMPTS.get(action) if typst else None) or AI_PROMPTS.get(action) or instruction
    if typst and action in ("shorten", "expand"):
        task = task.replace("LaTeX commands", "Typst markup").replace("existing LaTeX", "existing Typst markup").replace("\\cite{TODO}", "@TODO")
    if instruction and action in AI_PROMPTS:
        task += "\nAlso: " + instruction
    parts = [task]
    if error:
        parts.append("Error message:\n" + error[:4000])
    if context:
        parts.append("Surrounding text (for context only, do not return it):\n" + context[:6000])
    parts.append("Text:\n<<<\n" + text[:20000] + "\n>>>")
    if action == "explain":
        parts.append("Answer in a few short sentences of plain prose.")
    else:
        parts.append("Return ONLY the replacement %s, with no explanation and no code fences." % ("Typst" if typst else "LaTeX"))
    return "\n\n".join(parts)


def clean_ai(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:latex|tex|typst|typ)?\s*\n", "", t)
    t = re.sub(r"\n?```\s*$", "", t)
    if t.startswith("<<<") and t.endswith(">>>"):
        t = t[3:-3].strip()
    return t


def save_upload(d, rel, b64):
    data = base64.b64decode(b64 or "")
    if len(data) > MAX_FILE:
        raise ValueError("Files over 50 MB are not supported.")
    dest = safe(d, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(dest), delete=False) as f:
        f.write(data)
    os.replace(f.name, dest)
    return len(data)
