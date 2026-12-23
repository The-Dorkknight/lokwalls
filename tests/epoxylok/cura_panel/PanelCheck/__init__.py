# Copyright (c) 2026 Matthew Armstrong (https://github.com/The-Dorkknight)
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""Test-only plug-in: works the control panel in a real Cura with simulated mouse and keyboard. See run.sh."""
import json, os, re, traceback
from PyQt6.QtCore import QCoreApplication, QEvent, QPointF, Qt, QTimer, QUrl
from PyQt6.QtGui import QKeyEvent, QMouseEvent
from UM.Extension import Extension
from UM.Logger import Logger
from UM.Math.Vector import Vector
from UM.Scene.Selection import Selection
from cura.CuraApplication import CuraApplication
L, N = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton


def prop(i, n):
    try:
        return i.property(n)
    except Exception:
        return None


class PanelCheck(Extension):
    def __init__(self):
        super().__init__()
        self.out = os.environ.get("PC_OUT", "")
        if not self.out:
            return
        self.app = CuraApplication.getInstance()
        self.app.engineCreatedSignal.connect(self.engine)
        self.app.initializationFinished.connect(lambda: QTimer.singleShot(5000, self.begin))

    def engine(self):
        p = self.app.getPreferences()
        p.setValue("general/accepted_user_agreement", True)
        p.setValue("info/send_engine_crash", False)
        p.setValue("info/send_slice_info", False)
        p.setValue("general/auto_slice", False)
        if self.app.getMachineManager().activeMachine is None:
            self.app.getMachineManager().addMachine("creality_ender3", "T")

    def log(self, *a):
        Logger.log("i", "%s", "[PC] " + " ".join(map(str, a)))

    def check(self, what, ok, info=""):
        self.log("PASS" if ok else "FAIL", what, info)

    def begin(self):
        self.steps = self.run()
        self.next()

    def next(self):
        try:
            wait = next(self.steps)
        except StopIteration:
            self.log("DONE")
            QTimer.singleShot(300, QCoreApplication.quit)
            return
        except Exception:
            self.log("FAIL", "stopped:", traceback.format_exc().replace("\n", " / "))
            QCoreApplication.quit()
            return
        QTimer.singleShot(wait, self.next)

    def items(self, i):
        yield i
        for c in i.childItems():
            yield from self.items(c)

    def named(self, w, name):
        return next((i for i in self.items(w.contentItem()) if i.objectName() == name and i.isVisible()), None)

    def mouse(self, w, p, clicks=1):
        g = QPointF(w.mapToGlobal(p.toPoint()))
        for t, b in ((QEvent.Type.MouseButtonPress, L), (QEvent.Type.MouseButtonRelease, N)):
            QCoreApplication.sendEvent(w, QMouseEvent(t, p, g, L, b, Qt.KeyboardModifier.NoModifier))

    def click(self, w, name):
        i = self.named(w, name)
        if i is None:
            self.check("find " + name, False)
            return
        f = next((a for a in self.scrollers(w) if self.inside(a, i)), None)
        if f is not None:                       # bring it into view, as a user would with the wheel
            y = i.mapToItem(f.property("contentItem"), QPointF(0, 0)).y()
            f.setProperty("contentY", max(0.0, min(y - 60, f.property("contentHeight") - f.height())))
        QCoreApplication.processEvents()
        self.mouse(w, i.mapToScene(QPointF(min(12, i.width() / 2), i.height() / 2)))

    def scrollers(self, w):
        return [i for i in self.items(w.contentItem()) if i.metaObject().className().startswith("QQuickFlickable")]

    def inside(self, a, i):
        while i is not None:
            if i is a:
                return True
            i = i.parentItem()
        return False

    def type(self, w, text):
        def key(k, mods=Qt.KeyboardModifier.NoModifier, t=""):
            for e in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                QCoreApplication.sendEvent(w, QKeyEvent(e, k, mods, t))
        key(Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        for c in text:
            key(0, t=c)

    def tool(self):
        w = self.app.getMainWindow()
        for i in self.items(w.contentItem()):
            if i.isVisible() and str(prop(i, "text") or "").startswith("EpoxyLoK") and i.width() < 80 and i.height() > 20:
                self.mouse(w, i.mapToScene(QPointF(i.width() / 2, i.height() / 2)))
                return True
        return False

    def drag(self, main, spot, model):
        """Press on the model, move 60 px sideways in steps, release. Returns how far it moved (mm)."""
        before = model.getWorldPosition()
        g = lambda p: QPointF(main.mapToGlobal(p.toPoint()))
        mods = Qt.KeyboardModifier.NoModifier
        QCoreApplication.sendEvent(main, QMouseEvent(QEvent.Type.MouseButtonPress, spot, g(spot), L, L, mods))
        p = spot
        for k in range(1, 11):
            yield 40
            p = QPointF(spot.x() + 6 * k, spot.y())
            QCoreApplication.sendEvent(main, QMouseEvent(QEvent.Type.MouseMove, p, g(p), N, L, mods))
        yield 40
        QCoreApplication.sendEvent(main, QMouseEvent(QEvent.Type.MouseButtonRelease, p, g(p), L, N, mods))
        yield 400
        return (model.getWorldPosition() - before).length()

    def slice(self):
        """Slice in the GUI app and wait for it. Sets self.sliced."""
        backend = self.app.getBackend()
        self.sliced = False
        for m in list(self.app.getVisibleMessages()):
            m.hide()
        # Cura may already be slicing by itself; forcing a second slice on top of that can leave it stuck
        yield 700
        busy = getattr(backend._backend_state, "name", "") in ("Processing", "NotStarted") and getattr(backend, "_slicing", False)
        if not busy:
            backend.forceSlice()
        for n in range(240):
            yield 500
            if n in (60, 120):
                self.log("slice not finished after", n // 2, "s: asking again")
                backend.forceSlice()
            plate = self.app.getMultiBuildPlateModel().activeBuildPlate
            chunks = getattr(self.app.getController().getScene(), "gcode_dict", {}).get(plate)
            if chunks and getattr(backend._backend_state, "name", "") == "Done":
                self.sliced = True
                return

    def wait_status(self, ext):
        for _ in range(120):
            yield 500
            if ext._job is None:
                return

    def all_ok(self, ext):
        m = re.search(r"(\d+) of (\d+) tubes ok", ext.panel.status)
        bad = re.search("BLOCKED|NO WALL|NOT FOUND|MISSING", ext.panel.status)
        return bool(m) and m.group(1) == m.group(2) and int(m.group(1)) > 0 and not bad

    def quiet(self):
        for m in list(self.app.getVisibleMessages()):
            m.hide()

    def run(self):
        import numpy
        main, pref = self.app.getMainWindow(), lambda k: self.app.getPreferences().getValue("epoxylok/" + k)
        self.log("Cura", self.app.getVersion())
        # LoK Walls: its own wall setting must still be there next to EpoxyLoK
        g = self.app.getGlobalContainerStack()
        self.check("LoK Walls setting still there", g.getProperty("lokwalls_pattern", "label") is not None,
                   g.getProperty("lokwalls_pattern", "label"))
        lw = [e for e in self.app.getExtensions() if getattr(e, "getMenuName", lambda: "")() == "FlatLock + Shift-LoK"]
        names = [n for n in (lw[0].getMenuItemList() if lw else [])]
        self.check("EpoxyLoK entries in the LoK Walls menu", any(n.startswith("EpoxyLoK") for n in names), names)
        self.app.readLocalFile(QUrl.fromLocalFile(os.environ["PC_MODEL"]))
        yield 7000
        # A machine added by script into an empty profile can come up with "wall thickness 0" typed into the
        # extruder's user settings (seen in 5.13, no walls would be printed). Take that out, as a user would.
        ext0 = self.app.getGlobalContainerStack().extruderList[0]
        self.log("extruder user settings at start", {k: ext0.userChanges.getProperty(k, "value") for k in ext0.userChanges.getAllKeys()})
        for k in list(ext0.userChanges.getAllKeys()):
            ext0.userChanges.removeInstance(k)
        yield 3000
        self.log("walls now", ext0.getProperty("wall_line_count", "value"))
        c = self.app.getController()
        root = c.getScene().getRoot()
        model = [n for n in root.getAllChildren() if n.callDecoration("isSliceable")][0]
        ours = lambda: [n.getName() for n in root.getAllChildren() if n.getName().startswith("EpoxyLoK")]
        mesh = model.getMeshData().getVertices().tobytes()
        place = model.getWorldTransformation().getData().copy()
        own = lambda: sorted(model.callDecoration("getStack").getTop().getAllKeys())
        keys = own()
        stage = c.getActiveStage().getPluginId()
        # One slice of the plain model first, before our plug-in does anything. In this test machine the first
        # engine run of a fresh Cura often grows until it is killed for memory; the log says whether it did.
        yield from self.slice()
        self.log("warm-up slice of the plain model, without tubes:", "ok" if self.sliced else "FAILED (not ours)")
        Selection.clear(); Selection.add(model)
        yield 800
        self.check("tool-bar icon found", self.tool())
        yield 1500
        ext = c.getActiveTool()._extension
        w = ext.panel.window()
        self.check("icon opens the control panel", w is not None and w.isVisible())
        self.check("Cura is not blocked by it", w.modality() == Qt.WindowModality.NonModal and w.transientParent() is not None)
        self.check("small panel beside the icon", self.named(main, "openPanel") is not None)
        w.grabWindow().save(self.out + "/panel.png"); main.grabWindow().save(self.out + "/main.png")
        have = {i.objectName()[6:] for i in self.items(w.contentItem()) if i.objectName().startswith("field_")}
        want = {k for s in json.loads(ext.panel.layoutJson)["sections"] for f in s.get("fields", []) for k in ([f["key"]] if f["type"] != "choice" else [f["key"] + "_" + o[0] for o in f["options"]])}
        self.check("every setting is in the window", have == want, len(want))
        self.click(w, "field_recess_spacing"); self.type(w, "99")
        self.click(w, "field_count")
        yield 200
        self.check("99 is kept at the limit 15", float(pref("recess_spacing")) == 15, ext.panel.status)
        self.click(w, "field_recess_spacing"); self.type(w, "abc")
        self.click(w, "field_count")
        yield 200
        self.check("nonsense is refused", float(pref("recess_spacing")) == 15, ext.panel.status)
        self.click(w, "panel_reset")
        yield 300
        self.check("Reset settings", float(pref("recess_spacing")) == 10 and str(pref("recess")) == "1")

        self.click(w, "panel_check")
        yield 600
        self.check("Check with no tubes says so", "no EpoxyLoK tubes" in ext.panel.status, ext.panel.status)

        # a node of the sister plug-in that Remove must leave alone
        from UM.Mesh.MeshBuilder import MeshBuilder
        from cura.Scene.CuraSceneNode import CuraSceneNode
        from UM.Operations.AddSceneNodeOperation import AddSceneNodeOperation
        other = CuraSceneNode(); other.setName("Staligtights tubes")
        b = MeshBuilder(); b.addCube(2, 2, 2, Vector(60, 1, 60)); other.setMeshData(b.build())
        AddSceneNodeOperation(other, root).push()
        Selection.clear(); Selection.add(model)

        self.click(w, "panel_add")
        yield from self.wait_status(ext)
        yield 800
        self.check("Add tubes makes one tube node", ours() == ["EpoxyLoK tubes"], ext.panel.status.replace(chr(10), " / "))
        node = [n for n in root.getAllChildren() if n.getName() == "EpoxyLoK tubes"][0]
        top = node.callDecoration("getStack").getTop()
        self.check("tube node is a cutting mesh with no walls", top.getProperty("cutting_mesh", "value") is True and int(top.getProperty("wall_line_count", "value")) == 0)
        stack = model.callDecoration("getStack")
        self.log("model settings", {k: stack.getProperty(k, "value") for k in ("layer_height", "layer_height_0", "wall_line_width_x", "wall_line_count", "multiple_mesh_overlap")})
        yield from self.slice()
        self.check("sliced in the GUI app", self.sliced)
        self.click(w, "panel_check")
        yield from self.wait_status(ext)
        yield 800
        self.check("Check slice says ok", self.all_ok(ext), ext.panel.status.replace(chr(10), " / "))
        plate = self.app.getMultiBuildPlateModel().activeBuildPlate
        open(self.out + "/sliced.gcode", "w").write("".join(c.getScene().gcode_dict[plate]))
        self.check("Cura stayed on the same stage", c.getActiveStage().getPluginId() == stage)
        w.grabWindow().save(self.out + "/checked.png"); main.grabWindow().save(self.out + "/sliced.png")

        # see the holes: Preview, one layer through a recess, looked at from above
        c.setActiveStage("PreviewStage")
        yield 4000
        view = c.getActiveView()
        cam = c.getScene().getActiveCamera()
        if hasattr(view, "setLayer"):
            view.setLayer(20); view.setMinimumLayer(20)
        self.quiet(); w.hide()
        cam.setPosition(Vector(0, 90, 1)); cam.lookAt(Vector(0, 0, 0))
        yield 3000
        main.grabWindow().save(self.out + "/layer.png")
        if hasattr(view, "setLayer"):
            view.setMinimumLayer(0); view.setLayer(200)
        c.setActiveStage(stage); w.show()
        yield 1500

        # move model and tubes together, sideways
        from UM.Scene.SceneNode import SceneNode
        from UM.Operations.TranslateOperation import TranslateOperation
        TranslateOperation(model, Vector(23, 0, -11)).push(); TranslateOperation(node, Vector(23, 0, -11)).push()
        yield 1500
        yield from self.slice()
        self.click(w, "panel_check")
        yield from self.wait_status(ext)
        yield 800
        self.check("moved together: still ok", self.all_ok(ext) and "not moved together" not in ext.panel.status, ext.panel.status.replace(chr(10), " / "))
        TranslateOperation(model, Vector(9, 0, 0)).push()
        yield 1500
        yield from self.slice()
        self.click(w, "panel_check")
        yield from self.wait_status(ext)
        yield 800
        self.check("model moved alone: told so", "not moved together" in ext.panel.status, ext.panel.status.replace(chr(10), " / "))
        TranslateOperation(model, Vector(-32, 0, 11)).push()
        yield 800
        self.check("model back where it was", numpy.allclose(model.getWorldTransformation().getData(), place, atol=1e-3))

        # open bottom, smaller spacing; Add again replaces
        Selection.clear(); Selection.add(model)
        self.click(w, "field_bottom_open")
        yield 300
        self.check("choice works and greys out what doesn't apply", pref("bottom") == "open" and not self.named(w, "field_bottom_skin").isEnabled())
        self.click(w, "panel_add")
        yield from self.wait_status(ext)
        yield 800
        self.check("Add again replaces the tubes", ours() == ["EpoxyLoK tubes"], ext.panel.status.replace(chr(10), " / "))
        yield from self.slice()
        self.click(w, "panel_check")
        yield from self.wait_status(ext)
        yield 800
        self.check("open bottom: Check slice says ok", self.all_ok(ext), ext.panel.status.replace(chr(10), " / "))

        # M3 rod with epoxy taper plugs
        Selection.clear(); Selection.add(model)
        grey = not self.named(w, "field_plug_mouth").isEnabled()
        self.click(w, "field_fill_m3")
        yield 300
        self.check("M3 rod switches its boxes on", grey and pref("fill") == "m3" and self.named(w, "field_plug_mouth").isEnabled())
        self.click(w, "field_plug_mouth"); self.type(w, "6")
        self.click(w, "field_count")
        yield 300
        self.quiet()
        self.click(w, "panel_add")
        yield from self.wait_status(ext)
        yield 800
        self.check("M3 rod: Add makes a plugged hole", ours() == ["EpoxyLoK tubes"] and "cut the rod" in ext.panel.status and "Epoxy for the plugs" in ext.panel.status, ext.panel.status.replace(chr(10), " / "))
        yield from self.slice()
        self.click(w, "panel_check")
        yield from self.wait_status(ext)
        yield 800
        self.check("M3 rod: Check slice says ok", self.all_ok(ext), ext.panel.status.replace(chr(10), " / "))
        w.grabWindow().save(self.out + "/checked_rod.png")
        self.click(w, "field_fill_epoxy")
        yield 300

        # stapled pairs, both kinds of bottom
        from UM.Operations.RotateOperation import RotateOperation
        from UM.Math.Quaternion import Quaternion
        Selection.clear(); Selection.add(model)
        self.click(w, "field_bottom_closed")
        yield 300
        greyed = not self.named(w, "field_pair_gap").isEnabled()
        self.click(w, "field_join_pairs")
        yield 300
        self.check("Stapled pairs switches its boxes on", pref("join") == "pairs" and greyed and self.named(w, "field_pair_gap").isEnabled() and self.named(w, "field_link_scale").isEnabled())
        for bottom in ("closed", "open"):
            self.click(w, "field_bottom_" + bottom)
            yield 300
            self.quiet()
            self.click(w, "panel_add")
            yield from self.wait_status(ext)
            yield 800
            self.check("pairs, %s bottom: Add makes a staple" % bottom, ours() == ["EpoxyLoK tubes"] and "staple 1" in ext.panel.status, ext.panel.status.replace(chr(10), " / "))
            yield from self.slice()
            self.click(w, "panel_check")
            yield from self.wait_status(ext)
            yield 800
            self.check("pairs, %s bottom: Check slice says ok" % bottom, self.all_ok(ext) and "staple 1: both links ok" in ext.panel.status, ext.panel.status.replace(chr(10), " / "))
            open(self.out + "/sliced_pairs_%s.gcode" % bottom, "w").write("".join(c.getScene().gcode_dict[self.app.getMultiBuildPlateModel().activeBuildPlate]))
            w.grabWindow().save(self.out + "/checked_pairs_%s.png" % bottom)
            if bottom == "closed":
                # layers through the bottom channel (layer 9), a recess, and the top groove (layer 192)
                c.setActiveStage("PreviewStage")
                yield 4000
                view = c.getActiveView()
                cam = c.getScene().getActiveCamera()
                self.quiet(); w.hide()
                for name, layer in (("channel", 9), ("groove", 192)):
                    view.setLayer(layer); view.setMinimumLayer(layer)
                    cam.setPosition(Vector(0, 90, 1)); cam.lookAt(Vector(0, 0, 0))
                    yield 2500
                    main.grabWindow().save(self.out + "/layer_%s.png" % name)
                view.setMinimumLayer(0); view.setLayer(200)
                c.setActiveStage(stage); w.show()
                yield 1500
        # turned a quarter and moved, model and tubes together: the links must be found again
        node = [n for n in root.getAllChildren() if n.getName() == "EpoxyLoK tubes"][0]
        for n in (model, node):
            RotateOperation(n, Quaternion.fromAngleAxis(1.5707963267948966, Vector.Unit_Y), Vector(0, 0, 0)).push()
        for n in (model, node):
            TranslateOperation(n, Vector(-17, 0, 14)).push()
        yield 1500
        yield from self.slice()
        self.click(w, "panel_check")
        yield from self.wait_status(ext)
        yield 800
        self.check("pairs turned 90 degrees and moved: still ok", self.all_ok(ext) and "staple 1: both links ok" in ext.panel.status and "not moved together" not in ext.panel.status, ext.panel.status.replace(chr(10), " / "))
        for n in (model,):
            TranslateOperation(n, Vector(17, 0, -14)).push()
            RotateOperation(n, Quaternion.fromAngleAxis(-1.5707963267948966, Vector.Unit_Y), Vector(0, 0, 0)).push()
        yield 800
        self.click(w, "panel_remove")
        yield 800
        self.check("Remove takes ours only", ours() == [] and other.getParent() is not None, ext.panel.status)
        self.check("model mesh, place and settings unchanged", model.getMeshData().getVertices().tobytes() == mesh and numpy.allclose(model.getWorldTransformation().getData(), place, atol=1e-3) and own() == keys, keys)
        yield from self.slice()
        self.click(w, "panel_check")
        yield 800
        self.check("Check after Remove says there are none", "no EpoxyLoK tubes" in ext.panel.status)

        # clicks on the model while the panel redraws
        Selection.clear(); Selection.add(model)
        cam.setPosition(Vector(0, 260, 60)); cam.lookAt(Vector(0, 10, 0))
        self.quiet()
        yield 1500
        spot = QPointF(main.width() * 0.5, main.height() * 0.5)
        hits = 0
        for k in range(20):
            w.update()
            yield 60 + 20 * (k % 5)
            self.mouse(main, spot)
            hits += Selection.isSelected(model)
            if not Selection.isSelected(model):
                Selection.add(model)
        self.check("20 clicks on the model while the panel redraws all hit it", hits == 20, hits)
        w.setGeometry(300, 200, 340, 420)
        yield 1200
        w.grabWindow().save(self.out + "/narrow.png")
        f = self.scrollers(w)[0]
        self.check("narrow: one column that scrolls", not w.property("twoColumns") and f.property("contentHeight") > f.height())
        w.setGeometry(260, 150, 900, 760)
        yield 1200
        w.grabWindow().save(self.out + "/wide.png")
        w.close()
        yield 500
        self.check("closes", not w.isVisible())
        if self.named(main, "openPanel") is None:
            self.tool(); yield 1000
        w.close()
        yield 300
        self.click(main, "openPanel")
        yield 1000
        self.check("reopens where it was, same size", w.isVisible() and (w.x(), w.y(), w.width(), w.height()) == (260, 150, 900, 760), (w.x(), w.y(), w.width(), w.height()))
        for name in ("Translate", "Scale"):
            c.setActiveTool(name + "Tool"); yield 700
            self.check("%s still works with it open" % name, c.getActiveTool().getPluginId() == name + "Tool" and w.isVisible())
        # a click and a drag straight after the panel opens from its icon (panel version 1 lost these).
        # First the same drag with the panel closed, so a harness fault is not blamed on the panel.
        w.close(); yield 300
        spot = QPointF(main.width() * 0.5, main.height() * 0.5)
        Selection.clear(); Selection.add(model)
        c.setActiveTool("TranslateTool"); yield 500
        moved0 = yield from self.drag(main, spot, model)
        self.log("drag with the panel closed moved the model by", round(moved0, 1))
        Selection.clear(); Selection.add(model); yield 300
        c.setActiveTool(None); yield 300
        self.tool(); yield 120                           # opens the panel; no waiting for it to settle
        Selection.clear()
        spot = QPointF(main.width() * 0.5, main.height() * 0.5)
        self.mouse(main, spot)
        yield 200
        self.check("click straight after opening selects the model", Selection.isSelected(model) and w.isVisible())
        c.setActiveTool(None); yield 300
        self.tool(); yield 120
        c.setActiveTool("TranslateTool"); yield 100
        moved = yield from self.drag(main, spot, model)
        if moved0 <= 1.0:      # the simulated drag does not move the model even with no panel: not a test
            self.log("NOT TESTED drag straight after opening: this harness's drag moved nothing even with the "
                     "panel closed (%.1f mm, %.1f mm)" % (moved0, moved))
        else:
            self.check("drag straight after opening moves the model", moved > 1.0 and w.isVisible(),
                       "%.1f mm (panel closed: %.1f mm)" % (moved, moved0))
        warn = [l for l in open(os.environ["PC_LOG"], errors="replace") if ("/LoKWalls/" in l or "EpoxyLoK" in l or "LoK Walls" in l) and ("WARNING" in l or "ERROR" in l) and "[PC]" not in l]
        self.check("no warnings from our files in Cura's log", not warn, warn[:3])


def getMetaData():
    return {}


def register(app):
    return {"extension": PanelCheck()}
