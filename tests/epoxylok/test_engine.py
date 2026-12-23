# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""Unit tests. Run: python3 -m pytest tests"""
import json
import math
import os
import subprocess
import sys
from collections import Counter

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from epoxylok import engine as E  # noqa: E402
import meshes  # noqa: E402
from meshes import box, merge, inverted  # noqa: E402

BAR = box(-8, -5, 0, 8, 5, 40)


def plan(mesh, **kw):
    return E.plan([mesh] if isinstance(mesh, tuple) else mesh, E.Settings(**kw))


def closed_and_outward(v, f):
    edges = Counter()
    for a, b, c in f:
        for e in ((a, b), (b, c), (c, a)):
            edges[e] += 1
    assert all(n == 1 and edges[(b, a)] == 1 for (a, b), n in edges.items())
    tri = v[f]
    return np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6.0


def side_clearance_box(t, s, x0, y0, x1, y1):
    """Solid between the deepest point of the mesh and the box sides, worked out by hand."""
    reach = (s.radius + s.depth) / math.cos(math.pi / s.sides)
    return min(t.x - x0, x1 - t.x, t.y - y0, y1 - t.y) - reach


def test_bar():
    st = plan(BAR)
    s = st.settings
    assert len(st.tubes) == 2
    a, b = st.tubes
    assert math.hypot(a.x - b.x, a.y - b.y) >= s.min_gap
    for t in st.tubes:
        gap = side_clearance_box(t, s, -8, -5, 8, 5)
        assert s.solid_outside - 1e-6 <= gap <= s.solid_outside + 0.8      # as near the wall as allowed
        assert t.z0 == pytest.approx(1.2) and t.z1 == pytest.approx(40) and t.mz1 == pytest.approx(41)
        assert t.mz0 == pytest.approx(t.z0)
    assert "simulated only" in st.human() and "stronger before a crack" in st.human()
    stuck, loose = E.hold_newtons(st.tubes, s)
    assert stuck == pytest.approx(2 * math.pi * 50.5)
    assert loose == pytest.approx(2 * 0.7 * math.pi * 50.5)
    assert "other sizes are scaled" not in st.human()


@pytest.mark.parametrize("placement", ["outside", "spread"])
def test_a_lone_staple_or_tube_sits_in_the_middle(placement):
    st = plan(BAR, join="pairs", placement=placement)
    assert len(st.links) == 1
    a, b = st.tubes
    assert abs(a.x + b.x) / 2 <= 0.26 and abs(a.y) <= 0.26 and abs(b.y) <= 0.26
    st = plan(BAR, count=1, placement=placement)
    assert abs(st.tubes[0].x) <= 0.26 and abs(st.tubes[0].y) <= 0.26


def test_m3_rods():
    st = plan(BAR, fill="m3", rod_ends="screw", join="pairs", count=2)
    s = st.settings
    assert len(st.tubes) == 2 and not st.links and s.bottom == "open"
    assert any("staples are off" in n for n in st.notes)
    assert 2 * s.radius == pytest.approx(2.7)
    for t in st.tubes:
        assert not t.recesses and t.z0 == pytest.approx(0) and t.z1 == pytest.approx(40)
    v, f = E.tubes_mesh(st)
    assert closed_and_outward(v, f) > 0
    text = st.human()
    assert "cut the rod 40 mm" in text and "2400 N" in text and "ml" not in text and "stronger before" not in text


