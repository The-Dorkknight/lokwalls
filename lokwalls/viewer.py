# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN.
"""LoK Walls G-code viewer.

    python3 view.py [file.gcode] [--original before.gcode]

What it shows is what the G-code asks the printer to do, not a photograph of a print.

  3D view         turn it, zoom it, cut it with a plane at ANY angle (not just flat)
  Cross-section   the beads where the plane slices through the plastic, drawn as
                  little ovals. A vertical cut shows whether walls are fat and thin
                  (FlatLock) or staggered by half a layer (Shift-LoK). With an
                  original loaded, original and processed sit side by side.
  Checks          facts about the file, and original against processed

Standard library only (tkinter). Made for modest computers: big files are thinned
while you turn the model and drawn in full when you let go.
"""
from __future__ import annotations

import math
import os
import queue
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from lokwalls import gview  # noqa: E402

try:
    from lokwalls import __version__ as _VERSION  # type: ignore
except Exception:  # pragma: no cover
    _VERSION = "0.2.0-wip"

FEATURE_COLOURS = {
    "outer wall": "#e0452b", "inner wall": "#35c235", "other wall": "#a6d83a",
    "skin": "#f2cf2a", "infill": "#e8962e", "support": "#2cc3e8",
    "skirt/brim": "#5f9cff", "gap fill": "#c06cf0", "other": "#9a9a9a",
}
MODES = ["Feature", "Height above layer", "Line width", "Flow rate", "Speed", "Layer"]
DIVERGING = [(0.0, (59, 76, 192)), (0.5, (200, 200, 200)), (1.0, (180, 4, 38))]
SEQUENTIAL = [(0.0, (68, 1, 84)), (0.35, (49, 104, 142)), (0.65, (53, 183, 121)), (1.0, (253, 231, 37))]
BUDGET_FULL = 90000
BUDGET_FAST = 9000


PIN_COLOUR = "#e0218a"


def ramp(t, stops):
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    for k in range(len(stops) - 1):
        t0, c0 = stops[k]
        t1, c1 = stops[k + 1]
        if t <= t1:
            f = (t - t0) / (t1 - t0) if t1 > t0 else 0
            return "#%02x%02x%02x" % tuple(int(c0[j] + (c1[j] - c0[j]) * f) for j in range(3))
    return "#%02x%02x%02x" % stops[-1][1]


