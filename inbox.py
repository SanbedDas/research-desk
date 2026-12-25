"""Research Inbox and reading queue.

The Inbox is everything new that has not been dealt with yet: papers from the feed, peers, topics and Radar in the
last two weeks, new talks on your topics, and the AI suggestions and discoveries waiting in your Research projects.
Each paper or talk is dealt with once: queued to read, saved, or dismissed (a dismissed paper also teaches the
feed's ranking, as "Not for me" does). The reading queue is the papers you mean to read, in the order you choose.
Nothing is fetched and no AI is used here.
"""
import datetime as dt

import library

SCHEMA = """
CREATE TABLE IF NOT EXISTS inbox_done(key TEXT PRIMARY KEY, action TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS reading_queue(paper_id TEXT PRIMARY KEY, ord REAL, added TEXT);
"""
DAYS = 14


def init(con):
    con.executescript(SCHEMA)
    con.commit()


def _since(days=DAYS):
    return (dt.datetime.now() - dt.timedelta(days=days)).replace(microsecond=0).isoformat()


def papers(con):
    return [dict(r) for r in con.execute(
        "SELECT id,title,authors,year,venue,url,doi,why,closeness,transfer,kind,added,watch,project FROM papers "
        "WHERE kind IN ('feed','peer','topic','radar') AND added>=? AND status='unread' AND vote=0 AND %s "
        "AND ('paper:'||id) NOT IN (SELECT key FROM inbox_done) AND id NOT IN (SELECT paper_id FROM reading_queue) "
        "ORDER BY closeness+transfer DESC, added DESC LIMIT 80" % ("NOT " + library.IN_LIBRARY), (_since(),))]


def talks(con):
    try:
        return [dict(r) for r in con.execute(
            "SELECT id,kind,title,url,source_name,speaker,published,duration,score,found_at,topics FROM talks "
            "WHERE hidden=0 AND saved=0 AND found_at>=? AND ('talk:'||id) NOT IN (SELECT key FROM inbox_done) "
            "ORDER BY score DESC, found_at DESC LIMIT 30", (_since(),))]
    except Exception:  # noqa: BLE001  (a desk without Talks yet)
        return []


def waiting(con):
    """Per project: AI suggestions and discoveries waiting for a decision (they are reviewed in Research)."""
    out = []
    for p in con.execute("SELECT id,title FROM rp_projects WHERE status!='done' ORDER BY COALESCE(updated,created) DESC"):
        s = con.execute("SELECT COUNT(*) FROM rp_suggestions WHERE project=? AND status='pending'", (p["id"],)).fetchone()[0]
        d = con.execute("SELECT COUNT(*) FROM rp_discoveries WHERE project=? AND status='pending'", (p["id"],)).fetchone()[0]
        if s or d:
            out.append({"project": p["id"], "title": p["title"], "suggestions": s, "discoveries": d})
    return out


def queue(con):
    return [dict(r) for r in con.execute(
        "SELECT p.id,p.title,p.authors,p.year,p.venue,p.url,p.status,q.ord,q.added,"
        "(SELECT COUNT(*) FROM pdf_notes n WHERE n.paper_id=p.id) AS highlights "
        "FROM reading_queue q JOIN papers p ON p.id=q.paper_id ORDER BY q.ord")]


def counts(con):
    return {"papers": len(papers(con)), "talks": len(talks(con)), "waiting": sum(w["suggestions"] + w["discoveries"] for w in waiting(con)),
            "queue": con.execute("SELECT COUNT(*) FROM reading_queue").fetchone()[0]}


def get(con):
    return {"papers": papers(con), "talks": talks(con), "waiting": waiting(con), "queue": queue(con), "counts": counts(con)}


def _done(con, key, action, now):
    con.execute("INSERT OR REPLACE INTO inbox_done VALUES(?,?,?)", (key, action, now))


