#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""EpoxyLoK engine: vertical tubes with recesses, filled with thin epoxy after printing.

The holes can instead take M3 threaded rod (fill = "m3"): either loose, with a cone of epoxy cast round
each end in a taper that is widest at the outside, or screwed into the plastic with a wipe of glue.

The tubes can be left separate, or stapled in pairs: an open groove across the top face and a
second link at the bottom turn two tubes into one closed loop of epoxy.

If a layer cracks, the epoxy rods across the crack can still hold the part together. Each tube
has small recesses in its wall (one line width deep, 45 degree chamfers) so the epoxy is locked
in even if it never sticks. It does not make the part stronger before a crack. Everything
behind the numbers is simulation only.

What the engine does:
  * decides where the tubes go (open to the sky, clear of the outside, never across a cavity);
  * makes their mesh, which the slicer subtracts from the model (Cura: a "cutting mesh" with no
    walls of its own; PrusaSlicer / Orca: a negative volume), so the slicer prints the model's
    own walls round each hole;
  * reads the sliced file back and checks that each hole, its wall and its recesses are there.

Coordinates are printer millimetres: X, Y across the bed, Z up.

This file is deliberately self-contained (Python 3.8+ and numpy; scipy used if present) with no
slicer imports, so it can be dropped into another app or run from the command line.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import sys
import time

import numpy as np

try:  # only used to tell the outside of the part from a bore; there is a numpy fallback
    from scipy.ndimage import label as _label
except Exception:  # pragma: no cover - exercised only where scipy is missing
    _label = None

__version__ = "0.3.1-wip"
__build_date__ = "2026-12-23 16:00"

# shown in the control panel, the command-line help and the README
PATENT_NOTICE = "If you are in the US, check patents before use."

EPOXY_DENSITY = 1.18      # g/cm3
LINK_HOLD_WIDE = 307.0    # N, links 1.5 x a 2 mm tube or wider (the lower of two simulated figures)
LINK_HOLD_NARROW = 188.0  # N, links narrower than that
PAIR_TOL = 1.0            # mm: most the tops (and bottoms) of the two legs of a pair may differ
EPOXY_MPA = 50.5          # tensile strength assumed for the epoxy (N/mm2)
PLASTIC_CRUSH_MPA = 60.0  # bearing strength of the printed plastic under a recess collar
LET_GO_SHARE = 0.70       # share of the leg's strength left when a recess alone holds it
ROD_HOLD = 1200.0         # N per M3 rod: a published pull-out test of M3 screws driven straight into prints
ROD_BREAKS = 2110.0       # N, least breaking load of a class 4.8 M3 thread
SPARE = 1.2               # mix 20 % more than the tubes hold


class EpoxyLokError(Exception):
    pass


class Cancelled(Exception):
    """Raise this from a progress callback to stop a run."""


# name: (default, low, high, help)
NUMBERS = {
    "tube_diameter": (2.0, 1.5, 6.0, "wanted hole diameter, mm"),
    "hole_extra": (0.2, 0.0, 0.6, "added to the diameter because holes print undersized, mm"),
    "rod_hole": (2.5, 2.2, 3.0, "M3 rod: wanted hole diameter, mm (2.5 is the usual tapping size)"),
    "rod_slide": (3.2, 3.1, 4.5, "M3 rod with plugs: wanted hole diameter, mm (the rod slides in)"),
    "plug_mouth": (7.0, 5.0, 14.0, "M3 rod with plugs: width of the taper at the outside, mm"),
    "plug_depth": (6.0, 4.0, 20.0, "M3 rod with plugs: depth of the taper, mm"),
    "line_width": (0.4, 0.1, 1.5, "wall line width, mm"),
    "layer_height": (0.2, 0.04, 0.6, "layer height, mm"),
    "first_layer_height": (0.0, 0.0, 0.8, "first layer height, mm (0 = same as the others)"),
    "walls": (2, 1, 10, "wall lines the slicer prints"),
    # CuraEngine grows the model into a cutting mesh by half its "Merged meshes overlap" (0.15 mm by
    # default), which would shrink every hole. The tube mesh is made that much bigger to cancel it.
    "mesh_overlap": (0.0, 0.0, 0.6, "slicer overlap between meshes to make up for, mm (Cura: usually 0.15)"),
    "recess_depth": (0.0, 0.0, 1.0, "recess depth, mm (0 = one line width)"),
    "recess_flat": (0.4, 0.1, 3.0, "height of the full-depth part of a recess, mm"),
    "recess_spacing": (10.0, 8.0, 15.0, "recess spacing up the tube, mm"),
    "recess_end": (3.0, 1.0, 8.0, "distance of the end recesses from the tube ends, mm"),
    "bottom_skin": (1.2, 0.4, 10.0, "solid left under a closed tube, mm"),
    "count": (4, 1, 200, "most tubes to place"),
    "min_gap": (6.0, 2.0, 100.0, "closest two tubes may be, centre to centre, mm"),
    "keep_out": (0.0, 0.0, 30.0, "solid from the recess to the outside, mm (0 = tube walls + model walls)"),
    "min_length": (15.0, 3.0, 500.0, "shortest tube, mm"),
    "sides": (32, 8, 96, "polygon sides of a tube"),
    "cell": (0.25, 0.1, 2.0, "preferred step of the scan of the model, mm"),
    "max_cells": (1500000, 10000, 20000000, "memory budget: most scan columns"),
    "pair_gap": (8.0, 6.0, 20.0, "pairs: distance between the two legs, centre to centre, mm"),
    "link_scale": (1.5, 1.2, 2.5, "pairs: width and depth of the links, in tube diameters"),
}
CHOICES = {"fill": ("epoxy", "m3"), "rod_ends": ("plug", "screw"), "bottom": ("closed", "open"), "placement": ("outside", "spread"), "join": ("separate", "pairs")}
FLAGS = {"recess": True, "stagger": True}
INTS = ("walls", "count", "sides", "max_cells")


class Settings(object):
    def __init__(self, **kw):
        for key, spec in NUMBERS.items():
            setattr(self, key, spec[0])
        for key, value in CHOICES.items():
            setattr(self, key, value[0])
        for key, value in FLAGS.items():
            setattr(self, key, value)
        for key, value in kw.items():
            if key not in NUMBERS and key not in CHOICES and key not in FLAGS:
                raise EpoxyLokError("EpoxyLoK: unknown setting '%s'." % key)
            setattr(self, key, value)

    def copy(self):
        return Settings(**self.as_dict())

    def as_dict(self):
        return dict((k, getattr(self, k)) for k in list(NUMBERS) + list(CHOICES) + list(FLAGS))

    def validate(self):
        """Clamp everything into its limits (in place). Returns plain-words notes about changes."""
        notes = []
        for key, (default, low, high, _help) in NUMBERS.items():
            value = getattr(self, key)
            try:
                value = float(value)
            except (TypeError, ValueError):
                value = float("nan")
            if not math.isfinite(value):
                notes.append("%s was not a number: using %g." % (key, default))
                value = default
            kept = min(max(value, low), high)
            if kept != value:
                notes.append("%s %g is outside %g to %g: using %g." % (key, value, low, high, kept))
            setattr(self, key, int(round(kept)) if key in INTS else kept)
        for key, allowed in CHOICES.items():
            value = str(getattr(self, key)).lower()
            if value not in allowed:
                notes.append("%s '%s' is not known: using %s." % (key, value, allowed[0]))
                value = allowed[0]
            setattr(self, key, value)
        for key in FLAGS:
            value = getattr(self, key)
            if isinstance(value, str):
                value = value.strip().lower() in ("1", "true", "yes", "on")
            setattr(self, key, bool(value))
        if self.sides % 2:
            self.sides += 1
        if self.fill == "m3":
            if self.join == "pairs":
                notes.append("Rods cannot turn corners, so staples are off.")
            self.join, self.recess, self.bottom = "separate", False, "open"
            self.tube_diameter = self.rod_slide if self.rod_ends == "plug" else self.rod_hole
            if self.plugged:
                least = 2 * self.radius + 1.0
                if self.plug_mouth < least:
                    self.plug_mouth = math.ceil(least * 10) / 10.0
                    notes.append("plug_mouth raised to %g mm: it has to be wider than the hole." % self.plug_mouth)
                self.min_length = max(self.min_length, 2 * self.plug_depth + 4.0)
        if self.join == "pairs":
            even = max(2, self.count - self.count % 2)
            if even != self.count:
                notes.append("Pairs need an even number of tubes: using %d." % even)
                self.count = even
            apart = 2.0 * (self.footprint_radius + self.walls * self.line_width)
            if self.pair_gap < apart - 1e-9:
                self.pair_gap = math.ceil(apart * 10) / 10.0
                notes.append("pair_gap raised to %g mm so the walls of the two legs do not merge." % self.pair_gap)
        need = 2.0 * (self.footprint_radius + self.walls * self.line_width)
        if self.min_gap < need - 1e-9:
            self.min_gap = math.ceil(need * 10) / 10.0
            notes.append("min_gap raised to %g mm so the walls of two tubes do not merge." % self.min_gap)
        least = self.walls * self.line_width
        if 0 < self.keep_out < least - 1e-9:
            self.keep_out = least
            notes.append("keep_out raised to %g mm (room for the walls round the tube)." % least)
        if self.walls < 2:
            notes.append("Only %d wall: the wall round a hole may leak epoxy into the infill. "
                         "2 walls or more is safer." % self.walls)
        if self.layer_height > self.line_width * 0.8 + 1e-9:
            notes.append("Layers are thick for this line width: the recesses will be rough.")
        return notes

    # ---- derived
    @property
    def depth(self):
        """Depth of a recess in mm; 0 when recesses are off."""
        if not self.recess:
            return 0.0
        return float(self.recess_depth) if self.recess_depth > 0 else float(self.line_width)

    @property
    def radius(self):
        """Radius of the hole as cut (flat to flat), hole_extra included."""
        return 0.5 * (self.tube_diameter + self.hole_extra)

    @property
    def plugged(self):
        return self.fill == "m3" and self.rod_ends == "plug"

    @property
    def footprint_radius(self):
        """Furthest the mesh reaches from the tube axis (recess corners, or the end of a link)."""
        r = max(self.radius + self.depth, 0.5 * self.plug_mouth if self.plugged else 0.0)
        r = (r + self.mesh_grow) / math.cos(math.pi / int(self.sides))
        return max(r, self.link_half + self.mesh_grow) if self.join == "pairs" else r

    @property
    def link_width(self):
        """Wanted width, and depth, of the links of a pair."""
        return self.link_scale * self.tube_diameter

    @property
    def link_half(self):
        """Half width of a link as cut (hole_extra included)."""
        return 0.5 * (self.link_width + self.hole_extra)

    @property
    def mesh_grow(self):
        """How much bigger (radius) the mesh is than the hole the slicer is to print."""
        return 0.5 * self.mesh_overlap

    @property
    def solid_outside(self):
        return self.keep_out if self.keep_out > 0 else 2 * self.walls * self.line_width

    @property
    def h0(self):
        return self.first_layer_height if self.first_layer_height > 0 else self.layer_height

    @property
    def flat(self):
        """Full-depth height of a recess: whole layers, at least two."""
        return max(2, int(round(self.recess_flat / self.layer_height))) * self.layer_height

    def describe(self):
        grip = ("recesses %g mm deep every %g mm%s" % (round(self.depth, 3), self.recess_spacing,
                                                       ", staggered" if self.stagger else "")
                if self.recess else "smooth tubes")
        joined = (", stapled in pairs %g mm apart with %g mm links" % (self.pair_gap, round(self.link_width, 3))
                  if self.join == "pairs" else "")
        if self.fill == "m3":
            grip = ("M3 rod, %g mm plugs %g mm deep" % (self.plug_mouth, self.plug_depth) if self.plugged
                    else "M3 rod, screwed in")
        return ("up to %d tubes of %g mm (cut at %g mm)%s, %s, %s bottom, %s placement, %g mm of solid outside"
                % (self.count, self.tube_diameter, round(2 * self.radius, 3), joined, grip, self.bottom,
                   self.placement, round(self.solid_outside, 3)))


