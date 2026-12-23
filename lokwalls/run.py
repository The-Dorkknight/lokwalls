#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""The program PrusaSlicer and OrcaSlicer run after every export.

    lokwalls.py --pattern flat  file.gcode     FlatLock
    lokwalls.py --pattern shift file.gcode     Shift-LoK (only once it is unlocked)
    lokwalls.py --pattern pins  file.gcode     PinLoK pinned infill only
    lokwalls.py --pattern flat --pins file.gcode   FlatLock, then PinLoK

Every other option is passed on to the engine (try --pattern flat --help).
The installer copies this file to ~/.lokwalls/lokwalls.py, next to
flatlock_engine.py, shiftlok_engine.py, pinlok_engine.py and lokwalls_lock.py.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_NAME = "FlatLock + Shift-LoK"

PATTERNS = {"flat": "FlatLock", "shift": "Shift-LoK", "pins": "PinLoK"}


def _modules():
    """(flatlock engine, shiftlok engine, lock): the installed copies if they are next
    to this file, otherwise the packages in the source folder."""
    if os.path.isfile(os.path.join(HERE, "flatlock_engine.py")):
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import flatlock_engine as fl
        import lokwalls_lock as lock
        import shiftlok_engine as sl
    else:
        root = os.path.dirname(HERE)
        if root not in sys.path:
            sys.path.insert(0, root)
        from flatlock import engine as fl
        from lokwalls import lock
        from shiftlok import engine as sl
    return fl, sl, lock


def _pins_module():
    if os.path.isfile(os.path.join(HERE, "pinlok_engine.py")):
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import pinlok_engine as pl
    else:
        root = os.path.dirname(HERE)
        if root not in sys.path:
            sys.path.insert(0, root)
        from pinlok import engine as pl
    return pl


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    fl, sl, lock = _modules()
    if argv and argv[0] == "--version":
        print("%s %s (Built %s) WORK IN PROGRESS" % (APP_NAME, fl.__version__, fl.__build_date__))
        return 0
    pattern = None
    pins = False
    rest = []
    k = 0
    while k < len(argv):
        item = argv[k]
        if item == "--pattern" and k + 1 < len(argv):
            pattern = argv[k + 1]
            k += 2
            continue
        if item.startswith("--pattern="):
            pattern = item.split("=", 1)[1]
        elif item == "--pins":
            pins = True
        else:
            rest.append(item)
        k += 1
    if pattern not in PATTERNS:
        sys.stderr.write("%s: say which pattern to use: --pattern flat (FlatLock), --pattern shift "
                         "(Shift-LoK) or --pattern pins (PinLoK). Nothing was changed.\n" % APP_NAME)
        return 2
    if pattern == "pins":
        return _pins_module().main(rest)
    if pattern == "flat":
        code = fl.main(rest)
    elif not lock.is_unlocked():
        sys.stderr.write(
            "Shift-LoK is locked, so the G-code was left exactly as the slicer made it. %s "
            "Open the FlatLock + Shift-LoK installer to enter the code, or pick a "
            "'+ FlatLock' profile instead.\n" % lock.LOCKED_TEXT)
        sl._log("%s: LOCKED, nothing changed" % (rest[-1] if rest else "?"))
        return 1
    else:
        code = sl.main(rest)
    if pins and code == 0:
        files = [a for a in rest if not a.startswith("-")]
        code = _pins_module().main(files[-1:] + (["--quiet"] if "--quiet" in rest else []))
    return code

if __name__ == "__main__":
    sys.exit(main())
