#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Independent checker for FlatLock output.

Compares an original G-code file with the FlatLock-processed one using its own
small G-code reader (it shares no code with the engine) and reports whether the
promises in HOW_FLATLOCK_WORKS.md hold:

  1. same number of lines, nothing but E and F numbers changed,
  2. every move goes to exactly the same place,
  3. only inner-wall extrusion changed; outer walls, infill, retractions did not,
  4. changed inner walls use only the allowed flow factors,
  5. fat beads are slowed so plastic per second does not go up,
  6. where a changed wall sits on a changed wall, fat is always over thin.

Usage:  python3 tools/verify.py original.gcode processed.gcode [--amplitude 25] [--first 50]
Exit code 0 = all checks passed.
"""
import argparse
import math
import re
import sys

WORD = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
TYPE = re.compile(r"^;\s*(?:TYPE|FEATURE)\s*:\s*(.*?)\s*$", re.I)
EF = re.compile(r"(?<![A-Za-z])[EeFf]\s*[-+]?(?:\d+\.?\d*|\.\d+)")
INNER = {"perimeter", "inner wall", "wall-inner", "internal perimeter"}
OUTER = {"external perimeter", "outer wall", "wall-outer"}


def read(path):
    with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as fh:
        return fh.readlines()


class Machine(object):
    """Tracks one file's state line by line."""

    def __init__(self, rule=None):
        self.x = self.y = self.z = 0.0
        self.e = 0.0
        self.m_rel = None       # last M82 / M83
        self.last_rel = False   # whichever of G90/G91/M82/M83 came last
        self.ambiguous = None   # line text where firmwares would disagree about E
        self.rule = rule        # "sticky", "last" or None (unknown firmware)
        self.rel = False
        self.f = None
        self.kind = "other"
        self.layer = 0
        self.seen_extrusion = False

    def step(self, line):
        """Returns (is_move, x0, y0, x1, y1, de, feed) for this line."""
        s = line.strip()
        if s.startswith(";"):
            m = TYPE.match(s)
            if m:
                name = m.group(1).lower()
                self.kind = "inner" if name in INNER else ("outer" if name in OUTER else "other")
            if s.startswith(";LAYER:") or ((s.startswith(";LAYER_CHANGE") or s.startswith("; CHANGE_LAYER"))
                                           and (self.seen_extrusion or self.layer == 0)):
                self.layer += 1
                self.seen_extrusion = False
            return None
        code = s.split(";", 1)[0].strip()
        m = re.match(r"([GMgm])0*(\d+)(?![\d.])", code)
        if not m:
            return None
        cmd = m.group(1).upper() + m.group(2)
        words = dict((k.upper(), float(v)) for k, v in WORD.findall(code[m.end():]))
        if cmd in ("G0", "G1", "G2", "G3"):
            x0, y0 = self.x, self.y
            if "X" in words:
                self.x = self.x + words["X"] if self.rel else words["X"]
            if "Y" in words:
                self.y = self.y + words["Y"] if self.rel else words["Y"]
            if "Z" in words:
                self.z = self.z + words["Z"] if self.rel else words["Z"]
            de = 0.0
            if "E" in words:
                sticky = self.rel or bool(self.m_rel)       # Klipper, RepRapFirmware, Marlin 1
                relative = sticky
                if sticky != self.last_rel:                 # Marlin 2 reads it the other way
                    if self.rule == "last":
                        relative = self.last_rel
                    elif self.rule != "sticky" and self.ambiguous is None:
                        self.ambiguous = s
                if relative:
                    de = words["E"]
                    self.e += de
                else:
                    de = words["E"] - self.e
                    self.e = words["E"]
            if "F" in words:
                self.f = words["F"]
            if de > 1e-9 and (self.x != x0 or self.y != y0):
                self.seen_extrusion = True
            return (x0, y0, self.x, self.y, de, self.f)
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
        return None


def firmware_rule(lines):
    """PrusaSlicer and OrcaSlicer note the firmware type in the file. It decides what a
    G90 means for E while M83 is active."""
    for line in lines:
        if line.startswith(";") and "gcode_flavor" in line and "=" in line:
            return "last" if line.split("=", 1)[1].strip().lower() == "marlin2" else "sticky"
    return None


def trace(line, move):
    """Points every 0.1 mm along a move (straight line, or G2/G3 arc with I/J)."""
    x0, y0, x1, y1 = move[:4]
    code = line.split(";", 1)[0]
    words = dict((k.upper(), float(v)) for k, v in WORD.findall(code))
    pts = []
    g = int(words.get("G", 1))
    if g in (2, 3) and ("I" in words or "J" in words):
        cx, cy = x0 + words.get("I", 0.0), y0 + words.get("J", 0.0)
        r = math.hypot(x0 - cx, y0 - cy)
        a0 = math.atan2(y0 - cy, x0 - cx)
        a1 = math.atan2(y1 - cy, x1 - cx)
        sweep = (a0 - a1) if g == 2 else (a1 - a0)
        if sweep <= 1e-9:
            sweep += 2 * math.pi
        if g == 2:
            sweep = -sweep
        steps = int(abs(sweep) * r / 0.1) + 1
        for q in range(steps + 1):
            ang = a0 + sweep * q / float(steps)
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    else:
        steps = int(math.hypot(x1 - x0, y1 - y0) / 0.1) + 1
        for q in range(steps + 1):
            t = q / float(steps)
            pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    return pts