# --------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------

class Tube(object):
    """One tube. z0: bottom of the epoxy (floor, or the underside when open). z1: lowest top
    surface round the mouth. surface: highest. mz0, mz1: ends of the mesh. recesses: (a, b) of the
    full-depth part of each recess. plug: radius of the taper at the outside (0 = none)."""
    KEYS = ("x", "y", "z0", "z1", "surface", "mz0", "mz1", "recesses", "radius", "depth", "body", "shade", "pair",
            "plug", "plug_depth")

    def __init__(self, **kw):
        for k in self.KEYS:
            setattr(self, k, kw.get(k))
        self.recesses = [tuple(r) for r in (self.recesses or [])]
        self.plug = self.plug or 0.0
        self.plug_depth = self.plug_depth or 0.0

    def as_dict(self):
        return dict((k, getattr(self, k)) for k in self.KEYS)

    def radius_at(self, z):
        """Wanted hole radius (flat to flat) at height z: the plain hole plus any recess there."""
        extra = 0.0
        for a, b in self.recesses:
            extra = max(extra, min(self.depth, z - (a - self.depth), (b + self.depth) - z))
        if self.plug:
            into = max(self.z0 + self.plug_depth - z, z - (self.z1 - self.plug_depth)) / self.plug_depth
            extra = max(extra, (self.plug - self.radius) * min(1.0, into))
        return self.radius + max(0.0, extra)

    def profile(self, grow=0.0):
        """[(z, radius flat to flat)] of the mesh, from the bottom to the top."""
        r, d = self.radius + grow, self.depth
        if self.plug:
            p, k = self.plug + grow, self.plug_depth
            return [(self.mz0, p), (self.z0, p), (self.z0 + k, r), (self.z1 - k, r), (self.z1, p), (self.mz1, p)]
        pts = [(self.mz0, r)]
        for a, b in self.recesses:
            pts += [(a - d, r), (a, r + d), (b, r + d), (b + d, r)]
        pts.append((self.mz1, r))
        return pts

    def recess_heights(self):
        return [round(0.5 * (a + b), 3) for a, b in self.recesses]

    def epoxy_ml(self, settings):
        r = 0.5 * settings.tube_diameter
        if self.plug:                                            # two cones, less the rod in them
            cone = math.pi * self.plug_depth / 3.0 * (self.plug ** 2 + self.plug * r + r * r)
            return 2 * (cone - math.pi * 1.4 ** 2 * self.plug_depth) / 1000.0
        d = self.depth
        v = math.pi * r * r * (self.z1 - self.z0)
        for a, b in self.recesses:
            flat = math.pi * ((r + d) ** 2 - r * r) * (b - a)
            chamfers = 2 * math.pi * d * d * (r + d / 3.0)       # two 45 degree rings
            v += flat + chamfers
        return v / 1000.0


class Link(object):
    """The two links of a stapled pair. a, b: tube numbers (from 0). Bottom link (a buried "house"
    channel, or an open groove when the bottom is open): floor z0, straight sides up to shoulder, a
    45 degree roof that closes at ridge (height of the mesh ridge). Top groove: from floor `top`
    upwards, open. z1: lowest surface over the pair; surface: highest. half: half width as cut."""
    KEYS = ("a", "b", "ax", "ay", "bx", "by", "z0", "shoulder", "ridge", "top", "z1", "surface", "mz0", "mz1",
            "half", "width")

    def __init__(self, **kw):
        for k in self.KEYS:
            setattr(self, k, kw.get(k))

    def as_dict(self):
        return dict((k, getattr(self, k)) for k in self.KEYS)

    def half_at(self, z):
        """Half width the sliced slot should have at height z (0 where there is no link)."""
        if z > self.top:
            return self.half
        if z < self.z0 or z > self.shoulder + self.half:
            return 0.0
        return self.half - max(0.0, z - self.shoulder)

    def epoxy_ml(self, tube_a, tube_b, settings):
        """Volume of the whole staple (both legs and both links) up to the top surface, from a mesh
        of the wanted sizes (no hole_extra)."""
        r = 0.5 * settings.tube_diameter
        half = 0.5 * settings.link_width
        legs = []
        for t in (tube_a, tube_b):
            legs.append(Tube(**dict(t.as_dict(), radius=r)))
        plain = Link(**dict(self.as_dict(), half=half, mz0=self.z0, mz1=self.z1,
                            ridge=self.shoulder + half))
        verts, faces = pair_mesh(legs[0], legs[1], plain, settings.sides)
        tri = verts[faces] - verts[0]
        return float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum()) / 6000.0


def total_ml(tubes, links, settings):
    paired = set()
    ml = 0.0
    for k in links:
        ml += k.epoxy_ml(tubes[k.a], tubes[k.b], settings)
        paired.update((k.a, k.b))
    return ml + sum(t.epoxy_ml(settings) for n, t in enumerate(tubes) if n not in paired)


def hold_newtons(tubes, settings, links=()):
    """(glue still sticks, glue has let go) in newtons, across one cracked layer. Simulated only."""
    if settings.fill == "m3":                  # the threads hold, glue or no glue
        one = ROD_HOLD
        if settings.plugged:                   # simulated: the wedge splits the plastic, or the thread strips the epoxy
            one = max(300.0, min(893.0 + 240.0 * (settings.plug_mouth - 6.0), 212.0 * settings.plug_depth, 1560.0))
        return len(tubes) * one, len(tubes) * one
    r = 0.5 * settings.tube_diameter
    leg = math.pi * r * r * EPOXY_MPA
    d = settings.depth
    locked = min(LET_GO_SHARE * leg, math.pi * ((r + d) ** 2 - r * r) * PLASTIC_CRUSH_MPA) if d > 0 else 0.0
    gripped = [locked if len(t.recesses) >= 2 else 0.0 for t in tubes]
    if not links:
        return len(tubes) * leg, sum(gripped)
    by_links = LINK_HOLD_WIDE if settings.link_scale >= 1.5 - 1e-9 else LINK_HOLD_NARROW
    by_links = min(2 * leg, by_links * r * r)              # the figures are for 2 mm legs (r = 1)
    loose = sum(min(2 * leg, max(by_links, gripped[k.a] + gripped[k.b])) for k in links)
    return len(tubes) * leg, loose


class Stats(object):
    def __init__(self):
        self.tubes = []
        self.links = []             # one per stapled pair
        self.settings = Settings()
        self.notes = []
        self.seconds = 0.0
        self.cell = 0.0
        self.z_bed = 0.0
        self.bbox = None            # ((x0, y0, z0), (x1, y1, z1)) of the model(s)

    @property
    def ml(self):
        return total_ml(self.tubes, self.links, self.settings)

    def as_dict(self):
        stuck, loose = hold_newtons(self.tubes, self.settings, self.links)
        out = {"epoxylok": __version__, "settings": self.settings.as_dict(), "z_bed": self.z_bed,
               "bbox": self.bbox, "notes": self.notes,
               "tubes": [dict(t.as_dict(), recess_z=t.recess_heights(),
                              epoxy_ml=None if self.links else round(t.epoxy_ml(self.settings), 4))
                         for t in self.tubes],
               "links": [dict(k.as_dict(),
                              epoxy_ml=round(k.epoxy_ml(self.tubes[k.a], self.tubes[k.b], self.settings), 4))
                         for k in self.links],
               "epoxy_ml": round(self.ml, 4), "epoxy_g": round(self.ml * EPOXY_DENSITY, 4),
               "mix_g": round(self.ml * EPOXY_DENSITY * SPARE, 4),
               "hold_stuck_N": round(stuck, 1), "hold_let_go_N": round(loose, 1),
               "simulated_only": True}
        return out

    def human(self):
        s = self.settings
        if not self.tubes:
            return "EpoxyLoK: no tubes. " + " ".join(self.notes)
        if s.fill == "m3":
            return self._human_rods()
        lines = ["EpoxyLoK: %d tube%s of %g mm." % (len(self.tubes), "" if len(self.tubes) == 1 else "s",
                                                    s.tube_diameter)]
        for n, t in enumerate(self.tubes, 1):
            rec = ", ".join("%.1f" % z for z in t.recess_heights()) or "none"
            where = rec if not t.recesses else ", ".join("%.1f" % (z - self.z_bed) for z in t.recess_heights())
            lines.append("  %d: X %.1f Y %.1f, height %.1f to %.1f mm, recesses at %s%s"
                         % (n, t.x, t.y, t.z0 - self.z_bed, t.z1 - self.z_bed, where,
                            "" if self.links else ", %.2f ml" % t.epoxy_ml(s)))
        for n, k in enumerate(self.links, 1):
            lines.append("  staple %d: tubes %d and %d, %g mm links %s and in the top face (groove floor at "
                         "%.1f mm), %.2f ml" % (n, k.a + 1, k.b + 1, round(s.link_width, 2),
                                                "buried at the bottom" if s.bottom == "closed" else "in the underside",
                                                k.top - self.z_bed, k.epoxy_ml(self.tubes[k.a], self.tubes[k.b], s)))
        g = self.ml * EPOXY_DENSITY
        lines.append("Epoxy: %.2f ml (%.2f g); mix %.2f g to have 20 %% spare." % (self.ml, g, g * SPARE))
        stuck, loose = hold_newtons(self.tubes, s, self.links)
        lines.append("After a layer has cracked right across (rough figures, simulated only): about %.0f N "
                     "(%.0f kg) if the epoxy still sticks, about %.0f N (%.0f kg) if it has let go."
                     % (stuck, stuck / 9.81, loose, loose / 9.81))
        if self.links:
            lines.append("The loose figure is for a crack between the two links of a staple.")
            lines.append("To fill: inject into one leg from the bottom until epoxy rises in the other, then "
                         "flood the top groove last.")
            if s.bottom == "open":
                lines.append("The underside groove is open: stand the part on tape so the epoxy stays in.")
        elif not s.recess:
            lines.append("Smooth tubes hold nothing once the epoxy lets go.")
        elif loose > 0:
            lines.append("The recesses only help for a crack between the two end recesses of a tube.")
        if abs(s.tube_diameter - 2.0) > 1e-6 or (s.recess and abs(s.depth - 0.4) > 1e-6):
            lines.append("Only 2 mm tubes with 0.4 mm recesses were simulated; other sizes are scaled.")
        if self.links and (abs(s.link_scale - 1.5) > 1e-6 or abs(s.pair_gap - 8.0) > 1e-6):
            lines.append("Only staples with legs 8 mm apart and 1.5x links were simulated; other sizes are scaled.")
        lines.append("This does not make the part any stronger before a crack. Nothing has been printed or pulled.")
        lines += self.notes
        return "\n".join(lines)

    def _human_rods(self):
        s, n = self.settings, len(self.tubes)
        lines = ["EpoxyLoK: %d hole%s for M3 threaded rod, %g mm (cut at %g mm)."
                 % (n, "" if n == 1 else "s", s.tube_diameter, round(2 * s.radius, 3))]
        for i, t in enumerate(self.tubes, 1):
            lines.append("  %d: X %.1f Y %.1f, cut the rod %.0f mm long" % (i, t.x, t.y, math.floor(t.z1 - t.z0)))
        hold, _same = hold_newtons(self.tubes, s)
        if s.plugged:
            g = self.ml * EPOXY_DENSITY
            lines += ["Epoxy for the plugs: %.2f ml (%.2f g); mix %.2f g to have 20 %% spare." % (self.ml, g, g * SPARE),
                      "After a layer has cracked right across: about %.0f N (%.0f kg), even if the epoxy never sticks to the "
                      "plastic, if the crack is between the plugs. Simulated only, and only for 6 to 8 mm plugs."
                      % (hold, hold / 9.81),
                      "To fit: tape over the bottom hole, fill the bottom taper, push the rod in and let it set. Then fill the "
                      "top taper. Clean the oil off the rod first."]
        else:
            lines += ["After a layer has cracked right across: very roughly %.0f N (%.0f kg), if the crack is 10 mm or more "
                      "from both ends of the rod. That is from one published pull-out test of M3 screws in prints."
                      % (hold, hold / 9.81),
                      "To fit: try one hole on a scrap print first. Drive the rod slowly with two nuts locked together, or run "
                      "an M3 tap through. Use only a thin wipe of glue: a full hole can burst the part as the rod goes in."]
        lines += ["The rod itself breaks at %.0f N or more (class 4.8). Do not count on it delaying the first crack."
                  % ROD_BREAKS, "Nothing has been printed or pulled."]
        return "\n".join(lines + self.notes)


