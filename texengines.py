"""LaTeX engines for Write: find TeX installations, install TinyTeX or Tectonic for the app, install missing packages,
and run a compile with whichever engine a project asks for (pdfLaTeX, XeLaTeX, LuaLaTeX or Tectonic).

A "distribution" is a folder of TeX programs (TeX Live, MacTeX, MiKTeX, TinyTeX). Research Desk can install TinyTeX
itself into its data folder; anything already on the computer is found too.
"""
import glob
import hashlib
import os
import platform
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.request

import platforms

ENGINES = ("pdflatex", "xelatex", "lualatex")
ENGINE_NAMES = {"pdflatex": "pdfLaTeX", "xelatex": "XeLaTeX", "lualatex": "LuaLaTeX", "tectonic": "Tectonic (XeTeX)"}

# TinyTeX-1 (TinyTeX plus the most used packages), pinned, with the SHA-256 digests GitHub publishes for each file.
TINYTEX_VERSION = "2026.10"
TINYTEX_ASSETS = {
    ("Darwin", "arm64"): ("TinyTeX-1-darwin-v2026.10.tar.xz", "e40c294efae81026d8cc8d12c09d2dd456d268efe7fe092410478bc1973fd40f"),
    ("Darwin", "x86_64"): ("TinyTeX-1-darwin-v2026.10.tar.xz", "e40c294efae81026d8cc8d12c09d2dd456d268efe7fe092410478bc1973fd40f"),
    ("Linux", "x86_64"): ("TinyTeX-1-linux-x86_64-v2026.10.tar.xz", "4d519d6236ee6798e3ec0d8e2093d1fda01aeb267aa22c2a5586d76bcfce6566"),
    ("Linux", "x86_64", "musl"): ("TinyTeX-1-linuxmusl-x86_64-v2026.10.tar.xz", "118ddae121d25998625799690c732ebf49e583d0a86ebf27d45b52c2a4d4deeb"),
    ("Linux", "aarch64"): ("TinyTeX-1-linux-arm64-v2026.10.tar.xz", "1bc5465c7a7c6f13e13c1b54a52147577eb3f389033af0444bc097698eb6653f"),
    ("Windows", "AMD64"): ("TinyTeX-1-windows-v2026.10.exe", "36c329c644683d981a668419d13c8804696e2816ae4d287ad755788fee231a31"),
}
TINYTEX_URL = "https://github.com/rstudio/tinytex-releases/releases/download/v%s/%s"

DEFAULTS = {
    "engine": "auto",        # auto | pdflatex | xelatex | lualatex | tectonic
    "distribution": "auto",  # auto | a distribution id from distributions()
    "bib": "auto",           # auto | bibtex | biber | none
    "index": True,           # run makeindex when the document makes an index
    "passes": 4,             # most engine runs per compile (stops early once references settle)
    "shell_escape": "off",   # off | restricted | on
    "synctex": True,
    "auto_install": True,    # install missing packages with tlmgr (TinyTeX / user TeX Live)
    "extra_args": "",        # extra engine options, e.g. "-8bit"
    "runner": "builtin",     # builtin | latexmk
    "timeout": 240,
    "output_name": "",       # PDF file name when saving; empty = the project name
    "sync_dir": "",          # folder kept updated after every successful compile
    "sync_what": "pdf",      # pdf | sources | all
}


def merge(*layers):
    out = dict(DEFAULTS)
    for layer in layers:
        for k, v in (layer or {}).items():
            if k in DEFAULTS and v is not None:
                out[k] = v
    return clean(out)


def clean(s):
    """Validate settings so nothing odd reaches a command line."""
    s = dict(s)
    if s["engine"] not in ("auto", "tectonic") + ENGINES:
        s["engine"] = "auto"
    if s["bib"] not in ("auto", "bibtex", "biber", "none"):
        s["bib"] = "auto"
    if s["shell_escape"] not in ("off", "restricted", "on"):
        s["shell_escape"] = "off"
    if s["runner"] not in ("builtin", "latexmk"):
        s["runner"] = "builtin"
    if s["sync_what"] not in ("pdf", "sources", "all"):
        s["sync_what"] = "pdf"
    s["passes"] = max(1, min(8, int(s.get("passes") or 4)))
    s["timeout"] = max(30, min(3600, int(s.get("timeout") or 240)))
    s["output_name"] = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", str(s.get("output_name") or ""))[:120].strip()
    for b in ("index", "synctex", "auto_install"):
        s[b] = bool(s[b])
    s["extra_args"] = str(s.get("extra_args") or "")[:300]
    s["distribution"] = str(s.get("distribution") or "auto")[:300]
    s["sync_dir"] = str(s.get("sync_dir") or "")[:1000]
    return s


