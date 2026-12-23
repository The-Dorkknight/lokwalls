#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Copy the engines and the lock into the Cura plug-in folder (the plug-in must be
self-contained). Run this after every change to them; a test fails if the copies differ."""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "cura_plugin", "LoKWalls")
for src, name in ((("flatlock", "engine.py"), "flatlock_engine.py"),
                  (("shiftlok", "engine.py"), "shiftlok_engine.py"),
                  (("lokwalls", "lock.py"), "lokwalls_lock.py"),
                  (("pinlok", "engine.py"), "pinlok_engine.py")):
    shutil.copyfile(os.path.join(ROOT, *src), os.path.join(PLUGIN, name))
    print("cura_plugin/LoKWalls/%s updated" % name)
# EpoxyLoK: the engine and its Cura glue go in a sub-package of the plug-in
os.makedirs(os.path.join(PLUGIN, "epoxylok"), exist_ok=True)
for name in ("__init__.py", "engine.py", "cura_adapter.py"):
    shutil.copyfile(os.path.join(ROOT, "epoxylok", name), os.path.join(PLUGIN, "epoxylok", name))
    print("cura_plugin/LoKWalls/epoxylok/%s updated" % name)
