"""Package an add-on folder for release: python3 tools/package_addon.py <folder> [--out dist] [--url-base https://...]

Writes <id>-<version>.zip (the folder without data, git, caches, .app bundles or the manifest's "exclude" list) and
prints its SHA-256 and the entry to put in an add-on list (addons.json). See ADDONS.md."""
import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import addons  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("folder")
ap.add_argument("--out", default="dist")
ap.add_argument("--url-base", default="", help="where the .zip will be downloaded from, for the list entry")
a = ap.parse_args()
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "VERSION")) as f:
    addons.CTX["version"] = f.read().strip()
data, m = addons.pack(a.folder)
os.makedirs(a.out, exist_ok=True)
name = "%s-%s.zip" % (m["id"], m["version"])
with open(os.path.join(a.out, name), "wb") as f:
    f.write(data)
sha = hashlib.sha256(data).hexdigest()
with open(os.path.join(a.out, name + ".sha256"), "w") as f:
    f.write("%s  %s\n" % (sha, name))
entry = {k: m.get(k, "") for k in ("id", "name", "version", "description", "desk_min")}
entry.update(url=(a.url_base.rstrip("/") + "/" + name) if a.url_base else name, sha256=sha)
print("%s  %d KB" % (os.path.join(a.out, name), len(data) // 1024))
print(json.dumps(entry, indent=2))