# --------------------------------------------------------------------------
# Scanning the model
# --------------------------------------------------------------------------

JIT = (0.0137, 0.0291)  # keeps rays off shared triangle edges


def _hits(tri, x0, y0, h, nx, ny, jit):
    """Where vertical rays through every grid column meet the triangles (from Staligtights)."""
    u = (tri[:, :, 0] - x0) / h - 0.5 - jit[0]
    v = (tri[:, :, 1] - y0) / h - 0.5 - jit[1]
    z = tri[:, :, 2]
    ax, ay, bx, by, cx, cy = u[:, 0], v[:, 0], u[:, 1], v[:, 1], u[:, 2], v[:, 2]
    det = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
    valid = np.abs(det) > 1e-12
    i0 = np.maximum(np.ceil(u.min(1)), 0).astype(np.int64)
    i1 = np.minimum(np.floor(u.max(1)), nx - 1).astype(np.int64)
    j0 = np.maximum(np.ceil(v.min(1)), 0).astype(np.int64)
    j1 = np.minimum(np.floor(v.max(1)), ny - 1).astype(np.int64)
    valid &= (i1 >= i0) & (j1 >= j0)
    w = i1 - i0 + 1
    hh = j1 - j0 + 1
    S = 6
    small = valid & (w <= S) & (hh <= S)
    big = np.flatnonzero(valid & ~small)
    cols = []
    zs = []

    def emit(idx, ii, jj):
        d = det[idx]
        w1 = ((ii - ax[idx]) * (cy[idx] - ay[idx]) - (cx[idx] - ax[idx]) * (jj - ay[idx])) / d
        w2 = ((bx[idx] - ax[idx]) * (jj - ay[idx]) - (ii - ax[idx]) * (by[idx] - ay[idx])) / d
        w0 = 1.0 - w1 - w2
        ok = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if ok.any():
            zz = w0 * z[idx, 0] + w1 * z[idx, 1] + w2 * z[idx, 2]
            cols.append((ii * ny + jj)[ok].astype(np.int64))
            zs.append(zz[ok])

    for di in range(S):
        for dj in range(S):
            idx = np.flatnonzero(small & (i0 + di <= i1) & (j0 + dj <= j1))
            if idx.size:
                emit(idx, (i0[idx] + di).astype(np.float64), (j0[idx] + dj).astype(np.float64))
    for t in big:
        gi, gj = np.meshgrid(np.arange(i0[t], i1[t] + 1), np.arange(j0[t], j1[t] + 1), indexing="ij")
        gi = gi.ravel().astype(np.float64)
        gj = gj.ravel().astype(np.float64)
        emit(np.full(gi.size, t), gi, gj)
    if not cols:
        return np.zeros(0, np.int64), np.zeros(0)
    return np.concatenate(cols), np.concatenate(zs)


class _Columns(object):
    """For one body, per scan column: the topmost solid run (B to T), the lowest and highest
    surface and the number of runs."""

    def __init__(self, verts, faces, grid, progress):
        x0, y0, h, nx, ny = grid
        tri = verts[faces]
        cols_all, z_all = [], []
        step = 20000
        for s in range(0, len(tri), step):
            c, z = _hits(tri[s:s + step], x0, y0, h, nx, ny, JIT)
            cols_all.append(c)
            z_all.append(z)
            progress(min(1.0, (s + step) / float(len(tri))))
        cols = np.concatenate(cols_all)
        zs = np.concatenate(z_all)
        order = np.lexsort((zs, cols))
        cols, zs = cols[order], zs[order]
        counts = np.bincount(cols, minlength=nx * ny)
        odd = (counts % 2) == 1
        self.open_columns = int(odd.sum())
        keep = ~odd[cols]
        cols, zs = cols[keep], zs[keep]
        counts = np.where(odd, 0, counts)
        ends = np.cumsum(counts)
        have = counts > 0
        n = nx * ny
        self.top = np.full(n, -np.inf)
        self.under = np.full(n, np.inf)        # bottom of the topmost run
        self.low = np.full(n, np.inf)          # lowest surface of all
        self.runs = counts // 2
        self.top[have] = zs[ends[have] - 1]
        self.under[have] = zs[ends[have] - 2]
        self.low[have] = zs[ends[have] - counts[have]]


def _offsets(reach, h):
    n = int(math.ceil(reach / h))
    i, j = np.meshgrid(np.arange(-n, n + 1), np.arange(-n, n + 1), indexing="ij")
    d = np.hypot(i, j) * h
    keep = d <= reach + 1e-9
    order = np.argsort(d[keep], kind="stable")
    return i[keep][order], j[keep][order], d[keep][order]


def _outside(solid):
    """True for empty columns connected to the edge of the grid (a bore is not outside)."""
    empty = ~solid
    if _label is not None:
        lab = _label(empty)[0]
        edge = np.unique(np.concatenate((lab[0], lab[-1], lab[:, 0], lab[:, -1])))
        return np.isin(lab, edge[edge > 0])
    out = np.zeros_like(empty)
    out[0], out[-1], out[:, 0], out[:, -1] = empty[0], empty[-1], empty[:, 0], empty[:, -1]
    while True:
        grown = out.copy()
        grown[1:] |= out[:-1]
        grown[:-1] |= out[1:]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        grown &= empty
        # sweep whole rows / columns at once so this does not take one pass per pixel
        for axis in (0, 1):
            a = np.swapaxes(grown, 0, axis)
            e = np.swapaxes(empty, 0, axis)
            for i in range(1, a.shape[0]):
                a[i] |= a[i - 1] & e[i]
            for i in range(a.shape[0] - 2, -1, -1):
                a[i] |= a[i + 1] & e[i]
        if np.array_equal(grown, out):
            return out
        out = grown


# --------------------------------------------------------------------------
# Planning
# --------------------------------------------------------------------------

def _snap_up(z, s, z_bed):
    """Next layer boundary at or above z."""
    k = math.ceil((z - z_bed - s.h0) / s.layer_height - 1e-6)
    return z_bed + s.h0 + max(0, k) * s.layer_height


def _snap(z, s, z_bed):
    k = round((z - z_bed - s.h0) / s.layer_height)
    return z_bed + s.h0 + max(0, k) * s.layer_height


def recess_layout(z0, z1, s, shade, z_bed=0.0):
    """Full-depth parts (a, b) of the recesses of a tube from z0 to z1. `shade` (0 or 1) is which
    half of the stagger the tube belongs to. a and b sit on layer boundaries."""
    d = s.depth
    if d <= 0:
        return []
    lh, flat = s.layer_height, s.flat
    total = flat + 2 * d
    lowest = z0 + lh + d                  # lowest and highest a full-depth part may start
    highest = z1 - lh - d - flat
    if highest < lowest - 1e-9:
        return []

    def start(centre):
        a = _snap(centre - flat / 2.0, s, z_bed)
        while a < lowest - 1e-9:
            a += lh
        while a > highest + 1e-9:
            a -= lh
        return a if a >= lowest - 1e-9 else None

    shift = shade * math.ceil((total + lh) / lh - 1e-9) * lh if s.stagger else 0.0
    first = start(z0 + s.recess_end + shift)
    last = start(z1 - s.recess_end - shift)
    if first is None or last is None or last - first < total + lh - 1e-9:
        one = start(0.5 * (z0 + z1))
        return [] if one is None else [(round(one, 4), round(one + flat, 4))]
    starts = [first]
    centre = z0 + s.recess_end + (s.recess_spacing * (0.5 if (shade and s.stagger) else 1.0))
    while True:
        a = start(centre)
        if a is None or a > last - total - lh + 1e-9:
            break
        if a >= starts[-1] + total + lh - 1e-9:
            starts.append(a)
        centre += s.recess_spacing
    starts.append(last)
    # a middle recess crowding an end one is left out, if the gap stays within the widest spacing
    widest = NUMBERS["recess_spacing"][2]
    for k, end in ((1, 0), (-2, -1)):
        if (len(starts) > 2 and abs(starts[k] - starts[end]) < 0.5 * s.recess_spacing
                and abs(starts[k + (1 if k > 0 else -1)] - starts[end]) <= widest + 1e-6):
            del starts[k]
    return [(round(a, 4), round(a + flat, 4)) for a in starts]