def test_m3_plugs():
    st = plan(BAR, fill="m3", plug_mouth=6, mesh_overlap=0.15)
    s = st.settings
    assert st.tubes and s.plugged and s.bottom == "open" and 2 * s.radius == pytest.approx(3.4)
    for t in st.tubes:
        assert side_clearance_box(t, s, -8, -5, 8, 5) >= s.solid_outside - 1.6     # hole itself
        assert min(5 - abs(t.y), 8 - abs(t.x)) - 3.0 >= s.solid_outside - 1e-6     # plug mouth
        assert t.radius_at(0.0) == pytest.approx(3.0) and t.radius_at(40.0) == pytest.approx(3.0)
        assert t.radius_at(3.0) == pytest.approx(0.5 * (3.0 + 1.7))
        assert t.radius_at(6.0) == pytest.approx(1.7) == t.radius_at(20.0) == t.radius_at(34.0)
    v, f = E.tubes_mesh(st)
    assert closed_and_outward(v, f) > 0
    text = st.human()
    assert "893 N" in E.Stats.human(plan(BAR, fill="m3", plug_mouth=6, count=1)) and "nut" not in text and "taper" in text
    one = plan(BAR, fill="m3")                       # 7 mm plugs cannot fit a 10 mm bar
    assert not one.tubes and one.notes
    print(one.human())


def test_smooth_holds_nothing_and_scaled_note():
    st = plan(BAR, recess=False)
    assert st.tubes and not any(t.recesses for t in st.tubes)
    assert E.hold_newtons(st.tubes, st.settings)[1] == 0
    st = plan(BAR, tube_diameter=3.0)
    assert "other sizes are scaled" in st.human()
    s = E.Settings(recess_depth=0.2)
    s.validate()
    assert E.hold_newtons(plan(BAR, recess_depth=0.2).tubes, s)[1] == pytest.approx(2 * math.pi * (1.44 - 1) * 60)


def test_thin_plate_and_reasons():
    for mesh, word in ((box(0, 0, 0, 40, 40, 3), "too short"), (box(0, 0, 0, 40, 4, 40), "Too thin"),
                       (box(0, 0, 0, 6, 6, 40), "Too thin")):
        st = plan(mesh)
        assert not st.tubes
        assert word in st.human()
        assert E.tubes_mesh(st)[1].shape == (0, 3)


def test_hollow_box_never_crosses_the_cavity():
    shell = merge(box(0, 0, 0, 40, 40, 40), inverted(box(2, 2, 2, 38, 38, 38)))
    assert not plan(shell).tubes
    thick = merge(box(0, 0, 0, 40, 40, 40), inverted(box(10, 10, 10, 30, 30, 20)))
    for bottom in ("closed", "open"):
        st = plan(thick, bottom=bottom, count=40, placement="spread")
        assert st.tubes
        for t in st.tubes:
            reach = (t.radius + t.depth)
            over = 10 - reach - st.settings.solid_outside < t.x < 30 + reach + st.settings.solid_outside and \
                10 - reach - st.settings.solid_outside < t.y < 30 + reach + st.settings.solid_outside
            if over:                                  # only above the cavity, on a sealed floor
                assert bottom == "closed" and t.mz0 >= 21.2 - 1e-6


def test_overhang_is_not_open_to_the_sky():
    # a slab with a lid hanging over its right half
    mesh = merge(box(0, 0, 0, 40, 20, 30), box(20, 0, 40, 40, 20, 44))
    st = plan(mesh, count=20)
    assert st.tubes
    for t in st.tubes:
        assert t.x + t.radius + t.depth <= 20.0 + 1e-6
    whole = merge(box(0, 0, 0, 40, 20, 30), box(-1, -1, 40, 41, 21, 44))
    st = plan(whole)
    assert not st.tubes and "Covered" in st.human()


def test_sloped_top_is_opened():
    wedge = meshes.prism([(0, 0), (30, 0), (30, 20), (0, 20)], 0, lambda x, y: 25 + 0.4 * x)
    st = plan(wedge)
    assert len(st.tubes) >= 2
    for t in st.tubes:
        r = t.radius / math.cos(math.pi / 32)
        assert t.mz1 >= 25 + 0.4 * (t.x + r) + 0.9
        assert t.z1 <= 25 + 0.4 * (t.x - r) + 1e-6
        assert all(b + t.depth < t.z1 for _a, b in t.recesses)


