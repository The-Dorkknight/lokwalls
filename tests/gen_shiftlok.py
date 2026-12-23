# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Makes small synthetic G-code files (square towers, round towers) in the style of
each slicer, so the tests do not need a slicer installed."""
import math
import re

FLAVOURS = {
    # name: (layer marker, inner type, outer type, infill type, travel command)
    "prusa": (";LAYER_CHANGE", ";TYPE:Perimeter", ";TYPE:External perimeter", ";TYPE:Solid infill", "G1"),
    "orca": (";LAYER_CHANGE", ";TYPE:Inner wall", ";TYPE:Outer wall", ";TYPE:Sparse infill", "G1"),
    "bambu": ("; CHANGE_LAYER", "; FEATURE: Inner wall", "; FEATURE: Outer wall", "; FEATURE: Sparse infill", "G1"),
    "cura": (";LAYER:%d", ";TYPE:WALL-INNER", ";TYPE:WALL-OUTER", ";TYPE:FILL", "G0"),
}


def tower(flavour="prusa", walls=4, layers=12, size=30.0, spacing=0.4, height=0.2,
          relative=True, taper=0.0, newline="\n", filament=1.75, centre=100.0,
          f_inline=None, top_step=None, fewer_walls_from=None, heights=None,
          retract="e", end_primed=True, zhop=0.0, copies=1, objects=None):
    """Returns the G-code text.

    walls     total walls (1 outer + walls-1 inner), printed inner first
    taper     mm the outline shrinks per layer on every side (a sloped wall)
    top_step  if set, layers above this number are a smaller square (so the wall
              below has nothing above it)
    fewer_walls_from  if set, layers from this number up have one wall fewer
              (the innermost wall disappears)
    heights   list of layer heights (mm), one per layer, instead of `height`
    retract   "e" = retract with E moves, "fw" = G10/G11, None = never retract
    end_primed  False: the layer ends with the filament still pulled back
    zhop      mm the nozzle lifts for the travel at the end of each layer
    copies    number of towers side by side (50 mm apart)
    objects   "klipper" or "m486": wrap every tower in cancel-object markers
    """
    marker, t_inner, t_outer, t_fill, travel = FLAVOURS[flavour]
    if f_inline is None:
        f_inline = flavour == "cura"
    area = math.pi * filament * filament / 4.0
    out = []
    add = out.append
    add("; synthetic %s tower" % flavour)
    add("G90")
    add("M83 ; relative E" if relative else "M82 ; absolute E")
    add("G92 E0")
    add("G28")
    e = 0.0
    state = {"pulled": False}

    def ext(x, y, pos, e_per_mm, f=None):
        nonlocal e
        d = math.hypot(x - pos[0], y - pos[1])
        amount = d * e_per_mm
        pos[0], pos[1] = x, y
        if relative:
            word = "E%.5f" % amount
        else:
            e += amount
            word = "E%.5f" % e
        if f is not None and f_inline:
            add("G1 F%d X%.3f Y%.3f %s" % (f, x, y, word))
        else:
            add("G1 X%.3f Y%.3f %s" % (x, y, word))

    def pull(back):
        nonlocal e
        if retract is None:
            return
        state["pulled"] = back
        if retract == "fw":
            add("G10" if back else "G11")
            return
        amount = -0.8 if back else 0.8
        if relative:
            add("G1 E%.5f F2400" % amount)
        else:
            e += amount
            add("G1 E%.5f F2400" % e)

    z = 0.0
    for layer in range(layers):
        h_layer = heights[layer] if heights else height
        z += h_layer
        e_per_mm = spacing * h_layer / area
        add(marker % layer if "%d" in marker else marker)
        if flavour in ("prusa", "orca"):
            add(";Z:%.3f" % z)
            add(";HEIGHT:%.3f" % h_layer)
        if not relative and flavour != "cura":
            add("G92 E0")
            e = 0.0
        add("G1 Z%.3f F600" % z)
        pos = [0.0, 0.0]
        for copy in range(copies):
            cx = centre + 50.0 * copy
            if objects == "klipper":
                add("EXCLUDE_OBJECT_START NAME=tower_%d" % copy)
            elif objects == "m486":
                add("M486 S%d" % copy)
            half = size / 2.0 - taper * layer
            if top_step is not None and layer >= top_step:
                half = size / 4.0
            count = walls - 1 if (fewer_walls_from is not None and layer >= fewer_walls_from) else walls
            for depth in range(count - 1, -1, -1):
                h = half - depth * spacing
                add(t_outer if depth == 0 else t_inner)
                x0, y0 = cx + h, centre + h
                add("%s X%.3f Y%.3f F7800" % (travel, x0, y0))
                if state["pulled"]:
                    pull(False)
                pos[0], pos[1] = x0, y0
                speed = 1800 if depth == 0 else 3600
                if not f_inline:
                    add("G1 F%d" % speed)
                first = True
                for px, py in ((cx + h, centre - h), (cx - h, centre - h),
                               (cx - h, centre + h), (cx + h, centre + h)):
                    ext(px, py, pos, e_per_mm, speed if first else None)
                    first = False
            # a little infill inside, then a retraction and travel
            add(t_fill)
            inner = half - walls * spacing - 0.5
            add("%s X%.3f Y%.3f F7800" % (travel, cx - inner, centre - inner))
            pos[0], pos[1] = cx - inner, centre - inner
            if not f_inline:
                add("G1 F4800")
            ext(cx + inner, centre + inner, pos, e_per_mm, 4800)
            ext(cx + inner, centre - inner, pos, e_per_mm)
            pull(True)
            if zhop:
                add("G1 Z%.3f F600" % (z + zhop))
            add("%s X%.3f Y%.3f F7800" % (travel, cx, centre))
            if end_primed:
                if zhop:
                    add("G1 Z%.3f F600" % z)
                pull(False)
            if objects == "klipper":
                add("EXCLUDE_OBJECT_END NAME=tower_%d" % copy)
            elif objects == "m486":
                add("M486 S-1")
    add(";TYPE:Custom" if flavour != "cura" else ";End of Gcode")
    add("G91")
    add("G1 Z5 E-2 F1500")
    add("G90")
    add("M84")
    return newline.join(out) + newline


def ring(flavour="prusa", walls=4, layers=10, radius=15.0, spacing=0.4, height=0.2,
         relative=True, centre=100.0, half_from=None, filament=1.75):
    """A round tower whose walls are G3 arcs of 120 degrees. From layer `half_from`
    up only half of the ring is printed (two 90 degree arcs per wall), so the arcs
    of the layer below have a wall above them for only part of their length."""
    marker, t_inner, t_outer, t_fill, travel = FLAVOURS[flavour]
    area = math.pi * filament * filament / 4.0
    e_per_mm = spacing * height / area
    out = ["; synthetic %s ring" % flavour, "G90", "M83" if relative else "M82", "G92 E0", "G28"]
    add = out.append
    e = 0.0

    def arc(r, a0, a1):
        nonlocal e
        x0, y0 = centre + r * math.cos(a0), centre + r * math.sin(a0)
        x1, y1 = centre + r * math.cos(a1), centre + r * math.sin(a1)
        amount = r * (a1 - a0) * e_per_mm
        if relative:
            word = "E%.5f" % amount
        else:
            e += amount
            word = "E%.5f" % e
        add("G3 X%.3f Y%.3f I%.3f J%.3f %s" % (x1, y1, centre - x0, centre - y0, word))

    for layer in range(layers):
        z = height * (layer + 1)
        add(marker % layer if "%d" in marker else marker)
        if not relative and flavour != "cura":
            add("G92 E0")
            e = 0.0
        add("G1 Z%.3f F600" % z)
        half = half_from is not None and layer >= half_from
        for depth in range(walls - 1, -1, -1):
            r = radius - depth * spacing
            add(t_outer if depth == 0 else t_inner)
            add("%s X%.3f Y%.3f F7800" % (travel, centre + r, centre))
            add("G1 F%d" % (1800 if depth == 0 else 3600))
            if half:
                arc(r, 0.0, math.pi / 2)
                arc(r, math.pi / 2, math.pi)
            else:
                for k in range(3):
                    arc(r, k * 2 * math.pi / 3, (k + 1) * 2 * math.pi / 3)
        add(t_fill)
        add("%s X%.3f Y%.3f F7800" % (travel, centre - 5, centre + 1))
        add("G1 F4800")
        if relative:
            add("G1 X%.3f Y%.3f E%.5f" % (centre + 5, centre + 1, 10 * e_per_mm))
        else:
            e += 10 * e_per_mm
            add("G1 X%.3f Y%.3f E%.5f" % (centre + 5, centre + 1, e))
    add(";TYPE:Custom" if flavour != "cura" else ";End of Gcode")
    add("M84")
    return "\n".join(out) + "\n"


_WORD = re.compile(r"([A-Z])([-+]?(?:\d+\.?\d*|\.\d+))")


def moves(text):
    """Very small reader for the tests: yields a dict for every G0/G1/G2/G3 line.
    Arcs are reported by their end points only."""
    kind = None
    layer = 0
    e_abs = None
    rel = False
    e_rel = False
    f = None
    x = y = z = 0.0
    for n, raw in enumerate(text.splitlines()):
        line = raw.strip()
        if line.startswith(";"):
            low = line.lower()
            if "type:" in low or "feature:" in low:
                name = low.split(":", 1)[1].strip()
                kind = ("inner" if name in ("perimeter", "inner wall", "wall-inner")
                        else "outer" if name in ("external perimeter", "outer wall", "wall-outer") else "other")
            if line.startswith(";LAYER") or line.startswith("; CHANGE_LAYER"):
                layer += 1
            continue
        code = line.split(";", 1)[0].strip()
        if code in ("M83",):
            e_rel = True
        elif code in ("M82",):
            e_rel = False
        elif code == "G91":
            rel = e_rel = True
        elif code == "G90":
            rel = e_rel = False
        elif code.startswith("G92"):
            e_abs = 0.0
        if not re.match(r"G[0-3] ", code):
            continue
        w = dict((k, float(v)) for k, v in _WORD.findall(code[2:]))
        x0, y0 = x, y
        if not rel:
            x, y = w.get("X", x), w.get("Y", y)
            z = w.get("Z", z)
        else:
            z += w.get("Z", 0.0)
        de = 0.0
        if "E" in w:
            if e_rel:
                de = w["E"]
            else:
                de = w["E"] - (e_abs or 0.0)
                e_abs = w["E"]
        if "F" in w:
            f = w["F"]
        yield {"n": n, "layer": layer, "kind": kind, "x0": x0, "y0": y0, "x": x, "y": y, "z": z,
               "de": de, "f": f, "len": math.hypot(x - x0, y - y0), "has_f": "F" in w,
               "arc": code[:2] in ("G2", "G3"), "text": raw}
