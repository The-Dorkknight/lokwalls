#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
# NOT OFFERED FOR USE IN THE UNITED STATES. Read PATENTS.md before using it.
"""Shift-LoK engine: half-layer staggered walls ("brick layers") for sliced G-code.

Shift-LoK reads G-code that Cura, PrusaSlicer or OrcaSlicer has already
produced and changes the *inner* walls only: every other inner wall is printed
half a layer higher than its neighbours, so the walls overlap like bricks
instead of stacking like a deck of cards.

For every layer it does three things:

  1. Raised walls are taken out of their normal place and printed at the very
     end of the layer, half a layer higher. They have to come last: a nozzle
     cannot print beside a bead that already stands taller.
  2. The first raised bead of a wall gets 1.5 times the plastic (it has to fill
     one and a half layers), printed slower so the hot end is not asked for more.
  3. The last bead of a raised wall gets half the plastic and is printed at the
     normal height, so the top of the wall ends flat.

What it never does:
  * touch the outer wall, infill, supports, bridges or overhangs,
  * raise a wall that does not have the same wall straight below and straight
    above it (sloped walls, the first and last layer of a wall),
  * lower the nozzle below the height the slicer chose.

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

__version__ = "0.2.0-wip"
__build_date__ = "2026-10-13 13:00"

MARKER = "; Shift-LoK"
# G-code already changed by the sister project is left alone: the two were never
# tested on top of each other.
SIBLING_MARKERS = ("; FlatLock",)

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

WALL_CHOICES = ("odd", "even")


class Settings(object):
    """Everything the user can change."""

    def __init__(self):
        self.enabled = True
        # Which inner walls are raised, counting inwards from the outer wall
        # (the outer wall is wall 0 and is never touched):
        #   "odd":  walls 1, 3, 5 ...  (the wall right behind the surface is raised)
        #   "even": walls 2, 4, 6 ...  (the wall behind the surface stays flat;
        #                               needs at least 3 walls to do anything)
        self.raise_walls = "odd"
        # Print the thick first bead of a raised wall slower, so the hot end
        # is not asked for more plastic per second than the slicer planned.
        self.slow_thick = True
        # First layer (1-based) that may be changed.
        self.start_layer = 2
        # How far a wall may move sideways between two layers, in wall
        # spacings, before it counts as "sloped" and is left alone.
        self.vertical_tolerance = 0.25
        # Stretches of raised wall shorter than this (mm) are not worth the trip.
        self.min_run = 3.0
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
        if self.raise_walls not in WALL_CHOICES:
            self.raise_walls = "odd"
        self.start_layer = max(2, int(self.start_layer))
        self.vertical_tolerance = max(0.05, min(0.4, float(self.vertical_tolerance)))
        self.min_run = max(0.5, min(50.0, float(self.min_run)))
        return self

    def describe(self):
        return ("raised walls %s, slow thick beads %s, from layer %d"
                % ("1, 3, 5.." if self.raise_walls == "odd" else "2, 4, 6..",
                   "on" if self.slow_thick else "off", self.start_layer))


class Stats(object):
    def __init__(self):
        self.layers = 0
        self.layers_changed = 0
        self.inner_mm = 0.0
        self.raised_mm = 0.0      # inner wall printed half a layer higher
        self.start_mm = 0.0       # ... of which first beads (1.5 x)
        self.cap_mm = 0.0         # half beads that finish a raised wall
        self.runs = 0             # separate stretches of raised wall
        self.e_before = 0.0       # filament pushed on inner walls, before
        self.e_after = 0.0        # ... and after
        self.max_depth = 0
        self.spacing = 0.0
        self.skipped = {}          # reason -> mm of inner wall left alone
        self.seconds = 0.0
        self.already = False
        self.sibling = False      # already processed by FlatLock
        self.moved_out = 0.0      # mm taken out of the normal order (self-check)
        self.moved_in = 0.0       # mm printed again at the end of the layer

    def skip(self, reason, mm):
        if mm > 0:
            self.skipped[reason] = self.skipped.get(reason, 0.0) + mm

    @property
    def changed_mm(self):
        return self.raised_mm + self.cap_mm

    @property
    def net_change(self):
        """Change in plastic on inner walls, as a fraction (thick first beads and
        half last beads should cancel)."""
        return ((self.e_after - self.e_before) / self.e_before) if self.e_before else 0.0

    def summary_lines(self, settings):
        pct = 100.0 * self.raised_mm / self.inner_mm if self.inner_mm else 0.0
        net = (100.0 * (self.e_after - self.e_before) / self.e_before) if self.e_before else 0.0
        out = [
            "%s %s applied (%s)" % (MARKER, __version__, settings.describe()),
            "; shiftlok_layers_changed = %d of %d" % (self.layers_changed, self.layers),
            "; shiftlok_inner_wall_m = %.2f" % (self.inner_mm / 1000.0),
            "; shiftlok_raised_m = %.2f (%.0f%% of inner wall, in %d stretches)"
            % (self.raised_mm / 1000.0, pct, self.runs),
            "; shiftlok_thick_first_beads_m = %.2f, half_last_beads_m = %.2f"
            % (self.start_mm / 1000.0, self.cap_mm / 1000.0),
            "; shiftlok_inner_wall_plastic_change = %+.2f%%" % net,
            "; shiftlok_wall_spacing_mm = %.3f, deepest wall = %d" % (self.spacing, self.max_depth),
        ]
        for reason in sorted(self.skipped):
            out.append("; shiftlok_left_alone_m[%s] = %.2f" % (reason, self.skipped[reason] / 1000.0))
        return out

    def human(self):
        if self.sibling:
            return ("Shift-LoK: this G-code was already changed by FlatLock, so it was left as it is. "
                    "Use one of the two, not both.")
        if self.already:
            return "Shift-LoK: this G-code was already processed, left as it is."
        if not self.inner_mm:
            return "Shift-LoK: no inner walls found, nothing changed."
        if not self.raised_mm:
            return ("Shift-LoK: found %.1f m of inner wall but none of it qualified "
                    "(it needs an inner wall with the same wall straight below and above). "
                    "Nothing changed." % (self.inner_mm / 1000.0))
        pct = 100.0 * self.raised_mm / self.inner_mm
        return ("Shift-LoK: raised %.1f m of %.1f m inner wall (%.0f%%) by half a layer on %d of %d layers."
                % (self.raised_mm / 1000.0, self.inner_mm / 1000.0, pct,
                   self.layers_changed, self.layers))


# --------------------------------------------------------------------------
# G-code reading helpers
# --------------------------------------------------------------------------

_CMD = re.compile(r"\s*([GMT])0*(\d+)(?![\d.])", re.I)
_WORD = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
_TYPE = re.compile(r"^;\s*(?:TYPE|FEATURE)\s*:\s*(.*?)\s*$", re.I)
_E_TOK = re.compile(r"(?<![A-Za-z])([Ee])(\s*)([-+]?(?:\d+\.?\d*|\.\d+))")
_F_TOK = re.compile(r"(?<![A-Za-z])([Ff])(\s*)([-+]?(?:\d+\.?\d*|\.\d+))")
_OBJ_NAME = re.compile(r"NAME\s*=\s*(\S+)", re.I)
_PARAM = re.compile(r"([A-Za-z_]+)\s*=")
TUNE_M = (204, 205, 566, 900)      # acceleration, jerk, (RepRapFirmware jerk), linear advance

INNER_NAMES = frozenset(["perimeter", "inner wall", "wall-inner", "internal perimeter"])
OUTER_NAMES = frozenset(["external perimeter", "outer wall", "wall-outer"])

GRID = 1.0        # mm, cell size of the search grids
CHUNK = 4.0       # mm, inner walls are judged in pieces about this long
SAMPLE = 1.5      # mm, how often each piece is measured against the outer wall
STEP = 0.5        # mm, how finely a wall is checked against the layers below and above
MIN_PIECE = 0.05  # mm, a wall move is never cut into pieces shorter than this
MAX_DIST = 6.0    # mm, inner walls further than this from any outer wall are ignored
MAX_DEPTH = 14
RETRACT_OVER = 1.5  # mm, travel between raised stretches longer than this retracts
DEFAULT_TRAVEL = 6000.0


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


def _num(value, decimals=3):
    """A coordinate for a new G-code line: fixed decimals, no '-0.000'."""
    text = "%.*f" % (decimals, value)
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return text


def _arc_geometry(x0, y0, x1, y1, i, j, clockwise):
    """(centre x, centre y, radius, start angle, signed sweep) of a G2/G3 arc."""
    cx, cy = x0 + i, y0 + j
    r = math.hypot(i, j)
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
    return cx, cy, r, a0, sweep


def _arc_poly(arc, t0, t1, x_end=None, y_end=None):
    """Short straight pieces along part of an arc. Returns [(x, y), ...] incl. both ends."""
    cx, cy, r, a0, sweep = arc
    span = abs(sweep) * (t1 - t0)
    n = int(min(180, max(1, math.ceil(span * r / 0.5), math.ceil(span / 0.35))))
    pts = []
    for k in range(n + 1):
        a = a0 + sweep * (t0 + (t1 - t0) * k / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    if x_end is not None:
        pts[-1] = (x_end, y_end)
    return pts


class _Seg(object):
    """One extruding wall move (one G-code line)."""
    __slots__ = ("idx", "x0", "y0", "x1", "y1", "arc", "pts", "length", "e", "z", "feed",
                 "e_abs", "tool", "obj", "atomic", "chunk", "pieces", "tune")

    def point(self, t):
        if self.arc is None:
            return (self.x0 + (self.x1 - self.x0) * t, self.y0 + (self.y1 - self.y0) * t)
        cx, cy, r, a0, sweep = self.arc
        a = a0 + sweep * t
        return (cx + r * math.cos(a), cy + r * math.sin(a))

    def poly(self, t0, t1):
        if self.arc is None:
            return [self.point(t0), self.point(t1)]
        return _arc_poly(self.arc, t0, t1)


class _Path(object):
    __slots__ = ("kind", "segs", "chunks", "depth", "length", "e")

    def __init__(self, kind):
        self.kind = kind          # "inner" or "outer"
        self.segs = []
        self.chunks = []
        self.depth = 0
        self.length = 0.0
        self.e = 0.0


class _Chunk(object):
    __slots__ = ("length", "e", "samples", "dist", "depth", "on_grid", "poly")

    def __init__(self):
        self.length = 0.0
        self.e = 0.0
        self.samples = []         # [(x, y, distance to outer wall)]
        self.dist = None
        self.depth = 0
        self.on_grid = False
        self.poly = []


class _End(object):
    """What the printer is doing at the end of a layer, as the slicer left it."""
    __slots__ = ("x", "y", "z", "e", "f", "ret", "fwret", "ret_kind", "tool", "obj", "ret_typ",
                 "ret_f", "unret_f", "f_travel", "f_z", "g0", "typeline", "curtype", "tune")


class _Layer(object):
    __slots__ = ("number", "lines", "recs", "paths", "grid", "wgrid", "z", "extruded",
                 "has_outer", "rel", "end", "rgrid", "off", "runs", "segmap", "efac",
                 "zhist", "zhigh", "zlow")

    def __init__(self, number):
        self.number = number      # 0 = everything before the first layer
        self.lines = []
        self.recs = []
        self.paths = []
        self.grid = {}            # outer-wall segments
        self.wgrid = {}           # wall depth -> grid of regular inner-wall segments
        self.z = None             # the height most of this layer is printed at
        self.zhist = {}           # height -> mm printed at it
        self.zhigh = None         # highest height anything is printed at
        self.zlow = None          # lowest Z any line of this layer asks for
        self.extruded = False
        self.has_outer = False
        self.rel = False          # relative moves or an E-mode switch inside this layer
        self.end = None
        self.rgrid = None         # raised inner-wall segments (after deciding)
        self.off = 0.0            # how much higher they are (mm)
        self.runs = []
        self.segmap = {}
        self.efac = {}


class _Run(object):
    """One stretch of raised wall, printed in one go at the end of the layer."""
    __slots__ = ("pieces", "obj", "tune", "length")

    def __init__(self, obj, tune):
        self.pieces = []          # (seg, t0, t1, factor)
        self.obj = obj
        self.tune = tune
        self.length = 0.0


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
    """Distance from (x, y) to the nearest segment in the grid, or None if further than max_dist."""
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


def _within(grid, x, y, tol):
    """Is (x, y) within `tol` (well under one grid cell) of a segment in the grid?"""
    inv = 1.0 / GRID
    cx = int(math.floor(x * inv))
    cy = int(math.floor(y * inv))
    get = grid.get
    t2 = tol * tol
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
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
                    if d2 <= t2:
                        return True
    return False


def _beside(grid, x, y, tol, slack=0.1):
    """Is (x, y) within `tol` sideways of a segment in the grid, without counting the
    round ends of the segments (only `slack` mm past them)?"""
    inv = 1.0 / GRID
    cx = int(math.floor(x * inv))
    cy = int(math.floor(y * inv))
    get = grid.get
    t2 = tol * tol
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            bucket = get((cx + ox, cy + oy))
            if bucket:
                for sx, sy, dx, dy, il2 in bucket:
                    px, py = x - sx, y - sy
                    t = (px * dx + py * dy) * il2
                    extra = slack * math.sqrt(il2)
                    if -extra <= t <= 1.0 + extra:
                        qx, qy = px - dx * t, py - dy * t
                        if qx * qx + qy * qy <= t2:
                            return True
    return False


def _flip(test, a, b, at_a, rounds=4):
    """test(a) == at_a and test(b) != at_a: narrow down where it changes. Returns (a, b)."""
    for _ in range(rounds):
        m = 0.5 * (a + b)
        if test(m) == at_a:
            a = m
        else:
            b = m
    return a, b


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
    """Feed it G-code lines; it gives back one piece of text for every input
    line. A piece can be the line itself, a changed line, nothing at all (the
    line moved to the end of its layer) or several lines."""

    def __init__(self, settings=None):
        self.s = (settings or Settings()).validate()
        self.stats = Stats()
        # reader state
        self._x = self._y = 0.0
        self._z = 0.0
        self._e = 0.0
        self._f = None            # feed rate in force
        self._m_rel = None        # last M82 (False) / M83 (True), None if never seen
        self._last_rel = False    # whichever of G90/G91/M82/M83 came last
        self._xy_rel = False
        self._lineno = 0
        self._kind = None
        self._typeline = None     # the slicer's own ";TYPE:" line for inner walls
        self._curtype = None      # the ";TYPE:" line in force right now
        self._open = None
        self._last_z = None
        self._height = 0.0
        self._tool = 0
        self._obj = None          # object being printed, for "cancel object" markers
        self._ret = 0.0           # how far the filament is pulled back right now
        self._fwret = False       # firmware retraction (G10) in force
        self._ret_kind = None     # how the file retracted last: "e" (E move) or "fw" (G10)
        self._f_z = None          # feed rate the file uses for plain Z moves
        self._tune = {}           # acceleration / jerk / pressure-advance lines in force
        self._ret_peaks = []
        self._ret_f = None
        self._unret_f = None
        self._f_travel = None
        self._g0 = False
        # wall spacing calibration (running)
        self._d1_hist = []
        self._sp_all = []
        self._sp_hist = []
        # writer state
        self._e_off = 0.0         # what has been added to / taken from absolute E so far
        self._f_in = None         # feed rate the slicer believes is in force
        self._f_out = None        # feed rate really in force in the output
        self._ex = self._ey = 0.0  # where the slicer believes the nozzle is
        self._astray = False      # the nozzle is somewhere else (a wall was taken out)
        self._ax = self._ay = 0.0  # ... namely here
        self._oret = 0.0          # how far the slicer believes the filament is pulled back
        self._ofw = False         # ... and whether it believes G10 is in force
        self._eo = 0.0            # the slicer's absolute E after the last line written
        self._e_abs = False       # was that E absolute?
        self._held = None         # an un-retract not written yet: [e_abs, mm left, feed]

    # ---- public -----------------------------------------------------------

    def process(self, lines):
        """Generator: yields one piece of output text for every input line."""
        started = time.time()
        if not self.s.enabled:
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
                    prev.grid = prev.wgrid = prev.paths = prev.rgrid = None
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
                    # (a file can carry two kinds of marker per layer: only the first counts)
                    if layer.extruded or layer.number == 0:
                        self._close_layer(layer)
                        yield layer
                        number += 1
                        layer = _Layer(number)
            self._read_line(layer, line)
        self._close_layer(layer)
        yield layer

    def _close_layer(self, layer):
        self._close_path(layer)
        end = layer.end = _End()
        end.x, end.y, end.z, end.e, end.f = self._x, self._y, self._z, self._e, self._f
        end.ret, end.fwret, end.tool, end.obj = self._ret, self._fwret, self._tool, self._obj
        end.ret_kind, end.f_z, end.tune = self._ret_kind, self._f_z, self._tune
        if layer.zhist:
            layer.z = max(layer.zhist, key=lambda z: layer.zhist[z])
        end.ret_typ = _median(self._ret_peaks) or 0.0
        end.ret_f, end.unret_f = self._ret_f, self._unret_f
        end.f_travel, end.g0, end.typeline = self._f_travel, self._g0, self._typeline
        end.curtype = self._curtype
        self._analyse(layer)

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
        raise ShiftLokError(
            "Shift-LoK left the G-code untouched: near line %d the file uses G90 or G91 after "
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
                    self._curtype = s.rstrip("\r\n")
                    if kind == "inner":
                        self._typeline = self._curtype
            if s.startswith(";HEIGHT:") or s.startswith("; LAYER_HEIGHT:"):
                try:
                    self._height = float(s.split(":", 1)[1])
                except ValueError:
                    pass
            return
        if c0 not in "GMTgmt":
            if c0 in "Nn" and s[1:2].isdigit():
                raise ShiftLokError("Shift-LoK left the G-code untouched: line %d has a line number "
                                    "(N...), which it does not support." % self._lineno)
            recs.append(None)
            if c0 and c0 not in "\r\n":
                # macro or unknown command: be safe and end the current wall
                self._close_path(layer)
                up = s[:22].upper()
                if up.startswith("EXCLUDE_OBJECT_START"):
                    m = _OBJ_NAME.search(s)
                    self._obj = ("k", m.group(1)) if m else None
                elif up.startswith("EXCLUDE_OBJECT_END"):
                    self._obj = None
                elif up.startswith("SET_VELOCITY_LIMIT") or up.startswith("SET_PRESSURE_ADVANCE"):
                    text = s.rstrip("\r\n")
                    names = sorted(n.upper() for n in _PARAM.findall(text.split(";", 1)[0]))
                    self._tune = dict(self._tune)
                    self._tune[text.split(None, 1)[0].upper() + ":" + ",".join(names)] = text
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
                    raise ShiftLokError("Shift-LoK left the G-code untouched: it cannot read line %d "
                                        "(%s)." % (self._lineno, line.strip()[:60]))
                words[k] = v
            x0, y0 = self._x, self._y
            x1, y1 = x0, y0
            nxy = 0
            if "X" in words:
                x1 = (x0 + float(words["X"])) if self._xy_rel else float(words["X"])
                nxy += 1
            if "Y" in words:
                y1 = (y0 + float(words["Y"])) if self._xy_rel else float(words["Y"])
                nxy += 1
            has_z = "Z" in words
            if has_z:
                self._z = (self._z + float(words["Z"])) if self._xy_rel else float(words["Z"])
                if layer.zlow is None or self._z < layer.zlow:
                    layer.zlow = self._z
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
            if fv is not None and fv > 0:
                self._f = fv
            recs.append((has_e, not e_rel, fv, de, moved, nxy, num, x1, y1, has_z, self._e))
            # how far is the filament pulled back?
            if has_e:
                if de < -1e-9:
                    self._ret -= de
                    self._ret_kind = "e"
                    if not moved and self._f:
                        self._ret_f = self._f
                elif de > 1e-9 and self._ret > 0.0:
                    if not moved:
                        self._ret_peaks.append(self._ret)
                        del self._ret_peaks[:-15]
                        if self._f:
                            self._unret_f = self._f
                    self._ret = self._ret - de
                    if self._ret < 1e-6:
                        self._ret = 0.0
            elif moved and not self._xy_rel and self._f:
                self._f_travel = self._f
                self._g0 = (num == 0)
            elif has_z and not moved and nxy == 0 and self._f:
                self._f_z = self._f
            if moved and de > 1e-9 and not self._xy_rel:
                layer.extruded = True
                length = math.hypot(x1 - x0, y1 - y0)
                layer.zhist[self._z] = layer.zhist.get(self._z, 0.0) + length
                if layer.zhigh is None or self._z > layer.zhigh:
                    layer.zhigh = self._z
                kind = self._kind
                if kind is None:
                    self._close_path(layer)
                    return
                path = self._open
                if path is None or path.kind != kind:
                    self._close_path(layer)
                    path = self._open = _Path(kind)
                seg = _Seg()
                seg.idx = idx
                seg.x0, seg.y0, seg.x1, seg.y1 = x0, y0, x1, y1
                seg.arc = None
                seg.atomic = has_z
                if num >= 2:
                    if ("I" in words or "J" in words) and "R" not in words:
                        seg.arc = _arc_geometry(x0, y0, x1, y1, float(words.get("I", 0.0)),
                                                float(words.get("J", 0.0)), num == 2)
                        if seg.arc[2] < 1e-6:
                            seg.arc = None
                            seg.atomic = True
                    else:
                        seg.atomic = True
                if seg.arc is not None:
                    seg.pts = _arc_poly(seg.arc, 0.0, 1.0, x1, y1)
                    seg.length = abs(seg.arc[4]) * seg.arc[2]
                else:
                    seg.pts = [(x0, y0), (x1, y1)]
                    seg.length = math.hypot(x1 - x0, y1 - y0)
                seg.e = de
                seg.z = self._z
                seg.feed = self._f
                seg.e_abs = not e_rel
                seg.tool = self._tool
                seg.obj = self._obj
                seg.tune = self._tune
                seg.chunk = None
                seg.pieces = None
                path.segs.append(seg)
                path.length += seg.length
                path.e += de
            elif moved or (has_e and de < -1e-9) or has_z:
                # travel, wipe, retraction or Z move: the wall being drawn ends here
                self._close_path(layer)
            return
        recs.append(None)
        if letter == "T":
            self._tool = num
        elif letter == "G":
            if num == 92:
                words = dict((k.upper(), v) for k, v in _WORD.findall(code[m.end():]))
                if "E" in words:
                    self._e = float(words["E"])
                    recs[-1] = ("R", self._e)
                elif not words:
                    self._e = 0.0
                    recs[-1] = ("R", 0.0)
                return
            if num == 90:
                self._xy_rel = False
                self._last_rel = False
            elif num == 91:
                self._xy_rel = True
                self._last_rel = True
                layer.rel = True
            elif num == 28:
                self._x = self._y = 0.0
            elif num in (10, 11):
                words = dict((k.upper(), v) for k, v in _WORD.findall(code[m.end():]))
                if not ("P" in words or "L" in words or "R" in words):
                    self._fwret = (num == 10)
                    if num == 10:
                        self._ret_kind = "fw"
                    return
        elif letter == "M":
            if num in (82, 83):
                rel = (num == 83)
                if self._m_rel is not None and self._m_rel != rel:
                    layer.rel = True
                self._m_rel = rel
                self._last_rel = rel
                return
            if num == 486:
                words = dict((k.upper(), v) for k, v in _WORD.findall(code[m.end():]))
                if "S" in words:
                    n = int(float(words["S"]))
                    self._obj = ("m", n) if n >= 0 else None
            if num in TUNE_M:
                text = s.rstrip("\r\n")
                letters = sorted(k.upper() for k, _v in _WORD.findall(code[m.end():]))
                self._tune = dict(self._tune)
                self._tune["M%d:%s" % (num, "".join(letters))] = text
                return      # tuning: does not end a wall
            if num in (73, 104, 105, 106, 107, 109, 117, 140, 141, 190, 201, 203, 220, 221):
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
                for seg in p.segs:
                    pts = seg.pts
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
                p.depth = 0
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
                p.depth = 0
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
                wgrid = layer.wgrid.setdefault(p.depth, {})
                for c in p.chunks:
                    if c.on_grid and c.depth == p.depth:
                        poly = c.poly
                        for k in range(1, len(poly)):
                            _grid_add(wgrid, poly[k - 1][0], poly[k - 1][1], poly[k][0], poly[k][1])

    def _chunk(self, path):
        chunks = []
        cur = None
        for seg in path.segs:
            if cur is None or cur.length >= CHUNK or (cur.length + seg.length > 1.5 * CHUNK
                                                      and cur.length > 0.5 * CHUNK):
                cur = _Chunk()
                cur.poly = [seg.pts[0]]
                chunks.append(cur)
            seg.chunk = cur
            cur.length += seg.length
            cur.e += seg.e
            cur.poly.extend(seg.pts[1:])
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
        cur.rgrid = {}
        cur.off = 0.0
        inner = [p for p in (cur.paths or ()) if p.kind == "inner"]
        if not inner:
            return
        for p in inner:
            st.e_before += p.e
            st.e_after += p.e
        sp = st.spacing or s.wall_spacing or 0.45
        # is the layer before this one in the file really the layer underneath?
        below = None
        h = 0.0
        if (prev is not None and prev.number > 0 and prev.z is not None and cur.z is not None
                and 0.02 < cur.z - prev.z < 1.5):
            below = prev
            h = cur.z - prev.z
        prev_off = below.off if (below is not None and below.rgrid) else 0.0
        rg = below.rgrid if prev_off > 0.0 else None
        # may anything be raised on this layer at all?
        can = (below is not None and nxt is not None and nxt.z is not None
               and 0.02 < nxt.z - cur.z < 1.5 and cur.number >= s.start_layer
               and not cur.rel and not nxt.rel
               # nothing on this layer may stand higher than the layer itself ...
               and cur.zhigh is not None and cur.zhigh <= cur.z + 1e-6)
        if not can and rg is None:
            for p in inner:
                st.skip("first or last layer", p.length)
            return
        off = 0.0
        if can:
            # half a layer, but never more than half of the next layer either (the next
            # layer's nozzle must clear it), rounded down to what G-code can say
            zr = math.floor((cur.z + 0.5 * min(h, nxt.z - cur.z)) * 1000.0 + 1e-6) / 1000.0
            off = zr - cur.z
            # ... and nothing on the next layer may ask for a Z below the raised beads
            # (a seam that ramps up from the old height would plough through them)
            if off < 0.02 or nxt.zlow is None or nxt.zlow < zr - 1e-6:
                can = False
                off = 0.0
                if rg is None:
                    for p in inner:
                        st.skip("layers too thin", p.length)
                    return
        tol = s.vertical_tolerance * sp
        tolr = 0.45 * sp
        end = cur.end
        changed = False
        for p in inner:
            k = p.depth
            parity = k >= 1 and ((k % 2 == 1) if s.raise_walls == "odd" else (k % 2 == 0))
            wb = below.wgrid.get(k) if (can and parity) else None
            wa = nxt.wgrid.get(k) if (can and parity) else None
            path_can = bool(wb) and bool(wa)
            if can and not path_can:
                if not k:
                    st.skip("irregular wall", p.length)
                elif not parity:
                    st.skip("kept flat on purpose (every other wall)", p.length)
                else:
                    st.skip("no matching wall below or above", p.length)
            elif not can:
                st.skip("first or last layer", p.length)
            # Every wall move is tested every half millimetre against the layers below and
            # above. Where the answer changes between two tests, the exact spot is searched for.
            states = []            # [seg, t0, t1, want, on_raised]
            for seg in p.segs:
                if abs(seg.z - cur.z) > 1e-6:
                    # not printed at this layer's height (a ramped seam, for example): hands off
                    states.append([seg, 0.0, 1.0, False, False])
                    continue
                c = seg.chunk
                seg_can = (path_can and c is not None and c.on_grid and c.depth == k
                           and not seg.atomic and seg.tool == end.tool and seg.feed)
                if path_can and not seg_can:
                    st.skip("irregular wall", seg.length)
                if not seg_can and rg is None:
                    states.append([seg, 0.0, 1.0, False, False])
                    continue
                if seg.atomic:
                    x, y = seg.point(0.5)
                    states.append([seg, 0.0, 1.0, False,
                                   _beside(rg, x, y, tolr) if rg is not None else False])
                    continue
                parts = self._judge(seg, seg_can, wb, wa, tol, rg, tolr)
                if seg_can:
                    for part in parts:
                        if not part[3]:
                            st.skip("no matching wall below or above", seg.length * (part[2] - part[1]))
                states.extend(parts)
            # a raised stretch that is very short is not worth a trip
            i = 0
            while i < len(states):
                if not states[i][3]:
                    i += 1
                    continue
                j = i
                length = 0.0
                while j < len(states) and states[j][3]:
                    length += states[j][0].length * (states[j][2] - states[j][1])
                    j += 1
                if length < s.min_run:
                    for q in range(i, j):
                        states[q][3] = False
                    st.skip("stretch too short to raise", length)
                i = j
            # flow factors, the list of stretches to print last, and the map for the next layer
            run = None
            for seg, t0, t1, want, on_raised in states:
                length = seg.length * (t1 - t0)
                e = seg.e * (t1 - t0)
                if want:
                    factor = (h + off - (prev_off if on_raised else 0.0)) / h
                    if run is None or run.obj != seg.obj or run.tune is not seg.tune:
                        run = _Run(seg.obj, seg.tune)
                        cur.runs.append(run)
                    run.pieces.append((seg, t0, t1, factor))
                    run.length += length
                    poly = seg.poly(t0, t1)
                    for q in range(1, len(poly)):
                        _grid_add(cur.rgrid, poly[q - 1][0], poly[q - 1][1], poly[q][0], poly[q][1])
                    st.raised_mm += length
                    if factor > 1.25:
                        st.start_mm += length
                else:
                    run = None
                    factor = None
                    if on_raised:
                        factor = (h - prev_off) / h
                        if abs(factor - 1.0) < 1e-6:
                            factor = None
                        else:
                            st.cap_mm += length
                if factor is not None:
                    st.e_after += e * (factor - 1.0)
                    changed = True
                elif seg.pieces is None and t0 <= 0.0 and t1 >= 1.0:
                    continue       # the whole line stays exactly as it is
                if t1 - t0 <= 0.0:
                    raise ShiftLokError("Shift-LoK stopped and left the G-code untouched: internal "
                                        "error (empty wall piece). Please report this file at "
                                        "https://github.com/The-Dorkknight/lokwalls/issues")
                if seg.pieces is None:
                    seg.pieces = []
                    cur.segmap[seg.idx] = seg
                seg.pieces.append((t0, t1, want, factor))
            # lines that ended up as one unchanged piece need no special treatment
        for idx in list(cur.segmap):
            seg = cur.segmap[idx]
            pieces = seg.pieces
            # self-check: the pieces must cover the whole line, in order, with no holes
            edge = 0.0
            for piece in pieces:
                if abs(piece[0] - edge) > 1e-9 or piece[1] <= piece[0]:
                    edge = -1.0
                    break
                edge = piece[1]
            if abs(edge - 1.0) > 1e-9:
                raise ShiftLokError("Shift-LoK stopped and left the G-code untouched: internal error "
                                    "(a wall line was not cut up cleanly near line %d of layer %d). "
                                    "Please report this file at "
                                    "https://github.com/The-Dorkknight/lokwalls/issues" % (idx + 1, cur.number))
            # join neighbours that came out the same
            joined = [pieces[0]]
            for piece in pieces[1:]:
                a = joined[-1]
                if a[2] == piece[2] and a[3] == piece[3]:
                    joined[-1] = (a[0], piece[1], a[2], a[3])
                else:
                    joined.append(piece)
            seg.pieces = joined
            if len(joined) == 1 and not joined[0][2]:
                if joined[0][3] is None:
                    del cur.segmap[idx]
                else:
                    cur.efac[idx] = joined[0][3]
                    del cur.segmap[idx]
        if cur.runs:
            cur.off = off
            st.runs += len(cur.runs)
        else:
            cur.rgrid = {}
        if changed:
            st.layers_changed += 1

    @staticmethod
    def _judge(seg, seg_can, wb, wa, tol, rg, tolr):
        """Cut one wall move into parts: [seg, t0, t1, may be raised, sits on a raised bead]."""
        point = seg.point

        def wall_at(t):
            x, y = point(t)
            return _within(wb, x, y, tol) and _within(wa, x, y, tol)

        def raised_at(t):
            x, y = point(t)
            return _beside(rg, x, y, tolr)

        n = max(1, int(math.ceil(seg.length / STEP)))
        ts = [q / float(n) for q in range(n + 1)]
        wants = [bool(seg_can and wall_at(t)) for t in ts]
        under = [bool(rg is not None and raised_at(t)) for t in ts]
        parts = [[seg, 0.0, 1.0, wants[0], under[0]]]
        for q in range(n):
            marks = []
            if wants[q] != wants[q + 1]:
                lo, hi = _flip(wall_at, ts[q], ts[q + 1], wants[q])
                # raise only what was actually found to qualify
                marks.append((lo if wants[q] else hi, 0))
            if under[q] != under[q + 1]:
                lo, hi = _flip(raised_at, ts[q], ts[q + 1], under[q])
                marks.append((0.5 * (lo + hi), 1))
            marks.sort()
            for t, which in marks:
                # never cut off a sliver: a change right at the end of the move is left
                # to the next move, one right at the start takes the whole start
                if (1.0 - t) * seg.length < MIN_PIECE:
                    continue
                last = parts[-1]
                new = [seg, t, 1.0, last[3], last[4]]
                new[3 + which] = (wants if which == 0 else under)[q + 1]
                if (t - last[1]) * seg.length < MIN_PIECE:
                    new[1] = last[1]
                    parts[-1] = new
                else:
                    last[2] = t
                    parts.append(new)
        return parts

    # ---- stage 3: write the layer ------------------------------------------

    def _emit(self, layer):
        lines = layer.lines
        recs = layer.recs
        segmap = layer.segmap
        efac = layer.efac
        last = len(lines) - 1
        for idx in range(len(lines)):
            rec = recs[idx]
            line = lines[idx]
            if rec is None:
                out = line
                if line[:1] in "Gg \t":
                    word = line.lstrip()[:4].upper()
                    if word[:3] in ("G10", "G11") and not word[3:4].isdigit():
                        self._ofw = (word[:3] == "G10")
            elif len(rec) == 2:
                # G92: the slicer's E counter and ours agree again
                self._e_off = 0.0
                self._eo = rec[1]
                out = line
            else:
                seg = segmap.get(idx) if segmap else None
                if seg is None:
                    out = self._emit_line(layer, line, rec, efac.get(idx), idx)
                else:
                    out = self._emit_seg(layer, line, rec, seg)
                if rec[0]:
                    self._eo = rec[10]
                    self._e_abs = rec[1]
            if idx == last and layer.runs:
                nl = "\r\n" if line.endswith("\r\n") else "\n"
                if out and not out.endswith("\n"):
                    out += nl
                out += self._emit_block(layer, nl)
            yield out

    def _travel(self, layer, x, y, nl):
        """A travel move the slicer did not ask for (because a wall was taken out)."""
        end = layer.end
        feed = end.f_travel or DEFAULT_TRAVEL
        self._f_out = feed
        self._ax, self._ay = x, y
        return "%s X%s Y%s F%s%s" % ("G0" if end.g0 else "G1", _num(x), _num(y), _fmt_f(feed), nl)

    def _around(self, layer, dist, nl, before=None):
        """(pull back, push forward) lines to put around a travel of `dist` mm that the
        slicer did not plan, or two empty strings if it needs none. A long trip with the
        filament forward is done the way the slicer would do it.
        `before` is the slicer's absolute E at this moment (default: after the last line)."""
        end = layer.end
        pulled = self._oret > 1e-6 or self._held is not None or self._ofw
        if dist <= RETRACT_OVER or pulled or end.ret_kind is None:
            return "", ""
        if end.ret_kind == "fw":
            return "G10" + nl, "G11" + nl
        amount = end.ret_typ
        if amount <= 1e-6:
            return "", ""
        f_ret = end.ret_f or 2100.0
        f_unret = end.unret_f or f_ret
        if self._e_abs:
            now = (self._eo if before is None else before) + self._e_off
            return ("G1 E%.5f F%s%s" % (now - amount, _fmt_f(f_ret), nl),
                    "G1 E%.5f F%s%s" % (now, _fmt_f(f_unret), nl))
        return ("G1 E%.5f F%s%s" % (-amount, _fmt_f(f_ret), nl),
                "G1 E%.5f F%s%s" % (amount, _fmt_f(f_unret), nl))

    def _catch_up(self, layer, x, y, nl, before=None):
        """Bring the nozzle to where the slicer believes it is."""
        dist = math.hypot(x - self._ax, y - self._ay)
        self._astray = False
        if dist <= 1e-4:
            return ""
        back, forth = self._around(layer, dist, nl, before)
        text = back + self._travel(layer, x, y, nl) + forth
        if forth:
            self._f_out = layer.end.unret_f or layer.end.ret_f or 2100.0
        return text

    @staticmethod
    def _wall_is_gone(layer, idx):
        """Is the next thing printed after line `idx` a wall that was moved to the end of the layer?"""
        recs = layer.recs
        for k in range(idx + 1, len(recs)):
            rec = recs[k]
            if rec is None or len(rec) == 2 or not rec[0]:
                continue
            if rec[3] > 1e-9:
                seg = layer.segmap.get(k)
                return seg is not None and seg.pieces[0][2]
            if rec[3] < -1e-9:
                return False
        return False

    def _emit_line(self, layer, line, rec, factor, idx):
        """An original line, kept in its place. Only E (and a missing F) may change."""
        has_e, e_abs, fv, de, moved, nxy, num, x1, y1, has_z, _e_after = rec
        pre = ""
        post = ""                  # only ever set for a plain travel
        nl = "\r\n" if line.endswith("\r\n") else "\n"
        release = False
        if has_e:
            if de < -1e-9:
                self._oret -= de
                held = self._held
                if held is not None:
                    if -de <= held[1] + 1e-6 and num < 2 and not has_z:
                        # this takes back (part of) an un-retract that was never written:
                        # the filament is still pulled back, so there is nothing to do
                        held[1] += de
                        if e_abs:
                            self._e_off -= de
                        if held[1] <= 1e-6:
                            self._held = None
                        if fv is not None:
                            self._f_in = fv
                        if moved and not self._astray:
                            self._astray = True
                            self._ax, self._ay = self._ex, self._ey
                        self._ex, self._ey = x1, y1
                        return ""
                    release = True
            elif de > 1e-9:
                was = self._oret
                self._oret = max(0.0, self._oret - de)
                feed_now = fv if fv is not None else self._f_in
                if (not moved and nxy == 0 and num < 2 and not has_z and was >= de - 1e-6
                        and self._held is None and feed_now and layer.segmap
                        and self._wall_is_gone(layer, idx)):
                    # an un-retract. Keep it back until something is really printed: if the
                    # wall that follows was moved to the end of the layer, pushing the
                    # filament forward here would only leave a blob.
                    self._held = [e_abs, de, feed_now]
                    if e_abs:
                        self._e_off -= de
                    if fv is not None:
                        self._f_in = fv
                    return ""
                release = self._held is not None
        if self._astray:
            # the slicer believes the nozzle is at (_ex, _ey); it is not
            if has_e and de < -1e-9 and num < 2 and not has_z and not release:
                # a retraction, or a wipe that retracts while moving: pulling the filament
                # back works anywhere, so do it right here instead of travelling first
                if moved or nxy:
                    feed = layer.end.ret_f or fv or self._f_in or 2100.0
                    if fv is not None:
                        self._f_in = fv
                    self._f_out = feed
                    self._ex, self._ey = x1, y1
                    if e_abs:
                        return "G1 E%.5f F%s%s" % (_e_after + self._e_off, _fmt_f(feed), nl)
                    return "G1 E%.5f F%s%s" % (de, _fmt_f(feed), nl)
            elif has_e or nxy == 1 or num >= 2:
                pre = self._catch_up(layer, self._ex, self._ey, nl)
            elif nxy == 2:
                # this travel puts it right by itself; if that made it a long one,
                # pull the filament back for it as the slicer would have
                self._astray = False
                if not has_e and not release:
                    pre, post = self._around(layer, math.hypot(x1 - self._ax, y1 - self._ay), nl)
                    if pre:
                        self._f_out = layer.end.ret_f or 2100.0
        if release:
            pre += self._release(nl)
        self._ex, self._ey = x1, y1
        new_e = None
        append_f = None
        if has_e and (factor is not None or (e_abs and self._e_off != 0.0)):
            new_e = True
        if fv is not None:
            self._f_in = fv
            self._f_out = fv
        elif self._f_in is not None and self._f_out is not None and abs(self._f_in - self._f_out) > 0.5:
            append_f = self._f_in
            self._f_out = self._f_in
        if post:
            if not line.endswith("\n"):
                line += nl
            self._ax, self._ay = x1, y1
        if new_e is None and append_f is None:
            if post:
                self._f_out = layer.end.unret_f or layer.end.ret_f or 2100.0
            return pre + line + post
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
        if append_f is not None:
            stripped = body.rstrip()
            pad = body[len(stripped):]
            if semi < 0:
                body = stripped + " F" + _fmt_f(append_f) + pad
            else:
                body = stripped + " F" + _fmt_f(append_f) + (pad if pad else " ")
        if post:
            self._f_out = layer.end.unret_f or layer.end.ret_f or 2100.0
        return pre + body + tail + post

    def _release(self, nl, before=None):
        """Write the un-retract that was kept back. For absolute E, `before` is the slicer's
        E just before whatever is printed next (default: after the last line)."""
        e_abs, left, feed = self._held
        self._held = None
        if left <= 1e-6:
            return ""
        self._f_out = feed
        if not e_abs:
            return "G1 E%.5f F%s%s" % (left, _fmt_f(feed), nl)
        if before is None:
            before = self._eo
        self._e_off += left
        return "G1 E%.5f F%s%s" % (before + self._e_off, _fmt_f(feed), nl)

    def _move(self, seg, t0, t1, e_word, feed):
        """One new G-code line for part of a wall move. Starts where the nozzle is."""
        x, y = (seg.x1, seg.y1) if t1 >= 1.0 else seg.point(t1)
        xs, ys = _num(x), _num(y)
        if seg.arc is None:
            text = "G1 X%s Y%s E%s" % (xs, ys, e_word)
        else:
            cx, cy, _r, _a0, sweep = seg.arc
            text = "%s X%s Y%s I%s J%s E%s" % ("G2" if sweep < 0 else "G3", xs, ys,
                                              _num(cx - self._ax), _num(cy - self._ay), e_word)
        if feed is not None and (self._f_out is None or abs(feed - self._f_out) > 0.5):
            text += " F" + _fmt_f(feed)
            self._f_out = feed
        self._ax, self._ay = float(xs), float(ys)
        return text

    def _emit_seg(self, layer, line, rec, seg):
        """A wall line that is split up: parts stay here, parts move to the end of the layer."""
        has_e, e_abs, fv, de, moved, nxy, num, x1, y1, has_z, e_after = rec
        nl = "\r\n" if line.endswith("\r\n") else "\n"
        out = []
        start = e_after - de           # the slicer's absolute E before this line
        if fv is not None:
            self._f_in = fv
        self._oret = max(0.0, self._oret - de)
        for t0, t1, want, factor in seg.pieces:
            share = de * (t1 - t0)
            if want:
                # taken out here; printed half a layer higher at the end of the layer
                if not self._astray:
                    self._astray = True
                    self._ax, self._ay = seg.point(t0) if t0 > 0.0 else (seg.x0, seg.y0)
                if e_abs:
                    self._e_off -= share
                self.stats.moved_out += seg.length * (t1 - t0)
                continue
            sx, sy = seg.point(t0) if t0 > 0.0 else (seg.x0, seg.y0)
            if self._astray:
                self._e_abs = e_abs
                out.append(self._catch_up(layer, sx, sy, nl, start + de * t0))
            self._ax, self._ay = sx, sy
            if self._held is not None:
                out.append(self._release(nl, start + de * t0))
            f = factor if factor is not None else 1.0
            if e_abs:
                self._e_off += share * (f - 1.0)
                word = "%.5f" % (start + de * t1 + self._e_off)
            else:
                word = "%.5f" % (share * f)
            out.append(self._move(seg, t0, t1, word, seg.feed) + nl)
        self._ex, self._ey = x1, y1
        if not self._astray:
            self._ax, self._ay = x1, y1
        return "".join(out)

    def _emit_block(self, layer, nl):
        """The raised walls of this layer, printed last and half a layer higher."""
        end = layer.end
        st = self.stats
        zr = layer.z + layer.off
        out = [";SHIFTLOK_RAISED_WALLS_START Z%s%s" % (_num(zr), nl)]
        add = out.append
        retype = bool(end.typeline) and end.curtype != end.typeline
        f_travel = end.f_travel or DEFAULT_TRAVEL
        f_z = end.f_z or f_travel
        f_ret = end.ret_f or 2100.0
        f_unret = end.unret_f or f_ret
        e_abs = layer.runs[0].pieces[0][0].e_abs
        # How the filament stands right now. The slicer's own retraction (end.ret) and
        # an un-retract that was kept back both mean it is pulled back by an E move;
        # G10 is firmware retraction. Both can be true at once.
        pulled = [end.ret, bool(end.fwret)]            # [mm pulled back by E, G10 in force]
        if self._held is not None:
            pulled[0] += self._held[1]
            f_unret = self._held[2]
        if pulled[0] < 1e-6:
            pulled[0] = 0.0
        orig = (pulled[0], pulled[1])
        # absolute E with the filament pushed forward
        e_fwd = [end.e + self._e_off + pulled[0]]

        def e_move(amount, feed):
            # amount > 0 pushes the filament forward, < 0 pulls it back (from "forward")
            self._f_out = feed
            if e_abs:
                target = e_fwd[0] if amount > 0 else e_fwd[0] + amount
                return "G1 E%.5f F%s%s" % (target, _fmt_f(feed), nl)
            return "G1 E%.5f F%s%s" % (amount, _fmt_f(feed), nl)

        def push():
            # make the nozzle ready to print
            if pulled[1]:
                add("G11" + nl)
                pulled[1] = False
            if pulled[0] > 0.0:
                add(e_move(pulled[0], f_unret))
                pulled[0] = 0.0

        def pull(amount, firmware):
            # from "forward" to the given state
            if firmware:
                add("G10" + nl)
                pulled[1] = True
            if amount > 0.0:
                add(e_move(-amount, f_ret))
                pulled[0] = amount

        def pull_for_travel():
            if pulled[0] > 0.0 or pulled[1]:
                return
            if end.ret_kind == "fw":
                pull(0.0, True)
            elif end.ret_kind == "e" and end.ret_typ > 1e-6:
                pull(end.ret_typ, False)

        def object_marker(obj, start):
            if obj[0] == "k":
                return "EXCLUDE_OBJECT_%s NAME=%s%s" % ("START" if start else "END", obj[1], nl)
            return "M486 S%d%s" % (obj[1] if start else -1, nl)

        def tune_to(now, want):
            # acceleration, jerk and pressure-advance lines: put `want` in force
            if want is not now:
                for key in sorted(want):
                    if now.get(key) != want[key]:
                        add(want[key] + nl)
            return want

        if self._astray:
            x, y = self._ax, self._ay
        else:
            x, y = end.x, end.y
            self._ax, self._ay = x, y
        # Everything that sets the printer up happens outside the "cancel object" markers,
        # and whatever is done to the filament inside a marker pair is undone inside it,
        # so a cancelled object changes nothing for the others.
        if end.obj is not None:
            add(object_marker(end.obj, False))
        if retype:
            add(end.typeline + nl)
        # zr is above everything printed on this layer so far, so going straight to it is safe
        if abs(end.z - zr) > 1e-6:
            add("G1 Z%s F%s%s" % (_num(zr), _fmt_f(f_z), nl))
            self._f_out = f_z
        tune = end.tune
        for run in layer.runs:
            seg0, t00 = run.pieces[0][0], run.pieces[0][1]
            sx, sy = seg0.point(t00) if t00 > 0.0 else (seg0.x0, seg0.y0)
            dist = math.hypot(sx - x, sy - y)
            tune = tune_to(tune, run.tune)
            entry = (pulled[0], pulled[1])
            if run.obj is not None:
                add(object_marker(run.obj, True))
            if dist > RETRACT_OVER:
                pull_for_travel()
            if dist > 1e-4:
                add(self._travel(layer, sx, sy, nl))
            push()
            self._ax, self._ay = sx, sy
            for seg, t0, t1, factor in run.pieces:
                share = seg.e * (t1 - t0) * factor
                feed = seg.feed
                if self.s.slow_thick and factor > 1.001:
                    feed = seg.feed / factor
                if e_abs:
                    e_fwd[0] += share
                    self._e_off += share
                    word = "%.5f" % e_fwd[0]
                else:
                    word = "%.5f" % share
                add(self._move(seg, t0, t1, word, feed) + nl)
                st.moved_in += seg.length * (t1 - t0)
            x, y = self._ax, self._ay
            if run.obj is not None:
                pull(entry[0], entry[1])
                add(object_marker(run.obj, False))
        # hand the printer back the way the slicer left it
        if (pulled[0], pulled[1]) != orig:
            push()
            pull(orig[0], orig[1])
        tune_to(tune, end.tune)
        if end.z > zr + 1e-6:
            add("G1 Z%s F%s%s" % (_num(end.z), _fmt_f(f_z), nl))
            self._f_out = f_z
        if retype and end.curtype:
            add(end.curtype + nl)             # slicers only write the type when it changes
        if end.obj is not None:
            add(object_marker(end.obj, True))
        # The nozzle stays where the last raised wall ended (and never goes back
        # down). If the next thing the slicer does is not a plain travel, the
        # writer sends it to (_ex, _ey) first.
        self._astray = True
        add(";SHIFTLOK_RAISED_WALLS_END%s" % nl)
        return "".join(s for s in out if s)


