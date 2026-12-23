#!/bin/sh
# LoK Walls G-code viewer for Linux. Double-click (choose "Run"), or drop a .gcode file on it, or:  sh View-Gcode-Linux.sh file.gcode
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
cd "$(dirname "$0")" || exit 1
say() {
    if [ ! -t 1 ] && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then
        if command -v zenity >/dev/null 2>&1; then zenity --info --title="LoK Walls viewer" --width=420 --text="$1" 2>/dev/null; return; fi
        if command -v kdialog >/dev/null 2>&1; then kdialog --title "LoK Walls viewer" --msgbox "$1" 2>/dev/null; return; fi
        if command -v xmessage >/dev/null 2>&1; then xmessage -center "$1" 2>/dev/null; return; fi
    fi
    echo "$1"
}
if ! command -v python3 >/dev/null 2>&1; then
    say "The viewer needs Python 3. On Linux Mint, Ubuntu or Debian open a terminal and type:  sudo apt install python3 python3-tk"
    exit 1
fi
if ! python3 -c "import tkinter" >/dev/null 2>&1; then
    say "The viewer needs the Python window toolkit. Open a terminal and type:  sudo apt install python3-tk   (Fedora: sudo dnf install python3-tkinter, Arch: sudo pacman -S tk). Then try again."
    exit 1
fi
exec python3 view.py "$@"
