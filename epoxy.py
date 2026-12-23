#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""EpoxyLoK tubes for PrusaSlicer and OrcaSlicer.
  python3 epoxy.py [part.stl]                               the window
  python3 epoxy.py part.stl -o tubes.stl --json plan.json   the command line (see --help)
Needs numpy."""
import sys

from lokwalls.epoxy_window import main

if __name__ == "__main__":
    sys.exit(main())
