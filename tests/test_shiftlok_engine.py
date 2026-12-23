# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Engine tests. Run with:  python3 -m unittest discover -s tests -v"""
import gzip
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import gen_shiftlok as gen  # noqa: E402
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("verify_shiftlok", os.path.join(ROOT, "tools", "shiftlok", "verify.py"))
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)
from shiftlok import engine  # noqa: E402


def run(text, **kw):
    s = engine.Settings()
    for key, value in kw.items():
        setattr(s, key, value)
    eng = engine.Engine(s)
    out = "".join(eng.process(text.splitlines(True)))
    engine._sanity(eng.stats)
    return out, eng.stats


def check(case, before, after):
    """Run the independent checker on two G-code texts. Returns its result."""
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, "a.gcode"), os.path.join(tmp, "b.gcode")
        for path, text in ((a, before), (b, after)):
            with open(path, "w", newline="") as fh:
                fh.write(text)
        return verify.verify(a, b, quiet=True)


def walls(before, after, layer, spacing=0.4, size=30.0, centre=100.0):
    """What happened to each wall of a square tower on one layer.
    Returns {depth: (height above the layer's normal Z, flow factor)}; depth 0 = outer wall."""
    z = [m["z"] for m in gen.moves(before) if m["layer"] == layer and m["de"] > 0 and m["len"] > 1][0]
    orig = {}
    for m in gen.moves(before):
        if m["layer"] == layer and m["de"] > 0 and m["len"] > 1 and m["kind"] in ("inner", "outer"):
            depth = int(round((size / 2.0 - max(abs(m["x"] - centre), abs(m["y"] - centre))) / spacing))
            orig.setdefault(depth, []).append(m["de"] / m["len"])
    result = {}
    for m in gen.moves(after):
        if m["layer"] == layer and m["de"] > 0 and m["len"] > 1 and m["kind"] in ("inner", "outer"):
            depth = int(round((size / 2.0 - max(abs(m["x"] - centre), abs(m["y"] - centre))) / spacing))
            got = (round(m["z"] - z, 3), round((m["de"] / m["len"]) / orig[depth][0], 2))
            result.setdefault(depth, set()).add(got)
    for depth, values in result.items():
        assert len(values) == 1, (layer, depth, values)
    return dict((d, list(v)[0]) for d, v in result.items())


FLAT = (0.0, 1.0)
RAISED = (0.1, 1.0)
FIRST = (0.1, 1.5)
HALF = (0.0, 0.5)


class Flavours(unittest.TestCase):
    def check_flavour(self, flavour, relative):
        src = gen.tower(flavour, walls=4, layers=12, relative=relative)
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0, "%s: nothing changed" % flavour)
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])
        self.assertGreater(res["raised_mm"], 1000)
        self.assertEqual(res["gap_mm"], 0)
        self.assertEqual(res["uncapped_mm"], 0)
        self.assertLess(abs(res["inner_change"]), 0.001)

    def test_all_flavours_relative(self):
        for flavour in gen.FLAVOURS:
            with self.subTest(flavour=flavour):
                self.check_flavour(flavour, True)

    def test_all_flavours_absolute(self):
        for flavour in gen.FLAVOURS:
            with self.subTest(flavour=flavour):
                self.check_flavour(flavour, False)


