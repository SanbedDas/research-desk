"""The file side of shared projects: what is in a project folder, what changed, and applying a collaborator's change.

* The manifest (collab_files) is the version of each file this desk last agreed with the others: its SHA-256, and
  which change made it (by whom, when).
* A scan walks the folder every couple of seconds. A file that is still being written (changed in the last moment)
  waits for the next scan. A file whose hash differs from the manifest becomes a signed change event: put (added or
  changed, with the version it was based on) or del; a delete and an add of the same content in one scan is a rename.
* Every version of every file is kept in a store by its hash (collab/blobs), so nothing a collaborator sends, and
  nothing you had, is lost: conflicts keep both versions, and the store has the base for a three-way merge.
* Applying a change: if this desk has the version the change was based on, the file is replaced (written to a
  temporary file, then moved into place in one step). If both sides changed it, text files are merged line by line
  when the changes do not overlap. Otherwise the later change stays in place and the other version is saved beside
  it as "name (conflict, Person, date).ext", the same on every desk, so all desks end up with the same files. A file
  changed on one side and deleted on the other is kept.

Build files (.aux, .log, .synctex.gz and the like), hidden files, the compile folder and other apps' conflict copies
(Dropbox's "conflicted copy") are not shared; this desk's own conflict copies are, so settling one settles it everywhere."""
import hashlib
import os
import re
import time

import sharing

SKIP_EXT = (".aux", ".log", ".synctex.gz", ".synctex", ".fdb_latexmk", ".fls", ".bbl", ".blg", ".toc", ".lof", ".lot",
            ".nav", ".snm", ".vrb", ".xdv", ".run.xml", ".bcf", ".rd-tmp", ".rd-part")
MAX_FILE = 1024 * 1024 * 1024
SETTLE = 1.5  # seconds a file must be left alone before it counts as changed

SCHEMA = """
CREATE TABLE IF NOT EXISTS collab_files(project TEXT NOT NULL, path TEXT NOT NULL, sha TEXT, size INTEGER, by TEXT,
  at TEXT, PRIMARY KEY(project, path));
"""


COPY_TAG = re.compile(r" \(conflict, [^()]*, \d{4}-\d\d-\d\d \d\d-\d\d\)")
OUR_COPY = re.compile(r" \(conflict, [^()]*, \d{4}-\d\d-\d\d \d\d-\d\d\)(\.[^.]+)*$")  # conflict_name's: shared like any file


def skip(rel):
    parts = rel.split("/")
    if any(p.startswith(".") for p in parts) or parts[0] in ("__pycache__",):
        return True
    low = rel.lower()
    if low.endswith(SKIP_EXT):
        return True
    return bool(sharing.SKIP_NAME.search(parts[-1])) and not OUR_COPY.search(parts[-1])


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- the version store
def blob_path(data_dir, sha):
    if not re.fullmatch(r"[0-9a-f]{64}", sha or ""):
        raise ValueError("Bad hash.")
    return os.path.join(data_dir, "collab", "blobs", sha[:2], sha)


def has_blob(data_dir, sha):
    return os.path.isfile(blob_path(data_dir, sha))


def put_blob_file(data_dir, src, sha):
    """Copy a file into the store, checking it still has this hash."""
    dst = blob_path(data_dir, sha)
    if os.path.isfile(dst):
        return True
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".rd-part"
    h = hashlib.sha256()
    with open(src, "rb") as f, open(tmp, "wb") as out:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
            out.write(chunk)
    if h.hexdigest() != sha:
        os.remove(tmp)
        return False
    os.replace(tmp, dst)
    return True


def put_blob_bytes(data_dir, data):
    sha = hashlib.sha256(data).hexdigest()
    dst = blob_path(data_dir, sha)
    if not os.path.isfile(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst + ".rd-part", "wb") as f:
            f.write(data)
        os.replace(dst + ".rd-part", dst)
    return sha


def read_blob(data_dir, sha):
    with open(blob_path(data_dir, sha), "rb") as f:
        return f.read()


# ---------------------------------------------------------------- the manifest
def manifest(con, project):
    return {r["path"]: dict(r) for r in con.execute("SELECT * FROM collab_files WHERE project=?", (project,))}