def _candidates(cols, others, solid, outside, grid, s, z_bed, progress):
    """Columns of one body where a tube fits. Returns a dict of arrays, plus why-not counts."""
    x0, y0, h, nx, ny = grid
    rr = s.footprint_radius
    ko = s.solid_outside
    closed = s.bottom == "closed"
    need = s.min_length + (s.bottom_skin if closed else 0.0)
    tall = (cols.top - cols.under) >= s.min_length - 1e-9
    why = {"tall": float(np.max(cols.top - cols.under)) if np.isfinite(cols.top).any() else 0.0,
           "footprint": 0, "fits": 0, "need": need,
           # tall enough from surface to surface, but broken by a cavity or an overhang
           "covered": bool(np.any((cols.runs > 1) & (cols.top - cols.low >= need)))}
    idx = np.flatnonzero(tall)
    if not idx.size:
        return None, why
    # 1. what is under the hole itself
    oi, oj, od = _offsets(rr + 0.75 * h, h)
    tlow = np.full(idx.size, np.inf)
    thigh = np.full(idx.size, -np.inf)
    uhigh = np.full(idx.size, -np.inf)
    ulow = np.full(idx.size, np.inf)
    single = np.ones(idx.size, bool)
    for n, off in enumerate(oi * ny + oj):
        q = idx + off
        t, u = cols.top[q], cols.under[q]
        np.minimum(tlow, t, out=tlow)
        np.maximum(thigh, t, out=thigh)
        np.maximum(uhigh, u, out=uhigh)
        np.minimum(ulow, u, out=ulow)
        single &= cols.runs[q] == 1
        if n % 32 == 0:
            progress(0.4 * n / len(od))
    ok = np.isfinite(tlow) & np.isfinite(uhigh)
    if closed:
        floor = np.where(ok, uhigh, 0.0) + s.bottom_skin
        k = np.ceil((floor - z_bed - s.h0) / s.layer_height - 1e-6)
        z0 = z_bed + s.h0 + np.maximum(k, 0) * s.layer_height
        mz0 = z0
    else:
        z0 = np.where(ok, uhigh, 0.0)
        mz0 = np.where(ok, ulow, 0.0) - 1.0
        ok &= single
    ok &= (tlow - z0) >= s.min_length - 1e-6
    why["footprint"] = int(ok.sum())
    idx, tlow, thigh, uhigh, z0, mz0 = (a[ok] for a in (idx, tlow, thigh, uhigh, z0, mz0))
    if not idx.size:
        return None, why
    mz1 = thigh + 1.0
    # 2. nothing of any other body in the mesh or anywhere above it (a needle has to get in)
    ok = np.ones(idx.size, bool)
    for other in others:
        for off in oi * ny + oj:
            q = idx + off
            ok &= ~(other.top[q] > mz0)
    # 3. solid all round, to keep_out outside the recess, at every height
    ri, rj, rd = _offsets(rr + ko + h, h)
    for n, (off, d) in enumerate(zip(ri * ny + rj, rd)):
        q = idx + off
        away = max(0.0, d - rr)
        # a surface falling away no steeper than 45 degrees is a top (or underside); steeper is a side
        ok &= cols.top[q] >= tlow - away - 0.3
        limit = uhigh + away + 0.3
        if closed:
            limit = np.maximum(limit, z0)
        ok &= cols.under[q] <= limit
        if n % 32 == 0:
            progress(0.4 + 0.5 * n / len(rd))
    why["fits"] = int(ok.sum())
    idx, tlow, thigh, z0, mz0, mz1 = (a[ok] for a in (idx, tlow, thigh, z0, mz0, mz1))
    if not idx.size:
        return None, why
    # 4. which of them are up against the outside of the part
    near = np.zeros(idx.size, bool)
    flat_out = outside.ravel()
    ei, ej, ed = _offsets(rr + ko + 2 * h + 0.6, h)
    for off, d in zip(ei * ny + ej, ed):
        if d >= rr:
            near |= flat_out[idx + off]
    feasible = np.zeros(nx * ny, bool)
    feasible[idx] = True
    edge = ~(feasible[idx - 1] & feasible[idx + 1] & feasible[idx - ny] & feasible[idx + ny])
    i, j = idx // ny, idx % ny
    return {"x": x0 + (i + 0.5 + JIT[0]) * h, "y": y0 + (j + 0.5 + JIT[1]) * h,
            "z0": z0, "z1": tlow, "surface": thigh, "mz0": mz0, "mz1": mz1,
            "edge": edge, "near": near, "idx": idx}, why


# ---- stapled pairs

def _segment_offsets(di, dj, reach, h):
    """Column offsets within `reach` of the segment from (0, 0) to (di, dj), with their distances."""
    n = int(math.ceil(reach / h))
    i, j = np.meshgrid(np.arange(min(0, di) - n, max(0, di) + n + 1),
                       np.arange(min(0, dj) - n, max(0, dj) + n + 1), indexing="ij")
    u = np.clip((i * di + j * dj) / float(di * di + dj * dj), 0.0, 1.0)
    d = np.hypot(i - u * di, j - u * dj) * h
    keep = d <= reach + 1e-9
    order = np.argsort(-d[keep], kind="stable")          # the rim first: it rejects soonest
    return i[keep][order], j[keep][order], d[keep][order]


