#!/bin/sh
# LoK Walls EpoxyLoK tubes window for macOS. Double-click this file in Finder (first time: right-click, Open).
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
    echo "EpoxyLoK needs Python 3. Install it from https://www.python.org/downloads/macos/ and try again."
    echo "Press Return to close."
    read _
    exit 1
fi
python3 epoxy.py "$@"
code=$?
if [ $code -ne 0 ]; then
    echo
    echo "EpoxyLoK stopped with an error (see above). Press Return to close."
    read _
fi
exit $code