def test_two_bodies():
    st = plan([BAR, box(20, -5, 0, 36, 5, 30)])
    assert {t.body for t in st.tubes} == {0, 1}
    for t in st.tubes:
        assert (t.z1 == pytest.approx(40)) == (t.x < 10)
    # a second body sitting on top of the first closes the mouth
    st = plan([BAR, box(-20, -20, 45, 20, 20, 48)])
    assert not st.tubes


def test_cylinder_with_bore_stays_outside():
    st = plan(meshes.tube_ring(15, 4, 0, 30), count=6)
    s = st.settings
    assert len(st.tubes) == 6
    reach = (s.radius + s.depth) / math.cos(math.pi / s.sides)
    for t in st.tubes:
        r = math.hypot(t.x, t.y)
        assert 15 - r - reach >= s.solid_outside - 0.02
        assert r - reach - 4 >= s.solid_outside - 0.02
        assert 15 - r - reach <= s.solid_outside + 0.9          # outer wall, not the bore
    angles = sorted(math.degrees(math.atan2(t.y, t.x)) % 360 for t in st.tubes)
    gaps = np.diff(angles + [angles[0] + 360])
    assert gaps.max() < 100                                     # round the part, not in a clump


def test_spread_is_not_on_the_rim():
    st = plan(box(0, 0, 0, 40, 40, 30), placement="spread", count=1)
    assert math.hypot(st.tubes[0].x - 20, st.tubes[0].y - 20) < 1.0


@pytest.mark.parametrize("kw", [{}, {"bottom": "open"}, {"tube_diameter": 3.0, "sides": 12}, {"recess": False}])
def test_mesh_watertight_and_volume(kw):
    st = plan(BAR, **kw)
    n = st.settings.sides
    for t in st.tubes:
        v, f = E.tube_mesh(t, n)
        volume = closed_and_outward(v, f)
        prof = t.profile()
        assert all(b[0] > a[0] for a, b in zip(prof, prof[1:]))
        expect = sum(n * math.tan(math.pi / n) * (z1 - z0) * (r0 * r0 + r0 * r1 + r1 * r1) / 3.0
                     for (z0, r0), (z1, r1) in zip(prof, prof[1:]))
        assert volume == pytest.approx(expect, rel=1e-9)
        # flat to flat is the wanted size
        ring = v[:n]
        mid = 0.5 * (ring[0] + ring[1])
        assert math.hypot(mid[0] - t.x, mid[1] - t.y) == pytest.approx(t.radius)
    closed_and_outward(*E.tubes_mesh(st))
    if kw.get("bottom") == "open":
        assert all(t.mz0 < 0 and t.z0 == pytest.approx(0) for t in st.tubes)


@pytest.mark.parametrize("lh,h0", [(0.2, 0.0), (0.12, 0.2), (0.28, 0.3), (0.3, 0.0)])
def test_recess_heights_on_layers(lh, h0):
    st = plan(BAR, layer_height=lh, first_layer_height=h0, line_width=0.45)
    s = st.settings
    assert st.tubes
    for t in st.tubes:
        assert len(t.recesses) >= 2
        for a, b in t.recesses:
            for z in (a, b):
                k = (z - s.h0) / lh
                assert abs(k - round(k)) < 2e-3
            assert b - a >= 2 * lh - 1e-6
            assert a - t.depth >= t.z0 and b + t.depth <= t.z1
        centres = t.recess_heights()
        assert max(np.diff(centres)) <= 15 + lh
        assert min(np.diff(centres)) >= s.recess_spacing / 2 - lh or len(centres) == 2
        assert centres[0] - t.z0 <= 6 and t.z1 - centres[-1] <= 6


def test_stagger():
    a, b = plan(BAR).tubes
    assert a.shade != b.shade
    for x0, x1 in a.recesses:
        for y0, y1 in b.recesses:                  # no layer carries both, chamfers included
            assert x1 + a.depth <= y0 - b.depth + 1e-6 or y1 + b.depth <= x0 - a.depth + 1e-6
    shifts = [abs(y - x) for x in a.recess_heights()[1:-1] for y in b.recess_heights()[1:-1]]
    assert min(shifts) == pytest.approx(5.0, abs=0.25)          # middle ones half a spacing apart
    c, d = plan(BAR, stagger=False).tubes
    assert c.recesses == d.recesses


