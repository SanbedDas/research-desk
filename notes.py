"""Notes on the desk: ideas, questions and plans the user jots down, in Markdown with LaTeX, sorted into folders."""
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes(
  id TEXT PRIMARY KEY, title TEXT DEFAULT '', body TEXT DEFAULT '', tags TEXT DEFAULT '', pinned INTEGER DEFAULT 0,
  created TEXT, updated TEXT, folder TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS note_folders(id TEXT PRIMARY KEY, name TEXT NOT NULL, ord REAL DEFAULT 0, created TEXT);
"""
FIELDS = {"title": 300, "body": 200000, "tags": 500, "folder": 40}


def init(con):
    con.executescript(SCHEMA)
    if "folder" not in [r[1] for r in con.execute("PRAGMA table_info(notes)")]:
        con.execute("ALTER TABLE notes ADD COLUMN folder TEXT DEFAULT ''")
    con.commit()


def folders(con):
    return [dict(r) for r in con.execute("SELECT * FROM note_folders ORDER BY ord, lower(name)")]


def save_folder(con, body, now):
    """Create a folder (no id) or rename one. Names are unique, ignoring case."""
    name = " ".join(str(body.get("name") or "").split())[:80]
    if not name:
        raise ValueError("Give the folder a name.")
    fid = str(body.get("id") or "")
    dup = con.execute("SELECT id FROM note_folders WHERE lower(name)=lower(?) AND id!=?", (name, fid)).fetchone()
    if dup:
        raise ValueError("There is already a folder called %s." % name)
    if fid:
        if not con.execute("SELECT 1 FROM note_folders WHERE id=?", (fid,)).fetchone():
            raise ValueError("No such folder.")
        con.execute("UPDATE note_folders SET name=? WHERE id=?", (name, fid))
    else:
        fid = "nf-" + uuid.uuid4().hex[:10]
        top = con.execute("SELECT COALESCE(MAX(ord),0) FROM note_folders").fetchone()[0]
        con.execute("INSERT INTO note_folders VALUES(?,?,?,?)", (fid, name, top + 1, now))
    return dict(con.execute("SELECT * FROM note_folders WHERE id=?", (fid,)).fetchone())


def delete_folder(con, fid):
    """Remove a folder; its notes stay, unfiled."""
    con.execute("UPDATE notes SET folder='' WHERE folder=?", (fid,))
    con.execute("DELETE FROM note_folders WHERE id=?", (fid,))


def listing(con):
    return [dict(r) for r in con.execute("SELECT * FROM notes ORDER BY pinned DESC, COALESCE(updated,created) DESC")]


def save(con, body, now):
    """Add a note (no id) or update one. Returns the saved note."""
    vals = {k: str(body.get(k) or "")[:cap] for k, cap in FIELDS.items() if k in body}
    if "pinned" in body:
        vals["pinned"] = 1 if body["pinned"] else 0
    if vals.get("folder") and not con.execute("SELECT 1 FROM note_folders WHERE id=?", (vals["folder"],)).fetchone():
        raise ValueError("No such folder.")
    nid = str(body.get("id") or "")
    if nid:
        if not con.execute("SELECT 1 FROM notes WHERE id=?", (nid,)).fetchone():
            raise ValueError("No such note.")
        if vals:
            vals["updated"] = now
            con.execute("UPDATE notes SET %s WHERE id=?" % ",".join("%s=?" % k for k in vals), list(vals.values()) + [nid])
    else:
        nid = "note-" + uuid.uuid4().hex[:12]
        vals.update(id=nid, created=now, updated=now)
        con.execute("INSERT INTO notes(%s) VALUES(%s)" % (",".join(vals), ",".join("?" * len(vals))), list(vals.values()))
    return dict(con.execute("SELECT * FROM notes WHERE id=?", (nid,)).fetchone())


def delete(con, nid):
    con.execute("DELETE FROM notes WHERE id=?", (nid,))
