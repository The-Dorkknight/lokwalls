#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Write complete OrcaSlicer printer and process presets for run_slicers.py, from the presets bundled
with OrcaSlicer (the command line does not follow "inherits" for files it is given):
  python3 tests/epoxylok/orca_presets.py <OrcaSlicer resources folder> <out folder>
Used: Creality Ender-3 V2, 0.20mm Standard, then 2 walls of 0.45 mm and no supports."""
import glob
import json
import os
import sys

res, out = sys.argv[1:3]
base = os.path.join(res, "profiles", "Creality")
index = {}
for kind in ("machine", "process"):
    for path in glob.glob(os.path.join(base, kind, "*.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except ValueError:
            continue
        index[(kind, data.get("name"))] = data


def flat(kind, name):
    data = index[(kind, name)]
    merged = flat(kind, data["inherits"]) if data.get("inherits") else {}
    merged.update(data)
    merged.pop("inherits", None)
    return merged


machine = flat("machine", "Creality Ender-3 V2 0.4 nozzle")
process = flat("process", "0.20mm Standard @Creality Ender3V2")
process.update({"wall_loops": "2", "line_width": "0.45", "outer_wall_line_width": "0.45",
                "inner_wall_line_width": "0.45", "initial_layer_line_width": "0.45",
                "initial_layer_print_height": "0.2", "layer_height": "0.2", "enable_support": "0"})
for data in (machine, process):
    data["from"] = "system"      # "User" presets are refused as "not compatible" by the command line
os.makedirs(out, exist_ok=True)
for name, data in (("machine.json", machine), ("process.json", process)):
    with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
print(os.path.join(out, "machine.json"), os.path.join(out, "process.json"))