def test_mesh_overlap_compensation():
    st = plan(BAR, mesh_overlap=0.15)
    t = st.tubes[0]
    v, _f = E.tube_mesh(t, 32, st.settings.mesh_grow)
    mid = 0.5 * (v[0] + v[1])
    assert math.hypot(mid[0] - t.x, mid[1] - t.y) == pytest.approx(t.radius + 0.075)
    assert t.radius == pytest.approx(1.1)                # what the sliced hole should be
    assert side_clearance_box(t, st.settings, -8, -5, 8, 5) - 0.075 >= st.settings.solid_outside - 1e-6


def test_clamps_and_notes():
    s = E.Settings(tube_diameter=99, hole_extra=-1, recess_spacing=3, count=0, min_gap=1, keep_out=0.1,
                   bottom="sideways", sides="x", walls=1)
    notes = " ".join(s.validate())
    assert (s.tube_diameter, s.hole_extra, s.recess_spacing, s.count, s.bottom, s.sides) == \
        (6.0, 0.0, 8.0, 1, "closed", 32)
    assert s.min_gap >= 2 * (s.footprint_radius + 0.4) and s.keep_out == pytest.approx(0.4)
    assert "merge" in notes and "Only 1 wall" in notes
    d = E.Settings()
    assert d.validate() == [] and d.depth == 0.4 and d.solid_outside == pytest.approx(1.6)
    assert "2 mm" in d.describe()
    with pytest.raises(E.EpoxyLokError):
        E.Settings(nonsense=1)
    with pytest.raises(E.EpoxyLokError):
        E.plan([], E.Settings())


def test_without_scipy(monkeypatch):
    with_scipy = plan(meshes.tube_ring(15, 4, 0, 30), count=4)
    monkeypatch.setattr(E, "_label", None)
    without = plan(meshes.tube_ring(15, 4, 0, 30), count=4)
    assert [(t.x, t.y) for t in with_scipy.tubes] == [(t.x, t.y) for t in without.tubes]
    code = ("import sys; sys.modules['scipy']=None; sys.path.insert(0, %r); from epoxylok import engine as E; "
            "sys.path.insert(0, %r); import meshes; print(E._label, len(E.plan([meshes.box(-8,-5,0,8,5,40)]).tubes))"
            % (os.path.join(HERE, ".."), HERE))
    assert subprocess.check_output([sys.executable, "-c", code]).split() == [b"None", b"2"]


def test_cancel():
    def stop(frac, text):
        if frac > 0.3:
            raise E.Cancelled()
    with pytest.raises(E.Cancelled):
        E.plan([BAR], progress=stop)


# ------------------------------------------------------------------ check_gcode, on files we write

