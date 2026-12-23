# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""LoK Walls for Cura.

Adds an 'Interlocking Wall Pattern' setting (and the settings that go with each
pattern) to the Walls section. When a pattern is chosen, the inner walls in the
G-code are rewritten at the moment it is saved, sent or printed.

  FlatLock   neighbouring inner walls alternate fat and thin, swapping every layer
  PinLoK     a separate switch: plastic pushed down into the open gaps of Grid
             infill every few layers ("pins"), so the infill holds across layers.
  EpoxyLoK   its own tool-bar icon and control panel (EpoxyLoKPart.py): tubes left
             in the part to fill with epoxy after printing.
"""
from collections import OrderedDict

from UM.Application import Application
from UM.Extension import Extension
from UM.Logger import Logger
from UM.Message import Message
from UM.Settings.ContainerRegistry import ContainerRegistry
from UM.Settings.DefinitionContainer import DefinitionContainer
from UM.Settings.SettingDefinition import SettingDefinition

from . import flatlock_engine as fl
from . import pinlok_engine as pl
from .EpoxyLoKPart import EpoxyLoKPart, EpoxyLoKTool  # noqa: F401  (EpoxyLoKTool is registered in __init__)

APP = "LoK Walls"
CATEGORY = "shell"          # the "Walls" section
PATTERN = "lokwalls_pattern"
FLAT_KEYS = ("lokwalls_fl_amplitude", "lokwalls_fl_surface", "lokwalls_fl_slow")
PINS = "lokwalls_pins"


class LoKWallsPlugin(Extension):
    def __init__(self):
        super().__init__()
        self._application = Application.getInstance()
        common = {"settable_per_mesh": False, "settable_per_extruder": False,
                  "settable_per_meshgroup": False}
        options = OrderedDict([("off", "Off"), ("flatlock", "FlatLock (fat and thin walls)")])
        self._settings = OrderedDict()
        self._settings[PATTERN] = dict(common, **{
            "label": "Interlocking Wall Pattern",
            "description": "EXPERIMENTAL, not yet proven on a real printer. Changes the inner walls "
                           "so that they key into each other; the outer wall is never changed. "
                           "FlatLock makes neighbouring inner walls alternately fat and thin and "
                           "swaps them every layer; layer height stays the same and no tool path "
                           "moves. Needs 3 or more walls. The change is made "
                           "when the G-code is saved or sent, so the Preview does not show it.",
            "type": "enum",
            "options": options,
            "default_value": "off",
        })
        flat_on = "%s == 'flatlock'" % PATTERN
        self._settings["lokwalls_fl_amplitude"] = dict(common, **{
            "label": "FlatLock Strength",
            "description": "How much fatter and thinner the walls get. 25 means fat walls get 125% "
                           "flow and thin walls 75%. Over a pair of layers the amount of plastic stays "
                           "the same.",
            "unit": "%",
            "type": "float",
            "default_value": 25,
            "minimum_value": "5",
            "maximum_value": "45",
            "maximum_value_warning": "35",
            "enabled": flat_on,
        })
        self._settings["lokwalls_fl_surface"] = dict(common, **{
            "label": "FlatLock Surface Protection",
            "description": "How gently to treat the inner wall that touches the outer wall. Balanced "
                           "gives it half the strength; Maximum leaves it alone (then you need 4 or "
                           "more walls); Off gives it the full strength.",
            "type": "enum",
            "options": OrderedDict([("off", "Off"), ("balanced", "Balanced"), ("max", "Maximum")]),
            "default_value": "balanced",
            "enabled": flat_on,
        })
        self._settings["lokwalls_fl_slow"] = dict(common, **{
            "label": "FlatLock Slow Fat Walls",
            "description": "Print the fat walls slower so the hot end is never asked for more plastic "
                           "per second than Cura planned.",
            "type": "bool",
            "default_value": True,
            "enabled": flat_on,
        })
        self._settings[PINS] = dict(common, **{
            "label": "Pinned Infill (PinLoK)",
            "description": "EXPERIMENTAL, not yet proven on a real printer. Every few layers the nozzle "
                           "stops over half of the open gaps in the infill and pushes a blob of plastic "
                           "down into each one, so the infill is tied together across several layers "
                           "(the other half get theirs on the next pin layer). Needs Grid infill at "
                           "about 35-40%. Adds plastic and print time: on a 30 mm block about 60% "
                           "more plastic and 1.5 to 2.5 times the print time. Walls and skins are not changed. "
                           "Made when the G-code is saved or sent, so the Preview does not show it; "
                           "the LoK Walls G-code viewer does.",
            "type": "bool",
            "default_value": False,
        })
        self._settings["lokwalls_pin_mode"] = dict(common, **{
            "label": "PinLoK Mode",
            "description": "Potato: small pins every 2 layers, pushed gently, so a stock hot end "
                           "(Ender 3 and the like) never leaves plastic half-way down a gap long enough "
                           "to harden. Balanced: bigger pins every 4 layers. Performance: the same "
                           "pins pushed at 8 mm³/s, for hot ends that melt plastic quickly.",
            "type": "enum",
            "options": OrderedDict((k, pl.MODE_TEXT[k]) for k in ("potato", "balanced", "performance")),
            "default_value": "potato",
            "enabled": PINS,
        })

        ContainerRegistry.getInstance().containerLoadComplete.connect(self._onContainerLoadComplete)
        self._application.getOutputDeviceManager().writeStarted.connect(self._onWriteStarted)
        self._application.engineCreatedSignal.connect(self._onEngineCreated)

        self.setMenuName(APP)
        # EpoxyLoK: tubes to fill with epoxy after printing, with its own control panel
        self.epoxy = EpoxyLoKPart(fl.__version__)
        self.epoxy.menu(self)
        self.addMenuItem("About", self._about)

    # ---- settings ----------------------------------------------------------

    def _onContainerLoadComplete(self, container_id):
        try:
            self._addSettings(container_id)
        except Exception:
            # never let a problem here stop Cura from loading a printer
            Logger.logException("w", "%s could not add its settings to %s" % (APP, container_id))

    def _addSettings(self, container_id):
        registry = ContainerRegistry.getInstance()
        if not registry.isLoaded(container_id):
            return
        try:
            container = registry.findContainers(id=container_id)[0]
        except IndexError:
            return
        if not isinstance(container, DefinitionContainer):
            return
        if container.getMetaDataEntry("type") == "extruder":
            return
        category = container.findDefinitions(key=CATEGORY)
        if not category or container.findDefinitions(key=PATTERN):
            return
        category = category[0]
        for key, data in self._settings.items():
            definition = SettingDefinition(key, container, category, None)
            definition.deserialize(data)
            # Uranium has no public way to add a setting to a loaded definition,
            # so (like other setting plug-ins) reach into it directly.
            category._children.append(definition)
            container._definition_cache[key] = definition
            container._updateRelations(definition)

    def _onEngineCreated(self):
        # Show the new settings without the user having to hunt for them (once per key,
        # so settings added by a later version also appear once).
        try:
            prefs = self._application.getPreferences()
            prefs.addPreference("lokwalls/keys_made_visible", "")
            done = [k for k in (prefs.getValue("lokwalls/keys_made_visible") or "").split(";") if k]
            todo = [k for k in self._settings if k not in done]
            if not todo:
                return
            visible = prefs.getValue("general/visible_settings") or ""
            names = [v for v in visible.split(";") if v]
            for key in todo:
                if key not in names:
                    names.append(key)
            prefs.setValue("general/visible_settings", ";".join(names))
            prefs.setValue("lokwalls/keys_made_visible", ";".join(done + todo))
            self._introduce(prefs)
        except Exception:
            Logger.logException("w", "%s could not make its settings visible" % APP)

    def _introduce(self, prefs):
        """Once, say where the settings are: Cura shows nothing in an empty window."""
        prefs.addPreference("lokwalls/intro_shown", False)
        if prefs.getValue("lokwalls/intro_shown"):
            return
        prefs.setValue("lokwalls/intro_shown", True)
        Message("Open the print settings and look in Walls for 'Interlocking Wall Pattern' and "
                "'Pinned Infill' (or search for 'lok'). EpoxyLoK has its own icon in the tool bar once a "
                "model is loaded. There is also an Extensions > %s menu." % APP,
                title="%s is installed" % APP, lifetime=30).show()

    def _stack(self):
        return self._application.getGlobalContainerStack()

    def _about(self):
        Message("%s %s (Built %s) - WORK IN PROGRESS, many features may be broken.\n"
                "FlatLock: fat and thin interlocking walls.\n"
                "PinLoK: pinned infill.\n"
                "EpoxyLoK: tubes to fill with epoxy after printing.\n"
                "Copyright Matthew Armstrong (https://github.com/The-Dorkknight).\n"
                "PolyForm Noncommercial License 1.0.0. No warranty: watch your first prints."
                % (APP, fl.__version__, fl.__build_date__),
                title="About %s" % APP, lifetime=0).show()

    # ---- G-code --------------------------------------------------------------

    def _measure(self, s, stack):
        try:
            extruder = stack.extruderList[0]
            s.wall_spacing = float(extruder.getProperty("wall_line_width_x", "value"))
            s.filament_diameter = float(extruder.getProperty("material_diameter", "value"))
        except Exception:
            pass                      # the engines measure the spacing themselves

    def _flat_settings(self, stack):
        s = fl.Settings()
        s.amplitude = float(stack.getProperty("lokwalls_fl_amplitude", "value")) / 100.0
        s.first_wall_scale = fl.SURFACE_PRESETS.get(str(stack.getProperty("lokwalls_fl_surface", "value")), 0.5)
        s.slow_fat = bool(stack.getProperty("lokwalls_fl_slow", "value"))
        self._measure(s, stack)
        return s.validate()

    def _pin_settings(self, stack):
        mode = str(stack.getProperty("lokwalls_pin_mode", "value"))
        s = pl.Settings(mode if mode in pl.MODES else "potato")
        try:
            s.filament_diameter = float(stack.extruderList[0].getProperty("material_diameter", "value"))
        except Exception:
            pass
        return s.validate()

    def _onWriteStarted(self, output_device):
        stack = self._stack()
        if not stack:
            return
        title = APP
        try:
            pattern = str(stack.getProperty(PATTERN, "value"))
            pins = bool(stack.getProperty(PINS, "value"))
            if pattern != "flatlock":           # ("shiftlok" from an old test build: not in this version)
                pattern = None
            if pattern is None and not pins:
                return
            scene = self._application.getController().getScene()
            gcode_dict = getattr(scene, "gcode_dict", None)
            if not gcode_dict:
                return
            plate = self._application.getMultiBuildPlateModel().activeBuildPlate
            gcode_list = gcode_dict.get(plate)
            if not gcode_list:
                return
            texts = []
            if pattern:
                title = "FlatLock"
                new_list, stats = fl.process_chunks(gcode_list, self._flat_settings(stack))
                if not stats.already:
                    gcode_list = new_list
                    texts.append(stats.human())
            if pins:
                title = "PinLoK"
                new_list, stats = pl.process_chunks(gcode_list, self._pin_settings(stack))
                if not stats.already:
                    gcode_list = new_list
                    texts.append(stats.human())
            if not texts:
                return
            gcode_dict[plate] = gcode_list
            setattr(scene, "gcode_dict", gcode_dict)
            for text in texts:
                Logger.log("i", text)
            Message("\n".join(texts), title=APP, lifetime=10).show()
        except (fl.FlatLockError, pl.PinLokError) as exc:
            Logger.log("w", "%s: %s" % (title, exc))
            Message("%s\n\nThe G-code is exactly as Cura made it." % exc, title=title, lifetime=0).show()
        except Exception as exc:
            Logger.logException("e", "%s failed; G-code left as Cura made it" % title)
            Message("%s hit a problem and left the G-code exactly as Cura made it.\n%r" % (title, exc),
                    title=title, lifetime=0).show()
