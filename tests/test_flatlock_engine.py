# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Engine tests. Run with:  python3 -m unittest discover -s tests -v"""
import gzip
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import gen_flatlock as gen  # noqa: E402
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("verify_flatlock", os.path.join(ROOT, "tools", "flatlock", "verify.py"))
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)
from flatlock import engine  # noqa: E402


def run(text, **kw):
    s = engine.Settings()
    for key, value in kw.items():
        setattr(s, key, value)
    eng = engine.Engine(s)
    out = "".join(eng.process(text.splitlines(True)))
    return out, eng.stats


def factors(before, after, layer, kind="inner"):
    """Flow factor of every wall loop on one layer, in print order (inner walls: innermost first)."""
    result = []
    a = [m for m in gen.moves(before) if m["layer"] == layer and m["kind"] == kind and m["de"] > 0 and m["len"] > 1]
    b = [m for m in gen.moves(after) if m["layer"] == layer and m["kind"] == kind and m["de"] > 0 and m["len"] > 1]
    assert len(a) == len(b)
    for k in range(0, len(a), 4):                    # four sides per square loop
        ratios = [round(b[i]["de"] / a[i]["de"], 3) for i in range(k, k + 4)]
        assert len(set(ratios)) == 1, ratios
        result.append(ratios[0])
    return result


class Flavours(unittest.TestCase):
    def check(self, flavour, relative):
        src = gen.tower(flavour, walls=4, layers=12, relative=relative)
        out, stats = run(src)
        self.assertEqual(len(src.splitlines()), len(out.splitlines()))
        self.assertGreater(stats.changed_mm, 0, "%s: nothing changed" % flavour)
        with tempfile.TemporaryDirectory() as tmp:
            a, b = os.path.join(tmp, "a.gcode"), os.path.join(tmp, "b.gcode")
            for path, text in ((a, src), (b, out)):
                with open(path, "w", newline="") as fh:
                    fh.write(text)
            ok, info, problems = verify.verify(a, b, quiet=True)
        self.assertTrue(ok, problems)
        self.assertEqual(info["stack_same"], 0)
        self.assertGreater(info["stack_opposite"], 100)
        self.assertLess(abs(info["total_plastic_change_pct"]), 0.5)

    def test_all_flavours_relative(self):
        for flavour in gen.FLAVOURS:
            with self.subTest(flavour=flavour):
                self.check(flavour, True)

    def test_all_flavours_absolute(self):
        for flavour in gen.FLAVOURS:
            with self.subTest(flavour=flavour):
                self.check(flavour, False)


class Pattern(unittest.TestCase):
    def test_checkerboard_four_walls(self):
        src = gen.tower("prusa", walls=4, layers=10)
        out, _stats = run(src)
        # inner walls are printed innermost first: depth 3, 2, 1
        self.assertEqual(factors(src, out, 4), [0.75, 1.25, 0.875])
        self.assertEqual(factors(src, out, 5), [1.25, 0.75, 1.125])
        self.assertEqual(factors(src, out, 6), [0.75, 1.25, 0.875])
        for layer in range(2, 10):
            self.assertEqual(factors(src, out, layer, "outer"), [1.0])

    def test_first_and_last_layer_untouched(self):
        src = gen.tower("prusa", walls=4, layers=10)
        out, _stats = run(src)
        self.assertEqual(factors(src, out, 1), [1.0, 1.0, 1.0])
        self.assertEqual(factors(src, out, 10), [1.0, 1.0, 1.0])
        self.assertNotEqual(factors(src, out, 2), [1.0, 1.0, 1.0])
        self.assertNotEqual(factors(src, out, 9), [1.0, 1.0, 1.0])

    def test_three_walls(self):
        src = gen.tower("orca", walls=3, layers=8)
        out, _stats = run(src)
        self.assertEqual(factors(src, out, 4), [1.25, 0.875])
        self.assertEqual(factors(src, out, 5), [0.75, 1.125])

    def test_two_walls_left_alone(self):
        src = gen.tower("prusa", walls=2, layers=8)
        out, stats = run(src)
        self.assertEqual(src, out)
        self.assertEqual(stats.changed_mm, 0)
        self.assertIn("none of it qualified", stats.human())

    def test_surface_protection_max(self):
        src = gen.tower("prusa", walls=4, layers=8)
        out, _stats = run(src, first_wall_scale=0.0)
        self.assertEqual(factors(src, out, 4), [0.75, 1.25, 1.0])

    def test_surface_protection_off(self):
        src = gen.tower("prusa", walls=4, layers=8)
        out, _stats = run(src, first_wall_scale=1.0)
        self.assertEqual(factors(src, out, 4), [0.75, 1.25, 0.75])

    def test_amplitude(self):
        src = gen.tower("cura", walls=4, layers=8)
        out, _stats = run(src, amplitude=0.10)
        self.assertEqual(factors(src, out, 4), [0.9, 1.1, 0.95])

    def test_sloped_wall_left_alone(self):
        src = gen.tower("prusa", walls=4, layers=10, taper=0.3)
        out, stats = run(src)
        self.assertEqual(src, out)
        self.assertGreater(stats.skipped.get("sloped wall", 0), 0)

    def test_gentle_slope_still_works(self):
        src = gen.tower("prusa", walls=4, layers=10, taper=0.02)
        out, stats = run(src)
        self.assertGreater(stats.changed_mm, 0)

    def test_wall_with_nothing_above_left_alone(self):
        # layers 7+ are a smaller square, so layer 6 has no matching wall above it
        src = gen.tower("prusa", walls=4, layers=12, top_step=6)
        out, _stats = run(src)
        self.assertNotEqual(factors(src, out, 5), [1.0, 1.0, 1.0])
        self.assertEqual(factors(src, out, 6), [1.0, 1.0, 1.0])
        self.assertEqual(factors(src, out, 7), [1.0, 1.0, 1.0])   # sits on infill, not on a wall
        self.assertNotEqual(factors(src, out, 9), [1.0, 1.0, 1.0])

    def test_off_switch(self):
        src = gen.tower("prusa", walls=4, layers=6)
        self.assertEqual(run(src, enabled=False)[0], src)
        self.assertEqual(run(src, amplitude=0.0)[0], src)

    def test_filament_285(self):
        src = gen.tower("cura", walls=4, layers=8, filament=2.85)
        out, stats = run(src)
        self.assertGreater(stats.changed_mm, 0)
        self.assertAlmostEqual(stats.spacing, 0.4, places=2)