class Pattern(unittest.TestCase):
    def test_four_walls(self):
        src = gen.tower("prusa", walls=4, layers=10)
        out, _stats = run(src)
        self.assertEqual(walls(src, out, 1), {0: FLAT, 1: FLAT, 2: FLAT, 3: FLAT})
        # layer 2: the first raised bead fills one and a half layers
        self.assertEqual(walls(src, out, 2), {0: FLAT, 1: FIRST, 2: FLAT, 3: FIRST})
        for layer in (3, 4, 5, 6, 7, 8):
            self.assertEqual(walls(src, out, layer), {0: FLAT, 1: RAISED, 2: FLAT, 3: RAISED})
        # the end G-code of the last layer uses relative moves, so the wall is
        # finished one layer early: half beads at the normal height
        self.assertEqual(walls(src, out, 9), {0: FLAT, 1: HALF, 2: FLAT, 3: HALF})
        self.assertEqual(walls(src, out, 10), {0: FLAT, 1: FLAT, 2: FLAT, 3: FLAT})

    def test_even_walls(self):
        src = gen.tower("prusa", walls=4, layers=10)
        out, _stats = run(src, raise_walls="even")
        self.assertEqual(walls(src, out, 2), {0: FLAT, 1: FLAT, 2: FIRST, 3: FLAT})
        self.assertEqual(walls(src, out, 5), {0: FLAT, 1: FLAT, 2: RAISED, 3: FLAT})
        self.assertEqual(walls(src, out, 9), {0: FLAT, 1: FLAT, 2: HALF, 3: FLAT})
        self.assertTrue(check(self, src, out)["ok"])

    def test_two_walls(self):
        src = gen.tower("prusa", walls=2, layers=8)
        out, _stats = run(src)
        self.assertEqual(walls(src, out, 4), {0: FLAT, 1: RAISED})
        self.assertTrue(check(self, src, out)["ok"])

    def test_two_walls_even_changes_nothing(self):
        src = gen.tower("prusa", walls=2, layers=8)
        out, stats = run(src, raise_walls="even")
        self.assertEqual(src, out)
        self.assertEqual(stats.changed_mm, 0)
        self.assertIn("none of it qualified", stats.human())

    def test_one_wall_changes_nothing(self):
        src = gen.tower("prusa", walls=1, layers=8)
        out, stats = run(src)
        self.assertEqual(src, out)
        self.assertIn("no inner walls", stats.human())

    def test_sloped_wall_left_alone(self):
        src = gen.tower("prusa", walls=4, layers=10, taper=0.3)
        out, stats = run(src)
        self.assertEqual(src, out)
        self.assertEqual(stats.raised_mm, 0)

    def test_gentle_slope_still_works(self):
        src = gen.tower("prusa", walls=4, layers=10, taper=0.02)
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        self.assertTrue(check(self, src, out)["ok"])

    def test_wall_with_nothing_above_is_finished_flat(self):
        # layers 7 and up are a smaller square, so the wall of layer 6 has nothing above it
        src = gen.tower("prusa", walls=4, layers=12, top_step=6)
        out, _stats = run(src)
        self.assertEqual(walls(src, out, 5)[1], RAISED)
        self.assertEqual(walls(src, out, 6)[1], HALF)
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])
        self.assertEqual(res["uncapped_mm"], 0)

    def test_wall_that_disappears_is_finished_flat(self):
        # from layer 6 up the innermost wall (3) is gone
        src = gen.tower("prusa", walls=4, layers=12, fewer_walls_from=5)
        out, _stats = run(src)
        self.assertEqual(walls(src, out, 4), {0: FLAT, 1: RAISED, 2: FLAT, 3: RAISED})
        self.assertEqual(walls(src, out, 5), {0: FLAT, 1: RAISED, 2: FLAT, 3: HALF})
        self.assertEqual(walls(src, out, 6), {0: FLAT, 1: RAISED, 2: FLAT})
        self.assertTrue(check(self, src, out)["ok"])

    def test_off_switch(self):
        src = gen.tower("prusa", walls=4, layers=6)
        self.assertEqual(run(src, enabled=False)[0], src)

    def test_start_layer(self):
        src = gen.tower("prusa", walls=4, layers=10)
        out, _stats = run(src, start_layer=5)
        self.assertEqual(walls(src, out, 4), {0: FLAT, 1: FLAT, 2: FLAT, 3: FLAT})
        self.assertEqual(walls(src, out, 5), {0: FLAT, 1: FIRST, 2: FLAT, 3: FIRST})

    def test_short_stretches_are_not_raised(self):
        src = gen.tower("prusa", walls=4, layers=8)
        out, stats = run(src, min_run=50.0)          # validate() caps this at 50 mm; every loop is longer
        self.assertGreater(stats.raised_mm, 0)
        small = gen.tower("prusa", walls=3, layers=8, size=3.0)
        out, stats = run(small, min_run=20.0)
        self.assertEqual(small, out)
        self.assertGreater(stats.skipped.get("stretch too short to raise", 0), 0)

    def test_filament_285(self):
        src = gen.tower("cura", walls=4, layers=8, filament=2.85)
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        self.assertAlmostEqual(stats.spacing, 0.4, places=2)

    def test_changing_layer_heights(self):
        heights = [0.2, 0.2, 0.3, 0.3, 0.12, 0.12, 0.2, 0.28, 0.16, 0.2, 0.2, 0.2]
        for flavour, relative in (("prusa", True), ("cura", False)):
            with self.subTest(flavour=flavour):
                src = gen.tower(flavour, walls=4, layers=12, heights=heights, relative=relative)
                out, stats = run(src)
                self.assertGreater(stats.raised_mm, 0)
                res = check(self, src, out)
                self.assertTrue(res["ok"], res["problems"])
                self.assertEqual(res["gap_mm"], 0)
        # a raised wall never stands higher than half of the thinner neighbouring layer
        z = {}
        for m in gen.moves(src):
            if m["de"] > 0 and m["len"] > 1:
                z.setdefault(m["layer"], m["z"])
        for m in gen.moves(out):
            if m["de"] > 0 and m["len"] > 1 and m["kind"] == "inner" and m["z"] > z[m["layer"]] + 1e-6:
                self.assertLessEqual(m["z"], z[m["layer"]] + 0.5 * (z[m["layer"] + 1] - z[m["layer"]]) + 1e-6)


