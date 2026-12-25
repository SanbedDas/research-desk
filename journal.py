"""Logbook (once the Research Journal): a dated log of the research, in your words, beside what the desk saw you do that day.

Entries are short Markdown log entries (a kind is kept for entries written before 0.39.1, not shown) and, if you choose, a
Research project; an entry tied to a project also appears on that project's timeline, and stays in step when you edit
or delete it. Each day also shows its activity, read from the desk's own records with no AI: highlights made, notes
written, project changes, writing, papers added and talks saved.
"""
import datetime as dt
import re
import uuid

# "research_journal", not "journal": desks from before 0.9 still have the Mentor's old journal table, kept as it was
SCHEMA = """
CREATE TABLE IF NOT EXISTS research_journal(id TEXT PRIMARY KEY, day TEXT NOT NULL, at TEXT, kind TEXT DEFAULT 'log', body TEXT DEFAULT '',
  project TEXT DEFAULT '', event TEXT DEFAULT '', created TEXT, updated TEXT);
CREATE INDEX IF NOT EXISTS research_journal_day ON research_journal(day);
"""
KINDS = {"log": "Log", "idea": "Idea", "decision": "Decision", "result": "Result", "question": "Question", "blocker": "Blocker"}


def init(con):
    con.executescript(SCHEMA)
    con.commit()


def _day(s):
    s = str(s or "")[:10]
    try:
        dt.date.fromisoformat(s)
        return s
    except ValueError:
        return dt.date.today().isoformat()


def _event_text(e):
    first = re.sub(r"\s+", " ", re.sub(r"[#>*_`]", "", e["body"] or "")).strip()
    return "Logbook: %s" % (first[:400] + ("…" if len(first) > 400 else ""))


def _sync_event(con, e, now):
    """The project timeline line for an entry: added, changed or removed with it."""
    if e["event"]:
        con.execute("DELETE FROM rp_events WHERE id=?", (e["event"],))
    ev = ""
    if e["project"] and con.execute("SELECT 1 FROM rp_projects WHERE id=?", (e["project"],)).fetchone():
        ev = "ev-" + uuid.uuid4().hex[:12]
        con.execute("INSERT INTO rp_events VALUES(?,?,?,?,?,?)", (ev, e["project"], e["at"], "log", _event_text(e), ""))
        con.execute("UPDATE rp_projects SET updated=? WHERE id=?", (now, e["project"]))
    con.execute("UPDATE research_journal SET event=? WHERE id=?", (ev, e["id"]))


def save(con, body, now):
    eid = str(body.get("id") or "")
    kind = body.get("kind") if body.get("kind") in KINDS else None
    if eid:
        old = con.execute("SELECT * FROM research_journal WHERE id=?", (eid,)).fetchone()
        if not old:
            raise ValueError("No such entry.")
        e = dict(old)
        if "body" in body:
            e["body"] = str(body["body"] or "")[:50000]
        if kind:
            e["kind"] = kind
        if "project" in body:
            e["project"] = str(body["project"] or "")
        if "day" in body:
            e["day"] = _day(body["day"])
            e["at"] = e["day"] + (e["at"] or "T12:00:00")[10:]
        e["updated"] = now
        con.execute("UPDATE research_journal SET day=?, at=?, kind=?, body=?, project=?, updated=? WHERE id=?",
                    (e["day"], e["at"], e["kind"], e["body"], e["project"], now, eid))
    else:
        text = str(body.get("body") or "").strip()
        if not text:
            raise ValueError("Write something first.")
        day = _day(body.get("day") or now)
        at = now if day == now[:10] else day + "T12:00:00"
        e = {"id": "jr-" + uuid.uuid4().hex[:12], "day": day, "at": at, "kind": kind or "log", "body": text[:50000],
             "project": str(body.get("project") or ""), "event": "", "created": now, "updated": now}
        con.execute("INSERT INTO research_journal VALUES(?,?,?,?,?,?,?,?,?)", tuple(e[k] for k in
                    ("id", "day", "at", "kind", "body", "project", "event", "created", "updated")))
    _sync_event(con, e, now)
    con.commit()
    return dict(con.execute("SELECT * FROM research_journal WHERE id=?", (e["id"],)).fetchone())


def delete(con, eid):
    r = con.execute("SELECT event FROM research_journal WHERE id=?", (eid,)).fetchone()
    if r and r["event"]:
        con.execute("DELETE FROM rp_events WHERE id=?", (r["event"],))
    con.execute("DELETE FROM research_journal WHERE id=?", (eid,))
    con.commit()


def _q(con, sql, args):
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except Exception:  # noqa: BLE001  (a part of the desk not set up yet)
        return []


