#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Draw a cross-section through the walls of a print, before and after FlatLock.

The picture is computed from the two G-code files themselves: every wall line
that crosses the cut becomes one bead, as wide as the plastic pushed into it.
It is a drawing of what the G-code asks for, not a photo of a real print.

Usage:
  python3 tools/crosssection.py original.gcode processed.gcode out.png \
      --cut X0,Y0,X1,Y1 [--layers 10-22] [--filament 1.75] [--title "..."]
Needs matplotlib.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify import Machine, firmware_rule, read  # noqa: E402

INK = "#0b0b0b"
SECOND = "#52514e"
MUTED = "#898781"
SURFACE = "#fcfcfb"
FAT = "#e34948"
THIN = "#2a78d6"
SAME = "#c9c8c2"
OUTER = "#898781"


def beads(original, processed, cut, layers, filament):
    a = read(original)
    b = [t for t in read(processed) if not (t.startswith("; FlatLock") or t.startswith("; flatlock_"))]
    rule = firmware_rule(a)
    ma, mb = Machine(rule), Machine(rule)
    area = math.pi * filament * filament / 4.0
    x0, y0, x1, y1 = cut
    cdx, cdy = x1 - x0, y1 - y0
    clen = math.hypot(cdx, cdy)
    out = {"before": [], "after": []}
    zs = {}
    for la, lb in zip(a, b):
        ra = ma.step(la)
        rb = mb.step(lb)
        if ra is None or rb is None:
            continue
        if ma.kind not in ("inner", "outer") or ra[4] <= 1e-9:
            continue
        if not (layers[0] <= ma.layer <= layers[1]):
            continue
        px, py, qx, qy = ra[:4]
        sdx, sdy = qx - px, qy - py
        den = cdx * sdy - cdy * sdx
        length = math.hypot(sdx, sdy)
        if abs(den) < 1e-9 or length < 1e-6:
            continue
        # crossing must be reasonably square-on for the bead width to be meaningful
        if abs(den) / (clen * length) < 0.5:
            continue
        t = ((px - x0) * sdy - (py - y0) * sdx) / den       # along the cut
        u = ((px - x0) * cdy - (py - y0) * cdx) / den       # along the segment
        if not (0.0 <= t <= 1.0 and 0.0 <= u < 1.0):
            continue
        zs.setdefault(ma.layer, ma.z)
        for name, rec in (("before", ra), ("after", rb)):
            ratio = rec[4] / ra[4]
            out[name].append((t * clen, ma.layer, ma.z, (rec[4] / length) * area, ma.kind, ratio))
    return out, zs


def draw(original, processed, png, cut, layers, filament=1.75, title=None, dpi=170):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Patch

    data, zs = beads(original, processed, cut, layers, filament)
    order = sorted(zs)
    if len(order) < 2:
        raise SystemExit("cut does not cross any walls in those layers")
    heights = {}
    for i, layer in enumerate(order):
        heights[layer] = (zs[layer] - zs[order[i - 1]]) if i else (zs[order[1]] - zs[order[0]])
    xs = [bd[0] for bd in data["before"]]
    lo, hi = min(xs) - 0.45, max(xs) + 0.45
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 5.6), sharey=True, facecolor=SURFACE)
    for ax, name, label in ((axes[0], "before", "Before: as the slicer made it"),
                            (axes[1], "after", "After FlatLock")):
        ax.set_facecolor(SURFACE)
        for pos, layer, z, a_mm2, kind, ratio in data[name]:
            h = heights[layer]
            w = a_mm2 / h + h * (1.0 - math.pi / 4.0)
            if kind == "outer":
                colour = OUTER
            elif ratio > 1.01:
                colour = FAT
            elif ratio < 0.99:
                colour = THIN
            else:
                colour = SAME
            ax.add_patch(FancyBboxPatch((pos - w / 2 + h / 2, z - h), w - h, h,
                                        boxstyle="round,pad=0,rounding_size=%f" % (h / 2),
                                        mutation_aspect=1.0, linewidth=0.8, edgecolor=SURFACE,
                                        facecolor=colour))
        ax.set_xlim(lo, hi)
        ax.set_ylim(zs[order[0]] - heights[order[0]] - 0.05, zs[order[-1]] + 0.05)
        ax.set_aspect("equal")
        ax.set_title(label, loc="left", color=INK, fontsize=12, pad=10)
        ax.set_xlabel("distance through the wall (mm)  -  outside of the part on the left", color=SECOND, fontsize=9)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#e1e0d9")
        ax.tick_params(colors=MUTED, labelsize=8)
    axes[0].set_ylabel("height (mm)", color=SECOND, fontsize=9)
    handles = [Patch(facecolor=OUTER, label="outer wall (never changed)"),
               Patch(facecolor=SAME, label="inner wall, unchanged"),
               Patch(facecolor=FAT, label="inner wall, fat (more plastic)"),
               Patch(facecolor=THIN, label="inner wall, thin (less plastic)")]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=9,
               labelcolor=SECOND, bbox_to_anchor=(0.5, 0.01))
    if title:
        fig.suptitle(title, x=0.06, ha="left", color=INK, fontsize=13)
    fig.tight_layout(rect=(0, 0.08, 1, 0.92 if title else 0.97))
    fig.savefig(png, dpi=dpi, facecolor=SURFACE)
    plt.close(fig)
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original")
    ap.add_argument("processed")
    ap.add_argument("png")
    ap.add_argument("--cut", required=True, help="X0,Y0,X1,Y1 in mm, from outside the part inwards")
    ap.add_argument("--layers", default="10-22")
    ap.add_argument("--filament", type=float, default=1.75)
    ap.add_argument("--title")
    args = ap.parse_args()
    cut = [float(v) for v in args.cut.split(",")]
    lo, hi = [int(v) for v in args.layers.split("-")]
    draw(args.original, args.processed, args.png, cut, (lo, hi), args.filament, args.title)
    print("wrote", args.png)


if __name__ == "__main__":
    main()