class Order(unittest.TestCase):
    def test_raised_walls_are_printed_last(self):
        for flavour in gen.FLAVOURS:
            with self.subTest(flavour=flavour):
                src = gen.tower(flavour, walls=4, layers=8)
                out, _stats = run(src)
                z = {}
                for m in gen.moves(src):
                    if m["de"] > 0 and m["len"] > 1:
                        z.setdefault(m["layer"], m["z"])
                seen_raised = set()
                count = 0
                for m in gen.moves(out):
                    if not (m["de"] > 0 and m["len"] > 1):
                        continue
                    if m["z"] > z[m["layer"]] + 1e-6:
                        seen_raised.add(m["layer"])
                        count += 1
                    else:
                        self.assertNotIn(m["layer"], seen_raised,
                                         "line %d prints at normal height after a raised wall" % (m["n"] + 1))
                self.assertGreater(count, 20)

    def test_nozzle_never_goes_back_down(self):
        # after the raised walls, the next thing that lowers Z must not exist: Z only rises
        src = gen.tower("prusa", walls=4, layers=8, zhop=0.4)
        out, _stats = run(src)
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])
        lines = out.splitlines()
        for i, line in enumerate(lines):
            if line.startswith(";SHIFTLOK_RAISED_WALLS_END"):
                zs = [float(v) for v in re.findall(r"Z([\d.]+)", "\n".join(lines[i - 30:i]))]
                nxt = re.search(r"Z([\d.]+)", "\n".join(lines[i:i + 8]))
                self.assertIsNotNone(nxt)
                self.assertGreaterEqual(float(nxt.group(1)) + 1e-9, min(zs[-1:]))


class Speed(unittest.TestCase):
    def test_thick_first_beads_slowed_and_speed_restored(self):
        for flavour in ("prusa", "cura"):
            with self.subTest(flavour=flavour):
                src = gen.tower(flavour, walls=4, layers=8)
                out, _stats = run(src)
                thick = normal = 0
                for m in gen.moves(out):
                    if m["de"] > 0 and m["len"] > 1 and m["kind"] == "inner":
                        if m["layer"] == 2 and m["z"] > 0.45:
                            self.assertAlmostEqual(m["f"], 3600 / 1.5, delta=1.0)
                            thick += 1
                        else:
                            self.assertEqual(m["f"], 3600)
                            normal += 1
                    elif m["de"] > 0 and m["len"] > 1:
                        self.assertIn(m["f"], (1800, 4800), "a wall speed leaked into line %d" % (m["n"] + 1))
                self.assertGreater(thick, 4)
                self.assertGreater(normal, 50)
                self.assertTrue(check(self, src, out)["ok"])

    def test_no_slow(self):
        src = gen.tower("prusa", walls=4, layers=8)
        out, _stats = run(src, slow_thick=False)
        for m in gen.moves(out):
            if m["de"] > 0 and m["len"] > 1 and m["kind"] == "inner":
                self.assertEqual(m["f"], 3600)
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])
        self.assertTrue(any("not slowed" in n for n in res["notes"]))


class Retraction(unittest.TestCase):
    def test_layer_that_ends_pulled_back(self):
        for relative in (True, False):
            with self.subTest(relative=relative):
                src = gen.tower("prusa", walls=4, layers=8, end_primed=False, relative=relative)
                out, _stats = run(src)
                res = check(self, src, out)
                self.assertTrue(res["ok"], res["problems"])

    def test_zhop_at_the_end_of_the_layer(self):
        for primed in (True, False):
            with self.subTest(primed=primed):
                src = gen.tower("cura", walls=4, layers=8, zhop=0.4, end_primed=primed, relative=False)
                out, _stats = run(src)
                res = check(self, src, out)
                self.assertTrue(res["ok"], res["problems"])

    def test_firmware_retraction(self):
        src = gen.tower("prusa", walls=4, layers=8, retract="fw")
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        self.assertEqual(out.count("G10\n"), out.count("G11\n"))
        self.assertGreater(out.count("G10\n"), src.count("G10\n"))
        self.assertNotRegex(out, r"G1 E-")
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])

    def test_file_without_retraction_gets_none(self):
        src = gen.tower("prusa", walls=4, layers=8, retract=None)
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        self.assertNotRegex(out, r"G1 E-")
        self.assertNotIn("G10", out)
        self.assertTrue(check(self, src, out)["ok"])


class Objects(unittest.TestCase):
    def owner_check(self, out, start, end):
        current = None
        checked = 0
        for line in out.splitlines():
            m = start(line)
            if m is not None:
                self.assertIsNone(current, "an object was started inside another one")
                current = m
                continue
            if end(line):
                current = None
                continue
            if line.startswith("G1 X") and " E" in line and "E-" not in line:
                x = float(re.search(r"X([\d.]+)", line).group(1))
                want = 0 if x < 125.0 else 1
                self.assertEqual(current, want, "a wall of tower %d is printed while object %s is open: %s"
                                 % (want, current, line))
                checked += 1
        self.assertGreater(checked, 100)

    def test_klipper_cancel_object_markers(self):
        src = gen.tower("orca", walls=4, layers=8, copies=2, objects="klipper")
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        self.owner_check(
            out,
            lambda s: int(s.rsplit("_", 1)[1]) if s.startswith("EXCLUDE_OBJECT_START") else None,
            lambda s: s.startswith("EXCLUDE_OBJECT_END"))
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])

    def test_marlin_cancel_object_markers(self):
        src = gen.tower("prusa", walls=4, layers=8, copies=2, objects="m486")
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        self.owner_check(
            out,
            lambda s: int(s[6:]) if (s.startswith("M486 S") and not s.startswith("M486 S-")) else None,
            lambda s: s.startswith("M486 S-1"))
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])

    def test_walls_of_another_tool_are_left_alone(self):
        # inner walls with tool 0, then the infill with tool 1: at the end of the layer
        # the wrong filament is loaded, so nothing may be moved there
        src = gen.tower("prusa", walls=4, layers=8)
        src = src.replace(";TYPE:Solid infill\n", "T1\n;TYPE:Solid infill\n").replace(";LAYER_CHANGE\n", ";LAYER_CHANGE\nT0\n")
        out, stats = run(src)
        self.assertEqual(stats.raised_mm, 0)
        self.assertEqual(src, out)


