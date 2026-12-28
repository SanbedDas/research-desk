"""Add-ons: separate apps (such as Research Travel) that the desk installs, runs and shows in its sidebar.

An add-on is a folder with an addon.json (see ADDONS.md). Its code lives in <desk>/addons/<id>, replaced on update; its
data lives in the Add-ons folder of Settings -> Your files, which updates and removal never touch. The desk starts each
enabled add-on's server as a child process, restarts it if it stops, runs its scheduled jobs, and shows its page in a
frame at the path its manifest names. An add-on already running on its port (started some other way) is used as it is.
"""
import hashlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

ID_RE = re.compile(r"[a-z][a-z0-9-]{1,40}")
MAX_ZIP = 50 * 1024 * 1024
LOCK = threading.RLock()
PROCS = {}      # id -> Popen started by the desk
FAILS = {}      # id -> [times it stopped on its own]
STUCK = set()   # ids whose port is held by a program that does not answer
CTX = {}        # data_dir, version, log, storage


def setup(data_dir, version, log, storage):
    CTX.update(data_dir=data_dir, version=version, log=log, storage=storage)


def code_root():
    return os.path.join(CTX["data_dir"], "addons")


def _state_path():
    return os.path.join(CTX["data_dir"], "addons.json")


def _state():
    try:
        with open(_state_path(), encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(s):
    tmp = _state_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, _state_path())


def _vt(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "0"))[:3])


# ---------------------------------------------------------------- manifests
def check_manifest(m):
    """The manifest, cleaned, or ValueError saying what is wrong."""
    if not isinstance(m, dict):
        raise ValueError("addon.json is not an object.")
    aid = str(m.get("id") or "")
    if not ID_RE.fullmatch(aid):
        raise ValueError("addon.json: id must be lower-case letters, digits and dashes.")
    for k in ("name", "version", "entry"):
        if not isinstance(m.get(k), str) or not m[k].strip():
            raise ValueError("addon.json: %s is missing." % k)
    if not re.fullmatch(r"[A-Za-z0-9_./-]+\.py", m["entry"]) or ".." in m["entry"]:
        raise ValueError("addon.json: entry must be a .py file inside the add-on.")
    port = m.get("port")
    if not isinstance(port, int) or not 1024 < port < 65536:
        raise ValueError("addon.json: port must be a number from 1025 to 65535.")
    if _vt(m.get("desk_min")) > _vt(CTX.get("version")):
        raise ValueError("%s needs Research Desk %s or newer (this is %s)." % (m["name"], m["desk_min"], CTX.get("version")))
    nav = m.get("nav") or {}
    path = str(nav.get("path") or "/" + aid)
    if not re.fullmatch(r"/[a-z][a-z0-9-]{1,40}", path):
        raise ValueError("addon.json: nav.path must look like /travel.")
    m["nav"] = {"path": path, "label": str(nav.get("label") or m["name"])[:24], "title": str(nav.get("title") or "")[:160],
                "icon": str(nav.get("icon") or "")[:2000]}
    m["args"] = [str(a) for a in (m.get("args") or [])]
    m["env"] = {k: str(v) for k, v in (m.get("env") or {}).items() if k in ("port", "data") and re.fullmatch(r"[A-Z][A-Z0-9_]+", str(v))}
    m["jobs"] = [{"name": str(j.get("name") or "job")[:60], "args": [str(a) for a in j.get("args") or []],
                  "weekday": int(j["weekday"]) if j.get("weekday") is not None else None, "hour": int(j.get("hour", 9)) % 24}
                 for j in (m.get("jobs") or []) if isinstance(j, dict) and j.get("args")]
    m["health"] = str(m.get("health") or "/")
    m["card"] = str(m.get("card") or "")
    return m


def installed():
    """{id: manifest} of the add-ons whose code is in the desk."""
    out = {}
    root = code_root()
    if not os.path.isdir(root):
        return out
    for aid in sorted(os.listdir(root)):
        try:
            with open(os.path.join(root, aid, "addon.json"), encoding="utf-8") as f:
                m = check_manifest(json.load(f))
            if m["id"] == aid:
                out[aid] = m
        except (OSError, ValueError):
            continue
    return out


def data_dir_of(aid):
    return os.path.join(CTX["storage"].folder(CTX["data_dir"], "addons"), aid)


def by_path(path):
    for m in installed().values():
        if m["nav"]["path"] == path:
            return m
    return None


