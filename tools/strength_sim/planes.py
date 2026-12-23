# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Which infill pins best? A 3-D "weakest layer" count on REAL sliced G-code (24 Oct 2026).

The 2-D spring model cannot compare Gyroid, Cubic and the like: they hold together in 3-D, and a
flat vertical slice through them carries almost nothing. This simpler model works in 3-D:

1. Take a G-code file a slicer made, run PinLoK on it and record the exact shape of every pin
   (which 0.2 mm spots each pour fills, from which floor to which level).
2. Rebuild a block of the infill (well inside the walls) as 0.05 mm voxels, one layer at a time:
   every extrusion move is a strip as wide as the plastic it pushed (one layer high); every pin
   pour fills the empty spots it covers.
3. For every horizontal plane where a crack could run, add up what holds the two sides together:
     - at a layer line: wherever there is plastic both just below and just above it. Two
       different beads (or a bead and a pin) are a weld, half as strong as solid plastic; the
       same pin pour running through the line is solid plastic (strength 1);
     - half-way through a layer: a bead is solid there (strength 1); a pin is solid unless one
       of its pour joints is in that layer (then 0.5).
   The strength across the layers is the WEAKEST plane, as a share of the same count for 100 %
   solid infill sliced the same way.

What it leaves out: a crack can step between planes (the 2-D spring model shows that matters),
stress does not spread evenly, no voids from rounded beads, no heat. Treat it as a way to rank
infills against each other, not as a strength. A MODEL, not a measurement.

Run: python3 planes.py FILES... --out results/planes.jsonl
"""
from __future__ import print_function

import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from lokwalls import gview             # noqa: E402
from pinlok import engine as PL       # noqa: E402

H = 0.2
VX = 0.05


def layers(text, window, pins=True, settings=None):
    """Voxel ids per slab: (beads[k], pins[k], joints[k]) for slabs k in the window."""
    xa, xb, ya, yb, k0, k1 = window
    nx = int(round((xb - xa) / VX))
    ny = int(round((yb - ya) / VX))
    xs = xa + (np.arange(nx) + 0.5) * VX
    ys = ya + (np.arange(ny) + 0.5) * VX
    nk = k1 - k0
    bead = np.zeros((nk, ny, nx), dtype=np.int32)
    trace = []
    if pins:
        eng = PL.Engine((settings or PL.Settings()).validate())
        eng.trace = trace
        eng.plan(text.splitlines(True))
    g = gview.parse_text(text)
    bid = 0
    for i in range(len(g.e)):
        if g.e[i] <= 0:
            continue
        k = int(round(g.z1[i] / H)) - 1                      # slab index of this move
        if k < k0 or k >= k1:
            continue
        w = g.width(i)
        if w <= 0.05:
            continue
        x0, y0, x1, y1 = g.x0[i], g.y0[i], g.x1[i], g.y1[i]
        half = 0.5 * w
        ia = max(0, int((min(x0, x1) - half - xa) / VX))
        ib = min(nx, int((max(x0, x1) + half - xa) / VX) + 1)
        ja = max(0, int((min(y0, y1) - half - ya) / VX))
        jb = min(ny, int((max(y0, y1) + half - ya) / VX) + 1)
        if ia >= ib or ja >= jb:
            continue
        dx, dy = x1 - x0, y1 - y0
        l2 = dx * dx + dy * dy
        if l2 <= 0:
            continue
        X, Y = np.meshgrid(xs[ia:ib], ys[ja:jb])
        t = np.clip(((X - x0) * dx + (Y - y0) * dy) / l2, 0.0, 1.0)
        d = np.hypot(X - (x0 + t * dx), Y - (y0 + t * dy))
        bid += 1
        sub = bead[k - k0, ja:jb, ia:ib]
        sub[d <= half] = bid
    cover = np.zeros(bead.shape, dtype=np.float32)       # share of each slab filled by pins
    joint = np.zeros(bead.shape, dtype=bool)             # a pour joint inside this slab
    seam = np.zeros(bead.shape, dtype=bool)              # a pour joint exactly at the bottom of this slab
    for p in trace:
        px, nxm = p["px"], p["nx"]
        rep = int(round(px / VX))
        top = p["level"]
        for q, f in p["cells"]:
            iy, ix = q // nxm, q % nxm
            ia = int(round((p["x0"] + ix * px - 0.5 * px - xa) / VX))
            ja = int(round((p["y0"] + iy * px - 0.5 * px - ya) / VX))
            if ia + rep <= 0 or ja + rep <= 0 or ia >= nx or ja >= ny:
                continue
            sl = (slice(max(0, ja), min(ny, ja + rep)), slice(max(0, ia), min(nx, ia + rep)))
            for k in range(max(k0, int(np.floor(f))), min(k1, int(np.ceil(top)))):
                lo, hi = max(f, k), min(top, k + 1)
                if hi <= lo:
                    continue
                cover[(k - k0,) + sl] += hi - lo
                for edge in (f, top):
                    if abs(edge - round(edge)) < 0.05:
                        kk = int(round(edge))
                        if k0 <= kk < k1 and kk == k:
                            seam[(k - k0,) + sl] = True
                    elif k < edge < k + 1:
                        joint[(k - k0,) + sl] = True
    pin = (cover >= 0.5) & (bead == 0)
    return bead, pin, joint, seam, len(trace)


def _erode(mask, r):
    """Shrink each bead's footprint by r mm on every side (its rounded edge does not touch)."""
    if r <= 0:
        return mask
    from scipy import ndimage
    n = int(round(r / VX))
    return ndimage.binary_erosion(mask, structure=np.ones((2 * n + 1, 2 * n + 1), bool), border_value=1)


