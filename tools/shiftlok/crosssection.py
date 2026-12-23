#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Draw a cross-section through the walls of a print, before and after Shift-LoK.

The picture is computed from the two G-code files themselves: every wall line
that crosses the cut becomes one bead, as tall and as high up as the G-code
says. It is a drawing of what the G-code asks for, not a photo of a real print.

Usage:
  python3 tools/crosssection.py original.gcode processed.gcode out.png \
      --cut X0,Y0,X1,Y1 [--layers 1-12] [--filament 1.75] [--title "..."]
Needs matplotlib.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify import Machine, extruding, firmware_rule, read  # noqa: E402

INK = "#0b0b0b"
SECOND = "#52514e"
MUTED = "#898781"
SURFACE = "#fcfcfb"
OUTER = "#898781"
FLAT = "#c9c8c2"
RAISED = "#2a78d6"
FIRST = "#e34948"
HALF = "#eda100"


def crossing(move, cut):
    """Distance along the cut (mm) where a straight move crosses it, or None."""
    x0, y0, x1, y1 = cut
    cdx, cdy = x1 - x0, y1 - y0
    clen = math.hypot(cdx, cdy)
    pts = move.pts
    for k in range(1, len(pts)):
        px, py = pts[k - 1]
        qx, qy = pts[k]
        sdx, sdy = qx - px, qy - py
        den = cdx * sdy - cdy * sdx
        length = math.hypot(sdx, sdy)
        if abs(den) < 1e-9 or length < 1e-6:
            continue
        if abs(den) / (clen * length) < 0.5:      # must cross reasonably square-on
            continue
        t = ((px - x0) * sdy - (py - y0) * sdx) / den
        u = ((px - x0) * cdy - (py - y0) * cdx) / den
        if 0.0 <= t <= 1.0 and 0.0 <= u < 1.0:
            return t * clen
    return None


def beads(path, cut, layers, filament, rule=None):
    lines = read(path)
    machine = Machine(rule if rule is not None else firmware_rule(lines)).feed(lines)
    area = math.pi * filament * filament / 4.0
    layer_z = {}
    found = []
    for m in machine.moves:
        if not extruding(m):
            continue
        layer_z.setdefault(m.layer, m.z1)
        if m.kind not in ("inner", "outer") or not (layers[0] <= m.layer <= layers[1]):
            continue
        pos = crossing(m, cut)
        if pos is not None:
            found.append((m.layer, pos, m.z1, (m.de / m.length) * area, m.kind))
    return found, layer_z


def draw(original, processed, png, cut, layers, filament=1.75, title=None, dpi=170):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Patch

    rule = firmware_rule(read(original))
    before, layer_z = beads(original, cut, layers, filament, rule)
    after, _ = beads(processed, cut, layers, filament, rule)
    if len(before) < 2:
        raise SystemExit("cut does not cross any walls in those layers")
    order = sorted(layer_z)
    height = {}
    for i, layer in enumerate(order):
        if i and 0.02 < layer_z[layer] - layer_z[order[i - 1]] < 1.5:
            height[layer] = layer_z[layer] - layer_z[order[i - 1]]
        else:
            height[layer] = layer_z[layer] if 0.02 < layer_z[layer] < 1.5 else 0.2
    xs = [b[1] for b in before]
    lo, hi = min(xs) - 0.45, max(xs) + 0.45
    zs = [b[2] for b in before]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 6.0), sharey=True, facecolor=SURFACE)
    counts = {"raised": 0, "first": 0, "half": 0}
    for ax, data, label in ((axes[0], before, "Before: as the slicer made it"),
                            (axes[1], after, "After Shift-LoK")):
        ax.set_facecolor(SURFACE)
        for layer, pos, z, a_mm2, kind in data:
            h = height[layer]
            # the same bead in the original file tells us its normal size
            ref = min((b for b in before if b[0] == layer), key=lambda b: abs(b[1] - pos))
            factor = a_mm2 / ref[3]
            tall = h * factor
            w = ref[3] / h + h * (1.0 - math.pi / 4.0)
            up = z - layer_z[layer]
            if kind == "outer":
                colour = OUTER
            elif up > 1e-6 and factor > 1.25:
                colour = FIRST
                counts["first"] += 1
            elif up > 1e-6:
                colour = RAISED
                counts["raised"] += 1
            elif factor < 0.75:
                colour = HALF
                counts["half"] += 1
            else:
                colour = FLAT
            r = min(tall, h) / 2.0
            ax.add_patch(FancyBboxPatch((pos - w / 2 + r, z - tall + r), w - 2 * r, tall - 2 * r,
                                        boxstyle="round,pad=%f,rounding_size=%f" % (r, r),
                                        mutation_aspect=1.0, linewidth=0.8, edgecolor=SURFACE,
                                        facecolor=colour))
        ax.set_xlim(lo, hi)
        ax.set_ylim(min(zs) - max(height.values()) - 0.05, max(zs) + 0.2)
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
               Patch(facecolor=FLAT, label="inner wall, normal height"),
               Patch(facecolor=RAISED, label="inner wall, half a layer higher"),
               Patch(facecolor=FIRST, label="first raised bead (1.5 layers thick)"),
               Patch(facecolor=HALF, label="last bead (half a layer thick)")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9,
               labelcolor=SECOND, bbox_to_anchor=(0.5, 0.0))
    if title:
        fig.suptitle(title, x=0.06, ha="left", color=INK, fontsize=13)
    fig.tight_layout(rect=(0, 0.13, 1, 0.92 if title else 0.97))
    fig.savefig(png, dpi=dpi, facecolor=SURFACE)
    plt.close(fig)
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original")
    ap.add_argument("processed")
    ap.add_argument("png")
    ap.add_argument("--cut", required=True, help="X0,Y0,X1,Y1 in mm, from outside the part inwards")
    ap.add_argument("--layers", default="1-12")
    ap.add_argument("--filament", type=float, default=1.75)
    ap.add_argument("--title")
    args = ap.parse_args()
    cut = [float(v) for v in args.cut.split(",")]
    lo, hi = [int(v) for v in args.layers.split("-")]
    counts = draw(args.original, args.processed, args.png, cut, (lo, hi), args.filament, args.title)
    print("wrote %s (%s)" % (args.png, ", ".join("%d %s" % (v, k) for k, v in counts.items())))


if __name__ == "__main__":
    main()
