"""Equation library: LaTeX equations the user saves from chats and lessons, or types in themselves, and the images
of them the Equations page draws (PNG or SVG, any colour, transparent)."""
import base64
import io
import os
import re
import time
import uuid
import zipfile

SCHEMA = """
CREATE TABLE IF NOT EXISTS equations(
  id TEXT PRIMARY KEY, latex TEXT NOT NULL, display INTEGER DEFAULT 1, title TEXT DEFAULT '', tags TEXT DEFAULT '',
  notes TEXT DEFAULT '', context TEXT DEFAULT '', source TEXT DEFAULT '', source_url TEXT DEFAULT '',
  created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS eq_folders(id TEXT PRIMARY KEY, name TEXT NOT NULL, ord REAL DEFAULT 0, created TEXT);
"""
FIELDS = {"folder": 40, "latex": 20000, "title": 300, "tags": 500, "notes": 20000, "context": 1000, "source": 300, "source_url": 500}


def init(con):
    con.executescript(SCHEMA)
    if "folder" not in [r[1] for r in con.execute("PRAGMA table_info(equations)")]:
        con.execute("ALTER TABLE equations ADD COLUMN folder TEXT DEFAULT ''")  # equations sorted into folders
    con.commit()


def strip_delims(tex):
    """'$$x$$', '\\[x\\]', '$x$' or '\\(x\\)' -> ('x', display?). Plain text is kept as display math."""
    t = (tex or "").strip()
    for left, right, disp in (("$$", "$$", 1), ("\\[", "\\]", 1), ("\\(", "\\)", 0), ("$", "$", 0)):
        if len(t) > len(left) + len(right) and t.startswith(left) and t.endswith(right):
            return t[len(left):-len(right)].strip(), disp
    return t, 1


def _norm(tex):
    return re.sub(r"\s+", "", tex or "")


def listing(con):
    return [dict(r) for r in con.execute("SELECT * FROM equations ORDER BY COALESCE(updated,created) DESC")]


def save(con, body, now):
    """Add or update an equation. Saving LaTeX that is already in the library returns the existing one."""
    vals = {k: str(body.get(k) or "")[:cap] for k, cap in FIELDS.items() if k in body}
    if vals.get("folder") and not con.execute("SELECT 1 FROM eq_folders WHERE id=?", (vals["folder"],)).fetchone():
        raise ValueError("No such folder.")
    if "latex" in vals:
        vals["latex"], disp = strip_delims(vals["latex"])
        vals.setdefault("display", disp)
        if not vals["latex"]:
            raise ValueError("The equation is empty.")
    if "display" in body:
        vals["display"] = 1 if body["display"] else 0
    eid = str(body.get("id") or "")
    if eid:
        if not con.execute("SELECT 1 FROM equations WHERE id=?", (eid,)).fetchone():
            raise ValueError("No such equation.")
        if vals:
            vals["updated"] = now
            con.execute("UPDATE equations SET %s WHERE id=?" % ",".join("%s=?" % k for k in vals), list(vals.values()) + [eid])
        return {"id": eid, "existed": True}
    if "latex" not in vals:
        raise ValueError("The equation is empty.")
    key = _norm(vals["latex"])
    for r in con.execute("SELECT id, latex FROM equations"):
        if _norm(r["latex"]) == key:
            return {"id": r["id"], "existed": True}
    eid = "eq-" + uuid.uuid4().hex[:12]
    vals.update(id=eid, created=now, updated=now)
    con.execute("INSERT INTO equations(%s) VALUES(%s)" % (",".join(vals), ",".join("?" * len(vals))), list(vals.values()))
    return {"id": eid, "existed": False}


def delete(con, eid):
    con.execute("DELETE FROM equations WHERE id=?", (eid,))


# ---------------------------------------------------------------- folders
def folders(con):
    return [dict(r) for r in con.execute("SELECT id, name, ord FROM eq_folders ORDER BY ord, name COLLATE NOCASE")]


