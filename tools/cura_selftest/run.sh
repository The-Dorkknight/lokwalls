#!/usr/bin/env bash
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# Installs LoK Walls with its own installer into a throwaway Cura profile and runs LoKWallsSelfTest.
# Usage: run.sh <unpacked AppImage folder> <config version, e.g. 5.13> <model.stl> <out folder> [pin mode]
set -u; HERE="$(cd "$(dirname "$0")" && pwd)"; APP="$(readlink -f "$1")"; V="$2"; MODEL="$(readlink -f "$3")"; mkdir -p "$4"; OUT="$(readlink -f "$4")"
ROOT="$(cd "$HERE/../.." && pwd)"
H="$(mktemp -d)"; C="$H/.local/share/cura/$V"; P="$C/plugins"; mkdir -p "$P"
echo '{"installed": {}, "to_install": {}, "to_remove": [], "dismissed": []}' > "$C/packages.json"
HOME="$H" python3 - "$ROOT" "$C" "$V" <<'PY' || exit 1
import sys; sys.path.insert(0, sys.argv[1])
from lokwalls import installer
sys.exit(0 if installer.install_cura(installer.Target("cura", "Cura " + sys.argv[3], sys.argv[2]), print) else 1)
PY
cp -r "$HERE/LoKWallsSelfTest" "$P/"
cd "$APP"
HOME="$H" USE_SENTRY=0 LANG=C.UTF-8 LC_ALL=C.UTF-8 LIBGL_ALWAYS_SOFTWARE=1 LOKWALLS_SELFTEST_STL="$MODEL" LOKWALLS_SELFTEST_OUT="$OUT" \
  LOKWALLS_SELFTEST_PINS="${5:-}" env -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u all_proxy \
  timeout 540 xvfb-run -a -s "-screen 0 1600x1000x24" ./AppRun > "$OUT/out.txt" 2>&1
cp "$C/cura.log" "$OUT/"; cat "$OUT/result.txt" 2>/dev/null
grep -a "Booting Cura took\|Loaded plugin LoKWalls" "$OUT/cura.log" | sed 's/.*- //' | head -3