def synth(st, offset=(100.0, 100.0), blocked=None, no_recess=None, no_wall=None, relative=False, arcs=False):
    """A pretend slicer: rings round each hole, layer by layer. blocked / no_recess / no_wall are
    (tube index, z low, z high)."""
    s = st.settings
    lh, lw = s.layer_height, s.line_width
    out = ["M83" if relative else "M82", "G92 E0"]
    e = [0.0]

    def move(x, y, amount=None, cmd="G1", extra=""):
        line = "%s X%.3f Y%.3f%s" % (cmd, x, y, extra)
        if amount is not None:
            e[0] += amount
            line += " E%.5f" % (amount if relative else e[0])
        out.append(line)

    def inside(spec, n, z):
        return spec is not None and spec[0] == n and spec[1] <= z <= spec[2]
    top = max(t.surface for t in st.tubes)
    for k in range(int(round(top / lh))):
        z = (k + 1) * lh
        mid = z - lh / 2
        out += [";LAYER:%d" % k, "G0 Z%.3f" % z, ";TYPE:WALL-INNER"]
        for n, t in enumerate(st.tubes):
            rho = t.radius_at(mid)
            if inside(no_recess, n, mid):
                rho = t.radius
            cx, cy = t.x + offset[0], t.y + offset[1]
            r = rho + lw / 2
            if not inside(no_wall, n, mid):
                if arcs:
                    move(cx + r, cy, cmd="G0")
                    move(cx - r, cy, 0.1, "G3", " I%.3f J0" % -r)
                    move(cx + r, cy, 0.1, "G3", " I%.3f J0" % r)
                else:
                    move(cx + r, cy, cmd="G0")
                    for i in range(1, 49):
                        a = 2 * math.pi * i / 48
                        move(cx + r * math.cos(a), cy + r * math.sin(a), 0.02)
            if inside(blocked, n, mid):
                move(cx - 3, cy, cmd="G0")
                move(cx + 3, cy, 0.2)
        move(offset[0] - 30, offset[1] - 30, cmd="G0")
        move(offset[0] + 30, offset[1] - 30, 1.0)
    return out


@pytest.mark.parametrize("relative,arcs", [(False, False), (True, False), (False, True), (True, True)])
def test_check_ok(relative, arcs):
    st = plan(BAR)
    res = E.check_gcode(synth(st, relative=relative, arcs=arcs), st.tubes, st.settings, offset=(100, 100))
    assert res.ok, res.human()
    for t in res.tubes:
        assert t.radius_plain == pytest.approx(1.3, abs=0.02)
        assert t.radius_recess == pytest.approx(1.7, abs=0.02)


def test_check_faults():
    st = plan(BAR)

    def run(**kw):
        return E.check_gcode(synth(st, **kw), st.tubes, st.settings, offset=(100, 100))
    res = run(blocked=(0, 20.0, 20.2))
    assert [t.verdict for t in res.tubes] == ["blocked", "ok"]
    assert res.tubes[0].z == pytest.approx(20.1)
    a, b = st.tubes[1].recesses[1]
    res = run(no_recess=(1, a - 0.5, b + 0.5))
    assert [t.verdict for t in res.tubes] == ["ok", "recess missing"], res.human()
    assert abs(res.tubes[1].z - a) < 0.6
    res = run(no_wall=(0, 10.0, 11.0))
    assert res.tubes[0].verdict == "no wall" and "infill" in res.human()
    res = E.check_gcode(synth(st), st.tubes, st.settings, offset=(0, 0))
    assert not res.ok
    res = E.check_gcode(synth(st)[:300], st.tubes, st.settings, offset=(100, 100))
    assert not res.ok                                           # a file cut short is not ok
    assert E.check_gcode([], st.tubes, st.settings).tubes[0].verdict == "not found"


def test_check_prusa_markers_and_auto_offset():
    st = plan(BAR)
    lines = []
    for line in synth(st, offset=(125.0, 105.0), relative=True):
        if line.startswith(";LAYER:"):
            line = ";LAYER_CHANGE"
        elif line.startswith(";TYPE:"):
            line = ";TYPE:Perimeter"
        lines.append(line)
    lines[2:2] = ["G1 Z0.3", "G1 X10 Y10", "G1 X10 Y150 E3"]           # purge line before layer 0
    assert E.check_gcode(lines, st.tubes, st.settings, offset=(125, 105)).ok
    lines += [";TYPE:External perimeter", "G0 X117 Y100", "G1 X133 Y100 E1", "G1 X133 Y110 E1", "G1 X117 Y110 E1"]
    assert E.find_offset(lines, st.bbox) == pytest.approx((125.0, 105.0))


def test_check_is_quick_on_a_big_file():
    st = plan(BAR)
    lines = synth(st)
    filler = ["G1 X%.3f Y10 E%.5f" % (i % 50, i * 0.001) for i in range(1_000_000)]
    res = E.check_gcode(lines + [";LAYER:999", "G0 Z40.0"] + filler, st.tubes, st.settings, offset=(100, 100))
    assert res.ok, res.human()
    assert res.seconds < 30


