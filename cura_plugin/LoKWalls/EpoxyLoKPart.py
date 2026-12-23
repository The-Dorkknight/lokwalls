# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""EpoxyLoK inside LoK Walls: the control panel, its tool-bar icon and its menu entries.

The work is done by the EpoxyLoK engine in epoxylok/ (a copy of the stand-alone EpoxyLoK 0.3.1-wip,
kept in step by tools/sync_engine.py). This file is the stand-alone plug-in's wrapper, made into a
part of the LoK Walls extension instead of an extension of its own. Its settings are kept under the
same "epoxylok/" preference keys, so they are shared with the stand-alone EpoxyLoK if both are installed.
"""
import html

from PyQt6.QtCore import QObject

from UM.Event import Event
from UM.Logger import Logger
from UM.Message import Message
from UM.Scene.Selection import Selection
from UM.Tool import Tool

from .ControlPanel import ControlPanel
from .epoxylok import cura_adapter, engine

PREF = "epoxylok/"
TITLE = "EpoxyLoK"


class EpoxyLoKPart(QObject):
    def __init__(self, host_version, parent=None):
        super().__init__(parent)
        self._job = None
        self._progress = None
        self._done = False
        self.panel = ControlPanel(
            "LoK Walls: EpoxyLoK", PREF, cura_adapter.SECTIONS,
            {"add": self.add, "check": self.check, "remove": self.remove},
            footer=[{"id": "remove", "text": "Remove tubes"}], headline=self.headline,
            version="LoK Walls %s \u2022 EpoxyLoK v%s (Built %s) \u2022 WORK IN PROGRESS"
                    % (host_version, engine.__version__, engine.__build_date__))
        Selection.selectionChanged.connect(self.panel.refresh)
        Logger.log("i", "LoK Walls: EpoxyLoK %s ready", engine.__version__)

    def menu(self, extension):
        """Put EpoxyLoK's entries into the host extension's menu."""
        extension.addMenuItem("EpoxyLoK: control panel...", self.showPanel)
        extension.addMenuItem("EpoxyLoK: add tubes to selected model", self.add)
        extension.addMenuItem("EpoxyLoK: check slice", self.check)
        extension.addMenuItem("EpoxyLoK: remove tubes", self.remove)

    def showPanel(self):
        self.panel.show()

    def targets(self):
        """The selected models; with nothing selected, the only model there is."""
        chosen = cura_adapter.model_leaves(list(Selection.getAllSelectedObjects()))
        if not chosen and not Selection.getAllSelectedObjects():
            root = cura_adapter._root()
            every = [n for n in root.getChildren() if cura_adapter.model_leaves([n])]
            chosen = cura_adapter.model_leaves(every) if len(every) == 1 else []
        return chosen

    def headline(self):
        leaves = self.targets()
        return "Model: %s" % (", ".join(n.getName() or "model" for n in leaves[:3])
                              if leaves else "none, click a model to select it")

    def say(self, text, lifetime=20):
        self.panel.setStatus(text)
        Message(html.escape(text).replace("\n", "<br>"), title=TITLE, lifetime=lifetime).show()

    def values(self):
        prefs = cura_adapter.Application.getInstance().getPreferences()
        return {key: prefs.getValue(PREF + key) for key in cura_adapter.DEFAULTS}

    def add(self):
        self._start(lambda: cura_adapter.add_tubes(self.targets(), self.values(), self._added, self._failed,
                                                   self._beat))

    def check(self):
        self._start(lambda: cura_adapter.check_slice(self._checked, self._failed, self._beat))

    def remove(self):
        if self._job is not None:
            self.say("EpoxyLoK is still working. Please wait or press Cancel.", 8)
            return
        n = cura_adapter.remove_tubes()
        self.say("Tubes removed. The model was never changed." if n else "There are no EpoxyLoK tubes to remove.", 8)

    def _start(self, begin):
        if self._job is not None:
            self.say("EpoxyLoK is still working. Please wait or press Cancel.", 8)
            return
        self._progress = Message("Starting", title=TITLE, progress=0, lifetime=0, dismissable=False,
                                 use_inactivity_timer=False)
        self._progress.addAction("cancel", "Cancel", "", "Stop")
        self._progress.actionTriggered.connect(self._cancel)
        self._progress.show()
        self.panel.setStatus("Working. Progress and Cancel are in Cura's message area.")
        self._done = False
        job = begin()
        if job is None:            # it failed straight away; _failed has said why
            self._finish()
        elif not self._done:
            self._job = job

    def _beat(self, frac, text):
        message = self._progress
        if message is not None:
            message.setProgress(int(100 * frac))
            message.setText(text)

    def _cancel(self, message, action):
        if self._job is not None:
            self._job.cancel()

    def _finish(self):
        self._done = True
        self._job = None
        if self._progress is not None:
            self._progress.hide()
            self._progress = None

    def _added(self, result):
        self._finish()
        self.say(result["text"], 30)

    def _checked(self, result):
        self._finish()
        self.say(result["text"], 30)

    def _failed(self, text):
        self._finish()
        self.say(text)


class EpoxyLoKTool(Tool):
    """The tool-bar icon: opens the EpoxyLoK control panel."""

    def __init__(self, part):
        super().__init__()
        self._extension = part
        self.setExposedProperties()

    def openPanel(self):
        self._extension.panel.showSoon()

    def event(self, event):
        try:               # a tool that raises here jams every tool panel until Cura restarts
            result = super().event(event)
            if event.type == Event.ToolActivateEvent:
                self.openPanel()
            return result
        except Exception:
            Logger.logException("e", "LoK Walls: EpoxyLoK tool event failed")
            return False