def set_file(con, project, path, sha, size, by, at):
    if sha is None:
        con.execute("DELETE FROM collab_files WHERE project=? AND path=?", (project, path))
    else:
        con.execute("INSERT OR REPLACE INTO collab_files(project,path,sha,size,by,at) VALUES(?,?,?,?,?,?)",
                    (project, path, sha, size, by, at))


def local_files(d):
    """{relative path: (size, mtime)} of the files that are shared."""
    out = {}
    for root, dirs, files in os.walk(d):
        rel_root = os.path.relpath(root, d).replace(os.sep, "/")
        rel_root = "" if rel_root == "." else rel_root + "/"
        dirs[:] = [x for x in dirs if not skip(rel_root + x)]
        for n in files:
            rel = rel_root + n
            if skip(rel):
                continue
            try:
                st = os.stat(os.path.join(root, n))
            except OSError:
                continue
            if st.st_size <= MAX_FILE:
                out[rel] = (st.st_size, st.st_mtime)
    return out


class Watcher:
    """Remembers sizes, times and hashes between scans, so only files that changed are read."""

    def __init__(self):
        self.seen = {}  # (project, path) -> (size, mtime, sha)

    def note(self, project, path, full):
        try:
            st = os.stat(full)
            self.seen[(project, path)] = (st.st_size, st.st_mtime, sha256_file(full))
        except OSError:
            self.seen.pop((project, path), None)

    def changes(self, data_dir, con, project, d, only=None):
        """[(kind, path, sha, size, base, moved_from)] for files that differ from the manifest. only: one path."""
        man = manifest(con, project)
        files = local_files(d)
        if only is not None:
            files = {k: v for k, v in files.items() if k == only}
            man = {k: v for k, v in man.items() if k == only}
        now = time.time()
        puts, dels = [], []
        for rel, (size, mtime) in files.items():
            prev = self.seen.get((project, rel))
            if prev and prev[0] == size and prev[1] == mtime:
                sha = prev[2]
            else:
                if only is None and now - mtime < SETTLE:
                    continue  # still being written
                try:
                    sha = sha256_file(os.path.join(d, *rel.split("/")))
                except OSError:
                    continue
                self.seen[(project, rel)] = (size, mtime, sha)
            m = man.get(rel)
            if not m or m["sha"] != sha:
                if not put_blob_file(data_dir, os.path.join(d, *rel.split("/")), sha):
                    continue  # changed while being read: next scan
                puts.append(["put", rel, sha, size, m["sha"] if m else None, None])
        for rel, m in man.items():
            if rel not in files and not skip(rel):
                dels.append(["del", rel, None, 0, m["sha"], None])
                self.seen.pop((project, rel), None)
        for p in puts:  # a delete and an add of the same content: a rename
            if p[4] is None:
                d_ = next((x for x in dels if x[4] == p[2]), None)
                if d_:
                    p[5] = d_[1]
        return [tuple(x) for x in puts + dels]


