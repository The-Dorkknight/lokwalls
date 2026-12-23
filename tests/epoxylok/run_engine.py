#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""Slice test parts with tubes in the REAL CuraEngine and check the G-code with check_gcode.

Usage: python3 tests/run_engine.py [--cura UNPACKED_APPIMAGE_DIR] [--out DIR]
Includes controls that must fail: sliced without the tubes, and with smooth tubes where recesses
were planned.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from epoxylok import engine as E  # noqa: E402
import meshes  # noqa: E402

CUT = ["cutting_mesh=true", "wall_line_count=0", "top_layers=0", "bottom_layers=0", "infill_sparse_density=0",
       "infill_line_distance=0"]
PART = {"box": meshes.box(-15, -15, 0, 15, 15, 30), "bar": meshes.box(-8, -5, 0, 8, 5, 40)}


def slice_it(cura, part, tubes, out, over):
    r = os.path.abspath(cura)
    defs = r + "/share/cura/resources/definitions"
    env = dict(os.environ, CURA_ENGINE_SEARCH_PATH=defs + ":" + r + "/share/cura/resources/extruders")
    libs = ":".join((r, r + "/lib", r + "/lib/x86_64-linux-gnu", r + "/usr/lib/x86_64-linux-gnu",
                     "/lib/x86_64-linux-gnu"))
    cmd = [r + "/runtime/default/lib64/ld-linux-x86-64.so.2", "--library-path", libs, r + "/CuraEngine", "slice",
           "-j", defs + "/creality_ender3.def.json"]
    base = dict(roofing_layer_count=0, flooring_layer_count=0, layer_height=0.2, layer_height_0=0.2,
                wall_line_count=2, infill_sparse_density=15, infill_line_distance=5.333, top_layers=4,
                bottom_layers=4, adhesion_type="none", multiple_mesh_overlap=0.15)
    base.update(over)
    for k, v in base.items():
        cmd += ["-s", "%s=%s" % (k, v)]
    cmd += ["-l", part]
    if tubes:
        cmd += ["-l", tubes]
        for item in CUT:
            cmd += ["-s", item]
    cmd += ["-o", out]
    run = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=600)
    if run.returncode != 0:
        raise SystemExit("CuraEngine failed: " + (run.stderr + run.stdout)[-1500:])
    with open(out) as fh:
        return fh.read().split("\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cura", default="/home/claude/cura-real/squashfs-root")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "engine"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cases = [  # name, part, settings, engine overrides, what to slice, expected verdicts
        ("box_closed", "box", {}, {}, "tubes", "ok"),
        ("box_open", "box", {"bottom": "open"}, {}, "tubes", "ok"),
        ("bar_closed", "bar", {}, {}, "tubes", "ok"),
        ("bar_open", "bar", {"bottom": "open"}, {}, "tubes", "ok"),
        ("bar_3mm_3walls", "bar", {"tube_diameter": 3.0, "walls": 3, "min_gap": 7}, {"wall_line_count": 3}, "tubes", "ok"),
        ("bar_smooth", "bar", {"recess": False}, {}, "tubes", "ok"),
        ("bar_pairs_closed", "bar", {"join": "pairs"}, {}, "tubes", "ok"),
        ("bar_pairs_open", "bar", {"join": "pairs", "bottom": "open"}, {}, "tubes", "ok"),
        ("box_pairs_closed", "box", {"join": "pairs"}, {}, "tubes", "ok"),
        ("box_pairs_open", "box", {"join": "pairs", "bottom": "open"}, {}, "tubes", "ok"),
        ("box_pairs_5mm_links", "box", {"join": "pairs", "tube_diameter": 2.5, "link_scale": 2.0}, {}, "tubes", "ok"),
        ("bar_m3_screwed", "bar", {"fill": "m3", "rod_ends": "screw"}, {}, "tubes", "ok"),
        ("bar_m3_plugs", "bar", {"fill": "m3", "plug_mouth": 6}, {}, "tubes", "ok"),
        ("box_m3_plugs", "box", {"fill": "m3"}, {}, "tubes", "ok"),
        ("control_no_tapers", "bar", {"fill": "m3", "plug_mouth": 6}, {}, "no_taper", "taper missing"),
        ("control_no_top_groove", "bar", {"join": "pairs"}, {}, "no_groove", "blocked"),
        ("control_legs_without_links", "bar", {"join": "pairs"}, {}, "legs", "blocked"),
        ("control_no_tubes", "bar", {}, {}, "none", "blocked"),
        ("control_smooth_cut_for_recessed_plan", "bar", {}, {}, "smooth", "recess missing"),
    ]
    results, failed = {}, []
    for name, part, kw, over, what, expect in cases:
        v, f = PART[part]
        stl = os.path.join(a.out, name + "_part.stl")
        E.write_stl(stl, v, f)
        kw = dict({"mesh_overlap": 0.15}, **kw)          # what the Cura adapter reads from the model
        st = E.plan([(v, f)], E.Settings(**kw), z_bed=0.0)
        mesh = None
        if what != "none":
            cut = st if what != "smooth" else E.plan([(v, f)], E.Settings(**dict(kw, recess=False)), z_bed=0.0)
            if what == "legs":                 # same legs, but cut as separate tubes: no links
                cut = E.plan([(v, f)], E.Settings(**kw), z_bed=0.0)
                cut.links = []
            if what == "no_groove":            # the groove starts above the part, so it is not cut
                cut = E.plan([(v, f)], E.Settings(**kw), z_bed=0.0)
                for k in cut.links:
                    k.top, k.mz1 = k.surface + 0.5, k.surface + 1.5
            if what == "no_taper":
                cut = E.plan([(v, f)], E.Settings(**kw), z_bed=0.0)
                for t in cut.tubes:
                    t.plug = 0.0
            if what == "smooth":               # same places, no recesses
                for t, u in zip(cut.tubes, st.tubes):
                    t.x, t.y = u.x, u.y
            mesh = os.path.join(a.out, name + "_tubes.stl")
            E.write_stl(mesh, *E.tubes_mesh(cut))
        lines = slice_it(a.cura, stl, mesh, os.path.join(a.out, name + ".gcode"), over)
        offset = E.find_offset(lines, st.bbox)
        res = E.check_gcode(lines, st.tubes, st.settings, offset=offset, links=st.links)
        got = sorted(set(t.verdict for t in res.tubes))
        links = sorted(set(k.verdict for k in res.links))
        if what in ("legs", "no_groove"):   # the tubes themselves are fine; the links must be reported
            want = "bottom link blocked" if what == "legs" else "top groove blocked"
            named = res.links and all(want in [f[0] for f in k.faults] for k in res.links)
            got = ["blocked"] if (got == ["ok"] and named) else got + links
        elif links and links != ["ok"]:
            got = got + links
        good = bool(res.tubes) and got == [expect]
        if not good:
            failed.append(name)
        results[name] = {"tubes": len(st.tubes), "offset": [round(o, 3) for o in offset], "expected": expect,
                         "got": got, "pass": good, "lines": len(lines), "check_seconds": round(res.seconds, 2),
                         "wall_radius_away": [t.radius_plain for t in res.tubes],
                         "wall_radius_at_recess": [t.radius_recess for t in res.tubes],
                         "layers": [t.layers for t in res.tubes], "links": [[x[0] for x in k.faults] or k.verdict for k in res.links],
                         "epoxy_ml": round(st.ml, 3)}
        print("%-40s %s %s" % (name, "PASS" if good else "FAIL", json.dumps(results[name])), flush=True)
        if not good:
            print(res.human())
    with open(os.path.join(a.out, "engine_report.json"), "w") as fh:
        json.dump(results, fh, indent=1)
    print("%d of %d passed" % (len(cases) - len(failed), len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
