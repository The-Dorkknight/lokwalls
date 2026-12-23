# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Developer tool: end-to-end test of the FlatLock + Shift-LoK Cura plug-in inside a real Cura.

Environment variables:
  LOKWALLS_SELFTEST_STL     model to load (the test does nothing without it)
  LOKWALLS_SELFTEST_OUT     folder for original.gcode, changed.gcode, second.gcode and result.txt
  LOKWALLS_SELFTEST_PATTERN flatlock (default), shiftlok or off
  LOKWALLS_SELFTEST_PINS    potato, balanced or performance: also switch PinLoK on (Grid 35 %)
  LOKWALLS_SELFTEST_WALLS   wall line count to use (default 4)
  LOKWALLS_SELFTEST_STAY    seconds to keep Cura open afterwards (for screenshots)
"""
import io
import os
import traceback

from PyQt6.QtCore import QTimer, QUrl

from UM.Extension import Extension
from UM.Logger import Logger
from UM.PluginRegistry import PluginRegistry
from cura.CuraApplication import CuraApplication


class SelfTest(Extension):
    def __init__(self):
        super().__init__()
        self._stl = os.environ.get("LOKWALLS_SELFTEST_STL")
        if not self._stl:
            return
        self._out = os.environ.get("LOKWALLS_SELFTEST_OUT", os.getcwd())
        self._app = CuraApplication.getInstance()
        self._done = False
        self._lines = []
        prefs = self._app.getPreferences()
        for key, value in (("cura/active_mode", 1), ("cura/categories_expanded", "shell"),
                           ("general/auto_slice", True),
                           # the engine's crash reporter runs out of memory in containers
                           ("info/send_engine_crash", False)):
            try:
                prefs.addPreference(key, value)
                prefs.setValue(key, value)
            except Exception:
                pass
        os.environ["USE_SENTRY"] = "0"
        self._app.engineCreatedSignal.connect(self._engine_created)
        Logger.log("i", "LOKWALLS-SELFTEST armed")

    def _engine_created(self):
        Logger.log("i", "LOKWALLS-SELFTEST engine created")
        self._start_timer = QTimer()
        self._start_timer.setSingleShot(True)
        self._start_timer.setInterval(6000)
        self._start_timer.timeout.connect(self._begin)
        self._start_timer.start()

    def _say(self, text):
        Logger.log("i", "LOKWALLS-SELFTEST %s" % text)
        self._lines.append(text)
        try:
            with open(os.path.join(self._out, "result.txt"), "w") as fh:
                fh.write("\n".join(self._lines) + "\n")
        except OSError:
            pass

    def _guard(self, fn):
        try:
            fn()
        except Exception:
            self._say("FAIL exception:\n" + traceback.format_exc())
            self._finish()

    def _begin(self):
        self._guard(self._begin_inner)

    def _begin_inner(self):
        app = self._app
        if not app.getGlobalContainerStack():
            app.getMachineManager().addMachine("creality_ender3", "LoK Walls test printer")
        stack = app.getGlobalContainerStack()
        self._say("printer: %s" % stack.getName())
        for key in ("lokwalls_pattern", "lokwalls_fl_amplitude", "lokwalls_fl_surface", "lokwalls_fl_slow",
                    "lokwalls_sl_walls", "lokwalls_sl_slow"):
            self._say("setting %s = %r (label %r, options %r)" % (
                key, stack.getProperty(key, "value"), stack.getProperty(key, "label"),
                list((stack.getProperty(key, "options") or {}).keys()) if key == "lokwalls_pattern" else None))
        walls = int(os.environ.get("LOKWALLS_SELFTEST_WALLS", "4"))
        stack.extruderList[0].userChanges.setProperty("wall_line_count", "value", walls)
        pattern = os.environ.get("LOKWALLS_SELFTEST_PATTERN", "flatlock")
        stack.userChanges.setProperty("lokwalls_pattern", "value", pattern)
        pins = os.environ.get("LOKWALLS_SELFTEST_PINS")
        if pins:
            stack.userChanges.setProperty("lokwalls_pins", "value", True)
            stack.userChanges.setProperty("lokwalls_pin_mode", "value", pins)
            ex = stack.extruderList[0].userChanges
            ex.setProperty("infill_pattern", "value", "grid")
            ex.setProperty("infill_sparse_density", "value", 35)
            self._say("PinLoK on: %r mode %r, infill %r %r" % (
                stack.getProperty("lokwalls_pins", "value"), stack.getProperty("lokwalls_pin_mode", "value"),
                stack.extruderList[0].getProperty("infill_pattern", "value"),
                stack.extruderList[0].getProperty("infill_sparse_density", "value")))
        self._say("lokwalls_pattern now %r, walls %r" % (
            stack.getProperty("lokwalls_pattern", "value"),
            stack.extruderList[0].getProperty("wall_line_count", "value")))
        # give Cura a moment to rebuild the build volume for the new printer
        self._load_timer = QTimer()
        self._load_timer.setSingleShot(True)
        self._load_timer.setInterval(4000)
        self._load_timer.timeout.connect(lambda: self._guard(self._load))
        self._load_timer.start()

    def _load(self):
        app = self._app
        app.readLocalFile(QUrl.fromLocalFile(self._stl))
        self._timer = QTimer()
        self._timer.setInterval(1500)
        self._timer.timeout.connect(lambda: self._guard(self._poll))
        self._timer.start()
        self._polls = 0

    def _centre(self):
        from UM.Math.Vector import Vector
        from UM.Scene.Iterator.DepthFirstIterator import DepthFirstIterator
        for node in DepthFirstIterator(self._app.getController().getScene().getRoot()):
            if node.getMeshData() and node.callDecoration("isSliceable"):
                pos = node.getPosition()
                if abs(pos.x) > 1 or abs(pos.z) > 1:
                    node.setPosition(Vector(0, pos.y, 0))
                    self._say("moved %s to the middle of the bed" % node.getName())

    def _poll(self):
        self._polls += 1
        if self._polls == 2:
            self._centre()
        scene = self._app.getController().getScene()
        gcode_dict = getattr(scene, "gcode_dict", None) or {}
        gcode_list = gcode_dict.get(self._app.getMultiBuildPlateModel().activeBuildPlate)
        backend = self._app.getBackend()
        state = getattr(backend, "_backend_state", None)
        if self._polls in (5, 20) and not gcode_list:
            backend.forceSlice()
        if gcode_list and len(gcode_list) > 3 and str(state).endswith("Done") or (gcode_list and self._polls > 40):
            self._timer.stop()
            self._save(gcode_list)
        elif self._polls > 80:
            self._timer.stop()
            self._say("FAIL slicing did not finish (state %r)" % (state,))
            self._finish()

    def _write(self, name):
        writer = PluginRegistry.getInstance().getPluginObject("GCodeWriter")
        stream = io.StringIO()
        ok = writer.write(stream, None)
        with open(os.path.join(self._out, name), "w", newline="") as fh:
            fh.write(stream.getvalue())
        return ok, len(stream.getvalue())

    def _save(self, gcode_list):
        self._say("sliced: %d chunks" % len(gcode_list))
        self._say("original.gcode written: %r" % (self._write("original.gcode"),))
        # exactly what every Cura output device does before it writes
        manager = self._app.getOutputDeviceManager()
        manager.writeStarted.emit(manager.getOutputDevice("local_file"))
        self._say("changed.gcode written: %r" % (self._write("changed.gcode"),))
        # a second save must not process twice
        manager.writeStarted.emit(manager.getOutputDevice("local_file"))
        self._say("second.gcode written: %r" % (self._write("second.gcode"),))
        self._say("DONE")
        self._finish()

    def _finish(self):
        stay = int(os.environ.get("LOKWALLS_SELFTEST_STAY", "0"))
        QTimer.singleShot(stay * 1000 + 500, self._app.quit)


def getMetaData():
    return {}


def register(app):
    return {"extension": SelfTest()}
