# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
from . import LoKWallsPlugin


def getMetaData():
    # the tool-bar icon opens EpoxyLoK's control panel (it shows once a model is loaded)
    return {"tool": {"name": "EpoxyLoK (LoK Walls)",
                     "description": "EpoxyLoK: recessed tubes to fill with epoxy after printing.",
                     "icon": "epoxylok.svg", "tool_panel": "ToolButtonPanel.qml", "weight": 22}}


def register(app):
    extension = LoKWallsPlugin.LoKWallsPlugin()
    return {"extension": extension, "tool": LoKWallsPlugin.EpoxyLoKTool(extension.epoxy)}
