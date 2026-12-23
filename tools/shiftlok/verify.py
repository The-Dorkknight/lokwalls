#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Independent checker for Shift-LoK output.

Compares an original G-code file with the Shift-LoK-processed one using its own
small G-code reader (it shares no code with the engine) and reports whether the
promises in HOW_SHIFTLOK_WORKS.md hold:

  1. everything that is not an inner wall is printed exactly as before: same
     place, same height, same plastic, same speed, same order,
  2. every bit of inner wall is still printed exactly once, along the same path,
  3. an inner wall is either at its normal height or raised by at most half a
     layer, and never lower,
  4. beads stack up without gaps or overlaps: the bottom of every inner-wall bead
     is where the top of the bead below it is,
  5. every raised bead has an inner wall above it on the next layer,
  6. the nozzle never moves lower than a raised bead while it is close to it
     (it would plough through it),
  7. the filament is not pulled back when a line starts printing,
  8. no command was lost or reordered, and nothing unexpected was added,
  9. every line is printed with the same acceleration, jerk and pressure-advance
     settings, and inside the same "cancel object" markers, as in the original,
 10. the nozzle is never lower than something already printed beside it more often
     than in the original, no move leaves the area or the speed range the original
     uses, and no more long travel is done with the filament pushed forward.

Usage:  python3 tools/verify.py original.gcode processed.gcode [--flat 0.6] [--quiet]
Exit code 0 = all checks passed.
"""
import argparse
import math
import re
import sys

WORD = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
TYPE = re.compile(r"^;\s*(?:TYPE|FEATURE)\s*:\s*(.*?)\s*$", re.I)
INNER = {"perimeter", "inner wall", "wall-inner", "internal perimeter"}
OUTER = {"external perimeter", "outer wall", "wall-outer"}
ADDED_OK = re.compile(r"^(EXCLUDE_OBJECT_(START|END)\b|M486\b|G10\b|G11\b)", re.I)
TUNE = re.compile(r"^(M204|M205|M566|M900|SET_VELOCITY_LIMIT|SET_PRESSURE_ADVANCE)\b", re.I)
PARAM = re.compile(r"([A-Za-z_]+)\s*=")
OBJ_NAME = re.compile(r"NAME\s*=\s*(\S+)", re.I)

COLUMN = 0.2      # mm: beads closer than this sideways count as the same column
PATH_TOL = 0.02
LONG_TRAVEL = 5.0  # mm


def height_tol(h):
    """How far the bottom of a bead may be from the top of the bead below (mm).
    Z is written with 3 decimals and E with 5; beyond that, 1.5 % of the layer."""
    return 0.002 + 0.015 * h


def strip_comment(s):
    """The command part of a line: without ';' and '(...)' comments."""
    a = s.find(";")
    b = s.find("(")
    cut = min(x for x in (a, b, len(s)) if x >= 0)
    return s[:cut].strip()


def read(path):
    with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as fh:
        return fh.readlines()


def firmware_rule(lines):
    """PrusaSlicer and OrcaSlicer note the firmware type in the file. It decides what a
    G90 means for E while M83 is active."""
    for line in lines:
        if line.startswith(";") and "gcode_flavor" in line and "=" in line:
            return "last" if line.split("=", 1)[1].strip().lower() == "marlin2" else "sticky"
    return None


class Move(object):
    __slots__ = ("n", "x0", "y0", "x1", "y1", "z0", "z1", "de", "feed", "kind", "layer", "pts",
                 "length", "ret", "has_xy", "seq", "spare", "tune", "obj", "has_f")


class Machine(object):
    """Reads one file into a list of moves and a list of other commands."""

    def __init__(self, rule=None):
        self.x = self.y = self.z = 0.0
        self.e = 0.0
        self.m_rel = None
        self.last_rel = False
        self.rule = rule
        self.rel = False
        self.f = None
        self.kind = "other"
        self.layer = 0
        self.seen_extrusion = False
        self.ret = 0.0
        self.fw = False
        self.moves = []
        self.commands = []      # (text, sequence number)
        self.marker = False
        self.tune = ()          # acceleration / jerk / pressure-advance lines in force
        self._tune = {}
        self.obj = None         # "cancel object" marker in force

    def feed(self, lines):
        for n, line in enumerate(lines):
            self.step(n, line)
        return self

    def step(self, n, line):
        s = line.strip()
        if not s:
            return
        if s.startswith(";"):
            m = TYPE.match(s)
            if m:
                name = m.group(1).lower()
                self.kind = "inner" if name in INNER else ("outer" if name in OUTER else "other")
            if s.startswith(";LAYER:") or ((s.startswith(";LAYER_CHANGE") or s.startswith("; CHANGE_LAYER"))
                                           and (self.seen_extrusion or self.layer == 0)):
                self.layer += 1
                self.seen_extrusion = False
            if s.startswith("; Shift-LoK"):
                self.marker = True
            return
        code = strip_comment(s)
        if not code:
            return
        m = re.match(r"([GMgm])0*(\d+)(?![\d.])", code)
        if TUNE.match(code):
            if m:
                key = m.group(1).upper() + m.group(2) + ":" + "".join(
                    sorted(k.upper() for k, _v in WORD.findall(code[m.end():])))
            else:
                key = code.split(None, 1)[0].upper() + ":" + ",".join(sorted(n.upper() for n in PARAM.findall(code)))
            self._tune[key] = code
            self.tune = tuple(sorted(self._tune.items()))
        up = code.upper()
        if up.startswith("EXCLUDE_OBJECT_START"):
            mm = OBJ_NAME.search(code)
            self.obj = mm.group(1) if mm else None
        elif up.startswith("EXCLUDE_OBJECT_END"):
            self.obj = None
        if not m:
            self.commands.append((code, len(self.moves)))
            return
        cmd = m.group(1).upper() + m.group(2)
        words = dict((k.upper(), float(v)) for k, v in WORD.findall(code[m.end():]))
        if cmd in ("G0", "G1", "G2", "G3"):
            mv = Move()
            mv.n = n
            mv.seq = len(self.moves)
            mv.x0, mv.y0, mv.z0 = self.x, self.y, self.z
            if "X" in words:
                self.x = self.x + words["X"] if self.rel else words["X"]
            if "Y" in words:
                self.y = self.y + words["Y"] if self.rel else words["Y"]
            if "Z" in words:
                self.z = self.z + words["Z"] if self.rel else words["Z"]
            mv.has_xy = ("X" in words) or ("Y" in words)
            de = 0.0
            if "E" in words:
                sticky = self.rel or bool(self.m_rel)
                relative = sticky
                if sticky != self.last_rel and self.rule == "last":
                    relative = self.last_rel
                if relative:
                    de = words["E"]
                    self.e += de
                else:
                    de = words["E"] - self.e
                    self.e = words["E"]
            mv.has_f = "F" in words
            if "F" in words:
                self.f = words["F"]
            mv.tune, mv.obj = self.tune, self.obj
            mv.x1, mv.y1, mv.z1 = self.x, self.y, self.z
            mv.de, mv.feed, mv.kind, mv.layer = de, self.f, self.kind, self.layer
            mv.ret = self.fw or self.ret > 1e-4
            mv.spare = de - self.ret if (de > 1e-9 and self.x == mv.x0 and self.y == mv.y0) else 0.0
            # the path
            if cmd in ("G2", "G3") and ("I" in words or "J" in words):
                cx, cy = mv.x0 + words.get("I", 0.0), mv.y0 + words.get("J", 0.0)
                r = math.hypot(mv.x0 - cx, mv.y0 - cy)
                a0 = math.atan2(mv.y0 - cy, mv.x0 - cx)
                a1 = math.atan2(mv.y1 - cy, mv.x1 - cx)
                sweep = (a0 - a1) if cmd == "G2" else (a1 - a0)
                if sweep <= 1e-9:
                    sweep += 2 * math.pi
                if cmd == "G2":
                    sweep = -sweep
                steps = max(2, int(abs(sweep) * r / 0.15) + 1)
                mv.pts = [(cx + r * math.cos(a0 + sweep * q / float(steps)),
                           cy + r * math.sin(a0 + sweep * q / float(steps))) for q in range(steps + 1)]
                mv.pts[0] = (mv.x0, mv.y0)
                mv.pts[-1] = (mv.x1, mv.y1)
                mv.length = abs(sweep) * r
            else:
                mv.pts = [(mv.x0, mv.y0), (mv.x1, mv.y1)]
                mv.length = math.hypot(mv.x1 - mv.x0, mv.y1 - mv.y0)
            if de < -1e-9:
                self.ret -= de
            elif de > 1e-9:
                self.ret = max(0.0, self.ret - de)
            if de > 1e-9 and mv.length > 1e-9:
                self.seen_extrusion = True
            self.moves.append(mv)
            return
        if cmd == "G92":
            if "E" in words:
                self.e = words["E"]
            elif not words:
                self.e = 0.0
        elif cmd == "G90":
            self.rel = False
            self.last_rel = False
        elif cmd == "G91":
            self.rel = True
            self.last_rel = True
        elif cmd == "M82":
            self.m_rel = False
            self.last_rel = False
        elif cmd == "M83":
            self.m_rel = True
            self.last_rel = True
        elif cmd == "G10" and not ("P" in words or "L" in words or "R" in words):
            self.fw = True
        elif cmd == "G11":
            self.fw = False
        elif cmd == "M486" and "S" in words:
            self.obj = int(words["S"]) if words["S"] >= 0 else None
        self.commands.append((code, len(self.moves)))


def extruding(mv):
    return mv.de > 1e-9 and mv.length > 1e-9


def along(pts, step):
    """Points about every `step` mm along a polyline, with the distance from its start."""
    out = [(pts[0][0], pts[0][1], 0.0)]
    acc = 0.0
    for k in range(1, len(pts)):
        x0, y0 = pts[k - 1]
        x1, y1 = pts[k]
        d = math.hypot(x1 - x0, y1 - y0)
        if d <= 0:
            continue
        n = int(d / step) + 1
        for q in range(1, n + 1):
            t = q / float(n)
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, acc + d * t))
        acc += d
    return out


class SegIndex(object):
    """Finds the nearest stored line segment to a point."""

    def __init__(self, cell=1.0):
        self.cell = cell
        self.map = {}

    def add(self, tag, pts):
        acc = 0.0
        inv = 1.0 / self.cell
        for k in range(1, len(pts)):
            x0, y0 = pts[k - 1]
            x1, y1 = pts[k]
            d = math.hypot(x1 - x0, y1 - y0)
            if d <= 0:
                continue
            item = (tag, x0, y0, x1, y1, acc, d)
            n = int(d / (self.cell * 0.5)) + 1
            seen = set()
            for q in range(n + 1):
                t = q / float(n)
                key = (int(math.floor((x0 + (x1 - x0) * t) * inv)), int(math.floor((y0 + (y1 - y0) * t) * inv)))
                if key not in seen:
                    seen.add(key)
                    self.map.setdefault(key, []).append(item)
            acc += d

    def all_within(self, x, y, tol):
        """Tags of every stored path within `tol` of the point."""
        inv = 1.0 / self.cell
        cx, cy = int(math.floor(x * inv)), int(math.floor(y * inv))
        found = set()
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for tag, x0, y0, x1, y1, _acc, d in self.map.get((cx + ox, cy + oy), ()):
                    if tag in found:
                        continue
                    t = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / (d * d)
                    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
                    if math.hypot(x - (x0 + (x1 - x0) * t), y - (y0 + (y1 - y0) * t)) <= tol:
                        found.add(tag)
        return found

    def nearest(self, x, y, reach=1, only=None):
        """(distance, tag, distance along that tag's path) or None."""
        inv = 1.0 / self.cell
        cx, cy = int(math.floor(x * inv)), int(math.floor(y * inv))
        best = None
        for ox in range(-reach, reach + 1):
            for oy in range(-reach, reach + 1):
                for tag, x0, y0, x1, y1, acc, d in self.map.get((cx + ox, cy + oy), ()):
                    if only is not None and tag != only:
                        continue
                    t = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / (d * d)
                    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
                    dist = math.hypot(x - (x0 + (x1 - x0) * t), y - (y0 + (y1 - y0) * t))
                    if best is None or dist < best[0]:
                        best = (dist, tag, acc + d * t)
        return best


def below_printed(moves, flat):
    """Count the moves during which the nozzle is lower than the top of something already
    printed within `flat` mm of it. Returns (count, (line, nozzle z, top z) of the first)."""
    cell = 0.4
    inv = 1.0 / cell
    tops = {}
    highest = None
    reach = int(math.ceil(flat * inv))
    count = 0
    first = None
    for q in moves:
        zc = min(q.z0, q.z1)
        if highest is not None and zc < highest - 0.011 and (q.has_xy or q.z1 < q.z0):
            pts = q.pts if q.has_xy else [(q.x1, q.y1), (q.x1, q.y1)]
            hit = None
            for x, y, _s in along(pts, 0.3):
                cx, cy = int(math.floor(x * inv)), int(math.floor(y * inv))
                for ox in range(-reach, reach + 1):
                    for oy in range(-reach, reach + 1):
                        top = tops.get((cx + ox, cy + oy))
                        if top is not None and top > zc + 0.011:
                            # the cell is only a rough address: measure to its centre
                            if math.hypot((cx + ox + 0.5) * cell - x, (cy + oy + 0.5) * cell - y) <= flat:
                                hit = top
                                break
                    if hit is not None:
                        break
                if hit is not None:
                    break
            if hit is not None:
                count += 1
                if first is None:
                    first = (q.n + 1, zc, hit)
        if extruding(q):
            top = max(q.z0, q.z1)
            if highest is None or top > highest:
                highest = top
            for x, y, _s in along(q.pts, 0.2):
                key = (int(math.floor(x * inv)), int(math.floor(y * inv)))
                if tops.get(key, -1e9) < top:
                    tops[key] = top
    return count, first


def bounds(moves):
    xs = [m.x1 for m in moves if m.has_xy]
    ys = [m.y1 for m in moves if m.has_xy]
    if not xs:
        return None
    return (min(min(xs), 0.0), min(min(ys), 0.0), max(xs), max(ys))


def forward_travel(moves):
    """Millimetres of travel longer than LONG_TRAVEL done without retracting first."""
    total = 0.0
    for m in moves:
        if m.has_xy and abs(m.de) <= 1e-9 and m.length > LONG_TRAVEL and not m.ret:
            total += m.length
    return total


def verify(original, processed, flat=0.6, out=sys.stdout, quiet=False, show=0):
    a_lines = read(original)
    b_lines = read(processed)
    rule = firmware_rule(a_lines)
    a = Machine(rule).feed(a_lines)
    b = Machine(rule).feed(b_lines)
    problems = []
    notes = []

    def bad(text):
        problems.append(text)

    if not b.marker:
        notes.append("the processed file carries no Shift-LoK marker (nothing was changed?)")

    # ---- 1. everything that is not an inner wall is untouched -----------------
    def others(machine):
        return [m for m in machine.moves if extruding(m) and m.kind != "inner"]

    ao, bo = others(a), others(b)
    if len(ao) != len(bo):
        bad("1. %d extruding moves outside inner walls became %d" % (len(ao), len(bo)))
    else:
        for p, q in zip(ao, bo):
            if (abs(p.x0 - q.x0) > 2e-3 or abs(p.y0 - q.y0) > 2e-3 or abs(p.x1 - q.x1) > 1e-6
                    or abs(p.y1 - q.y1) > 1e-6):
                bad("1. line %d (%s) no longer starts or ends in the same place: (%.3f,%.3f)->(%.3f,%.3f) "
                    "became (%.3f,%.3f)->(%.3f,%.3f)" % (q.n + 1, q.kind, p.x0, p.y0, p.x1, p.y1,
                                                           q.x0, q.y0, q.x1, q.y1))
                break
            if abs(p.z1 - q.z1) > 1e-6 or abs(p.z0 - q.z0) > 1e-6:
                bad("1. line %d (%s) is printed at Z %.3f instead of %.3f" % (q.n + 1, q.kind, q.z1, p.z1))
                break
            if abs(p.de - q.de) > 2e-5 + 1e-5 * abs(p.de):
                bad("1. line %d (%s) pushes %.5f mm of filament instead of %.5f" % (q.n + 1, q.kind, q.de, p.de))
                break
            if (p.feed or 0) != (q.feed or 0) and abs((p.feed or 0) - (q.feed or 0)) > 0.6:
                bad("1. line %d (%s) is printed at F%s instead of F%s" % (q.n + 1, q.kind, q.feed, p.feed))
                break
            if p.layer != q.layer:
                bad("1. line %d moved from layer %d to layer %d" % (q.n + 1, p.layer, q.layer))
                break
            if p.tune != q.tune:
                bad("9. line %d (%s) is printed with different acceleration / jerk / pressure-advance "
                    "settings than in the original" % (q.n + 1, q.kind))
                break
            if p.obj != q.obj:
                bad("9. line %d (%s) is inside a different 'cancel object' marker than in the original"
                    % (q.n + 1, q.kind))
                break

    # ---- 2. every inner wall is printed exactly once, along the same path -------
    layers = {}
    for m in a.moves:
        if extruding(m) and m.kind == "inner":
            layers.setdefault(m.layer, []).append(m)
    hist = {}
    for m in a.moves:
        if extruding(m):
            h = hist.setdefault(m.layer, {})
            key = round(m.z1, 6)
            h[key] = h.get(key, 0.0) + m.length
    # the height most of each layer is printed at (a seam can ramp up to it)
    layer_z = dict((layer, max(h, key=lambda z: h[z])) for layer, h in hist.items())
    index = {}
    for layer, moves in layers.items():
        idx = index[layer] = SegIndex(1.0)
        for k, m in enumerate(moves):
            idx.add(k, m.pts)
    cover = {}                       # (layer, k) -> [(s0, s1)]
    pieces = []                      # (layer, move, orig move, factor)
    stray = 0.0
    for q in b.moves:
        if not (extruding(q) and q.kind == "inner"):
            continue
        idx = index.get(q.layer)
        mid = along(q.pts, max(q.length / 2.0, 1e-6))
        mx, my = mid[len(mid) // 2][0], mid[len(mid) // 2][1]
        hit = idx.nearest(mx, my) if idx else None
        if hit is None or hit[0] > PATH_TOL:
            stray += q.length
            if stray == q.length:
                bad("2. line %d prints inner wall where the original had none" % (q.n + 1))
            continue
        k = hit[1]
        probe = along(q.pts, 0.25)

        def off_path(tag):
            worst = 0.0
            for x, y, _s in probe:
                h = idx.nearest(x, y, only=tag)
                worst = max(worst, h[0] if h else 9.0)
            return worst

        rivals = idx.all_within(mx, my, PATH_TOL)
        if len(rivals) > 1:
            # Several original walls pass through this spot (walls on top of each other at
            # a scarf seam, or simply the next move of the same wall). Keep those this
            # move follows all the way, then take the most plausible one: same heights
            # first, then the closest flow.
            fits = [tag for tag in rivals if off_path(tag) <= PATH_TOL]

            def unlike(tag):
                c = layers[q.layer][tag]
                same = abs(c.z0 - q.z0) < 1e-6 and abs(c.z1 - q.z1) < 1e-6
                ratio = (q.de / q.length) / (c.de / c.length) if c.length > 1e-9 and c.de > 1e-12 else 9.0
                # how much of this move really runs along that wall (and not just past its end)
                along_it = idx.nearest(q.x1, q.y1, only=tag)[2] - idx.nearest(q.x0, q.y0, only=tag)[2]
                short = round(max(0.0, q.length - abs(along_it)) / 0.005)
                backwards = 1 if along_it < 0 else 0        # a wall that doubles back on itself
                speed = 0 if (c.feed and q.feed and abs(c.feed - q.feed) < 0.6) else 1
                return (short, backwards, 0 if same else 1, speed, abs(math.log(max(ratio, 1e-9))),
                        abs(c.length - q.length), tag)
            if fits:
                k = min(fits, key=unlike)
        p = layers[q.layer][k]
        worst = off_path(k)
        if worst > PATH_TOL:
            bad("2. line %d leaves the original wall path by %.3f mm" % (q.n + 1, worst))
            continue
        s0 = idx.nearest(q.x0, q.y0, only=k)[2]
        s1 = idx.nearest(q.x1, q.y1, only=k)[2]
        if p.length > 1e-6 and abs(abs(s1 - s0) - q.length) > 0.03 and abs(q.length - p.length) < 0.03:
            s0, s1 = 0.0, p.length       # a closed loop in one move
        cover.setdefault((q.layer, k), []).append((min(s0, s1), max(s0, s1)))
        factor = (q.de / q.length) / (p.de / p.length)
        # E is written with 5 decimals, so the factor of a very short move is uncertain
        slack = 1.2e-5 / min(q.de, p.de * q.length / p.length)
        pieces.append((q.layer, q, p, factor, slack))
        if p.tune != q.tune and not any(t.startswith("9.") for t in problems):
            bad("9. line %d: an inner wall is printed with different acceleration / jerk / "
                "pressure-advance settings than the slicer chose for it" % (q.n + 1))
        if p.obj != q.obj and not any("cancel object" in t for t in problems):
            bad("9. line %d: an inner wall ended up inside a different 'cancel object' marker" % (q.n + 1))
    missing = 0.0
    double = 0.0
    for layer, moves in layers.items():
        for k, m in enumerate(moves):
            spans = sorted(cover.get((layer, k), []))
            got = 0.0
            edge = 0.0
            for s0, s1 in spans:
                if s0 < edge - 0.02:
                    double += min(edge, s1) - s0
                got += max(0.0, s1 - max(s0, edge))
                edge = max(edge, s1)
            if m.length - got > 0.03:
                missing += m.length - got
                if missing == m.length - got:
                    bad("2. inner wall from line %d (layer %d) is not printed completely: %.2f of %.2f mm"
                        % (m.n + 1, layer, got, m.length))
    if missing > 0.05:
        bad("2. %.2f mm of inner wall is missing" % missing)
    if double > 0.05:
        bad("2. %.2f mm of inner wall is printed twice" % double)

    # ---- 3 + 4 + 5. heights, stacking and caps ----------------------------------
    order = sorted(layer_z)
    below_of = {}
    above_of = {}
    for i, layer in enumerate(order):
        if i and 0.02 < layer_z[layer] - layer_z[order[i - 1]] < 1.5 and order[i - 1] > 0:
            below_of[layer] = order[i - 1]
            above_of[order[i - 1]] = layer
    tops = {}                        # layer -> SegIndex of (top z) for the processed inner walls
    by_layer = {}
    for layer, q, p, factor, slack in pieces:
        by_layer.setdefault(layer, []).append((q, p, factor, slack))
        idx = tops.get(layer)
        if idx is None:
            idx = tops[layer] = SegIndex(1.0)
        if abs(q.z1 - q.z0) < 1e-6:          # (a ramped seam has no single top height)
            idx.add(round(q.z1, 6), q.pts)
    raised_mm = cap_mm = start_mm = changed_mm = 0.0
    gap_mm = 0.0
    gap_worst = [0.0, 0]             # longest mismatch inside one output move, and its line
    uncapped_mm = 0.0
    gap_example = None
    unslowed = 0.0
    where = []
    for layer in order:
        z = layer_z[layer]
        items = by_layer.get(layer, ())
        lower = below_of.get(layer)
        upper = above_of.get(layer)
        h = z - layer_z[lower] if lower is not None else None
        for q, p, factor, slack in items:
            dz = q.z1 - z
            if abs(q.z1 - q.z0) > 1e-6:
                # only the slicer's own ramps (a scarf seam) may do this, and only untouched
                if (abs(p.z1 - p.z0) < 1e-6 or abs(q.z1 - p.z1) > 1e-6 or abs(q.z0 - p.z0) > 1e-6
                        or abs(factor - 1.0) > 2e-3 + slack):
                    bad("3. line %d changes height while printing an inner wall" % (q.n + 1))
                continue
            if abs(p.z1 - z) > 1e-6:
                # the slicer itself printed this wall at an unusual height: it must be untouched
                if abs(q.z1 - p.z1) > 1e-6 or abs(factor - 1.0) > 2e-3 + slack:
                    bad("3. line %d: a wall at an unusual height was changed" % (q.n + 1))
                continue
            if dz < -1e-6:
                bad("3. line %d prints an inner wall LOWER than the slicer did (%.3f instead of %.3f)"
                    % (q.n + 1, q.z1, z))
                continue
            changed = dz > 1e-6 or abs(factor - 1.0) > 2e-3 + slack
            if not changed:
                if p.feed and q.feed and abs(p.feed - q.feed) > 0.6:
                    bad("3. line %d: an unchanged inner wall is printed at F%s instead of F%s"
                        % (q.n + 1, q.feed, p.feed))
            elif dz <= 1e-6 and p.feed and q.feed and abs(p.feed - q.feed) > 0.6:
                bad("3. line %d: a half bead is printed at F%s instead of F%s" % (q.n + 1, q.feed, p.feed))
            if h is None:
                if changed:
                    bad("3. line %d changes a wall on a layer with nothing underneath" % (q.n + 1))
                continue
            if dz > 1e-6:
                limit = 0.5 * h
                if upper is not None:
                    limit = min(limit, 0.5 * (layer_z[upper] - z))
                else:
                    bad("3. line %d raises a wall on the last layer" % (q.n + 1))
                if dz > limit + 1e-4:
                    bad("3. line %d raises a wall by %.3f mm, more than half a layer (%.3f)"
                        % (q.n + 1, dz, limit))
                raised_mm += q.length
                if factor > 1.25:
                    start_mm += q.length
                if p.feed and q.feed:
                    # never faster than the slicer chose, and not slower than "slowed in
                    # proportion to the extra plastic" (5 % slack: E is rounded on short moves)
                    slowest = p.feed / max(1.0, factor * (1.0 + slack)) * 0.95 - 1.0
                    if q.feed > p.feed + 0.6 or q.feed < slowest:
                        bad("3. line %d: a raised wall is printed at F%s (the slicer chose F%s, flow factor %.3f)"
                            % (q.n + 1, q.feed, p.feed, factor))
                    elif factor > 1.25 + slack and q.feed > p.feed / factor * (1.05 + slack):
                        unslowed += q.length
            elif changed:
                cap_mm += q.length
            if changed:
                changed_mm += q.length
            if not (0.3 * (1.0 - slack) <= factor <= 1.6 * (1.0 + slack)):
                bad("3. line %d has flow factor %.3f, outside anything Shift-LoK should produce"
                    % (q.n + 1, factor))
            # stacking: bottom of this bead = top of whatever is underneath
            bottom = q.z1 - factor * h
            under = tops.get(lower)
            over = tops.get(upper) if upper is not None else None
            samples = along(q.pts, 0.25)
            step = q.length / max(1, len(samples) - 1)
            here = 0.0
            for x, y, _s in samples[:-1] if len(samples) > 1 else samples:
                found = under.nearest(x, y) if under else None
                expect = found[1] if (found and found[0] <= COLUMN) else layer_z[lower]
                if abs(bottom - expect) > height_tol(h) + slack * factor * h:
                    gap_mm += step
                    here += step
                    if here > gap_worst[0]:
                        gap_worst[0] = here
                        gap_worst[1] = q.n + 1
                    where.append("layer %d line %d at X%.2f Y%.2f: bottom %.3f, bead below ends %.3f"
                                 % (layer, q.n + 1, x, y, bottom, expect))
                    if gap_example is None:
                        gap_example = (q.n + 1, bottom, expect)
                if dz > 1e-6:
                    found = over.nearest(x, y) if over else None
                    if not (found and found[0] <= COLUMN):
                        uncapped_mm += step
                        where.append("layer %d line %d at X%.2f Y%.2f: raised, nothing above"
                                     % (layer, q.n + 1, x, y))

    # ---- 6. the nozzle never ploughs through a raised bead -----------------------
    crash = 0
    crash_example = None
    live = SegIndex(1.0)             # raised beads printed so far on the newest raised level
    live_top = None
    reach = max(1, int(math.ceil(flat)))
    for q in b.moves:
        zc = min(q.z0, q.z1)
        if live_top is not None and zc < live_top - 0.01:
            pts = q.pts if q.has_xy else [(q.x1, q.y1), (q.x1, q.y1)]
            for x, y, _s in along(pts, 0.25):
                found = live.nearest(x, y, reach=reach)
                if found and found[0] <= flat and found[1] > zc + 0.01:
                    crash += 1
                    if crash_example is None:
                        crash_example = (q.n + 1, zc, found[1])
                    break
        if extruding(q) and q.kind == "inner" and q.layer in layer_z and q.z1 > layer_z[q.layer] + 1e-6:
            if live_top is None or abs(q.z1 - live_top) > 1e-6:
                live = SegIndex(1.0)
                live_top = q.z1
            live.add(q.z1, q.pts)
        elif live_top is not None and zc > live_top + 1e-6 and extruding(q):
            live_top = None          # the print has moved above them
    if crash:
        bad("6. the nozzle passes BELOW the top of a raised wall right next to it in %d moves, "
            "first at line %d (nozzle at Z %.3f, wall top at Z %.3f)" % ((crash,) + crash_example))

    # ---- 7. filament not pulled back when printing starts -------------------------
    a_ret = sum(1 for m in a.moves if extruding(m) and m.ret)
    b_ret = [m for m in b.moves if extruding(m) and m.ret]
    if len(b_ret) > a_ret:
        bad("7. %d moves start printing with the filament still pulled back (the original has %d), "
            "first at line %d" % (len(b_ret), a_ret, b_ret[0].n + 1))

    # plastic pushed out while standing still (more than the slicer itself does) is a blob
    a_spare = sum(m.spare for m in a.moves if m.spare > 1e-4)
    b_spare = sum(m.spare for m in b.moves if m.spare > 1e-4)
    if b_spare > a_spare + 0.01:
        first = next(m for m in b.moves if m.spare > 1e-4)
        bad("7. %.2f mm of filament is pushed out while the nozzle stands still (the original: %.2f mm), "
            "first at line %d" % (b_spare, a_spare, first.n + 1))

    # ---- 8. commands ------------------------------------------------------------
    ac = [c for c, _ in a.commands]
    bc = [c for c, _ in b.commands]
    tune_lines = set(c for c in ac if TUNE.match(c))    # only the slicer's own may be repeated
    i = 0
    for c in bc:
        if i < len(ac) and c == ac[i]:
            i += 1
        elif not (ADDED_OK.match(c) or (TUNE.match(c) and c in tune_lines)):
            bad("8. unexpected command added or out of order: %s" % c[:60])
            break
    if i < len(ac) and not any(p.startswith("8.") for p in problems):
        bad("8. command lost: %s" % ac[i][:60])

    # ---- tolerances for the two "nearly" checks -----------------------------------
    # Where a raised wall starts or stops, the spot is found to within a fraction of a
    # millimetre, not exactly. So: no single stretch may be off for more than a
    # millimetre, and not more than 2 % of everything that was changed.
    if gap_worst[0] > 1.0:
        bad("4. %.1f mm in a row does not sit on the bead below it (line %d)" % (gap_worst[0], gap_worst[1]))
    if gap_mm > 0.02 * changed_mm + 1.0:
        bad("4. %.1f mm of changed inner wall does not sit on the bead below it (first at line %d: "
            "bottom at Z %.3f, bead below ends at Z %.3f)" % ((gap_mm,) + gap_example))
    if uncapped_mm > 0.02 * raised_mm + 1.0:
        bad("5. %.1f mm of raised wall has no inner wall above it" % uncapped_mm)

    # ---- 10. nozzle height, area, speed range, travel with the filament forward ------
    a_low, _ = below_printed(a.moves, flat)
    b_low, b_low_first = below_printed(b.moves, flat)
    if b_low > a_low:
        bad("10. the nozzle is lower than something already printed beside it in %d moves "
            "(the original: %d), first at line %d (nozzle at Z %.3f, top at Z %.3f)"
            % ((b_low, a_low) + b_low_first))
    box = bounds(a.moves)
    if box:
        for q in b.moves:
            if q.has_xy and not (box[0] - 0.01 <= q.x1 <= box[2] + 0.01 and box[1] - 0.01 <= q.y1 <= box[3] + 0.01):
                bad("10. line %d moves to X%.3f Y%.3f, outside the area the original uses" % (q.n + 1, q.x1, q.y1))
                break
    feeds = [m.feed for m in a.moves if m.feed]
    if feeds:
        lo, hi = min(feeds), max(feeds)
        for q in b.moves:
            if q.has_f and q.feed and not (lo / 1.6 - 1.0 <= q.feed <= hi + 0.6):
                bad("10. line %d uses F%s; the original stays between F%s and F%s" % (q.n + 1, q.feed, lo, hi))
                break
    a_long = forward_travel(a.moves)
    b_long = forward_travel(b.moves)
    last_print = max([m.seq for m in a.moves if extruding(m)] or [0])
    retracts = (any(m.de < -1e-9 for m in a.moves[:last_print])
                or any(c.upper().startswith("G10") and seq < last_print for c, seq in a.commands))
    # (a file that never pulls the filament back gives no way to know how far to pull it)
    if retracts and b_long > a_long * 1.02 + 20.0:
        bad("10. %.0f mm of long travel is done with the filament pushed forward (the original: %.0f mm)"
            % (b_long, a_long))

    if unslowed > 0.5:
        notes.append("%.1f mm of thick first beads are not slowed down" % unslowed)
    a_in = sum(m.de for m in a.moves if extruding(m) and m.kind == "inner")
    b_in = sum(m.de for m in b.moves if extruding(m) and m.kind == "inner")
    result = {
        "ok": not problems, "problems": problems, "notes": notes,
        "raised_mm": raised_mm, "start_mm": start_mm, "cap_mm": cap_mm,
        "gap_mm": gap_mm, "uncapped_mm": uncapped_mm,
        "inner_change": (b_in / a_in - 1.0) if a_in else 0.0,
        "inner_mm": sum(m.length for m in a.moves if extruding(m) and m.kind == "inner"),
        "where": where,
    }
    if not quiet:
        out.write("inner wall: %.2f m, raised %.2f m (first beads %.2f m), half beads %.2f m\n"
                  % (result["inner_mm"] / 1000.0, raised_mm / 1000.0, start_mm / 1000.0, cap_mm / 1000.0))
        out.write("plastic on inner walls: %+.2f %%\n" % (100.0 * result["inner_change"]))
        out.write("heights that do not meet exactly: %.1f mm; raised wall with nothing above: %.1f mm\n"
                  % (gap_mm, uncapped_mm))
        for text in where[:show]:
            out.write("  %s\n" % text)
        for text in notes:
            out.write("note: %s\n" % text)
        for text in problems:
            out.write("FAIL  %s\n" % text)
        out.write("RESULT: %s\n" % ("all checks passed" if not problems else "%d problem(s)" % len(problems)))
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original")
    ap.add_argument("processed")
    ap.add_argument("--flat", type=float, default=0.6,
                    help="how far the flat tip of the nozzle reaches sideways from its centre, mm (default 0.6)")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--where", type=int, default=0, metavar="N",
                    help="list the first N places where heights do not meet or a raised wall has nothing above")
    args = ap.parse_args()
    result = verify(args.original, args.processed, args.flat, quiet=args.quiet, show=args.where)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