def _pairs(cols, others, c, grid, s, z_bed, progress):
    """Pairs of candidates of one body, pair_gap apart, whose links fit. Returns a dict of arrays."""
    x0, y0, h, nx, ny = grid
    idx = c["idx"]
    closed = s.bottom == "closed"
    half = s.link_half + s.mesh_grow
    ko = s.solid_outside
    width = s.link_width
    rise = 0.5 * width + half                  # bottom link: floor to ridge
    lh = s.layer_height
    where = np.full(nx * ny, -1, np.int64)
    where[idx] = np.arange(idx.size)
    # first legs: everything up against the outside, plus an even scatter of the rest
    step = max(1, int(math.ceil(math.sqrt(idx.size / 8000.0))))
    scatter = ((idx // ny) % step == 0) & ((idx % ny) % step == 0)
    rim = c["edge"] & c["near"]
    first = np.flatnonzero(rim | scatter)
    found = []
    directions = 16
    for k in range(directions):
        angle = 2 * math.pi * k / directions
        di, dj = int(round(s.pair_gap / h * math.cos(angle))), int(round(s.pair_gap / h * math.sin(angle)))
        a = first
        b = where[idx[a] + di * ny + dj]
        ok = b >= 0
        a, b = a[ok], b[ok]
        ok = (np.abs(c["z0"][a] - c["z0"][b]) <= PAIR_TOL) & (np.abs(c["z1"][a] - c["z1"][b]) <= PAIR_TOL)
        a, b = a[ok], b[ok]
        progress(k / float(directions))
        if not a.size:
            continue
        base = idx[a]
        oi, oj, od = _segment_offsets(di, dj, half + ko + h, h)
        offs = oi * ny + oj
        under = offs[od <= half + 0.75 * h]
        tlow = np.minimum(c["z1"][a], c["z1"][b])
        thigh = np.maximum(c["surface"][a], c["surface"][b])
        uhigh = np.full(a.size, -np.inf)
        ulow = np.full(a.size, np.inf)
        single = np.ones(a.size, bool)
        for off in under:
            q = base + off
            np.minimum(tlow, cols.top[q], out=tlow)
            np.maximum(thigh, cols.top[q], out=thigh)
            np.maximum(uhigh, cols.under[q], out=uhigh)
            np.minimum(ulow, cols.under[q], out=ulow)
            single &= cols.runs[q] == 1
        good = np.isfinite(tlow) & np.isfinite(uhigh)
        z0 = np.maximum(c["z0"][a], c["z0"][b])
        if closed:
            need = np.ceil((np.where(good, uhigh, 0.0) + s.bottom_skin - z_bed - s.h0) / lh - 1e-6)
            z0 = np.maximum(z0, z_bed + s.h0 + np.maximum(need, 0) * lh)
            mz0 = z0
        else:
            z0 = np.maximum(z0, np.where(good, uhigh, 0.0))
            mz0 = np.minimum(np.minimum(c["mz0"][a], c["mz0"][b]), np.where(good, ulow, 0.0) - 1.0)
            good &= single
        groove = z_bed + s.h0 + np.floor((np.where(good, tlow, 0.0) - width - z_bed - s.h0) / lh + 1e-6) * lh
        good &= (tlow - z0 >= s.min_length - 1e-6) & (groove - (z0 + rise) >= 2 * lh - 1e-6)
        for other in others:
            for off in under:
                good &= ~(other.top[base + off] > mz0)
        keep = np.flatnonzero(good)
        for n, (off, d) in enumerate(zip(offs, od)):
            if n % 64 == 0:                                     # drop the failures as we go
                keep = keep[good[keep]]
                if not keep.size:
                    break
            q = base[keep] + off
            away = max(0.0, d - half)
            limit = uhigh[keep] + away + 0.3
            if closed:
                limit = np.maximum(limit, z0[keep])
            good[keep] &= (cols.top[q] >= tlow[keep] - away - 0.3) & (cols.under[q] <= limit)
        keep = np.flatnonzero(good)
        if not keep.size:
            continue
        a, b = a[keep], b[keep]
        found.append({"a": a, "b": b, "ax": c["x"][a], "ay": c["y"][a], "bx": c["x"][b], "by": c["y"][b],
                      "z0": z0[keep], "z1": tlow[keep], "surface": thigh[keep], "mz0": mz0[keep],
                      "mz1": thigh[keep] + 1.0, "top": groove[keep], "rim": rim[a] & rim[b]})
    if not found:
        return None
    return dict((key, np.concatenate([f[key] for f in found])) for key in found[0])


def _apart(p, n):
    """Distance from every candidate pair's segment to pair n's."""
    ax, ay, bx, by = p["ax"], p["ay"], p["bx"], p["by"]
    cx, cy, dx, dy = ax[n], ay[n], bx[n], by[n]

    def point_segment(px, py, qx, qy, rx, ry):
        vx, vy = rx - qx, ry - qy
        u = np.clip(((px - qx) * vx + (py - qy) * vy) / np.maximum(vx * vx + vy * vy, 1e-12), 0.0, 1.0)
        return np.hypot(px - qx - u * vx, py - qy - u * vy)

    d = np.minimum(np.minimum(point_segment(ax, ay, cx, cy, dx, dy), point_segment(bx, by, cx, cy, dx, dy)),
                   np.minimum(point_segment(cx, cy, ax, ay, bx, by), point_segment(dx, dy, ax, ay, bx, by)))
    s1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    s2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
    s3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
    s4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
    d[(s1 * s2 < 0) & (s3 * s4 < 0)] = 0.0
    return d


def _choose_pairs(p, count, gap, placement):
    """Which candidate pairs to use: spread by their middles, no two closer than `gap` anywhere."""
    mx, my = 0.5 * (p["ax"] + p["bx"]), 0.5 * (p["ay"] + p["by"])
    pools = [np.flatnonzero(p["rim"]), np.arange(mx.size)] if placement == "outside" else [np.arange(mx.size)]
    free = np.ones(mx.size, bool)
    best = np.full(mx.size, np.inf)
    chosen = []

    def take(n):
        chosen.append(int(n))
        free[_apart(p, n) < gap - 1e-9] = False
        np.minimum(best, np.hypot(mx - mx[n], my - my[n]), out=best)

    for pool in pools:
        while len(chosen) < count:
            left = pool[free[pool]]
            if not left.size:
                break
            if not chosen:
                d = np.hypot(mx[left] - 0.5 * (mx.min() + mx.max()), my[left] - 0.5 * (my.min() + my.max()))
                want = d.min() if (placement == "spread" and count == 1) else d.max()
                tied = left[np.abs(d - want) <= 1e-6]
                take(tied[np.lexsort((my[tied], mx[tied]))[0]])
            else:
                take(left[np.argmax(best[left])])
    if len(chosen) == 1:
        chosen = [_middle(mx, my)]
    return chosen


def _middle(x, y):
    """The candidate nearest the middle: a lone tube or staple off to one side would bend the part when it is pulled."""
    d = np.hypot(x - 0.5 * (x.min() + x.max()), y - 0.5 * (y.min() + y.max()))
    tied = np.flatnonzero(d <= d.min() + 1e-6)
    return int(tied[np.lexsort((y[tied], x[tied]))[0]])


def _farthest(x, y, pool, chosen, count, gap):
    """Add candidates from `pool`, each as far as possible from those already chosen."""
    if not pool.size or len(chosen) >= count:
        return chosen
    px, py = x[pool], y[pool]
    best = np.full(pool.size, np.inf)
    for c in chosen:
        np.minimum(best, np.hypot(px - x[c], py - y[c]), out=best)
    if not chosen:
        # start at one end: furthest from the middle, ties broken towards low X then low Y
        d = np.hypot(px - 0.5 * (px.min() + px.max()), py - 0.5 * (py.min() + py.max()))
        far = np.flatnonzero(d >= d.max() - 1e-6)
        first = far[np.lexsort((py[far], px[far]))[0]]
        chosen.append(int(pool[first]))
        np.minimum(best, np.hypot(px - px[first], py - py[first]), out=best)
    while len(chosen) < count:
        k = int(np.argmax(best))
        if best[k] < gap - 1e-9:
            break
        chosen.append(int(pool[k]))
        np.minimum(best, np.hypot(px - px[k], py - py[k]), out=best)
    return chosen


def _relax(x, y, chosen, gap, rounds=12):
    """'spread': move each tube to the middle of the area nearest to it."""
    if len(chosen) < 1:
        return chosen
    chosen = list(chosen)
    for _round in range(rounds):
        cx, cy = x[chosen], y[chosen]
        owner = np.zeros(x.size, np.int32)
        best = np.full(x.size, np.inf)
        for n in range(len(chosen)):
            d = (x - cx[n]) ** 2 + (y - cy[n]) ** 2
            closer = d < best
            owner[closer] = n
            best[closer] = d[closer]
        moved = False
        for n in range(len(chosen)):
            mine = np.flatnonzero(owner == n)
            if not mine.size:
                continue
            mx, my = x[mine].mean(), y[mine].mean()
            new = int(mine[np.argmin((x[mine] - mx) ** 2 + (y[mine] - my) ** 2)])
            rest = [c for m, c in enumerate(chosen) if m != n]
            if new != chosen[n] and all(math.hypot(x[new] - x[c], y[new] - y[c]) >= gap for c in rest):
                chosen[n] = new
                moved = True
        if not moved:
            break
    return chosen


def _shade(points, gap):
    """0 or 1 for each tube so that neighbours differ as far as two shades allow."""
    n = len(points)
    shade = [None] * n
    order = [0] if n else []
    left = set(range(1, n))
    while left:                                 # grow outwards: each next tube is nearest to one done
        k = min(left, key=lambda i: (min(math.hypot(points[i][0] - points[j][0], points[i][1] - points[j][1])
                                         for j in order), i))
        order.append(k)
        left.remove(k)
    for k in order:
        done = [j for j in range(n) if shade[j] is not None]
        if not done:
            shade[k] = 0
            continue
        near = min(done, key=lambda j: math.hypot(points[k][0] - points[j][0], points[k][1] - points[j][1]))
        shade[k] = 1 - shade[near]
    return shade


def plan(bodies, settings=None, z_bed=None, progress=None):
    """bodies: [(verts (n,3), faces (m,3))] in printer mm. z_bed: height of the bed (the first layer
    starts there); None = bottom of the lowest body. Returns Stats."""
    t0 = time.time()
    s = (settings or Settings()).copy()
    st = Stats()
    st.notes = s.validate()
    st.settings = s
    report = progress or (lambda frac, text: None)
    bodies = [(np.asarray(v, np.float64).reshape(-1, 3), np.asarray(f, np.int64).reshape(-1, 3)) for v, f in bodies]
    bodies = [(v, f) for v, f in bodies if len(f)]
    if not bodies:
        raise EpoxyLokError("EpoxyLoK: there is no model (no triangles).")
    if not all(np.isfinite(v).all() for v, _f in bodies):
        raise EpoxyLokError("EpoxyLoK: the model has broken (not finite) coordinates.")
    lo = np.min([v[f].reshape(-1, 3).min(0) for v, f in bodies], axis=0)
    hi = np.max([v[f].reshape(-1, 3).max(0) for v, f in bodies], axis=0)
    st.bbox = (tuple(float(a) for a in lo), tuple(float(a) for a in hi))
    st.z_bed = float(lo[2]) if z_bed is None else float(z_bed)
    size = hi - lo
    h = max(s.cell, math.sqrt(float(size[0] * size[1]) / s.max_cells))
    if h > 1.0:
        raise EpoxyLokError("EpoxyLoK: this model is too wide for the memory budget (%.1f mm scan steps). "
                            "Raise max_cells." % h)
    if h > s.cell + 1e-9:
        st.notes.append("Large model: scanned in %.2f mm steps to stay within the memory budget." % h)
    st.cell = h
    pad = int(math.ceil((s.footprint_radius + s.solid_outside + 2 * h + 0.6) / h)) + 3
    grid = (lo[0] - pad * h, lo[1] - pad * h, h,
            int(math.ceil(size[0] / h)) + 2 * pad + 1, int(math.ceil(size[1] / h)) + 2 * pad + 1)
    nb = len(bodies)
    report(0.01, "Starting")
    scans = []
    for n, (v, f) in enumerate(bodies):
        scans.append(_Columns(v, f, grid, lambda p, n=n: report(0.02 + 0.28 * (n + p) / nb, "Scanning the model")))
    opened = sum(c.open_columns for c in scans)
    if opened:
        st.notes.append("%d scan columns hit an open or overlapping surface and were treated as empty "
                        "(the model may not be watertight)." % opened)
    solid = np.zeros(grid[3] * grid[4], bool)
    for c in scans:
        solid |= c.runs > 0
    if not solid.any():
        raise EpoxyLokError("EpoxyLoK: nothing solid was found (is the model a closed surface?).")
    outside = _outside(solid.reshape(grid[3], grid[4]))
    found, whys = [], []
    stapled = s.join == "pairs"
    for n, c in enumerate(scans):
        others = [o for m, o in enumerate(scans) if m != n]
        share = 0.3 if stapled else 0.55
        cand, why = _candidates(c, others, solid, outside, grid, s, st.z_bed,
                                lambda p, n=n: report(0.3 + share * (n + p) / nb, "Finding where tubes fit"))
        whys.append(why)
        if cand is not None:
            cand["body"] = np.full(cand["x"].size, n)
            found.append(cand)
    if not found:
        st.notes.append(_why_nothing(whys, s))
        st.seconds = time.time() - t0
        report(1.0, "Done")
        return st
    if stapled:
        _place_pairs(st, found, scans, grid, s, report)
        st.seconds = time.time() - t0
        report(1.0, "Done")
        return st
    c = dict((k, np.concatenate([f[k] for f in found])) for k in found[0])
    report(0.88, "Placing tubes")
    x, y = c["x"], c["y"]
    everywhere = np.arange(x.size)
    if s.placement == "spread":
        chosen = _relax(x, y, _farthest(x, y, everywhere, [], s.count, s.min_gap), s.min_gap)
    else:
        rim = np.flatnonzero(c["edge"] & c["near"])
        if not rim.size:
            rim = np.flatnonzero(c["edge"])
        chosen = _farthest(x, y, rim, [], s.count, s.min_gap)
        chosen = _farthest(x, y, everywhere, chosen, s.count, s.min_gap)
        if len(chosen) == 1:
            chosen = [_middle(x, y)]
    shades = _shade([(x[k], y[k]) for k in chosen], s.min_gap) if s.stagger else [0] * len(chosen)
    for k, shade in zip(chosen, shades):
        z0, z1 = float(c["z0"][k]), float(c["z1"][k])
        st.tubes.append(Tube(x=float(x[k]), y=float(y[k]), z0=z0, z1=z1, surface=float(c["surface"][k]),
                             mz0=float(c["mz0"][k]), mz1=float(c["mz1"][k]), radius=s.radius, depth=s.depth,
                             recesses=recess_layout(z0, z1, s, shade, st.z_bed), body=int(c["body"][k]),
                             plug=0.5 * s.plug_mouth if s.plugged else 0.0, plug_depth=s.plug_depth if s.plugged else 0.0,
                             shade=shade))
    if len(st.tubes) < s.count:
        st.notes.append("Room for %d tube%s only (asked for %d): they must be %g mm apart and have %g mm of "
                        "solid outside them." % (len(st.tubes), "" if len(st.tubes) == 1 else "s", s.count,
                                                 s.min_gap, round(s.solid_outside, 2)))
    if s.recess and any(len(t.recesses) < 2 for t in st.tubes):
        st.notes.append("Some tubes are too short for two recesses; they are not counted as gripping.")
    st.seconds = time.time() - t0
    report(1.0, "Done")
    return st


def _place_pairs(st, found, scans, grid, s, report):
    pools = []
    for n, cand in enumerate(found):
        body = int(cand["body"][0])
        others = [o for m, o in enumerate(scans) if m != body]
        pool = _pairs(scans[body], others, cand, grid, s, st.z_bed,
                      lambda p, n=n: report(0.6 + 0.28 * (n + p) / len(found), "Looking for pairs"))
        if pool is not None:
            pool["body"] = np.full(pool["a"].size, body)
            pools.append(pool)
    if not pools:
        st.notes.append("No staple fits: single tubes have room, but no two spots %g mm apart have tops and "
                        "bottoms within %g mm of each other and solid for %g mm wide, %g mm deep links between "
                        "them. Try another pair_gap, a smaller link_scale, or separate tubes."
                        % (s.pair_gap, PAIR_TOL, round(s.link_width, 2), round(s.link_width, 2)))
        return
    p = dict((k, np.concatenate([f[k] for f in pools])) for k in pools[0])
    report(0.9, "Placing staples")
    chosen = _choose_pairs(p, s.count // 2, s.min_gap, s.placement)
    points = []
    for k in chosen:
        points += [(float(p["ax"][k]), float(p["ay"][k])), (float(p["bx"][k]), float(p["by"][k]))]
    half = s.link_half
    for number, k in enumerate(chosen):
        z0, z1 = float(p["z0"][k]), float(p["z1"][k])
        shoulder = z0 + 0.5 * s.link_width
        ridge = shoulder + half + s.mesh_grow
        groove = float(p["top"][k])
        shades = (0, 1) if number % 2 == 0 else (1, 0)
        for end, shade in zip((0, 1), shades):
            x, y = points[2 * number + end]
            shade = shade if s.stagger else 0
            st.tubes.append(Tube(x=x, y=y, z0=z0, z1=z1, surface=float(p["surface"][k]), mz0=float(p["mz0"][k]),
                                 mz1=float(p["mz1"][k]), radius=s.radius, depth=s.depth,
                                 recesses=recess_layout(ridge, groove, s, shade, st.z_bed),
                                 body=int(p["body"][k]), shade=shade, pair=number))
        st.links.append(Link(a=2 * number, b=2 * number + 1, ax=points[2 * number][0], ay=points[2 * number][1],
                             bx=points[2 * number + 1][0], by=points[2 * number + 1][1], z0=z0,
                             shoulder=shoulder, ridge=ridge, top=groove, z1=z1, surface=float(p["surface"][k]),
                             mz0=float(p["mz0"][k]), mz1=float(p["mz1"][k]), half=half, width=s.link_width))
    if len(st.tubes) < s.count:
        st.notes.append("Room for %d staple%s only (asked for %d): tubes and links of different staples must be "
                        "%g mm apart and have %g mm of solid outside them."
                        % (len(chosen), "" if len(chosen) == 1 else "s", s.count // 2, s.min_gap,
                           round(s.solid_outside, 2)))


def _why_nothing(whys, s):
    text = _why(whys, s)
    if s.plugged:
        text = (text.replace("Try a smaller tube", "Try a narrower Plug width (plug_mouth), or screwed-in rods")
                .replace(", or recesses off", "").replace("(hole, recess and", "(plug and"))
    return text


def _why(whys, s):
    tall = max(w["tall"] for w in whys)
    need = whys[0]["need"]
    if tall < need - 1e-6 and any(w["covered"] for w in whys):
        return ("Covered or hollow: the only tall places have an overhang or a cavity across them, so no %g mm "
                "of unbroken solid is open to the sky (the most is %.1f mm). Turn the part, or lower Shortest "
                "tube (min_length)." % (round(need, 2), max(0.0, tall)))
    if tall < need - 1e-6:
        return ("The model is too short: a tube needs %g mm of unbroken solid under the top and the most "
                "there is is %.1f mm. Lower Shortest tube (min_length)." % (round(need, 2), max(0.0, tall)))
    if not any(w["footprint"] for w in whys):
        extra = " An open bottom also needs no cavity under the tube." if s.bottom == "open" else ""
        return ("Too thin, covered or hollow: no spot has %g mm of solid under the whole %.1f mm width of a "
                "hole, open to the sky. Try a smaller tube, a shorter Shortest tube, or recesses off.%s"
                % (round(need, 2), 2 * s.footprint_radius, extra))
    return ("Too thin: a tube needs a solid column %.1f mm across (hole, recess and %g mm of solid round them). "
            "Try a smaller tube, a smaller keep-out, or recesses off."
            % (2 * (s.footprint_radius + s.solid_outside), round(s.solid_outside, 2)))


# --------------------------------------------------------------------------
# Mesh
# --------------------------------------------------------------------------

def tube_mesh(tube, sides, grow=0.0):
    """Closed, outward-facing mesh of one tube. The polygon is circumscribed, so its flat-to-flat
    size is the wanted size. Returns (verts, faces)."""
    n = int(sides)
    ang = 2 * math.pi * np.arange(n) / n
    k = 1.0 / math.cos(math.pi / n)
    prof = tube.profile(grow)
    verts = np.empty((len(prof) * n + 2, 3))
    for row, (z, r) in enumerate(prof):
        verts[row * n:(row + 1) * n, 0] = tube.x + r * k * np.cos(ang)
        verts[row * n:(row + 1) * n, 1] = tube.y + r * k * np.sin(ang)
        verts[row * n:(row + 1) * n, 2] = z
    bottom, top = len(prof) * n, len(prof) * n + 1
    verts[bottom] = (tube.x, tube.y, prof[0][0])
    verts[top] = (tube.x, tube.y, prof[-1][0])
    i = np.arange(n)
    j = (i + 1) % n
    faces = [np.stack([np.full(n, bottom), j, i], 1)]
    for row in range(len(prof) - 1):
        a, b = row * n, (row + 1) * n
        faces.append(np.stack([a + i, a + j, b + j], 1))
        faces.append(np.stack([a + i, b + j, b + i], 1))
    last = (len(prof) - 1) * n
    faces.append(np.stack([np.full(n, top), last + i, last + j], 1))
    return verts, np.concatenate(faces)


def _ear_clip(points, loop):
    """Triangles (counter-clockwise) of a simple counter-clockwise polygon given as vertex numbers."""
    ids = list(loop)
    out = []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    while len(ids) > 3:
        n = len(ids)
        P = points[ids]
        best = None
        for i in range(n):
            a, b, c = P[i - 1], P[i], P[(i + 1) % n]
            area = cross(a, b, c)
            if area <= 1e-10:
                continue
            u = (b[0] - a[0]) * (P[:, 1] - a[1]) - (b[1] - a[1]) * (P[:, 0] - a[0])
            v = (c[0] - b[0]) * (P[:, 1] - b[1]) - (c[1] - b[1]) * (P[:, 0] - b[0])
            w = (a[0] - c[0]) * (P[:, 1] - c[1]) - (a[1] - c[1]) * (P[:, 0] - c[0])
            inside = (u >= -1e-10) & (v >= -1e-10) & (w >= -1e-10)
            inside[[i - 1, i, (i + 1) % n]] = False
            if inside.any():
                continue
            # the fattest ear keeps slivers away
            sides = (np.hypot(*(b - a)), np.hypot(*(c - b)), np.hypot(*(a - c)))
            score = area / max(sides) ** 2
            if best is None or score > best[0]:
                best = (score, i)
        if best is None:
            raise EpoxyLokError("EpoxyLoK: could not build the floor of a link.")
        i = best[1]
        out.append((ids[i - 1], ids[i], ids[(i + 1) % n]))
        del ids[i]
    out.append(tuple(ids))
    return out


def pair_mesh(tube_a, tube_b, link, sides, grow=0.0):
    """One closed, outward-facing body for a stapled pair: the true union of both legs, the bottom
    "house" channel and the top groove. Returns (verts, faces)."""
    n = int(sides) + int(sides) % 2
    k = 1.0 / math.cos(math.pi / n)
    A = np.array([link.ax, link.ay])
    u = np.array([link.bx - link.ax, link.by - link.ay])
    L = float(np.hypot(*u))
    u = u / L
    v = np.array([-u[1], u[0]])
    half = link.half + grow
    leg = (tube_a.radius + grow) * k
    if half < leg - 1e-9 or L < 2 * max(half, leg):
        raise EpoxyLokError("EpoxyLoK: the links are too small for these legs.")
    local, zs = [], []
    faces = []

    def add(x, y, z):
        local.append((x, y))
        zs.append(z)
        return len(local) - 1

    def loop(rho, z):
        """The outline of channel + legs: two arcs joined by two straight edges at y = +-rho.
        rho >= leg radius is a capsule; rho = 0 pinches it into two circles."""
        pinched = rho <= 1e-9
        theta = 0.5 * math.pi if rho >= leg else math.asin(max(0.0, rho) / leg)
        radius = max(rho, leg)
        ids = []
        for centre, start in ((0.0, theta), (L, math.pi + theta)):
            arc = []
            for i in range(n + 1):
                if pinched and i == n:
                    arc.append(arc[0])
                    break
                a = start + (2 * math.pi - 2 * theta) * i / n
                arc.append(add(centre + radius * math.cos(a), radius * math.sin(a), z))
            ids += arc
        return ids

    def wall(low, high):
        m = len(low)
        for i in range(m):
            j = (i + 1) % m
            for tri in ((low[i], low[j], high[j]), (low[i], high[j], high[i])):
                if len(set(tri)) == 3:
                    faces.append(tri)

    # bottom channel: floor, straight sides, 45 degree roof closing into the two legs
    floor = loop(half, link.mz0)
    faces.extend((floor[0], floor[i + 1], floor[i]) for i in range(1, len(floor) - 1))
    previous = loop(half, link.shoulder)
    wall(floor, previous)
    steps = [leg] if half > leg + 1e-6 else []
    steps += [leg * f for f in (0.85, 0.65, 0.45, 0.22, 0.0)]
    for rho in steps:
        nxt = loop(rho, link.shoulder + (half - rho))
        wall(previous, nxt)
        previous = nxt
    ridge = link.shoulder + half
    # the two legs, from the ridge to the floor of the top groove
    rings = []
    for tube, centre, turn, start in ((tube_a, 0.0, 0.0, previous[:n]), (tube_b, L, math.pi, previous[n + 1:2 * n + 1])):
        below = list(start)
        pts = [(z, r) for z, r in tube.profile(grow) if ridge + 1e-6 < z < link.top - 1e-6]
        pts.append((link.top, tube.radius + grow))
        for z, r in pts:
            ring = [add(centre + r * k * math.cos(turn + 2 * math.pi * i / n),
                        r * k * math.sin(turn + 2 * math.pi * i / n), z) for i in range(n)]
            wall(below, ring)
            below = ring
        rings.append(below)
    ra, rb = rings
    # floor of the groove: a capsule with the two legs cut out of it, in two halves
    groove = loop(half, link.top)
    ca, cb = groove[:n + 1], groove[n + 1:]
    m = n // 2
    upper = ([ca[m]] + [ra[i] for i in range(m, -1, -1)] + [rb[0]] + [rb[i] for i in range(n - 1, m - 1, -1)]
             + cb[m:] + ca[:m])
    lower = (ca[m:] + cb[:m + 1] + [rb[i] for i in range(m, -1, -1)] + [ra[0]]
             + [ra[i] for i in range(n - 1, m - 1, -1)])
    pts2 = np.array(local)
    for poly in (upper, lower):
        faces.extend((a, c, b) for a, b, c in _ear_clip(pts2, poly))     # facing down
    top = loop(half, link.mz1)
    wall(groove, top)
    faces.extend((top[0], top[i], top[i + 1]) for i in range(1, len(top) - 1))
    local = np.array(local)
    xy = A + local[:, 0:1] * u + local[:, 1:2] * v
    return np.column_stack([xy, np.array(zs)]), np.array(faces, np.int64)


def tubes_mesh(stats):
    """Everything as one mesh: a closed body per tube, or per stapled pair. Returns (verts, faces)."""
    s = stats.settings
    bodies = [pair_mesh(stats.tubes[k.a], stats.tubes[k.b], k, s.sides, s.mesh_grow) for k in stats.links]
    if not stats.links:
        bodies = [tube_mesh(t, s.sides, s.mesh_grow) for t in stats.tubes]
    verts, faces, base = [], [], 0
    for v, f in bodies:
        verts.append(v)
        faces.append(f + base)
        base += len(v)
    if not verts:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    return np.concatenate(verts), np.concatenate(faces)


def read_stl(path):
    """(verts, faces) from a binary or ASCII STL."""
    with open(path, "rb") as fh:
        data = fh.read()
    count = struct.unpack("<I", data[80:84])[0] if len(data) >= 84 else -1
    if count >= 0 and len(data) == 84 + 50 * count:
        rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]),
                            offset=84, count=count)
        tri = rec["v"].astype(np.float64).reshape(-1, 3)
    else:
        nums = re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data.decode("ascii", "replace"))
        if not nums or len(nums) % 3:
            raise EpoxyLokError("EpoxyLoK: %s is not an STL file I can read." % os.path.basename(path))
        try:
            tri = np.array(nums, dtype=np.float64)
        except ValueError:
            raise EpoxyLokError("EpoxyLoK: %s has a broken number in it." % os.path.basename(path))
    if not len(tri):
        raise EpoxyLokError("EpoxyLoK: %s has no triangles." % os.path.basename(path))
    return tri, np.arange(len(tri)).reshape(-1, 3)


