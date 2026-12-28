"""Settings -> Updates from end to end, on a desk of its own (a temporary folder and spare ports) with a stand-in for
GitHub: a good update, and every kind of bad one. python3 tests/check_update.py [--stay] (needs the desk's packages:
run it with ~/.research-desk/venv's Python). --stay leaves the desk running with an update on offer, to look at."""
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WIN = os.name == "nt"
P = tempfile.mkdtemp(prefix="desk-update-")
H = os.path.join(P, "desk")


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


PORT, HUB = int(os.environ.get("CHECK_PORT") or free()), free()
subprocess.run([sys.executable, os.path.join(ROOT, "tools", "make_release.py"), P], check=True, stdout=subprocess.DEVNULL)
BASE = next(os.path.join(P, f) for f in os.listdir(P) if f.endswith(".zip"))
V0 = re.search(r"-([\d.]+)\.zip$", BASE).group(1)
A, BROKEN, CRASH, EVIL, NEXT = ("%d.%d.%d" % (int(V0.split(".")[0]), int(V0.split(".")[1]) + i, 0) for i in range(1, 6))


def make(v, edit=None, extra=None):
    b = io.BytesIO()
    with zipfile.ZipFile(BASE) as z0, zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for i in z0.infolist():
            d = z0.read(i)
            if i.filename == "VERSION":
                d = (v + "\n").encode()
            if edit and i.filename == "desk.py":
                s = d.decode("utf-8").replace("\r\n", "\n")
                assert s.count(edit[0]) == 1, edit[0]
                d = s.replace(*edit).encode("utf-8")
            if i.filename == "files.txt":
                d += "".join(n + "\n" for n in extra or {} if ".." not in n).encode()
            z.writestr(i, d)
        for n, d in (extra or {}).items():
            z.writestr(n, d)
    return b.getvalue()


FOLDER = "    # your folder (Settings"
ZIPS = {A: make(A, extra={"static/brandnew.txt": "x"}), BROKEN: make(BROKEN, ("import updater ", "import a_package_nobody_has\nimport updater ")),
        CRASH: make(CRASH, (FOLDER, '    raise SystemExit("crash after the trial")\n' + FOLDER)), EVIL: make(EVIL, extra={"../evil.txt": "x"}), NEXT: make(NEXT)}
OFFER, BADSHA = [], [False]