# ---------------------------------------------------------------- running
def _up(m, timeout=1.5):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (m["port"], m["health"]), timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def _taken(m):
    """Does something hold the add-on's port? (Asked when it gives no answer: a second copy could not start.)"""
    try:
        with socket.create_connection(("127.0.0.1", m["port"]), timeout=0.8):
            return True
    except OSError:
        return False


def _cmd(m, args):
    return [sys.executable, os.path.join(code_root(), m["id"], m["entry"])] + list(args)


def _env(m):
    env = dict(os.environ)
    if m["env"].get("port"):
        env[m["env"]["port"]] = str(m["port"])
    if m["env"].get("data"):
        d = data_dir_of(m["id"])
        os.makedirs(d, exist_ok=True)
        env[m["env"]["data"]] = d
    env["RESEARCH_DESK_URL"] = "http://127.0.0.1:%s" % CTX.get("desk_port", 8780)
    return env


def _logf(aid):
    return open(os.path.join(code_root(), aid + ".log"), "ab")


def start(aid):
    with LOCK:
        m = installed().get(aid)
        if not m or aid in _state().get("off", []):
            return False
        p = PROCS.get(aid)
        if p and p.poll() is None:
            return True
        if _up(m, 0.8):
            STUCK.discard(aid)
            return True  # already running, started some other way
        if _taken(m):
            if aid not in STUCK:
                STUCK.add(aid)
                CTX["log"]("add-on %s: a program is on port %d but does not answer; not starting a second one" % (aid, m["port"]))
            return False
        STUCK.discard(aid)
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}  # no console window on Windows
        PROCS[aid] = subprocess.Popen(_cmd(m, m["args"]), cwd=os.path.join(code_root(), aid), env=_env(m),
                                      stdout=_logf(aid), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
        s = _state()
        s.setdefault("pids", {})[aid] = PROCS[aid].pid
        _save_state(s)
        CTX["log"]("add-on %s started (pid %d)" % (aid, PROCS[aid].pid))
        return True


def stop(aid):
    with LOCK:
        p = PROCS.pop(aid, None)
        s = _state()
        pid = s.get("pids", {}).pop(aid, None)
        _save_state(s)
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(8)
            except subprocess.TimeoutExpired:
                p.kill()
            CTX["log"]("add-on %s stopped" % aid)
        elif pid and _ours(pid):  # started by an earlier run of the desk, still running
            try:
                os.kill(pid, 15)
                CTX["log"]("add-on %s stopped (pid %d)" % (aid, pid))
            except OSError:
                pass


def _ours(pid):
    """Is pid still one of our add-on servers (and not a reused number)? Checked by its command line where we can."""
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=5).stdout
            return "python" in out.lower()
        out = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout
        return code_root() in out
    except Exception:
        return False


def stop_all():
    for aid in list(PROCS):
        stop(aid)


def status(m):
    p = PROCS.get(m["id"])
    if m["id"] in _state().get("off", []):
        return "off"
    if p and p.poll() is None:
        return "running" if _up(m, 0.8) else "starting"
    if _up(m, 0.8):
        pid = _state().get("pids", {}).get(m["id"])
        return "running" if pid and _ours(pid) else "outside"  # "outside": running, but not started by the desk
    return "stuck" if _taken(m) else "stopped"


def _due(job, last, now):
    """Has the job's slot (hour on weekday, or hour daily) passed since it last ran?"""
    t = time.localtime(now)
    slot = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, job["hour"], 0, 0, 0, 0, -1))
    if job["weekday"] is not None:
        slot -= 86400 * ((t.tm_wday - job["weekday"]) % 7)
    if slot > now:
        slot -= 86400 * (7 if job["weekday"] is not None else 1)
    return (last or 0) < slot


def run_job(aid, name, why="scheduled"):
    m = installed().get(aid)
    job = next((j for j in (m or {}).get("jobs", []) if j["name"] == name), None)
    if not job:
        raise ValueError("No such job.")
    with LOCK:
        s = _state()
        s.setdefault("jobs", {})["%s/%s" % (aid, name)] = time.time()
        _save_state(s)
    CTX["log"]("add-on %s: %s (%s)" % (aid, name, why))
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    subprocess.Popen(_cmd(m, job["args"]), cwd=os.path.join(code_root(), aid), env=_env(m),
                     stdout=_logf(aid), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)


