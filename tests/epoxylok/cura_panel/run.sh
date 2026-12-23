#!/usr/bin/env bash
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
# Installs LoK Walls with its own installer into a throwaway Cura profile and works the EpoxyLoK panel.
# Usage: run.sh <unpacked AppImage folder> <config version, e.g. 5.13> <model.stl> <out folder>
set -u; HERE="$(cd "$(dirname "$0")" && pwd)"; APP="$(readlink -f "$1")"; V="$2"; MODEL="$(readlink -f "$3")"; mkdir -p "$4"; OUT="$(readlink -f "$4")"
ROOT="$(cd "$HERE/../../.." && pwd)"
H="$(mktemp -d)"; C="$H/.local/share/cura/$V"; P="$C/plugins"; mkdir -p "$P"
echo '{"installed": {}, "to_install": {}, "to_remove": [], "dismissed": []}' > "$C/packages.json"
HOME="$H" python3 - "$ROOT" "$C" "$V" <<'PY' || exit 1
import sys; sys.path.insert(0, sys.argv[1])
from lokwalls import installer
t = installer.Target("cura", "Cura " + sys.argv[3], sys.argv[2])
ok = installer.install_cura(t, print)
sys.exit(0 if ok else 1)
PY
cp -r "$HERE/PanelCheck" "$P/"
cd "$APP"
HOME="$H" USE_SENTRY=0 LANG=C.UTF-8 LC_ALL=C.UTF-8 LIBGL_ALWAYS_SOFTWARE=1 PC_OUT="$OUT" PC_MODEL="$MODEL" PC_LOG="$C/cura.log" \
  env -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u all_proxy PYTHONDONTWRITEBYTECODE=1 timeout 540 xvfb-run -a -s "-screen 0 1600x1000x24" ./AppRun > "$OUT/out.txt" 2>&1
cp "$C/cura.log" "$OUT/"; grep -a "\[PC\]" "$OUT/cura.log" | sed 's/.*\[PC\] //'
grep -a "Booting Cura took\|Loaded plugin LoKWalls" "$OUT/cura.log" | sed 's/.*- //' | head -3
cp "$C/packages.json" "$OUT/packages.json"; ls -R "$P/LoKWalls" > "$OUT/installed.txt"