def verify(original, processed, amplitude=0.25, first_scale=0.5, slow=True, quiet=False):
    a = read(original)
    b = read(processed)
    problems = []
    info = {}

    def bad(text):
        if len(problems) < 25:
            problems.append(text)

    # the summary comment FlatLock adds at the end is the only allowed extra
    # (Cura writes its own settings block after it)
    b = [t for t in b if not (t.startswith("; FlatLock") or t.startswith("; flatlock_"))]
    if len(b) != len(a):
        bad("line count differs (%d -> %d)" % (len(a), len(b)))

    allowed = sorted(set([1.0, 1 + amplitude, 1 - amplitude,
                          1 + amplitude * first_scale, 1 - amplitude * first_scale]))
    rule = firmware_rule(a)
    ma, mb = Machine(rule), Machine(rule)
    counts = {"lines": len(a), "changed_lines": 0, "inner_changed": 0, "fat": 0, "thin": 0}
    e_in = e_out = 0.0
    inner_in = inner_out = 0.0
    signs = {}          # layer -> {cell: sign}
    max_vol_ratio = 0.0
    for n, (la, lb) in enumerate(zip(a, b), 1):
        if la != lb:
            counts["changed_lines"] += 1
            ca = la.split(";", 1)
            cb = lb.split(";", 1)
            sa = " ".join(EF.sub("", ca[0]).split())
            sb = " ".join(EF.sub("", cb[0]).split())
            if sa != sb or ca[1:] != cb[1:]:
                bad("line %d: something other than E/F changed:\n    %r\n    %r" % (n, la, lb))
        ra = ma.step(la)
        rb = mb.step(lb)
        if (ra is None) != (rb is None):
            bad("line %d: command type differs" % n)
            continue
        if ra is None:
            continue
        if ra[:4] != rb[:4] or ma.z != mb.z:
            bad("line %d: position differs" % n)
        de_a, de_b = ra[4], rb[4]
        fa, fb = ra[5], rb[5]
        moved = ra[0] != ra[2] or ra[1] != ra[3]
        length = math.hypot(ra[2] - ra[0], ra[3] - ra[1])
        if de_a > 1e-9:
            e_in += de_a
            e_out += de_b
        if ma.kind == "inner" and de_a > 1e-9 and moved:
            inner_in += de_a
            inner_out += de_b
            ratio = de_b / de_a
            tol = 2.5e-5 / de_a + 1e-4
            near = min(allowed, key=lambda v: abs(v - ratio))
            if abs(near - ratio) > tol:
                bad("line %d: inner-wall flow factor %.4f is not one of %s" % (n, ratio, allowed))
            if abs(near - 1.0) > 1e-9:
                counts["inner_changed"] += 1
                sign = 1 if near > 1 else -1
                counts["fat" if sign > 0 else "thin"] += 1
                cells = signs.setdefault(ma.layer, {})
                for px, py in trace(la, ra):
                    cells[(int(math.floor(px / 0.2)), int(math.floor(py / 0.2)))] = sign
                if fa and fb:
                    vol = (fb * de_b) / (fa * de_a)
                    max_vol_ratio = max(max_vol_ratio, vol)
                    if sign > 0 and slow and vol > 1.01 + 5e-5 / de_a:
                        bad("line %d: fat bead not slowed (plastic per second x%.3f)" % (n, vol))
                    if sign < 0 and abs(fb - fa) > 0.6:
                        bad("line %d: thin bead speed changed (%s -> %s)" % (n, fa, fb))
            elif fa is not None and fb is not None and abs(fa - fb) > 0.6 and moved and de_a > 2e-4:
                bad("line %d: unchanged inner wall has a different speed (%s -> %s)" % (n, fa, fb))
        else:
            if abs(de_a - de_b) > 2.5e-5:
                bad("line %d (%s): extrusion changed outside an inner wall: %.5f -> %.5f"
                    % (n, ma.kind, de_a, de_b))
            if moved and fa is not None and fb is not None and abs(fa - fb) > 0.6:
                bad("line %d (%s): speed changed outside an inner wall: %s -> %s" % (n, ma.kind, fa, fb))
    if ma.ambiguous is not None:
        bad("the file uses G90/G91 after M82/M83 and then extrudes (%r): firmwares read that "
            "differently, so this check cannot vouch for it" % ma.ambiguous[:50])
    # fat must sit on thin
    same = opposite = 0
    for layer in sorted(signs):
        below = signs.get(layer - 1)
        if not below:
            continue
        for key, sign in signs[layer].items():
            other = below.get(key)
            if other is None:
                continue
            if other == sign:
                same += 1
            else:
                opposite += 1
    if same > 0.005 * max(1, same + opposite):
        bad("fat-over-fat or thin-over-thin stacking found in %d of %d overlapping spots"
            % (same, same + opposite))
    info.update(counts)
    info["total_plastic_change_pct"] = 100.0 * (e_out - e_in) / e_in if e_in else 0.0
    info["inner_wall_plastic_change_pct"] = 100.0 * (inner_out - inner_in) / inner_in if inner_in else 0.0
    info["stack_opposite"] = opposite
    info["stack_same"] = same
    info["layers_with_changes"] = len(signs)
    info["max_plastic_per_second_ratio"] = max_vol_ratio
    if not quiet:
        for key in sorted(info):
            print("  %-32s %s" % (key, ("%.4f" % info[key]) if isinstance(info[key], float) else info[key]))
        for text in problems:
            print("  PROBLEM: " + text)
        print("  RESULT: %s" % ("PASS" if not problems else "FAIL (%d shown)" % len(problems)))
    return (not problems), info, problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original")
    ap.add_argument("processed")
    ap.add_argument("--amplitude", type=float, default=25.0)
    ap.add_argument("--first", type=float, default=50.0, help="first inner wall share of amplitude, percent")
    ap.add_argument("--no-slow", action="store_true")
    args = ap.parse_args()
    ok, _info, _problems = verify(args.original, args.processed, args.amplitude / 100.0,
                                  args.first / 100.0, not args.no_slow)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
