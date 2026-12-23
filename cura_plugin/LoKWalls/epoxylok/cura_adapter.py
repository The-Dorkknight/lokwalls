# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""EpoxyLoK for a Cura-based host app: everything that touches Cura. No window and no tool bar.

    SECTIONS, DEFAULTS                  settings for a control panel (ControlPanel.py format)
    add_tubes(nodes, settings, on_done, on_error, on_progress) -> job (job.cancel())
    remove_tubes() -> number removed
    check_slice(on_done, on_error, on_progress)

Call these on the GUI thread. on_done / on_error run on the GUI thread; on_progress(fraction, text)
runs on the worker thread (Cura's Message.setProgress / setText are safe to call from it).

The tubes are one extra node ("EpoxyLoK tubes") beside the model: a cutting mesh with no walls,
skin or infill of its own, so Cura prints the model's walls round each hole. The model itself is
never changed.
"""
import threading

import numpy

from UM.Application import Application
from UM.Job import Job
from UM.Logger import Logger
from UM.Mesh.MeshBuilder import MeshBuilder
from UM.Operations.AddSceneNodeOperation import AddSceneNodeOperation
from UM.Operations.GroupedOperation import GroupedOperation
from UM.Operations.RemoveSceneNodeOperation import RemoveSceneNodeOperation
from UM.Scene.SceneNodeSettings import SceneNodeSettings
from UM.Settings.SettingInstance import SettingInstance
from cura.CuraApplication import CuraApplication
from cura.Scene.BuildPlateDecorator import BuildPlateDecorator
from cura.Scene.CuraSceneNode import CuraSceneNode
from cura.Scene.SliceableObjectDecorator import SliceableObjectDecorator

from . import engine

NODE_NAME = "EpoxyLoK tubes"
# helper nodes of this and of the owner's other plug-ins are never treated as models
HELPER_PREFIXES = ("EpoxyLoK", "Staligtights")
NODE_SETTINGS = {"cutting_mesh": True, "wall_line_count": 0, "top_layers": 0, "bottom_layers": 0,
                 "infill_sparse_density": 0, "infill_line_distance": 0}


def _num(key, label, unit="", kind="number", tip="", **more):
    default, low, high, text = engine.NUMBERS[key]
    out = {"key": key, "label": label, "type": kind, "default": default, "unit": unit, "min": low, "max": high,
           "tip": tip or (text[0].upper() + text[1:] + ".")}
    out.update(more)
    return out


SECTIONS = [
    {"title": "Tubes",
     "note": "Vertical holes, open at the top, for thin epoxy or threaded rod after printing. "
             "Layer height, line width and wall count come from the model's print settings. "
             + engine.PATENT_NOTICE,
     "fields": [
         {"key": "fill", "label": "Filled with", "type": "choice", "default": "epoxy",
          "options": [["epoxy", "Epoxy"], ["m3", "M3 threaded rod"]]},
         _num("count", "Most tubes", kind="int"),
         _num("tube_diameter", "Tube diameter", "mm", when=["fill", "epoxy"]),
         _num("hole_extra", "Extra for undersize", "mm"),
         {"key": "placement", "label": "Placement", "type": "choice", "default": "outside",
          "options": [["outside", "Near the outside"], ["spread", "Spread evenly"]]},
         _num("min_gap", "Closest spacing", "mm"),
         _num("keep_out", "Solid outside tubes", "mm", tip="0 = the walls round the tube plus the model's walls."),
         _num("min_length", "Shortest tube", "mm"),
     ],
     "actions": [{"id": "add", "text": "Add tubes", "primary": True}]},
    {"title": "M3 rod",
     "note": "Plugs: the rod slides in, and a cone of epoxy in a taper locks each end. No nuts, no tapping.",
     "fields": [
         {"key": "rod_ends", "label": "Rod ends", "type": "choice", "default": "plug", "when": ["fill", "m3"],
          "options": [["plug", "Epoxy taper plugs"], ["screw", "Screwed into the plastic"]]},
         _num("plug_mouth", "Plug width", "mm", when=["fill", "m3"]),
         _num("plug_depth", "Plug depth", "mm", when=["fill", "m3"]),
         _num("rod_slide", "Hole, plugged rod", "mm", when=["fill", "m3"]),
         _num("rod_hole", "Hole, screwed rod", "mm", when=["fill", "m3"],
              tip="2.5 is the usual size for an M3 thread. Extra for undersize is added."),
     ]},
    {"title": "Staples",
     "note": "Epoxy only. Pairs: two tubes joined into a closed loop by a groove in the top face (fill it last) "
             "and a link at the bottom. Press Add tubes after changing.",
     "fields": [
         {"key": "join", "label": "Join", "type": "choice", "default": "separate",
          "options": [["separate", "Separate tubes"], ["pairs", "Stapled pairs"]]},
         _num("pair_gap", "Leg spacing", "mm", when=["join", "pairs"]),
         _num("link_scale", "Link size", "x", when=["join", "pairs"]),
     ]},
    {"title": "Grip",
     "note": "Epoxy only. Small grooves in the tube wall so the epoxy is locked in even if it does not stick.",
     "fields": [
         {"key": "recess", "label": "Recesses", "type": "check", "default": "1"},
         _num("recess_depth", "Depth", "mm", tip="0 = one line width.", when=["recess", "1"]),
         _num("recess_flat", "Flat height", "mm", when=["recess", "1"]),
         _num("recess_spacing", "Spacing", "mm", when=["recess", "1"]),
         _num("recess_end", "From each end", "mm", when=["recess", "1"]),
         {"key": "stagger", "label": "Stagger neighbouring tubes", "type": "check", "default": "1"},
     ]},
    {"title": "Ends",
     "note": "Rod holes always go straight through.",
     "fields": [
         {"key": "bottom", "label": "Bottom", "type": "choice", "default": "closed",
          "options": [["closed", "Closed (no leaks)"], ["open", "Straight through"]]},
         _num("bottom_skin", "Solid under a closed tube", "mm", when=["bottom", "closed"]),
     ]},
    {"title": "Check",
     "note": "Slice first. Then every layer of the sliced file is checked: hole empty, wall round it, recesses there.",
     "actions": [{"id": "check", "text": "Check slice", "primary": True}]},
]
DEFAULTS = {f["key"]: f["default"] for section in SECTIONS for f in section.get("fields", ())}
_record = None          # what add_tubes did, so that check_slice can find the tubes again


def to_printer(v):
    """Cura scene (x, y up, z towards the front) -> printer (X, Y, Z up)."""
    return numpy.stack([v[:, 0], -v[:, 2], v[:, 1]], axis=1)


def to_scene(v):
    return numpy.stack([v[:, 0], v[:, 2], -v[:, 1]], axis=1).astype(numpy.float32)


def is_helper(node):
    return str(node.getName()).startswith(HELPER_PREFIXES)


def model_leaves(nodes):
    """Mesh nodes under (and including) `nodes` that are real, printable models."""
    out = []
    for top in nodes:
        for n in [top] + list(top.getAllChildren()):
            if is_helper(n) or n.getMeshData() is None or not n.callDecoration("isSliceable"):
                continue
            if n.callDecoration("isNonPrintingMesh"):
                continue
            if n not in out:
                out.append(n)
    return out


def _root():
    return Application.getInstance().getController().getScene().getRoot()


def tube_nodes():
    return [n for n in _root().getAllChildren() if n.getName() == NODE_NAME]


def _value(stacks, key, default):
    for stack in stacks:
        if stack is None:
            continue
        value = stack.getProperty(key, "value")
        if value is not None:
            return value
    return default


def print_settings(node):
    """What Cura will use for this model, and warnings about settings that matter to the tubes."""
    stacks = [node.callDecoration("getStack"), Application.getInstance().getGlobalContainerStack()]
    out = {"layer_height": float(_value(stacks, "layer_height", 0.2)),
           "first_layer_height": float(_value(stacks, "layer_height_0", 0.2)),
           "line_width": float(_value(stacks, "wall_line_width_x", 0.4)),
           "walls": int(_value(stacks, "wall_line_count", 2)),
           # read, never changed: the tube mesh is grown to cancel it
           "mesh_overlap": float(_value(stacks, "multiple_mesh_overlap", 0.15))}
    warnings = []
    if out["walls"] < 1:
        warnings.append("This model is set to 0 walls, so nothing will line the holes. Set 2 or more.")
    if _value(stacks, "adaptive_layer_height_enabled", False):
        warnings.append("Adaptive layers are on: recess heights assume a fixed layer height.")
    if _value(stacks, "magic_spiralize", False):
        warnings.append("Spiralize is on: tubes cannot be printed that way.")
    if _value(stacks, "support_enable", False):
        warnings.append("Support is on: run Check slice to be sure none is printed inside the tubes.")
    return out, warnings


def make_settings(values, node=None):
    """engine.Settings from panel values (strings allowed) plus the model's print settings."""
    known = set(engine.NUMBERS) | set(engine.CHOICES) | set(engine.FLAGS)
    kw = {k: v for k, v in dict(values or {}).items() if k in known}
    warnings = []
    if node is not None:
        found, warnings = print_settings(node)
        kw.update(found)
    return engine.Settings(**kw), warnings


class _PlanJob(Job):
    def __init__(self, bodies, settings, on_progress):
        super().__init__()
        self.bodies, self.settings = bodies, settings
        self.on_progress = on_progress
        self.stats, self.error = None, None
        self._stop = threading.Event()

    def cancel(self):
        self._stop.set()

    def _progress(self, frac, text):
        if self._stop.is_set():
            raise engine.Cancelled()
        if self.on_progress:
            self.on_progress(frac, text)

    def run(self):
        try:
            self.stats = engine.plan(self.bodies, self.settings, z_bed=0.0, progress=self._progress)
        except engine.Cancelled:
            self.error = "Cancelled. Nothing was added."
        except Exception as exc:          # reported to the user, never crashes Cura
            Logger.logException("e", "EpoxyLoK failed")
            self.error = str(exc) or type(exc).__name__


def add_tubes(nodes, settings, on_done=None, on_error=None, on_progress=None):
    """Plan tubes for `nodes` and add them to the scene (replacing any EpoxyLoK tubes already there).
    on_done(result): {"text": str, "stats": engine.Stats, "node": node or None, "warnings": [str]}."""
    leaves = model_leaves(nodes)
    if not leaves:
        if on_error:
            on_error("Select the model first (click it once), then try again.")
        return None
    cfg, warnings = make_settings(settings, leaves[0])
    if len(leaves) > 1 and any(print_settings(n)[0] != print_settings(leaves[0])[0] for n in leaves[1:]):
        warnings.append("The models have different layer, line or wall settings: the first model's are used.")
    bodies, seen = [], []
    for leaf in leaves:
        mesh = leaf.getMeshDataTransformed()
        verts = numpy.asarray(mesh.getVertices(), dtype=numpy.float64)
        idx = mesh.getIndices()
        faces = numpy.arange(len(verts)).reshape(-1, 3) if idx is None else numpy.asarray(idx, numpy.int64)
        bodies.append((to_printer(verts), faces))
        seen.append((leaf, numpy.array(leaf.getWorldTransformation().getData(), dtype=numpy.float64)))
    job = _PlanJob(bodies, cfg, on_progress)

    def finished(done):
        if done.error:
            if on_error:
                on_error(done.error)
            return
        try:
            stats = done.stats
            node = _place(stats, seen)
            if node is not None:
                # Cura 5.14's "3D Model Assistant" takes the tube mesh for a model with overhangs
                warnings.append("The tubes are holes and need no support: if Cura offers auto-support for "
                                "'%s', say no." % NODE_NAME)
            if on_done:
                on_done({"text": "\n".join([stats.human()] + warnings), "stats": stats, "node": node,
                         "warnings": warnings})
        except Exception as exc:
            Logger.logException("e", "EpoxyLoK could not add the tubes")
            if on_error:
                on_error(str(exc) or type(exc).__name__)

    job._finished_callback = finished          # keeps a reference while the job runs
    job.finished.connect(finished)
    job.start()
    return job


def _place(stats, models):
    """Swap old tubes for new in one undo step. Returns the new node (None if nothing fitted)."""
    global _record
    app = CuraApplication.getInstance()
    scene = app.getController().getScene()
    op = GroupedOperation()
    old = tube_nodes()
    for n in old:
        op.addOperation(RemoveSceneNodeOperation(n))
    node = None
    if stats.tubes:
        verts, faces = engine.tubes_mesh(stats)
        builder = MeshBuilder()
        # a plain triangle list: Uranium's fast normals crash on an indexed mesh
        builder.setVertices(to_scene(verts[faces].reshape(-1, 3)))
        builder.calculateNormals(fast=True)
        node = CuraSceneNode()
        node.setName(NODE_NAME)
        node.setSelectable(True)
        node.setSetting(SceneNodeSettings.AutoDropDown, False)   # keep the tubes at the planned height
        node.setCalculateBoundingBox(True)
        node.setMeshData(builder.build())
        node.calculateBoundingBoxMesh()
        node.addDecorator(BuildPlateDecorator(app.getMultiBuildPlateModel().activeBuildPlate))
        node.addDecorator(SliceableObjectDecorator())
        stack = node.callDecoration("getStack")
        top = stack.getTop()
        for key, value in NODE_SETTINGS.items():
            definition = stack.getSettingDefinition(key)
            if definition is None:
                Logger.log("w", "EpoxyLoK: setting %s not known to this Cura", key)
                continue
            instance = SettingInstance(definition, top)
            instance.setProperty("value", value)
            instance.resetState()
            top.addInstance(instance)
        op.addOperation(AddSceneNodeOperation(node, scene.getRoot()))
    if old or node is not None:
        op.push()
        scene.sceneChanged.emit(node if node is not None else scene.getRoot())
    _record = None
    if node is not None:
        _record = {"node": node, "start": numpy.array(node.getWorldTransformation().getData(), numpy.float64),
                   "stats": stats, "models": models}
    return node


def remove_tubes():
    """Removes EpoxyLoK's nodes and nothing else. Returns how many."""
    nodes = tube_nodes()
    if nodes:
        op = GroupedOperation()
        for n in nodes:
            op.addOperation(RemoveSceneNodeOperation(n))
        op.push()
        Application.getInstance().getController().getScene().sceneChanged.emit(_root())
    return len(nodes)


def _moved(node, start):
    """How a node has moved since `start`, as a 4x4 matrix."""
    now = numpy.array(node.getWorldTransformation().getData(), numpy.float64)
    return now.dot(numpy.linalg.inv(start))


def current_tubes():
    """(tubes and links where they are now, engine settings, notes). Raises EpoxyLokError."""
    nodes = tube_nodes()
    if not nodes:
        raise engine.EpoxyLokError("There are no EpoxyLoK tubes in the scene. Add tubes first.")
    if _record is None or _record["node"] not in nodes or len(nodes) > 1:
        raise engine.EpoxyLokError("These tubes were not added in this session (or were copied), so their places "
                                   "are not known. Press Remove tubes, then Add tubes again.")
    delta = _moved(_record["node"], _record["start"])
    lin = delta[:3, :3]
    upright = (numpy.allclose(lin.dot(lin.T), numpy.eye(3), atol=1e-4) and abs(lin[1, 1] - 1) < 1e-4
               and abs(delta[1, 3]) < 0.02 and numpy.linalg.det(lin) > 0)
    if not upright:
        raise engine.EpoxyLokError("The tubes were tipped, resized, mirrored or lifted after they were added. "
                                   "Press Remove tubes, then Add tubes again.")
    notes = []
    for model, start in _record["models"]:
        if model.getParent() is None:
            notes.append("A model the tubes were made for has been removed. Add tubes again.")
        elif not numpy.allclose(_moved(model, start), delta, atol=0.05):
            notes.append("The model and the tubes have not moved together, so the tubes are no longer where they "
                         "were planned. Press Add tubes again.")
    def move(x, y):
        p = delta.dot(numpy.array([x, 0.0, -y, 1.0]))
        return float(p[0]), float(-p[2])

    tubes, links = [], []
    for t in _record["stats"].tubes:
        moved = engine.Tube(**t.as_dict())
        moved.x, moved.y = move(t.x, t.y)
        tubes.append(moved)
    for k in _record["stats"].links:
        moved = engine.Link(**k.as_dict())
        moved.ax, moved.ay = move(k.ax, k.ay)
        moved.bx, moved.by = move(k.bx, k.by)
        links.append(moved)
    return tubes, links, _record["stats"].settings, list(dict.fromkeys(notes))


def gcode_offset():
    """File coordinates minus Cura's printer coordinates (the middle of the bed is 0, 0 in Cura)."""
    stack = Application.getInstance().getGlobalContainerStack()
    if stack.getProperty("machine_center_is_zero", "value"):
        return 0.0, 0.0
    return (0.5 * float(stack.getProperty("machine_width", "value")),
            0.5 * float(stack.getProperty("machine_depth", "value")))


def sliced_lines():
    """The current sliced file as a list of lines. Raises EpoxyLokError if there is none."""
    app = CuraApplication.getInstance()
    scene = app.getController().getScene()
    plate = app.getMultiBuildPlateModel().activeBuildPlate
    chunks = getattr(scene, "gcode_dict", {}).get(plate)
    state = getattr(app.getBackend(), "_backend_state", None)
    if not chunks or (state is not None and getattr(state, "name", "Done") not in ("Done", "Disabled")):
        raise engine.EpoxyLokError("There is no finished slice to check. Press Slice, wait for it, "
                                   "then Check slice.")
    return "".join(chunks).split("\n")


class _CheckJob(Job):
    def __init__(self, lines, tubes, links, settings, offset, on_progress):
        super().__init__()
        self.args = (lines, tubes, links, settings, offset)
        self.on_progress = on_progress
        self.result, self.error = None, None
        self._stop = threading.Event()

    def cancel(self):
        self._stop.set()

    def _progress(self, count):
        if self._stop.is_set():
            raise engine.Cancelled()
        if self.on_progress:
            self.on_progress(min(0.99, count / float(max(1, len(self.args[0])))), "Checking the sliced file")

    def run(self):
        try:
            lines, tubes, links, settings, offset = self.args
            self.result = engine.check_gcode(lines, tubes, settings, offset=offset, links=links,
                                             progress=self._progress)
        except engine.Cancelled:
            self.error = "Cancelled."
        except Exception as exc:
            Logger.logException("e", "EpoxyLoK check failed")
            self.error = str(exc) or type(exc).__name__


def check_slice(on_done=None, on_error=None, on_progress=None):
    """Checks the current slice. on_done(result): {"text", "ok", "check": engine.CheckResult}."""
    try:
        tubes, links, settings, notes = current_tubes()
        lines = sliced_lines()
    except engine.EpoxyLokError as exc:
        if on_error:
            on_error(str(exc))
        return None
    job = _CheckJob(lines, tubes, links, settings, gcode_offset(), on_progress)

    def finished(done):
        if done.error:
            if on_error:
                on_error(done.error)
        elif on_done:
            on_done({"text": "\n".join([done.result.human()] + notes), "ok": done.result.ok and not notes,
                     "check": done.result})

    job._finished_callback = finished
    job.finished.connect(finished)
    job.start()
    return job