def test_cli(tmp_path):
    stl, tubes, rep, gcode = (str(tmp_path / n) for n in ("p.stl", "t.stl", "r.json", "a.gcode"))
    E.write_stl(stl, *box(-8, -5, 3, 8, 5, 43))            # not on the bed: the bed is the part's bottom
    engine = E.__file__
    out = subprocess.run([sys.executable, engine, stl, "-o", tubes, "--json", rep], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "EpoxyLoK: 2 tubes" in out.stdout
    v, f = E.read_stl(tubes)
    assert v[:, 2].max() == pytest.approx(44)
    data = json.load(open(rep))
    assert data["z_bed"] == 3 and data["simulated_only"]
    st = plan(BAR)
    open(gcode, "w").write("\n".join(synth(st)))
    out = subprocess.run([sys.executable, engine, "--check", gcode, "--tubes", rep, "--offset", "100", "100"],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "0.3.1-wip" in subprocess.check_output([sys.executable, engine, "--version"], text=True)
    bad = subprocess.run([sys.executable, engine, rep], capture_output=True, text=True)
    assert bad.returncode == 1 and "STL" in bad.stderr and "Traceback" not in bad.stderr


# ------------------------------------------------------------------ stapled pairs

def pairs(mesh=BAR, **kw):
    return plan(mesh, **dict({"join": "pairs"}, **kw))


def test_pair_on_the_bar():
    st = pairs()
    s = st.settings
    assert len(st.links) == 1 and len(st.tubes) == 2 and s.count == 4
    k = st.links[0]
    a, b = st.tubes
    assert math.hypot(a.x - b.x, a.y - b.y) == pytest.approx(8.0, abs=0.13)
    assert k.z0 == pytest.approx(1.2) and k.top == pytest.approx(37.0) and k.z1 == pytest.approx(40)
    assert k.mz1 == pytest.approx(41) and 2 * k.half == pytest.approx(3.2)
    for t in st.tubes:                          # both links keep their solid to the sides
        assert min(t.x + 8, 8 - t.x, t.y + 5, 5 - t.y) - k.half >= s.solid_outside - 1e-6
        for x0, x1 in t.recesses:               # recesses stay clear of the links
            assert x0 - t.depth >= k.ridge and x1 + t.depth <= k.top
    stuck, loose = E.hold_newtons(st.tubes, s, st.links)
    assert stuck == pytest.approx(2 * math.pi * 50.5) and loose == pytest.approx(307)
    text = st.human()
    assert "flood the top groove last" in text and "simulated only" in text and "scaled" not in text
    narrow = pairs(link_scale=1.2, recess=False)
    assert E.hold_newtons(narrow.tubes, narrow.settings, narrow.links)[1] == pytest.approx(188)
    assert "scaled" in narrow.human()
    both = pairs(link_scale=1.2)                # recesses beat narrow links: 2 x 111 N
    assert E.hold_newtons(both.tubes, both.settings, both.links)[1] == pytest.approx(2 * 0.7 * math.pi * 50.5)


@pytest.mark.parametrize("kw", [{}, {"bottom": "open"}, {"recess": False}, {"tube_diameter": 3.0, "link_scale": 1.2},
                                {"link_scale": 2.5, "sides": 13}, {"tube_diameter": 1.5, "hole_extra": 0.6},
                                {"mesh_overlap": 0.15}])
def test_pair_mesh_is_one_watertight_body(kw):
    st = pairs(box(0, 0, 0, 40, 40, 30), **kw)
    assert st.links
    s = st.settings
    for k in st.links:
        v, f = E.pair_mesh(st.tubes[k.a], st.tubes[k.b], k, s.sides, s.mesh_grow)
        closed_and_outward(v, f)
        used = len(set(f.ravel().tolist()))
        assert used - 3 * len(f) // 2 + len(f) == 0             # one closed loop (a torus), not two shells
        # one connected body
        parent = list(range(len(v)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for a, b, c in f:
            parent[root(a)] = parent[root(b)] = root(c)
        assert len({root(i) for i in f.ravel()}) == 1
        assert v[:, 2].max() == pytest.approx(30 + 1) and v[:, 2].min() == pytest.approx(k.mz0)


def test_pair_volume_against_a_sum_by_hand():
    st = pairs(recess=False, sides=96)
    k, s = st.links[0], st.settings
    r, w = 1.0, 3.0
    L = math.hypot(k.bx - k.ax, k.by - k.ay)
    half = w / 2
    capsule = L * w + math.pi * half * half
    legs = 2 * math.pi * r * r * (k.z1 - k.z0)
    groove = (capsule - 2 * math.pi * r * r) * (k.z1 - k.top)
    # bottom channel less the legs inside it: integrate the cross-section up to the ridge
    zs = np.linspace(0, half + half, 3001)
    area = []
    for z in zs:
        p = half if z <= half else half - (z - half)
        if p >= r:
            area.append(L * 2 * p + math.pi * p * p - 2 * math.pi * r * r)
        else:       # between the legs only: a strip 2p wide, less the two bits of disc inside it
            inside = p * math.sqrt(r * r - p * p) + r * r * math.asin(p / r)
            area.append(L * 2 * p - 2 * inside)
    channel = np.sum(0.5 * (np.array(area[1:]) + np.array(area[:-1])) * np.diff(zs))
    expect = (legs + groove + channel) / 1000.0
    assert k.epoxy_ml(st.tubes[0], st.tubes[1], s) == pytest.approx(expect, rel=0.005)
    assert st.ml == pytest.approx(k.epoxy_ml(st.tubes[0], st.tubes[1], s))


def test_no_pair_fits_says_so_and_adds_nothing():
    post = box(0, 0, 0, 9, 9, 40)              # room for one tube, not for two 8 mm apart
    assert plan(post).tubes
    st = pairs(post)
    assert not st.tubes and not st.links and "No staple fits" in st.human() and "pair_gap" in st.human()
    steps = merge(box(0, 0, 0, 9, 9, 40), box(9, 0, 0, 18, 9, 30))       # leg tops never within 1 mm
    assert not pairs(steps, min_length=8).links or all(
        abs(t.z1 - 40) < 1e-6 or abs(t.z1 - 30) < 1e-6 for t in pairs(steps, min_length=8).tubes)
    wedge = meshes.prism([(0, 0), (30, 0), (30, 9), (0, 9)], 0, lambda x, y: 20 + 0.5 * x)
    assert not pairs(wedge).links               # 4 mm difference between the legs


def test_pair_settings():
    s = E.Settings(join="pairs", count=5, tube_diameter=6, pair_gap=6)
    notes = " ".join(s.validate())
    assert s.count == 4 and s.pair_gap >= 2 * (s.footprint_radius + 0.8) - 1e-9 and "pair_gap raised" in notes
    s = E.Settings(join="pairs", count=1)
    s.validate()
    assert s.count == 2
    d = E.Settings(join="pairs")
    assert d.validate() == [] and d.link_width == 3.0 and d.pair_gap == 8 and "stapled" in d.describe()


def test_two_staples_keep_apart():
    st = pairs(box(0, 0, 0, 30, 30, 30), count=20)
    assert len(st.links) >= 3
    for i, a in enumerate(st.links):
        for b in st.links[i + 1:]:
            assert E._segment_distance((a.ax, a.ay, a.bx, a.by), (b.ax, b.ay, b.bx, b.by)) >= 6 - 1e-6


def synth_pair(st, offset=(100.0, 100.0), fill_channel=False, cap_groove=False, no_channel_wall=False):
    """A pretend slicer for staples: the outline of the slot, or of each leg, layer by layer."""
    s = st.settings
    lh, lw = s.layer_height, s.line_width
    out = ["M83"]

    def move(x, y, amount=None):
        out.append("G%d X%.3f Y%.3f%s" % (0 if amount is None else 1, x + offset[0], y + offset[1],
                                          "" if amount is None else " E%.3f" % amount))

    for i in range(int(round(max(t.surface for t in st.tubes) / lh))):
        z = (i + 1) * lh
        mid = z - lh / 2
        out += [";LAYER:%d" % i, "G0 Z%.3f" % z]
        move(-60, -60)                                  # something on every layer, as in a real file
        move(60, -60, 1.0)
        for k in st.links:
            L = math.hypot(k.bx - k.ax, k.by - k.ay)
            ux, uy = (k.bx - k.ax) / L, (k.by - k.ay) / L

            def at(x, y):
                return k.ax + x * ux - y * uy, k.ay + x * uy + y * ux
            half = k.half_at(mid)
            leg = st.settings.radius + lw / 2
            if half > 0.02:          # one outline round the slot and the legs, as a slicer draws it
                rho = half + lw / 2
                theta = math.pi / 2 if rho >= leg else math.asin(rho / leg)
                radius = max(rho, leg)
                if not (no_channel_wall and mid < k.shoulder):
                    pts = [at(radius * math.cos(a), radius * math.sin(a))
                           for a in np.linspace(theta, 2 * math.pi - theta, 30)]
                    pts += [at(L + radius * math.cos(a), radius * math.sin(a))
                            for a in np.linspace(math.pi + theta, 3 * math.pi - theta, 30)]
                    move(*pts[-1])
                    for p in pts:
                        move(p[0], p[1], 0.05)
            else:
                for n in (k.a, k.b):
                    t = st.tubes[n]
                    r = t.radius_at(mid) + lw / 2
                    move(t.x + r, t.y)
                    for j in range(1, 49):
                        move(t.x + r * math.cos(2 * math.pi * j / 48), t.y + r * math.sin(2 * math.pi * j / 48), 0.02)
            if (fill_channel and mid < k.shoulder) or (cap_groove and mid > k.top + 1.5):
                move(*at(L / 2, -3))
                q = at(L / 2, 3)
                move(q[0], q[1], 0.2)
    return out


@pytest.mark.parametrize("bottom", ["closed", "open"])
def test_check_pairs(bottom):
    st = pairs(bottom=bottom)

    def run(**kw):
        return E.check_gcode(synth_pair(st, **kw), st.tubes, st.settings, offset=(100, 100), links=st.links)
    res = run()
    assert res.ok, res.human()
    assert "both links ok" in res.human()
    res = run(fill_channel=True)
    assert res.links[0].verdict == "bottom link blocked" and not res.ok and "BOTTOM LINK BLOCKED" in res.human()
    res = run(cap_groove=True)
    assert res.links[0].verdict == "top groove blocked" and res.links[0].z > 38
    res = run(no_channel_wall=True)
    assert res.links[0].verdict == "no wall"


def test_cli_pairs(tmp_path):
    stl, tubes, rep, gcode = (str(tmp_path / n) for n in ("p.stl", "t.stl", "r.json", "a.gcode"))
    E.write_stl(stl, *BAR)
    out = subprocess.run([sys.executable, E.__file__, stl, "--join", "pairs", "-o", tubes, "--json", rep],
                         capture_output=True, text=True)
    assert out.returncode == 0 and "staple 1" in out.stdout, out.stdout + out.stderr
    data = json.load(open(rep))
    assert len(data["links"]) == 1 and data["epoxy_ml"] == pytest.approx(data["links"][0]["epoxy_ml"])
    open(gcode, "w").write("\n".join(synth_pair(pairs())))
    out = subprocess.run([sys.executable, E.__file__, "--check", gcode, "--tubes", rep, "--offset", "100", "100"],
                         capture_output=True, text=True)
    assert out.returncode == 0 and "both links ok" in out.stdout, out.stdout + out.stderr