def write_stl(path, verts, faces):
    tri = np.asarray(verts, np.float64)[np.asarray(faces, np.int64)]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    rec = np.zeros(len(tri), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["n"], rec["v"] = n, tri
    with open(path, "wb") as fh:
        fh.write(b"EpoxyLoK tubes".ljust(80, b" "))
        fh.write(struct.pack("<I", len(tri)))
        fh.write(rec.tobytes())


# --------------------------------------------------------------------------
# Checking a sliced file
# --------------------------------------------------------------------------

_ARG = re.compile(r"([XYZEFIJR])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
BINS = 36


def _moves(lines, progress=None):
    """Every extruding move: (layer mark number or None, z, x0, y0, x1, y1, is_arc_piece, type)."""
    x = y = z = e = 0.0
    abs_e = abs_xyz = True
    layer = None
    kind = ""
    count = 0
    for line in lines:
        count += 1
        if progress and count % 100000 == 0:
            progress(count)
        c = line[:1]
        if c == ";" or (c == " " and line.lstrip()[:1] == ";"):
            s = line.strip()
            if s.startswith(";LAYER:"):
                try:
                    layer = int(s[7:])
                except ValueError:
                    pass
            elif s == ";LAYER_CHANGE" or s.startswith("; CHANGE_LAYER"):
                layer = 0 if layer is None else layer + 1
            else:
                low = s.lower()
                for head in (";type:", "; feature:", ";feature:"):
                    if low.startswith(head):
                        kind = low[len(head):].strip()
            continue
        if c != "G" and c != "M":
            line = line.lstrip().upper()
            c = line[:1]
            if c != "G" and c != "M":
                continue
        k = line.find(";")
        code = line if k < 0 else line[:k]
        parts = code.split()
        if not parts:
            continue
        head = parts[0]
        if head in ("G1", "G0", "G2", "G3", "G00", "G01", "G02", "G03"):
            args = {}
            for p in parts[1:]:
                try:
                    args[p[0]] = float(p[1:])
                except ValueError:
                    args = dict((a, float(b)) for a, b in _ARG.findall(code[len(head):]))
                    break
            if abs_xyz:
                nx = args.get("X", x)
                ny = args.get("Y", y)
                nz = args.get("Z", z)
            else:
                nx, ny, nz = x + args.get("X", 0.0), y + args.get("Y", 0.0), z + args.get("Z", 0.0)
            de = 0.0
            if "E" in args:
                if abs_e and abs_xyz:
                    de = args["E"] - e
                    e = args["E"]
                else:
                    de = args["E"]
                    e += de
            arc = head in ("G2", "G3", "G02", "G03")
            if de > 0 and (nx != x or ny != y or arc):
                if arc:
                    pts = _arc(x, y, nx, ny, args, head in ("G2", "G02"))
                    for a, b in zip(pts, pts[1:]):
                        yield layer, nz, a[0], a[1], b[0], b[1], kind
                else:
                    yield layer, nz, x, y, nx, ny, kind
            x, y, z = nx, ny, nz
        elif head == "G90":
            abs_xyz = True
        elif head == "G91":
            abs_xyz = False
        elif head == "M82":
            abs_e = True
        elif head == "M83":
            abs_e = False
        elif head == "G92":
            args = dict((a, float(b)) for a, b in _ARG.findall(code[3:]))
            if "E" in args:
                e = args["E"]
            if not args:
                e = 0.0


def _arc(x0, y0, x1, y1, args, clockwise):
    if "I" in args or "J" in args:
        cx, cy = x0 + args.get("I", 0.0), y0 + args.get("J", 0.0)
    elif "R" in args:
        r = args["R"]
        dx, dy = x1 - x0, y1 - y0
        q = math.hypot(dx, dy)
        if q < 1e-9:
            return [(x0, y0), (x1, y1)]
        h = math.sqrt(max(0.0, r * r - q * q / 4.0))
        sign = (-1.0 if clockwise else 1.0) * (1.0 if r > 0 else -1.0)
        cx, cy = x0 + dx / 2 - sign * h * dy / q, y0 + dy / 2 + sign * h * dx / q
    else:
        return [(x0, y0), (x1, y1)]
    r = math.hypot(x0 - cx, y0 - cy)
    a0 = math.atan2(y0 - cy, x0 - cx)
    a1 = math.atan2(y1 - cy, x1 - cx)
    if clockwise:
        while a1 >= a0 - 1e-9:
            a1 -= 2 * math.pi
    else:
        while a1 <= a0 + 1e-9:
            a1 += 2 * math.pi
    n = max(2, int(abs(a1 - a0) * r / 0.3) + 1)
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n)]
    pts.append((x1, y1))
    return pts


