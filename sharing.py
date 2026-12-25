"""Shared LaTeX projects, step 1: no server of our own.

* A shared folder: the project is mirrored into a folder that Dropbox, OneDrive, Google Drive, iCloud or a network
  drive keeps in step between collaborators. Each sync is a three-way merge against the version both sides last
  agreed on (kept in ~/.research-desk/shares/<project>/base), line by line for text files.
* Git: the project folder is a Git repository with a remote (GitHub, GitLab, Overleaf's Git access, any server). A
  sync commits, merges what others pushed, and pushes. Git's own credential helpers handle sign-in; the desk never
  sees a password or token.
* Comments: one small file per message under .rdshare/comments/<thread>/, never edited after it is written, so two
  people commenting at once can never conflict, whichever way the project travels.
* A project file: a .zip of the sources plus .rdshare (comments, the main file and engine), to send to someone.

When both sides changed the same lines, nothing is overwritten: each person keeps their own version on disk (the
paper still compiles), the other version is kept, and the Write page asks which to keep or offers a merged text.
"""
import difflib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import time
import uuid
import zipfile

import platforms
import storage
import writer

META = ".rdshare"                     # inside the project; hidden from the file tree, travels with the project
SKIP_NAME = re.compile(r"^(~\$|\.~|\._)|\.(tmp|swp|part|crdownload)$|^(desktop\.ini|Thumbs\.db|\.DS_Store|Icon\r)$|"
                       r"conflicted copy|\(Conflict|-conflict-\d|\.dropbox", re.I)
MAX_SYNC = 100 * 1024 * 1024
GITIGNORE = ".out/\n.history/\n*.aux\n*.log\n*.synctex.gz\n*.fdb_latexmk\n*.fls\n*.bbl\n*.blg\n*.toc\n.DS_Store\n"


# ---------------------------------------------------------------- local state for a shared project
def state_dir(data_dir, pid):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", pid or ""):
        raise ValueError("Bad project id.")
    return os.path.join(data_dir, "shares", pid)