def weakest(bead, pin, joint, seam, neck=0.0):
    """neck: how much narrower (mm, each side) a bead's contact with the layer above or below is
    than the bead itself, because beads are rounded. Pins are poured flat and are not narrowed."""
    nk = bead.shape[0]
    solid = (bead > 0) | pin
    planes = []
    for k in range(nk - 1):
        if neck > 0:
            # contact is only where neither side is a rounded bead edge: erode each bead by the neck
            lo = np.zeros_like(solid[k])
            hi = np.zeros_like(solid[k])
            for ids, out in ((bead[k], lo), (bead[k + 1], hi)):
                for b in np.unique(ids[ids > 0]):
                    out |= _erode(ids == b, neck)
            lo |= pin[k]
            hi |= pin[k + 1]
            both = lo & hi
        else:
            both = solid[k] & solid[k + 1]
        through = pin[k] & pin[k + 1] & ~seam[k + 1]       # a pin running through the layer line
        planes.append(("line", k, float((0.5 * both + 0.5 * through).mean())))
    for k in range(nk):
        mid = np.where(bead[k] > 0, 1.0, np.where(pin[k], np.where(joint[k], 0.5, 1.0), 0.0))
        planes.append(("mid", k, float(mid.mean())))
    return min(planes, key=lambda p: p[2]), float(solid.mean())


def run(path, window, pins, neck=0.0):
    with open(path) as fh:
        text = fh.read()
    t = time.time()
    bead, pin, joint, seam, n = layers(text, window, pins=pins)
    (kind, k, value), fill = weakest(bead, pin, joint, seam, neck)
    return dict(file=os.path.basename(path), pins=pins, value=value, plane=kind, slab=k + window[4],
                fill=fill, n_pins=n, window=list(window), neck=neck, seconds=round(time.time() - t, 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default="results/planes.jsonl")
    ap.add_argument("--neck", type=float, default=0.0, help="mm each bead's contact is narrower than the bead")
    ap.add_argument("--window", type=float, nargs=6, default=[90.0, 110.0, 90.0, 110.0, 20, 45],
                    help="x0 x1 y0 y1 (mm) first-slab last-slab")
    args = ap.parse_args()
    w = args.window[:4] + [int(args.window[4]), int(args.window[5])]
    with open(args.out, "a") as fh:
        for f in args.files:
            for pins in (False, True):
                r = run(f, w, pins, args.neck)
                fh.write(json.dumps(r) + "\n")
                fh.flush()
                print("neck %.2f %-32s %-5s weakest %.3f (%s %d) fill %.2f pins %d  %.0f s"
                      % (args.neck, r["file"], "pins" if pins else "plain", r["value"], r["plane"], r["slab"], r["fill"],
                         r["n_pins"], r["seconds"]), flush=True)


if __name__ == "__main__":
    main()