def extra_args(text):
    """Extra engine options: only -options, never file names or shell syntax."""
    try:
        parts = shlex.split(text or "", posix=not platforms.IS_WIN)
    except ValueError:
        raise ValueError("The extra options could not be read (check the quotes).")
    for p in parts:
        if not re.fullmatch(r"--?[A-Za-z0-9][\w-]*(=[\w.:/\\-]*)?", p) or re.match(r"--?(shell-escape|shell-restricted|no-shell-escape|enable-write18|disable-write18|restrict-write18|output-directory|jobname|aux-directory)", p):
            raise ValueError("Extra option %r is not allowed. Use -options only; shell escape has its own setting." % p)
    return parts


# ---------------------------------------------------------------- finding TeX
def tinytex_home(data_dir):
    """Where the app keeps its own TinyTeX. TeX on Windows dislikes spaces and non-ASCII characters in its own path."""
    d = os.path.join(data_dir, "tinytex")
    if platforms.IS_WIN and not re.fullmatch(r"[!-~]+", d):
        d = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "research-desk", "tinytex")
    return d


def _bin_dirs(cfg, data_dir):
    """Candidate TeX bin folders, most specific first: (id, label, path)."""
    out = []
    if cfg.get("tex_bin_dir"):
        out.append(("custom", "Custom (config.json)", cfg["tex_bin_dir"]))
    for b in sorted(glob.glob(os.path.join(tinytex_home(data_dir), "bin", "*"))):
        out.append(("app-tinytex", "TinyTeX (installed by Research Desk)", b))
    home = os.path.expanduser("~")
    pats = []
    if platforms.IS_MAC:
        pats += [("mactex", "MacTeX / TeX Live", "/Library/TeX/texbin"),
                 ("tinytex", "TinyTeX", os.path.join(home, "Library/TinyTeX/bin/*"))]
    if platforms.IS_LINUX:
        pats += [("tinytex", "TinyTeX", os.path.join(home, ".TinyTeX/bin/*"))]
    if platforms.IS_WIN:
        la, ad, pf = os.environ.get("LOCALAPPDATA", ""), os.environ.get("APPDATA", ""), os.environ.get("ProgramFiles", r"C:\Program Files")
        pats += [("miktex", "MiKTeX", os.path.join(la, r"Programs\MiKTeX\miktex\bin\x64")),
                 ("miktex", "MiKTeX", os.path.join(pf, r"MiKTeX\miktex\bin\x64")),
                 ("tinytex", "TinyTeX", os.path.join(ad, r"TinyTeX\bin\windows")),
                 ("texlive", "TeX Live", r"C:\texlive\*\bin\windows"), ("texlive", "TeX Live", r"C:\texlive\*\bin\win64")]
    pats += [("texlive", "TeX Live", "/usr/local/texlive/*/bin/*"), ("texlive", "TeX Live", os.path.join(home, "texlive/*/bin/*"))]
    for i, lab, pat in pats:
        for b in sorted(glob.glob(pat), reverse=True):
            out.append((i, lab, b))
    w = shutil.which("pdflatex") or shutil.which("xelatex") or shutil.which("lualatex")
    if w:
        out.append(("path", "TeX on PATH", os.path.dirname(os.path.realpath(w))))
    return out


def _tool(bindir, name):
    for n in ([name + ".exe", name + ".bat", name + ".cmd"] if platforms.IS_WIN else [name]):
        p = os.path.join(bindir, n)
        if os.path.isfile(p) and (platforms.IS_WIN or os.access(p, os.X_OK)):
            return p
    return None


_DIST_CACHE = {"at": 0, "key": None, "val": None}