class Coloring:
    """Colour of each printing move for the chosen mode. Colours are bucketed (at most 24
    per mode) so neighbouring moves can be drawn as one line."""

    def __init__(self, g, mode):
        self.g, self.mode = g, mode
        self.lo, self.hi = 0.0, 1.0
        self.ref = 0.4
        n = len(g.e)
        if mode == "Line width":
            ws = sorted(g.width(i) for i in range(0, n, max(1, n // 4000)) if g.feat[i] == gview.FEAT_ID["outer wall"])
            if not ws:
                ws = sorted(g.width(i) for i in range(0, n, max(1, n // 4000)))
            self.ref = ws[len(ws) // 2] if ws else 0.4
        elif mode == "Flow rate":
            self.hi = max(1.0, gview.peak_flow(g)[1])
        elif mode == "Speed":
            fs = [g.f[i] / 60.0 for i in range(0, n, max(1, n // 4000))]
            self.lo, self.hi = (min(fs), max(fs)) if fs else (0, 1)
            if self.hi <= self.lo:
                self.hi = self.lo + 1
        elif mode == "Layer":
            self.hi = max(1, g.n_layers - 1)

    def value(self, i):
        g, m = self.g, self.mode
        if m == "Height above layer":
            return g.offset_in_layers(i)
        if m == "Line width":
            return g.width(i)
        if m == "Flow rate":
            return g.flow(i)
        if m == "Speed":
            return g.f[i] / 60.0
        if m == "Layer":
            return g.layer[i]
        return 0

    def colour(self, i):
        g, m = self.g, self.mode
        if m == "Feature":
            return FEATURE_COLOURS[gview.FEATURES[g.feat[i]]]
        v = self.value(i)
        if m == "Height above layer":
            t = round((0.5 + v) * 24) / 24.0
            return ramp(t, DIVERGING)
        if m == "Line width":
            t = round((0.5 + (v / self.ref - 1.0) / 1.2) * 24) / 24.0
            return ramp(t, DIVERGING)
        t = round(((v - self.lo) / (self.hi - self.lo)) * 24) / 24.0
        return ramp(t, SEQUENTIAL)

    def legend(self):
        """(kind, items): ('swatches', [(text, colour)]) or ('bar', stops, left, right, note)."""
        m = self.mode
        if m == "Feature":
            return ("swatches", [(f, FEATURE_COLOURS[f]) for f in gview.FEATURES])
        if m == "Height above layer":
            return ("bar", DIVERGING, "-0.5 layer", "+0.5 layer", "grey = normal height; red = raised half a layer")
        if m == "Line width":
            return ("bar", DIVERGING, "%.2f mm" % (self.ref * 0.5), "%.2f mm" % (self.ref * 1.5),
                    "grey = %.2f mm (outer wall); estimate from plastic, length, layer height" % self.ref)
        if m == "Flow rate":
            return ("bar", SEQUENTIAL, "0", "%.1f mm³/s" % self.hi, "")
        if m == "Speed":
            return ("bar", SEQUENTIAL, "%.0f mm/s" % self.lo, "%.0f mm/s" % self.hi, "")
        return ("bar", SEQUENTIAL, "layer 0", "layer %d" % self.hi, "")


class View:
    """Pan, zoom and orbit state for one canvas."""

    def __init__(self):
        self.yaw, self.pitch = 35.0, 42.0
        self.zoom = 1.0
        self.panx = self.pany = 0.0


class Viewer:
    def __init__(self, root, path=None, original=None, preset=None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.root = root
        root.title("LoK Walls G-code viewer")
        root.geometry("%dx%d" % (min(1280, root.winfo_screenwidth() - 30), min(820, root.winfo_screenheight() - 70)))
        root.minsize(980, 640)
        try:
            root.iconphoto(True, tk.PhotoImage(file=os.path.join(HERE, "icons", "lokwalls-64.png")))
        except Exception:
            pass
        self.main = None          # processed (or only) file
        self.orig = None          # original, optional
        self.show_orig = tk.BooleanVar(value=False)
        self.view = View()
        self.queue = queue.Queue()
        self.cache = {}
        self.drag = None
        self.redraw_job = None
        self.dots = []            # section hit-testing: (canvas, x, y, g, i)
        self.sec_view = {"scale": None, "cx": 0, "cy": 0, "panx": 0, "pany": 0, "zoom": 1.0}
        self.build_ui()
        self.root.after(80, self.poll)
        if path:
            self.load_file(path, "main")
        if original:
            self.load_file(original, "orig")
        if preset:
            self.root.after(300, lambda: self.apply_preset(preset))

    # ---------------------------------------------------------------- layout
    def build_ui(self):
        tk, ttk = self.tk, self.ttk
        root = self.root
        tk.Label(root, text="WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN  ·  shows what the G-code asks for, not a print",
                 bg="#fab219", fg="#0b0b0b", font=("TkDefaultFont", 9, "bold"), pady=3).pack(fill="x")
        body = tk.Frame(root)
        body.pack(fill="both", expand=True)
        side = tk.Frame(body, width=300)
        side.pack(side="left", fill="y", padx=8, pady=6)
        side.pack_propagate(False)
        main = tk.Frame(body)
        main.pack(side="left", fill="both", expand=True, pady=6, padx=(0, 8))

        # --- files
        fr = ttk.LabelFrame(side, text="Files")
        fr.pack(fill="x", pady=(0, 6))
        row = tk.Frame(fr); row.pack(fill="x", padx=6, pady=4)
        ttk.Button(row, text="Open G-code…", command=lambda: self.ask_open("main")).pack(side="left")
        ttk.Button(row, text="Compare with original…", command=lambda: self.ask_open("orig")).pack(side="left", padx=6)
        self.file_label = tk.Label(fr, text="Nothing loaded.", anchor="w", justify="left", wraplength=275, fg="#555")
        self.file_label.pack(fill="x", padx=6, pady=(0, 4))
        self.which = ttk.Checkbutton(fr, text="3D view: show the original", variable=self.show_orig,
                                     command=self.refresh, state="disabled")
        self.which.pack(anchor="w", padx=6, pady=(0, 4))

        # --- layers
        lf = ttk.LabelFrame(side, text="Layers")
        lf.pack(fill="x", pady=(0, 6))
        self.lo_var = tk.IntVar(value=0)
        self.hi_var = tk.IntVar(value=0)
        self.lo_scale = self.slider(lf, "From layer", self.lo_var, 0, 1, 1, self.on_layers)
        self.hi_scale = self.slider(lf, "To layer", self.hi_var, 0, 1, 1, self.on_layers)

        # --- plane
        pf = ttk.LabelFrame(side, text="Cut with a plane")
        pf.pack(fill="x", pady=(0, 6))
        self.cut_on = tk.BooleanVar(value=False)
        self.flip = tk.BooleanVar(value=False)
        self.mark = tk.BooleanVar(value=True)
        self.dir_var = tk.DoubleVar(value=0)
        self.tilt_var = tk.DoubleVar(value=90)
        self.pos_var = tk.DoubleVar(value=50)
        ttk.Checkbutton(pf, text="Cut the model in the 3D view",
                        variable=self.cut_on, command=self.refresh).pack(anchor="w", padx=6)
        self.tilt_scale = self.slider(pf, "Tilt \u00b0", self.tilt_var, 0, 90, 1, self.on_plane)
        self.dir_scale = self.slider(pf, "Turn round \u00b0", self.dir_var, 0, 359, 1, self.on_plane)
        self.pos_scale = self.slider(pf, "Position %", self.pos_var, 0, 100, 0.5, self.on_plane)
        tk.Label(pf, text="Tilt 0\u00b0 = upright cut, 90\u00b0 = flat like Cura, in between = diagonal",
                 fg="#666", anchor="w", wraplength=265, justify="left", font=("TkDefaultFont", 8)).pack(fill="x", padx=6)
        pr = tk.Frame(pf); pr.pack(fill="x", padx=6, pady=2)
        for text, p in (("Flat", dict(tilt=90, dir=0)), ("Front", dict(tilt=0, dir=90)),
                        ("Side", dict(tilt=0, dir=0)), ("Diagonal", dict(tilt=45, dir=0)),
                        ("Corner", dict(tilt=0, dir=45))):
            ttk.Button(pr, text=text, width=7, command=lambda p=p: self.set_plane(**p)).pack(side="left", padx=1)
        ttk.Checkbutton(pf, text="Show the other side", variable=self.flip, command=self.refresh).pack(anchor="w", padx=6)
        ttk.Checkbutton(pf, text="Mark the cut with dots (3D)", variable=self.mark, command=self.refresh).pack(anchor="w", padx=6, pady=(0, 4))

        # --- colour + features
        cf = ttk.LabelFrame(side, text="Colour by")
        cf.pack(fill="x", pady=(0, 6))
        self.mode_var = tk.StringVar(value=MODES[0])
        box = ttk.Combobox(cf, values=MODES, textvariable=self.mode_var, state="readonly")
        box.pack(fill="x", padx=6, pady=4)
        box.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        self.legend = tk.Canvas(cf, height=106, highlightthickness=0)
        self.legend.pack(fill="x", padx=6, pady=(0, 4))
        # --- tabs
        ff = ttk.LabelFrame(main, text="Show")
        ff.pack(side="bottom", fill="x", pady=(4, 0))
        self.feat_vars = {}
        grid = tk.Frame(ff); grid.pack(fill="x", padx=6, pady=2)
        for k, name in enumerate(gview.FEATURES):
            v = tk.BooleanVar(value=name != "skirt/brim")
            self.feat_vars[name] = v
            ttk.Checkbutton(grid, text=name, variable=v, command=self.refresh).grid(row=0, column=k, sticky="w", padx=4)
        self.nb = ttk.Notebook(main)
        self.nb.pack(fill="both", expand=True)
        t3 = tk.Frame(self.nb); ts = tk.Frame(self.nb); tc = tk.Frame(self.nb)
        self.nb.add(t3, text="3D view")
        self.nb.add(ts, text="Cross-section")
        self.nb.add(tc, text="Checks")
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.refresh())
        self.c3 = tk.Canvas(t3, bg="#f4f4f2", highlightthickness=0)
        self.c3.pack(fill="both", expand=True)
        self.c3.bind("<Configure>", lambda e: self.refresh())
        self.c3.bind("<ButtonPress-1>", self.on_press)
        self.c3.bind("<B1-Motion>", self.on_drag)
        self.c3.bind("<ButtonRelease-1>", self.on_release)
        self.c3.bind("<ButtonPress-3>", lambda e: self.on_press(e, pan=True))
        self.c3.bind("<B3-Motion>", self.on_drag)
        self.c3.bind("<ButtonRelease-3>", self.on_release)
        self.c3.bind("<Double-Button-1>", lambda e: self.reset_view())
        for w in (self.c3,):
            w.bind("<MouseWheel>", lambda e: self.on_wheel(1 if e.delta > 0 else -1))
            w.bind("<Button-4>", lambda e: self.on_wheel(1))
            w.bind("<Button-5>", lambda e: self.on_wheel(-1))
        tk.Label(t3, text="Drag: turn · right-drag: move · wheel: zoom · double-click: reset",
                 fg="#777", anchor="w").pack(fill="x")

        sec = tk.Frame(ts); sec.pack(fill="both", expand=True)
        self.sec_frames = tk.Frame(sec); self.sec_frames.pack(fill="both", expand=True)
        self.sa = tk.Canvas(self.sec_frames, bg="#fbfbf9", highlightthickness=1, highlightbackground="#ccc")
        self.sb = tk.Canvas(self.sec_frames, bg="#fbfbf9", highlightthickness=1, highlightbackground="#ccc")
        self.sa_title = tk.Label(self.sec_frames, text="", font=("TkDefaultFont", 10, "bold"))
        self.sb_title = tk.Label(self.sec_frames, text="", font=("TkDefaultFont", 10, "bold"))
        for c in (self.sa, self.sb):
            c.bind("<Configure>", lambda e: self.refresh())
            c.bind("<ButtonPress-1>", self.on_sec_press)
            c.bind("<B1-Motion>", self.on_sec_drag)
            c.bind("<ButtonRelease-1>", self.on_sec_release)
            c.bind("<MouseWheel>", lambda e: self.on_sec_wheel(1 if e.delta > 0 else -1, e))
            c.bind("<Button-4>", lambda e: self.on_sec_wheel(1, e))
            c.bind("<Button-5>", lambda e: self.on_sec_wheel(-1, e))
            c.bind("<Double-Button-1>", lambda e: self.reset_section())
        self.sec_info = tk.Label(ts, text="Click a bead for its details. Drag to move, wheel to zoom, double-click to reset.",
                                 anchor="w", justify="left", fg="#333", wraplength=900)
        self.sec_info.pack(fill="x", padx=4, pady=3)

        bar = tk.Frame(tc); bar.pack(fill="x", padx=6, pady=4)
        ttk.Button(bar, text="Run the full independent checker (tools/)", command=self.run_checker).pack(side="left")
        self.check_note = tk.Label(bar, text="", fg="#555")
        self.check_note.pack(side="left", padx=8)
        self.text = tk.Text(tc, wrap="word", font="TkFixedFont", state="disabled")
        self.text.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        for tag, col in (("PASS", "#12823b"), ("WARN", "#b25e00"), ("FAIL", "#c4161c"), ("INFO", "#444444"), ("H", "#000000")):
            self.text.tag_configure(tag, foreground=col)
        self.text.tag_configure("H", font=("TkDefaultFont", 11, "bold"))

        self.status = tk.Label(root, text="Open a G-code file to begin.", bd=1, relief="sunken", anchor="w", padx=6)
        self.status.pack(side="bottom", fill="x")
        self.layout_sections()

    def slider(self, parent, text, var, lo, hi, res, cmd):
        tk = self.tk
        row = tk.Frame(parent)
        row.pack(fill="x", padx=6)
        tk.Label(row, text=text, width=13, anchor="w").pack(side="left")
        sc = tk.Scale(row, from_=lo, to=hi, resolution=res, orient="horizontal", variable=var, command=cmd,
                      showvalue=True, length=150, width=12, sliderlength=18)
        sc.pack(side="left", fill="x", expand=True)
        return sc

    def layout_sections(self):
        for w in (self.sa, self.sb, self.sa_title, self.sb_title):
            w.grid_forget()
        two = self.orig is not None and self.main is not None
        self.sa_title.grid(row=0, column=0, sticky="we")
        self.sa.grid(row=1, column=0, sticky="nsew")
        self.sec_frames.rowconfigure(1, weight=1)
        self.sec_frames.columnconfigure(0, weight=1)
        if two:
            self.sb_title.grid(row=0, column=1, sticky="we")
            self.sb.grid(row=1, column=1, sticky="nsew")
            self.sec_frames.columnconfigure(1, weight=1)
        else:
            self.sec_frames.columnconfigure(1, weight=0)

    # ---------------------------------------------------------------- loading
    def ask_open(self, role):
        from tkinter import filedialog
        path = filedialog.askopenfilename(
            title="Open the original G-code" if role == "orig" else "Open G-code",
            filetypes=[("G-code", "*.gcode *.gco *.g *.nc *.txt"), ("All files", "*")])
        if path:
            self.load_file(path, role)

    def load_file(self, path, role):
        self.set_status("Reading %s …" % os.path.basename(path))

        def work():
            try:
                g = gview.load(path, progress=lambda f: self.queue.put(("progress", path, f)))
                self.queue.put(("loaded", role, g))
            except Exception as exc:       # noqa: BLE001 - shown to the user
                self.queue.put(("error", path, "%s" % exc))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            while True:
                item = self.queue.get_nowait()
                if item[0] == "progress":
                    self.set_status("Reading %s … %d %%" % (os.path.basename(item[1]), item[2] * 100))
                elif item[0] == "error":
                    self.set_status("Could not read %s: %s" % (os.path.basename(item[1]), item[2]))
                elif item[0] == "loaded":
                    self.loaded(item[1], item[2])
                elif item[0] == "checker":
                    self.show_text("Independent checker (tools/)", item[1], raw=True)
                    self.check_note.configure(text="done")
        except queue.Empty:
            pass
        self.root.after(80, self.poll)

    def loaded(self, role, g):
        if role == "orig":
            self.orig = g
        else:
            self.main = g
            self.orig_default = None
        self.cache.clear()
        if self.main is not None:
            n = self.main.n_layers
            for sc in (self.lo_scale, self.hi_scale):
                sc.configure(to=max(1, n - 1))
            self.lo_var.set(0)
            self.hi_var.set(n - 1)
            self.reset_view()
            self.reset_section()
        self.which.state(["!disabled"] if self.orig is not None and self.main is not None else ["disabled"])
        names = []
        if self.main is not None:
            names.append("%s: %d layers, %d moves%s" % (os.path.basename(self.main.path), self.main.n_layers, len(self.main),
                         (", " + "+".join(sorted(self.main.tools))) if self.main.tools else ""))
        if self.orig is not None:
            names.append("original %s: %d layers" % (os.path.basename(self.orig.path), self.orig.n_layers))
        self.file_label.configure(text="\n".join(names))
        self.layout_sections()
        self.fill_checks()
        self.set_status("Loaded. Drag in the 3D view to turn it; use the plane controls on the left to cut it.")
        self.refresh()

    def set_status(self, text):
        self.status.configure(text=text)

    # ---------------------------------------------------------------- plane + state
    def current(self):
        g = self.main
        if g is None:
            return None
        if self.show_orig.get() and self.orig is not None:
            return self.orig
        return g

    def feats(self):
        return [n for n, v in self.feat_vars.items() if v.get()]

    def plane(self):
        g = self.main or self.current()
        n = gview.plane_normal(self.dir_var.get(), self.tilt_var.get())
        lo, hi = gview.plane_range(g, n)
        d = lo + (hi - lo) * self.pos_var.get() / 100.0
        return n, d

    def set_plane(self, tilt, dir):
        self.tilt_var.set(tilt)
        self.dir_var.set(dir)
        self.cut_on.set(True)
        self.refresh()

    def on_layers(self, _=None):
        if self.lo_var.get() > self.hi_var.get():
            if self.root.focus_get() is self.lo_scale:
                self.hi_var.set(self.lo_var.get())
            else:
                self.lo_var.set(self.hi_var.get())
        self.schedule()

    def on_plane(self, _=None):
        self.cut_on.set(True)
        self.schedule()

    def schedule(self):
        if self.redraw_job is None:
            self.redraw_job = self.root.after(40, self.refresh)

    def refresh(self, fast=False):
        self.redraw_job = None
        if self.main is None:
            return
        tab = self.nb.index(self.nb.select())
        if tab == 0:
            self.draw3d(fast)
        elif tab == 1:
            self.draw_section()
        self.draw_legend()

    # ---------------------------------------------------------------- 3D view
    def reset_view(self):
        self.view = View()
        self.refresh()

    def on_press(self, e, pan=False):
        self.drag = (e.x, e.y, pan or bool(e.state & 0x1))

    def on_drag(self, e):
        if not self.drag:
            return
        x0, y0, pan = self.drag
        dx, dy = e.x - x0, e.y - y0
        self.drag = (e.x, e.y, pan)
        v = self.view
        if pan:
            v.panx += dx
            v.pany += dy
        else:
            v.yaw = (v.yaw + dx * 0.5) % 360
            v.pitch = max(-89.0, min(90.0, v.pitch + dy * 0.5))
        self.refresh(fast=True)

    def on_release(self, _):
        if self.drag:
            self.drag = None
            self.refresh()

    def on_wheel(self, step):
        self.view.zoom *= 1.15 if step > 0 else 1 / 1.15
        self.view.zoom = max(0.1, min(60.0, self.view.zoom))
        self.refresh(fast=True)
        self.schedule()

    def draw3d(self, fast=False):
        c = self.c3
        c.delete("all")
        g = self.current()
        if g is None or len(g) == 0:
            c.create_text(20, 20, anchor="nw", text="Open a G-code file.", fill="#666")
            return
        W, H = max(50, c.winfo_width()), max(50, c.winfo_height())
        v = self.view
        cy_, sy_ = math.cos(math.radians(v.yaw)), math.sin(math.radians(v.yaw))
        cp, sp = math.cos(math.radians(v.pitch)), math.sin(math.radians(v.pitch))
        b = g.bbox
        cx, cyy, cz = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2
        diag = math.sqrt((b[3] - b[0]) ** 2 + (b[4] - b[1]) ** 2 + (b[5] - b[2]) ** 2) or 1.0
        scale = 0.78 * min(W, H) / diag * v.zoom
        ox, oy = W / 2 + v.panx, H / 2 + v.pany

        def proj(x, y, z):
            x -= cx; y -= cyy; z -= cz
            X1 = x * cy_ - y * sy_
            Y1 = x * sy_ + y * cy_
            return ox + X1 * scale, oy - (z * cp + Y1 * sp) * scale

        lo, hi = self.lo_var.get(), self.hi_var.get()
        feats = self.feats()
        key = (id(g), lo, hi, tuple(feats))
        idx = self.cache.get(key)
        if idx is None:
            idx = gview.layer_indices(g, lo, hi, feats)
            if len(self.cache) > 12:
                self.cache.clear()
            self.cache[key] = idx
        cc = self.cache.get("col")
        if cc is None or cc[0] != (id(g), self.mode_var.get()):
            cc = ((id(g), self.mode_var.get()), Coloring(g, self.mode_var.get()))
            self.cache["col"] = cc
        col = cc[1]
        budget = BUDGET_FAST if fast else BUDGET_FULL
        full = idx
        simplified = len(idx) > budget
        if simplified:                       # thin out BEFORE any per-move work
            dk = ("thin", key, budget)
            sub = self.cache.get(dk)
            if sub is None:
                step = int(math.ceil(len(idx) / float(budget)))
                walls = (gview.FEAT_ID["outer wall"], gview.FEAT_ID["inner wall"])
                half = max(1, step // 2)
                ft = g.feat
                sub = [i for k, i in enumerate(idx) if (k % half == 0 if ft[i] in walls else k % step == 0)]
                self.cache[dk] = sub
            idx = sub
        cut = self.cut_on.get()
        n = d = None
        if cut:
            n, d = self.plane()
            segs = list(gview.clip_segments(g, idx, n, d, keep_below=not self.flip.get()))
        else:
            segs = [(i, (g.x0[i], g.y0[i], g.z0[i]), (g.x1[i], g.y1[i], g.z1[i])) for i in idx]
        # plane drawn behind the model
        if cut:
            self.draw_plane(c, g, n, d, proj, diag)
        lw = 1 if fast or scale < 4 else 2
        run, run_col, last = [], None, None
        for i, p0, p1 in segs:
            colr = col.colour(i)
            if run and colr == run_col and last is not None and abs(last[0] - p0[0]) < 1e-3 and abs(last[1] - p0[1]) < 1e-3 and abs(last[2] - p0[2]) < 1e-3:
                run.extend(proj(*p1))
            else:
                if len(run) >= 4:
                    c.create_line(*run, fill=run_col, width=lw, capstyle="round", joinstyle="round")
                run = list(proj(*p0)) + list(proj(*p1))
                run_col = colr
            last = p1
        if len(run) >= 4:
            c.create_line(*run, fill=run_col, width=lw, capstyle="round", joinstyle="round")
        if cut and self.mark.get() and not fast:
            pts = gview.section_points(g, full, n, d)
            if len(pts) > 40000:
                pts = pts[::int(len(pts) / 40000) + 1]
            u, vv = gview.plane_basis(n)
            nx, ny, nz = n
            for pu, pv, i, _c in pts:
                px = pu * u[0] + pv * vv[0] + d * nx
                py = pu * u[1] + pv * vv[1] + d * ny
                pz = pu * u[2] + pv * vv[2] + d * nz
                x, y = proj(px, py, pz)
                r = max(1.5, 0.2 * scale)
                c.create_oval(x - r, y - r, x + r, y + r, fill=col.colour(i), outline="#333" if r > 3 else "")
        pins = [pp for pp in g.pins if lo <= pp[4] <= hi]
        if cut and pins:
            keep_below = not self.flip.get()
            pins = [pp for pp in pins if ((n[0] * pp[0] + n[1] * pp[1] + n[2] * pp[2] - d) <= 0) == keep_below]
        if pins and not fast:
            area = g.area()
            for (px_, py_, pz_, pe, _L) in pins[:20000]:
                x, y = proj(px_, py_, pz_)
                r = max(2.0, 0.35 * scale * (pe * area) ** (1.0 / 3.0))
                c.create_oval(x - r, y - r, x + r, y + r, fill=PIN_COLOUR, outline="#333" if r > 3 else "")
        info = "Layers %d to %d · %d moves drawn%s" % (lo, hi, len(segs), " (simplified while moving or because the model is big)" if simplified else "")
        if pins:
            info += " · %d PinLoK pins (pink dots)" % len(pins)
        if cut:
            info += " · cut: tilt %d°, turn %d°, position %.0f %%" % (self.tilt_var.get(), self.dir_var.get(), self.pos_var.get())
        c.create_text(8, H - 8, anchor="sw", text=info, fill="#444")
        c.create_text(8, 8, anchor="nw", text=("ORIGINAL" if g is self.orig else "PROCESSED" if self.orig is not None else os.path.basename(g.path)),
                      fill="#111", font=("TkDefaultFont", 11, "bold"))
        self.draw_axes(c, proj, g, cx, cyy, cz)

    def draw_axes(self, c, proj, g, cx, cyy, cz):
        b = g.bbox
        ox, oy = proj(b[0], b[1], b[2])
        for (p, name, col) in (((b[3], b[1], b[2]), "X", "#c33"), ((b[0], b[4], b[2]), "Y", "#3a3"), ((b[0], b[1], b[5]), "Z", "#33c")):
            x, y = proj(*p)
            c.create_line(ox, oy, x, y, fill=col, width=1, dash=(3, 3))
            c.create_text(x, y, text=name, fill=col, anchor="s")

    def draw_plane(self, c, g, n, d, proj, diag):
        u, v = gview.plane_basis(n)
        b = g.bbox
        cxm, cym, czm = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2
        t = (n[0] * cxm + n[1] * cym + n[2] * czm - d)
        centre = (cxm - n[0] * t, cym - n[1] * t, czm - n[2] * t)
        R = diag * 0.42
        pts = []
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pts.extend(proj(centre[0] + R * (su * u[0] + sv * v[0]), centre[1] + R * (su * u[1] + sv * v[1]),
                            centre[2] + R * (su * u[2] + sv * v[2])))
        try:
            c.create_polygon(*pts, fill="#8fb8ff", outline="#3b6fd4", stipple="gray12", width=1)
        except Exception:
            c.create_polygon(*pts, fill="", outline="#3b6fd4")

    # ---------------------------------------------------------------- legend
    def draw_legend(self):
        g = self.current()
        c = self.legend
        c.delete("all")
        if g is None:
            return
        kind = Coloring(g, self.mode_var.get()).legend()
        w = max(100, c.winfo_width())
        if kind[0] == "swatches":
            for k, (text, colr) in enumerate(kind[1]):
                x = 4 + (k % 2) * 140
                y = 4 + (k // 2) * 19
                c.create_rectangle(x, y, x + 14, y + 12, fill=colr, outline="")
                c.create_text(x + 19, y + 6, text=text, anchor="w", font=("TkDefaultFont", 9))
        else:
            _, stops, left, right, note = kind
            for k in range(w - 8):
                c.create_line(4 + k, 6, 4 + k, 22, fill=ramp(k / float(max(1, w - 9)), stops))
            c.create_text(4, 32, text=left, anchor="w", font=("TkDefaultFont", 9))
            c.create_text(w - 4, 32, text=right, anchor="e", font=("TkDefaultFont", 9))
            c.create_text(4, 56, text=note, anchor="nw", width=w - 8, font=("TkDefaultFont", 9), fill="#555")

    # ---------------------------------------------------------------- section
    def reset_section(self):
        self.sec_view.update(panx=0, pany=0, zoom=1.0)
        self.refresh()

    def on_sec_press(self, e):
        self.sec_drag = (e.x, e.y, False)
        self.sec_press = (e.x, e.y)

    def on_sec_drag(self, e):
        d = getattr(self, "sec_drag", None)
        if not d:
            return
        self.sec_view["panx"] += e.x - d[0]
        self.sec_view["pany"] += e.y - d[1]
        self.sec_drag = (e.x, e.y, True)
        self.schedule()

    def on_sec_release(self, e):
        p = getattr(self, "sec_press", None)
        if p and abs(e.x - p[0]) < 4 and abs(e.y - p[1]) < 4:
            self.pick(e.widget, e.x, e.y)
        self.sec_drag = None

    def on_sec_wheel(self, step, e=None):
        sv = self.sec_view
        old = sv["zoom"]
        new = max(0.2, min(200.0, old * (1.2 if step > 0 else 1 / 1.2)))
        if e is not None:                      # zoom towards the mouse pointer
            k = new / old
            mx, my = e.x - e.widget.winfo_width() / 2, e.y - e.widget.winfo_height() / 2
            sv["panx"] = (sv["panx"] - mx) * k + mx
            sv["pany"] = (sv["pany"] - my) * k + my
        sv["zoom"] = new
        self.schedule()

    def pick(self, canvas, x, y):
        best, bd = None, 12 * 12
        for cv, px, py, g, i in self.dots:
            if cv is canvas:
                dd = (px - x) ** 2 + (py - y) ** 2
                if dd < bd:
                    best, bd = (g, i), dd
        if best is None:
            self.sec_info.configure(text="Nothing there. Click on a bead.")
            return
        g, i = best
        off = g.offset_in_layers(i)
        self.sec_info.configure(
            text="Layer %d · %s · height %.3f mm (%+.2f layer from normal) · line width about %.2f mm · flow %.1f mm³/s · speed %.0f mm/s · %s"
            % (g.layer[i], gview.FEATURES[g.feat[i]], (g.z0[i] + g.z1[i]) / 2, off, g.width(i), g.flow(i), g.f[i] / 60.0,
               "original" if g is self.orig else "processed" if self.orig is not None else os.path.basename(g.path)))

    def draw_section(self):
        self.dots = []
        files = []
        if self.main is not None:
            if self.orig is not None:
                files = [(self.orig, self.sa, self.sa_title, "ORIGINAL"), (self.main, self.sb, self.sb_title, "PROCESSED")]
            else:
                files = [(self.main, self.sa, self.sa_title, os.path.basename(self.main.path))]
        for _, cv, _, _ in files:
            cv.delete("all")
        if not files:
            return
        n, d = self.plane()
        flat = self.tilt_var.get() > 80
        upright = self.tilt_var.get() <= 10
        u, v = gview.plane_basis(n)
        lo, hi = self.lo_var.get(), self.hi_var.get()
        feats = self.feats()
        results = []
        umin = vmin = 1e18
        umax = vmax = -1e18
        for g, cv, title, label in files:
            idx = gview.layer_indices(g, lo, hi, feats)
            pts = gview.section_points(g, idx, n, d)
            results.append(pts)
            for pu, pv, _i, _c in pts:
                umin, umax = min(umin, pu), max(umax, pu)
                vmin, vmax = min(vmin, pv), max(vmax, pv)
        if umin > umax:
            for g, cv, title, label in files:
                cv.create_text(20, 20, anchor="nw", fill="#666",
                               text="The plane does not cut through any printed plastic here. Move the Position slider.")
                title.configure(text=label)
            return
        # one scale for both so they can be compared
        ref = files[0][1]
        W, H = max(80, ref.winfo_width()), max(80, ref.winfo_height())
        span_u, span_v = max(umax - umin, 1.0), max(vmax - vmin, 1.0)
        base = 0.9 * min(W / span_u, H / span_v)
        sv = self.sec_view
        scale = base * sv["zoom"]
        cu, cv_ = (umin + umax) / 2, (vmin + vmax) / 2
        for (g, cv, title, label), pts in zip(files, results):
            W, H = max(80, cv.winfo_width()), max(80, cv.winfo_height())
            col = Coloring(g, self.mode_var.get())
            title.configure(text="%s   (%d beads cut)" % (label, len(pts)))
            h = g.layer_h
            drawn = pts
            if len(drawn) > 60000:
                drawn = drawn[::len(drawn) // 60000 + 1]
            for pu, pv, i, cosang in drawn:
                x = W / 2 + sv["panx"] + (pu - cu) * scale
                y = H / 2 + sv["pany"] - (pv - cv_) * scale
                w = min(max(g.width(i), 0.1), 2.0)
                colr = col.colour(i)
                if upright:
                    a = min(w / 2 / max(cosang, 0.25), w * 2)
                    b = h / 2
                    c_a, c_b = a * scale, b * scale
                    if c_a < 1.2:
                        c_a = 1.2
                    if c_b < 1.0:
                        c_b = 1.0
                    cv.create_oval(x - c_a, y - c_b, x + c_a, y + c_b, fill=colr, outline="#333" if scale > 12 else "")
                else:
                    r = max(1.4, w * 0.35 * scale)
                    cv.create_oval(x - r, y - r, x + r, y + r, fill=colr, outline="")
                self.dots.append((cv, x, y, g, i))
            area = g.area()
            npins = 0
            for (px_, py_, pz_, pe, L) in g.pins:
                if not (lo <= L <= hi):
                    continue
                if abs(n[0] * px_ + n[1] * py_ + n[2] * pz_ - d) > 1.0:
                    continue
                pu = px_ * u[0] + py_ * u[1] + pz_ * u[2]
                pv = px_ * v[0] + py_ * v[1] + pz_ * v[2]
                x = W / 2 + sv["panx"] + (pu - cu) * scale
                y = H / 2 + sv["pany"] - (pv - cv_) * scale
                r = max(2.5, 0.22 * scale * (pe * area) ** (1.0 / 3.0))
                cv.create_polygon(x, y - r, x + r, y, x, y + r, x - r, y, fill=PIN_COLOUR, outline="#333")
                npins += 1
            if npins:
                cv.create_text(6, 6, anchor="nw", fill=PIN_COLOUR,
                               text="%d PinLoK pins near the cut (pink = where each pin was pushed)" % npins)
            cv.create_text(6, H - 6, anchor="sw", fill="#555",
                           text=("plan view (u = X, v = Y)" if flat else "u across, v up") +
                           (" · beads drawn to scale" if upright else " · tilted cut: beads shown as dots"))
            if flat:
                pass
            # scale bar: the longest of 1, 2, 5, 10, 20, 50 mm that fits
            for mm in (50, 20, 10, 5, 2, 1, 0.5):
                bar = mm * scale
                if bar < W * 0.35:
                    break
            if bar > 12:
                cv.create_line(W - 12 - bar, H - 14, W - 12, H - 14, fill="#333", width=2)
                cv.create_text(W - 12 - bar / 2, H - 18, text="%g mm" % mm, fill="#333", anchor="s")
        self.set_status("Cross-section through %d + %d beads" % (len(results[0]), len(results[-1]) if len(results) > 1 else 0))

    # ---------------------------------------------------------------- checks
    def show_text(self, title, content, raw=False):
        t = self.text
        t.configure(state="normal")
        t.insert("end", title + "\n", "H")
        if raw:
            t.insert("end", content.rstrip() + "\n\n", "INFO")
        else:
            for level, line in content:
                t.insert("end", "%-5s %s\n" % (level, line), level)
            t.insert("end", "\n")
        t.see("end")
        t.configure(state="disabled")

    def fill_checks(self):
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.configure(state="disabled")
        if self.main is not None:
            self.show_text("This file: %s" % os.path.basename(self.main.path), gview.self_checks(self.main))
        if self.main is not None and self.orig is not None:
            self.show_text("Original against processed", gview.compare(self.orig, self.main))
        elif self.main is not None:
            self.show_text("Original against processed",
                           [("INFO", "Load the file the slicer made WITHOUT FlatLock or Shift-LoK with \"Compare with original\" to check what was changed.")])

    def run_checker(self):
        g = self.main
        if g is None or self.orig is None:
            self.show_text("Independent checker", [("WARN", "Load both the processed file and the original first.")])
            return
        todo = []
        if "Shift-LoK" in g.tools:
            todo.append("shiftlok")
        if "FlatLock" in g.tools:
            todo.append("flatlock")
        if not todo:
            self.show_text("Independent checker", [("WARN", "The processed file does not say it was changed by FlatLock or Shift-LoK.")])
            return
        self.check_note.configure(text="running …")

        def work():
            out = []
            for name in todo:
                script = os.path.join(HERE, "tools", name, "verify.py")
                if not os.path.isfile(script):
                    out.append("%s: %s is not in this folder." % (name, script))
                    continue
                try:
                    r = subprocess.run([sys.executable, script, self.orig.path, g.path],
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=1800)
                    out.append("== %s checker (exit %d: %s) ==\n%s" % (name, r.returncode, "all passed" if r.returncode == 0 else "NOT all passed", r.stdout[-6000:]))
                except Exception as exc:    # noqa: BLE001
                    out.append("%s: could not run (%s)" % (name, exc))
            self.queue.put(("checker", "\n".join(out)))
        threading.Thread(target=work, daemon=True).start()

    def apply_preset(self, p):
        if "tab" in p:
            self.nb.select({"3d": 0, "section": 1, "checks": 2}[p["tab"]])
        if "tilt" in p:
            self.tilt_var.set(p["tilt"])
        if "dir" in p:
            self.dir_var.set(p["dir"])
        if "pos" in p:
            self.pos_var.set(p["pos"])
        if p.get("cut"):
            self.cut_on.set(True)
        if "mode" in p:
            self.mode_var.set(p["mode"])
        if "lo" in p:
            self.lo_var.set(p["lo"])
        if "hi" in p:
            self.hi_var.set(p["hi"])
        if "yaw" in p:
            self.view.yaw = p["yaw"]
        if "pitch" in p:
            self.view.pitch = p["pitch"]
        if "zoom" in p:
            self.sec_view["zoom"] = p["zoom"]
        if "vzoom" in p:
            self.view.zoom = p["vzoom"]
        self.refresh()


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="LoK Walls G-code viewer")
    ap.add_argument("gcode", nargs="?", help="the G-code file to look at (usually the processed one)")
    ap.add_argument("--original", help="the same file as the slicer made it, before FlatLock/Shift-LoK, to compare against")
    ap.add_argument("--text", action="store_true", help="no window: print the checks and exit")
    ap.add_argument("--preset", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.text:
        if not args.gcode:
            ap.error("--text needs a file")
        g = gview.load(args.gcode)
        for lvl, line in gview.self_checks(g):
            print("%-5s %s" % (lvl, line))
        if args.original:
            print()
            for lvl, line in gview.compare(gview.load(args.original), g):
                print("%-5s %s" % (lvl, line))
        return 0
    try:
        import tkinter as tk
    except ImportError:
        print("The window toolkit (tkinter) is missing. Linux: sudo apt install python3-tk. "
              "Without it, use:  python3 view.py file.gcode --text")
        return 1
    preset = None
    if args.preset:
        import json
        preset = json.loads(args.preset)
    root = tk.Tk()
    Viewer(root, args.gcode, args.original, preset)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
