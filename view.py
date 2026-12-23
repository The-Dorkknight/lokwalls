#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Open the LoK Walls G-code viewer:  python3 view.py [file.gcode] [--original before.gcode]"""
import sys

from lokwalls.viewer import main

if __name__ == "__main__":
    sys.exit(main())
