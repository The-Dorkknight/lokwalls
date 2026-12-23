# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Pinned sparse infill in the SAME idealised model as chambers.py (24 Oct 2026).

chambers.py uses rectangular beads with no voids; sparse.py uses beads that are laid down one by
one, spread, and leave voids in sharp corners. Their numbers cannot be compared directly. This
builds pinned Grid infill from rectangular beads too, so it can be set against chambers.py's
plain solid plastic and its chambers: Grid lines one line wide at the pitch for the density, and
PinLoK pins poured into the gaps (A/B halves, topped up to `keep` layers below the nozzle, at most
`cap` mm3 per pin, the gap taken as square in 3-D). Nothing is filled "for free": if the pins
cannot keep up, what they did not fill stays empty. The section is printed 10 layers taller and the top cut off, so its top
is as the pins leave it in the middle of a part. The grips hold the top and bottom 5 layers,
so only the middle of the section (where the pins have settled into their rhythm) is tested.
Compared with plain solid plastic held the same way. Pulled apart and slid, tough limit.
A MODEL, not a measurement.
Run: python3 infillcmp.py results/infillcmp.jsonl 2
"""
from __future__ import print_function

import json
import math
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

import model as M
import chambers as C

H, W, PX, LAYERS = C.H, C.W, C.PX, C.LAYERS
WIDTH = 9.6          # mm, the same as chambers.py


MODES = {"potato": dict(every=2, keep=1.5, cap=3.0),
         "balanced": dict(every=4, keep=2.5, cap=8.0),
         "performance": dict(every=4, keep=1.5, cap=12.0)}


def build(density, mode="potato", pins=True):
    m = MODES[mode]
    every, keep, cap = m["every"], m["keep"], m["cap"]
    p = 2.0 * W / density                      # Grid: two line sets per layer
    gap = p - W
    nx = int(round(WIDTH / PX))
    lh = int(round(H / PX))
    total = LAYERS + EXTRA                     # print on past the top, then cut it off:
    sec = M.Section(WIDTH, total * H, PX)      # the top is then as the pins left it mid-part
    sec.spacing, sec.h = W, H
    xs = (np.arange(nx) + 0.5) * PX
    lines = [W / 2.0 + k * p for k in range(int(WIDTH / p) + 2)]
    on_line = np.zeros(nx, dtype=bool)
    for x in lines:
        on_line |= np.abs(xs - x) <= W / 2.0
    chans = []
    for a, b in zip(lines, lines[1:]):
        cols = (xs > a + W / 2.0) & (xs < b - W / 2.0)
        if cols.any():
            chans.append(cols)
    level = [0.0] * len(chans)                 # top of the plastic in each gap, in layers
    for j in range(total):
        for x in lines:
            cols = np.abs(xs - x) <= W / 2.0
            if cols.any():
                bid = len(sec.beads)
                sec.ids[j * lh:(j + 1) * lh, cols] = bid
                sec.beads.append(dict(layer=j + 1, depth=0, area=W * H))
        n = j + 1
        last = False
        if not pins or n < 3:
            continue
        if n % every and not last:
            continue
        phase = (n // every) % 2
        for k, cols in enumerate(chans):
            if k % 2 != phase and not last:
                continue
            target = n - keep
            rise = min(target - level[k], cap / (gap * gap) / H)    # layers
            if last:
                rise = target - level[k]
            if rise < 0.5 and not last:
                continue
            top = level[k] + rise
            z0, z1 = int(round(level[k] * lh)), int(round(top * lh))
            if z1 <= z0:
                continue
            bid = len(sec.beads)
            sec.ids[z0:z1, cols] = bid
            sec.beads.append(dict(layer=n, depth=100 + k, area=float((z1 - z0) * cols.sum()) * PX * PX))
            level[k] = top
    sec.ids = np.ascontiguousarray(sec.ids[:LAYERS * lh])
    sec.nz = LAYERS * lh
    sec.top[:] = LAYERS * lh
    return sec


def density_of(sec):
    """Share of the tested middle (between the grips) that is plastic."""
    lh = int(round(H / PX))
    g = int(round(GRIP / H)) * lh
    return float((sec.ids[g:-g] > 0).mean())


GRIP = 5 * H
EXTRA = 10            # layers printed above the section and cut off again


CASES = [("solid", None, None), ("grid30", 0.30, "potato"), ("grid35", 0.35, "potato"), ("grid45", 0.45, "potato"),
         ("grid60", 0.60, "potato"), ("grid35_balanced", 0.35, "balanced"),
         ("grid35_performance", 0.35, "performance")]


def run(job):
    name, mode = job
    d, pm = {c[0]: (c[1], c[2]) for c in CASES}[name]
    t = time.time()
    sec = C.build("none") if name == "solid" else build(d, pm)
    lat = M.Lattice(sec, a=0.04, weld=0.5, seed=1, scatter=0.0)
    v = lat.limit_load(mode, grip=GRIP)
    return dict(name=name, mode=mode, value=float(v), dense=density_of(sec), seconds=round(time.time() - t, 1))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "results/infillcmp.jsonl"
    procs = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    done = set()
    if os.path.isfile(out):
        for line in open(out):
            r = json.loads(line)
            done.add((r["name"], r["mode"]))
    jobs = [(c[0], m) for c in CASES for m in ("z", "shear") if (c[0], m) not in done]
    print(len(jobs), "to do", flush=True)
    with Pool(procs) as pool, open(out, "a") as fh:
        for r in pool.imap_unordered(run, jobs, chunksize=1):
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(r["name"], r["mode"], round(r["value"], 3), "dense %.0f%%" % (100 * r["dense"]), r["seconds"], "s", flush=True)


if __name__ == "__main__":
    main()