def distributions(cfg, data_dir, fresh=False):
    key = (cfg.get("tex_bin_dir"), data_dir)
    if not fresh and _DIST_CACHE["key"] == key and time.time() - _DIST_CACHE["at"] < 30:
        return _DIST_CACHE["val"]
    seen, out = set(), []
    for did, label, b in _bin_dirs(cfg, data_dir):
        try:
            real = os.path.realpath(b)
        except OSError:
            continue
        if real in seen or not os.path.isdir(real):
            continue
        engines = {e: _tool(real, e) for e in ENGINES}
        engines = {k: v for k, v in engines.items() if v}
        if not engines:
            continue
        seen.add(real)
        tools = {t: _tool(real, t) for t in ("bibtex", "biber", "makeindex", "latexmk", "tlmgr", "kpsewhich")}
        tlmgr = tools.get("tlmgr")
        writable = bool(tlmgr) and os.access(os.path.dirname(os.path.dirname(real)), os.W_OK)
        uid = did if did in ("app-tinytex", "custom") else "%s:%s" % (did, real)
        out.append({"id": uid, "label": label, "bin": real, "engines": engines,
                    "tools": {k: v for k, v in tools.items() if v}, "can_install_packages": writable or did == "miktex",
                    "miktex": did == "miktex", "version": _tex_version(engines)})
    _DIST_CACHE.update(at=time.time(), key=key, val=out)
    return out


_VER = {}


def _tex_version(engines):
    p = engines.get("pdflatex") or next(iter(engines.values()))
    if p not in _VER:
        try:
            first = subprocess.run([p, "--version"], capture_output=True, text=True, timeout=20,
                                   creationflags=platforms.NO_WINDOW).stdout.splitlines()[0]
            m = re.search(r"\(([^)]*(TeX Live|MiKTeX)[^)]*)\)", first)
            _VER[p] = m.group(1) if m else first[:80]
        except (OSError, subprocess.SubprocessError, IndexError):
            _VER[p] = ""
    return _VER[p]


def pick(cfg, data_dir, settings, tectonic_path):
    """Choose the engine and distribution for a compile: (engine, dist or None). Raises ValueError with advice."""
    dists = distributions(cfg, data_dir)
    want = settings["engine"]
    if want == "auto":
        want = "pdflatex" if any("pdflatex" in d["engines"] for d in dists) else ("tectonic" if tectonic_path else "pdflatex")
    if want == "tectonic":
        if not tectonic_path:
            raise ValueError("Tectonic is not installed. Install it from Write's LaTeX engines panel, or choose another engine.")
        return "tectonic", None
    pool = [d for d in dists if want in d["engines"]]
    if settings["distribution"] != "auto":
        pool = [d for d in pool if d["id"] == settings["distribution"]] or pool
    if not pool:
        raise ValueError("%s is not installed. Install TinyTeX from Write's LaTeX engines panel (it adds pdfLaTeX, "
                         "XeLaTeX and LuaLaTeX), or install TeX Live / MacTeX / MiKTeX." % ENGINE_NAMES[want])
    return want, pool[0]


# ---------------------------------------------------------------- installing TinyTeX
INSTALL = {"state": "idle", "message": "", "bytes": 0, "total": 0, "error": ""}


def _asset():
    sysname, mach = platform.system(), platform.machine()
    if sysname == "Linux" and mach == "x86_64" and not platform.libc_ver()[0]:
        return TINYTEX_ASSETS.get(("Linux", "x86_64", "musl"))
    return TINYTEX_ASSETS.get((sysname, mach))


def can_install_tinytex():
    return _asset() is not None


def install_tinytex_bg(data_dir):
    if INSTALL["state"] == "running":
        return
    INSTALL.update(state="running", message="Starting…", bytes=0, total=0, error="")
    threading.Thread(target=_install_tinytex, args=(data_dir,), daemon=True).start()


