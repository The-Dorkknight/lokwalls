# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""The EpoxyLoK window's work for PrusaSlicer and OrcaSlicer (no window is opened here)."""
import os
import re
import sys
import zipfile

import pytest

np = pytest.importorskip("numpy")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", ".."), HERE]
from lokwalls import epoxy_window as W  # noqa: E402
from epoxylok import engine as E  # noqa: E402
import meshes  # noqa: E402


@pytest.fixture
def made(tmp_path):
    model = str(tmp_path / "bar.stl")
    E.write_stl(model, *meshes.box(0, 0, 0, 60, 20, 40))
    st, written = W.make_tubes(model, {"layer_height": 0.2, "line_width": 0.45, "walls": 2})
    return model, st, written


def test_writes_four_files_next_to_the_model(made):
    model, st, written = made
    assert len(st.tubes) == 4
    assert written == [W.outputs(model)[0], W.outputs(model)[1], W.outputs(model)[2], W.outputs(model)[3]]
    assert all(os.path.getsize(p) > 0 for p in written)
    assert not [p for p in os.listdir(os.path.dirname(model)) if p.endswith(".part")]


def test_prusaslicer_project_has_a_negative_volume(made):
    model, st, _ = made
    z = zipfile.ZipFile(W.outputs(model)[2])
    cfg = z.read("Metadata/Slic3r_PE_model.config").decode()
    top = z.read("3D/3dmodel.model").decode()
    assert '"NegativeVolume"' in cfg and '"ModelPart"' in cfg
    ranges = [tuple(map(int, m)) for m in re.findall(r'firstid="(\d+)" lastid="(\d+)"', cfg)]
    assert ranges[0][0] == 0 and ranges[1][0] == ranges[0][1] + 1
    assert ranges[1][1] + 1 == top.count("<triangle ")
    move = [float(v) for v in re.search(r'transform="1 0 0 0 1 0 0 0 1 ([^"]+)"', top).group(1).split()]
    assert move == pytest.approx([70.0, 90.0, 0.0])        # middle to (100, 100), bottom on the bed


def test_orcaslicer_project_has_a_negative_part(made):
    model, st, _ = made
    z = zipfile.ZipFile(W.outputs(model)[3])
    cfg = z.read("Metadata/model_settings.config").decode()
    assert 'subtype="normal_part"' in cfg and 'subtype="negative_part"' in cfg
    objects = z.read("3D/Objects/object_1.model").decode()
    assert objects.count('<object id=') == 2
    assert "3D/_rels/3dmodel.model.rels" in z.namelist()
    zs = [float(v) for v in re.findall(r'z="([-0-9.]+)"', objects.split('<object id="2"')[0])]
    assert min(zs) == pytest.approx(-20.0) and max(zs) == pytest.approx(20.0)   # stored round the middle


def test_parts_keep_their_places(made):
    """The tube mesh inside the project sits where the tube STL says, relative to the model."""
    model, st, _ = made
    z = zipfile.ZipFile(W.outputs(model)[3])
    objects = z.read("3D/Objects/object_1.model").decode()
    tube_part = objects.split('<object id="2"')[1]
    xs = [float(v) for v in re.findall(r' x="([-0-9.]+)"', tube_part)]
    tv, tf = E.read_stl(W.outputs(model)[0])
    assert min(xs) + 30.0 == pytest.approx(tv[:, 0].min(), abs=1e-4)


def test_check_of_a_file_it_cannot_place_says_so(made, tmp_path):
    """A file without outer-wall markers: a plain-words error (the window shows it), not a crash."""
    model, st, _ = made
    gcode = tmp_path / "plain.gcode"
    gcode.write_text("G1 X0 Y0 Z0.2\nG1 X60 Y0 E1\nG1 X60 Y20 E2\nG1 X0 Y20 E3\nG1 X0 Y0 E4\n")
    with pytest.raises(E.EpoxyLokError, match="offset"):
        W.check_file(str(gcode), W.outputs(model)[1])


def test_command_line_goes_to_the_engine(made, capsys):
    model, st, _ = made
    with pytest.raises(SystemExit) as ex:
        W.main(["--version"])
    assert ex.value.code == 0
    assert "EpoxyLoK" in capsys.readouterr().out


def test_without_numpy_it_says_how_to_get_it(monkeypatch, capsys):
    monkeypatch.setattr(W, "engine_or_none", lambda: None)
    assert W.main(["part.stl", "-o", "x.stl"]) == 1
    assert "numpy" in capsys.readouterr().err
