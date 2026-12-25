"""The desk database's schema version (SQLite's PRAGMA user_version) and the numbered steps that bring an older desk
up to date.

Tables are still created by each module (CREATE TABLE IF NOT EXISTS) and new columns added by its init, which is safe
to repeat. From version 1, any change beyond that (moving data, a new constraint, a backfill) is a numbered step here:
it runs once, in order, inside a transaction, and the version is raised after it. Each step must be safe on a desk of
any earlier version, including a brand-new one."""


def _baseline(con):
    """Version 1: the schema of Research Desk 0.36, as the modules create it. Nothing to change."""


def _evidence_backfill(con):
    """Version 2: evidence statements for accepted AI suggestions, for the Agent. The Agent was removed in 0.50 and its
    code in 0.56; the step stays so the version numbers keep their meaning, and does nothing now."""


STEPS = [
    (1, "baseline: the 0.36 schema", _baseline),
    (2, "evidence statements for accepted AI suggestions", _evidence_backfill),
]
LATEST = STEPS[-1][0]


def version(con):
    return con.execute("PRAGMA user_version").fetchone()[0]


def run(con, log=lambda m: None):
    """Apply the steps this desk has not had. Returns (version before, version after). A desk written by a newer
    Research Desk is left as it is, with a warning."""
    before = version(con)
    if before > LATEST:
        log("database schema %d is newer than this Research Desk (%d): update the app" % (before, LATEST))
        return before, before
    for n, what, step in STEPS:
        if n <= before:
            continue
        try:
            con.execute("BEGIN")
            step(con)
            con.execute("PRAGMA user_version=%d" % n)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        log("database schema %d: %s" % (n, what))
    return before, version(con)