def supervise():
    """Keep enabled add-ons running (at most 3 restarts in 10 minutes) and run their jobs when due."""
    time.sleep(3)
    while True:
        try:
            off = _state().get("off", [])
            for aid, m in installed().items():
                if aid in off:
                    continue
                p = PROCS.get(aid)
                if p and p.poll() is not None:
                    PROCS.pop(aid, None)
                    f = [t for t in FAILS.get(aid, []) if t > time.time() - 600] + [time.time()]
                    FAILS[aid] = f
                    CTX["log"]("add-on %s stopped on its own (exit %s)" % (aid, p.returncode))
                    if len(f) > 3:
                        continue
                if len([t for t in FAILS.get(aid, []) if t > time.time() - 600]) <= 3:
                    start(aid)
                if status(m) not in ("running", "starting"):
                    continue  # not started by the desk (it has its own schedule), or not running
                last = _state().get("jobs", {})
                for j in m["jobs"]:
                    if _due(j, last.get("%s/%s" % (aid, j["name"])), time.time()):
                        run_job(aid, j["name"])
        except Exception as e:  # never let one add-on stop the loop
            CTX["log"]("add-ons: %s" % e)
        time.sleep(20)


# ---------------------------------------------------------------- install, update, remove
def _manifest_in(z):
    names = [n for n in z.namelist() if not n.endswith("/")]
    tops = {n.split("/", 1)[0] for n in names}
    prefix = (tops.pop() + "/") if len(tops) == 1 and all("/" in n for n in names) else ""
    try:
        m = json.loads(z.read(prefix + "addon.json").decode("utf-8"))
    except KeyError:
        raise ValueError("This .zip has no addon.json, so it is not a Research Desk add-on.")
    return check_manifest(m), prefix


def install_zip(data, sha256=""):
    if len(data) > MAX_ZIP:
        raise ValueError("Add-ons are at most 50 MB.")
    if sha256 and hashlib.sha256(data).hexdigest() != sha256.lower().strip():
        raise ValueError("The download does not match its checksum, so it was not installed.")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("Not a .zip file.")
    m, prefix = _manifest_in(z)
    aid = m["id"]
    for other in installed().values():
        if other["id"] != aid and (other["port"] == m["port"] or other["nav"]["path"] == m["nav"]["path"]):
            raise ValueError("%s uses the same port or page as %s." % (m["name"], other["name"]))
    root = code_root()
    os.makedirs(root, exist_ok=True)
    tmp = os.path.join(root, ".%s.new" % aid)
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for info in z.infolist():
        if not info.filename.startswith(prefix) or info.filename.endswith("/"):
            continue
        rel = info.filename[len(prefix):]
        dest = os.path.realpath(os.path.join(tmp, rel))
        if not dest.startswith(os.path.realpath(tmp) + os.sep) or (info.external_attr >> 16) & 0o170000 == 0o120000:
            shutil.rmtree(tmp, ignore_errors=True)
            raise ValueError("The .zip has a file outside its folder, so it was not installed.")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with z.open(info) as src, open(dest, "wb") as out:
            shutil.copyfileobj(src, out)
    was = installed().get(aid)
    stop(aid)
    final = os.path.join(root, aid)
    old = os.path.join(root, ".%s.old" % aid)
    shutil.rmtree(old, ignore_errors=True)
    if os.path.isdir(final):
        os.replace(final, old)
    os.replace(tmp, final)
    shutil.rmtree(old, ignore_errors=True)
    os.makedirs(data_dir_of(aid), exist_ok=True)
    if not was:  # a new add-on's jobs wait for their next time, not run at once
        with LOCK:
            st = _state()
            for j in m["jobs"]:
                st.setdefault("jobs", {}).setdefault("%s/%s" % (aid, j["name"]), time.time())
            _save_state(st)
    FAILS.pop(aid, None)
    start(aid)
    CTX["log"]("add-on %s %s %s" % (aid, "updated to" if was else "installed,", m["version"]))
    return {"id": aid, "name": m["name"], "version": m["version"], "updated": bool(was)}


def install_url(url, sha256):
    if not url.startswith("https://"):
        raise ValueError("Add-ons are downloaded over https only.")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha256 or ""):
        raise ValueError("A download needs its SHA-256 checksum.")
    req = urllib.request.Request(url, headers={"User-Agent": "ResearchDesk/%s" % CTX.get("version")})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(MAX_ZIP + 1)
    return install_zip(data, sha256)


