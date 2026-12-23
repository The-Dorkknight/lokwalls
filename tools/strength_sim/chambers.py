# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Pin chamber shapes in a solid region (24 Oct 2026).

An idealised 2-D vertical section through solid printed plastic (a thick wall or solid infill):
rectangular beads, one layer high, one line wide, every bead joined to its neighbours by a weld
half as strong as solid plastic. Pin chambers are cut out and filled the way PinLoK fills a gap:
a pour every 2 layers, each pour ending half-way through a layer, so the pin itself has welds
between its pours. Chambers stand in columns; neighbouring columns are shifted by half a pin
length so their ends never line up, and each chamber is a separate pin (2 layers of plain
plastic between one and the next in a column).

Shapes (vertical profile; all chambers are 10 layers tall):
  none      no chambers: plain solid plastic
  straight  a straight slot 0.8 mm wide
  wide      a straight slot 1.6 mm wide
  nail      0.8 mm shaft with a 1.6 mm "nail head" at each end: the bottom head 2 layers tall
            with a 45-degree conical roof (printable without support), the top head 2 layers
            tall with a flat floor
  slantNN   a round 0.8 mm bore leaning NN degrees from vertical, all columns the same way
  xslantNN  the same, neighbouring columns leaning opposite ways (they cross like an X)
            (Matthew's question, 24 Oct 2026; a small lean so it can still be filled)
  lugN      a straight 0.8 mm bore shifted 0.3 mm sideways for one layer in every N, the pockets
            on alternating sides (Matthew's idea, 24 Oct 2026: grip, and a thin spot to bond to)
  ribN      the opposite of a lug: the surrounding plastic reaches 0.3 mm into the bore for one
            layer in N (alternating sides), a thin ledge; nothing is cut away (Matthew, 24 Oct 2026)
  jogN      the whole bore shifted 0.3 mm for that layer instead (a pocket one side, a step in
            on the other)
  ..._1     the same chamber filled in ONE pour when it is complete (no joints inside the pin)
  funnel    the same, but the top head's floor is a 45-degree funnel down into the shaft, so the
            plastic pushed in from above is led into the shaft instead of jamming on a flat step
            (Matthew's point, 24 Oct 2026)

The plastic is the same in every case (a filled chamber replaces the plastic that would have been
there), so this compares only where the welds are. Beads are rectangles: no voids, no cooling,
no rounding. A MODEL, not a measurement.
Run: python3 chambers.py results/chambers.jsonl 2
"""
from __future__ import print_function

import json
import math
import re
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

import model as M

H, W = 0.2, 0.45
PX = 0.01
PITCH = 2.4           # mm between chamber columns
L = 10                # layers per chamber
LUG = 0.3             # mm the bore shifts sideways for its lugs
GAP = 2               # layers of plain plastic between one chamber and the next in a column
LAYERS = 24
COLS = 4


def profile(shape, k):
    """Half-width (mm) of the chamber at layer k (0 = bottom layer of the chamber)."""
    if shape in ("straight", "slant"):
        return 0.4
    if shape == "wide":
        return 0.8
    if shape == "nail":
        if k < 2:
            return 0.8                      # bottom head
        if k < 4:
            return 0.8 - 0.2 * (k - 1)      # 45-degree roof: 0.2 mm in per 0.2 mm layer -> 0.6, 0.4
        if k >= L - 2:
            return 0.8                      # top head, flat floor
        return 0.4
    if shape == "funnel":
        if k < 2:
            return 0.8
        if k < 4:
            return 0.8 - 0.2 * (k - 1)
        if k >= L - 2:
            return 0.8
        if k == L - 3:
            return 0.6                      # funnel: 0.8 -> 0.6 -> 0.4 going down
        return 0.4
    return 0.0


def build(shape="none", every=2, keep=1.5):
    single = shape.endswith("_1")          # "_1": each chamber filled in ONE pour once it is complete
    shape = shape[:-2] if single else shape
    # "slantNN": a round 0.8 mm bore leaning NN degrees from vertical, every column the same way;
    # "xslantNN": the same, neighbouring columns leaning opposite ways (they cross like an X)
    tilt = 0.0
    # "lugN": a straight 0.8 mm bore that, for one layer in every N, is shifted 0.3 mm sideways,
    # leaving a small pocket (a "lug") on alternating sides that the pin fills and keys into
    # "jogN": instead the whole bore shifts 0.3 mm for that layer (a pocket on one side, a step
    # in on the other)
    lug_every = 0
    jog = False
    # "ribN": the opposite: for one layer in every N the surrounding plastic reaches 0.3 mm INTO the
    # bore from one side (alternating sides), a thin ledge the pin wraps round; nothing is cut
    # out of the plastic around the chamber
    rib = False
    ml = re.match(r"(lug|jog|rib)(\d+)$", shape)
    if ml:
        lug_every = int(ml.group(2))
        jog = ml.group(1) == "jog"
        rib = ml.group(1) == "rib"
        shape = "straight"
    m = re.match(r"(x?)slant(\d+)$", shape)
    if m:
        tilt = math.radians(float(m.group(2)))
        crossed = bool(m.group(1))
        shape = "slant"
    nx = int(round(COLS * PITCH / PX))
    nz = int(round(LAYERS * H / PX))
    sec = M.Section(COLS * PITCH, LAYERS * H, PX)
    sec.spacing, sec.h = W, H
    lh = int(round(H / PX))
    bw = int(round(W / PX))
    # solid matrix of rectangular beads
    for j in range(LAYERS):
        for i0 in range(0, nx, bw):
            bid = len(sec.beads)
            sec.ids[j * lh:(j + 1) * lh, i0:min(nx, i0 + bw)] = bid
            sec.beads.append(dict(layer=j + 1, depth=(i0 // bw) % 7, area=W * H))
    if shape != "none":
        xs = (np.arange(nx) + 0.5) * PX
        for c in range(COLS):
            xc = (c + 0.5) * PITCH
            start = 2 + ((L + GAP) // 2 if c % 2 else 0)
            z0 = start
            while z0 < LAYERS - 1:
                # the chamber's pixels, layer by layer
                cav = np.zeros_like(sec.ids, dtype=bool)
                for k in range(L):
                    j = z0 + k
                    if j >= LAYERS:
                        break
                    hw = profile(shape, k)
                    xk = xc
                    if shape == "slant":
                        sign = -1.0 if (crossed and c % 2) else 1.0
                        xk = xc + sign * (k - (L - 1) / 2.0) * H * math.tan(tilt)
                        hw = 0.4 / math.cos(tilt)          # a round 0.8 mm bore, cut by a layer
                    cols = np.abs(xs - xk) <= hw
                    if lug_every and 0 < k < L - 1 and k % lug_every == lug_every - 1:
                        side = 1.0 if (k // lug_every) % 2 else -1.0
                        if rib:
                            cols = cols & ~((xs - xk) * side > hw - LUG)
                        elif jog:
                            cols = np.abs(xs - (xk + side * LUG)) <= hw
                        else:
                            lug = (xs - xk) * side
                            cols = cols | ((lug > 0) & (lug <= hw + LUG))
                    cav[j * lh:(j + 1) * lh, cols] = True
                # pours: every `every` layers of printing, the chamber is topped up to `keep`
                # layers below the nozzle; the last pour fills it to its top
                top_layer = min(LAYERS, z0 + L)
                bounds = [] if not single else [top_layer]
                j = z0
                while not single:
                    j += every
                    level = j - keep
                    if level >= top_layer:
                        bounds.append(top_layer)
                        break
                    if level > z0:
                        bounds.append(level)
                lo = z0
                for b in bounds:
                    z_lo = int(round(lo * H / PX))
                    z_hi = int(round(b * H / PX))
                    part = cav.copy()
                    part[:z_lo] = False
                    part[z_hi:] = False
                    if part.any():
                        bid = len(sec.beads)
                        sec.ids[part] = bid
                        sec.beads.append(dict(layer=int(b), depth=100 + c, area=float(part.sum()) * PX * PX))
                    lo = b
                z0 += L + GAP
    sec.top[:] = nz
    return sec


CASES = ("none", "straight", "wide", "nail", "funnel", "straight_1", "nail_1", "funnel_1",
         "slant20", "slant10_1", "slant20_1", "xslant10_1", "xslant20_1", "xslant30_1",
         "lug3", "lug2", "lug3_1", "lug2_1", "jog3", "jog3_1", "rib3", "rib3_1")


def run(job):
    t = time.time()
    sec = build(job["shape"])
    lat = M.Lattice(sec, a=0.04, weld=0.5, seed=job["seed"], scatter=0.08 if job["kind"] == "brittle" else 0.0)
    v = lat.pull("z")["strength"] if job["kind"] == "brittle" else lat.limit_load("z")
    return dict(job, value=float(v), seconds=round(time.time() - t, 1))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "results/chambers.jsonl"
    procs = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    done = set()
    if os.path.isfile(out):
        for line in open(out):
            r = json.loads(line)
            done.add((r["shape"], r["kind"], r["seed"]))
    todo = [dict(shape=s, kind=k, seed=d) for s in CASES
            for (k, d) in (("tough", 1),)
            if (s, k, d) not in done]
    print(len(todo), "to do", flush=True)
    with Pool(procs) as pool, open(out, "a") as fh:
        for r in pool.imap_unordered(run, todo, chunksize=1):
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(r["shape"], r["kind"], r["seed"], round(r["value"], 3), r["seconds"], "s", flush=True)
    summary(out)


def summary(out="results/chambers.jsonl"):
    R = {}
    for line in open(out):
        r = json.loads(line)
        R.setdefault((r["shape"], r["kind"]), []).append(r["value"])
    print("%-9s %12s %12s" % ("shape", "tough Z", "brittle Z"))
    for s in CASES:
        cells = []
        for k in ("tough", "brittle"):
            if (s, k) in R and ("none", k) in R:
                cells.append("%+11.0f%%" % (100 * (np.mean(R[(s, k)]) / np.mean(R[("none", k)]) - 1)))
            else:
                cells.append("%12s" % "-")
        print("%-9s %s" % (s, " ".join(cells)))


def shear_main(out="results/chambers_shear.jsonl", procs=2):
    """Layers slid over each other instead of pulled apart (tough limit), for a few shapes."""
    shapes = ["none", "straight", "straight_1", "nail_1", "slant20_1", "xslant20_1", "lug3", "lug3_1", "jog3_1"]
    with Pool(procs) as pool, open(out, "a") as fh:
        for r in pool.imap_unordered(_shear_one, shapes, chunksize=1):
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(r["shape"], round(r["value"], 3), flush=True)


def _shear_one(shape):
    t = time.time()
    lat = M.Lattice(build(shape), a=0.04, weld=0.5, seed=1, scatter=0.0)
    return dict(shape=shape, kind="tough", mode="shear", seed=1, value=float(lat.limit_load("shear")),
                seconds=round(time.time() - t, 1))


# --------------------------------------------------------------------------
# Bars across a wide chamber (Matthew's idea, 24 Oct 2026)
# --------------------------------------------------------------------------
# A wider round chamber (3.6 mm) with bridged bars across it, 3 lines wide and 3 layers tall,
# off-centre so the nozzle can still reach down the middle (0.8 mm clear), alternating sides as
# they go up (criss-crossing). In this vertical slice a bar that runs across the slice shows as a
# block against one side; bars running the other way are off-centre in the other direction and
# do not cross the slice, so they leave a gap of the same height. The pin is poured round them,
# "custom infill with a hole for the nozzle". Compared with the same chamber without bars.

BIG_PITCH = 5.0
BIG_COLS = 3
BIG_HALF = 1.8        # chamber half-width, mm
BIG_L = 12            # layers per chamber
BAR_W = 3 * W         # bar width (3 lines)
BAR_H = 3             # bar height in layers


def build_big(bars=False, single=False, every=2, keep=1.5):
    nx = int(round(BIG_COLS * BIG_PITCH / PX))
    nz = int(round(LAYERS * H / PX))
    sec = M.Section(BIG_COLS * BIG_PITCH, LAYERS * H, PX)
    sec.spacing, sec.h = W, H
    lh = int(round(H / PX))
    bw = int(round(W / PX))
    for j in range(LAYERS):
        for i0 in range(0, nx, bw):
            bid = len(sec.beads)
            sec.ids[j * lh:(j + 1) * lh, i0:min(nx, i0 + bw)] = bid
            sec.beads.append(dict(layer=j + 1, depth=(i0 // bw) % 7, area=W * H))
    xs = (np.arange(nx) + 0.5) * PX
    for c in range(BIG_COLS):
        xc = (c + 0.5) * BIG_PITCH
        z0 = 2 + ((BIG_L + GAP) // 2 if c % 2 else 0)
        while z0 < LAYERS - 1:
            top_layer = min(LAYERS, z0 + BIG_L)
            cav = np.zeros_like(sec.ids, dtype=bool)
            inside = np.abs(xs - xc) <= BIG_HALF
            cav[z0 * lh:top_layer * lh, inside] = True
            bar = np.zeros_like(cav)
            if bars:
                # groups of BAR_H layers: a bar on the left, a bar the other way (not in this
                # slice), a bar on the right, the other way, ... starting one layer up
                g = 0
                for j0 in range(z0 + 1, top_layer - 1, BAR_H):
                    side = (-1, 0, 1, 0)[g % 4]
                    g += 1
                    if side == 0:
                        continue
                    edge = xc + side * BIG_HALF
                    cols = (np.abs(xs - edge) <= BAR_W) & inside & (np.abs(xs - xc) >= 0.4)
                    j1 = min(j0 + BAR_H, top_layer - 1)
                    bar[j0 * lh:j1 * lh, cols] = True
            # pour the chamber round the bars
            pour = cav & ~bar
            bounds = [top_layer] if single else []
            j = z0
            while not single:
                j += every
                level = j - keep
                if level >= top_layer:
                    bounds.append(top_layer)
                    break
                if level > z0:
                    bounds.append(level)
            lo = z0
            for b in bounds:
                part = pour.copy()
                part[:int(round(lo * H / PX))] = False
                part[int(round(b * H / PX)):] = False
                if part.any():
                    bid = len(sec.beads)
                    sec.ids[part] = bid
                    sec.beads.append(dict(layer=int(b), depth=100 + c, area=float(part.sum()) * PX * PX))
                lo = b
            # the bars are printed plastic: one bead per layer (bridged lines), welded to all else
            for j in range(LAYERS):
                rows = bar[j * lh:(j + 1) * lh]
                if rows.any():
                    bid = len(sec.beads)
                    sec.ids[j * lh:(j + 1) * lh][rows] = bid
                    sec.beads.append(dict(layer=j + 1, depth=60 + c, area=float(rows.sum()) * PX * PX))
            z0 += BIG_L + GAP
    sec.top[:] = nz
    return sec


BIG_CASES = ("big_none", "big_plain", "big_bars", "big_plain_1", "big_bars_1")


def _big_one(job):
    name, mode = job
    t = time.time()
    single = name.endswith("_1")
    base = name[:-2] if single else name
    if base == "big_none":
        sec = build_big(bars=False, single=False)
        # no chambers: refill every chamber pixel with the plain beads (rebuild without carving)
        sec = build_solid_like(sec)
    else:
        sec = build_big(bars=(base == "big_bars"), single=single)
    lat = M.Lattice(sec, a=0.04, weld=0.5, seed=1, scatter=0.0)
    v = lat.limit_load(mode)
    return dict(shape=name, kind="tough", mode=mode, seed=1, value=float(v), seconds=round(time.time() - t, 1))


def build_solid_like(sec):
    """The same section size with no chambers at all."""
    nx, nz = sec.nx, sec.nz
    out = M.Section(nx * PX, nz * PX, PX)
    out.spacing, out.h = W, H
    lh = int(round(H / PX))
    bw = int(round(W / PX))
    for j in range(LAYERS):
        for i0 in range(0, nx, bw):
            bid = len(out.beads)
            out.ids[j * lh:(j + 1) * lh, i0:min(nx, i0 + bw)] = bid
            out.beads.append(dict(layer=j + 1, depth=(i0 // bw) % 7, area=W * H))
    out.top[:] = nz
    return out


def big_main(out="results/chambers_bars.jsonl", procs=2):
    jobs = [(n, m) for n in BIG_CASES for m in ("z", "shear")]
    with Pool(procs) as pool, open(out, "a") as fh:
        for r in pool.imap_unordered(_big_one, jobs, chunksize=1):
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(r["shape"], r["mode"], round(r["value"], 3), r["seconds"], "s", flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--bars":
        big_main(*(sys.argv[2:3] or []))
    elif len(sys.argv) > 1 and sys.argv[1] == "--shear":
        shear_main(*(sys.argv[2:3] or []))
    elif len(sys.argv) > 1 and sys.argv[1] == "--summary":
        summary(sys.argv[2] if len(sys.argv) > 2 else "results/chambers.jsonl")
    else:
        main()
