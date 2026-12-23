# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Tests for the viewer's G-code reader and checks (no window needed)."""
import gzip
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lokwalls import gview  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures")


def square(x0, y0, x1, y1):
    return [(x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def make(layers=4, inner_e=1.0, outer_e=1.0, raise_inner=0.0, lower_inner=0.0, relative=False,
         header="", marker="; FlatLock 0.2.0-wip applied (x)", style="cura"):
    out = [header, "G90", "M83" if relative else "M82", "G92 E0"]
    e = 0.0
    typ_o, typ_i = {"cura": (";TYPE:WALL-OUTER", ";TYPE:WALL-INNER"),
                    "prusa": (";TYPE:External perimeter", ";TYPE:Perimeter"),
                    "orca": ("; FEATURE: Outer wall", "; FEATURE: Inner wall")}[style]
    for k in range(layers):
        z = 0.2 * (k + 1)
        if style == "cura":
            out.append(";LAYER:%d" % k)
        else:
            out.append(";LAYER_CHANGE")
        out.append("G0 X0 Y0 Z%.3f F6000" % z)
        for typ, ring, scale, dz in ((typ_o, square(0, 0, 10, 10), outer_e, 0.0),
                                     (typ_i, square(1, 1, 9, 9), inner_e, raise_inner - lower_inner)):
            out.append(typ)
            x, y = ring[-1]
            out.append("G0 X%g Y%g Z%.3f F6000" % (x, y, z + dz * 0.2))
            for (nx, ny) in ring:
                d = math.hypot(nx - x, ny - y)
                if relative:
                    out.append("G1 X%g Y%g E%.5f F1800" % (nx, ny, d * 0.04 * scale))
                else:
                    e += d * 0.04 * scale
                    out.append("G1 X%g Y%g E%.5f F1800" % (nx, ny, e))
                x, y = nx, ny
    if marker:
        out.append(marker)
    return "\n".join(out) + "\n"


class Reader(unittest.TestCase):
    def test_layers_and_features(self):
        g = gview.parse_text(make())
        self.assertEqual(g.n_layers, 4)
        self.assertEqual(len(g), 4 * 8)
        self.assertAlmostEqual(g.layer_h, 0.2, 3)
        feats = {gview.FEATURES[f] for f in g.feat}
        self.assertEqual(feats, {"outer wall", "inner wall"})
        self.assertEqual(g.tools, {"FlatLock"})
        self.assertAlmostEqual(g.bbox[3], 10.0, 3)

    def test_other_slicers_wording(self):
        for style in ("prusa", "orca"):
            g = gview.parse_text(make(style=style))
            self.assertEqual({gview.FEATURES[f] for f in g.feat}, {"outer wall", "inner wall"}, style)
            self.assertEqual(g.n_layers, 4)
        for word, want in (("Overhang perimeter", "other wall"), ("Internal solid infill", "skin"),
                           ("Sparse infill", "infill"), ("Internal infill", "infill"), ("Top surface", "skin"),
                           ("Support material interface", "support"), ("Skirt/Brim", "skirt/brim"),
                           ("Gap infill", "gap fill"), ("Custom", "other"), ("Bridge", "skin")):
            self.assertEqual(gview.canon_feature(word), want, word)

    def test_relative_extrusion_gives_the_same_plastic(self):
        a = gview.parse_text(make())
        b = gview.parse_text(make(relative=True))
        self.assertAlmostEqual(sum(a.e), sum(b.e), 3)

    def test_arcs(self):
        text = (";LAYER:0\n;TYPE:WALL-OUTER\nG90\nM82\nG92 E0\nG0 X10 Y0 Z0.2\n"
                "G3 X0 Y10 I-10 J0 E1.0 F1200\n")
        g = gview.parse_text(text)
        self.assertGreater(len(g), 5)
        r = [math.hypot(g.x1[i], g.y1[i]) for i in range(len(g))]
        self.assertTrue(all(abs(v - 10) < 0.05 for v in r))
        self.assertAlmostEqual(sum(g.e), 1.0, 4)

    def test_prelude_before_the_first_layer_is_ignored(self):
        text = "G90\nM82\nG92 E0\nG1 X5 Y5 E1 F600\n" + make()
        g = gview.parse_text(text)
        self.assertEqual(len(g), 4 * 8)

    def test_binary_gcode_refused(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".bgcode", delete=False) as fh:
            fh.write(b"GCDE\x01\x00\x00\x00")
        try:
            with self.assertRaises(ValueError):
                gview.load(fh.name)
        finally:
            os.unlink(fh.name)

    def test_real_slicer_files(self):
        for name in sorted(os.listdir(FIX)):
            if not name.endswith(".gcode.gz"):
                continue
            with gzip.open(os.path.join(FIX, name), "rt", encoding="utf-8", errors="replace") as fh:
                g = gview.parse_text(fh.read(), name)
            self.assertGreater(g.n_layers, 5, name)
            self.assertGreater(len(g), 1000, name)
            self.assertIn("outer wall", {gview.FEATURES[f] for f in set(g.feat)}, name)
            self.assertIn("inner wall", {gview.FEATURES[f] for f in set(g.feat)}, name)
            self.assertTrue(0.05 <= g.layer_h <= 0.4, (name, g.layer_h))


class Planes(unittest.TestCase):
    def setUp(self):
        self.g = gview.parse_text(make(layers=10))

    def test_normals(self):
        n = gview.plane_normal(0, 90)
        self.assertAlmostEqual(n[2], 1.0)
        n = gview.plane_normal(90, 0)
        self.assertAlmostEqual(n[1], 1.0)
        n = gview.plane_normal(0, 45)
        self.assertAlmostEqual(math.sqrt(sum(c * c for c in n)), 1.0)
        self.assertAlmostEqual(n[2], math.sin(math.radians(45)))

    def test_flat_cut_keeps_the_lower_layers_and_cuts_exactly(self):
        idx = gview.layer_indices(self.g, 0, 9)
        n = (0.0, 0.0, 1.0)
        kept = list(gview.clip_segments(self.g, idx, n, 1.0))
        self.assertTrue(kept)
        for _i, a, b in kept:
            self.assertLessEqual(max(a[2], b[2]), 1.0 + 1e-6)
        self.assertEqual(len(kept), 5 * 8)          # layers at z 0.2 .. 1.0
        self.assertEqual(len(list(gview.clip_segments(self.g, idx, n, 1.0, keep_below=False))), 6 * 8)   # the layer exactly on the plane is on both sides

    def test_diagonal_cut_clips_a_segment_at_the_plane(self):
        idx = gview.layer_indices(self.g, 0, 0)
        n = gview.plane_normal(0, 0)                  # upright plane, normal along X
        pieces = list(gview.clip_segments(self.g, idx, n, 5.0))
        for _i, a, b in pieces:
            self.assertLessEqual(max(a[0], b[0]), 5.0 + 1e-6)
        # the edge running along X from x=0 to x=10 is cut in half
        lens = sorted(round(math.dist(a, b), 3) for _i, a, b in pieces if abs(a[1] - b[1]) < 1e-6 and a[1] in (0, 10))
        self.assertTrue(any(abs(v - 5.0) < 1e-3 for v in lens), lens)

    def test_section_of_an_upright_plane_through_the_walls(self):
        idx = gview.layer_indices(self.g, 0, 9)
        pts = gview.section_points(self.g, idx, gview.plane_normal(0, 0), 5.0)
        # at x = 5 the plane crosses the four wall edges that run along Y... no: the two
        # that run along X cross it twice each (outer + inner), per layer
        self.assertEqual(len(pts), 10 * 4)
        vs = sorted({round(p[1], 3) for p in pts})
        self.assertEqual(len(vs), 10)                 # one row of beads per layer
        self.assertAlmostEqual(vs[1] - vs[0], 0.2, 3)

    def test_plane_range_covers_the_model(self):
        n = gview.plane_normal(30, 40)
        lo, hi = gview.plane_range(self.g, n)
        self.assertLess(lo, hi)

    def test_tilted_section_is_between_the_flat_and_the_upright_one(self):
        idx = gview.layer_indices(self.g, 0, 9)
        n = gview.plane_normal(0, 45)
        lo, hi = gview.plane_range(self.g, n)
        pts = gview.section_points(self.g, idx, n, (lo + hi) / 2)
        self.assertGreater(len(pts), 4)


class Checks(unittest.TestCase):
    def levels(self, res):
        return {text: lvl for lvl, text in res}

    def test_identical_files_pass(self):
        a = gview.parse_text(make(marker=""))
        b = gview.parse_text(make())
        res = gview.compare(a, b)
        self.assertFalse([t for lvl, t in res if lvl == "FAIL"], res)
        self.assertTrue(any("Outer wall: every move identical" in t for _l, t in res))

    def test_a_changed_outer_wall_is_caught(self):
        a = gview.parse_text(make(marker=""))
        b = gview.parse_text(make(outer_e=1.3))
        res = gview.compare(a, b)
        self.assertTrue(any(lvl == "FAIL" and t.startswith("Outer wall") for lvl, t in res), res)

    def test_fat_and_thin_inner_walls_are_allowed_but_shown(self):
        a = gview.parse_text(make(marker=""))
        b = gview.parse_text(make(inner_e=1.25))
        res = gview.compare(a, b)
        self.assertFalse([t for lvl, t in res if lvl == "FAIL"], res)
        self.assertTrue(any(lvl == "WARN" and t.startswith("Total plastic") for lvl, t in res), res)

    def test_a_lowered_nozzle_is_caught(self):
        a = gview.parse_text(make(marker=""))
        b = gview.parse_text(make(lower_inner=0.5))
        res = gview.compare(a, b)
        self.assertTrue(any(lvl == "FAIL" and "below the layer height" in t for lvl, t in res), res)
        self.assertTrue(any(lvl == "FAIL" for lvl, t in gview.self_checks(b)))

    def test_half_layer_raise_passes_and_a_big_one_fails(self):
        a = gview.parse_text(make(marker=""))
        ok = gview.parse_text(make(raise_inner=0.5, marker="; Shift-LoK 0.2.0-wip applied (x)"))
        res = gview.compare(a, ok)
        self.assertFalse([t for lvl, t in res if lvl == "FAIL"], res)
        self.assertTrue(any("raised by at most 0.50" in t for lvl, t in res), res)
        bad = gview.parse_text(make(raise_inner=1.5, marker="; Shift-LoK 0.2.0-wip applied (x)"))
        res = gview.compare(a, bad)
        self.assertTrue(any(lvl == "FAIL" and "raised by up to" in t for lvl, t in res), res)

    def test_different_layer_count_fails(self):
        res = gview.compare(gview.parse_text(make(layers=4)), gview.parse_text(make(layers=5)))
        self.assertTrue(any(lvl == "FAIL" and "number of layers" in t for lvl, t in res))

    def test_faster_flow_is_warned_about(self):
        a = gview.parse_text(make(marker=""))
        txt = make(inner_e=1.4).replace("F1800", "F2700")
        res = gview.compare(a, gview.parse_text(txt))
        self.assertTrue(any(lvl == "WARN" and t.startswith("Peak flow") for lvl, t in res), res)

    def test_width_and_flow_estimates(self):
        g = gview.parse_text(make(), "x")
        i = 0
        # 0.04 mm filament per mm of line, 1.75 mm filament, 0.2 mm layers -> width 0.04*2.405/0.2
        self.assertAlmostEqual(g.width(i), 0.04 * g.area() / 0.2, 3)
        self.assertGreater(g.flow(i), 0)


class Window(unittest.TestCase):
    """Builds the real window when a display and tkinter exist, otherwise skipped."""

    def test_window_draws_every_view(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:        # no tkinter or no display
            self.skipTest("no window available: %s" % exc)
        try:
            from lokwalls import viewer
            v = viewer.Viewer(root)
            a = gview.parse_text(make(layers=8, marker=""), "original.gcode")
            b = gview.parse_text(make(layers=8, raise_inner=0.5, marker="; Shift-LoK 0.2.0-wip applied (x)"), "processed.gcode")
            v.loaded("orig", a)
            v.loaded("main", b)
            root.update()
            for mode in viewer.MODES:
                v.mode_var.set(mode)
                for tab in (0, 1, 2):
                    v.nb.select(tab)
                    v.apply_preset({"cut": True, "tilt": 45, "dir": 30, "pos": 50})
                    root.update()
                    v.apply_preset({"tilt": 0, "dir": 90, "pos": 50})
                    root.update()
            v.show_orig.set(True)
            v.refresh()
            root.update()
            text = v.text.get("1.0", "end")
            self.assertIn("Original against processed", text)
            self.assertIn("PASS", text)
            self.assertTrue(v.dots)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
