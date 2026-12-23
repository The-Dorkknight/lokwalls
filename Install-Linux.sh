#!/bin/sh
# FlatLock + Shift-LoK installer for Linux. Double-click this file (choose "Run"), or:  sh Install-Linux.sh
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
cd "$(dirname "$0")" || exit 1

say() {
    # show a message in a window when there is no terminal to read it in
    if [ ! -t 1 ] && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then
        if command -v zenity >/dev/null 2>&1; then zenity --info --title="FlatLock + Shift-LoK" --width=420 --text="$1" 2>/dev/null; return; fi
        if command -v kdialog >/dev/null 2>&1; then kdialog --title "FlatLock + Shift-LoK" --msgbox "$1" 2>/dev/null; return; fi
        if command -v xmessage >/dev/null 2>&1; then xmessage -center "$1" 2>/dev/null; return; fi
    fi
    echo "$1"
}

if ! command -v python3 >/dev/null 2>&1; then
    say "FlatLock + Shift-LoK needs Python 3. On Linux Mint, Ubuntu or Debian open a terminal and type:  sudo apt install python3 python3-tk"
    exit 1
fi
if [ $# -eq 0 ] && ! python3 -c "import tkinter" >/dev/null 2>&1; then
    if [ -t 0 ]; then
        echo "No window toolkit found (python3-tk), using the terminal instead."
        exec python3 install.py --cli
    fi
    say "FlatLock + Shift-LoK needs the Python window toolkit. Open a terminal and type:  sudo apt install python3-tk   (Fedora: sudo dnf install python3-tkinter, Arch: sudo pacman -S tk). Then double-click this file again."
    exit 1
fi
exec python3 install.py "$@"
