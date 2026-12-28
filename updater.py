"""Updates: Settings -> Updates looks for a newer Research Desk among the project's GitHub releases and installs it.

Nothing is replaced until the new version has been downloaded, checked against its SHA-256 and tried: it is started on a
spare port with a copy of the desk's database. Then the program folder is swapped (the old one and a database snapshot
are kept in ~/.research-desk/updates) and the server restarts itself. A version that does not come up is taken back out.
Your data (the rest of ~/.research-desk and your Research Desk folder) is never touched. The only request sent is for the
public list of releases; nothing about you or the desk goes with it."""
import compileall
import hashlib
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile

API = "https://api.github.com/repos/SanbedDas/research-desk/releases?per_page=20"
MAX_ZIP = 200 * 1024 * 1024
DAY = 86400
CTX = {}
NOW = {"phase": "", "error": ""}  # what an update under way is doing
LOCK = threading.Lock()
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def setup(app_dir, data_dir, db_path, version, log, notify, config, busy, before_restart):
    CTX.update(app=app_dir, data=data_dir, db=db_path, version=version, log=log, notify=notify, config=config, busy=busy,
               before_restart=before_restart)


def _dir(*p):
    d = os.path.join(CTX["data"], "updates")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, *p)


def _read(name):
    try:
        with open(_dir(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write(name, d):
    with open(_dir(name + ".tmp"), "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(_dir(name + ".tmp"), _dir(name))


def vt(v):
    m = re.match(r"v?(\d+)\.(\d+)(?:\.(\d+))?$", str(v or "").strip())
    return tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)


def _safe_url(u):  # https only; a server on this computer for the tests
    return u.startswith("https://") or re.match(r"http://127\.0\.0\.1:\d+/", u)


def _open(url, accept="*/*", timeout=20):
    if not _safe_url(url):
        raise ValueError("Updates are downloaded over https only.")
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ResearchDesk", "Accept": accept}), timeout=timeout)


# ---------------------------------------------------------------- looking
def why_not():
    """Why this desk cannot update itself, or ''."""
    app = CTX["app"]
    if os.path.exists(os.path.join(app, ".git")) or os.path.islink(os.path.join(CTX["data"], "app")):
        return "This desk runs from a source folder. Update it with git."
    if os.path.realpath(app) != os.path.realpath(os.path.join(CTX["data"], "app")):
        return "This desk was not set up by the installer. Update it the way you installed it."
    if not os.access(app, os.W_OK):
        return "The program folder cannot be written: " + app
    return ""


def look():
    """Ask GitHub for the releases; remember the newest that is newer than this desk, with the notes of all in between."""
    try:
        with _open(CTX["config"]().get("update_api") or API, "application/vnd.github+json") as r:
            rel = json.loads(r.read(4 << 20).decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ValueError("GitHub is limiting requests from your network. Try again in an hour." if e.code in (403, 429)
                         else "GitHub answered with an error (%d)." % e.code)
    except (OSError, ValueError) as e:
        raise ValueError("Could not reach GitHub. Check your connection and try again. (%s)" % str(getattr(e, "reason", e))[:120])
    newer = []
    for r in rel if isinstance(rel, list) else []:
        v = str(r.get("tag_name") or "").lstrip("v")
        if r.get("draft") or r.get("prerelease") or vt(v) <= vt(CTX["version"]):
            continue
        a = next((a for a in r.get("assets") or [] if a.get("name") == "research-desk-%s.zip" % v), None)
        sha = str((a or {}).get("digest") or "")
        if a and re.fullmatch(r"sha256:[0-9a-f]{64}", sha):
            newer.append({"version": v, "notes": str(r.get("body") or "")[:20000], "date": str(r.get("published_at") or "")[:10],
                          "url": a["browser_download_url"], "sha256": sha[7:], "size": int(a.get("size") or 0)})
    newer.sort(key=lambda x: vt(x["version"]), reverse=True)
    s = _read("state.json")
    s["checked"] = time.time()
    s["latest"] = dict(newer[0], notes=[{k: n[k] for k in ("version", "date", "notes")} for n in newer]) if newer else None
    _write("state.json", s)
    return status()


def latest():
    """The newer version found last time, or None (also once it is installed)."""
    n = _read("state.json").get("latest")
    return n if n and vt(n["version"]) > vt(CTX["version"]) else None


def status():
    s, n = _read("state.json"), latest()
    prev = _read("previous.json")
    return {"version": CTX["version"], "checked": s.get("checked"), "auto": s.get("auto", True), "blocked": why_not(),
            "latest": n and {k: n[k] for k in ("version", "date", "size", "notes")}, "phase": NOW["phase"], "error": NOW["error"],
            "last": s.get("last"), "back": prev.get("version") if os.path.isdir(_dir("previous")) and prev.get("version") != CTX["version"] else None}


def set_auto(on):
    _write("state.json", dict(_read("state.json"), auto=bool(on)))
    return status()


def daily():
    """Look once a day, unless turned off; say so once for each new version. Never installs by itself."""
    time.sleep(120)
    while True:
        try:
            s = _read("state.json")
            if s.get("auto", True) and not why_not() and time.time() - (s.get("checked") or 0) > DAY:
                n = look()["latest"]
                s = _read("state.json")
                if n and s.get("told") != n["version"]:
                    _write("state.json", dict(s, told=n["version"]))
                    CTX["notify"]("Research Desk %s is available" % n["version"], "Settings → Updates has what is new, and installs it.")
        except Exception as e:  # noqa: BLE001  (offline: tomorrow)
            CTX["log"]("updates: %s" % e)
        time.sleep(3600)


# ---------------------------------------------------------------- installing
def _phase(t):
    NOW["phase"] = t
    CTX["log"]("update: " + t)


def _wipe(*names):
    for n in names:
        p = _dir(n)
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.path.exists(p) and os.remove(p)


def _files(root):
    return {os.path.relpath(os.path.join(d, f), root) for d, ds, fs in os.walk(root) for f in fs
            if "__pycache__" not in d.split(os.sep) and f != ".DS_Store"}


def _same(a, b):
    try:
        with open(a, "rb") as x, open(b, "rb") as y:
            return x.read() == y.read()
    except OSError:
        return False


def _download(n):
    h, got = hashlib.sha256(), 0
    with _open(n["url"], timeout=60) as r, open(_dir("new.zip"), "wb") as f:
        while True:
            b = r.read(1 << 18)
            if not b:
                break
            got += len(b)
            if got > MAX_ZIP:
                raise ValueError("The download is larger than an update should be.")
            h.update(b)
            f.write(b)
            if n["size"]:
                NOW["phase"] = "Downloading %d%%" % min(100, 100 * got // n["size"])
    if h.hexdigest() != n["sha256"]:
        raise ValueError("The download does not match its checksum, so it was not used. Try again.")


def _unpack(n):
    stage = _dir("stage")
    with zipfile.ZipFile(_dir("new.zip")) as z:
        for i in z.infolist():
            p = i.filename.replace("\\", "/")
            if p.startswith("/") or ":" in p or ".." in p.split("/") or (i.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("The download has an unsafe file name, so it was not used.")
        if sum(i.file_size for i in z.infolist()) > 4 * MAX_ZIP:
            raise ValueError("The download unpacks to more than an update should.")
        z.extractall(stage)
        for i in z.infolist():  # zipfile drops the "may be run" mark of scripts
            if (i.external_attr >> 16) & 0o100:
                os.chmod(os.path.join(stage, i.filename), 0o755)
    try:
        with open(os.path.join(stage, "VERSION"), encoding="utf-8") as f:
            v = f.read().strip()
    except OSError:
        v = ""
    if v != n["version"] or not all(os.path.isfile(os.path.join(stage, f)) for f in ("desk.py", "updater.py", "static/common.js")):
        raise ValueError("The download is not a complete Research Desk %s." % n["version"])
    if not compileall.compile_dir(stage, quiet=2, maxlevels=0):
        raise ValueError("The new version has a file this computer's Python (%s) cannot read." % sys.version.split()[0])
    shutil.rmtree(os.path.join(stage, "__pycache__"), ignore_errors=True)
    return stage


def _packages(stage):
    """Python packages the new version needs, when its list changed. Sharing's are optional, as in the installer."""
    for f, must in (("requirements.txt", True), ("requirements-sharing.txt", False)):
        new = os.path.join(stage, f)
        if not os.path.isfile(new) or _same(new, os.path.join(CTX["app"], f)):
            continue
        _phase("Installing what it needs")
        p = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", new], capture_output=True,
                           text=True, timeout=900, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        if p.returncode:
            CTX["log"]("update: pip: " + (p.stderr or "")[-800:])
            if must:
                raise ValueError("Python packages it needs could not be installed. The details are in desk.log.")


def _snapshot(dst):
    src, out = sqlite3.connect(CTX["db"], timeout=30), sqlite3.connect(dst)
    try:
        src.backup(out)
    finally:
        src.close()
        out.close()
    os.chmod(dst, 0o600)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _answers(port, version, path="/api/version"):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=5) as r:
            b = r.read()
            return r.status == 200 and (path != "/api/version" or json.loads(b.decode("utf-8"))["v"].split("-")[0] == version)
    except (OSError, ValueError, KeyError):
        return False


def _try(stage, version):
    """Start the new version by itself: a spare port, a copy of the database, no background work (RESEARCH_DESK_TRIAL)."""
    home = _dir("trial")
    os.makedirs(home, mode=0o700)
    if os.path.isfile(CTX["db"]):
        _snapshot(os.path.join(home, "desk.sqlite3"))
    port = _free_port()
    with open(os.path.join(home, "config.json"), "w", encoding="utf-8") as f:
        json.dump({"port": port, "storage": {"root": os.path.join(home, "files")}, "feynman_bin": os.path.join(home, "none")}, f)
    env = dict(os.environ, RESEARCH_DESK_HOME=home, RESEARCH_DESK_TRIAL="1", PYTHONDONTWRITEBYTECODE="1")
    with open(_dir("trial.log"), "wb") as out:
        p = subprocess.Popen([sys.executable, os.path.join(stage, "desk.py"), "serve"], env=env, cwd=stage, stdin=subprocess.DEVNULL,
                             stdout=out, stderr=out, creationflags=NO_WINDOW)
        try:
            end, ok = time.time() + 90, False
            while time.time() < end and p.poll() is None and not ok:
                time.sleep(.5)
                ok = _answers(port, version)
            ok = ok and all(_answers(port, version, u) for u in ("/home", "/library", "/settings", "/api/home", "/common.js"))
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(10)
    if not ok:
        with open(_dir("trial.log"), encoding="utf-8", errors="replace") as f:
            CTX["log"]("update: the trial run failed: " + f.read()[-1500:])
        raise ValueError("Version %s did not start in a trial run on this computer, so nothing was changed. The details are in desk.log." % version)


def _put(src, dst):
    """Put src's files into the program folder dst, each replaced whole. Files that dst's own release brought (files.txt)
    and src does not have are removed; a file you put there yourself stays."""
    new = _files(src)
    try:
        with open(os.path.join(dst, "files.txt"), encoding="utf-8") as f:
            shipped = {os.path.normpath(x) for x in f.read().split("\n") if x}
    except OSError:
        shipped = set()
    for f in sorted(new):
        a, b = os.path.join(src, f), os.path.join(dst, f)
        if _same(a, b):
            continue
        os.makedirs(os.path.dirname(b), exist_ok=True)
        shutil.copy2(a, b + ".new")
        os.replace(b + ".new", b)
    for f in (_files(dst) & shipped) - new:
        os.remove(os.path.join(dst, f))
    for d, ds, fs in os.walk(dst, topdown=False):
        if os.path.basename(d) == "__pycache__":
            shutil.rmtree(d, ignore_errors=True)
        elif d != dst and not os.listdir(d):
            os.rmdir(d)


def _mac_window():
    """The Mac app is a small window program of its own, built from mac/: built again only when that changed."""
    if sys.platform != "darwin" or not os.path.isdir(_dir("previous", "mac")):
        return
    new, old = os.path.join(CTX["app"], "mac"), _dir("previous", "mac")
    if _files(new) == _files(old) and all(_same(os.path.join(new, f), os.path.join(old, f)) for f in _files(new)):
        return
    if CTX["data"] != os.path.expanduser("~/.research-desk"):
        return  # a test desk has no window of its own
    _phase("Building the new window")
    p = subprocess.run(["/bin/bash", os.path.join(new, "build-app.sh"), CTX["app"], CTX["data"], str(CTX["config"]()["port"])],
                       capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    if p.returncode:
        CTX["log"]("update: the window was not rebuilt; the old one still works: " + (p.stderr or "")[-500:])


def _install(n):
    try:
        _wipe("stage", "trial", "new.zip")
        need = 3 * n["size"] + 3 * (os.path.getsize(CTX["db"]) if os.path.isfile(CTX["db"]) else 0) + (100 << 20)
        if shutil.disk_usage(CTX["data"]).free < need:
            raise ValueError("There is not enough free space: about %d MB is needed." % (need >> 20))
        _phase("Downloading")
        _download(n)
        _phase("Checking the download")
        stage = _unpack(n)
        _packages(stage)
        _phase("Trying the new version")
        _try(stage, n["version"])
        busy = CTX["busy"]()
        if busy:
            raise ValueError(busy)
        _phase("Installing")
        _wipe("previous", "previous.sqlite3")
        shutil.copytree(CTX["app"], _dir("previous"), ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        if os.path.isfile(CTX["db"]):
            _snapshot(_dir("previous.sqlite3"))
        _write("previous.json", {"version": CTX["version"]})
        _write("pending.json", {"from": CTX["version"], "to": n["version"], "tries": 0})
        try:
            _put(stage, CTX["app"])
        except BaseException:
            _put(_dir("previous"), CTX["app"])
            _wipe("pending.json")
            raise
        try:
            _mac_window()
        except (OSError, subprocess.SubprocessError) as e:
            CTX["log"]("update: the window was not rebuilt; the old one still works: %s" % e)
        _wipe("stage", "trial", "new.zip")
        _phase("Restarting")
        _restart(n["version"])
    except Exception as e:  # noqa: BLE001
        CTX["log"]("update failed: %r" % e)
        NOW.update(phase="", error=str(e) if isinstance(e, ValueError) else "The update did not finish, and nothing was changed: %s" % str(e)[:200])
        _wipe("stage", "trial", "new.zip")
        LOCK.release()


def install():
    if why_not():
        raise ValueError(why_not())
    n = latest()
    if not n:
        raise ValueError("Look for updates first.")
    busy = CTX["busy"]()
    if busy:
        raise ValueError(busy)
    if not LOCK.acquire(blocking=False):
        raise ValueError("An update is already under way.")
    NOW.update(phase="Starting", error="")
    threading.Thread(target=_install, args=(n,), daemon=True).start()
    return status()


# ---------------------------------------------------------------- restarting, and going back
def _spawn():  # Windows
    return subprocess.Popen([sys.executable, os.path.join(CTX["app"], "desk.py"), "serve"], cwd=CTX["app"], stdin=subprocess.DEVNULL, close_fds=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def _restart(version):
    time.sleep(1.5)  # the page asks once more and learns that the desk is restarting
    CTX["before_restart"]()
    if os.name != "nt":  # the same process becomes the new version, so launchd and systemd see nothing
        os.execv(sys.executable, [sys.executable, os.path.join(CTX["app"], "desk.py"), "serve"])
    p, port = _spawn(), CTX["config"]()["port"]  # Windows: this process waits until the new one answers
    end = time.time() + 90
    while time.time() < end and p.poll() is None:
        if _answers(port, version):
            os._exit(0)
        time.sleep(1)
    if p.poll() is None:
        p.kill()
    if _read("pending.json"):
        _take_back()
        _spawn()
    os._exit(0)


def _take_back():
    """Put the previous version's program files back. Data stays as it is."""
    p = _read("pending.json")
    _put(_dir("previous"), CTX["app"])
    _wipe("pending.json")
    s = _read("state.json")
    s["last"] = {"ok": False, "from": p.get("from"), "to": p.get("to"), "at": time.time()}
    _write("state.json", s)
    CTX["log"]("update: %s did not start; back on %s" % (p.get("to"), p.get("from")))


def go_back():
    """Settings -> Updates -> Go back: the version before the last update, on the data as it is now."""
    v = status()["back"]
    if not v:
        raise ValueError("There is no earlier version to go back to.")
    busy = why_not() or CTX["busy"]()
    if busy:
        raise ValueError(busy)
    if not LOCK.acquire(blocking=False):
        raise ValueError("An update is already under way.")
    try:
        _put(_dir("previous"), CTX["app"])
    except OSError as e:
        LOCK.release()
        raise ValueError("Could not go back: %s" % e)
    NOW.update(phase="Restarting", error="")
    threading.Thread(target=_restart, args=(v,), daemon=True).start()
    return status()


def boot():
    """At start-up: a new version that has now failed to stay up twice is taken back out."""
    p = _read("pending.json")
    if not p:
        return
    p["tries"] = p.get("tries", 0) + 1
    if p["tries"] > 2 and os.path.isdir(_dir("previous")):
        _take_back()
        if os.name != "nt":
            os.execv(sys.executable, [sys.executable, os.path.join(CTX["app"], "desk.py"), "serve"])
        _spawn()
        os._exit(0)
    _write("pending.json", p)


def came_up():
    """A few seconds after the server started: the new version is good."""
    time.sleep(8)
    p = _read("pending.json")
    if p:
        _wipe("pending.json", "trial.log")
        _write("state.json", dict(_read("state.json"), last={"ok": True, "from": p.get("from"), "to": p.get("to"), "at": time.time()}))
        CTX["log"]("updated from %s to %s" % (p.get("from"), p.get("to")))
