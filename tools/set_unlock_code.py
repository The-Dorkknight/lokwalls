#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Set the five-digit code that unlocks Shift-LoK.

    python3 tools/set_unlock_code.py 12345            add 12345 (old codes keep working)
    python3 tools/set_unlock_code.py 12345 --replace  12345 becomes the only code

Only a fingerprint of the code goes into lokwalls/lock.py, never the code itself.
Computers that were unlocked with an old code stay unlocked unless --replace is
used (then they are locked again after the next install).
The Cura plug-in's copy of the lock is updated too.
"""
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lokwalls import lock  # noqa: E402

LOCK = os.path.join(ROOT, "lokwalls", "lock.py")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Set the Shift-LoK unlock code.")
    parser.add_argument("code", help="five digits")
    parser.add_argument("--replace", action="store_true", help="forget every older code")
    args = parser.parse_args(argv)
    code = lock.normalise(args.code)
    if code is None:
        parser.error("the code must be exactly %d digits" % lock.DIGITS)
    new = lock.fingerprint(code)
    keep = [] if args.replace else [h for h in lock.ACCEPTED if h != new]
    hashes = keep + [new]
    with open(LOCK, "r", encoding="utf-8") as fh:
        text = fh.read()
    block = "ACCEPTED = (\n" + "".join('    "%s",\n' % h for h in hashes) + ")"
    text, n = re.subn(r"ACCEPTED = \(\n(?:    \"[0-9a-f]{64}\",\n)*\)", block, text, count=1)
    if n != 1:
        sys.exit("could not find the ACCEPTED list in lokwalls/lock.py")
    with open(LOCK, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    subprocess.check_call([sys.executable, os.path.join(ROOT, "tools", "sync_engine.py")])
    print("Shift-LoK now unlocks with %s (%d code%s accepted in total)."
          % (code, len(hashes), "" if len(hashes) == 1 else "s"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