def find_offset(lines, bbox):
    """(dx, dy) from model coordinates to file coordinates, assuming the slicer moved the model
    without turning it: middle of the printed walls minus middle of the model."""
    x0 = y0 = math.inf
    x1 = y1 = -math.inf
    for layer, z, ax, ay, bx, by, kind in _moves(lines):
        if "outer" in kind or "external" in kind:
            x0, x1 = min(x0, ax, bx), max(x1, ax, bx)
            y0, y1 = min(y0, ay, by), max(y1, ay, by)
    if not math.isfinite(x0):
        raise EpoxyLokError("EpoxyLoK: this file has no outer wall markers, so give the offset (--offset X Y).")
    return (0.5 * (x0 + x1) - 0.5 * (bbox[0][0] + bbox[1][0]), 0.5 * (y0 + y1) - 0.5 * (bbox[0][1] + bbox[1][1]))


class TubeCheck(object):
    def __init__(self, number):
        self.number = number
        self.verdict = "ok"        # ok / blocked / no wall / recess missing / not found
        self.z = None              # height of the first fault, mm above the bed
        self.layers = 0
        self.radius_plain = None   # measured radius of the wall line away from recesses
        self.radius_recess = None  # and at full recess depth
        self.bad_layers = 0

    def as_dict(self):
        return dict(self.__dict__)


class LinkCheck(object):
    def __init__(self, number):
        self.number = number
        self.verdict = "ok"      # ok / bottom link blocked / top groove blocked / no wall / not found
        self.z = None
        self.bad_layers = 0
        self.faults = []         # every kind found: (verdict, first height, layers)

    def as_dict(self):
        return dict(self.__dict__)


class CheckResult(object):
    def __init__(self):
        self.links = []
        self.tubes = []
        self.seconds = 0.0

    @property
    def ok(self):
        return bool(self.tubes) and all(t.verdict == "ok" for t in self.tubes + self.links)

    def as_dict(self):
        return {"ok": self.ok, "tubes": [t.as_dict() for t in self.tubes],
                "links": [k.as_dict() for k in self.links], "seconds": round(self.seconds, 2)}

    def human(self):
        if not self.tubes:
            return "EpoxyLoK: there are no tubes to check."
        lines = []
        good = sum(t.verdict == "ok" for t in self.tubes)
        lines.append("EpoxyLoK slice check: %d of %d tubes ok." % (good, len(self.tubes)))
        for t in self.tubes:
            sizes = ""
            if t.radius_plain is not None:
                sizes = ", wall line %.2f mm from the centre" % t.radius_plain
                if t.radius_recess is not None:
                    sizes += " and %.2f mm at the recesses" % t.radius_recess
            if t.verdict == "ok":
                text = "ok (%d layers%s)" % (t.layers, sizes)
            elif t.verdict == "blocked":
                text = "BLOCKED at %.1f mm: plastic is printed inside the hole (%d layers)." % (t.z, t.bad_layers)
            elif t.verdict == "no wall":
                text = ("NO WALL at %.1f mm: nothing rings the hole (%d layers). Epoxy would run into the infill."
                        % (t.z, t.bad_layers))
            elif t.verdict == "recess missing":
                text = "RECESS MISSING at %.1f mm: the wall does not step out." % t.z
            elif t.verdict == "taper missing":
                text = "TAPER MISSING at %.1f mm: the hole is too narrow there for its plug (%d layers)." % (t.z, t.bad_layers)
            else:
                text = "NOT FOUND: the file has no layers at this tube's height."
            lines.append("  tube %d: %s" % (t.number, text))
        for k in self.links:
            if k.verdict == "ok":
                text = "both links ok (bottom channel clear, top groove open)"
            elif k.verdict == "not found":
                text = "NOT FOUND: the file has no layers at the height of a link."
            else:
                text = " ".join(("NO WALL round a link at %.1f mm (%d layers)." if kind == "no wall" else
                                 kind.upper() + " at %.1f mm (%d layers).") % (z, n) for kind, z, n in k.faults)
            lines.append("  staple %d: %s" % (k.number, text))
        if not self.ok:
            lines.append("Check that the file was sliced with these tubes in place, and has not moved since.")
        return "\n".join(lines)


def _point_segment(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    u = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - u * dx, py - ay - u * dy)


def _segment_distance(p, q):
    ax, ay, bx, by = p
    cx, cy, dx, dy = q
    s1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    s2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
    s3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
    s4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
    if s1 * s2 < 0 and s3 * s4 < 0:
        return 0.0
    return min(_point_segment(ax, ay, cx, cy, dx, dy), _point_segment(bx, by, cx, cy, dx, dy),
               _point_segment(cx, cy, ax, ay, bx, by), _point_segment(dx, dy, ax, ay, bx, by))


def _slot_walled(segments, axis, radius, lw):
    """Share of the outline (capsule of `radius` round `axis`) that has a line next to it."""
    ax, ay, bx, by = axis
    L = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / L, (by - ay) / L
    outline = []
    steps = max(2, int(L / 0.5))
    for i in range(steps + 1):
        x = L * i / steps
        outline += [(x, radius), (x, -radius)]
    for i in range(1, 12):
        a = math.pi / 2 + math.pi * i / 12
        outline += [(radius * math.cos(a), radius * math.sin(a)), (L - radius * math.cos(a), radius * math.sin(a))]
    pts = np.array([(ax + x * ux - y * uy, ay + x * uy + y * ux) for x, y in outline])
    best = np.full(len(pts), np.inf)
    for sx, sy, ex, ey in segments:
        dx, dy = ex - sx, ey - sy
        t = np.clip(((pts[:, 0] - sx) * dx + (pts[:, 1] - sy) * dy) / max(dx * dx + dy * dy, 1e-12), 0.0, 1.0)
        np.minimum(best, np.hypot(pts[:, 0] - sx - t * dx, pts[:, 1] - sy - t * dy), out=best)
    return float(np.mean(best <= 0.6 * lw))


