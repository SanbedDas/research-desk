"""Home: one screen for where the research stands. Active projects and their state, papers waiting to be read,
manuscripts in progress, important papers found in the last week, and the open questions of all projects.
Everything is read from the desk's own database; nothing is fetched and no AI is used."""
import datetime as dt

import library

OPEN = ("", "open", "unsure")


def _rows(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args)]


def projects(con):
    out = []
    for p in _rows(con, "SELECT id,title,question,hypothesis,status,created,updated FROM rp_projects WHERE status='active' "
                        "ORDER BY COALESCE(updated,created) DESC LIMIT 8"):
        pid = p["id"]
        p["counts"] = {r[0]: r[1] for r in con.execute("SELECT kind, COUNT(*) FROM rp_items WHERE project=? GROUP BY kind", (pid,))}
        p["open_questions"] = con.execute("SELECT COUNT(*) FROM rp_items WHERE project=? AND kind='question' AND status IN (?,?,?)",
                                          (pid,) + OPEN).fetchone()[0]
        p["hypotheses"] = {r[0] or "open": r[1] for r in con.execute(
            "SELECT status, COUNT(*) FROM rp_items WHERE project=? AND kind='hypothesis' GROUP BY status", (pid,))}
        p["to_review"] = (con.execute("SELECT COUNT(*) FROM rp_suggestions WHERE project=? AND status='pending'", (pid,)).fetchone()[0]
                          + con.execute("SELECT COUNT(*) FROM rp_discoveries WHERE project=? AND status='pending'", (pid,)).fetchone()[0])
        last = con.execute("SELECT text, at FROM rp_events WHERE project=? ORDER BY at DESC, rowid DESC LIMIT 1", (pid,)).fetchone()
        p["last"] = {"text": last[0], "at": last[1]} if last else None
        out.append(p)
    return out


def reading(con):
    """Your reading queue first, in its order, then the other unread library papers (reading now first)."""
    where = "%s AND kind!='core' AND status IN ('reading','unread') AND vote!=-1" % library.IN_LIBRARY
    papers = _rows(con, "SELECT p.id,p.title,p.authors,p.year,p.venue,p.url,p.status,COALESCE(p.lib_added,p.added) AS added,"
                        "q.ord IS NOT NULL AS queued FROM papers p LEFT JOIN reading_queue q ON q.paper_id=p.id WHERE %s "
                        "ORDER BY q.ord IS NULL, q.ord, p.status='reading' DESC, COALESCE(p.lib_added,p.added) DESC LIMIT 8"
                        % where.replace("status", "p.status").replace("kind", "p.kind").replace("vote", "p.vote"))
    return papers, con.execute("SELECT COUNT(*) FROM papers WHERE " + where).fetchone()[0]


def manuscripts(con):
    return _rows(con, "SELECT id,name,main,created,updated,compiled FROM tex_projects ORDER BY COALESCE(updated,created) DESC LIMIT 6")


def discoveries(con, days=7):
    since = (dt.datetime.now() - dt.timedelta(days=days)).replace(microsecond=0).isoformat()
    return _rows(con, "SELECT id,title,authors,year,url,why,closeness,transfer,kind,added,status FROM papers "
                      "WHERE kind IN ('feed','peer','topic','radar') AND added>=? AND vote!=-1 AND status!='read' "
                      "AND (closeness>=2 OR transfer>=2 OR vote=1) "
                      "ORDER BY vote=1 DESC, closeness+transfer DESC, added DESC LIMIT 8", (since,))


def questions(con):
    return _rows(con, "SELECT i.id,i.title,i.body,i.status,i.updated,i.created,p.id AS project,p.title AS project_title "
                      "FROM rp_items i JOIN rp_projects p ON p.id=i.project WHERE i.kind='question' AND i.status IN (?,?,?) "
                      "AND p.status!='done' ORDER BY COALESCE(i.updated,i.created) DESC LIMIT 12", OPEN)


def get(con):
    to_read, n_read = reading(con)
    setup = not con.execute("SELECT 1 FROM profile WHERE key IN ('current','field') AND TRIM(value)!=''").fetchone()
    import inbox
    return {"setup_needed": setup, "inbox": inbox.counts(con), "projects": projects(con), "reading": to_read, "reading_total": n_read, "manuscripts": manuscripts(con),
            "discoveries": discoveries(con), "questions": questions(con),
            "counts": {"questions": con.execute("SELECT COUNT(*) FROM rp_items i JOIN rp_projects p ON p.id=i.project WHERE "
                                                "i.kind='question' AND i.status IN (?,?,?) AND p.status!='done'", OPEN).fetchone()[0],
                       "projects": con.execute("SELECT COUNT(*) FROM rp_projects WHERE status='active'").fetchone()[0]}}