class Arcs(unittest.TestCase):
    def test_round_walls(self):
        for relative in (True, False):
            with self.subTest(relative=relative):
                src = gen.ring("prusa", walls=4, layers=10, relative=relative)
                out, stats = run(src)
                self.assertGreater(stats.raised_mm, 500)
                self.assertIn("G3 ", out)
                res = check(self, src, out)
                self.assertTrue(res["ok"], res["problems"])
                self.assertEqual(res["gap_mm"], 0)

    def test_arc_with_a_wall_above_only_part_of_it_is_split(self):
        for relative in (True, False):
            with self.subTest(relative=relative):
                src = gen.ring("prusa", walls=4, layers=12, half_from=6, relative=relative)
                out, stats = run(src)
                self.assertGreater(stats.raised_mm, 500)
                res = check(self, src, out)
                self.assertTrue(res["ok"], res["problems"])
                self.assertLess(res["gap_mm"], 12.0)
                self.assertLess(res["uncapped_mm"], 2.0)
                # more arcs than before: some were cut in two
                self.assertGreater(len(re.findall(r"^G3 ", out, re.M)), len(re.findall(r"^G3 ", src, re.M)))


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    @staticmethod
    def read(path):
        with open(path, "r", newline="") as fh:
            return fh.read()

    def path(self, name, text=None, newline=""):
        p = os.path.join(self.tmp, name)
        if text is not None:
            with open(p, "w", newline=newline) as fh:
                fh.write(text)
        return p

    def test_in_place_and_idempotent(self):
        p = self.path("a.gcode", gen.tower("prusa", walls=4, layers=8))
        stats = engine.process_file(p)
        self.assertGreater(stats.raised_mm, 0)
        first = self.read(p)
        self.assertIn("; Shift-LoK", first)
        self.assertIn("shiftlok_inner_wall_plastic_change", first)
        stats2 = engine.process_file(p)
        self.assertTrue(stats2.already)
        self.assertEqual(first, self.read(p))
        self.assertFalse(os.path.exists(p + ".shiftlok.tmp"))

    def test_crlf_kept(self):
        p = self.path("a.gcode", gen.tower("prusa", walls=4, layers=8, newline="\r\n"))
        engine.process_file(p)
        with open(p, "rb") as fh:
            data = fh.read()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.assertIn(b"; Shift-LoK", data)
        self.assertIn(b";SHIFTLOK_RAISED_WALLS_START", data)

    def test_untouched_when_nothing_to_do(self):
        text = gen.tower("prusa", walls=1, layers=8)
        p = self.path("a.gcode", text)
        engine.process_file(p)
        self.assertEqual(text, self.read(p))

    def test_binary_gcode_refused(self):
        p = os.path.join(self.tmp, "a.bgcode")
        with open(p, "wb") as fh:
            fh.write(b"GCDE\x01\x00\x00\x00binary")
        with self.assertRaises(engine.ShiftLokError):
            engine.process_file(p)
        with open(p, "rb") as fh:
            self.assertEqual(fh.read(), b"GCDE\x01\x00\x00\x00binary")

    def test_sanity_check_aborts_and_keeps_file(self):
        text = gen.tower("prusa", walls=4, layers=8)
        p = self.path("a.gcode", text)
        old = engine.SANITY_LIMIT
        engine.SANITY_LIMIT = -1.0
        try:
            with self.assertRaises(engine.ShiftLokError):
                engine.process_file(p)
        finally:
            engine.SANITY_LIMIT = old
        self.assertEqual(text, self.read(p))
        self.assertFalse(os.path.exists(p + ".shiftlok.tmp"))

    def test_chunks_like_cura(self):
        text = gen.tower("cura", walls=4, layers=8, relative=False)
        chunks = []
        cur = ""
        for line in text.splitlines(True):
            if line.startswith(";LAYER:") and cur:
                chunks.append(cur)
                cur = ""
            cur += line
        chunks.append(cur)
        out, stats = engine.process_chunks(chunks)
        self.assertEqual(len(out), len(chunks))
        self.assertGreater(stats.raised_mm, 0)
        self.assertIn("; Shift-LoK", out[-1])
        # every layer keeps its own chunk: the raised walls stay inside the layer they belong to
        for before, after in zip(chunks, out):
            self.assertEqual(before.splitlines()[0], after.splitlines()[0])
            self.assertEqual(after.count(";LAYER:"), before.count(";LAYER:"))
        res = check(self, text, "".join(out))
        self.assertTrue(res["ok"], res["problems"])
        again, stats2 = engine.process_chunks(out)
        self.assertTrue(stats2.already)
        self.assertEqual(again, out)

    def test_settings_file(self):
        ini = self.path("shiftlok.ini", "raised_walls = even\nslow_thick_beads = no\nstart_layer = 4\nenabled = yes\n")
        s = engine.load_settings(ini)
        self.assertEqual(s.raise_walls, "even")
        self.assertFalse(s.slow_thick)
        self.assertEqual(s.start_layer, 4)
        bad = self.path("bad.ini", "raised_walls = sideways\n")
        with self.assertRaises(engine.ShiftLokError):
            engine.load_settings(bad)

    def test_command_line(self):
        p = self.path("a.gcode", gen.tower("orca", walls=4, layers=8))
        script = os.path.join(ROOT, "shiftlok", "engine.py")
        env = dict(os.environ, SHIFTLOK_HOME=self.tmp)
        r = subprocess.run([sys.executable, script, p, "--walls", "even"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("raised", r.stdout)
        self.assertIn("raised walls 2, 4, 6", self.read(p))
        r = subprocess.run([sys.executable, script, "--version"], capture_output=True, text=True)
        self.assertIn(engine.__version__, r.stdout)
        self.assertIn("WORK IN PROGRESS", r.stdout)
        r = subprocess.run([sys.executable, script, os.path.join(self.tmp, "missing.gcode")],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1)


def insert_after(text, marker, nth, extra):
    """Insert `extra` (a line) after the nth line that starts with `marker`."""
    out = []
    seen = 0
    for line in text.splitlines(True):
        out.append(line)
        if line.startswith(marker):
            seen += 1
            if seen == nth:
                out.append(extra + "\n")
    return "".join(out)


class Hardening(unittest.TestCase):
    """Unusual G-code that must be refused or handled, never guessed at."""

    def test_g90_after_m83_refused_when_firmware_unknown(self):
        src = insert_after(gen.tower("prusa", walls=4, layers=8), ";LAYER_CHANGE", 4, "G90")
        with self.assertRaises(engine.ShiftLokError) as ctx:
            run(src)
        self.assertIn("G90", str(ctx.exception))

    def test_g90_after_m83_follows_the_firmware_when_known(self):
        plain = gen.tower("prusa", walls=4, layers=8)
        src = insert_after(plain, ";LAYER_CHANGE", 4, "G90")
        out, stats = run(src, e_mode_rule="sticky")          # Klipper, RepRapFirmware, Marlin 1
        want, _ = run(plain)
        self.assertEqual(out.replace("G90\n", "", 2), want.replace("G90\n", "", 1))
        self.assertGreater(stats.raised_mm, 0)
        run(src, e_mode_rule="last")                         # Marlin 2: must at least not crash

    def test_firmware_is_read_from_the_file(self):
        src = insert_after(gen.tower("prusa", walls=4, layers=8), ";LAYER_CHANGE", 4, "G90")
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "a.gcode")
            with open(p, "w", newline="") as fh:
                fh.write(src + "; gcode_flavor = klipper\n")
            self.assertGreater(engine.process_file(p).raised_mm, 0)
            with open(p, "w", newline="") as fh:
                fh.write(src)
            with self.assertRaises(engine.ShiftLokError):
                engine.process_file(p)
            with open(p, newline="") as fh:
                self.assertEqual(fh.read(), src)

    def test_layers_with_relative_moves_are_left_alone(self):
        # a G91 block in layer 5: that layer and the one below it are not raised,
        # because nobody can be sure where Z ends up
        src = insert_after(gen.tower("cura", walls=4, layers=10, relative=False), ";LAYER:", 5,
                           "G91\nG1 Z0.4\nG1 Z-0.4\nG90")
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        self.assertEqual(walls(src, out, 3)[1], RAISED)
        self.assertEqual(walls(src, out, 4)[1], HALF)
        self.assertEqual(walls(src, out, 5)[1], FLAT)
        self.assertEqual(walls(src, out, 6)[1], FIRST)
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])

    def test_already_processed_is_noticed_far_from_the_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "a.gcode")
            with open(p, "w", newline="") as fh:
                fh.write(gen.tower("cura", walls=4, layers=8))
            engine.process_file(p)
            with open(p, "a", newline="") as fh:
                fh.write((";SETTING_3 " + "y" * 70 + "\n") * 120)
            with open(p, newline="") as fh:
                before = fh.read()
            self.assertTrue(engine.process_file(p).already)
            with open(p, newline="") as fh:
                self.assertEqual(before, fh.read())

    def test_parenthesised_comments_are_not_read_as_numbers(self):
        src = gen.tower("prusa", walls=4, layers=8).replace("G1 F3600\n", "G1 F3600 (E99 F100)\n")
        self.assertIn("(E99 F100)", src)
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        self.assertEqual(src.count("G1 F3600 (E99 F100)\n"), out.count("G1 F3600 (E99 F100)\n"))
        # the wall speed is taken from the real F word (3600), not the one in the comment
        self.assertIn(" F2400", out)
        self.assertNotRegex(out.replace("(E99 F100)", ""), r" F(100|67|66\.7)\b")
        self.assertTrue(check(self, src.replace(" (E99 F100)", ""), out.replace(" (E99 F100)", ""))["ok"])

    def test_scientific_notation_refused(self):
        src = insert_after(gen.tower("prusa", walls=4, layers=6), ";TYPE:Perimeter", 3, "G1 X101 Y101 E1.2e-03")
        with self.assertRaises(engine.ShiftLokError):
            run(src)

    def test_numbered_lines_refused(self):
        src = insert_after(gen.tower("prusa", walls=4, layers=6), ";TYPE:Perimeter", 3, "N12 G1 X101 Y101 E0.01*55")
        with self.assertRaises(engine.ShiftLokError):
            run(src)

    def test_prime_inside_a_wall(self):
        src = gen.tower("cura", walls=4, layers=8, relative=False)
        out_lines = []
        for line in src.splitlines(True):
            out_lines.append(line)
            if line.startswith("G1 F3600 X"):
                # an E-only move after the first side of every inner loop
                e = float(re.search(r"E([\d.]+)", line).group(1))
                out_lines.append("G1 E%.5f\n" % (e + 0.05))
        # the following absolute E values are now 0.05 behind; rebuild them
        fixed = []
        shift = 0.0
        for line in out_lines:
            m = re.search(r"E([\d.]+)", line)
            if line.startswith("G92"):
                shift = 0.0
            if m and line.startswith("G1") and not line.startswith("G1 E") or (m and re.match(r"G1 E[\d.]+ F", line)):
                line = line[:m.start(1)] + "%.5f" % (float(m.group(1)) + shift) + line[m.end(1):]
            elif m and line.startswith("G1 E"):
                line = line[:m.start(1)] + "%.5f" % (float(m.group(1)) + shift) + line[m.end(1):]
                shift += 0.05
            fixed.append(line)
        src = "".join(fixed)
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 0)
        a = [m for m in gen.moves(src) if m["len"] == 0 and m["de"] > 0.04 and m["de"] < 0.06]
        b = [m for m in gen.moves(out) if m["len"] == 0 and m["de"] > 0.04 and m["de"] < 0.06]
        self.assertEqual(len(a), len(b))
        self.assertGreater(len(a), 10)
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])

    def test_wall_that_climbs_while_printing_is_left_alone(self):
        # a Z word on an extruding wall move (scarf seam, vase mode)
        src = gen.tower("prusa", walls=4, layers=8)
        src = re.sub(r"^(G1 X113\.800 Y86\.200) (E[\d.]+)$", r"\1 Z9.999 \2", src, flags=re.M)
        self.assertIn("Z9.999", src)
        out, stats = run(src)
        for line in out.splitlines():
            if "Z9.999" in line:
                self.assertTrue(line.startswith("G1 X113.800 Y86.200 Z9.999 E"))
        self.assertEqual(out.count("Z9.999"), src.count("Z9.999"))