def activity(con, start, end):
    """{day: [{kind, text, url}]}: what the desk recorded between two days (inclusive), grouped and counted."""
    lo, hi = start, end + "T99"
    out = {}

    def add(day, kind, text, url=""):
        out.setdefault(day, []).append({"kind": kind, "text": text, "url": url})
    for r in _q(con, "SELECT substr(n.created,1,10) AS d, n.paper_id, p.title, COUNT(*) AS c FROM pdf_notes n JOIN papers p ON p.id=n.paper_id "
                     "WHERE n.created BETWEEN ? AND ? GROUP BY d, n.paper_id", (lo, hi)):
        add(r["d"], "highlight", "%d highlight%s in %s" % (r["c"], "s" if r["c"] > 1 else "", r["title"]), "/reader?paper=" + r["paper_id"])
    for r in _q(con, "SELECT substr(created,1,10) AS d, id, title FROM notes WHERE created BETWEEN ? AND ?", (lo, hi)):
        add(r["d"], "note", "Note written: " + (r["title"] or "Untitled"), "/notes?note=" + r["id"])
    for r in _q(con, "SELECT substr(e.at,1,10) AS d, e.project, p.title, COUNT(*) AS c FROM rp_events e JOIN rp_projects p ON p.id=e.project "
                     "WHERE e.at BETWEEN ? AND ? AND e.text NOT LIKE 'Journal: %' AND e.text NOT LIKE 'Logbook: %' GROUP BY d, e.project", (lo, hi)):
        add(r["d"], "project", "%d change%s in %s" % (r["c"], "s" if r["c"] > 1 else "", r["title"]), "/research?p=" + r["project"] + "&view=timeline")
    for r in _q(con, "SELECT substr(h.at,1,10) AS d, h.project_id, t.name, COUNT(*) AS c FROM tex_history h JOIN tex_projects t ON t.id=h.project_id "
                     "WHERE h.at BETWEEN ? AND ? GROUP BY d, h.project_id", (lo, hi)):
        add(r["d"], "writing", "Wrote in " + r["name"], "/write#p=" + r["project_id"])
    for r in _q(con, "SELECT substr(lib_added,1,10) AS d, COUNT(*) AS c FROM papers WHERE lib_added BETWEEN ? AND ? GROUP BY d", (lo, hi)):
        add(r["d"], "library", "%d paper%s added to the library" % (r["c"], "s" if r["c"] > 1 else ""), "/library")
    for r in _q(con, "SELECT substr(saved_at,1,10) AS d, COUNT(*) AS c FROM talks WHERE saved=1 AND saved_at BETWEEN ? AND ? GROUP BY d", (lo, hi)):
        add(r["d"], "talk", "%d talk%s saved" % (r["c"], "s" if r["c"] > 1 else ""), "/talks?view=library")
    return out


def get(con, query):
    """Entries and activity for a span of days (default: the last 30), or a search across all entries."""
    q = (query.get("q") or "").strip()
    projects = {r["id"]: r["title"] for r in _q(con, "SELECT id, title FROM rp_projects", ())}
    if q:
        rows = _q(con, "SELECT * FROM research_journal WHERE body LIKE ? ORDER BY at DESC LIMIT 200", ("%" + q + "%",))
        act = {}
    else:
        end = _day(query.get("end") or dt.date.today().isoformat())
        start = _day(query.get("start") or (dt.date.fromisoformat(end) - dt.timedelta(days=29)).isoformat())
        rows = _q(con, "SELECT * FROM research_journal WHERE day BETWEEN ? AND ? ORDER BY day DESC, at DESC", (start, end))
        act = activity(con, start, end)
    for r in rows:
        r["project_title"] = projects.get(r["project"], "")
    marks = {r["d"]: r["c"] for r in _q(con, "SELECT day AS d, COUNT(*) AS c FROM research_journal GROUP BY day", ())}
    return {"entries": rows, "activity": act, "days": marks, "kinds": KINDS,
            "projects": [{"id": k, "title": v} for k, v in projects.items()]}


def markdown(con, start, end):
    rows = _q(con, "SELECT * FROM research_journal WHERE day BETWEEN ? AND ? ORDER BY day, at", (_day(start), _day(end)))
    projects = {r["id"]: r["title"] for r in _q(con, "SELECT id, title FROM rp_projects", ())}
    out, day = ["# Research journal, %s to %s" % (_day(start), _day(end)), ""], ""
    for r in rows:
        if r["day"] != day:
            day = r["day"]
            out += ["## " + dt.date.fromisoformat(day).strftime("%A %d %B %Y"), ""]
        tag = (r["at"] or "")[11:16] + (" · " + projects[r["project"]] if r["project"] in projects else "")
        out += ["**%s**" % tag, "", r["body"].strip(), ""]
    return "\n".join(out)