def enqueue(con, pid, now, top=False):
    """Put a paper in the reading queue (and in the library, where a queued paper belongs)."""
    if not con.execute("SELECT 1 FROM papers WHERE id=?", (pid,)).fetchone():
        raise ValueError("No such paper.")
    ends = con.execute("SELECT MIN(ord), MAX(ord) FROM reading_queue").fetchone()
    ordv = ((ends[0] or 0) - 1) if top else ((ends[1] or 0) + 1)
    con.execute("INSERT OR IGNORE INTO reading_queue VALUES(?,?,?)", (pid, ordv, now))
    con.execute("UPDATE papers SET in_library=1, lib_added=COALESCE(lib_added, ?) WHERE id=? AND in_library!=1", (now, pid))


def act(con, body, now):
    """One decision on an inbox item, or a change to the queue."""
    a, kind, iid = body.get("action"), body.get("kind"), str(body.get("id") or "")
    if kind == "paper":
        before = con.execute("SELECT in_library FROM papers WHERE id=?", (iid,)).fetchone()
        if a == "queue":
            enqueue(con, iid, now, bool(body.get("top")))
        elif a == "save":
            con.execute("UPDATE papers SET in_library=1, lib_added=COALESCE(lib_added, ?) WHERE id=?", (now, iid))
        elif a == "dismiss":
            con.execute("UPDATE papers SET vote=-1 WHERE id=?", (iid,))  # as "Not for me": the ranking learns from it
        elif a == "undo":  # back as it was: out of the queue, the library and the "not for me" list if the inbox put it there
            d = con.execute("SELECT action FROM inbox_done WHERE key=?", ("paper:" + iid,)).fetchone()
            act_, _, was = (d[0] if d else "").partition("|")
            con.execute("DELETE FROM inbox_done WHERE key=?", ("paper:" + iid,))
            if act_ == "queue":
                con.execute("DELETE FROM reading_queue WHERE paper_id=?", (iid,))
            if act_ in ("queue", "save") and was != "":
                con.execute("UPDATE papers SET in_library=? WHERE id=?", (int(was), iid))
            if act_ == "dismiss":
                con.execute("UPDATE papers SET vote=0 WHERE id=? AND vote=-1", (iid,))
        else:
            raise ValueError("Unknown action.")
        if a != "undo":
            _done(con, "paper:" + iid, "%s|%s" % (a, before[0] if before else ""), now)
    elif kind == "talk":
        if a == "save":
            con.execute("UPDATE talks SET saved=1, saved_at=? WHERE id=?", (now, iid))
        elif a == "dismiss":
            con.execute("UPDATE talks SET hidden=1 WHERE id=?", (iid,))
        elif a == "undo":
            con.execute("UPDATE talks SET hidden=0 WHERE id=?", (iid,))
            con.execute("DELETE FROM inbox_done WHERE key=?", ("talk:" + iid,))
        else:
            raise ValueError("Unknown action.")
        if a != "undo":
            _done(con, "talk:" + iid, a, now)
    elif kind == "queue":
        if a == "add":
            enqueue(con, iid, now, bool(body.get("top")))
        elif a == "remove":
            con.execute("DELETE FROM reading_queue WHERE paper_id=?", (iid,))
        elif a == "read":  # finished: marked read, and out of the queue
            con.execute("UPDATE papers SET status='read' WHERE id=?", (iid,))
            con.execute("DELETE FROM reading_queue WHERE paper_id=?", (iid,))
        elif a == "reading":
            con.execute("UPDATE papers SET status='reading' WHERE id=?", (iid,))
        elif a == "order":  # the whole queue in its new order
            for i, pid in enumerate(body.get("ids") or []):
                con.execute("UPDATE reading_queue SET ord=? WHERE paper_id=?", (float(i), str(pid)))
        else:
            raise ValueError("Unknown action.")
    else:
        raise ValueError("Unknown item.")
    con.commit()
    return {"ok": True, "counts": counts(con), "queue": queue(con)}