class CheckerCatchesFaults(unittest.TestCase):
    """The independent checker must notice when the output is deliberately broken."""

    def setUp(self):
        self.src = gen.tower("prusa", walls=4, layers=8)
        self.out, _ = run(self.src)
        self.assertTrue(check(self, self.src, self.out)["ok"])

    def problems(self, broken):
        res = check(self, self.src, broken)
        self.assertFalse(res["ok"], "the checker did not notice")
        return " | ".join(res["problems"])

    def block(self, nth=3):
        """(start, end) line indices of the nth raised-walls block."""
        lines = self.out.splitlines(True)
        starts = [i for i, s in enumerate(lines) if s.startswith(";SHIFTLOK_RAISED_WALLS_START")]
        ends = [i for i, s in enumerate(lines) if s.startswith(";SHIFTLOK_RAISED_WALLS_END")]
        return lines, starts[nth], ends[nth]

    def test_raised_wall_printed_too_early(self):
        lines, a, b = self.block()
        block = lines[a:b + 1]
        rest = lines[:a] + lines[b + 1:]
        # put it right after the Z move that starts the same layer
        at = max(i for i, s in enumerate(rest[:a]) if s.startswith("G1 Z") and "F600" in s)
        broken = "".join(rest[:at + 1] + block + [rest[at]] + rest[at + 1:])     # and back down again
        self.assertIn("6.", self.problems(broken))

    def test_wall_lost(self):
        lines, a, b = self.block()
        k = next(i for i in range(a, b) if " E" in lines[i] and lines[i].startswith("G1 X"))
        self.assertIn("2.", self.problems("".join(lines[:k] + lines[k + 1:])))

    def test_wall_printed_twice(self):
        lines, a, b = self.block()
        k = next(i for i in range(a, b) if " E" in lines[i] and lines[i].startswith("G1 X"))
        dup = lines[:k + 2] + [lines[k - 1].replace("E0.8", "E0.0")] + lines[k:]
        self.assertIn("2.", self.problems("".join(dup)))

    def test_wall_printed_lower(self):
        lines, a, b = self.block()
        broken = [re.sub(r"^G1 Z[\d.]+ F\d+", "G1 Z0.300 F600", s) if a < i < b else s for i, s in enumerate(lines)]
        self.assertNotEqual(broken, lines)
        text = self.problems("".join(broken))
        self.assertTrue("LOWER" in text or "6." in text, text)

    def test_wall_raised_a_whole_layer(self):
        lines, a, b = self.block()
        z = float(re.search(r"Z([\d.]+)", lines[a]).group(1))
        broken = [s.replace("Z%.3f" % z, "Z%.3f" % (z + 0.1)) if a < i < b else s for i, s in enumerate(lines)]
        self.assertIn("more than half a layer", self.problems("".join(broken)))

    def test_missing_half_beads(self):
        # undo every half bead: the wall then ends half a layer too high
        broken = []
        for line in self.out.splitlines(True):
            m = re.match(r"^(G1 X[\d.]+ Y[\d.]+ E)(0\.4[5-9]\d+)(\s*)$", line)
            if m:
                line = "%s%.5f%s" % (m.group(1), float(m.group(2)) * 2, m.group(3))
            broken.append(line)
        self.assertNotEqual("".join(broken), self.out)
        self.assertIn("4.", self.problems("".join(broken)))

    def test_infill_changed(self):
        broken = re.sub(r"^(G1 X112\.900 Y112\.900 E)([\d.]+)", lambda m: m.group(1) + "9.99999", self.out,
                        count=1, flags=re.M)
        self.assertIn("1.", self.problems(broken))

    def test_filament_left_pulled_back(self):
        lines, a, b = self.block()
        k = next(i for i in range(a, b) if re.match(r"G1 E0\.8", lines[i]))
        self.assertIn("7.", self.problems("".join(lines[:k] + lines[k + 1:])))

    def test_command_lost(self):
        self.assertIn("8.", self.problems(self.out.replace("G28\n", "", 1)))

    def test_speed_leak(self):
        # drop the line that puts the infill speed back
        broken = self.out.replace("G1 F4800\n", "", 3)
        self.assertIn("1.", self.problems(broken))


