# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN.
"""The G-code reader and geometry behind the LoK Walls viewer (no window code here).

Standard library only, Python 3.8+. It reads finished G-code from Cura, PrusaSlicer
and OrcaSlicer, keeps every printing move as a short straight segment, and can

  * cut the model with ANY plane (not just a horizontal one) and give back either
    the part on one side of it (clipped exactly at the plane) or the cross-section
    where the plane slices through the plastic,
  * work out per-bead facts: feature, layer, estimated line width, flow rate and how
    far above its layer's normal height it was printed,
  * check one file on its own, and check a processed file against the original.

It has its own reader. It shares no code with the engines or with tools/*/verify.py,
so what it shows is not just the engine marking its own homework. It shows what the
G-code asks the printer to do. It is not a photograph of a print.
"""
from __future__ import annotations

import math
import os
import re
from array import array
from collections import Counter

FEATURES = ["outer wall", "inner wall", "other wall", "skin", "infill",
            "support", "skirt/brim", "gap fill", "other"]
FEAT_ID = {name: i for i, name in enumerate(FEATURES)}

DEFAULT_FILAMENT_DIAMETER = 1.75


def canon_feature(name):
    """Slicer wording (all three slicers) -> one of FEATURES."""
    n = (name or "").strip().lower()
    if n in ("wall-outer", "outer wall", "external perimeter"):
        return "outer wall"
    if n in ("wall-inner", "inner wall", "perimeter"):
        return "inner wall"
    if "overhang" in n and ("perim" in n or "wall" in n):
        return "other wall"
    if "gap" in n:
        return "gap fill"
    if "support" in n:
        return "support"
    if "skirt" in n or "brim" in n:
        return "skirt/brim"
    if any(w in n for w in ("solid", "top", "bottom", "bridge", "skin", "ironing")):
        return "skin"
    if "infill" in n or n == "fill":
        return "infill"
    return "other"


class Gcode:
    """A parsed file. Printing moves only, as parallel arrays (compact on old computers)."""

    def __init__(self, path=""):
        self.path = path
        self.x0 = array("f"); self.y0 = array("f"); self.z0 = array("f")
        self.x1 = array("f"); self.y1 = array("f"); self.z1 = array("f")
        self.e = array("f")          # filament pushed, mm
        self.f = array("f")          # feed rate, mm/min
        self.feat = array("B")
        self.layer = array("H")
        self.layer_z = []            # normal height of each layer
        self.layer_h = 0.2
        self.n_lines = 0
        self.n_retract = 0
        self.travel_mm = 0.0
        self.filament_d = DEFAULT_FILAMENT_DIAMETER
        self.tools = set()           # {"FlatLock", "Shift-LoK", "PinLoK"} if the file says so
        self.pins = []               # PinLoK pins (lines marked "PinLoK pin"): (x, y, z, filament mm, layer)
        self.notes = []
        self.bbox = (0, 0, 0, 1, 1, 1)
        self.z_off = None            # lazily: height above the layer's normal height, in layer heights

    def __len__(self):
        return len(self.e)

    @property
    def n_layers(self):
        return len(self.layer_z)

    def area(self):
        return math.pi * (self.filament_d / 2.0) ** 2

    def seg_len(self, i):
        return math.sqrt((self.x1[i] - self.x0[i]) ** 2 + (self.y1[i] - self.y0[i]) ** 2
                         + (self.z1[i] - self.z0[i]) ** 2)

    def offset_in_layers(self, i):
        """How far above its layer's normal height this bead was printed (1.0 = a whole layer)."""
        if self.z_off is None:
            self._compute_offsets()
        return self.z_off[i]

    def _compute_offsets(self):
        h = self.layer_h or 0.2
        out = array("f", bytes(4 * len(self.e)))
        for i in range(len(self.e)):
            zm = (self.z0[i] + self.z1[i]) * 0.5
            out[i] = (zm - self.layer_z[self.layer[i]]) / h
        self.z_off = out

    def width(self, i):
        """Estimated line width in mm from plastic, length and layer height (a guess:
        assumes the bead is one layer high and the filament diameter is right)."""
        ln = self.seg_len(i)
        if ln < 1e-6:
            return 0.0
        return self.e[i] * self.area() / (ln * self.layer_h)

    def flow(self, i):
        """Volumetric flow of this move, mm^3/s."""
        ln = self.seg_len(i)
        f = self.f[i]
        if ln < 1e-6 or f <= 0:
            return 0.0
        return (self.e[i] / (ln / (f / 60.0))) * self.area()


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------