def _install_tinytex(data_dir):
    try:
        asset = _asset()
        if not asset:
            raise ValueError("There is no TinyTeX build for %s %s." % (platform.system(), platform.machine()))
        name, digest = asset
        dest = tinytex_home(data_dir)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        work = tempfile.mkdtemp(prefix="tinytex-", dir=os.path.dirname(dest))
        try:
            file = os.path.join(work, name)
            INSTALL["message"] = "Downloading TinyTeX %s…" % TINYTEX_VERSION
            req = urllib.request.Request(TINYTEX_URL % (TINYTEX_VERSION, name), headers={"User-Agent": "research-desk"})
            for attempt in range(3):  # a dropped connection is worth another try
                h = hashlib.sha256()
                INSTALL["bytes"] = 0
                try:
                    with urllib.request.urlopen(req, timeout=120) as r, open(file, "wb") as f:
                        INSTALL["total"] = int(r.headers.get("Content-Length") or 0)
                        while True:
                            chunk = r.read(1 << 20)
                            if not chunk:
                                break
                            f.write(chunk)
                            h.update(chunk)
                            INSTALL["bytes"] += len(chunk)
                    break
                except OSError as e:
                    if attempt == 2:
                        raise RuntimeError(download_problem(e)) from e
                    INSTALL["message"] = "Connection dropped; trying again…"
                    time.sleep(3 * (attempt + 1))
            if h.hexdigest() != digest:
                raise ValueError("The download did not match its published checksum; nothing was installed.")
            INSTALL["message"] = "Unpacking…"
            out = os.path.join(work, "x")
            os.makedirs(out)
            if name.endswith(".exe"):  # a self-extracting archive; -y unpacks into the current folder
                subprocess.run([file, "-y"], cwd=out, check=True, timeout=1800, creationflags=platforms.NO_WINDOW)
            else:
                with tarfile.open(file) as t:
                    members = [m for m in t.getmembers() if not os.path.isabs(m.name) and ".." not in m.name.split("/")]
                    if hasattr(tarfile, "data_filter"):
                        t.extractall(out, members=members, filter="fully_trusted")
                    else:
                        t.extractall(out, members=members)
            top = next((os.path.join(out, x) for x in os.listdir(out) if os.path.isdir(os.path.join(out, x, "bin"))), None)
            if not top:
                raise ValueError("The TinyTeX archive did not have the expected layout.")
            if os.path.isdir(dest):
                shutil.rmtree(dest, ignore_errors=True)
            shutil.move(top, dest)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        INSTALL["message"] = "Setting up fonts…"
        tl = next((_tool(b, "tlmgr") for b in glob.glob(os.path.join(dest, "bin", "*"))), None)
        if tl:
            subprocess.run([tl, "postaction", "install", "script", "xetex"], capture_output=True, timeout=900,
                           creationflags=platforms.NO_WINDOW)
        distributions({}, data_dir, fresh=True)
        INSTALL.update(state="done", message="TinyTeX %s is installed." % TINYTEX_VERSION)
    except Exception as e:  # report every failure to the page
        INSTALL.update(state="error", error=str(e), message="")


def download_problem(e):
    """A download failure in words someone can act on, with the technical detail at the end."""
    text = str(getattr(e, "reason", e))
    if "SSL" in text or "CERTIFICATE" in text.upper() or "protocol version" in text:
        why = ("The secure connection to GitHub's download server (release-assets.githubusercontent.com) was refused. "
               "This usually means the network filters GitHub downloads (some campus, office and hotel networks do) or a "
               "proxy is in the way.")
    elif "timed out" in text or "Temporary failure" in text or "nodename" in text or "Name or service" in text:
        why = "GitHub could not be reached: the connection timed out or the name did not resolve. Check that you are online."
    elif "HTTP Error 404" in text:
        why = "GitHub no longer has this TinyTeX release. Update Research Desk to get the current one."
    else:
        why = "The download from GitHub failed."
    return (why + " Try another network (or a phone hotspot), or install a TeX distribution yourself (MacTeX, TeX Live or "
            "MiKTeX) and Write will find it. Detail: " + text)


def remove_tinytex(data_dir):
    shutil.rmtree(tinytex_home(data_dir), ignore_errors=True)
    distributions({}, data_dir, fresh=True)


# ---------------------------------------------------------------- packages
MISSING = [
    re.compile(r"LaTeX Error: File `([^']+)' not found"),
    re.compile(r"I can't find file `([^']+)'"),
    re.compile(r"Package \w+ Error: File `([^']+)' not found"),
    re.compile(r"! Font \\\S+=([A-Za-z0-9_-]+) at [\d.]+pt not loadable: Metric \(TFM\) file not found"),
    re.compile(r"I couldn't open (?:file name|style file) `?([^'\s]+?)'?$", re.M),
    re.compile(r"kpathsea: Running mktextfm ([A-Za-z0-9_-]+)"),
]


def missing_files(log):
    names = []
    for rx in MISSING:
        for m in rx.finditer(log or ""):
            n = m.group(1)
            if rx.pattern.startswith("! Font") or "mktextfm" in rx.pattern:
                n += ".tfm"
            elif "." not in n:
                n += ".tex"
            if n not in names:
                names.append(n)
    return names


def tlmgr(dist, args, timeout=900):
    tl = dist["tools"].get("tlmgr")
    if not tl:
        raise ValueError("This TeX installation has no package manager (tlmgr).")
    r = subprocess.run([tl] + args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       creationflags=platforms.NO_WINDOW, env=platforms.child_env())
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def packages_for(dist, files):
    """Which TeX Live packages provide these files (tlmgr search --global --file)."""
    pkgs = []
    for f in files:
        code, out = tlmgr(dist, ["search", "--global", "--file", "/" + os.path.basename(f)], timeout=300)
        cur = None
        for line in out.splitlines():
            if line and not line.startswith((" ", "\t")) and line.rstrip().endswith(":"):
                cur = line.rstrip()[:-1].strip()
            elif cur and line.strip().endswith("/" + os.path.basename(f)) and cur not in pkgs:
                pkgs.append(cur)
                break
    return [p for p in pkgs if re.fullmatch(r"[\w.+-]+", p)]


