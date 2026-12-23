# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""EpoxyLoK tubes for PrusaSlicer and OrcaSlicer: a small window round the EpoxyLoK engine.

Pick a model STL. The window plans the tubes and writes, next to the model:
  <name>-tubes.stl       the tubes, in the model's own coordinates (add as a negative volume)
  <name>-tubes.json      the plan, needed to check the sliced file later
  <name>-tubes-prusaslicer.3mf, <name>-tubes-orcaslicer.3mf
                         model + tubes as one object, the tubes already a negative volume,
                         in each slicer's own project format (see HOW_EPOXYLOK_WORKS.md)
Then slice, and press "Check sliced G-code..." to see that every tube has its wall.

The same file is used by LoK Walls and by FlatLock + PinLoK; only APP differs. In Cura use the
EpoxyLoK control panel instead (tool-bar icon, or Extensions > FlatLock + Shift-LoK).
Needs numpy (the engine does). Without it the window says how to get it.
"""
from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

APP = "LoK Walls"

# what the window shows: (key, label, unit). Everything else keeps the engine's default.
NUMBER_FIELDS = (
    ("count", "Most tubes", ""),
    ("tube_diameter", "Tube diameter", "mm"),
    ("min_gap", "Closest spacing", "mm"),
    ("min_length", "Shortest tube", "mm"),
    ("layer_height", "Layer height", "mm"),
    ("first_layer_height", "First layer (0 = same)", "mm"),
    ("line_width", "Wall line width", "mm"),
    ("walls", "Walls (perimeters)", ""),
)
CHOICE_FIELDS = (
    ("fill", "Filled with", (("epoxy", "Epoxy"), ("m3", "M3 threaded rod"))),
    ("join", "Tubes", (("separate", "Separate"), ("pairs", "Stapled pairs"))),
    ("placement", "Placement", (("outside", "Near the outside"), ("spread", "Spread evenly"))),
    ("bottom", "Bottom", (("closed", "Closed"), ("open", "Open"))),
    ("rod_ends", "M3 rod ends", (("plug", "Epoxy taper plugs"), ("screw", "Screwed in"))),
)
NUMPY_HELP = (
    "EpoxyLoK needs numpy, and this Python does not have it.\n\n"
    "Linux Mint / Ubuntu / Debian:  sudo apt install python3-numpy\n"
    "Fedora:  sudo dnf install python3-numpy\n"
    "Windows or Mac:  py -3 -m pip install --user numpy   (Mac: python3 -m pip install --user numpy)\n\n"
    "FlatLock, Shift-LoK and PinLoK themselves do not need it.")


def engine_or_none():
    """The EpoxyLoK engine, or None when numpy is missing."""
    try:
        from epoxylok import engine
        return engine
    except ImportError:
        return None


def outputs(model):
    """tubes STL, plan, PrusaSlicer project, OrcaSlicer project"""
    base = os.path.splitext(model)[0]
    return (base + "-tubes.stl", base + "-tubes.json", base + "-tubes-prusaslicer.3mf",
            base + "-tubes-orcaslicer.3mf")


# --------------------------------------------------------------------------
# PrusaSlicer project (3MF) with the tubes as a negative volume
# --------------------------------------------------------------------------

def _weld(np, verts, faces):
    tri = np.asarray(verts, np.float64)[np.asarray(faces, np.int64)].reshape(-1, 3)
    key = np.round(tri, 5)
    uniq, inverse = np.unique(key, axis=0, return_inverse=True)
    return uniq, inverse.reshape(-1, 3)


_CORE = ('xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"')
_TYPES = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
          'content-types">\n <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
          'relationships+xml"/>\n <Default Extension="model" ContentType="application/vnd.ms-package.'
          '3dmanufacturing-3dmodel+xml"/>\n</Types>\n')


def _rels(target):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships">\n <Relationship Target="%s" Id="rel-1" Type="http://schemas.'
            'microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n' % target)


def _esc(text):
    return text.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def _mesh_xml(oid, verts, faces, shift):
    out = ['  <object id="%d" type="model">\n   <mesh>\n    <vertices>\n' % oid]
    out += ['     <vertex x="%.5f" y="%.5f" z="%.5f"/>\n' % (v[0] - shift[0], v[1] - shift[1], v[2] - shift[2])
            for v in verts]
    out.append('    </vertices>\n    <triangles>\n')
    out += ['     <triangle v1="%d" v2="%d" v3="%d"/>\n' % (f[0], f[1], f[2]) for f in faces]
    out.append('    </triangles>\n   </mesh>\n  </object>\n')
    return "".join(out)


def _zip(path, parts):
    tmp = path + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts:
            z.writestr(name, data)
    os.replace(tmp, path)


def write_3mf(path, model, tubes, name="part", centre=(100.0, 100.0)):
    """PrusaSlicer project: one object, two volumes, the tubes a negative volume
    (Metadata/Slic3r_PE_model.config). Its middle goes to `centre` on the bed, its bottom on the bed;
    the two volumes keep their places relative to each other."""
    import numpy as np
    mv, mf = _weld(np, *model)
    tv, tf = _weld(np, *tubes)
    verts, faces = np.concatenate([mv, tv]), np.concatenate([mf, tf + len(mv)])
    lo, hi = mv.min(0), mv.max(0)
    move = (centre[0] - 0.5 * (lo[0] + hi[0]), centre[1] - 0.5 * (lo[1] + hi[1]), -lo[2])
    top = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" %s '
           'xmlns:slic3rpe="http://schemas.slic3r.org/3mf/2017/06">\n'
           ' <metadata name="slic3rpe:Version3mf">1</metadata>\n <metadata name="Application">EpoxyLoK (%s)</metadata>\n'
           ' <resources>\n' % (_CORE, _esc(APP)) + _mesh_xml(1, verts, faces, (0, 0, 0)) +
           ' </resources>\n <build>\n  <item objectid="1" transform="1 0 0 0 1 0 0 0 1 %.5f %.5f %.5f" '
           'printable="1"/>\n </build>\n</model>\n' % move)
    config = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n <object id="1" instances_count="1">\n'
              '  <metadata type="object" key="name" value="%s"/>\n'
              '  <volume firstid="0" lastid="%d">\n   <metadata type="volume" key="name" value="%s"/>\n'
              '   <metadata type="volume" key="volume_type" value="ModelPart"/>\n  </volume>\n'
              '  <volume firstid="%d" lastid="%d">\n   <metadata type="volume" key="name" value="EpoxyLoK tubes"/>\n'
              '   <metadata type="volume" key="volume_type" value="NegativeVolume"/>\n  </volume>\n'
              ' </object>\n</config>\n' % (_esc(name), len(mf) - 1, _esc(name), len(mf), len(mf) + len(tf) - 1))
    _zip(path, [("[Content_Types].xml", _TYPES), ("_rels/.rels", _rels("/3D/3dmodel.model")),
                ("3D/3dmodel.model", top), ("Metadata/Slic3r_PE_model.config", config)])
    return move


def write_orca_3mf(path, model, tubes, name="part", centre=(100.0, 100.0)):
    """OrcaSlicer project (its BambuStudio-style 3MF): one object made of two parts, the tubes a
    "negative_part" (Metadata/model_settings.config). Placed like write_3mf. Geometry and part types
    only: OrcaSlicer keeps your own printer, filament and process settings."""
    import numpy as np
    mv, mf = _weld(np, *model)
    tv, tf = _weld(np, *tubes)
    lo, hi = mv.min(0), mv.max(0)
    mid = 0.5 * (lo + hi)                         # parts are stored round the object's middle
    head = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" %s '
            'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
            'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p">\n'
            % _CORE)
    objects = (head + ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n <resources>\n' +
               _mesh_xml(1, mv, mf, mid) + _mesh_xml(2, tv, tf, mid) + ' </resources>\n <build/>\n</model>\n')
    top = (head + ' <metadata name="Application">EpoxyLoK (%s)</metadata>\n'
           ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n <resources>\n  <object id="3" type="model">\n'
           '   <components>\n'
           '    <component p:path="/3D/Objects/object_1.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
           '    <component p:path="/3D/Objects/object_1.model" objectid="2" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
           '   </components>\n  </object>\n </resources>\n <build>\n'
           '  <item objectid="3" transform="1 0 0 0 1 0 0 0 1 %.5f %.5f %.5f" printable="1"/>\n </build>\n</model>\n'
           % (_esc(APP), centre[0], centre[1], mid[2] - lo[2]))
    unit = "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"
    config = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <object id="3">\n'
              '    <metadata key="name" value="%s"/>\n    <metadata key="extruder" value="1"/>\n'
              '    <part id="1" subtype="normal_part">\n      <metadata key="name" value="%s"/>\n'
              '      <metadata key="matrix" value="%s"/>\n    </part>\n'
              '    <part id="2" subtype="negative_part">\n      <metadata key="name" value="EpoxyLoK tubes"/>\n'
              '      <metadata key="matrix" value="%s"/>\n    </part>\n  </object>\n</config>\n'
              % (_esc(name), _esc(name), unit, unit))
    _zip(path, [("[Content_Types].xml", _TYPES), ("_rels/.rels", _rels("/3D/3dmodel.model")),
                ("3D/_rels/3dmodel.model.rels", _rels("/3D/Objects/object_1.model")),
                ("3D/3dmodel.model", top), ("3D/Objects/object_1.model", objects),
                ("Metadata/model_settings.config", config)])


# --------------------------------------------------------------------------
# The work, without any window (the window runs these in a thread)
# --------------------------------------------------------------------------

def make_tubes(model, values, progress=None, engine=None):
    """Plan tubes for `model` (an STL path) with `values` (engine settings). Writes the three files
    next to it. Returns (stats, [paths written])."""
    engine = engine or engine_or_none()
    verts, faces = engine.read_stl(model)
    st = engine.plan([(verts, faces)], engine.Settings(**values), progress=progress)
    stl, report, prusa, orca = outputs(model)
    with open(report, "w", encoding="utf-8") as fh:
        json.dump(st.as_dict(), fh, indent=1)
    written = [report]
    if st.tubes:
        tv, tf = engine.tubes_mesh(st)
        engine.write_stl(stl, tv, tf)
        name = os.path.splitext(os.path.basename(model))[0]
        write_3mf(prusa, (verts, faces), (tv, tf), name=name)
        write_orca_3mf(orca, (verts, faces), (tv, tf), name=name)
        written = [stl, report, prusa, orca]
    return st, written


def check_file(gcode, report, progress=None, engine=None):
    engine = engine or engine_or_none()
    tubes, s, z_bed, bbox, links = engine.load_report(report)
    with open(gcode, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().split("\n")
    offset = engine.find_offset(lines, bbox)
    return engine.check_gcode(lines, tubes, s, offset=offset, z_bed=z_bed, progress=progress, links=links)


# --------------------------------------------------------------------------
# The window
# --------------------------------------------------------------------------

def run_window(model=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    engine = engine_or_none()
    version = ("EpoxyLoK v%s (Built %s)" % (engine.__version__, engine.__build_date__)) if engine else "EpoxyLoK"
    root.title("%s: EpoxyLoK tubes - WORK IN PROGRESS" % APP)
    root.minsize(560, 520)
    if engine is None:
        root.withdraw()
        messagebox.showerror("EpoxyLoK needs numpy", NUMPY_HELP)
        root.destroy()
        return 1

    defaults = dict((k, spec[0]) for k, spec in engine.NUMBERS.items())
    state = {"model": model, "job": None, "cancel": False}
    work = queue.Queue()

    frame = ttk.Frame(root, padding=10)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Tubes to fill with epoxy (or M3 rod) after printing. Simulated only: nothing has "
              "been printed or pulled. If you are in the US, read PATENTS.md first.", wraplength=520,
              foreground="#a33").pack(anchor="w")

    pick = ttk.Frame(frame)
    pick.pack(fill="x", pady=(8, 4))
    model_var = tk.StringVar(value=model or "No model chosen")
    ttk.Button(pick, text="Model STL\u2026", command=lambda: choose()).pack(side="left")
    ttk.Label(pick, textvariable=model_var, wraplength=400).pack(side="left", padx=8)

    grid = ttk.Frame(frame)
    grid.pack(fill="x", pady=4)
    entries, choices = {}, {}
    for i, (key, label, unit) in enumerate(NUMBER_FIELDS):
        r, c = divmod(i, 2)
        ttk.Label(grid, text=label).grid(row=r, column=3 * c, sticky="w", padx=(0 if c == 0 else 16, 4), pady=2)
        var = tk.StringVar(value="%g" % defaults[key])
        ttk.Entry(grid, textvariable=var, width=8).grid(row=r, column=3 * c + 1, sticky="w")
        ttk.Label(grid, text=unit).grid(row=r, column=3 * c + 2, sticky="w")
        entries[key] = var
    row = len(NUMBER_FIELDS) // 2 + 1
    for key, label, opts in CHOICE_FIELDS:
        ttk.Label(grid, text=label).grid(row=row, column=0, sticky="w", pady=2)
        var = tk.StringVar(value=opts[0][0])
        box = ttk.Frame(grid)
        box.grid(row=row, column=1, columnspan=5, sticky="w")
        for value, text in opts:
            ttk.Radiobutton(box, text=text, value=value, variable=var).pack(side="left", padx=(0, 10))
        choices[key] = var
        row += 1

    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=(8, 4))
    make_btn = ttk.Button(buttons, text="Make tubes", command=lambda: start_make())
    make_btn.pack(side="left")
    check_btn = ttk.Button(buttons, text="Check sliced G-code\u2026", command=lambda: start_check())
    check_btn.pack(side="left", padx=8)
    cancel_btn = ttk.Button(buttons, text="Cancel", command=lambda: state.update(cancel=True), state="disabled")
    cancel_btn.pack(side="left")
    ttk.Button(buttons, text="Close", command=root.destroy).pack(side="right")
    bar = ttk.Progressbar(frame, maximum=100)
    bar.pack(fill="x", pady=4)
    status = tk.StringVar(value="Pick a model, then Make tubes.")
    ttk.Label(frame, textvariable=status).pack(anchor="w")
    text = tk.Text(frame, height=14, wrap="word")
    text.pack(fill="both", expand=True, pady=(4, 0))
    ttk.Label(frame, text="%s \u2022 %s \u2022 WORK IN PROGRESS" % (APP, version),
              foreground="#666").pack(anchor="e", pady=(4, 0))

    def show(msg):
        text.delete("1.0", "end")
        text.insert("end", msg)

    def choose():
        path = filedialog.askopenfilename(title="Model STL", filetypes=[("STL", "*.stl *.STL"), ("All", "*")])
        if path:
            state["model"] = path
            model_var.set(path)

    def values():
        out, notes = {}, []
        for key, var in entries.items():
            try:
                out[key] = float(var.get())
            except ValueError:
                notes.append("%s: '%s' is not a number, using %g." % (key, var.get(), defaults[key]))
                out[key] = defaults[key]
                var.set("%g" % defaults[key])
        for key, var in choices.items():
            out[key] = var.get()
        return out, notes

    def beat(frac, what=None):
        # called from the worker: a Cancel press stops it here
        if state["cancel"]:
            raise engine.Cancelled()
        work.put(("beat", frac, what))

    def busy(on):
        for b in (make_btn, check_btn):
            b.configure(state="disabled" if on else "normal")
        cancel_btn.configure(state="normal" if on else "disabled")

    def run(job, label):
        state["cancel"] = False
        state["t0"] = time.time()
        busy(True)
        status.set(label)

        def worker():
            try:
                work.put(("done", job()))
            except engine.Cancelled:
                work.put(("fail", "Stopped. Nothing was written."))
            except (engine.EpoxyLokError, OSError) as exc:
                work.put(("fail", str(exc)))
            except Exception as exc:          # keep the window alive, say what broke
                work.put(("fail", "EpoxyLoK stopped with an error: %r" % exc))

        threading.Thread(target=worker, daemon=True).start()
        root.after(100, poll)

    def poll():
        last = None
        try:
            while True:
                last = work.get_nowait()
                if last[0] != "beat":
                    break
                bar["value"] = 100 * float(last[1]) if last[2] else bar["value"]
                status.set("Working: %s (%.0f s)" % (last[2] or "reading", time.time() - state["t0"]))
        except queue.Empty:
            pass
        if last is None or last[0] == "beat":
            if last is None:   # still alive: say so, so it never looks hung
                status.set(status.get().split(" (")[0] + " (%.0f s)" % (time.time() - state["t0"]))
            root.after(200, poll)
            return
        busy(False)
        bar["value"] = 0
        if last[0] == "fail":
            status.set("Not done.")
            show(last[1])
        else:
            last[1]()

    def start_make():
        model = state["model"]
        if not model or not os.path.isfile(model):
            status.set("Pick a model STL first.")
            return
        vals, notes = values()

        def job():
            st, written = make_tubes(model, vals, beat, engine)

            def done():
                msg = "\n".join(notes + [st.human()])
                if written[1:]:
                    msg += ("\n\nWritten next to the model:\n  " + "\n  ".join(os.path.basename(p) for p in written)
                            + "\n\nPrusaSlicer: open the -prusaslicer.3mf. OrcaSlicer: open the -orcaslicer.3mf. "
                            "The tubes are already a negative volume of the model; your printer and filament "
                            "stay as they are. Do not move the tubes on their own."
                            "\nUse the layer height, line width and walls you set here. Then slice and "
                            "press Check sliced G-code.")
                    status.set("Tubes made.")
                else:
                    status.set("No tubes fitted.")
                show(msg)
            return done
        run(job, "Planning tubes\u2026")

    def start_check():
        model = state["model"]
        report = outputs(model)[1] if model else None
        if not report or not os.path.isfile(report):
            report = filedialog.askopenfilename(title="The -tubes.json plan", filetypes=[("Plan", "*.json")])
            if not report:
                return
        gcode = filedialog.askopenfilename(title="Sliced G-code", filetypes=[("G-code", "*.gcode *.gco *.g"),
                                                                            ("All", "*")])
        if not gcode:
            return

        def job():
            res = check_file(gcode, report, beat, engine)

            def done():
                status.set("All tubes ok." if res.ok else "Some tubes are NOT ok.")
                show(res.human())
            return done
        run(job, "Checking %s\u2026" % os.path.basename(gcode))

    root.mainloop()
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and (argv[0].startswith("-") and argv[0] not in ("--window",) or len(argv) > 1):
        engine = engine_or_none()      # plain command line: the engine's own
        if engine is None:
            sys.stderr.write(NUMPY_HELP + "\n")
            return 1
        return engine.main(argv)
    model = argv[0] if argv and argv[0] != "--window" else None
    try:
        return run_window(model)
    except ImportError:
        sys.stderr.write("No window toolkit (tkinter). Use the command line instead:\n"
                         "  python3 epoxy.py part.stl -o tubes.stl --json report.json\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