class Speed(unittest.TestCase):
    def test_fat_walls_slowed_and_speed_restored(self):
        for flavour in ("prusa", "cura"):
            with self.subTest(flavour=flavour):
                src = gen.tower(flavour, walls=4, layers=8)
                out, _stats = run(src)
                a = list(gen.moves(src))
                b = list(gen.moves(out))
                self.assertEqual(len(a), len(b))
                fat = 0
                for ma, mb in zip(a, b):
                    if ma["de"] > 0 and ma["len"] > 1 and ma["kind"] == "inner":
                        ratio = mb["de"] / ma["de"]
                        if ratio > 1.01:
                            fat += 1
                            self.assertAlmostEqual(mb["f"] * ratio, ma["f"], delta=1.0)
                        else:
                            self.assertEqual(mb["f"], ma["f"])
                    elif ma["len"] > 0:
                        self.assertEqual(mb["f"], ma["f"], "speed leaked out of a fat wall at line %d" % ma["n"])
                self.assertGreater(fat, 0)

    def test_no_slow(self):
        src = gen.tower("prusa", walls=4, layers=8)
        out, _stats = run(src, slow_fat=False)
        for ma, mb in zip(gen.moves(src), gen.moves(out)):
            self.assertEqual(ma["f"], mb["f"])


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
        self.assertGreater(stats.changed_mm, 0)
        first = self.read(p)
        self.assertIn("; FlatLock", first)
        self.assertIn("flatlock_inner_wall_plastic_change", first)
        stats2 = engine.process_file(p)
        self.assertTrue(stats2.already)
        self.assertEqual(first, self.read(p))
        self.assertFalse(os.path.exists(p + ".flatlock.tmp"))

    def test_crlf_kept(self):
        p = self.path("a.gcode", gen.tower("prusa", walls=4, layers=8, newline="\r\n"))
        engine.process_file(p)
        with open(p, "rb") as fh:
            data = fh.read()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.assertIn(b"; FlatLock", data)

    def test_untouched_when_nothing_to_do(self):
        text = gen.tower("prusa", walls=2, layers=8)
        p = self.path("a.gcode", text)
        engine.process_file(p)
        self.assertEqual(text, self.read(p))

    def test_binary_gcode_refused(self):
        p = os.path.join(self.tmp, "a.bgcode")
        with open(p, "wb") as fh:
            fh.write(b"GCDE\x01\x00\x00\x00binary")
        with self.assertRaises(engine.FlatLockError):
            engine.process_file(p)
        with open(p, "rb") as fh:
            self.assertEqual(fh.read(), b"GCDE\x01\x00\x00\x00binary")

    def test_sanity_check_aborts_and_keeps_file(self):
        text = gen.tower("prusa", walls=4, layers=8)
        p = self.path("a.gcode", text)
        old = engine.SANITY_LIMIT
        engine.SANITY_LIMIT = -1.0
        try:
            with self.assertRaises(engine.FlatLockError):
                engine.process_file(p)
        finally:
            engine.SANITY_LIMIT = old
        self.assertEqual(text, self.read(p))
        self.assertFalse(os.path.exists(p + ".flatlock.tmp"))

    def test_chunks_like_cura(self):
        text = gen.tower("cura", walls=4, layers=8)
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
        self.assertGreater(stats.changed_mm, 0)
        self.assertIn("; FlatLock", out[-1])
        for before, after in zip(chunks[:-1], out[:-1]):
            self.assertEqual(len(before.splitlines()), len(after.splitlines()))
        again, stats2 = engine.process_chunks(out)
        self.assertTrue(stats2.already)
        self.assertEqual(again, out)

    def test_settings_file(self):
        ini = self.path("flatlock.ini", "amplitude = 15\nsurface_protection = max\nslow_fat_beads = no\nenabled = yes\n")
        s = engine.load_settings(ini)
        self.assertAlmostEqual(s.amplitude, 0.15)
        self.assertEqual(s.first_wall_scale, 0.0)
        self.assertFalse(s.slow_fat)
        bad = self.path("bad.ini", "surface_protection = sideways\n")
        with self.assertRaises(engine.FlatLockError):
            engine.load_settings(bad)

    def test_command_line(self):
        p = self.path("a.gcode", gen.tower("orca", walls=4, layers=8))
        script = os.path.join(ROOT, "flatlock", "engine.py")
        env = dict(os.environ, FLATLOCK_HOME=self.tmp)
        r = subprocess.run([sys.executable, script, p, "--amplitude", "20"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("interlocked", r.stdout)
        self.assertIn("amplitude 20%", self.read(p))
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
    """Cases found by an independent review: each used to give wrong G-code silently."""

    def test_g90_after_m83_refused_when_firmware_unknown(self):
        src = insert_after(gen.tower("prusa", walls=4, layers=8), ";LAYER_CHANGE", 4, "G90")
        with self.assertRaises(engine.FlatLockError) as ctx:
            run(src)
        self.assertIn("G90", str(ctx.exception))

    def test_g90_after_m83_follows_the_firmware_when_known(self):
        plain = gen.tower("prusa", walls=4, layers=8)
        src = insert_after(plain, ";LAYER_CHANGE", 4, "G90")
        out, stats = run(src, e_mode_rule="sticky")          # Klipper, RepRapFirmware, Marlin 1
        want, _ = run(plain)
        self.assertEqual(out.replace("G90\n", "", 2), want.replace("G90\n", "", 1))
        self.assertGreater(stats.changed_mm, 0)
        run(src, e_mode_rule="last")                         # Marlin 2: must at least not crash

    def test_firmware_is_read_from_the_file(self):
        src = insert_after(gen.tower("prusa", walls=4, layers=8), ";LAYER_CHANGE", 4, "G90")
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "a.gcode")
            with open(p, "w", newline="") as fh:
                fh.write(src + "; gcode_flavor = klipper\n")
            self.assertGreater(engine.process_file(p).changed_mm, 0)
            with open(p, "w", newline="") as fh:
                fh.write(src)
            with self.assertRaises(engine.FlatLockError):
                engine.process_file(p)
            with open(p, newline="") as fh:
                self.assertEqual(fh.read(), src)

    def test_relative_block_inside_absolute_file(self):
        # G91 ... G90 in an M82 file means the same on every firmware
        src = insert_after(gen.tower("cura", walls=4, layers=8, relative=False), ";LAYER:", 4, "G91\nG1 Z0.4 E0.5\nG1 Z-0.4\nG90")
        out, stats = run(src)
        self.assertGreater(stats.changed_mm, 0)
        a = [m["de"] for m in gen.moves(src) if m["kind"] != "inner"]
        b = [m["de"] for m in gen.moves(out) if m["kind"] != "inner"]
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, places=4)

    def test_every_changed_layer_has_fat_and_thin(self):
        cases = [
            (gen.tower("prusa", walls=3, layers=12, fewer_walls_from=5), dict(first_wall_scale=1.0)),
            (gen.tower("prusa", walls=4, layers=12, fewer_walls_from=6), dict()),
            (gen.tower("cura", walls=4, layers=12, top_step=6), dict(first_wall_scale=1.0)),
        ]
        for src, opts in cases:
            out, _stats = run(src, **opts)
            for layer in range(1, 13):
                a = [m for m in gen.moves(src) if m["layer"] == layer and m["kind"] == "inner" and m["de"] > 0 and m["len"] > 1]
                b = [m for m in gen.moves(out) if m["layer"] == layer and m["kind"] == "inner" and m["de"] > 0 and m["len"] > 1]
                self.assertEqual(len(a), len(b))
                ratios = set(round(y["de"] / x["de"], 3) for x, y in zip(a, b))
                if ratios != {1.0}:
                    self.assertTrue(any(r > 1 for r in ratios) and any(r < 1 for r in ratios),
                                    "layer %d has a fat wall with no thin partner (or the reverse): %s" % (layer, ratios))

    def test_surface_max_with_three_walls_changes_nothing(self):
        src = gen.tower("prusa", walls=3, layers=10)
        out, stats = run(src, first_wall_scale=0.0)
        self.assertEqual(src, out)
        self.assertEqual(stats.changed_mm, 0)

    def test_already_processed_is_noticed_far_from_the_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "a.gcode")
            with open(p, "w", newline="") as fh:
                fh.write(gen.tower("cura", walls=4, layers=8))
            engine.process_file(p)
            with open(p, "a", newline="") as fh:
                fh.write(";SETTING_3 " + "x" * 70 + "\n" * 1)
                fh.write((";SETTING_3 " + "y" * 70 + "\n") * 120)
            with open(p, newline="") as fh:
                before = fh.read()
            self.assertTrue(engine.process_file(p).already)
            with open(p, newline="") as fh:
                self.assertEqual(before, fh.read())

    def test_parenthesised_comments_are_not_edited(self):
        src = gen.tower("prusa", walls=4, layers=8).replace("G1 F3600\n", "G1 F3600 (E99 F100)\n")
        self.assertIn("(E99 F100)", src)
        out, stats = run(src)
        self.assertGreater(stats.changed_mm, 0)
        self.assertEqual(src.count("G1 F3600 (E99 F100)\n"), out.count("G1 F3600 (E99 F100)\n"))
        # the wall speed is taken from the real F word (3600), not the one in the comment
        self.assertIn(" F2880", out)
        self.assertNotIn(" F80", out)

    def test_scientific_notation_refused(self):
        src = insert_after(gen.tower("prusa", walls=4, layers=6), ";TYPE:Perimeter", 3, "G1 X101 Y101 E1.2e-03")
        with self.assertRaises(engine.FlatLockError):
            run(src)

    def test_numbered_lines_refused(self):
        src = insert_after(gen.tower("prusa", walls=4, layers=6), ";TYPE:Perimeter", 3, "N12 G1 X101 Y101 E0.01*55")
        with self.assertRaises(engine.FlatLockError):
            run(src)

    def test_prime_inside_a_fat_wall_keeps_its_speed(self):
        src = gen.tower("cura", walls=4, layers=8)
        lines = src.splitlines(True)
        # put an E-only move after the first side of every inner loop
        out_lines = []
        for i, line in enumerate(lines):
            out_lines.append(line)
            if line.startswith("G1 F3600 X"):
                out_lines.append("G1 E0.05\n")
        src = "".join(out_lines)
        out, stats = run(src)
        self.assertGreater(stats.fat_mm, 0)
        checked = 0
        for ma, mb in zip(gen.moves(src), gen.moves(out)):
            if ma["len"] == 0 and ma["de"] > 0 and ma["kind"] == "inner":
                self.assertEqual(mb["f"], ma["f"], "a prime inside a wall was slowed")
                self.assertAlmostEqual(mb["de"], ma["de"], places=5)
                checked += 1
        self.assertGreater(checked, 10)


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
                    self.assertGreater(stats.changed_mm, 2000, "too little changed")
                    self.assertLess(abs(stats.net_change), 0.01)
                    ok, info, problems = verify.verify(a, b, quiet=True)
                    self.assertTrue(ok, problems)
                    self.assertEqual(info["stack_same"], 0)
                    self.assertGreater(info["stack_opposite"], 5000)


class CuraPluginCopy(unittest.TestCase):
    def test_engine_copy_is_identical(self):
        with open(os.path.join(ROOT, "flatlock", "engine.py"), "rb") as fh:
            a = fh.read()
        with open(os.path.join(ROOT, "cura_plugin", "LoKWalls", "flatlock_engine.py"), "rb") as fh:
            b = fh.read()
        self.assertEqual(a, b, "run tools/sync_engine.py")


if __name__ == "__main__":
    unittest.main()