def install_packages(dist, pkgs):
    pkgs = [p for p in pkgs if re.fullmatch(r"[\w.+-]+", p)]
    if not pkgs:
        return 0, ""
    if dist.get("miktex"):
        mpm = _tool(dist["bin"], "mpm") or _tool(dist["bin"], "miktex")
        if not mpm:
            return 1, "MiKTeX's package manager was not found."
        args = ["--install=%s" % p for p in pkgs] if mpm.lower().endswith(("mpm.exe", "mpm")) else ["packages", "install"] + pkgs
        r = subprocess.run([mpm] + args, capture_output=True, text=True, timeout=900, creationflags=platforms.NO_WINDOW)
        return r.returncode, r.stdout + r.stderr
    code, out = tlmgr(dist, ["install"] + pkgs)
    # tlmgr.bat on Windows can exit 0 even when tlmgr refused to work, so read what it said as well
    if re.search(r"tlmgr itself needs to be updated|update-tlmgr-latest|Terminating; please see warning", out):
        # TeX Live only installs packages with an up-to-date tlmgr
        ucode, uout = tlmgr(dist, ["update", "--self"])
        out += "\n" + uout
        if ucode == 0:
            code, more = tlmgr(dist, ["install"] + pkgs)
            out += "\n" + more
    return code, out


# ---------------------------------------------------------------- running a compile
RERUN = re.compile(r"Rerun to get|Label\(s\) may have changed|Please \(re\)run Bib|Please rerun LaTeX|"
                   r"There were undefined (references|citations)|Rerun LaTeX|undefined references.*Rerun", re.I)


def mirror_folders(proj_dir):
    """\\include{sub/file} writes sub/file.aux into the output folder, so make the project's folders there too."""
    out_dir = os.path.join(proj_dir, ".out")
    os.makedirs(out_dir, exist_ok=True)
    for base, dirs, _ in os.walk(proj_dir):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        rel = os.path.relpath(base, proj_dir)
        if rel != ".":
            os.makedirs(os.path.join(out_dir, rel), exist_ok=True)
    return out_dir


