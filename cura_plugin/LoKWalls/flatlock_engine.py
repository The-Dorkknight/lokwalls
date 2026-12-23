#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""FlatLock engine: flat interlocking walls for sliced G-code.

FlatLock reads G-code that Cura, PrusaSlicer or OrcaSlicer has already
produced and changes one thing: how much plastic the *inner* walls get.
Neighbouring inner walls are made alternately fat and thin, and the pattern
swaps on every layer, so a fat bead always sits on a thin one. Every layer
stays at its normal height and no tool path is moved.

What it never does:
  * move, add or delete a single line of G-code (output is line-for-line),
  * touch the outer wall, infill, supports, bridges or overhangs,
  * touch a wall that is not stacked straight on top of the same wall below
    and under the same wall above (sloped walls, first and last layers).

This file is deliberately self-contained (Python 3.8+, standard library
only) so that one copy can be dropped next to a slicer and run as a
post-processing script, and another copy can live inside the Cura plug-in.
"""
from __future__ import annotations

import math
import os
import re
import sys
import time

__version__ = "0.3.0-wip"
__build_date__ = "2026-12-23 19:00"

MARKER = "; FlatLock"
# Files already changed by the sister pattern, Shift-LoK, are left alone (never both on one file).
SIBLING_MARKERS = ("; Shift-LoK",)

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

SURFACE_PRESETS = {"off": 1.0, "balanced": 0.5, "max": 0.0}


class Settings(object):
    """Everything the user can change. Percentages are stored as fractions."""

    def __init__(self):
        self.enabled = True
        # Fat walls get (1 + amplitude) x flow, thin walls (1 - amplitude) x.
        self.amplitude = 0.25
        # How much of the amplitude the inner wall touching the outer wall
        # gets: 1.0 = all of it, 0.5 = half (default), 0.0 = leave it alone.
        self.first_wall_scale = 0.5
        # Print fat beads slower so the hot end is not asked for more plastic
        # per second than the slicer planned.
        self.slow_fat = True
        # First layer (1-based) that may be changed.
        self.start_layer = 2
        # How far the outer surface may move between two layers, in wall
        # spacings, before a wall counts as "sloped" and is left alone.
        self.vertical_tolerance = 0.25
        # Filament diameter (mm). Only used as a sanity check on wall spacing.
        self.filament_diameter = 0.0
        # Wall spacing (mm) if the caller knows it (the Cura plug-in does).
        self.wall_spacing = 0.0
        # What a G90 means for E while M83 is active. Firmwares disagree:
        #   "sticky": M82/M83 stay in force (Klipper, RepRapFirmware, Marlin 1, Prusa)
        #   "last":   G90/G91 override them (Marlin 2)
        #   "auto":   stop and leave the file alone if it ever matters
        self.e_mode_rule = "auto"

    def validate(self):
        self.amplitude = max(0.0, min(0.45, float(self.amplitude)))
        self.first_wall_scale = max(0.0, min(1.0, float(self.first_wall_scale)))
        self.start_layer = max(2, int(self.start_layer))
        self.vertical_tolerance = max(0.05, min(0.5, float(self.vertical_tolerance)))
        return self

    def describe(self):
        return ("amplitude %d%%, first inner wall %d%%, slow fat beads %s, from layer %d"
                % (round(self.amplitude * 100), round(self.first_wall_scale * 100),
                   "on" if self.slow_fat else "off", self.start_layer))


class Stats(object):
    def __init__(self):
        self.layers = 0
        self.layers_changed = 0
        self.inner_mm = 0.0
        self.fat_mm = 0.0
        self.thin_mm = 0.0
        self.e_before = 0.0       # filament pushed on inner walls, before
        self.e_after = 0.0        # ... and after
        self.lines_changed = 0
        self.max_depth = 0
        self.spacing = 0.0
        self.skipped = {}          # reason -> mm of inner wall left alone
        self.seconds = 0.0
        self.already = False
        self.sibling = False      # already processed by Shift-LoK

    def skip(self, reason, mm):
        self.skipped[reason] = self.skipped.get(reason, 0.0) + mm

    @property
    def changed_mm(self):
        return self.fat_mm + self.thin_mm

    @property
    def net_change(self):
        """Change in plastic on inner walls, as a fraction (fat and thin should cancel)."""
        return ((self.e_after - self.e_before) / self.e_before) if self.e_before else 0.0

    def summary_lines(self, settings):
        pct = 100.0 * self.changed_mm / self.inner_mm if self.inner_mm else 0.0
        net = (100.0 * (self.e_after - self.e_before) / self.e_before) if self.e_before else 0.0
        out = [
            "%s %s applied (%s)" % (MARKER, __version__, settings.describe()),
            "; flatlock_layers_changed = %d of %d" % (self.layers_changed, self.layers),
            "; flatlock_inner_wall_m = %.2f" % (self.inner_mm / 1000.0),
            "; flatlock_interlocked_m = %.2f (%.0f%% of inner wall: %.2f fat, %.2f thin)"
            % (self.changed_mm / 1000.0, pct, self.fat_mm / 1000.0, self.thin_mm / 1000.0),
            "; flatlock_inner_wall_plastic_change = %+.2f%%" % net,
            "; flatlock_wall_spacing_mm = %.3f, deepest wall = %d" % (self.spacing, self.max_depth),
        ]
        for reason in sorted(self.skipped):
            out.append("; flatlock_left_alone_m[%s] = %.2f" % (reason, self.skipped[reason] / 1000.0))
        return out

    def human(self):
        if self.sibling:
            return "FlatLock: this G-code was already changed by Shift-LoK, left as it is."
        if self.already:
            return "FlatLock: this G-code was already processed, left as it is."
        if not self.inner_mm:
            return "FlatLock: no inner walls found, nothing changed."
        pct = 100.0 * self.changed_mm / self.inner_mm
        if not self.changed_mm:
            return ("FlatLock: found %.1f m of inner wall but none of it qualified "
                    "(needs at least 2 inner walls stacked straight up). Nothing changed."
                    % (self.inner_mm / 1000.0))
        return ("FlatLock: interlocked %.1f m of %.1f m inner wall (%.0f%%) on %d of %d layers."
                % (self.changed_mm / 1000.0, self.inner_mm / 1000.0, pct,
                   self.layers_changed, self.layers))


# --------------------------------------------------------------------------
# G-code reading helpers
# --------------------------------------------------------------------------

_CMD = re.compile(r"\s*([GMT])0*(\d+)(?![\d.])", re.I)
_WORD = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
_TYPE = re.compile(r"^;\s*(?:TYPE|FEATURE)\s*:\s*(.*?)\s*$", re.I)
_E_TOK = re.compile(r"(?<![A-Za-z])([Ee])(\s*)([-+]?(?:\d+\.?\d*|\.\d+))")
_F_TOK = re.compile(r"(?<![A-Za-z])([Ff])(\s*)([-+]?(?:\d+\.?\d*|\.\d+))")

INNER_NAMES = frozenset(["perimeter", "inner wall", "wall-inner", "internal perimeter"])
OUTER_NAMES = frozenset(["external perimeter", "outer wall", "wall-outer"])

GRID = 1.0        # mm, cell size of the outer-wall search grid
CELL = 0.5        # mm, cell size of the "which wall is where" map
CHUNK = 4.0       # mm, inner walls are judged in pieces about this long
SAMPLE = 1.5      # mm, how often each piece is measured against the outer wall
MAX_DIST = 6.0    # mm, inner walls further than this from any outer wall are ignored
MAX_DEPTH = 14


def _code_end(line):
    """Index where the command part of a line ends (first ';' or '(' comment), or -1."""
    a = line.find(";")
    b = line.find("(")
    if a < 0:
        return b
    if b < 0:
        return a
    return min(a, b)


def _fmt_like(original, value):
    """Format value with the same number of decimals / style as the original token."""
    dot = original.find(".")
    decimals = len(original) - dot - 1 if dot >= 0 else 0
    text = "%.*f" % (decimals, value)
    body = original.lstrip("+-")
    if body.startswith(".") and decimals:          # PrusaSlicer style ".04772"
        if text.startswith("0."):
            text = text[1:]
        elif text.startswith("-0."):
            text = "-" + text[2:]
    return text


def _fmt_e(original, value):
    dot = original.find(".")
    decimals = len(original) - dot - 1 if dot >= 0 else 0
    if decimals < 5:
        # keep at least 5 decimals so a scaled value does not lose precision
        text = "%.5f" % value
        if original.lstrip("+-").startswith("."):
            if text.startswith("0."):
                text = text[1:]
            elif text.startswith("-0."):
                text = "-" + text[2:]
        return text
    return _fmt_like(original, value)


def _fmt_f(value):
    if abs(value - round(value)) < 0.05:
        return "%d" % round(value)
    return "%.1f" % value


def _arc_points(x0, y0, x1, y1, i, j, clockwise):
    """Break a G2/G3 arc into short straight pieces. Returns list of (x, y) after the start."""
    cx, cy = x0 + i, y0 + j
    r = math.hypot(i, j)
    if r < 1e-6:
        return [(x1, y1)]
    a0 = math.atan2(y0 - cy, x0 - cx)
    a1 = math.atan2(y1 - cy, x1 - cx)
    if clockwise:
        sweep = a0 - a1
        if sweep <= 1e-9:
            sweep += 2.0 * math.pi
        sweep = -sweep
    else:
        sweep = a1 - a0
        if sweep <= 1e-9:
            sweep += 2.0 * math.pi
    n = int(min(180, max(1, math.ceil(abs(sweep) * r / 0.5), math.ceil(abs(sweep) / 0.35))))
    pts = []
    for k in range(1, n):
        a = a0 + sweep * k / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append((x1, y1))
    return pts


class _Path(object):
    __slots__ = ("kind", "segs", "chunks", "depth", "length", "e")

    def __init__(self, kind):
        self.kind = kind          # "inner" or "outer"
        self.segs = []            # (line_index, [(x, y), ...] polyline incl. start, length, e)
        self.chunks = []
        self.depth = 0
        self.length = 0.0
        self.e = 0.0


class _Chunk(object):
    __slots__ = ("first", "last", "lines", "length", "e", "samples", "dist", "depth", "on_grid", "poly")

    def __init__(self):
        self.first = 0            # first / last line index covered (inclusive)
        self.last = 0
        self.lines = []           # indices of the extruding lines
        self.length = 0.0
        self.e = 0.0
        self.samples = []         # [(x, y, distance to outer wall)]
        self.dist = None
        self.depth = 0
        self.on_grid = False
        self.poly = []


class _Layer(object):
    __slots__ = ("number", "lines", "recs", "paths", "grid", "cells", "z", "extruded",
                 "efac", "sfac", "has_outer")

    def __init__(self, number):
        self.number = number      # 0 = everything before the first layer
        self.lines = []
        self.recs = []
        self.paths = []
        self.grid = {}
        self.cells = {}
        self.z = None
        self.extruded = False
        self.efac = {}
        self.sfac = {}
        self.has_outer = False


def _grid_add(grid, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return
    seg = (x0, y0, dx, dy, 1.0 / l2)
    n = int(math.sqrt(l2) / (GRID * 0.25)) + 1
    last = None
    inv = 1.0 / GRID
    for k in range(n + 1):
        t = k / float(n)
        key = (int(math.floor((x0 + dx * t) * inv)), int(math.floor((y0 + dy * t) * inv)))
        if key != last:
            bucket = grid.get(key)
            if bucket is None:
                grid[key] = [seg]
            elif bucket[-1] is not seg:
                bucket.append(seg)
            last = key


def _make_rings(count):
    rings = [((0, 0),)]
    for r in range(1, count + 1):
        ring = []
        for ix in range(-r, r + 1):
            ring.append((ix, -r))
            ring.append((ix, r))
        for iy in range(-r + 1, r):
            ring.append((-r, iy))
            ring.append((r, iy))
        rings.append(tuple(ring))
    return rings


_RINGS = _make_rings(int(math.ceil(MAX_DIST / GRID)) + 1)


def _nearest(grid, x, y, max_dist=MAX_DIST):
    """Distance from (x, y) to the nearest outer-wall segment, or None if further than max_dist."""
    inv = 1.0 / GRID
    fx = x * inv
    fy = y * inv
    cx = int(math.floor(fx))
    cy = int(math.floor(fy))
    fx -= cx
    fy -= cy
    # distance from the point to the edge of its own cell: everything closer than
    # (rings searched + that) has certainly been looked at. 0.25 is slack for
    # segments that only clip the corner of a cell.
    margin = (min(fx, 1.0 - fx, fy, 1.0 - fy) - 0.25) * GRID
    best = 1e30
    rmax = min(len(_RINGS) - 1, int(math.ceil(max_dist * inv)) + 1)
    get = grid.get
    for r in range(0, rmax + 1):
        for ox, oy in _RINGS[r]:
            bucket = get((cx + ox, cy + oy))
            if bucket:
                for sx, sy, dx, dy, il2 in bucket:
                    px, py = x - sx, y - sy
                    t = (px * dx + py * dy) * il2
                    if t <= 0.0:
                        d2 = px * px + py * py
                    elif t >= 1.0:
                        qx, qy = px - dx, py - dy
                        d2 = qx * qx + qy * qy
                    else:
                        qx, qy = px - dx * t, py - dy * t
                        d2 = qx * qx + qy * qy
                    if d2 < best:
                        best = d2
        if best < 1e29:
            safe = r * GRID + margin
            if safe > 0 and best <= safe * safe:
                break
    if best > max_dist * max_dist:
        return None
    return math.sqrt(best)


def _wmedian(pairs):
    """Weighted median of [(value, weight)]."""
    if not pairs:
        return None
    pairs = sorted(pairs)
    total = sum(w for _, w in pairs)
    acc = 0.0
    for v, w in pairs:
        acc += w
        if acc >= total * 0.5:
            return v
    return pairs[-1][0]


def _median(values):
    values = sorted(values)
    n = len(values)
    if not n:
        return None
    return values[n // 2] if n % 2 else 0.5 * (values[n // 2 - 1] + values[n // 2])


def _along(poly, step):
    """Points every `step` mm along a polyline (including both ends)."""
    out = [poly[0]]
    for k in range(1, len(poly)):
        x0, y0 = poly[k - 1]
        x1, y1 = poly[k]
        d = math.hypot(x1 - x0, y1 - y0)
        n = int(d / step) + 1
        for q in range(1, n + 1):
            t = q / float(n)
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    return out


def _point_at(poly, target):
    """Point `target` mm along a polyline."""
    acc = 0.0
    for k in range(1, len(poly)):
        x0, y0 = poly[k - 1]
        x1, y1 = poly[k]
        d = math.hypot(x1 - x0, y1 - y0)
        if acc + d >= target and d > 0:
            t = (target - acc) / d
            return (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
        acc += d
    return poly[-1]


# --------------------------------------------------------------------------
# The engine
# --------------------------------------------------------------------------

class Engine(object):
    """Feed it G-code lines, get the same number of lines back."""

    def __init__(self, settings=None):
        self.s = (settings or Settings()).validate()
        self.stats = Stats()
        # reader state
        self._x = self._y = 0.0
        self._z = 0.0
        self._e = 0.0
        self._m_rel = None        # last M82 (False) / M83 (True), None if never seen
        self._last_rel = False    # whichever of G90/G91/M82/M83 came last
        self._xy_rel = False
        self._lineno = 0
        self._kind = None
        self._open = None
        self._last_z = None
        self._height = 0.0
        # wall spacing calibration (running)
        self._d1_hist = []
        self._sp_all = []
        self._sp_hist = []
        # writer state
        self._e_off = 0.0
        self._f_in = None
        self._f_out = None

    # ---- public -----------------------------------------------------------

    def process(self, lines):
        """Generator: yields one output line for every input line."""
        started = time.time()
        if not self.s.enabled or self.s.amplitude <= 0:
            for line in lines:
                yield line
            return
        prev = None
        cur = None
        for nxt in self._layers(lines):
            if cur is not None:
                self._decide(prev, cur, nxt)
                for out in self._emit(cur):
                    yield out
                if prev is not None:
                    prev.grid = prev.cells = prev.paths = None
                prev = cur
            cur = nxt
        if cur is not None:
            self._decide(prev, cur, None)
            for out in self._emit(cur):
                yield out
        if self._sp_all:
            self.stats.spacing = _median(self._sp_all)
        self.stats.seconds = time.time() - started

    # ---- stage 1: read one layer -------------------------------------------

    def _layers(self, lines):
        layer = _Layer(0)
        number = 0
        for line in lines:
            c0 = line[:1]
            if c0 == ";":
                if (line.startswith(";LAYER_CHANGE") or line.startswith("; CHANGE_LAYER")
                        or line.startswith(";LAYER:")):
                    if line.startswith(";LAYER:") or layer.extruded or layer.number == 0:
                        self._close_path(layer)
                        self._analyse(layer)
                        yield layer
                        number += 1
                        layer = _Layer(number)
            self._read_line(layer, line)
        self._close_path(layer)
        self._analyse(layer)
        yield layer

    def _close_path(self, layer):
        path = self._open
        if path is not None:
            self._open = None
            if path.segs:
                layer.paths.append(path)

    def _e_is_relative(self):
        """Is the E word on this line relative? Stops if firmwares would disagree."""
        sticky = self._xy_rel or bool(self._m_rel)
        last = self._last_rel
        if sticky == last:
            return sticky
        rule = self.s.e_mode_rule
        if rule == "sticky":
            return sticky
        if rule == "last":
            return last
        raise FlatLockError(
            "FlatLock left the G-code untouched: near line %d the file uses G90 or G91 after "
            "M82/M83 and then extrudes, and printer firmwares disagree about whether E is "
            "relative there. Put M83 (or M82, whichever your slicer uses) right after that "
            "G90 in your custom G-code and slice again." % self._lineno)

    def _read_line(self, layer, line):
        idx = len(layer.lines)
        layer.lines.append(line)
        self._lineno += 1
        recs = layer.recs
        s = line
        c0 = s[:1]
        if c0 in " \t":
            s = s.lstrip()
            c0 = s[:1]
        if c0 == ";":
            recs.append(None)
            if s[1:2] in "T F":
                m = _TYPE.match(s)
                if m:
                    name = m.group(1).lower()
                    kind = "inner" if name in INNER_NAMES else ("outer" if name in OUTER_NAMES else None)
                    if kind != self._kind or self._open is not None:
                        self._close_path(layer)
                    self._kind = kind
            if s.startswith(";HEIGHT:") or s.startswith("; LAYER_HEIGHT:"):
                try:
                    self._height = float(s.split(":", 1)[1])
                except ValueError:
                    pass
            return
        if c0 not in "GMTgmt":
            if c0 in "Nn" and s[1:2].isdigit():
                raise FlatLockError("FlatLock left the G-code untouched: line %d has a line number "
                                    "(N...), which it does not support." % self._lineno)
            recs.append(None)
            if c0 and c0 not in "\r\n":
                # macro or unknown command: be safe and end the current wall
                self._close_path(layer)
            return
        cut = _code_end(s)
        code = s if cut < 0 else s[:cut]
        m = _CMD.match(code)
        if not m:
            recs.append(None)
            self._close_path(layer)
            return
        letter = m.group(1).upper()
        num = int(m.group(2))
        if letter == "G" and num <= 3:
            words = {}
            for k, v in _WORD.findall(code[m.end():]):
                k = k.upper()
                if k in words and k in "EF":
                    # two E or F words (for example scientific notation "E1.2e-03"):
                    # guessing which one the printer uses is not safe
                    raise FlatLockError("FlatLock left the G-code untouched: it cannot read line %d "
                                        "(%s)." % (self._lineno, line.strip()[:60]))
                words[k] = v
            x0, y0 = self._x, self._y
            x1, y1 = x0, y0
            if "X" in words:
                x1 = (x0 + float(words["X"])) if self._xy_rel else float(words["X"])
            if "Y" in words:
                y1 = (y0 + float(words["Y"])) if self._xy_rel else float(words["Y"])
            if "Z" in words:
                self._z = (self._z + float(words["Z"])) if self._xy_rel else float(words["Z"])
            de = 0.0
            has_e = "E" in words
            e_rel = False
            if has_e:
                ev = float(words["E"])
                e_rel = self._e_is_relative()
                if e_rel:
                    de = ev
                    self._e += ev          # the printer's own counter moves too
                else:
                    de = ev - self._e
                    self._e = ev
            moved = (x1 != x0) or (y1 != y0)
            self._x, self._y = x1, y1
            fv = float(words["F"]) if "F" in words else None
            recs.append((has_e, not e_rel, fv, de, moved))
            if moved and de > 1e-9 and not self._xy_rel:
                layer.extruded = True
                if layer.z is None:
                    layer.z = self._z
                kind = self._kind
                if kind is None:
                    self._close_path(layer)
                    return
                path = self._open
                if path is None or path.kind != kind:
                    self._close_path(layer)
                    path = self._open = _Path(kind)
                if num >= 2 and ("I" in words or "J" in words):
                    pts = [(x0, y0)] + _arc_points(x0, y0, x1, y1, float(words.get("I", 0.0)),
                                                   float(words.get("J", 0.0)), num == 2)
                else:
                    pts = [(x0, y0), (x1, y1)]
                length = 0.0
                for k in range(1, len(pts)):
                    length += math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1])
                path.segs.append((idx, pts, length, de))
                path.length += length
                path.e += de
            elif moved or (has_e and de < -1e-9) or "Z" in words:
                # travel, wipe, retraction or Z move: the wall being drawn ends here
                self._close_path(layer)
            return
        recs.append(None)
        if letter == "G":
            if num == 92:
                words = dict((k.upper(), v) for k, v in _WORD.findall(code[m.end():]))
                if "E" in words:
                    self._e = float(words["E"])
                    recs[-1] = "R"
                elif not words:
                    self._e = 0.0
                    recs[-1] = "R"
                return
            if num == 90:
                self._xy_rel = False
                self._last_rel = False
            elif num == 91:
                self._xy_rel = True
                self._last_rel = True
            elif num == 28:
                self._x = self._y = 0.0
        elif letter == "M":
            if num == 82:
                self._m_rel = False
                self._last_rel = False
                return
            if num == 83:
                self._m_rel = True
                self._last_rel = True
                return
            if num in (73, 104, 105, 106, 107, 109, 117, 140, 141, 190, 201, 203, 204, 205, 220, 221, 900):
                return      # status / temperature / tuning: does not end a wall
        self._close_path(layer)

    # ---- stage 1b: work out which inner wall is which -----------------------

    def _analyse(self, layer):
        st = self.stats
        if layer.number > 0:
            st.layers += 1
        inner = [p for p in layer.paths if p.kind == "inner"]
        grid = layer.grid
        for p in layer.paths:
            if p.kind == "outer":
                for _idx, pts, _len, _e in p.segs:
                    for k in range(1, len(pts)):
                        _grid_add(grid, pts[k - 1][0], pts[k - 1][1], pts[k][0], pts[k][1])
        layer.has_outer = bool(grid)
        # layer height (only used for a sanity check on wall spacing)
        if layer.z is not None:
            if self._last_z is not None and 0.02 < layer.z - self._last_z < 1.5:
                self._height = layer.z - self._last_z
            elif self._height <= 0 and 0.02 < layer.z < 1.5:
                self._height = layer.z
            self._last_z = layer.z
        if not inner:
            return
        for p in inner:
            st.inner_mm += p.length
            self._chunk(p)
        if not layer.has_outer:
            for p in inner:
                st.skip("no outer wall nearby", p.length)
                p.chunks = []
            return
        pairs = []
        for p in inner:
            for c in p.chunks:
                ds = []
                samples = []
                # look near both ends and in between, so a piece that is only
                # partly on a slope is noticed
                n = int(max(2, min(16, math.ceil(c.length / SAMPLE))))
                for q in range(n):
                    x, y = _point_at(c.poly, c.length * (0.08 + 0.84 * q / (n - 1)))
                    d = _nearest(grid, x, y)
                    samples.append((x, y, d))
                    if d is not None:
                        ds.append(d)
                c.samples = samples
                if len(ds) == len(samples):
                    c.dist = _median(ds)
                    pairs.append((c.dist, c.length))
        d1, sp = self._calibrate(layer, inner, pairs)
        if not d1:
            for p in inner:
                st.skip("could not measure wall spacing", p.length)
                p.chunks = []
            return
        st.spacing = sp
        self._sp_all.append(sp)
        for p in inner:
            votes = {}
            for c in p.chunks:
                if c.dist is None:
                    continue
                k = 1 + int(round((c.dist - d1) / sp))
                if k < 1 or k > MAX_DEPTH:
                    continue
                c.depth = k
                c.on_grid = abs(c.dist - (d1 + (k - 1) * sp)) <= 0.3 * sp
                if c.on_grid:
                    votes[k] = votes.get(k, 0.0) + c.length
            if votes:
                p.depth = max(votes, key=lambda k: votes[k])
                if p.depth > st.max_depth:
                    st.max_depth = p.depth
                bit = 1 << p.depth
                cells = layer.cells
                for c in p.chunks:
                    if c.on_grid and c.depth == p.depth:
                        for pt in _along(c.poly, CELL):
                            key = (int(math.floor(pt[0] / CELL)), int(math.floor(pt[1] / CELL)))
                            cells[key] = cells.get(key, 0) | bit

    def _chunk(self, path):
        chunks = []
        cur = None
        for idx, pts, length, de in path.segs:
            if cur is None or cur.length >= CHUNK or (cur.length + length > 1.5 * CHUNK and cur.length > 0.5 * CHUNK):
                cur = _Chunk()
                cur.first = idx
                cur.poly = [pts[0]]
                chunks.append(cur)
            cur.lines.append(idx)
            cur.last = idx
            cur.length += length
            cur.e += de
            cur.poly.extend(pts[1:])
        # make each chunk own the non-extruding lines up to the next chunk
        for k in range(len(chunks) - 1):
            chunks[k].last = chunks[k + 1].first - 1
        path.chunks = [c for c in chunks if c.length > 1e-6]

    def _calibrate(self, layer, inner, pairs):
        """Find the distance from the outer wall to the first inner wall (d1) and the
        distance between inner walls (sp), from the geometry itself."""
        if not pairs:
            return None, None
        # A prior from the plastic used: cross-section / layer height = spacing
        # (true for both the Cura and the Slic3r bead models).
        prior = self.s.wall_spacing
        if prior <= 0 and self._height > 0:
            length = sum(p.length for p in inner)
            e = sum(p.e for p in inner)
            dia = self.s.filament_diameter if self.s.filament_diameter > 0 else 1.75
            if length > 0 and e > 0:
                prior = (e / length) * (math.pi * dia * dia / 4.0) / self._height
                if not 0.15 <= prior <= 2.0:
                    prior = 0.0
        ds = sorted(pairs)
        total = sum(w for _, w in ds)
        d1 = None
        if prior > 0:
            near = [(d, w) for d, w in ds if 0.6 * prior <= d <= 1.4 * prior]
            if near and sum(w for _, w in near) >= 0.1 * total:
                d1 = _wmedian(near)
        if d1 is None:
            # no usable prior: the first inner wall is the closest sizeable group
            acc = 0.0
            lo = None
            for d, w in ds:
                acc += w
                if acc >= 0.05 * total:
                    lo = d
                    break
            if lo is None or lo < 0.1:
                return None, None
            d1 = _wmedian([(d, w) for d, w in ds if 0.8 * lo <= d <= 1.25 * lo])
            # the plastic-based guess did not match what is on the bed (for example
            # 2.85 mm filament): trust the geometry
            prior = d1
        nxt = [(d - d1, w) for d, w in ds if d1 + 0.6 * prior <= d <= d1 + 1.4 * prior]
        sp = _wmedian(nxt) if nxt and sum(w for _, w in nxt) >= 0.05 * total else None
        self._d1_hist.append(d1)
        if sp:
            self._sp_hist.append(sp)
        del self._d1_hist[:-15]
        del self._sp_hist[:-15]
        d1 = _median(self._d1_hist)
        sp = _median(self._sp_hist) if self._sp_hist else (self.s.wall_spacing or d1)
        return d1, sp

    # ---- stage 2: decide what to change, knowing the layers below and above --

    def _decide(self, prev, cur, nxt):
        st = self.stats
        s = self.s
        inner = [p for p in (cur.paths or ()) if p.kind == "inner"]
        if not inner:
            return
        for p in inner:
            st.e_before += p.e
            st.e_after += p.e
        if cur.number < s.start_layer or prev is None or nxt is None or cur.number == 0:
            for p in inner:
                st.skip("first or last layer", sum(c.length for c in p.chunks))
            return
        tol = s.vertical_tolerance * (st.spacing or 0.4)
        # Pass 1: which pieces pass every check on their own?
        candidates = []
        marks = {}                    # cell -> bits of the wall depths that will change
        inv = 1.0 / CELL
        for p in inner:
            k = p.depth
            if not k:
                st.skip("irregular wall", sum(c.length for c in p.chunks))
                continue
            amp = s.amplitude * (s.first_wall_scale if k == 1 else 1.0)
            if amp <= 1e-6:
                st.skip("next to the outer wall (surface protection)", sum(c.length for c in p.chunks))
                continue
            sign = 1.0 if (k + cur.number) % 2 == 0 else -1.0
            bit = 1 << k
            for c in p.chunks:
                if not c.on_grid or c.depth != k:
                    st.skip("irregular wall", c.length)
                    continue
                reason = None
                for other, why in ((prev, "nothing matching below"), (nxt, "nothing matching above")):
                    if not other.has_outer or not self._near(other.cells, c.samples, bit):
                        reason = why
                        break
                    for x, y, d in c.samples:
                        od = _nearest(other.grid, x, y, d + 2.0 * tol)
                        if od is None or abs(od - d) > tol:
                            reason = "sloped wall"
                            break
                    if reason:
                        break
                if reason:
                    st.skip(reason, c.length)
                    continue
                candidates.append((c, k, sign, 1.0 + sign * amp))
                for x, y in _along(c.poly, CELL):
                    key = (int(math.floor(x * inv)), int(math.floor(y * inv)))
                    marks[key] = marks.get(key, 0) | bit
        # Pass 2: a piece is only changed if the wall right beside it is changed too,
        # so a fat line always has a thin neighbour to make room for it.
        changed = False
        for c, k, sign, factor in candidates:
            partner = (1 << (k + 1)) | ((1 << (k - 1)) if k > 1 else 0)
            if not self._near(marks, c.samples, partner):
                st.skip("no second inner wall beside it", c.length)
                continue
            for idx in c.lines:
                cur.efac[idx] = factor
            if sign > 0:
                st.fat_mm += c.length
                if s.slow_fat:
                    sf = 1.0 / factor
                    for idx in range(c.first, c.last + 1):
                        cur.sfac[idx] = sf
            else:
                st.thin_mm += c.length
            st.e_after += c.e * (factor - 1.0)
            changed = True
        if changed:
            st.layers_changed += 1

    @staticmethod
    def _near(cells, samples, mask):
        inv = 1.0 / CELL
        get = cells.get
        span = (-1, 0, 1)
        for x, y, _d in samples:
            cx = int(math.floor(x * inv))
            cy = int(math.floor(y * inv))
            hit = False
            for ox in span:
                ix = cx + ox
                for oy in span:
                    iy = cy + oy
                    if get((ix, iy), 0) & mask:
                        hit = True
                        break
                if hit:
                    break
            if not hit:
                return False
        return True

    # ---- stage 3: write the layer ------------------------------------------

    def _emit(self, layer):
        efac = layer.efac
        sfac = layer.sfac
        lines = layer.lines
        recs = layer.recs
        st = self.stats
        for idx in range(len(lines)):
            rec = recs[idx]
            line = lines[idx]
            if rec is None:
                yield line
                continue
            if rec == "R":
                self._e_off = 0.0
                yield line
                continue
            has_e, e_abs, fv, de, moved = rec
            new_e = None
            new_f = None
            append_f = None
            factor = efac.get(idx)
            if has_e and (factor is not None or (e_abs and self._e_off != 0.0)):
                new_e = (factor, e_abs)
            # feed rate
            sf = sfac.get(idx, 1.0)
            if has_e and not moved:
                sf = 1.0              # a retraction or prime inside a wall keeps its own speed
            if fv is not None:
                self._f_in = fv
                want = fv * sf
                if abs(want - fv) > 0.5:
                    new_f = want
                self._f_out = want
            elif self._f_in is not None:
                want = self._f_in * sf
                if self._f_out is not None and abs(want - self._f_out) > 0.5:
                    append_f = want
                    self._f_out = want
            if new_e is None and new_f is None and append_f is None:
                yield line
                continue
            semi = _code_end(line)
            if semi < 0:
                body = line.rstrip("\r\n")
                tail = line[len(body):]
            else:
                body = line[:semi]
                tail = line[semi:]
            if new_e is not None:
                m = _E_TOK.search(body)
                if m:
                    old = float(m.group(3))
                    if e_abs:
                        # absolute E: every later value is shifted by what has been
                        # added or removed so far (until the slicer's next G92 E0)
                        if factor is not None and de > 0:
                            self._e_off += de * (factor - 1.0)
                        val = old + self._e_off
                    else:
                        val = old * factor if (factor is not None and old > 0) else old
                    body = body[:m.start(3)] + _fmt_e(m.group(3), val) + body[m.end(3):]
            if new_f is not None:
                m = _F_TOK.search(body)
                if m:
                    body = body[:m.start(3)] + _fmt_f(new_f) + body[m.end(3):]
            if append_f is not None:
                stripped = body.rstrip()
                pad = body[len(stripped):]
                if semi < 0:
                    body = stripped + " F" + _fmt_f(append_f) + pad
                else:
                    body = stripped + " F" + _fmt_f(append_f) + (pad if pad else " ")
            st.lines_changed += 1
            yield body + tail


# --------------------------------------------------------------------------
# Whole files, lists of chunks (Cura) and the command line
# --------------------------------------------------------------------------

class FlatLockError(Exception):
    """Something the user needs to know about; the G-code file is left untouched."""


def _data_dir():
    """Where flatlock.ini and flatlock.log live: next to an installed copy of this
    file, otherwise ~/.flatlock."""
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.isfile(os.path.join(here, "flatlock.ini")):
        return here
    return os.environ.get("FLATLOCK_HOME") or os.path.join(os.path.expanduser("~"), ".flatlock")


def load_settings(path=None, settings=None):
    """Read flatlock.ini (key = value lines). Missing file = defaults."""
    settings = settings or Settings()
    candidates = [path] if path else [
        os.environ.get("FLATLOCK_CONFIG"),
        os.path.join(_data_dir(), "flatlock.ini"),
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            with open(cand, "r", encoding="utf-8", errors="replace") as fh:
                for raw in fh:
                    line = raw.split("#", 1)[0].strip()
                    if "=" not in line or line.startswith("["):
                        continue
                    key, value = [t.strip().lower() for t in line.split("=", 1)]
                    try:
                        if key == "enabled":
                            settings.enabled = value in ("1", "true", "yes", "on")
                        elif key == "amplitude":
                            settings.amplitude = float(value.rstrip("%")) / 100.0
                        elif key == "surface_protection":
                            settings.first_wall_scale = SURFACE_PRESETS[value]
                        elif key == "slow_fat_beads":
                            settings.slow_fat = value in ("1", "true", "yes", "on")
                        elif key == "start_layer":
                            settings.start_layer = int(value)
                    except (ValueError, KeyError):
                        raise FlatLockError("FlatLock: bad value for '%s' in %s" % (key, cand))
            break
    return settings.validate()


SANITY_LIMIT = 0.06


def _sanity(stats):
    """Fat and thin walls should cancel out. If they do not, something about the file
    was misread, and it is safer to leave it alone."""
    if abs(stats.net_change) > SANITY_LIMIT:
        raise FlatLockError(
            "FlatLock stopped and left the G-code untouched: the plastic on the inner walls "
            "would have changed by %+.1f%%, which should never happen. Please report this "
            "file at https://github.com/The-Dorkknight/lokwalls/issues" % (100.0 * stats.net_change))


def process_chunks(chunks, settings=None):
    """Cura hands G-code over as a list of text chunks (one per layer).
    Returns (new list with the same number of chunks, Stats)."""
    lines = []
    counts = []
    for chunk in chunks:
        parts = chunk.splitlines(True)
        counts.append(len(parts))
        lines.extend(parts)
    engine = Engine(settings)
    for chunk in chunks[-3:]:
        if MARKER in chunk:
            engine.stats.already = True
            return list(chunks), engine.stats
        if any(mark in chunk for mark in SIBLING_MARKERS):
            engine.stats.already = engine.stats.sibling = True
            return list(chunks), engine.stats
    out = list(engine.process(lines))
    if len(out) != len(lines):
        raise FlatLockError("FlatLock: internal error, line count changed")
    _sanity(engine.stats)
    result = []
    pos = 0
    for n in counts:
        result.append("".join(out[pos:pos + n]))
        pos += n
    if result and engine.stats.changed_mm:
        tail = result[-1]
        nl = "" if (not tail or tail.endswith("\n")) else "\n"
        result[-1] = tail + nl + "\n".join(engine.stats.summary_lines(engine.s)) + "\n"
    return result, engine.stats


def _read_tail(path, size=400000):
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        end = fh.tell()
        fh.seek(max(0, end - size))
        return fh.read().decode("utf-8", "replace")


def process_file(path, out_path=None, settings=None):
    """Process a G-code file in place (or into out_path). Returns Stats."""
    settings = (settings or Settings()).validate()
    with open(path, "rb") as fh:
        head = fh.read(4)
    if head == b"GCDE":
        raise FlatLockError(
            "FlatLock cannot read binary G-code (.bgcode). In PrusaSlicer open "
            "Configuration > Preferences > Other and switch off binary G-code (or untick "
            "'Supports binary G-code' in Printer Settings > General), then slice again.")
    tail = _read_tail(path)
    engine = Engine(settings)
    if MARKER in tail:
        engine.stats.already = True
        return engine.stats
    if any(mark in tail for mark in SIBLING_MARKERS):
        engine.stats.already = engine.stats.sibling = True
        return engine.stats
    # Slicers note their settings at the end of the file (Bambu-style files: at the start).
    with open(path, "rb") as fh:
        notes = fh.read(300000).decode("utf-8", "replace") + "\n" + tail
    if settings.e_mode_rule == "auto":
        m = re.search(r"^; ?gcode_flavor\s*=\s*(\S+)", notes, re.M)
        if m:
            settings.e_mode_rule = "last" if m.group(1).lower() == "marlin2" else "sticky"
    if settings.filament_diameter <= 0:
        m = re.search(r"^; ?filament_diameter\s*=\s*([\d.]+)", notes, re.M)
        if m:
            try:
                settings.filament_diameter = float(m.group(1))
            except ValueError:
                pass
    target = out_path or path
    tmp = target + ".flatlock.tmp"
    newline = "\n"
    try:
        with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as src, \
                open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="") as dst:
            last = ""
            for line in engine.process(src):
                dst.write(line)
                last = line
            _sanity(engine.stats)
            if last.endswith("\r\n"):
                newline = "\r\n"
            if engine.stats.changed_mm:
                if last and not last.endswith("\n"):
                    dst.write(newline)
                for text in engine.stats.summary_lines(settings):
                    dst.write(text + newline)
        if engine.stats.changed_mm or out_path:
            os.replace(tmp, target)
        else:
            os.remove(tmp)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return engine.stats


def _log(message):
    try:
        folder = _data_dir()
        if not os.path.isdir(folder):
            return
        path = os.path.join(folder, "flatlock.log")
        if os.path.isfile(path) and os.path.getsize(path) > 200000:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except OSError:
        pass


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(
        prog="flatlock",
        description="FlatLock %s (WORK IN PROGRESS) - flat interlocking walls. "
                    "Give it a G-code file; it is changed in place." % __version__)
    parser.add_argument("gcode", nargs="?", help="G-code file from Cura, PrusaSlicer or OrcaSlicer")
    parser.add_argument("-o", "--output", help="write here instead of changing the file in place")
    parser.add_argument("--amplitude", type=float, help="how fat/thin, in percent (default 25)")
    parser.add_argument("--surface", choices=sorted(SURFACE_PRESETS),
                        help="surface protection: off, balanced (default) or max")
    parser.add_argument("--no-slow", action="store_true", help="do not slow down fat beads")
    parser.add_argument("--start-layer", type=int, help="first layer that may be changed (default 2)")
    parser.add_argument("--config", help="path to flatlock.ini")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--version", action="version",
                        version="FlatLock %s (Built %s) WORK IN PROGRESS" % (__version__, __build_date__))
    args = parser.parse_args(argv)
    if not args.gcode:
        parser.print_help()
        return 2
    try:
        settings = load_settings(args.config)
        if args.amplitude is not None:
            settings.amplitude = args.amplitude / 100.0
        if args.surface:
            settings.first_wall_scale = SURFACE_PRESETS[args.surface]
        if args.no_slow:
            settings.slow_fat = False
        if args.start_layer:
            settings.start_layer = args.start_layer
        settings.validate()
        if not settings.enabled:
            _log("%s: switched off in flatlock.ini, nothing changed" % args.gcode)
            if not args.quiet:
                print("FlatLock is switched off in flatlock.ini; nothing changed.")
            return 0
        stats = process_file(args.gcode, args.output, settings)
    except FlatLockError as exc:
        sys.stderr.write("%s\n" % exc)
        _log("%s: ERROR %s" % (args.gcode, exc))
        return 1
    except Exception as exc:       # the slicer shows this text to the user
        import traceback
        sys.stderr.write("FlatLock failed and left the G-code untouched: %r\n" % (exc,))
        traceback.print_exc()
        _log("%s: CRASH %r" % (args.gcode, exc))
        return 1
    message = stats.human() + " (%.1f s)" % stats.seconds
    _log("%s: %s" % (os.environ.get("SLIC3R_PP_OUTPUT_NAME") or args.gcode, message))
    if not args.quiet:
        print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
