"""Syntax check of every page's JavaScript (inline <script> blocks and static/*.js) with `node --check`.
A syntax error stops a whole page from loading, and the smoke test, which talks to the server, does not see it.
Run from the app folder: python3 tests/check_pages.py [file.html ...]. Exits 1 on any error."""
import glob
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def scripts(path):
    text = open(path, encoding="utf-8").read()
    if path.endswith(".js"):
        return [(1, text)]
    out = []
    for m in re.finditer(r"<script(\s[^>]*)?>([\s\S]*?)</script>", text):
        attrs = m.group(1) or ""
        if "src=" in attrs or not m.group(2).strip() or re.search(r"type=[\"'](?!text/javascript|module)", attrs):
            continue
        out.append((text[:m.start(2)].count("\n") + 1, m.group(2)))
    return out


def main(paths):
    paths = paths or sorted(glob.glob(os.path.join(ROOT, "static", "*.html")) + glob.glob(os.path.join(ROOT, "static", "*.js")))
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for path in paths:
            for line, code in scripts(path):
                f = os.path.join(tmp, "page.js")
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write("\n" * (line - 1) + code)  # keep the page's line numbers in the error
                r = subprocess.run(["node", "--check", f], capture_output=True, text=True)
                if r.returncode:
                    bad += 1
                    err = r.stderr.replace(f, os.path.relpath(path, ROOT)).strip().splitlines()
                    print("\n".join(err[:6]) + "\n")
    print("pages: %d file(s), %s" % (len(paths), "%d script(s) with errors" % bad if bad else "no syntax errors"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
