# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""Closed test shapes."""
import math

import numpy as np


def prism(poly, z0, z1):
    """Convex counter-clockwise polygon extruded; z1 may be a function of (x, y)."""
    n = len(poly)
    top = [z1(x, y) if callable(z1) else z1 for x, y in poly]
    v = [(x, y, z0) for x, y in poly] + [(x, y, t) for (x, y), t in zip(poly, top)]
    f = []
    for i in range(n):
        j = (i + 1) % n
        f += [(i, j, n + j), (i, n + j, n + i)]
    for i in range(1, n - 1):
        f += [(0, i + 1, i), (n, n + i, n + i + 1)]
    return np.array(v, float), np.array(f)


def box(x0, y0, z0, x1, y1, z1):
    return prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def merge(*parts):
    v, f, base = [], [], 0
    for pv, pf in parts:
        v.append(pv)
        f.append(pf + base)
        base += len(pv)
    return np.concatenate(v), np.concatenate(f)


def inverted(part):
    return part[0], part[1][:, ::-1]


def tube_ring(r_out, r_in, z0, z1, n=96):
    """A cylinder with a bore right through."""
    a = 2 * math.pi * np.arange(n) / n
    v = []
    for r, z in ((r_out, z0), (r_out, z1), (r_in, z0), (r_in, z1)):
        v += [(r * math.cos(t), r * math.sin(t), z) for t in a]
    f = []
    for i in range(n):
        j = (i + 1) % n
        ob, ot, ib, it = 0, n, 2 * n, 3 * n
        f += [(ob + i, ob + j, ot + j), (ob + i, ot + j, ot + i)]
        f += [(ib + i, it + j, ib + j), (ib + i, it + i, it + j)]
        f += [(ob + i, ib + j, ob + j), (ob + i, ib + i, ib + j)]
        f += [(ot + i, ot + j, it + j), (ot + i, it + j, it + i)]
    return np.array(v, float), np.array(f)
