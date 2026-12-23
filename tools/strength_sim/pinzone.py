# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Where do the pins need to be? (24 Oct 2026)

2-D vertical section right across a part: two walls on the left, Grid 35 % infill, two walls on
the right. Pins (PinLoK potato mode: every 2 layers, tops 1.5 layers down, A/B halves) go into
  all      every infill gap
  rim1     only the gap next to each wall
  rim2     only the two gaps next to each wall
  none     no pins
  seg      every gap, but only every other pin is made (short separate pins, half the plastic)
and the section is pulled straight across the layers ("z") or bent across them ("bend": one
side stretched, the other squeezed, reported as the outer-fibre stress M / (w^2 / 6)).
A MODEL, not a measurement.
Run: python3 pinzone.py results/pinzone.jsonl 2
"""
from __future__ import print_function

import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

import model as M

H, W = 0.2, 0.45
A = 0.045                      # spring length (mm): coarser than sparse.py (0.03) so the wide section solves in minutes
S = W - H * (1.0 - 3.141592653589793 / 4.0)


def build(zone="all", cells=6, density=0.35, layers=16, every=2, keep=1.5, cap=3.0, corner=0.22,
          px=0.01, walls=2, skip=0):
    p = 2.0 * S / density
    pad = 0.3
    width = 2 * pad + 2 * walls * S + p * cells + S
    sec = M.Section(width, layers * H + 0.4, px)
    sec.spacing, sec.h = S, H
    r = corner * H
    left = [pad + S * (k + 0.5) for k in range(walls)]
    x0 = pad + walls * S                                   # inside face of the left walls
    lines = [x0 + S / 2.0 + p * k for k in range(cells + 1)]
    right = [lines[-1] + S / 2.0 + S * (k + 0.5) for k in range(walls)]
    chans = [(lines[k] + S / 2.0, lines[k + 1] - S / 2.0) for k in range(cells)]
    if zone == "all" or zone == "seg":
        pinned = set(range(cells))
    elif zone.startswith("rim"):
        n = int(zone[3:])
        pinned = set(list(range(n)) + list(range(cells - n, cells)))
    else:
        pinned = set()
    made = {}
    n = 0
    for j in range(1, layers + 1):
        for x in left + lines + right:
            depth = 50 if x in left or x in right else n % 7
            sec.deposit(x, j * H, S * H, r, layer=j, depth=depth, shifted=False, flow=1.0)
            n += 1
        last = (j == layers)
        if j % every == 0 or last:
            group = (j // every) % 2
            for k, (ca, cb) in enumerate(chans):
                if k not in pinned:
                    continue
                if k % 2 != group and not last:
                    continue
                if zone == "seg" and not last:
                    made[k] = made.get(k, 0) + 1
                    if made[k] % 2 == 0:
                        continue                       # leave this one out: short separate pins
                cx = 0.5 * (ca + cb)
                w = cb - ca
                floor = sec.top[int(round(cx / px))] * px
                if last:
                    zt = j * H                         # the top is closed as if the part went on
                else:
                    zt = min(j * H - keep * H, floor + cap / (w * w))
                if zt <= floor + px:
                    continue
                sec.deposit(cx, zt, (zt - floor) * w, r, layer=j, depth=100 + k, shifted=False, flow=1.0)
                n += 1
    return sec


CASES = ("none", "all", "rim1", "rim2", "seg")


def mass(sec):
    return float((sec.ids > 0).sum()) * sec.px ** 2


def run(job):
    t = time.time()
    sec = build(job["zone"])
    lat = M.Lattice(sec, a=A, weld=0.5, seed=job["seed"], scatter=0.08 if job["kind"] == "brittle" else 0.0)
    if job["kind"] == "brittle":
        v = lat.pull(job["mode"])["strength"]
    else:
        v = lat.limit_load(job["mode"])
    return dict(job, value=float(v), mass=mass(sec), seconds=round(time.time() - t, 1))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "results/pinzone.jsonl"
    procs = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    done = set()
    if os.path.isfile(out):
        for line in open(out):
            r = json.loads(line)
            done.add((r["zone"], r["mode"], r["kind"], r["seed"]))
    todo = [dict(zone=z, mode=m, kind=k, seed=s) for z in CASES for m in ("z", "bend")
            for (k, s) in (("tough", 1), ("brittle", 1), ("brittle", 2))
            if (z, m, k, s) not in done]
    print(len(todo), "to do", flush=True)
    with Pool(procs) as pool, open(out, "a") as fh:
        for r in pool.imap_unordered(run, todo, chunksize=1):
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(r["zone"], r["mode"], r["kind"], r["seed"], round(r["value"], 3), r["seconds"], "s", flush=True)
    summary(out)


def summary(out="results/pinzone.jsonl"):
    R = {}
    for line in open(out):
        r = json.loads(line)
        R.setdefault((r["zone"], r["mode"], r["kind"]), []).append(r)
    print("%-6s %8s %12s %12s %12s %12s" % ("zone", "mass", "z tough", "z brittle", "bend tough", "bend brittle"))
    base = {k: np.mean([r["value"] for r in v]) for k, v in R.items() if k[0] == "none"}
    m0 = R[("none", "z", "tough")][0]["mass"] if ("none", "z", "tough") in R else 1.0
    for z in CASES:
        cells = []
        for m in ("z", "bend"):
            for k in ("tough", "brittle"):
                v = R.get((z, m, k))
                if not v or ("none", m, k) not in base:
                    cells.append("%12s" % "-")
                    continue
                cells.append("%+11.0f%%" % (100 * (np.mean([r["value"] for r in v]) / base[("none", m, k)] - 1)))
        ms = R.get((z, "z", "tough"))
        print("%-6s %+7.0f%% %s" % (z, 100 * (ms[0]["mass"] / m0 - 1) if ms else 0, " ".join(cells)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--summary":
        summary(sys.argv[2] if len(sys.argv) > 2 else "results/pinzone.jsonl")
    else:
        main()
