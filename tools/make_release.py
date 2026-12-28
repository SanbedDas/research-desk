"""Build a release: python3 tools/make_release.py [OUT_FOLDER]

Writes research-desk-<version>.zip (the files in git that the app uses, in a fixed order with fixed dates, so the same
source gives the same file) and notes.md (the version's part of CHANGELOG.md). Settings -> Updates installs this file
from the GitHub release tagged v<version>."""
import hashlib
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SKIP = ("docs/", "tests/", "tools/", "promo/", ".github/", ".gitignore")
out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist"))
os.chdir(ROOT)
with open("VERSION", encoding="utf-8") as f:
    version = f.read().strip()
files = sorted(f for f in subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard"], text=True).split("\n")
               if f and not f.startswith(SKIP) and os.path.isfile(f))
os.makedirs(out, exist_ok=True)
path = os.path.join(out, "research-desk-%s.zip" % version)
with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
    for f in files:
        i = zipfile.ZipInfo(f, (2026, 1, 1, 0, 0, 0))
        i.external_attr = (0o100755 if os.access(f, os.X_OK) else 0o100644) << 16
        i.compress_type, i.create_system = zipfile.ZIP_DEFLATED, 3
        with open(f, "rb") as g:
            z.writestr(i, g.read())
    z.writestr(zipfile.ZipInfo("files.txt", (2026, 1, 1, 0, 0, 0)), "\n".join(files + ["files.txt"]) + "\n")  # what an update may remove later
with open("CHANGELOG.md", encoding="utf-8") as f:
    m = re.search(r"^## %s .*?\n(.*?)(?=^## |\Z)" % re.escape(version), f.read(), re.S | re.M)
if not m:
    sys.exit("CHANGELOG.md has no section for %s." % version)
with open(os.path.join(out, "notes.md"), "w", encoding="utf-8") as f:
    f.write(re.sub(r"\n[ \t]+(?=[^\s\-*])", " ", m.group(1)).strip() + "\n")
with open(path, "rb") as f:
    print(path, "%d files, %.1f MB, sha256 %s" % (len(files), os.path.getsize(path) / 1e6, hashlib.sha256(f.read()).hexdigest()))
