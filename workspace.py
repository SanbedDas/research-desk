"""Chat workspace for Research Desk: projects (instructions + knowledge files), skills (reusable /prompts) and custom
instructions. They reach a conversation as one hidden <desk-context> block in front of its first message, so they
work the same for Feynman and for any model, and survive switching models mid-chat."""
import os
import re
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, name TEXT, description TEXT DEFAULT '', instructions TEXT DEFAULT '',
  created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS project_files(id TEXT PRIMARY KEY, project_id TEXT, name TEXT, kind TEXT, ref TEXT,
  content TEXT, chars INTEGER, added TEXT);
CREATE TABLE IF NOT EXISTS chat_meta(session_path TEXT PRIMARY KEY, project_id TEXT);
CREATE TABLE IF NOT EXISTS chat_folders(id TEXT PRIMARY KEY, name TEXT NOT NULL, ord REAL DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS chat_in_folder(session_path TEXT PRIMARY KEY, folder_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS skills(id TEXT PRIMARY KEY, name TEXT UNIQUE, description TEXT DEFAULT '', body TEXT,
  auto INTEGER DEFAULT 0, created TEXT);
"""
MAX_CONTEXT = 150_000  # characters of project knowledge sent with a chat's first message
TEXT_EXT = (".md", ".txt", ".tex", ".bib", ".csv", ".tsv", ".json", ".py", ".m", ".r", ".jl", ".c", ".cpp", ".h", ".yaml",
            ".yml", ".html", ".xml", ".rst", ".log")

STARTER_SKILLS = [
    ("referee", "Referee report on a manuscript or abstract",
     "Act as a demanding but fair referee for a leading journal in the user's field. For the text below give: a two-line "
     "summary, the main claims, the single weakest assumption, missing controls or analyses, whether the conclusions "
     "follow, and a recommendation with the three changes that would most improve it.\n\n{{input}}"),
    ("derive", "Check a derivation step by step",
     "Check this derivation line by line. Restate each step, say whether it follows, and pinpoint the first error or "
     "unjustified step. Use LaTeX for equations.\n\n{{input}}"),
    ("explain", "Explain a concept, intuition first",
     "Explain the following to a researcher in the user's field: intuition first, then the key equations or mechanisms, "
     "then one concrete example connected to their own work where that is natural.\n\n{{input}}"),
    ("code", "Review research code",
     "Review this research code (any language) for correctness, numerical stability, reproducibility and speed. "
     "List concrete fixes with corrected code.\n\n{{input}}"),
    ("polish", "Polish academic writing",
     "Edit the following for a physics paper: clearer, shorter, precise, no hype, British or American spelling kept as is. "
     "Return the edited text, then a short list of what changed.\n\n{{input}}"),
]


def init(con, now):
    con.executescript(SCHEMA)
    if con.execute("SELECT COUNT(*) FROM skills").fetchone()[0] == 0:
        for i, (name, desc, body) in enumerate(STARTER_SKILLS):
            con.execute("INSERT INTO skills VALUES(?,?,?,?,?,?)", ("s%d" % i, name, desc, body, 0, now))
    con.commit()


def new_id(prefix):
    return "%s%d" % (prefix, time.time() * 1000)


# ---------------------------------------------------------------- skills
def slug(name):
    return re.sub(r"[^a-z0-9-]+", "-", (name or "").strip().lower()).strip("-")[:40]


def expand_skill(con, message):
    """'/name rest' -> the skill's text with rest in place of {{input}} (or appended). Unknown names pass through,
    so Feynman's own workflows (/lit, /deepresearch ...) still reach Feynman."""
    m = re.match(r"^/([\w-]+)\s*(.*)$", message, re.S)
    if not m:
        return message
    row = con.execute("SELECT body FROM skills WHERE name=?", (m.group(1).lower(),)).fetchone()
    if not row:
        return message
    body, rest = row["body"], m.group(2).strip()
    if "{{input}}" in body or "$ARGUMENTS" in body:
        return body.replace("{{input}}", rest).replace("$ARGUMENTS", rest).strip()
    return (body + ("\n\n" + rest if rest else "")).strip()


# ---------------------------------------------------------------- Academic Research Skills (ARS)
# Installed into Feynman as a Pi package (github.com/Imbad0202/academic-research-skills, CC BY-NC 4.0). Its /ars-*
# commands reach ARS skills through the package's own Pi wrapper, except those that trigger `deep-research`: Feynman
# ships a skill with that name which wins, so they go through the ars-deep-research alias skill instead.
ARS_ROOT = os.path.expanduser("~/.feynman/agent/git/github.com/Imbad0202/academic-research-skills")


def ars_route(message):
    m = re.match(r"^/(ars-[a-z0-9-]+)(?:\s+([\s\S]*))?$", message)
    path = os.path.join(ARS_ROOT, "commands", (m.group(1) if m else "") + ".md")
    if not m or not os.path.isfile(path):
        return message
    body = re.sub(r"^---\r?\n[\s\S]*?\r?\n---\r?\n?", "", open(path, encoding="utf-8").read()).strip()
    if "Trigger the `deep-research`" not in body:
        return message  # the package's wrapper handles the rest
    args = (m.group(2) or "").strip()
    text = re.sub(r"\$ARGUMENTS|\$@", lambda _: args, body)
    if args and "$ARGUMENTS" not in body and "$@" not in body:
        text += "\n\nUser request / arguments:\n" + args
    return "/skill:ars-deep-research " + text


# ---------------------------------------------------------------- knowledge files
def pdf_text(data):
    """Text of a PDF, with pypdf (pure Python, installed by the installers)."""
    try:
        import io
        import logging
        import pypdf
    except ImportError:
        raise ValueError("Reading PDFs needs pypdf. Run the installer again (it adds pypdf).")
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # font-encoding chatter, not errors
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as e:
        raise ValueError("Could not read that PDF: %s" % e)
    if not text.strip():
        raise ValueError("Could not read text from that PDF (it may be scanned images).")
    return text


def paper_text(p):
    return "\n".join(x for x in (
        "Title: " + (p["title"] or ""), "Authors: " + (p["authors"] or ""),
        ("Year: " + p["year"]) if p["year"] else "", ("Venue: " + p["venue"]) if p["venue"] else "",
        ("Link: " + p["url"]) if p["url"] else "", ("Abstract: " + p["abstract"]) if p["abstract"] else "",
        ("My notes: " + p["notes"]) if p["notes"] else "") if x)


# ---------------------------------------------------------------- the context block
def build_context(con, project_id=None, profile=None, instructions="", extra=""):
    parts = [extra] if extra else []
    if instructions.strip():
        parts.append("<custom-instructions>\n%s\n</custom-instructions>" % instructions.strip())
    if profile:
        parts.append("<research-profile>\nThe person asking is a researcher. Pitch answers to their work.\n"
                     "Current questions: %s\nMethods and tools: %s\nPublished work: %s\n</research-profile>"
                     % (profile.get("current", ""), profile.get("methods", ""), profile.get("paper", "")))
    auto = [r for r in con.execute("SELECT name, body FROM skills WHERE auto=1")]
    if auto:
        parts.append("<always-on-skills>\n%s\n</always-on-skills>" % "\n\n".join(
            "## %s\n%s" % (r["name"], r["body"].replace("{{input}}", "").strip()) for r in auto))
    if project_id:
        pr = con.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if pr:
            block = ['<project name="%s">' % pr["name"].replace('"', "'")]
            if pr["description"]:
                block.append("About: " + pr["description"])
            if pr["instructions"]:
                block.append("Project instructions:\n" + pr["instructions"])
            budget = MAX_CONTEXT
            for f in con.execute("SELECT name, content FROM project_files WHERE project_id=? ORDER BY added", (project_id,)):
                text = f["content"] or ""
                if budget <= 0:
                    block.append('<file name="%s">[left out: the project knowledge limit was reached]</file>' % f["name"])
                    continue
                block.append('<file name="%s">\n%s\n</file>' % (f["name"], text[:budget]))
                budget -= len(text)
            block.append("</project>")
            parts.append("\n".join(block))
    if not parts:
        return ""
    return ("<desk-context>\nBackground for this whole conversation, set up by the user. Follow the instructions; use "
            "the files as reference. Do not mention this block unless asked.\n%s\n</desk-context>" % "\n\n".join(parts))


# ---------------------------------------------------------------- chat folders: sorting conversations, nothing more
# (a project also gives its chats instructions and knowledge files; a folder only groups them)
def chat_folders(con):
    return [dict(r) for r in con.execute("SELECT id, name, ord FROM chat_folders ORDER BY ord, name COLLATE NOCASE")]


def save_chat_folder(con, body, now):
    name = " ".join(str(body.get("name") or "").split())[:80]
    if not name:
        raise ValueError("Give the folder a name.")
    fid = str(body.get("id") or "")
    clash = con.execute("SELECT id FROM chat_folders WHERE lower(name)=lower(?) AND id!=?", (name, fid)).fetchone()
    if clash:
        raise ValueError("There is already a folder called %s." % name)
    if fid:
        if not con.execute("SELECT 1 FROM chat_folders WHERE id=?", (fid,)).fetchone():
            raise ValueError("No such folder.")
        con.execute("UPDATE chat_folders SET name=? WHERE id=?", (name, fid))
    else:
        fid = new_id("cf")
        top = con.execute("SELECT COALESCE(MAX(ord), 0) + 1 FROM chat_folders").fetchone()[0]
        con.execute("INSERT INTO chat_folders VALUES(?,?,?,?)", (fid, name, top, now))
    return dict(con.execute("SELECT id, name, ord FROM chat_folders WHERE id=?", (fid,)).fetchone())


def delete_chat_folder(con, fid):
    """The folder goes; its chats stay, unfiled."""
    con.execute("DELETE FROM chat_in_folder WHERE folder_id=?", (fid,))
    con.execute("DELETE FROM chat_folders WHERE id=?", (fid,))


def move_chat(con, path, fid):
    path = os.path.realpath(path)
    if not fid:
        con.execute("DELETE FROM chat_in_folder WHERE session_path=?", (path,))
        return
    if not con.execute("SELECT 1 FROM chat_folders WHERE id=?", (fid,)).fetchone():
        raise ValueError("No such folder.")
    con.execute("INSERT OR REPLACE INTO chat_in_folder VALUES(?,?)", (path, fid))


def chat_folder_of(con):
    return {r[0]: r[1] for r in con.execute("SELECT session_path, folder_id FROM chat_in_folder")}