class RealSlicerOutput(unittest.TestCase):
    """G-code made by the real slicers (see tests/fixtures/README.md)."""

    def test_fixtures(self):
        folder = os.path.join(HERE, "fixtures")
        # (the *_cube files are 2-wall Grid infill cubes for PinLoK: too few walls for the wall patterns)
        names = sorted(n for n in os.listdir(folder) if n.endswith(".gcode.gz") and "_cube" not in n)
        self.assertGreaterEqual(len(names), 6)
        for name in names:
            with self.subTest(fixture=name):
                with tempfile.TemporaryDirectory() as tmp:
                    a, b = os.path.join(tmp, "a.gcode"), os.path.join(tmp, "b.gcode")
                    with gzip.open(os.path.join(folder, name), "rb") as src, open(a, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    stats = engine.process_file(a, b)
                    self.assertGreater(stats.raised_mm, 1500, "too little changed")
                    self.assertLess(abs(stats.net_change), 0.01)
                    res = verify.verify(a, b, quiet=True, out=io.StringIO())
                    self.assertTrue(res["ok"], res["problems"])
                    self.assertGreater(res["raised_mm"], 1500)
                    self.assertLess(res["gap_mm"], 0.01 * res["raised_mm"])
                    self.assertLess(res["uncapped_mm"], 0.005 * res["raised_mm"])


class ReviewFindings(unittest.TestCase):
    """One test per fault an independent review found before the first release
    (inputs in tests/fixtures/review, see the README there)."""

    def go(self, name, **kw):
        folder = os.path.join(HERE, "fixtures", "review")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        a, b = os.path.join(self.tmp, "a.gcode"), os.path.join(self.tmp, "b.gcode")
        with gzip.open(os.path.join(folder, name + ".gcode.gz"), "rb") as src, open(a, "wb") as dst:
            shutil.copyfileobj(src, dst)
        s = engine.Settings()
        for key, value in kw.items():
            setattr(s, key, value)
        stats = engine.process_file(a, b, s)
        res = verify.verify(a, b, quiet=True, out=io.StringIO())
        with open(b, "r", newline="") as fh:
            return stats, res, fh.read()

    def test_stray_firmware_retraction_in_the_start_code(self):
        stats, res, out = self.go("fw_mixed")
        self.assertGreater(stats.raised_mm, 500)
        self.assertTrue(res["ok"], res["problems"])
        self.assertEqual(out.count("G10"), 1)          # only the one the file came with

    def test_unretract_line_that_also_moves_z(self):
        stats, res, _out = self.go("z_on_unretract")
        self.assertGreater(stats.raised_mm, 500)
        self.assertTrue(res["ok"], res["problems"])

    def test_seam_that_ramps_up_on_one_layer(self):
        stats, res, out = self.go("scarf_first_move")
        self.assertGreater(stats.raised_mm, 1500)
        self.assertTrue(res["ok"], res["problems"])
        # the ramp starts at Z1.24, so nothing under it may stand at Z1.3
        self.assertNotIn(";SHIFTLOK_RAISED_WALLS_START Z1.300", out)
        self.assertIn(";SHIFTLOK_RAISED_WALLS_START Z1.100", out)
        self.assertIn(";SHIFTLOK_RAISED_WALLS_START Z1.500", out)

    def test_inner_walls_that_ramp_on_every_layer_are_left_alone(self):
        stats, res, _out = self.go("scarf_inner_wall")
        self.assertEqual(stats.raised_mm, 0.0)
        self.assertTrue(res["ok"], res["problems"])

    def test_layer_ends_with_a_shorter_retraction_than_the_held_unretract(self):
        stats, res, _out = self.go("partial_retract_layer_end")
        self.assertGreater(stats.raised_mm, 500)
        self.assertTrue(res["ok"], res["problems"])

    def test_something_printed_higher_on_the_same_layer(self):
        stats, res, _out = self.go("higher_feature_same_layer")
        self.assertEqual(stats.raised_mm, 0.0)
        self.assertTrue(res["ok"], res["problems"])

    def test_two_kinds_of_layer_marker(self):
        stats, res, _out = self.go("both_markers")
        self.assertGreater(stats.raised_mm, 500)
        self.assertTrue(res["ok"], res["problems"])

    def test_checker_reads_comments_in_brackets(self):
        stats, res, _out = self.go("paren_comment")
        self.assertGreater(stats.raised_mm, 500)
        self.assertTrue(res["ok"], res["problems"])

    def test_a_change_exactly_at_the_end_of_a_move_loses_nothing(self):
        # found on a real Cura Benchy: the wall above began exactly where a move ended,
        # and 0.3 mm of wall vanished
        seg = engine._Seg()
        seg.x0, seg.y0, seg.x1, seg.y1 = 0.0, 0.0, 2.0, 0.0
        seg.arc = None
        seg.length = 2.0
        for reach in (1e-9, 1e-4, 0.01, 0.1, 0.5):
            above = {}
            engine._grid_add(above, 2.0, 0.0, 9.0, 0.0)
            parts = engine.Engine._judge(seg, True, above, above, reach, above, reach)
            self.assertEqual(parts[0][1], 0.0)
            self.assertEqual(parts[-1][2], 1.0)
            for k, part in enumerate(parts):
                self.assertGreater(part[2], part[1], (reach, parts))
                if k:
                    self.assertEqual(part[1], parts[k - 1][2])


class Tuning(unittest.TestCase):
    def test_raised_walls_keep_their_own_acceleration(self):
        src = gen.tower("prusa", walls=4, layers=8)
        src = src.replace(";TYPE:Perimeter\n", ";TYPE:Perimeter\nM204 S1000\n")
        src = src.replace(";TYPE:External perimeter\n", ";TYPE:External perimeter\nM204 S800\nM205 X8\n")
        src = src.replace(";TYPE:Solid infill\n", ";TYPE:Solid infill\nM204 S4000\nM205 X20\n")
        out, stats = run(src)
        self.assertGreater(stats.raised_mm, 500)
        res = check(self, src, out)
        self.assertTrue(res["ok"], res["problems"])
        blocks = re.findall(r";SHIFTLOK_RAISED_WALLS_START.*?;SHIFTLOK_RAISED_WALLS_END", out, re.S)
        self.assertGreater(len(blocks), 3)
        for block in blocks:
            first = block.index(" E")           # first move that uses the filament
            self.assertIn("M204 S1000", block[:first])
            self.assertTrue(block.rstrip().rsplit("M204", 1)[1].startswith(" S4000"), block[-200:])
        # the checker notices if a raised wall is printed with the infill's acceleration
        broken = re.sub(r"(;SHIFTLOK_RAISED_WALLS_START[^\n]*\n(?:[^\n]*\n)*?)M204 S1000\n", r"\1", out)
        self.assertNotEqual(broken, out)
        res = check(self, src, broken)
        self.assertFalse(res["ok"])
        self.assertIn("9.", " | ".join(res["problems"]))


class SisterProject(unittest.TestCase):
    def test_gcode_already_changed_by_flatlock_is_left_alone(self):
        src = gen.tower("prusa", walls=4, layers=8) + "; FlatLock 0.1.1-wip applied (amplitude 25%)\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.gcode")
            with open(path, "w", newline="") as fh:
                fh.write(src)
            stats = engine.process_file(path)
            self.assertTrue(stats.sibling)
            self.assertIn("FlatLock", stats.human())
            with open(path, "r", newline="") as fh:
                self.assertEqual(fh.read(), src)
        chunks, stats = engine.process_chunks([src])
        self.assertEqual(chunks, [src])
        self.assertTrue(stats.sibling)


class CuraPluginCopy(unittest.TestCase):
    def test_engine_copy_is_identical(self):
        with open(os.path.join(ROOT, "shiftlok", "engine.py"), "rb") as fh:
            a = fh.read()
        with open(os.path.join(ROOT, "cura_plugin", "LoKWalls", "shiftlok_engine.py"), "rb") as fh:
            b = fh.read()
        self.assertEqual(a, b, "run tools/sync_engine.py")


if __name__ == "__main__":
    unittest.main()
