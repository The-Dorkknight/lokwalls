#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""Slice the EpoxyLoK project files with the real PrusaSlicer and OrcaSlicer command lines and check the
G-code. Each case is also sliced WITHOUT the tubes, as a control that must fail the check.

  python3 tests/epoxylok/run_slicers.py --prusa <PrusaSlicer AppRun> --orca <OrcaSlicer AppRun> \\
      --orca-settings machine.json process.json --out <folder>

OrcaSlicer's command line wants complete ("flattened") printer and process presets; see
tests/epoxylok/README.md. Needs numpy. Linux: run under xvfb-run if there is no screen."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [ROOT, HERE]
from epoxylok import engine as E  # noqa: E402
from lokwalls import epoxy_window as W  # noqa: E402
import meshes  # noqa: E402

LINE, LAYER, WALLS = 0.45, 0.2, 2
CASES = {
    "bar": (lambda: meshes.box(0, 0, 0, 60, 20, 40), {}),
    "bar_pairs": (lambda: meshes.box(0, 0, 0, 60, 20, 40), {"join": "pairs"}),
    "bar_m3": (lambda: meshes.box(0, 0, 0, 60, 20, 40), {"fill": "m3"}),
    "block_open": (lambda: meshes.box(0, 0, 0, 40, 40, 30), {"bottom": "open", "count": 6}),
}


def prusa(app, src, out):
    cmd = [app, "--export-gcode", "--layer-height", str(LAYER), "--first-layer-height", str(LAYER),
           "--perimeters", str(WALLS), "--extrusion-width", str(LINE), "--first-layer-extrusion-width", str(LINE),
           "-o", out, src]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
    return out if os.path.isfile(out) else None


def orca(app, settings, src, folder):
    os.makedirs(folder, exist_ok=True)
    cmd = [app, "--slice", "0", "--load-settings", ";".join(settings), "--outputdir", folder, src]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
    out = os.path.join(folder, "plate_1.gcode")
    return out if os.path.isfile(out) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prusa")
    ap.add_argument("--orca")
    ap.add_argument("--orca-settings", nargs=2)
    ap.add_argument("--out", default=os.path.join(HERE, "out", "slicers"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    results, good = [], 0
    for name, (make, extra) in CASES.items():
        model = os.path.join(a.out, name + ".stl")
        E.write_stl(model, *make())
        values = dict(layer_height=LAYER, line_width=LINE, walls=WALLS, **extra)
        st, written = W.make_tubes(model, values)
        _stl, plan, p3mf, o3mf = W.outputs(model)
        runs = []
        if a.prusa:
            runs += [("prusaslicer", lambda o, s=p3mf: prusa(a.prusa, s, o + ".gcode"), "ok"),
                     ("prusaslicer control, no tubes", lambda o, s=model: prusa(a.prusa, s, o + ".gcode"), "fail")]
        if a.orca:
            runs += [("orcaslicer", lambda o, s=o3mf: orca(a.orca, a.orca_settings, s, o), "ok"),
                     ("orcaslicer control, no tubes", lambda o, s=model: orca(a.orca, a.orca_settings, s, o), "fail")]
        for label, slice_it, want in runs:
            t0 = time.time()
            tag = os.path.join(a.out, "%s_%s" % (name, label.split(",")[0].replace(" ", "_")))
            gcode = slice_it(tag)
            if gcode is None:
                got, text = "slicer failed", ""
            else:
                res = W.check_file(gcode, plan)
                got, text = ("ok" if res.ok else "fail"), res.human()
            ok = got == want
            good += ok
            results.append({"case": name, "slicer": label, "tubes": len(st.tubes), "links": len(st.links),
                            "expected": want, "got": got, "pass": ok, "seconds": round(time.time() - t0, 1),
                            "check": text})
            print("%-11s %-32s %s (%s, wanted %s)" % (name, label, "PASS" if ok else "FAIL", got, want), flush=True)
    with open(os.path.join(a.out, "results.json"), "w") as fh:
        json.dump(results, fh, indent=1)
    print("%d of %d passed" % (good, len(results)))
    return 0 if good == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
