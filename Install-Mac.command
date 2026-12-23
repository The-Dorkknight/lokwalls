#!/bin/sh
# FlatLock + Shift-LoK installer for macOS. Double-click this file in Finder.
# The first time, macOS may refuse because the file is not signed: right-click it and choose Open.
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
    echo "FlatLock + Shift-LoK needs Python 3."
    echo "Install it from https://www.python.org/downloads/macos/ and double-click this file again."
    echo "Press Return to close."
    read _
    exit 1
fi
python3 install.py "$@"
code=$?
if [ $code -ne 0 ]; then
    echo
    echo "The installer stopped with an error (see above). Press Return to close."
    read _
fi
exit $code