# ---------------------------------------------------------------- applying a collaborator's change
def write_atomic(d, rel, data_dir, sha):
    full = sharing._path(d, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    tmp = full + ".rd-part"
    with open(blob_path(data_dir, sha), "rb") as src, open(tmp, "wb") as out:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            out.write(chunk)
    os.replace(tmp, full)
    return full


def remove_file(d, rel):
    full = sharing._path(d, rel)
    if os.path.isfile(full):
        os.remove(full)
    parent = os.path.dirname(full)
    while os.path.realpath(parent) != os.path.realpath(d):  # folders left empty go too
        try:
            os.rmdir(parent)
        except OSError:
            break
        parent = os.path.dirname(parent)


def conflict_name(rel, who, at):
    base, ext = os.path.splitext(rel)
    if base.endswith(".tar"):
        base, ext = base[:-4], ".tar" + ext
    who = re.sub(r"[\\/:*?\"<>|]+", " ", who or "someone").strip()[:40]
    return "%s (conflict, %s, %s)%s" % (base, who, (at or "")[:16].replace("T", " ").replace(":", "-"), ext)


def is_text(rel, data):
    return sharing.is_text(rel, data)


def apply(data_dir, con, project, d, ev, name_of, watcher):
    """Apply one change event. Returns (outcome, extra): outcome is 'applied', 'same', 'merged', 'conflict', 'kept'
    (a delete refused because the file changed) or 'missing' (its content has not arrived yet)."""
    rel, kind = ev["path"], ev["k"]
    man = manifest(con, project).get(rel)
    m_sha = man["sha"] if man else None
    full = sharing._path(d, rel)
    local = sha256_file(full) if os.path.isfile(full) else None
    if kind == "put":
        if local == ev["sha"]:
            set_file(con, project, rel, ev["sha"], ev["size"], ev["d"], ev["at"])
            watcher.note(project, rel, full)
            return "same", None
        if not has_blob(data_dir, ev["sha"]):
            return "missing", ev["sha"]
        if local is None:
            # nothing here (new, or deleted here: a change made elsewhere wins over a delete)
            write_atomic(d, rel, data_dir, ev["sha"])
            set_file(con, project, rel, ev["sha"], ev["size"], ev["d"], ev["at"])
            watcher.note(project, rel, full)
            return "applied", None
        if local == m_sha and ev["base"] == m_sha:
            write_atomic(d, rel, data_dir, ev["sha"])
            set_file(con, project, rel, ev["sha"], ev["size"], ev["d"], ev["at"])
            watcher.note(project, rel, full)
            return "applied", None
        # both changed it. The later change (then the larger device id) stays in place, on every desk alike.
        unsynced = local != m_sha  # changed here and not shared (a viewer's edit): the incoming version wins
        mine = (man["at"] or "", man["by"] or "") if man and not unsynced else ("", "")
        theirs = (ev["at"], ev["d"])
        win_theirs = theirs > mine
        base_sha = ev["base"]
        mine_data = open(full, "rb").read()
        their_data = read_blob(data_dir, ev["sha"])
        if base_sha and has_blob(data_dir, base_sha) and is_text(rel, mine_data) and is_text(rel, their_data):
            base_txt = read_blob(data_dir, base_sha).decode("utf-8", "replace")
            w, l_ = (their_data, mine_data) if win_theirs else (mine_data, their_data)
            text, n = sharing.merge3(base_txt, w.decode("utf-8"), l_.decode("utf-8"))
            if n == 0:
                sha = put_blob_bytes(data_dir, text.encode("utf-8"))
                write_atomic(d, rel, data_dir, sha)
                # the manifest keeps the winning version, so the next scan shares the merged text as a change of it
                win = (ev["sha"], ev["d"], ev["at"]) if win_theirs else (m_sha, man["by"] if man else "", man["at"] if man else "")
                set_file(con, project, rel, win[0], len(text.encode()), win[1], win[2])
                watcher.seen.pop((project, rel), None)
                return "merged", None
        loser_who, loser_at, loser_data = ((name_of("me" if unsynced or not man else man["by"]),
                                            time.strftime("%Y-%m-%dT%H:%M") if unsynced or not man else man["at"], mine_data)
                                           if win_theirs else (name_of(ev["d"]), ev["at"], their_data))
        copy = conflict_name(rel, loser_who, loser_at)
        cfull = sharing._path(d, copy)
        os.makedirs(os.path.dirname(cfull), exist_ok=True)
        with open(cfull + ".rd-part", "wb") as f:
            f.write(loser_data)
        os.replace(cfull + ".rd-part", cfull)
        if win_theirs:
            write_atomic(d, rel, data_dir, ev["sha"])
            set_file(con, project, rel, ev["sha"], ev["size"], ev["d"], ev["at"])
            watcher.note(project, rel, full)
        return "conflict", copy
    # a delete
    if local is None:
        set_file(con, project, rel, None, 0, None, None)
        return "same", None
    if local == m_sha and ev["base"] == m_sha:
        put_blob_file(data_dir, full, local)  # kept in the store, so it can be restored
        remove_file(d, rel)
        set_file(con, project, rel, None, 0, None, None)
        watcher.seen.pop((project, rel), None)
        return "applied", None
    return "kept", None
