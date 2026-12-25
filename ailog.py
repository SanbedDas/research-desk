"""Every model call the desk makes, recorded: when, what for, which model and backend, whether it worked (and the
error when it did not), how long it took, and the size and SHA-256 of the prompt. Failed attempts are recorded too, so
the fallback chain a job really took can be read back. Prompts and replies themselves are not stored here.

The purpose comes from the thread making the call: background jobs set it to their kind (checks.start), and the feed
refresh, briefings, Write and the peers suggestions set their own."""
import hashlib
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_calls(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, purpose TEXT, model TEXT, backend TEXT,
  ok INTEGER, error TEXT DEFAULT '', prompt_sha TEXT, prompt_chars INTEGER, reply_chars INTEGER, ms INTEGER);
CREATE INDEX IF NOT EXISTS ai_calls_at ON ai_calls(at);
"""
_local = threading.local()
KEEP = 20000  # the newest calls kept


def init(con):
    con.executescript(SCHEMA)
    con.commit()


def set_purpose(p):
    _local.purpose = str(p or "")[:60]


def purpose():
    return getattr(_local, "purpose", "") or "other"


def record(db, model, backend, prompt, reply=None, error=None, started=None):
    """Write one call. Never raises: recording must not break the call it records."""
    try:
        con = db()
        try:
            con.execute("INSERT INTO ai_calls(at,purpose,model,backend,ok,error,prompt_sha,prompt_chars,reply_chars,ms) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (time.strftime("%Y-%m-%dT%H:%M:%S"), purpose(), str(model or ""), backend, 0 if error else 1,
                         str(error or "")[:500], hashlib.sha256((prompt or "").encode("utf-8", "replace")).hexdigest(),
                         len(prompt or ""), len(reply or ""), int((time.time() - started) * 1000) if started else None))
            con.execute("DELETE FROM ai_calls WHERE id <= (SELECT MAX(id) FROM ai_calls) - ?", (KEEP,))
            con.commit()
        finally:
            con.close()
    except Exception:  # noqa: BLE001
        pass


def recent(con, limit=200):
    rows = [dict(r) for r in con.execute("SELECT * FROM ai_calls ORDER BY id DESC LIMIT ?", (limit,))]
    by = {}
    for r in con.execute("SELECT purpose, model, COUNT(*) AS n, SUM(ok) AS ok, SUM(prompt_chars) AS chars FROM ai_calls "
                         "WHERE at >= date('now','-30 day') GROUP BY purpose, model ORDER BY n DESC"):
        by.setdefault(r["purpose"], []).append(dict(r))
    return {"calls": rows, "by_purpose": by}
