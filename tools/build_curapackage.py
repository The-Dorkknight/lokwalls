#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""Build marketplace/LoKWalls.curapackage from cura_plugin/LoKWalls (run tools/sync_engine.py first).

The .curapackage is what the Cura Marketplace takes, and what you can drag onto a Cura window.
Usage: python3 tools/build_curapackage.py [--out DIR]   (stdlib only)
"""
import argparse
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_DIR = os.path.join(ROOT, "cura_plugin", "LoKWalls")
PACKAGE_ID = "LoKWalls"


def svg_problems(folder=PLUGIN_DIR):
    """Cura adds fill= to the root <svg>; a second one breaks the XML and crashes Cura at start."""
    bad = []
    for base, _dirs, files in os.walk(folder):
        for name in files:
            if name.lower().endswith(".svg"):
                with open(os.path.join(base, name), encoding="utf-8") as fh:
                    m = re.search(r"<svg\b[^>]*>", fh.read(), re.S)
                if m and re.search(r"\bfill\s*=", m.group(0)):
                    bad.append(name)
    return bad


def build(out_dir):
    bad = svg_problems()
    if bad:
        raise SystemExit("Refusing to build: root <svg> has fill= in %s (it crashes Cura)" % ", ".join(bad))
    with open(os.path.join(PLUGIN_DIR, "plugin.json"), encoding="utf-8") as fh:
        info = json.load(fh)
    package = {"author": {"author_id": "The-Dorkknight", "display_name": "Matthew Armstrong",
                          "website": "https://github.com/The-Dorkknight"},
               "description": info["description"], "display_name": info["name"], "icon_url": "",
               "package_id": PACKAGE_ID, "package_type": "plugin", "package_version": info["version"],
               "sdk_version": "8.0.0", "sdk_version_semver": "8.0.0",
               "website": "https://github.com/The-Dorkknight/lokwalls"}
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, PACKAGE_ID + ".curapackage")
    with zipfile.ZipFile(path + ".part", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("package.json", json.dumps(package, indent=2))
        for base, dirs, files in os.walk(PLUGIN_DIR):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for name in sorted(files):
                if name.endswith(".pyc"):
                    continue
                full = os.path.join(base, name)
                rel = os.path.relpath(full, PLUGIN_DIR).replace(os.sep, "/")
                z.write(full, "files/plugins/%s/%s" % (PACKAGE_ID, rel))
    os.replace(path + ".part", path)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=os.path.join(ROOT, "marketplace"))
    print(build(ap.parse_args(argv).out))


if __name__ == "__main__":
    sys.exit(main())