class Hub(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        d = ZIPS.get(self.path.split("/")[-1])
        if self.path == "/rel":
            d = json.dumps([{"tag_name": "v" + v, "published_at": "2026-12-25T00:00:00Z", "body": "**Added**\n- Things of %s\n  over two lines." % v,
                             "assets": [{"name": "research-desk-%s.zip" % v, "size": len(ZIPS[v]), "browser_download_url": "http://127.0.0.1:%d/z/%s" % (HUB, v),
                                         "digest": "sha256:" + ("0" * 64 if BADSHA[0] else hashlib.sha256(ZIPS[v]).hexdigest())}]} for v in OFFER]).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        self.wfile.write(d)


threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", HUB), Hub).serve_forever, daemon=True).start()
os.makedirs(H)
with zipfile.ZipFile(BASE) as z:
    z.extractall(os.path.join(H, "app"))
with open(os.path.join(H, "config.json"), "w") as f:
    json.dump({"port": PORT, "feynman_bin": os.path.join(H, "none"), "claude_backend": "feynman", "storage": {"root": os.path.join(H, "files")},
               "update_api": "http://127.0.0.1:%d/rel" % HUB}, f)
ENV = dict(os.environ, RESEARCH_DESK_HOME=H)
RUN, PROC, STARTS, FAILED = [True], [None], [0], []


def supervisor():  # what launchd and systemd do; on Windows the desk replaces its own process
    while RUN[0]:
        STARTS[0] += 1
        with open(os.path.join(H, "server.err"), "ab") as err:
            PROC[0] = subprocess.Popen([sys.executable, os.path.join(H, "app", "desk.py"), "serve"], env=ENV, stdout=err, stderr=err)
            PROC[0].wait()
        if WIN:
            return
        time.sleep(.5)


def call(path, body=None):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (PORT, path), None if body is None else json.dumps(body).encode(),
                               {"X-Desk": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=30) as f:
            return json.loads(f.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode("utf-8"))
    except (OSError, ValueError):
        return {}


def until(f, t=120):
    end = time.time() + t
    while time.time() < end:
        r = f()
        if r:
            return r
        time.sleep(.3)


def check(name, ok, d=""):
    print("%s %s %s" % ("ok  " if ok else "FAIL", name, "" if ok else str(d)[:500]), flush=True)
    ok or FAILED.append(name)


def offer(*v, sha=False):
    OFFER[:], BADSHA[0] = v, sha
    return call("/api/update/look", {})


def install(done=None):
    call("/api/update/install", {})
    return until(lambda: (lambda u: u if u and (done(u) if done else not u["phase"]) else None)(call("/api/update"))) or call("/api/update")


def kept():
    return any(n["title"] == "Keep me" for n in call("/api/notes").get("notes", []))


threading.Thread(target=supervisor, daemon=True).start()
try:
    until(lambda: call("/api/version").get("v"))
    u = call("/api/update")
    check("a desk set up by the installer can update itself", u and not u["blocked"] and not u["latest"] and u["version"] == V0, u)
    check("installing before looking is refused", "error" in call("/api/update/install", {}))
    u = offer()
    check("no releases: this is the latest", u.get("latest") is None and u.get("checked"), u)
    offer(A, sha=True)
    u = install()
    check("a download that does not match its checksum is refused", u["version"] == V0 and "checksum" in u["error"], u)
    offer(EVIL)
    u = install()
    check("a zip with a file outside its folder is refused", "unsafe" in u["error"] and not os.path.exists(os.path.join(H, "updates", "evil.txt")), u)
    offer(BROKEN)
    u = install()
    check("a version that cannot start is refused in its trial", u["version"] == V0 and "trial" in u["error"], u)
    u = offer(A)
    con = sqlite3.connect(os.path.join(H, "desk.sqlite3"))
    con.execute("INSERT INTO jobs(id,kind,label,status) VALUES('x','k','Long job','running')")
    con.commit()
    r = call("/api/update/install", {})
    check("no update while a job runs", "Long job" in r.get("error", ""), r)
    con.execute("DELETE FROM jobs WHERE id='x'")
    con.commit()
    con.close()
    call("/api/notes/save", {"title": "Keep me", "body": "hello"})
    check("the sidebar learns of the new version", call("/api/version").get("update") == A)
    with open(os.path.join(H, "app", "examples", "mine.json"), "w") as f:
        f.write("{}")
    pid, n0 = PROC[0].pid, STARTS[0]
    u = install(lambda u: u.get("version") == A)
    check("updated", u.get("version") == A, u)
    check("without the supervisor noticing", WIN or (PROC[0].pid == pid and STARTS[0] == n0))
    check("new files there, data kept", os.path.exists(os.path.join(H, "app", "static", "brandnew.txt")) and kept())
    u = until(lambda: (lambda u: u if u.get("last") else None)(call("/api/update")), 30) or {}
    check("recorded, with the old version kept", (u.get("last") or {}).get("ok") and u.get("back") == V0, u)
    offer(CRASH)
    u = install(lambda u: (u.get("last") or {}).get("to") == CRASH)
    check("a version that crashes for real is taken back out by itself", u.get("version") == A and u["last"]["ok"] is False and kept(), u)
    offer(NEXT)
    r = subprocess.run([sys.executable, os.path.join(H, "app", "desk.py"), "update"], env=ENV, capture_output=True, text=True, timeout=200)
    check("desk.py update, from a terminal", r.returncode == 0 and call("/api/update").get("version") == NEXT, r.stdout + r.stderr)
    until(lambda: (call("/api/update").get("last") or {}).get("to") == NEXT, 30)
    check("a file the new version no longer has is gone", not os.path.exists(os.path.join(H, "app", "static", "brandnew.txt")))
    call("/api/update/back", {})
    check("going back", until(lambda: call("/api/update").get("version") == A, 100), call("/api/update"))
    want = {i.filename for i in zipfile.ZipFile(io.BytesIO(ZIPS[A])).infolist()}
    have = {os.path.relpath(os.path.join(d, f), os.path.join(H, "app")).replace(os.sep, "/") for d, _, fs in os.walk(os.path.join(H, "app"))
            for f in fs if "__pycache__" not in d}
    check("the program folder is that version plus your own file, and the data is there", want | {"examples/mine.json"} == have and kept(), want ^ have)
    if "--stay" in sys.argv:
        print("staying on port", PORT, flush=True)
        time.sleep(1500)
finally:
    RUN[0] = False
    if FAILED or not call("/api/version"):
        for f in ("desk.log", "server.err"):
            with open(os.path.join(H, f), errors="replace") as g:
                print("--- %s\n%s" % (f, g.read()[-3000:]))
    if WIN:  # the desk now running is a grandchild: find it by its port
        out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True).stdout
        for p in set(re.findall(r"127\.0\.0\.1:%d\s+\S+\s+LISTENING\s+(\d+)" % PORT, out)):
            subprocess.run(["taskkill", "/F", "/PID", p], capture_output=True)
    elif PROC[0]:
        PROC[0].terminate()
        PROC[0].wait(10)
    shutil.rmtree(P, ignore_errors=True)
print("updates: %d failed" % len(FAILED))
sys.exit(bool(FAILED))