# --------------------------------------------------------------------------
# Whole files, lists of chunks (Cura) and the command line
# --------------------------------------------------------------------------

class ShiftLokError(Exception):
    """Something the user needs to know about; the G-code file is left untouched."""


def _data_dir():
    """Where shiftlok.ini and shiftlok.log live: next to an installed copy of this
    file, otherwise ~/.shiftlok."""
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.isfile(os.path.join(here, "shiftlok.ini")):
        return here
    return os.environ.get("SHIFTLOK_HOME") or os.path.join(os.path.expanduser("~"), ".shiftlok")


def load_settings(path=None, settings=None):
    """Read shiftlok.ini (key = value lines). Missing file = defaults."""
    settings = settings or Settings()
    candidates = [path] if path else [
        os.environ.get("SHIFTLOK_CONFIG"),
        os.path.join(_data_dir(), "shiftlok.ini"),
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
                        elif key == "raised_walls":
                            if value not in WALL_CHOICES:
                                raise ValueError(value)
                            settings.raise_walls = value
                        elif key == "slow_thick_beads":
                            settings.slow_thick = value in ("1", "true", "yes", "on")
                        elif key == "start_layer":
                            settings.start_layer = int(value)
                    except (ValueError, KeyError):
                        raise ShiftLokError("Shift-LoK: bad value for '%s' in %s" % (key, cand))
            break
    return settings.validate()


SANITY_LIMIT = 0.06


def _sanity(stats):
    """Thick first beads and half last beads should cancel out, and every wall that
    was taken out of its place must have been printed again. If not, something
    about the file was misread, and it is safer to leave it alone."""
    if abs(stats.moved_out - stats.moved_in) > 0.01 + 1e-6 * stats.moved_out:
        raise ShiftLokError(
            "Shift-LoK stopped and left the G-code untouched: %.2f mm of wall was taken out "
            "but %.2f mm was put back, which should never happen. Please report this file at "
            "https://github.com/The-Dorkknight/lokwalls/issues" % (stats.moved_out, stats.moved_in))
    if abs(stats.net_change) > SANITY_LIMIT:
        raise ShiftLokError(
            "Shift-LoK stopped and left the G-code untouched: the plastic on the inner walls "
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
        raise ShiftLokError("Shift-LoK: internal error, line count changed")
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
        raise ShiftLokError(
            "Shift-LoK cannot read binary G-code (.bgcode). In PrusaSlicer open "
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
    tmp = target + ".shiftlok.tmp"
    newline = "\n"
    try:
        with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as src, \
                open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="") as dst:
            last = ""
            for text in engine.process(src):
                if text:
                    dst.write(text)
                    last = text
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
        path = os.path.join(folder, "shiftlok.log")
        if os.path.isfile(path) and os.path.getsize(path) > 200000:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except OSError:
        pass


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(
        prog="shiftlok",
        description="Shift-LoK %s (WORK IN PROGRESS) - half-layer staggered walls. Not offered "
                    "for use in the United States, see PATENTS.md. "
                    "Give it a G-code file; it is changed in place." % __version__)
    parser.add_argument("gcode", nargs="?", help="G-code file from Cura, PrusaSlicer or OrcaSlicer")
    parser.add_argument("-o", "--output", help="write here instead of changing the file in place")
    parser.add_argument("--walls", choices=WALL_CHOICES,
                        help="which inner walls to raise: odd = 1, 3, 5.. (default), even = 2, 4, 6..")
    parser.add_argument("--no-slow", action="store_true", help="do not slow down the thick first beads")
    parser.add_argument("--start-layer", type=int, help="first layer that may be changed (default 2)")
    parser.add_argument("--config", help="path to shiftlok.ini")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--version", action="version",
                        version="Shift-LoK %s (Built %s) WORK IN PROGRESS" % (__version__, __build_date__))
    args = parser.parse_args(argv)
    if not args.gcode:
        parser.print_help()
        return 2
    try:
        settings = load_settings(args.config)
        if args.walls:
            settings.raise_walls = args.walls
        if args.no_slow:
            settings.slow_thick = False
        if args.start_layer:
            settings.start_layer = args.start_layer
        settings.validate()
        if not settings.enabled:
            _log("%s: switched off in shiftlok.ini, nothing changed" % args.gcode)
            if not args.quiet:
                print("Shift-LoK is switched off in shiftlok.ini; nothing changed.")
            return 0
        stats = process_file(args.gcode, args.output, settings)
    except ShiftLokError as exc:
        sys.stderr.write("%s\n" % exc)
        _log("%s: ERROR %s" % (args.gcode, exc))
        return 1
    except Exception as exc:       # the slicer shows this text to the user
        import traceback
        sys.stderr.write("Shift-LoK failed and left the G-code untouched: %r\n" % (exc,))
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