def install_folder(path):
    """Install from a folder on this computer (for an add-on you are writing): it is zipped and installed like a download."""
    path = os.path.expanduser(path)
    if not os.path.isfile(os.path.join(path, "addon.json")):
        raise ValueError("That folder has no addon.json.")
    return install_zip(pack(path)[0])


def remove(aid):
    if aid not in installed():
        raise ValueError("No such add-on.")
    stop(aid)
    shutil.rmtree(os.path.join(code_root(), aid))
    with LOCK:
        s = _state()
        s["off"] = [x for x in s.get("off", []) if x != aid]
        _save_state(s)
    CTX["log"]("add-on %s removed; its data stays in %s" % (aid, data_dir_of(aid)))
    return {"data": data_dir_of(aid)}


def enable(aid, on):
    if aid not in installed():
        raise ValueError("No such add-on.")
    with LOCK:
        s = _state()
        off = set(s.get("off", []))
        (off.discard if on else off.add)(aid)
        s["off"] = sorted(off)
        _save_state(s)
    FAILS.pop(aid, None)
    start(aid) if on else stop(aid)


# ---------------------------------------------------------------- packaging (also used by tools/package_addon.py)
SKIP_DIRS = {".git", "__pycache__", "data", ".DS_Store", "node_modules", ".venv", "venv", "dist"}


def pack(folder):
    """(zip bytes, manifest) of an add-on folder: its files, without data, git, caches, or the manifest's "exclude" list."""
    with open(os.path.join(folder, "addon.json"), encoding="utf-8") as f:
        raw = json.load(f)
    m = check_manifest(dict(raw))
    skip = set(raw.get("exclude") or [])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(folder):
            rel_root = os.path.relpath(root, folder)
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.endswith(".app")
                             and os.path.normpath(os.path.join(rel_root, d)) not in skip)
            for fn in sorted(files):
                rel = os.path.normpath(os.path.join(rel_root, fn))
                if fn in SKIP_DIRS or fn.endswith((".pyc", ".log", ".sqlite3")) or rel in skip or os.path.islink(os.path.join(root, fn)):
                    continue
                z.write(os.path.join(root, fn), "%s/%s" % (m["id"], rel.replace(os.sep, "/")))
    return buf.getvalue(), m


# ---------------------------------------------------------------- what the pages see
def _card(m):
    if not m["card"]:
        return None
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (m["port"], m["card"]), timeout=3) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def listing(with_cards=False):
    s = _state()
    out = []
    for aid, m in installed().items():
        st = status(m)
        a = {"id": aid, "name": m["name"], "version": m["version"], "description": m.get("description", ""),
             "nav": m["nav"], "port": m["port"], "url": "http://127.0.0.1:%d/" % m["port"], "status": st,
             "data": data_dir_of(aid), "jobs": [{"name": j["name"], "last": s.get("jobs", {}).get("%s/%s" % (aid, j["name"]))}
                                                 for j in m["jobs"]], "homepage": str(m.get("homepage") or "")}
        if with_cards and st in ("running", "outside"):
            a["card"] = _card(m)
        out.append(a)
    return out


def log_tail(aid, n=4000):
    try:
        with open(os.path.join(code_root(), aid + ".log"), "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - n))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def available(index_url):
    """The add-ons an add-on list offers (a JSON file: {"addons": [{id, name, version, description, url, sha256}]}),
    with whether each is installed and whether the list has a newer version. index_url is https, or a local file."""
    if not index_url:
        return []
    if index_url.startswith("https://"):
        req = urllib.request.Request(index_url, headers={"User-Agent": "ResearchDesk/%s" % CTX.get("version")})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read(2_000_000).decode("utf-8"))
    elif os.path.isfile(os.path.expanduser(index_url)):
        with open(os.path.expanduser(index_url), encoding="utf-8") as f:
            data = json.load(f)
    else:
        raise ValueError("The add-on list must be an https address or a file on this computer.")
    have = installed()
    out = []
    for a in data.get("addons") or []:
        if not isinstance(a, dict) or not ID_RE.fullmatch(str(a.get("id") or "")):
            continue
        mine = have.get(a["id"])
        out.append({k: str(a.get(k) or "") for k in ("id", "name", "version", "description", "url", "sha256", "desk_min")}
                   | {"installed": mine["version"] if mine else "", "newer": bool(mine) and _vt(a.get("version")) > _vt(mine["version"]),
                      "too_new": _vt(a.get("desk_min")) > _vt(CTX.get("version"))})
    return out
