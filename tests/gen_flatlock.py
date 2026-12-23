# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Makes small synthetic G-code files (a square tower) in the style of each slicer,
so the tests do not need a slicer installed."""
import math

FLAVOURS = {
    # name: (layer marker, inner type, outer type, infill type, travel command)
    "prusa": (";LAYER_CHANGE", ";TYPE:Perimeter", ";TYPE:External perimeter", ";TYPE:Solid infill", "G1"),
    "orca": (";LAYER_CHANGE", ";TYPE:Inner wall", ";TYPE:Outer wall", ";TYPE:Sparse infill", "G1"),
    "bambu": ("; CHANGE_LAYER", "; FEATURE: Inner wall", "; FEATURE: Outer wall", "; FEATURE: Sparse infill", "G1"),
    "cura": (";LAYER:%d", ";TYPE:WALL-INNER", ";TYPE:WALL-OUTER", ";TYPE:FILL", "G0"),
}


def tower(flavour="prusa", walls=4, layers=12, size=30.0, spacing=0.4, height=0.2,
          relative=True, taper=0.0, newline="\n", filament=1.75, centre=100.0,
          f_inline=None, top_step=None, fewer_walls_from=None):
    """Returns the G-code text.

    walls     total walls (1 outer + walls-1 inner), printed inner first
    taper     mm the outline shrinks per layer on every side (a sloped wall)
    top_step  if set, layers above this number are a smaller square (so the wall
              below has nothing above it)
    fewer_walls_from  if set, layers from this number up have one wall fewer
              (the innermost wall disappears)
    """
    marker, t_inner, t_outer, t_fill, travel = FLAVOURS[flavour]
    if f_inline is None:
        f_inline = flavour == "cura"
    area = math.pi * filament * filament / 4.0
    e_per_mm = spacing * height / area
    out = []
    add = out.append
    add("; synthetic %s tower" % flavour)
    add("G90")
    add("M83 ; relative E" if relative else "M82 ; absolute E")
    add("G92 E0")
    add("G28")
    e = 0.0

    def ext(x, y, state, f=None):
        nonlocal e
        d = math.hypot(x - state[0], y - state[1])
        amount = d * e_per_mm
        state[0], state[1] = x, y
        if relative:
            word = "E%.5f" % amount
        else:
            e += amount
            word = "E%.5f" % e
        if f is not None and f_inline:
            add("G1 F%d X%.3f Y%.3f %s" % (f, x, y, word))
        else:
            add("G1 X%.3f Y%.3f %s" % (x, y, word))

    def retract(amount):
        nonlocal e
        if relative:
            add("G1 E%.5f F2400" % amount)
        else:
            e += amount
            add("G1 E%.5f F2400" % e)

    for layer in range(layers):
        z = height * (layer + 1)
        add(marker % layer if "%d" in marker else marker)
        if flavour in ("prusa", "orca"):
            add(";Z:%.3f" % z)
            add(";HEIGHT:%.3f" % height)
        if not relative and flavour != "cura":
            add("G92 E0")
            e = 0.0
        add("G1 Z%.3f F600" % z)
        half = size / 2.0 - taper * layer
        if top_step is not None and layer >= top_step:
            half = size / 4.0
        pos = [0.0, 0.0]
        count = walls - 1 if (fewer_walls_from is not None and layer >= fewer_walls_from) else walls
        for depth in range(count - 1, -1, -1):
            h = half - depth * spacing
            add(t_outer if depth == 0 else t_inner)
            x0, y0 = centre + h, centre + h
            add("%s X%.3f Y%.3f F7800" % (travel, x0, y0))
            pos[0], pos[1] = x0, y0
            speed = 1800 if depth == 0 else 3600
            if not f_inline:
                add("G1 F%d" % speed)
            first = True
            for cx, cy in ((centre + h, centre - h), (centre - h, centre - h),
                           (centre - h, centre + h), (centre + h, centre + h)):
                ext(cx, cy, pos, speed if first else None)
                first = False
        # a little infill inside, then a retraction and travel
        add(t_fill)
        inner = half - walls * spacing - 0.5
        add("%s X%.3f Y%.3f F7800" % (travel, centre - inner, centre - inner))
        pos[0], pos[1] = centre - inner, centre - inner
        if not f_inline:
            add("G1 F4800")
        ext(centre + inner, centre + inner, pos, 4800)
        ext(centre + inner, centre - inner, pos)
        retract(-0.8)
        add("%s X%.3f Y%.3f F7800" % (travel, centre, centre))
        retract(0.8)
    add(";TYPE:Custom" if flavour != "cura" else ";End of Gcode")
    add("G91")
    add("G1 Z5 E-2 F1500")
    add("G90")
    add("M84")
    return newline.join(out) + newline


def moves(text):
    """Very small reader for the tests: yields dicts for every G0/G1 line."""
    import re
    word = re.compile(r"([A-Z])([-+]?(?:\d+\.?\d*|\.\d+))")
    kind = None
    layer = 0
    e_abs = None
    rel = False
    e_rel = False
    f = None
    x = y = 0.0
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
        if not (code.startswith("G1 ") or code.startswith("G0 ")):
            continue
        w = dict((k, float(v)) for k, v in word.findall(code[2:]))
        x0, y0 = x, y
        if not rel:
            x, y = w.get("X", x), w.get("Y", y)
        de = 0.0
        if "E" in w:
            if e_rel:
                de = w["E"]
            else:
                de = w["E"] - (e_abs or 0.0)
                e_abs = w["E"]
        if "F" in w:
            f = w["F"]
        yield {"n": n, "layer": layer, "kind": kind, "x0": x0, "y0": y0, "x": x, "y": y,
               "de": de, "f": f, "len": math.hypot(x - x0, y - y0), "has_f": "F" in w}