_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)")


def _num(tok):
    try:
        return float(tok)
    except ValueError:
        m = _NUM.match(tok)
        return float(m.group(0)) if m else None


def _scan(g, head, tail):
    """Facts that sit at the very start or very end of a file."""
    kind = None
    if head.startswith(";LAYER:") or "\n;LAYER:" in head:
        kind = ";LAYER:"
    elif "\n;LAYER_CHANGE" in head:
        kind = ";LAYER_CHANGE"
    elif "\n; CHANGE_LAYER" in head:
        kind = "; CHANGE_LAYER"
    for chunk in (tail, head):
        m = re.search(r"^;\s*filament_diameter\s*=\s*([0-9.]+)", chunk, re.M)
        if m:
            try:
                g.filament_d = float(m.group(1))
            except ValueError:
                pass
            break
    for mm in re.finditer(r"^; (FlatLock|Shift-LoK|PinLoK) \S+ applied", tail + "\n" + head, re.M):
        g.tools.add(mm.group(1))
    return kind


def parse_text(text, path="", progress=None):
    g = Gcode(path)
    kind = _scan(g, text[:400000], text[-300000:])
    lines = text.splitlines()
    return _parse(g, lines, kind, len(text), progress)


def _parse(g, lines, kind, size, progress=None):
    done = 0
    tick = 0
    x = y = z = e = 0.0
    owed = 0.0
    f = 1500.0
    abs_xyz = True
    abs_e = True
    e_explicit = False
    feat = FEAT_ID["other"]
    layer = -1
    seen_layer_marker = kind is None
    FI = FEAT_ID
    top_z = -1.0

    for raw in lines:
        g.n_lines += 1
        if progress:
            done += len(raw) + 1
            tick += 1
            if tick % 40000 == 0:
                progress(min(0.99, done / max(1, size)))
        raw = raw.rstrip("\r\n")
        if not raw:
            continue
        c = raw[0]
        if c == ";":
            if kind and raw.startswith(kind):
                layer += 1
                seen_layer_marker = True
                if kind == ";LAYER:" and not raw[7:].strip().lstrip("-").isdigit():
                    layer -= 1          # ;LAYER_COUNT: and friends are not layer starts
                    seen_layer_marker = layer >= 0
            elif raw.startswith(";TYPE:"):
                feat = FI[canon_feature(raw[6:])]
            elif raw.startswith("; FEATURE:"):
                feat = FI[canon_feature(raw[10:])]
            continue
        semi = raw.find(";")
        body = raw[:semi] if semi >= 0 else raw
        toks = body.split()
        if not toks:
            continue
        cmd = toks[0].upper()
        if cmd in ("G0", "G1", "G00", "G01", "G2", "G3", "G02", "G03"):
            nx, ny, nz, ne = x, y, z, None
            ci = cj = None
            for t in toks[1:]:
                ch = t[0].upper()
                if ch == "X":
                    v = _num(t[1:]); nx = (v if abs_xyz else x + v) if v is not None else nx
                elif ch == "Y":
                    v = _num(t[1:]); ny = (v if abs_xyz else y + v) if v is not None else ny
                elif ch == "Z":
                    v = _num(t[1:]); nz = (v if abs_xyz else z + v) if v is not None else nz
                elif ch == "E":
                    v = _num(t[1:])
                    if v is not None:
                        ne = v
                elif ch == "F":
                    v = _num(t[1:])
                    if v is not None:
                        f = v
                elif ch == "I":
                    ci = _num(t[1:])
                elif ch == "J":
                    cj = _num(t[1:])
            de = 0.0
            if ne is not None:
                if abs_e:
                    de = ne - e
                    e = ne
                else:
                    de = ne
                    e += ne
            dxy = math.hypot(nx - x, ny - y)
            de_pin = 0.0
            if de < -1e-9:
                g.n_retract += 1
                owed -= de                 # filament pulled back that a later push only restores
            elif de > 1e-9 and dxy <= 1e-6 and abs(nz - z) <= 1e-6:
                back = min(owed, de)
                owed -= back
                de_pin = de - back
            if de > 1e-9 and dxy > 1e-6:
                owed = 0.0                 # printing again: any pull-back has been made up
            if kind is None and de > 1e-9 and dxy > 1e-6 and nz > top_z + 1e-3:
                layer += 1                 # no layer markers: a new layer when the nozzle goes higher
                top_z = nz
            if de > 1e-9 and (dxy > 1e-6 or abs(nz - z) > 1e-6) and layer >= 0 and seen_layer_marker:
                arc = cmd[-1] in "23" and ci is not None and cj is not None
                if arc:
                    pts = _arc(x, y, nx, ny, ci, cj, cmd[-1] == "2", z, nz)
                else:
                    pts = [(x, y, z), (nx, ny, nz)]
                tot = 0.0
                for k in range(len(pts) - 1):
                    a, b = pts[k], pts[k + 1]
                    tot += math.sqrt((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2)
                if tot <= 0:
                    tot = 1.0
                for k in range(len(pts) - 1):
                    a, b = pts[k], pts[k + 1]
                    part = math.sqrt((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2)
                    g.x0.append(a[0]); g.y0.append(a[1]); g.z0.append(a[2])
                    g.x1.append(b[0]); g.y1.append(b[1]); g.z1.append(b[2])
                    g.e.append(de * part / tot)
                    g.f.append(f)
                    g.feat.append(feat)
                    g.layer.append(min(layer, 65535))
            elif de > 1e-9 and layer >= 0 and seen_layer_marker and abs(nz - z) <= 1e-6:
                if de_pin > 1e-6 and "PinLoK pin" in raw:
                    # pins belong to the layer just printed: when they come after the next layer's
                    # marker (OrcaSlicer closes object labels there), that is the layer before
                    own = layer if (g.layer and g.layer[-1] == layer) or layer == 0 else layer - 1
                    g.pins.append((x, y, z, de_pin, min(own, 65535)))       # plastic pushed without moving
            elif de <= 1e-9 and dxy > 0:
                g.travel_mm += dxy
            x, y, z = nx, ny, nz
        elif cmd == "G90":
            abs_xyz = True
            if not e_explicit:
                abs_e = True
        elif cmd == "G91":
            abs_xyz = False
            if not e_explicit:
                abs_e = False
        elif cmd == "M82":
            abs_e = True; e_explicit = True
        elif cmd == "M83":
            abs_e = False; e_explicit = True
        elif cmd == "G92":
            for t in toks[1:]:
                ch = t[0].upper()
                v = _num(t[1:])
                if v is None:
                    continue
                if ch == "E":
                    e = v
                elif ch == "X":
                    x = v
                elif ch == "Y":
                    y = v
                elif ch == "Z":
                    z = v
    if progress:
        progress(1.0)
    _finish(g)
    return g


def _arc(x, y, nx, ny, i, j, clockwise, z, nz):
    cx, cy = x + i, y + j
    r = math.hypot(x - cx, y - cy)
    a0 = math.atan2(y - cy, x - cx)
    a1 = math.atan2(ny - cy, nx - cx)
    if clockwise:
        if a1 >= a0 - 1e-12:
            a1 -= 2 * math.pi
    else:
        if a1 <= a0 + 1e-12:
            a1 += 2 * math.pi
    sweep = a1 - a0
    steps = max(2, min(48, int(abs(sweep) * r / 0.8) + 1))
    pts = []
    for k in range(steps + 1):
        t = k / steps
        a = a0 + sweep * t
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a), z + (nz - z) * t))
    pts[0] = (x, y, z)
    pts[-1] = (nx, ny, nz)
    return pts


