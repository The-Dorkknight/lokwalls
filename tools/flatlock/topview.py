#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Draw two neighbouring layers from above, coloured by what FlatLock did to each wall.

Shows at a glance which walls were made fat or thin, which were left alone
(sloped walls, walls next to nothing), and that the colours swap from one
layer to the next. Computed from the two G-code files; needs matplotlib.

Usage: python3 tools/topview.py original.gcode processed.gcode out.png --layer 40
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify import Machine, firmware_rule, read, trace  # noqa: E402
from crosssection import FAT, INK, MUTED, OUTER, SAME, SECOND, SURFACE, THIN  # noqa: E402


def collect(original, processed, layers):
    a = read(original)
    b = [t for t in read(processed) if not (t.startswith("; FlatLock") or t.startswith("; flatlock_"))]
    rule = firmware_rule(a)
    ma, mb = Machine(rule), Machine(rule)
    out = dict((layer, []) for layer in layers)
    for la, lb in zip(a, b):
        ra = ma.step(la)
        rb = mb.step(lb)
        if ra is None or rb is None or ra[4] <= 1e-9 or ma.layer not in out:
            continue
        if ma.kind not in ("inner", "outer"):
            continue
        pts = trace(la, ra)
        if len(pts) < 2:
            continue
        ratio = rb[4] / ra[4]
        colour = OUTER if ma.kind == "outer" else (FAT if ratio > 1.01 else THIN if ratio < 0.99 else SAME)
        out[ma.layer].append((pts, colour, ma.kind))
    return out


def draw(original, processed, png, layer, title=None, dpi=170, linewidth=1.6):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    layers = (layer, layer + 1)
    data = collect(original, processed, layers)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 5.2), facecolor=SURFACE, sharex=True, sharey=True)
    for ax, n in zip(axes, layers):
        ax.set_facecolor(SURFACE)
        for pts, colour, kind in data[n]:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=colour, linewidth=linewidth,
                    solid_capstyle="round", zorder=2 if kind == "inner" else 1)
        ax.set_aspect("equal")
        ax.set_title("Layer %d, seen from above" % n, loc="left", color=INK, fontsize=12, pad=8)
        ax.set_xlabel("millimetres", color=SECOND, fontsize=9)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#e1e0d9")
        ax.tick_params(colors=MUTED, labelsize=8)
    handles = [Line2D([0], [0], color=OUTER, lw=3, label="outer wall (never changed)"),
               Line2D([0], [0], color=SAME, lw=3, label="inner wall left alone"),
               Line2D([0], [0], color=FAT, lw=3, label="fat"),
               Line2D([0], [0], color=THIN, lw=3, label="thin")]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=9, labelcolor=SECOND,
               bbox_to_anchor=(0.5, 0.01))
    if title:
        fig.suptitle(title, x=0.06, ha="left", color=INK, fontsize=13)
    fig.tight_layout(rect=(0, 0.11, 1, 0.92 if title else 0.97))
    fig.savefig(png, dpi=dpi, facecolor=SURFACE)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original")
    ap.add_argument("processed")
    ap.add_argument("png")
    ap.add_argument("--layer", type=int, default=20)
    ap.add_argument("--title")
    args = ap.parse_args()
    draw(args.original, args.processed, args.png, args.layer, args.title)
    print("wrote", args.png)


if __name__ == "__main__":
    main()
