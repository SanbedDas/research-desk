"""Files made in a page (a chat as Markdown or LaTeX, …) handed back to the server only so the user can choose where
to save them, the same way every download works in Research Desk. They expire after an hour."""
import os
import re
import time
import uuid

TYPES = {"md": "text/markdown; charset=utf-8", "tex": "application/x-tex; charset=utf-8", "txt": "text/plain; charset=utf-8",
         "json": "application/json", "pdf": "application/pdf", "zip": "application/zip",
         "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def _dir(data_dir):
    d = os.path.join(data_dir, "exports")
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        try:
            if os.path.getmtime(os.path.join(d, f)) < time.time() - 3600:
                os.remove(os.path.join(d, f))
        except OSError:
            pass
    return d


def put(data_dir, ext, text):
    if ext not in TYPES:
        raise ValueError("Unknown file type.")
    data = text if isinstance(text, bytes) else str(text or "").encode("utf-8")
    if not data or len(data) > 50 * 1024 * 1024:
        raise ValueError("Nothing to save.")
    token = uuid.uuid4().hex
    with open(os.path.join(_dir(data_dir), "t%s.%s" % (token, ext)), "wb") as f:
        f.write(data)
    return token


def get(data_dir, token, ext):
    if not re.fullmatch(r"[0-9a-f]{32}", token or "") or ext not in TYPES:
        raise ValueError("No such file.")
    path = os.path.join(_dir(data_dir), "t%s.%s" % (token, ext))
    if not os.path.isfile(path):
        raise ValueError("That file has expired. Export it again.")
    with open(path, "rb") as f:
        return f.read(), TYPES[ext]