def _finish(g):
    n = len(g.e)
    if n == 0:
        g.notes.append("No printing moves were found in this file.")
        g.layer_z = [0.0]
        return
    n_layers = max(g.layer) + 1
    by_layer = [Counter() for _ in range(n_layers)]
    for i in range(n):
        by_layer[g.layer[i]][round((g.z0[i] + g.z1[i]) * 0.5, 3)] += 1
    zs = []
    last = 0.0
    for c in by_layer:
        if c:
            last = c.most_common(1)[0][0]
        zs.append(last)
    g.layer_z = zs
    steps = sorted(b - a for a, b in zip(zs[1:-1], zs[2:]) if b - a > 1e-4)
    if steps:
        g.layer_h = steps[len(steps) // 2]
    elif len(zs) > 1 and zs[1] > zs[0]:
        g.layer_h = zs[1] - zs[0]
    else:
        g.layer_h = 0.2
    if g.layer_h < 0.02 or g.layer_h > 1.5:
        g.notes.append("Layer height looks odd (%.3f mm); widths are rough." % g.layer_h)
        g.layer_h = min(max(g.layer_h, 0.05), 1.0)
    xs = list(g.x0) + list(g.x1) if n < 2000000 else list(g.x0)
    ys = list(g.y0) + list(g.y1) if n < 2000000 else list(g.y0)
    g.bbox = (min(xs), min(ys), min(min(g.z0), min(g.z1)),
              max(xs), max(ys), max(max(g.z0), max(g.z1)))


def load(path, progress=None):
    size = os.path.getsize(path)
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        head = fh.read(400000)
        if head[:4] == "GCDE":
            raise ValueError("This is binary G-code (.bgcode). Switch binary G-code off in the slicer.")
        fh.seek(max(0, size - 300000))
        tail = fh.read()
        fh.seek(0)
        g = Gcode(path)
        kind = _scan(g, head, tail)
        g = _parse(g, fh, kind, size, progress)
    if len(g.e) == 0:
        g.notes.append("Nothing to show: no printing moves with layer markers were found.")
    return g


# --------------------------------------------------------------------------
# Planes
# --------------------------------------------------------------------------

def plane_normal(direction_deg, tilt_deg):
    """Unit normal of a cutting plane. tilt 0 = a vertical plane, 90 = a horizontal one
    (what Cura shows); anything between is a diagonal cut. direction turns it around
    the vertical axis."""
    t = math.radians(tilt_deg)
    d = math.radians(direction_deg)
    return (math.cos(t) * math.cos(d), math.cos(t) * math.sin(d), math.sin(t))


def plane_range(g, n):
    """(lowest, highest) value of n.p over the model's bounding box."""
    b = g.bbox
    vals = [n[0] * px + n[1] * py + n[2] * pz
            for px in (b[0], b[3]) for py in (b[1], b[4]) for pz in (b[2], b[5])]
    return min(vals), max(vals)


def plane_basis(n):
    """Two unit vectors u, v lying in the plane (v points 'up' as far as possible)."""
    if abs(n[2]) > 0.9999:
        return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
    ux, uy = -n[1], n[0]
    ln = math.hypot(ux, uy)
    u = (ux / ln, uy / ln, 0.0)
    v = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
    if v[2] < 0:
        v = (-v[0], -v[1], -v[2])
    return u, v


def clip_segments(g, idx, n, d, keep_below=True):
    """Yield (i, p0, p1) for the printing moves in `idx`, cut exactly at the plane n.p = d,
    keeping the side n.p <= d (or the other side if keep_below is False)."""
    nx, ny, nz = n
    s = 1.0 if keep_below else -1.0
    x0, y0, z0, x1, y1, z1 = g.x0, g.y0, g.z0, g.x1, g.y1, g.z1
    for i in idx:
        a = (x0[i], y0[i], z0[i])
        b = (x1[i], y1[i], z1[i])
        da = s * (nx * a[0] + ny * a[1] + nz * a[2] - d)
        db = s * (nx * b[0] + ny * b[1] + nz * b[2] - d)
        if da <= 0 and db <= 0:
            yield i, a, b
        elif da > 0 and db > 0:
            continue
        else:
            t = da / (da - db)
            c = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
            if da <= 0:
                yield i, a, c
            else:
                yield i, c, b


def section_points(g, idx, n, d):
    """Where the plane n.p = d slices through printed plastic: a list of
    (u, v, i, cos_angle). u, v are coordinates in the plane (v is up for upright
    planes); cos_angle is how square-on the bead meets the plane (1 = at right angles)."""
    u, v = plane_basis(n)
    nx, ny, nz = n
    out = []
    x0, y0, z0, x1, y1, z1 = g.x0, g.y0, g.z0, g.x1, g.y1, g.z1
    for i in idx:
        da = nx * x0[i] + ny * y0[i] + nz * z0[i] - d
        db = nx * x1[i] + ny * y1[i] + nz * z1[i] - d
        if (da > 0 and db > 0) or (da < 0 and db < 0) or da == db:
            continue
        t = da / (da - db)
        px = x0[i] + (x1[i] - x0[i]) * t
        py = y0[i] + (y1[i] - y0[i]) * t
        pz = z0[i] + (z1[i] - z0[i]) * t
        dx, dy, dz = x1[i] - x0[i], y1[i] - y0[i], z1[i] - z0[i]
        ln = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        cosang = abs(dx * nx + dy * ny + dz * nz) / ln
        out.append((px * u[0] + py * u[1] + pz * u[2], px * v[0] + py * v[1] + pz * v[2], i, cosang))
    return out


def layer_indices(g, lo, hi, features=None):
    """Indices of printing moves in layers lo..hi (inclusive) of the chosen features."""
    keep = None if features is None else set(FEAT_ID[f] for f in features)
    lay, ft = g.layer, g.feat
    return [i for i in range(len(g.e))
            if lo <= lay[i] <= hi and (keep is None or ft[i] in keep)]


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def feature_stats(g):
    """{feature: dict(length_mm, filament_mm, n, width_min/median/max)}"""
    acc = {}
    for i in range(len(g.e)):
        a = acc.setdefault(g.feat[i], [0.0, 0.0, 0, []])
        ln = g.seg_len(i)
        a[0] += ln
        a[1] += g.e[i]
        a[2] += 1
        if ln > 0.3:
            a[3].append(g.width(i))
    out = {}
    for fid, (ln, fil, n, ws) in acc.items():
        ws.sort()
        out[FEATURES[fid]] = {
            "length_mm": ln, "filament_mm": fil, "n": n,
            "width_min": ws[int(len(ws) * 0.02)] if ws else 0.0,
            "width_median": ws[len(ws) // 2] if ws else 0.0,
            "width_max": ws[min(len(ws) - 1, int(len(ws) * 0.98))] if ws else 0.0,
        }
    return out


def peak_flow(g):
    """(highest, 99th percentile) volumetric flow in mm^3/s over moves longer than 0.5 mm."""
    vals = sorted(g.flow(i) for i in range(len(g.e)) if g.seg_len(i) > 0.5)
    if not vals:
        return 0.0, 0.0
    return vals[-1], vals[min(len(vals) - 1, int(len(vals) * 0.99))]


def height_levels(g):
    """(layers with more than one height, lowest offset, highest offset), offsets in layer heights."""
    levels = [set() for _ in range(g.n_layers)]
    lo = hi = 0.0
    for i in range(len(g.e)):
        off = g.offset_in_layers(i)
        levels[g.layer[i]].add(round(off * 20) / 20.0)
        lo = min(lo, off)
        hi = max(hi, off)
    return sum(1 for s in levels if len(s) > 1), lo, hi


def self_checks(g):
    """What can be said about one file on its own. [(level, text)], level PASS/WARN/FAIL/INFO."""
    res = []
    if len(g.e) == 0:
        return [("FAIL", "No printing moves found.")]
    tools = ", ".join(sorted(g.tools)) if g.tools else "none (looks like plain slicer G-code)"
    res.append(("INFO", "Processed by: %s" % tools))
    res.append(("INFO", "%d layers of about %.2f mm, %d printing moves, %.1f m of filament."
                % (g.n_layers, g.layer_h, len(g.e), sum(g.e) / 1000.0)))
    multi, lo, hi = height_levels(g)
    if lo < -0.06:
        res.append(("FAIL", "Some beads are printed %.2f layers BELOW their layer's normal height (nozzle lowered)." % -lo))
    else:
        res.append(("PASS", "No bead is printed below its layer's normal height."))
    if hi > 0.56:
        res.append(("FAIL" if "Shift-LoK" in g.tools else "WARN",
                    "Some beads are %.2f layers above their layer's normal height (Shift-LoK raises by 0.5)." % hi))
    elif hi > 0.2:
        res.append(("PASS", "%d layer(s) have beads at more than one height; the highest is %.2f layer above normal (Shift-LoK raises by 0.5)." % (multi, hi)))
    else:
        res.append(("INFO", "Every bead sits at its layer's normal height (no half-layer raising in this file)."))
    top, p99 = peak_flow(g)
    res.append(("INFO", "Peak flow %.1f mm³/s (99th percentile %.1f). Compare with your hot end's limit." % (top, p99)))
    fs = feature_stats(g)
    for name in FEATURES:
        if name in fs:
            s = fs[name]
            res.append(("INFO", "%-11s %8.1f m  line width about %.2f mm (%.2f to %.2f)"
                        % (name, s["length_mm"] / 1000.0, s["width_median"], s["width_min"], s["width_max"])))
    res.append(("INFO", "Retractions %d, travel %.1f m." % (g.n_retract, g.travel_mm / 1000.0)))
    res.extend(pin_checks(g))
    for n in g.notes:
        res.append(("WARN", n))
    return res


def pin_checks(g):
    """PinLoK pins: how many, how much plastic, and whether any sits on top of a bead of its own
    layer instead of over an open gap."""
    big = list(g.pins)
    if not big:
        return []
    res = []
    vol = sum(p[3] for p in big) * g.area()
    res.append(("INFO", "PinLoK: %d pins, %.0f mm³ of plastic (%.1f %% of the print)."
                % (len(big), vol, 100.0 * vol / max(1e-9, (sum(g.e) + sum(p[3] for p in big)) * g.area()))))
    cell = 2.0
    grid = {}
    for i in range(len(g.e)):
        L = g.layer[i]
        x0, y0, x1, y1 = g.x0[i], g.y0[i], g.x1[i], g.y1[i]
        for cx in range(int(min(x0, x1) // cell), int(max(x0, x1) // cell) + 1):
            for cy in range(int(min(y0, y1) // cell), int(max(y0, y1) // cell) + 1):
                grid.setdefault((L, cx, cy), []).append(i)
    bad = 0
    for (x, y, z, e, L) in big:
        best = 9.0
        for cx in (int(x // cell) - 1, int(x // cell), int(x // cell) + 1):
            for cy in (int(y // cell) - 1, int(y // cell), int(y // cell) + 1):
                for i in grid.get((L, cx, cy), ()):
                    dx, dy = g.x1[i] - g.x0[i], g.y1[i] - g.y0[i]
                    l2 = dx * dx + dy * dy
                    tt = 0.0 if l2 == 0 else max(0.0, min(1.0, ((x - g.x0[i]) * dx + (y - g.y0[i]) * dy) / l2))
                    best = min(best, math.hypot(x - g.x0[i] - tt * dx, y - g.y0[i] - tt * dy))
        if best < 0.35:
            bad += 1
    if bad:
        res.append(("WARN", "%d pin(s) sit on top of a bead of their own layer instead of over a gap." % bad))
    else:
        res.append(("PASS", "Every pin sits over an open gap (at least 0.35 mm from the beads of its layer)."))
    return res


def _key(g, i, with_e=True):
    k = (g.layer[i], round(g.x0[i] * 1000), round(g.y0[i] * 1000), round(g.z0[i] * 1000),
         round(g.x1[i] * 1000), round(g.y1[i] * 1000), round(g.z1[i] * 1000))
    if with_e:
        k += (round(g.e[i] * 10000), round(g.f[i]))
    return k


def _same_moves(a, b, fid):
    """(moves of this feature, how many differ). Same place and height, plastic within
    0.2 % + 0.002 mm (absolute-E files lose a few thousandths when numbers are rewritten),
    speed within 1 mm/min."""
    da, db = {}, {}
    for g, d in ((a, da), (b, db)):
        for i in range(len(g.e)):
            if g.feat[i] == fid:
                d.setdefault(_key(g, i, False), []).append((g.e[i], g.f[i]))
    total = sum(len(v) for v in da.values())
    if not total and not db:
        return 0, 0
    diff = 0
    for k in set(da) | set(db):
        la = sorted(da.get(k, []))
        lb = sorted(db.get(k, []))
        if len(la) != len(lb):
            diff += abs(len(la) - len(lb))
            continue
        for (ea, fa), (eb, fb) in zip(la, lb):
            if abs(ea - eb) > 0.002 + 0.002 * abs(ea) or abs(fa - fb) > 1.0:
                diff += 1
    return max(total, sum(len(v) for v in db.values())), diff


def compare(a, b):
    """Original `a` against processed `b`. [(level, text)]."""
    res = []
    if len(a.e) == 0 or len(b.e) == 0:
        return [("FAIL", "One of the files has no printing moves.")]
    if a.n_layers == b.n_layers:
        res.append(("PASS", "Same number of layers (%d)." % a.n_layers))
    else:
        res.append(("FAIL", "Different number of layers: %d against %d." % (a.n_layers, b.n_layers)))
    ea, eb = sum(a.e), sum(b.e)
    d = (eb - ea) / ea * 100.0 if ea else 0.0
    res.append(("PASS" if abs(d) < 1.0 else "WARN",
                "Total plastic in moving beads %.2f m against %.2f m (%+.2f %%)." % (ea / 1000.0, eb / 1000.0, d)))
    pa_ = sum(p[3] for p in a.pins)
    pb_ = sum(p[3] for p in b.pins)
    if pb_ > pa_:
        res.append(("INFO", "PinLoK added %.2f m of filament as pins (%.0f mm³)." % ((pb_ - pa_) / 1000.0, (pb_ - pa_) * b.area())))
    worst = 0.0
    la = [0.0] * a.n_layers
    lb = [0.0] * b.n_layers
    for i in range(len(a.e)):
        la[a.layer[i]] += a.e[i]
    for i in range(len(b.e)):
        lb[b.layer[i]] += b.e[i]
    for k in range(min(len(la), len(lb))):
        if la[k] > 1.0:
            worst = max(worst, abs(lb[k] - la[k]) / la[k] * 100.0)
    res.append(("PASS" if worst < 10.0 else "WARN",
                "Largest change in plastic on any one layer: %.1f %%." % worst))
    # things that must not change at all
    for name in ("outer wall", "skin", "infill", "support", "skirt/brim", "gap fill", "other wall", "other"):
        fid = FEAT_ID[name]
        total, diff = _same_moves(a, b, fid)
        if not total:
            continue
        if diff == 0:
            res.append(("PASS", "%s: every move identical (%d moves)." % (name.capitalize(), total)))
        else:
            res.append(("FAIL", "%s: %d of %d move(s) differ from the original." % (name.capitalize(), diff, total)))
    # inner walls: same ground covered
    ia = sum(a.seg_len(i) for i in range(len(a.e)) if a.feat[i] == FEAT_ID["inner wall"])
    ib = sum(b.seg_len(i) for i in range(len(b.e)) if b.feat[i] == FEAT_ID["inner wall"])
    if ia > 0:
        dl = (ib - ia) / ia * 100.0
        res.append(("PASS" if abs(dl) < 0.5 else "FAIL",
                    "Inner wall length %.2f m against %.2f m (%+.2f %%)." % (ia / 1000.0, ib / 1000.0, dl)))
        xa = Counter((a.layer[i], round(a.x0[i], 1), round(a.y0[i], 1)) for i in range(len(a.e)) if a.feat[i] == FEAT_ID["inner wall"])
        xb = Counter((b.layer[i], round(b.x0[i], 1), round(b.y0[i], 1)) for i in range(len(b.e)) if b.feat[i] == FEAT_ID["inner wall"])
        shared = sum((xa & xb).values())
        res.append(("INFO", "%.0f %% of inner-wall start points are where they were (cut points move when walls are split)."
                    % (100.0 * shared / max(1, sum(xa.values())))))
    la_, lo_, hi_ = height_levels(a)
    lb_, lo2, hi2 = height_levels(b)
    if lo2 < -0.06:
        res.append(("FAIL", "The processed file prints beads %.2f layers below the layer height." % -lo2))
    else:
        res.append(("PASS", "Nothing in the processed file is printed lower than the layer height."))
    if hi2 > hi_ + 0.56:
        res.append(("FAIL", "Beads are raised by up to %.2f layers (half a layer is the most Shift-LoK asks for)." % hi2))
    elif hi2 > hi_ + 0.2:
        res.append(("PASS", "Beads are raised by at most %.2f layer above normal." % hi2))
    pa, _ = peak_flow(a)
    pb, _ = peak_flow(b)
    if pa > 0:
        res.append(("PASS" if pb <= pa * 1.05 else "WARN",
                    "Peak flow %.1f mm³/s processed against %.1f original%s."
                    % (pb, pa, "" if pb <= pa * 1.05 else " (the printer is asked for more plastic per second than before)")))
    res.append(("INFO", "Retractions %d -> %d, travel %.1f m -> %.1f m."
                % (a.n_retract, b.n_retract, a.travel_mm / 1000.0, b.travel_mm / 1000.0)))
    tools = ", ".join(sorted(b.tools)) if b.tools else "none"
    res.append(("INFO", "Processed file says it was changed by: %s" % tools))
    return res