def check_gcode(lines, tubes, settings, offset=(0.0, 0.0), z_bed=0.0, progress=None, links=()):
    """Read a sliced file (list of lines, or any iterable of lines) and see, layer by layer, that
    each hole is empty, has a wall round it and steps out at its recesses. `offset` is added to
    tube x, y to get file coordinates."""
    t0 = time.time()
    s = settings
    lw = s.line_width
    result = CheckResult()
    if not tubes:
        return result
    reach = max(max(t.radius + t.depth, t.plug) for t in tubes) + 2.0 * lw
    size = 2.0 * reach
    buckets = {}
    centres = []
    axes, link_buckets = [], {}
    for n, k in enumerate(links):
        axis = (k.ax + offset[0], k.ay + offset[1], k.bx + offset[0], k.by + offset[1])
        axes.append(axis)
        pad = k.half + 2.0 * lw
        for i in range(int(math.floor((min(axis[0], axis[2]) - pad) / size)),
                       int(math.floor((max(axis[0], axis[2]) + pad) / size)) + 1):
            for j in range(int(math.floor((min(axis[1], axis[3]) - pad) / size)),
                           int(math.floor((max(axis[1], axis[3]) + pad) / size)) + 1):
                link_buckets.setdefault((i, j), []).append(n)
    link_near = [dict() for _ in links]           # layer -> [closest distance to the axis, lines nearby]
    for n, t in enumerate(tubes):
        cx, cy = t.x + offset[0], t.y + offset[1]
        centres.append((cx, cy))
        for i in range(int(math.floor((cx - reach) / size)), int(math.floor((cx + reach) / size)) + 1):
            for j in range(int(math.floor((cy - reach) / size)), int(math.floor((cy + reach) / size)) + 1):
                buckets.setdefault((i, j), []).append(n)
    far = max([reach] + [k.half + 2.0 * lw for k in links])
    bx0 = min(c[0] for c in centres) - far
    bx1 = max(c[0] for c in centres) + far
    by0 = min(c[1] for c in centres) - far
    by1 = max(c[1] for c in centres) + far
    layers = set()
    near = [dict() for _ in tubes]        # z -> [closest distance, per-angle closest distance]
    z_of_layer = {}
    raft = False
    marked = False
    early = []
    for layer, z, ax, ay, bx, by, kind in _moves(lines, progress):
        z = round(z, 3)
        if layer is None:
            early.append(z)              # start-code purge lines, or a file with no layer marks
        else:
            marked = True
            raft = raft or layer < 0
            z_of_layer.setdefault(layer, z)
        if (ax < bx0 and bx < bx0) or (ax > bx1 and bx > bx1) or (ay < by0 and by < by0) or (ay > by1 and by > by1):
            if layer is not None or not marked:
                layers.add((layer is not None, z))
            continue
        layers.add((layer is not None, z))
        if marked and layer is None:
            continue
        i0, i1 = sorted((int(math.floor(ax / size)), int(math.floor(bx / size))))
        j0, j1 = sorted((int(math.floor(ay / size)), int(math.floor(by / size))))
        if i0 == i1 and j0 == j1:
            todo = buckets.get((i0, j0), ())
        else:
            todo = set()
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    todo.update(buckets.get((i, j), ()))
        if links:
            found = set()
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    found.update(link_buckets.get((i, j), ()))
            for n in found:
                d = _segment_distance(axes[n], (ax, ay, bx, by))
                if d <= links[n].half + 2.0 * lw:
                    rec = link_near[n].setdefault((layer is not None, z), [math.inf, []])
                    rec[0] = min(rec[0], d)
                    rec[1].append((ax, ay, bx, by))
        for n in todo:
            cx, cy = centres[n]
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            u = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((cx - ax) * dx + (cy - ay) * dy) / L2))
            d = math.hypot(ax + u * dx - cx, ay + u * dy - cy)
            if d > reach:
                continue
            rec = near[n].get((layer is not None, z))
            if rec is None:
                rec = near[n][(layer is not None, z)] = [math.inf, [math.inf] * BINS]
            if d < rec[0]:
                rec[0] = d
            # sample the part of the segment that is within reach, to see how far round it goes
            L = math.sqrt(L2)
            if L <= 0:
                continue
            half = math.sqrt(max(0.0, reach * reach - d * d)) / L
            foot = ((cx - ax) * dx + (cy - ay) * dy) / L2
            lo, hi = max(0.0, foot - half), min(1.0, foot + half)
            if hi <= lo:
                continue
            steps = int((hi - lo) * L / 0.1) + 1
            angles = rec[1]
            for k in range(steps + 1):
                v = lo + (hi - lo) * k / steps
                px, py = ax + v * dx - cx, ay + v * dy - cy
                r = math.hypot(px, py)
                b = int((math.atan2(py, px) + math.pi) / (2 * math.pi) * BINS) % BINS
                if r < angles[b]:
                    angles[b] = r
    zs = sorted(z for in_layer, z in layers if in_layer == marked)
    shift = z_bed * -1.0
    if raft and 0 in z_of_layer:
        shift = (z_of_layer[0] - s.h0) - z_bed
    heights = []
    prev = None
    for z in zs:
        h = z - prev if prev is not None and 0 < z - prev < 3 * s.layer_height else (
            min(z, s.h0) if prev is None else s.layer_height)
        heights.append((z, z - 0.5 * h))
        prev = z
    empty = [math.inf, [math.inf] * BINS]
    for n, t in enumerate(tubes):
        out = TubeCheck(n + 1)
        faults = {"blocked": [], "no wall": [], "recess missing": [], "taper missing": []}
        plain, deep = [], []
        seen_recess = [False] * len(t.recesses)
        d_full = t.depth
        for z, mid in heights:
            zm = mid - shift            # in plan coordinates
            if zm <= t.z0 + 1e-6 or zm >= t.surface - 1e-6:
                continue
            inner, angles = near[n].get((marked, z), empty)
            rho = t.radius_at(zm)
            height = zm - z_bed
            if inner < t.radius - lw / 3.0:
                faults["blocked"].append(height)
                out.layers += 1
                continue
            if zm >= t.z1 - 1e-6:          # sloped mouth: only has to be clear
                continue
            out.layers += 1
            if t.pair is not None and links:
                k = links[t.pair]
                if zm <= k.ridge + 0.5 * s.layer_height or zm >= k.top - 1e-6:
                    continue               # inside a link: the link check looks at these layers
            if inner < rho - lw / 3.0:
                faults["taper missing" if t.plug else "recess missing"].append(height)
                continue
            want = rho + 0.5 * lw
            ring = [r for r in angles if r <= want + 0.55 * lw]
            if len(ring) < 0.8 * BINS:
                faults["no wall"].append(height)
                continue
            got = float(np.median(ring))
            if t.recesses:
                full = [k for k, (a, b) in enumerate(t.recesses) if a - 1e-6 < zm < b + 1e-6]
                if full:
                    deep.append(got)
                    seen_recess[full[0]] = True
                    if got < t.radius + 0.5 * lw + 0.6 * d_full:
                        faults["recess missing"].append(height)
                elif rho <= t.radius + 1e-6:
                    plain.append(got)
            elif rho <= t.radius + 1e-6:
                plain.append(got)
        if plain:
            out.radius_plain = round(float(np.median(plain)), 3)
        if deep:
            out.radius_recess = round(float(np.median(deep)), 3)
        if out.layers == 0:
            out.verdict = "not found"
        else:
            for kind in ("blocked", "no wall", "recess missing", "taper missing"):
                if faults[kind]:
                    out.verdict, out.z, out.bad_layers = kind, round(faults[kind][0], 3), len(faults[kind])
                    break
            if out.verdict == "ok" and not all(seen_recess):
                missing = seen_recess.index(False)
                out.verdict, out.z, out.bad_layers = "recess missing", round(t.recesses[missing][0] - z_bed, 3), 1
            top_wanted = t.z1 - z_bed - 2 * s.layer_height
            if out.verdict == "ok" and (not heights or heights[-1][1] - shift - z_bed < top_wanted):
                out.verdict = "not found"
        result.tubes.append(out)
    for n, k in enumerate(links):
        out = LinkCheck(n + 1)
        faults = {"bottom link blocked": [], "top groove blocked": [], "no wall": []}
        seen = [0, 0]
        for z, mid in heights:
            zm = mid - shift
            if zm <= k.z0 + 1e-6 or zm >= k.surface - 1e-6:
                continue
            top = zm > k.top
            want = k.half_at(zm)
            if want <= lw / 3.0:
                continue
            seen[1 if top else 0] += 1
            inner, segs = link_near[n].get((marked, z), (math.inf, []))
            if inner < want - lw / 3.0:
                faults["top groove blocked" if top else "bottom link blocked"].append(zm - z_bed)
            elif (zm < k.z1 and (top or zm < k.shoulder)
                  and _slot_walled(segs, axes[n], want + 0.5 * lw, lw) < 0.85):
                faults["no wall"].append(zm - z_bed)
        if not all(seen) or not heights or heights[-1][1] - shift < k.z1 - 2 * s.layer_height:
            out.verdict = "not found"
        out.faults = [(kind, round(faults[kind][0], 3), len(faults[kind]))
                      for kind in ("bottom link blocked", "top groove blocked", "no wall") if faults[kind]]
        if out.faults:
            out.verdict, out.z, out.bad_layers = out.faults[0]
        result.links.append(out)
    result.seconds = time.time() - t0
    return result


def load_report(path):
    """(tubes, Settings, z_bed, bbox, links) from a --json report."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        s = Settings(**data["settings"])
        s.validate()
        tubes = [Tube(**dict((k, v) for k, v in t.items() if k in Tube.KEYS)) for t in data["tubes"]]
        links = [Link(**dict((k, v) for k, v in one.items() if k in Link.KEYS)) for one in data.get("links", [])]
        return tubes, s, float(data.get("z_bed", 0.0)), data.get("bbox"), links
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise EpoxyLokError("EpoxyLoK: %s is not a tube report I can read (%s)." % (os.path.basename(path), exc))


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

class _Heartbeat(object):
    """A line on stderr while long work goes on, so it never looks hung."""

    def __init__(self, every=2.0):
        self.every, self.t0 = every, time.time()
        self.last = self.t0

    def __call__(self, frac, text=None):
        now = time.time()
        if now - self.last >= self.every:
            self.last = now
            what = "%s %d %%" % (text, int(100 * frac)) if text else "read %d lines" % frac
            sys.stderr.write("EpoxyLoK: working, %s (%.0f s)\n" % (what, now - self.t0))
            sys.stderr.flush()


def build_parser():
    ap = argparse.ArgumentParser(prog="engine.py", description="EpoxyLoK: recessed epoxy tubes for 3D prints. "
                                 "Work in progress; simulated only. " + PATENT_NOTICE)
    ap.add_argument("model", nargs="?", help="model STL (mm, Z up)")
    ap.add_argument("-o", "--out", help="write the tube mesh here (binary STL)")
    ap.add_argument("--json", help="write the plan (or the check) here")
    ap.add_argument("--check", metavar="GCODE", help="check a sliced file against a plan")
    ap.add_argument("--tubes", metavar="REPORT", help="the --json report of the plan (with --check)")
    ap.add_argument("--offset", nargs=2, type=float, metavar=("X", "Y"),
                    help="file position minus model position (default: worked out from the outer walls)")
    ap.add_argument("--version", action="version", version="EpoxyLoK %s (built %s)" % (__version__, __build_date__))
    for key, (default, low, high, text) in NUMBERS.items():
        ap.add_argument("--" + key.replace("_", "-"), type=float, default=None,
                        help="%s [%g; %g to %g]" % (text, default, low, high))
    ap.add_argument("--no-recess", dest="recess", action="store_false", default=None, help="smooth tubes")
    ap.add_argument("--no-stagger", dest="stagger", action="store_false", default=None,
                    help="same recess heights in every tube")
    ap.add_argument("--fill", choices=CHOICES["fill"], default=None, help="epoxy, or M3 threaded rod")
    ap.add_argument("--rod-ends", choices=CHOICES["rod_ends"], default=None, help="epoxy taper plugs, or screwed in")
    ap.add_argument("--bottom", choices=CHOICES["bottom"], default=None)
    ap.add_argument("--placement", choices=CHOICES["placement"], default=None)
    ap.add_argument("--join", choices=CHOICES["join"], default=None, help="separate tubes, or stapled pairs")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        if a.check:
            if not a.tubes:
                ap.error("--check needs --tubes report.json")
            tubes, s, z_bed, bbox, links = load_report(a.tubes)
            with open(a.check, encoding="utf-8", errors="replace") as fh:
                lines = fh.read().split("\n")
            offset = tuple(a.offset) if a.offset else find_offset(lines, bbox)
            beat = _Heartbeat()
            res = check_gcode(lines, tubes, s, offset=offset, z_bed=z_bed, progress=beat, links=links)
            print(res.human())
            if a.json:
                with open(a.json, "w", encoding="utf-8") as fh:
                    json.dump(res.as_dict(), fh, indent=1)
            return 0 if res.ok else 3
        if not a.model:
            ap.error("give a model STL, or --check")
        kw = dict((k, getattr(a, k)) for k in list(NUMBERS) + list(CHOICES) + list(FLAGS)
                  if getattr(a, k, None) is not None)
        verts, faces = read_stl(a.model)
        st = plan([(verts, faces)], Settings(**kw), progress=_Heartbeat())
        print(st.human())
        if a.json:
            with open(a.json, "w", encoding="utf-8") as fh:
                json.dump(st.as_dict(), fh, indent=1)
        if not st.tubes:
            return 2
        if a.out:
            write_stl(a.out, *tubes_mesh(st))
            print("Tube mesh written to %s. In PrusaSlicer or OrcaSlicer add it to the part as a negative volume." % a.out)
        return 0
    except (EpoxyLokError, OSError) as exc:
        sys.stderr.write("%s\n" % exc)
        return 1
    except KeyboardInterrupt:
        sys.stderr.write("EpoxyLoK: stopped.\n")
        return 130


if __name__ == "__main__":
    sys.exit(main())