def save_folder(con, body, now):
    """Make a folder, or rename one (body has its id)."""
    name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:120]
    fid = str(body.get("id") or "")
    if not name:
        raise ValueError("Give the folder a name.")
    same = con.execute("SELECT name FROM eq_folders WHERE lower(name)=lower(?) AND id!=?", (name, fid)).fetchone()
    if same:
        raise ValueError("There is already a folder called %s." % same[0])
    if fid:
        if not con.execute("UPDATE eq_folders SET name=? WHERE id=?", (name, fid)).rowcount:
            raise ValueError("No such folder.")
    else:
        fid = "ef-" + uuid.uuid4().hex[:10]
        top = con.execute("SELECT COALESCE(MAX(ord), 0) + 1 FROM eq_folders").fetchone()[0]
        con.execute("INSERT INTO eq_folders VALUES(?,?,?,?)", (fid, name, top, now))
    return dict(con.execute("SELECT id, name, ord FROM eq_folders WHERE id=?", (fid,)).fetchone())


def delete_folder(con, fid):
    """Remove a folder; its equations stay, out of any folder."""
    con.execute("UPDATE equations SET folder='' WHERE folder=?", (fid,))
    con.execute("DELETE FROM eq_folders WHERE id=?", (fid,))


def _tex_comment(s):
    return "\n".join("% " + line for line in str(s).splitlines() if line.strip())


def export_tex(eqs, heading=""):
    """A compilable LaTeX document holding the equations, with their titles, tags and notes as comments."""
    out = ["% Research Desk equation library" + (": " + heading if heading else ""), "\\documentclass{article}",
           "\\usepackage{amsmath,amssymb,bm}", "\\begin{document}", ""]
    for e in eqs:
        if e["title"]:
            out.append("\\paragraph{%s}" % re.sub(r"([#$%&_{}])", r"\\\1", e["title"]))
        for label, val in (("tags", e["tags"]), ("source", e["source"]), ("notes", e["notes"])):
            if val:
                out.append(_tex_comment("%s: %s" % (label, val)))
        if re.match(r"\\begin\{(align|gather|multline|equation|eqnarray)\*?\}", e["latex"]):
            out.append(e["latex"])  # already a display environment of its own
        elif e["display"]:
            out += ["\\begin{equation*}", e["latex"], "\\end{equation*}"]
        else:
            out.append("$%s$" % e["latex"])
        out.append("")
    return "\n".join(out + ["\\end{document}", ""])


# ---------------------------------------------------------------- images of equations (drawn in the page, saved here)
IMAGE_TYPES = {"png": "image/png", "svg": "image/svg+xml", "zip": "application/zip"}


def _image_dir(data_dir):
    d = os.path.join(data_dir, "exports")
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):  # an image only has to live until the save dialog has fetched it
        try:
            if os.path.getmtime(os.path.join(d, f)) < time.time() - 3600:
                os.remove(os.path.join(d, f))
        except OSError:
            pass
    return d


def put_images(data_dir, files):
    """files: [{name, data (base64)}]. One file is kept as it is; several go into one .zip. Returns (token, ext)."""
    if not isinstance(files, list) or not files or len(files) > 2000:
        raise ValueError("Nothing to save.")
    clean = []
    for f in files:
        name = re.sub(r"[^\w .()+-]", "_", str(f.get("name") or "equation.png"))[:120]
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in ("png", "svg"):
            raise ValueError("Equation images are PNG or SVG.")
        raw = base64.b64decode(f.get("data") or "")
        if not raw or len(raw) > 60 * 1024 * 1024:
            raise ValueError("That image is too large.")
        clean.append((name, raw, ext))
    token = uuid.uuid4().hex
    if len(clean) == 1:
        ext, data = clean[0][2], clean[0][1]
    else:
        buf, seen = io.BytesIO(), set()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, raw, _ in clean:
                base, n = name, 2
                while name in seen:
                    stem, e = base.rsplit(".", 1)
                    name, n = "%s (%d).%s" % (stem, n, e), n + 1
                seen.add(name)
                z.writestr(name, raw)
        ext, data = "zip", buf.getvalue()
    with open(os.path.join(_image_dir(data_dir), token + "." + ext), "wb") as fh:
        fh.write(data)
    return token, ext


def get_image(data_dir, token, ext):
    if not re.fullmatch(r"[0-9a-f]{32}", token or "") or ext not in IMAGE_TYPES:
        raise ValueError("No such image.")
    path = os.path.join(_image_dir(data_dir), token + "." + ext)
    if not os.path.isfile(path):
        raise ValueError("That image has expired. Make it again.")
    with open(path, "rb") as fh:
        return fh.read(), IMAGE_TYPES[ext]