def load_state(data_dir, pid):
    try:
        with open(os.path.join(state_dir(data_dir, pid), "state.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(data_dir, pid, st):
    d = state_dir(data_dir, pid)
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "state.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, os.path.join(d, "state.json"))


def public_state(data_dir, pid, d):
    st = load_state(data_dir, pid)
    out = {k: st.get(k) for k in ("kind", "target", "remote", "branch", "auto", "last_sync", "last_error", "last_result")}
    out["conflicts"] = [{k: c.get(k) for k in ("path", "binary", "at", "who")} for c in st.get("conflicts", [])]
    out["linked"] = bool(st.get("kind"))
    out["git"] = bool(shutil.which("git"))
    if st.get("kind") == "folder":
        out["reachable"] = os.path.isdir(st.get("target") or "")
    return out


# ---------------------------------------------------------------- files that travel
def share_files(d):
    """Project files plus the shared metadata (comments, project.json); never build output or local history."""
    files = [f for f in writer.all_files(d) if not SKIP_NAME.search(f.rsplit("/", 1)[-1])]
    meta = os.path.join(d, META)
    if os.path.isdir(meta):
        for base, dirs, names in os.walk(meta):
            dirs[:] = [x for x in dirs if x != "conflicts"]
            for n in names:
                if not SKIP_NAME.search(n):
                    files.append(os.path.relpath(os.path.join(base, n), d).replace(os.sep, "/"))
    return files


def folder_files(root):
    out = []
    for base, dirs, names in os.walk(root):
        rel_base = os.path.relpath(base, root).replace(os.sep, "/")
        dirs[:] = [x for x in dirs if (x == META or x not in writer.HIDDEN) and x != "conflicts" and not SKIP_NAME.search(x)]
        for n in names:
            if n in writer.HIDDEN or SKIP_NAME.search(n):
                continue
            out.append(n if rel_base == "." else rel_base + "/" + n)
    return out


def _path(root, rel):
    rel = rel.replace("\\", "/").strip("/")
    if not rel or any(p in ("", ".", "..") for p in rel.split("/")):
        raise ValueError("Bad file name: %r" % rel)
    full = os.path.realpath(os.path.join(root, *rel.split("/")))
    if not (full + os.sep).startswith(os.path.realpath(root) + os.sep):
        raise ValueError("Bad file name: %r" % rel)
    return full


def _read(root, rel):
    try:
        p = _path(root, rel)
        if os.path.getsize(p) > MAX_SYNC:
            return None
        with open(p, "rb") as f:
            return f.read()
    except (OSError, ValueError):
        return None


def _write(root, rel, data):
    p = _path(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".rdsync-tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, p)


def _delete(root, rel):
    try:
        os.remove(_path(root, rel))
    except (OSError, ValueError):
        pass


def _h(b):
    return None if b is None else hashlib.sha1(b).hexdigest()


def _nl(rel, data):
    """Text compared without its line endings (CRLF and LF are the same file)."""
    return data.replace(b"\r\n", b"\n") if data is not None and is_text(rel, data) else data


def is_text(rel, data):
    if rel.startswith(META + "/"):
        return True
    if writer.kind_of(rel) != "text":
        return False
    try:
        (data or b"").decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


# ---------------------------------------------------------------- three-way merge, line by line
def _hunks(base, other):
    sm = difflib.SequenceMatcher(None, base, other, autojunk=False)
    return [(i1, i2, other[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def merge3(base, mine, theirs, who="theirs"):
    """Merge two edited versions of `base` (strings). Returns (text, conflicts). Where both sides changed the same
    lines differently, the text holds both between <<<<<<< / ======= / >>>>>>> markers."""
    # Windows files may end lines with CRLF and the editor saves LF: compare lines, not line endings
    B, A, C = (s.replace("\r\n", "\n").splitlines(keepends=True) for s in (base, mine, theirs))
    ha, hc = _hunks(B, A), _hunks(B, C)
    out, conflicts, pos, ia, ic = [], 0, 0, 0, 0
    while ia < len(ha) or ic < len(hc):
        first = ha[ia] if ic >= len(hc) or (ia < len(ha) and ha[ia][0] <= hc[ic][0]) else hc[ic]
        s, e = first[0], first[1]
        ga, gc = [], []
        grew = True
        while grew:  # gather every hunk from either side that touches the region
            grew = False
            for lst, idx, grp in ((ha, "a", ga), (hc, "c", gc)):
                while True:
                    i = ia if idx == "a" else ic
                    if i >= len(lst):
                        break
                    h = lst[i]
                    if h[0] < e or (h[0] == e and (h[0] == h[1] or s == e)) or (h[0] == s):
                        grp.append(h)
                        e = max(e, h[1])
                        s = min(s, h[0])
                        if idx == "a":
                            ia += 1
                        else:
                            ic += 1
                        grew = True
                    else:
                        break

        def side(grp):
            res, p = [], s
            for h in grp:
                res += B[p:h[0]] + h[2]
                p = h[1]
            return res + B[p:e]
        out += B[pos:s]
        if not gc:
            out += side(ga)
        elif not ga:
            out += side(gc)
        else:
            a, c = side(ga), side(gc)
            if a == c:
                out += a
            else:
                conflicts += 1
                nl = lambda xs: xs if not xs or xs[-1].endswith("\n") else xs[:-1] + [xs[-1] + "\n"]
                out += ["<<<<<<< yours\n"] + nl(a) + ["=======\n"] + nl(c) + [">>>>>>> %s\n" % who]
        pos = e
    out += B[pos:]
    return "".join(out), conflicts


# ---------------------------------------------------------------- shared folder
def _project_json(con, pid, d):
    p = writer.get(con, pid)
    meta = {"format": "research-desk-project", "name": p["name"], "main": p["main"], "compiler": p["compiler"]}
    try:
        meta["engine"] = (json.loads(p.get("settings") or "{}") or {}).get("engine")
    except ValueError:
        pass
    path = os.path.join(d, META, "project.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps(meta, indent=1)
    try:
        with open(path, encoding="utf-8") as f:
            if json.load(f) == meta:
                return
    except (OSError, ValueError):
        pass
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def link_folder(con, data_dir, pid, parent, name, who):
    """Share a project by putting it in a new folder inside `parent` (e.g. the Dropbox folder)."""
    d = writer.pdir(data_dir, pid)
    parent = os.path.abspath(os.path.expanduser(parent or ""))
    if not os.path.isdir(parent):
        raise ValueError("That folder does not exist.")
    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", (name or "Shared paper").strip())[:80].strip(". ") or "Shared paper"
    target = os.path.join(parent, safe_name)
    n = 2
    while os.path.exists(target) and os.listdir(target):
        target = os.path.join(parent, "%s (%d)" % (safe_name, n))
        n += 1
    if os.path.realpath(target).startswith(os.path.realpath(data_dir) + os.sep):
        raise ValueError("Choose a folder outside Research Desk's own data folder.")
    os.makedirs(target, exist_ok=True)
    shutil.rmtree(os.path.join(state_dir(data_dir, pid), "base"), ignore_errors=True)
    save_state(data_dir, pid, {"kind": "folder", "target": target, "auto": True, "conflicts": []})
    _project_json(con, pid, d)
    return sync_folder(con, data_dir, pid, who)


def open_folder(con, data_dir, folder, now, who):
    """A collaborator's side: make a local project from a shared folder and keep it linked."""
    folder = os.path.abspath(os.path.expanduser(folder or ""))
    if not os.path.isdir(folder):
        raise ValueError("That folder does not exist.")
    files = folder_files(folder)
    if not any(f.lower().endswith(".tex") for f in files):
        raise ValueError("There is no LaTeX project in that folder. Choose the folder your collaborator shared.")
    meta = {}
    try:
        with open(os.path.join(folder, META, "project.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        pass
    pid = writer.new_id()
    d = writer.new_dir(data_dir, pid, meta.get("name") or os.path.basename(folder))
    base = os.path.join(state_dir(data_dir, pid), "base")
    for rel in files:
        data = _read(folder, rel)
        if data is None:
            continue
        _write(d, rel, data)
        _write(base, rel, data)
    main = meta.get("main") if meta.get("main") in files else writer.find_main(d)
    settings = json.dumps({"engine": meta["engine"]} if meta.get("engine") else {})
    con.execute("INSERT INTO tex_projects(id,name,main,compiler,created,updated,settings) VALUES(?,?,?,?,?,?,?)",
                (pid, (meta.get("name") or os.path.basename(folder))[:200], main, meta.get("compiler") or "xelatex",
                 now, now, settings))
    save_state(data_dir, pid, {"kind": "folder", "target": folder, "auto": True, "conflicts": [],
                               "last_sync": time.time(), "last_result": {"pulled": len(files), "pushed": 0}})
    return pid


def sync_folder(con, data_dir, pid, who):
    st = load_state(data_dir, pid)
    if st.get("kind") != "folder":
        raise ValueError("This project is not shared through a folder.")
    d, remote = writer.pdir(data_dir, pid), st["target"]
    if not os.path.isdir(remote):
        st["last_error"] = "The shared folder is not there: %s. Is the drive connected and the sync app running?" % remote
        save_state(data_dir, pid, st)
        raise ValueError(st["last_error"])
    base = os.path.join(state_dir(data_dir, pid), "base")
    _project_json(con, pid, d)
    local, other = set(share_files(d)), set(folder_files(remote))
    known = set(folder_files(base)) if os.path.isdir(base) else set()
    open_conf = {c["path"]: c for c in st.get("conflicts", [])}
    changed, deleted, pushed, conflicts, busy = [], [], 0, [], []
    for rel in sorted(local | other | known):
        if rel in open_conf:  # waiting for the user to choose: leave both sides alone
            continue
        try:
            pushed += _sync_one(d, remote, base, rel, local, other, known, changed, deleted, conflicts, data_dir, pid, who)
        except OSError:  # a sync app (or an editor on Windows) has the file open: try again next time
            busy.append(rel)
    st = load_state(data_dir, pid)
    st["conflicts"] = st.get("conflicts", []) + conflicts
    st.update(last_sync=time.time(), last_error="", last_result={"pulled": len(changed) + len(deleted), "pushed": pushed,
                                                                 "busy": busy})
    save_state(data_dir, pid, st)
    _apply_meta(con, pid, d)
    return {"changed": changed, "deleted": deleted, "pushed": pushed, "busy": busy,
            "conflicts": [c["path"] for c in st["conflicts"]]}


def _sync_one(d, remote, base, rel, local, other, known, changed, deleted, conflicts, data_dir, pid, who):
    """One file of a folder sync. Returns 1 if it sent something to the shared folder."""
    lb, rb, bb = _read(d, rel) if rel in local else None, _read(remote, rel) if rel in other else None, \
        _read(base, rel) if rel in known else None
    lh, rh, bh = _h(_nl(rel, lb)), _h(_nl(rel, rb)), _h(_nl(rel, bb))
    if lh == rh:
        if lb is not None and bh != lh:
            _write(base, rel, lb)
        elif lb is None and bb is not None:
            _delete(base, rel)
        return 0
    if lh == bh:          # only they changed it
        if rb is None:
            _delete(d, rel)
            deleted.append(rel)
            _delete(base, rel)
        else:
            _write(d, rel, rb)
            _write(base, rel, rb)
            changed.append(rel)
        return 0
    if rh == bh:          # only we changed it
        if lb is None:
            _delete(remote, rel)
            _delete(base, rel)
        else:
            _write(remote, rel, lb)
            _write(base, rel, lb)
        return 1
    # both changed (or one deleted while the other edited: the edit wins)
    if lb is None or rb is None:
        keep = lb if lb is not None else rb
        _write(d, rel, keep)
        _write(remote, rel, keep)
        _write(base, rel, keep)
        if lb is None:
            changed.append(rel)
        return 0
    if is_text(rel, lb) and is_text(rel, rb) and (bb is None or is_text(rel, bb)):
        merged, n = merge3((bb or b"").decode("utf-8"), lb.decode("utf-8"), rb.decode("utf-8"))
        if not n:
            data = merged.encode("utf-8")
            _write(d, rel, data)
            _write(remote, rel, data)
            _write(base, rel, data)
            changed.append(rel)
            return 0
    conflicts.append(_keep_conflict(data_dir, pid, rel, lb, rb, bb, who, remote))
    return 0


def _keep_conflict(data_dir, pid, rel, mine, theirs, base, who, remote=None):
    cdir = os.path.join(state_dir(data_dir, pid), "conflicts", uuid.uuid4().hex[:10])
    for name, data in (("mine", mine), ("theirs", theirs), ("base", base)):
        if data is not None:
            _write(cdir, name, data)
    return {"path": rel, "dir": cdir, "binary": not (is_text(rel, mine or b"") and is_text(rel, theirs or b"")),
            "at": time.time(), "who": "a collaborator"}


def _apply_meta(con, pid, d):
    """Pick up the main file and engine a collaborator chose."""
    try:
        with open(os.path.join(d, META, "project.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return
    p = writer.get(con, pid)
    if meta.get("main") and meta["main"] != p["main"] and os.path.isfile(os.path.join(d, *meta["main"].split("/"))):
        con.execute("UPDATE tex_projects SET main=? WHERE id=?", (meta["main"], pid))


# ---------------------------------------------------------------- Git
def _git(d, args, timeout=180, check=True):
    env = platforms.child_env()
    env.update(GIT_TERMINAL_PROMPT="0", GIT_MERGE_AUTOEDIT="no", LC_ALL="C")
    try:
        r = subprocess.run(["git"] + args, cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, env=env, creationflags=platforms.NO_WINDOW)
    except FileNotFoundError:
        raise ValueError("Git is not installed. Install it from git-scm.com, then try again.")
    except subprocess.TimeoutExpired:
        raise ValueError("Git took too long (is the remote reachable?).")
    if check and r.returncode != 0:
        msg = (r.stderr or r.stdout or "").strip()
        if re.search(r"could not read Username|Authentication failed|terminal prompts disabled|Permission denied|403", msg):
            msg = ("Git could not sign in to the remote. Set up your Git credentials once (for GitHub: install the "
                   "GitHub CLI and run `gh auth login`, or use Git Credential Manager), then sync again.\n\n" + msg[-300:])
        raise ValueError("git %s: %s" % (args[0], msg[-600:]))
    return r


def _ident(who):
    name = (who or {}).get("name") or "Research Desk user"
    email = (who or {}).get("email") or "%s@users.noreply.local" % re.sub(r"\W+", ".", name.lower()).strip(".")
    return ["-c", "user.name=" + name, "-c", "user.email=" + email]


def _ensure_repo(d):
    if not os.path.isdir(os.path.join(d, ".git")):
        r = _git(d, ["init", "-b", "main"], check=False)
        if r.returncode != 0:
            _git(d, ["init"])
            _git(d, ["checkout", "-b", "main"], check=False)
    ga = os.path.join(d, ".gitattributes")
    if not os.path.exists(ga):  # the same line endings on every system, so Windows and Mac edits merge cleanly
        with open(ga, "w", encoding="utf-8", newline="\n") as f:
            f.write("* text=auto eol=lf\n*.pdf binary\n*.png binary\n*.jpg binary\n")
    gi = os.path.join(d, ".gitignore")
    if not os.path.exists(gi):
        with open(gi, "w", encoding="utf-8", newline="\n") as f:
            f.write(GITIGNORE)


def link_git(con, data_dir, pid, url, who):
    url = (url or "").strip()
    if not re.match(r"^(https?://|ssh://|git@|file://|/|[A-Za-z]:[\\/])", url) or re.search(r"\s", url):
        raise ValueError("Paste the repository's URL, e.g. https://github.com/you/paper.git")
    d = writer.pdir(data_dir, pid)
    _ensure_repo(d)
    _project_json(con, pid, d)
    remotes = _git(d, ["remote"]).stdout.split()
    _git(d, ["remote", "set-url" if "origin" in remotes else "add", "origin", url])
    save_state(data_dir, pid, {"kind": "git", "remote": url, "target": url, "auto": True, "conflicts": []})
    try:
        return sync_git(con, data_dir, pid, who, "Share the project from Research Desk", linking=True)
    except ValueError:
        unlink(data_dir, pid)
        raise


def clone_git(con, data_dir, url, now, who):
    url = (url or "").strip()
    if not re.match(r"^(https?://|ssh://|git@|file://|/|[A-Za-z]:[\\/])", url) or re.search(r"\s", url):
        raise ValueError("Paste the repository's URL, e.g. https://github.com/you/paper.git")
    pid = writer.new_id()
    d = writer.new_dir(data_dir, pid, re.sub(r"\.git$", "", url.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]) or "Paper")
    os.rmdir(d)  # git makes it
    try:
        _git(os.path.dirname(d), ["clone", url, os.path.basename(d)], timeout=600)
    except ValueError:
        shutil.rmtree(d, ignore_errors=True)
        storage.unregister(data_dir, "write", pid)
        raise
    if not any(f.lower().endswith(".tex") for f in writer.all_files(d)):
        # the remote's default branch may be empty while the project sits on another branch (e.g. main vs master)
        heads = [l.strip().split("origin/", 1)[1] for l in _git(d, ["branch", "-r"], check=False).stdout.splitlines()
                 if "origin/" in l and "->" not in l]
        for b in sorted(heads, key=lambda b: (b not in ("main", "master"), b)):
            _git(d, ["checkout", "-q", "-B", b, "origin/" + b], check=False)
            if any(f.lower().endswith(".tex") for f in writer.all_files(d)):
                break
    if not any(f.lower().endswith(".tex") for f in writer.all_files(d)):
        shutil.rmtree(d, ignore_errors=True)
        raise ValueError("That repository has no LaTeX files.")
    meta = {}
    try:
        with open(os.path.join(d, META, "project.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        pass
    _ensure_repo(d)
    name = meta.get("name") or re.sub(r"\.git$", "", url.rstrip("/").rsplit("/", 1)[-1]) or "Shared paper"
    main = meta.get("main") if meta.get("main") and os.path.isfile(os.path.join(d, *meta["main"].split("/"))) else writer.find_main(d)
    con.execute("INSERT INTO tex_projects(id,name,main,compiler,created,updated,settings) VALUES(?,?,?,?,?,?,?)",
                (pid, name[:200], main, meta.get("compiler") or "xelatex", now, now,
                 json.dumps({"engine": meta["engine"]} if meta.get("engine") else {})))
    save_state(data_dir, pid, {"kind": "git", "remote": url, "target": url, "auto": True, "conflicts": [],
                               "last_sync": time.time()})
    return pid


def sync_git(con, data_dir, pid, who, message=None, linking=False):
    st = load_state(data_dir, pid)
    if st.get("kind") != "git":
        raise ValueError("This project is not shared through Git.")
    d = writer.pdir(data_dir, pid)
    _project_json(con, pid, d)
    if os.path.exists(os.path.join(d, ".git", "MERGE_HEAD")):
        if st.get("conflicts"):
            return {"changed": [], "deleted": [], "pushed": 0, "conflicts": [c["path"] for c in st["conflicts"]], "waiting": True}
        _git(d, _ident(who) + ["commit", "--no-edit"], check=False)   # all resolved: finish the merge
    _git(d, ["add", "-A"])
    if _git(d, ["status", "--porcelain"]).stdout.strip():
        _git(d, _ident(who) + ["commit", "-m", message or "Edits by %s" % ((who or {}).get("name") or "a collaborator")])
    branch = _git(d, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip() or "main"
    fetch = _git(d, ["fetch", "origin"], check=False)
    if fetch.returncode != 0:
        st.update(last_error=_git_error(fetch), last_sync=time.time())
        save_state(data_dir, pid, st)
        raise ValueError(st["last_error"])
    remote_ref = "origin/" + branch
    has_remote = _git(d, ["rev-parse", "--verify", "--quiet", remote_ref], check=False).returncode == 0
    if not has_remote:  # an empty remote, or one whose branch has another name
        heads = [l.split("refs/heads/")[-1] for l in _git(d, ["ls-remote", "--heads", "origin"]).stdout.splitlines() if "refs/heads/" in l]
        if heads:
            remote_ref = "origin/" + ("main" if "main" in heads else "master" if "master" in heads else heads[0])
            has_remote = True
    if linking and has_remote and _git(d, ["merge-base", "HEAD", remote_ref], check=False).returncode != 0:
        theirs = [f for f in _git(d, ["ls-tree", "-r", "--name-only", remote_ref]).stdout.splitlines()
                  if not re.match(r"^(README|LICEN[CS]E|COPYING)(\.\w+)?$|^\.git(ignore|attributes)$", f, re.I)]
        if theirs:  # GitHub's README / licence / .gitignore are fine; another project is not
            raise ValueError("That repository already has other files in it (%s). Use a new, empty repository, or choose "
                             "Open a shared project → From Git to work on the project that is there." % ", ".join(theirs[:3]))
    changed, conflicts = [], []
    before = _git(d, ["rev-parse", "HEAD"], check=False).stdout.strip()
    if has_remote:
        m = _git(d, _ident(who) + ["merge", "--no-edit", "--allow-unrelated-histories", remote_ref], check=False)
        if m.returncode != 0:
            unmerged = [l for l in _git(d, ["diff", "--name-only", "--diff-filter=U"]).stdout.splitlines() if l.strip()]
            if not unmerged:
                st.update(last_error=_git_error(m), last_sync=time.time())
                save_state(data_dir, pid, st)
                raise ValueError(st["last_error"])
            for rel in unmerged:
                mine, theirs, base = (_git_blob(d, n, rel) for n in (2, 3, 1))
                conflicts.append(_keep_conflict(data_dir, pid, rel, mine, theirs, base, who))
                if mine is not None:  # the paper keeps compiling with your version while you decide
                    _write(d, rel, mine)
            st["conflicts"] = st.get("conflicts", []) + conflicts
        after = _git(d, ["rev-parse", "HEAD"], check=False).stdout.strip()
        if before and after and before != after:
            changed = [l for l in _git(d, ["diff", "--name-only", before, after]).stdout.splitlines() if l.strip()]
    pushed = 0
    if not conflicts:
        p = _git(d, ["push", "-u", "origin", "HEAD:" + (remote_ref.split("/", 1)[1] if has_remote else branch)], check=False)
        if p.returncode != 0:
            st.update(last_error=_git_error(p), last_sync=time.time())
            save_state(data_dir, pid, st)
            raise ValueError(st["last_error"])
        pushed = 1 if "Everything up-to-date" not in (p.stderr + p.stdout) else 0
    st.update(last_sync=time.time(), last_error="", branch=branch,
              last_result={"pulled": len(changed), "pushed": pushed})
    save_state(data_dir, pid, st)
    _apply_meta(con, pid, d)
    deleted = [c for c in changed if not os.path.exists(os.path.join(d, *c.split("/")))]
    return {"changed": [c for c in changed if c not in deleted], "deleted": deleted, "pushed": pushed,
            "conflicts": [c["path"] for c in st.get("conflicts", [])]}


def _git_blob(d, n, rel):
    env = platforms.child_env()
    env.update(GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(["git", "show", ":%d:%s" % (n, rel)], cwd=d, capture_output=True, timeout=60, env=env,
                       creationflags=platforms.NO_WINDOW)
    return r.stdout if r.returncode == 0 else None


def _git_error(r):
    msg = (r.stderr or r.stdout or "").strip()
    if re.search(r"could not read Username|Authentication failed|terminal prompts disabled|Permission denied|403|401", msg):
        return ("Git could not sign in to the remote. Set up your Git credentials once (for GitHub: install the GitHub CLI "
                "and run `gh auth login`, or use Git Credential Manager), then sync again.")
    if re.search(r"Could not resolve host|unable to access|Connection", msg):
        return "Could not reach the Git remote. Check your connection and the URL."
    if "rejected" in msg:
        return "The remote has changes this copy has not merged yet. Sync again."
    return "Git: " + msg[-400:]


def sync(con, data_dir, pid, who, message=None):
    kind = load_state(data_dir, pid).get("kind")
    with writer.lock_for(pid):
        if kind == "folder":
            return sync_folder(con, data_dir, pid, who)
        if kind == "git":
            return sync_git(con, data_dir, pid, who, message)
    raise ValueError("This project is not shared yet.")


def unlink(data_dir, pid):
    shutil.rmtree(state_dir(data_dir, pid), ignore_errors=True)


def set_auto(data_dir, pid, on):
    st = load_state(data_dir, pid)
    st["auto"] = bool(on)
    save_state(data_dir, pid, st)


# ---------------------------------------------------------------- conflicts: show both sides, keep what the user picks
def conflict_detail(data_dir, pid, rel):
    st = load_state(data_dir, pid)
    c = next((x for x in st.get("conflicts", []) if x["path"] == rel), None)
    if not c:
        raise ValueError("No conflict for %s." % rel)
    if c.get("binary"):
        return {"path": rel, "binary": True}
    rd = lambda n: (_read(c["dir"], n) or b"").decode("utf-8", "replace")
    mine, theirs, base = rd("mine"), rd("theirs"), rd("base")
    merged, n = merge3(base, mine, theirs)
    return {"path": rel, "binary": False, "mine": mine, "theirs": theirs, "merged": merged, "conflicts": n}


def resolve(con, data_dir, pid, rel, choice, text=None, who=None):
    """choice: 'mine', 'theirs' or 'text' (a merged text the user edited)."""
    st = load_state(data_dir, pid)
    c = next((x for x in st.get("conflicts", []) if x["path"] == rel), None)
    if not c:
        raise ValueError("No conflict for %s." % rel)
    d = writer.pdir(data_dir, pid)
    if choice == "text":
        if text is None or "<<<<<<< yours" in text or ">>>>>>> theirs" in text:
            raise ValueError("Remove the <<<<<<< / ======= / >>>>>>> markers first: keep the lines you want between them.")
        data = text.encode("utf-8")
    elif choice in ("mine", "theirs"):
        data = _read(c["dir"], choice)
    else:
        raise ValueError("Choose yours, theirs or a merged text.")
    with writer.lock_for(pid):
        if data is None:
            _delete(d, rel)
        else:
            _write(d, rel, data)
        if st["kind"] == "folder":
            if data is None:
                _delete(st["target"], rel)
                _delete(os.path.join(state_dir(data_dir, pid), "base"), rel)
            else:
                _write(st["target"], rel, data)
                _write(os.path.join(state_dir(data_dir, pid), "base"), rel, data)
        else:
            _git(d, ["add", "--", rel] if data is not None else ["rm", "--cached", "--quiet", "--", rel], check=False)
        st["conflicts"] = [x for x in st["conflicts"] if x["path"] != rel]
        save_state(data_dir, pid, st)
        shutil.rmtree(c["dir"], ignore_errors=True)
    if st["kind"] == "git" and not st["conflicts"]:
        return sync(con, data_dir, pid, who, "Merge collaborators' edits")
    return {"resolved": rel, "conflicts": [x["path"] for x in st["conflicts"]]}


# ---------------------------------------------------------------- comments: append-only message files
def _cdir(d):
    return os.path.join(d, META, "comments")


def _msg(d, thread, kind, who, **fields):
    mid = "%d-%s" % (time.time() * 1000, uuid.uuid4().hex[:6])
    rec = dict(fields, id=mid, thread=thread, kind=kind, author=(who or {}).get("name") or "Someone", at=time.time())
    _write(_cdir(d), "%s/%s.json" % (thread, mid), json.dumps(rec, ensure_ascii=False).encode("utf-8"))
    return rec


def add_comment(d, who, file, line, quote, text):
    text = (text or "").strip()
    if not text:
        raise ValueError("Write the comment first.")
    writer.safe(d, file)
    thread = "t" + uuid.uuid4().hex[:10]
    _msg(d, thread, "comment", who, file=file, line=int(line or 1), quote=(quote or "")[:300], text=text[:8000])
    return thread


def reply(d, who, thread, text, kind="reply"):
    if not re.fullmatch(r"t[0-9a-f]{10}", thread or "") or not os.path.isdir(os.path.join(_cdir(d), thread)):
        raise ValueError("No such comment.")
    if kind == "reply" and not (text or "").strip():
        raise ValueError("Write the reply first.")
    _msg(d, thread, kind, who, text=(text or "").strip()[:8000])


def comments(d):
    out = []
    root = _cdir(d)
    if not os.path.isdir(root):
        return out
    files_cache = {}
    for thread in sorted(os.listdir(root)):
        tdir = os.path.join(root, thread)
        if not os.path.isdir(tdir) or not re.fullmatch(r"t[0-9a-f]{10}", thread):
            continue
        msgs = []
        for n in os.listdir(tdir):
            if n.endswith(".json"):
                try:
                    with open(os.path.join(tdir, n), encoding="utf-8") as f:
                        msgs.append(json.load(f))
                except (OSError, ValueError):
                    pass
        msgs.sort(key=lambda m: (m.get("at") or 0, m.get("id") or ""))
        first = next((m for m in msgs if m.get("kind") == "comment"), None)
        if not first or any(m.get("kind") == "delete" for m in msgs):
            continue
        state = [m["kind"] for m in msgs if m.get("kind") in ("resolve", "reopen")]
        line = first.get("line") or 1
        f = first.get("file") or ""
        if f not in files_cache:
            try:
                with open(writer.safe(d, f), encoding="utf-8", errors="replace") as fh:
                    files_cache[f] = fh.read().split("\n")
            except (OSError, ValueError):
                files_cache[f] = None
        lines, quote = files_cache[f], (first.get("quote") or "").strip()
        if lines is not None and quote and not (0 < line <= len(lines) and quote in lines[line - 1]):
            hits = [i + 1 for i, l in enumerate(lines) if quote in l]
            if hits:  # the text moved: follow it to the nearest line that still holds the quote
                line = min(hits, key=lambda i: abs(i - line))
        out.append({"thread": thread, "file": f, "line": line, "quote": first.get("quote") or "", "missing": lines is None,
                    "resolved": bool(state) and state[-1] == "resolve", "author": first.get("author"), "at": first.get("at"),
                    "messages": [{"author": m.get("author"), "at": m.get("at"), "text": m.get("text"), "kind": m.get("kind")}
                                 for m in msgs if m.get("kind") in ("comment", "reply", "resolve", "reopen")]})
    out.sort(key=lambda t: (t["resolved"], t["file"], t["line"]))
    return out


# ---------------------------------------------------------------- the project file (a .zip with comments)
def export_project_file(con, pid, d):
    _project_json(con, pid, d)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in share_files(d):
            z.write(os.path.join(d, *rel.split("/")), rel)
    return buf.getvalue()


def import_meta(con, pid, d):
    """After a .zip import: use the project.json inside it, if there is one (name, main file, engine)."""
    try:
        with open(os.path.join(d, META, "project.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return
    if meta.get("main") and os.path.isfile(os.path.join(d, *meta["main"].split("/"))):
        con.execute("UPDATE tex_projects SET main=? WHERE id=?", (meta["main"], pid))
    if meta.get("engine"):
        con.execute("UPDATE tex_projects SET settings=? WHERE id=?", (json.dumps({"engine": meta["engine"]}), pid))
