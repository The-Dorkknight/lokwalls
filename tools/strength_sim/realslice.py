# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Which infill pins best? A vertical slice through REAL sliced G-code (24 Oct 2026).

The other studies draw idealised Grid infill. This one takes a G-code file a slicer really made,
runs PinLoK on it (recording the exact shape of every pin: which 0.2 mm spots it fills, from
which floor to which level), and cuts a vertical slice straight through the result:

  * every extrusion move that the slice plane y = Y passes through becomes a bead: the pixels
    whose distance from the move's centre line is under half its width (the width comes from
    the plastic it pushed, as a rectangle one layer high), in that move's layer;
  * every pin becomes one bead filling its spots from their floors up to its level.

Then the same spring network as everywhere else (welds half as strong as solid plastic) is pulled
apart across the layers, tough limit. Infill only: the window is well inside the walls.
A MODEL, not a measurement: beads are rectangles, no voids from rounding, no heat, one slice.

Run: python3 realslice.py FILE.gcode [more files] --out results/realslice.jsonl
"""
from __future__ import print_function

import argparse
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import model as M                      # noqa: E402
from lokwalls import gview             # noqa: E402
from pinlok import engine as PL       # noqa: E402

PX = 0.01
H = 0.2


def section(text, Y, xa, xb, za, zb, pins=True, settings=None):
    """Build a model Section from G-code `text` cut at y = Y, x in [xa, xb], z in [za, zb] mm."""
    trace = []
    if pins:
        s = (settings or PL.Settings()).validate()
        eng = PL.Engine(s)
        eng.trace = trace
        inserts = eng.plan(text.splitlines(True))
        if not inserts:
            trace = []
    g = gview.parse_text(text)
    nx = int(round((xb - xa) / PX))
    nz = int(round((zb - za) / PX))
    sec = M.Section(xb - xa, zb - za, PX)
    sec.spacing, sec.h = 0.45, H
    xs = xa + (np.arange(nx) + 0.5) * PX
    lh = int(round(H / PX))
    for i in range(len(g.e)):
        if g.e[i] <= 0:
            continue
        z = g.z1[i]
        if z <= za + 1e-6 or z - H >= zb - 1e-6:
            continue
        x0, y0, x1, y1 = g.x0[i], g.y0[i], g.x1[i], g.y1[i]
        w = g.width(i)
        if w <= 0.05:
            continue
        half = 0.5 * w
        if min(y0, y1) - half > Y or max(y0, y1) + half < Y:
            continue
        if max(x0, x1) + half < xa or min(x0, x1) - half > xb:
            continue
        dx, dy = x1 - x0, y1 - y0
        l2 = dx * dx + dy * dy
        if l2 <= 0:
            continue
        t = np.clip(((xs - x0) * dx + (Y - y0) * dy) / l2, 0.0, 1.0)
        d = np.hypot(xs - (x0 + t * dx), Y - (y0 + t * dy))
        cols = d <= half
        if not cols.any():
            continue
        j1 = int(round((z - za) / PX))
        j0 = j1 - lh
        j0, j1 = max(0, j0), min(nz, j1)
        if j1 <= j0:
            continue
        bid = len(sec.beads)
        block = sec.ids[j0:j1]
        block[:, cols] = bid
        sec.beads.append(dict(layer=int(round(z / H)), depth=i % 7, area=0.0))
    for p in trace:
        px, x0m, y0m, nxm = p["px"], p["x0"], p["y0"], p["nx"]
        top = p["level"] * H
        mask = np.zeros_like(sec.ids, dtype=bool)
        for q, f in p["cells"]:
            iy, ix = q // nxm, q % nxm
            y = y0m + iy * px
            if abs(y - Y) > 0.5 * px:
                continue
            x = x0m + ix * px
            c0 = int(math.floor((x - 0.5 * px - xa) / PX))
            c1 = int(math.ceil((x + 0.5 * px - xa) / PX))
            z0 = int(round((f * H - za) / PX))
            z1 = int(round((top - za) / PX))
            c0, c1 = max(0, c0), min(nx, c1)
            z0, z1 = max(0, z0), min(nz, z1)
            if c1 > c0 and z1 > z0:
                mask[z0:z1, c0:c1] = True
        if mask.any():
            bid = len(sec.beads)
            sec.ids[mask & (sec.ids == 0)] = bid            # a pin only fills what is empty
            sec.beads.append(dict(layer=int(p["layer"]) + 1, depth=100, area=0.0))
    sec.top[:] = nz
    return sec, len(trace)


def mass(sec):
    return float((sec.ids > 0).sum()) * PX * PX


def run_one(path, Y, xa, xb, za, zb, pins, a=0.04, mode="z"):
    with open(path) as fh:
        text = fh.read()
    t = time.time()
    sec, n = section(text, Y, xa, xb, za, zb, pins=pins)
    lat = M.Lattice(sec, a=a, weld=0.5, seed=1, scatter=0.0)
    v = lat.limit_load(mode)
    return dict(file=os.path.basename(path), Y=Y, pins=pins, mode=mode, value=float(v), mass=mass(sec),
                window=[xa, xb, za, zb], n_pins=n, seconds=round(time.time() - t, 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default="results/realslice.jsonl")
    ap.add_argument("--y", type=float, nargs="+", default=[100.37])
    ap.add_argument("--window", type=float, nargs=4, default=[90.0, 110.0, 4.0, 9.0])
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--nopins", action="store_true", help="also run every file without pins")
    args = ap.parse_args()
    from multiprocessing import Pool
    done = set()
    if os.path.isfile(args.out):
        for line in open(args.out):
            r = json.loads(line)
            done.add((r["file"], r["Y"], r["pins"]))
    jobs = []
    for f in args.files:
        for Y in args.y:
            for pins in ((True, False) if args.nopins else (True,)):
                if (os.path.basename(f), Y, pins) not in done:
                    jobs.append((f, Y) + tuple(args.window) + (pins,))
    print(len(jobs), "to do", flush=True)
    with Pool(args.procs) as pool, open(args.out, "a") as fh:
        for r in pool.starmap(run_one, jobs, chunksize=1) if False else pool.imap_unordered(_star, jobs, chunksize=1):
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(r["file"], r["Y"], "pins" if r["pins"] else "plain", round(r["value"], 3),
                  "mass", round(r["mass"], 3), r["seconds"], "s", flush=True)


def _star(job):
    return run_one(*job)


if __name__ == "__main__":
    main()