def run(proj_dir, main, engine, dist, settings, log_cb=None):
    """Compile with pdflatex / xelatex / lualatex. Returns {code, console, installed, problems}."""
    out_dir = mirror_folders(proj_dir)
    stem = os.path.splitext(os.path.basename(main))[0]
    env = platforms.child_env()
    env["PATH"] = dist["bin"] + os.pathsep + env.get("PATH", "")
    sep = os.pathsep
    for var in ("TEXINPUTS", "BIBINPUTS", "BSTINPUTS"):
        env[var] = proj_dir + sep + out_dir + sep  # trailing separator keeps the default search path
    deadline = [time.time() + settings["timeout"]]  # package downloads extend it: they are not compile time
    console, installed, problems = [], [], []

    def call(argv, cwd):
        left = deadline[0] - time.time()
        if left <= 0:
            raise subprocess.TimeoutExpired(argv, 0)
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=left, env=env, creationflags=platforms.NO_WINDOW)
        console.append("$ " + " ".join(os.path.basename(argv[0]) if i == 0 else a for i, a in enumerate(argv)) + "\n"
                       + (r.stdout or "")[-6000:] + (r.stderr or "")[-3000:])
        return r.returncode

    flags = ["-interaction=nonstopmode", "-file-line-error", "-output-directory=" + out_dir]
    if settings["synctex"]:
        flags.append("-synctex=1")
    if dist.get("miktex"):
        flags.append({"off": "-disable-write18", "on": "-enable-write18", "restricted": "-restrict-write18"}[settings["shell_escape"]])
    else:
        flags.append({"off": "-no-shell-escape", "on": "-shell-escape", "restricted": "-shell-restricted"}[settings["shell_escape"]])
    flags += extra_args(settings["extra_args"])
    log_path = os.path.join(out_dir, stem + ".log")

    if settings["runner"] == "latexmk" and dist["tools"].get("latexmk"):
        prog = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}[engine]
        code = call([dist["tools"]["latexmk"], prog, "-f", "-outdir=" + out_dir] +
                    ["-latexoption=" + f for f in flags if not f.startswith("-output-directory")] + [main], proj_dir)
        return {"code": code, "console": "\n".join(console), "installed": installed, "problems": problems}

    for attempt in range(15):  # each missing package triggers an install and a fresh start (TeX stops at the first)
        code = call([dist["engines"][engine]] + flags + [main], proj_dir)
        log = _read(log_path)
        need = missing_files(log) if settings["auto_install"] and dist["can_install_packages"] else []
        if not need:
            break
        pkgs = packages_for(dist, need) if not dist.get("miktex") else [os.path.splitext(n)[0] for n in need]
        pkgs = [p for p in pkgs if p not in installed]
        if not pkgs:
            break
        console.append("Installing missing packages: %s" % ", ".join(pkgs))
        if log_cb:
            log_cb("Installing %s…" % ", ".join(pkgs))
        t_inst = time.time()
        icode, iout = install_packages(dist, pkgs)
        deadline[0] += time.time() - t_inst
        console.append(iout[-3000:])
        if icode == 0 and dist["tools"].get("kpsewhich") and not dist.get("miktex"):
            still = [n for n in need if not _kpsewhich(dist, n, env)]
            if still:  # the package manager said yes but TeX still cannot see the files
                icode = 1
                iout += "\nTeX still cannot find: " + ", ".join(still)
        if icode != 0:
            tail = [l for l in iout.splitlines() if l.strip()][-3:]
            problems.append("Could not install %s automatically: %s" % (", ".join(pkgs), " ".join(tail)[:300]))
            break
        installed += pkgs
    else:
        log = _read(log_path)

    # bibliography, index, then rerun until references settle
    aux = _read(os.path.join(out_dir, stem + ".aux"))
    bib = settings["bib"]
    if bib == "auto":
        bib = "biber" if os.path.exists(os.path.join(out_dir, stem + ".bcf")) else ("bibtex" if "\\bibdata" in aux else "none")
    ran_extra = False
    if bib == "bibtex" and "\\bibdata" in aux:
        tool = dist["tools"].get("bibtex") or _tool(dist["bin"], "bibtex8")
        if tool:
            for _ in range(3):  # a missing .bst installs like any other package
                call([tool, stem], out_dir)
                need = (missing_files(_read(os.path.join(out_dir, stem + ".blg")))
                        if settings["auto_install"] and dist["can_install_packages"] else [])
                pkgs = [p for p in (packages_for(dist, need) if need and not dist.get("miktex") else
                                    [os.path.splitext(n)[0] for n in need]) if p not in installed]
                if not pkgs:
                    break
                console.append("Installing missing packages: %s" % ", ".join(pkgs))
                t_inst = time.time()
                icode, iout = install_packages(dist, pkgs)
                deadline[0] += time.time() - t_inst
                console.append(iout[-3000:])
                if icode != 0:
                    problems.append("Could not install %s automatically." % ", ".join(pkgs))
                    break
                installed += pkgs
            ran_extra = True
    elif bib == "biber" and os.path.exists(os.path.join(out_dir, stem + ".bcf")):
        tool = dist["tools"].get("biber")
        if not tool and settings["auto_install"] and dist["can_install_packages"]:
            console.append("Installing biber…")
            t_inst = time.time()
            install_packages(dist, ["biber"])
            deadline[0] += time.time() - t_inst
            tool = _tool(dist["bin"], "biber")
        if tool:
            call([tool, "--input-directory=" + proj_dir, "--output-directory=" + out_dir, stem], out_dir)
            ran_extra = True
        else:
            problems.append("biber is not installed, so the bibliography was not built. Install it from Write's LaTeX engines panel.")
    if settings["index"] and os.path.exists(os.path.join(out_dir, stem + ".idx")) and dist["tools"].get("makeindex"):
        call([dist["tools"]["makeindex"], stem + ".idx"], out_dir)
        ran_extra = True
    passes = 1
    while passes < settings["passes"] and (ran_extra or RERUN.search(_read(log_path))):
        code = call([dist["engines"][engine]] + flags + [main], proj_dir)
        passes += 1
        ran_extra = False
    return {"code": code, "console": "\n".join(console), "installed": installed, "problems": problems}


def _kpsewhich(dist, name, env):
    try:
        r = subprocess.run([dist["tools"]["kpsewhich"], name], capture_output=True, text=True, timeout=60, env=env,
                           creationflags=platforms.NO_WINDOW)
        return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _read(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""
