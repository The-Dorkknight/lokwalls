#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""FlatLock + Shift-LoK installer.

Double-click (or run `python3 install.py`) to open the window.
No window available?  `python3 install.py --cli --yes`  does the same from a terminal.
Unlock Shift-LoK from a terminal:  `python3 install.py --unlock 12345`
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flatlock import engine as fl  # noqa: E402
from lokwalls import APP_NAME, __build_date__, __version__, installer, lock  # noqa: E402
from shiftlok import engine as sl  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "%s %s (Built %s) - WORK IN PROGRESS" % (APP_NAME, __version__, __build_date__)
STATUS = "v%s • %s • work in progress" % (__version__, __build_date__)
DISCLAIMER = ("FlatLock, Shift-LoK and PinLoK are experimental. They change the G-code your slicer makes "
              "(FlatLock: how much plastic goes into each inner wall; Shift-LoK: also the order and "
              "height of the inner walls; PinLoK: adds stops that push plastic into the infill) and have "
              "not been proven on a real printer yet. Watch your first prints. No warranty.")
SHIFT_DISCLAIMER = ("Shift-LoK: ADDMAN holds patents on half-layer staggered walls (US 11,813,789 "
                    "among others; EP 21175830.5 is pending). Until ADDMAN has given permission, do "
                    "not use Shift-LoK in the United States and do not share this build. Read PATENTS.md.")
COPYRIGHT = ("Copyright Matthew Armstrong (https://github.com/The-Dorkknight). "
             "PolyForm Noncommercial License 1.0.0.")
LOGO = os.path.join(HERE, "assets", "addman-logo.png")


def make_settings(amplitude=None, surface=None, slow_fat=None, walls=None, slow_thick=None):
    """Earlier settings (from an earlier install), with what was chosen now on top."""
    flat, shift = installer.saved_settings()
    if amplitude is not None:
        flat.amplitude = float(amplitude) / 100.0
    if surface is not None:
        flat.first_wall_scale = fl.SURFACE_PRESETS[surface]
    if slow_fat is not None:
        flat.slow_fat = bool(slow_fat)
    if walls is not None:
        if walls not in sl.WALL_CHOICES:
            raise ValueError(walls)
        shift.raise_walls = walls
    if slow_thick is not None:
        shift.slow_thick = bool(slow_thick)
    return flat.validate(), shift.validate()


def ask(question):
    """y/N question in the terminal; no terminal to answer from counts as No."""
    try:
        return input(question).strip().lower() == "y"
    except EOFError:
        print()
        return False


def surface_name(settings):
    for name, value in fl.SURFACE_PRESETS.items():
        if abs(value - settings.first_wall_scale) < 1e-6:
            return name
    return "balanced"


# --------------------------------------------------------------------------
# Terminal
# --------------------------------------------------------------------------

def run_cli(args):
    print(TITLE)
    print(COPYRIGHT)
    print()
    if args.unlock is not None:
        try:
            lock.unlock(args.unlock)
        except lock.WrongCode as exc:
            print(exc)
            return 1
        count = installer.spread_unlock(installer.find_targets())
        print("Shift-LoK is unlocked on this computer%s." % (
            " (and in %d installed copies)" % count if count else ""))
        print()
        print(lock.splash_text())
        lock.mark_splash_seen()
        print()
        print("Run the installer again (Install) to add '+ Shift-LoK' profiles; restart Cura to see it there.")
        return 0
    print("Shift-LoK: %s" % ("unlocked" if lock.is_unlocked() else "locked (" + lock.GET_CODE_TEXT + ")"))
    print()
    targets = installer.find_targets()
    if args.only:
        wanted = set(k.strip().lower() for k in args.only.split(","))
        targets = [t for t in targets if t.kind in wanted]
    if not targets:
        print("No Cura, PrusaSlicer or OrcaSlicer settings were found for this user.")
        print("Start the slicer once so it creates its settings folder, then run this again.")
        return 1
    print("Found:")
    for t in targets:
        print("  - %-24s %s" % (t.label, installer.describe(t)))
        print("    %s" % t.path)
    print()
    if args.check:
        for t in targets:
            print("%s: %s" % (t.label, installer.status(t)))
        return 0
    if args.uninstall:
        if not args.yes and not ask("Remove FlatLock + Shift-LoK from these? [y/N] "):
            return 1
        installer.uninstall(targets, print)
        return 0
    print(DISCLAIMER)
    if lock.is_unlocked():
        print()
        print(SHIFT_DISCLAIMER)
    if not args.yes and not ask("Install? [y/N] "):
        return 1
    flat, shift = make_settings(args.amplitude, args.surface, False if args.no_slow_fat else None,
                                args.walls, False if args.no_slow_thick else None)
    ok = installer.install(targets, flat, shift, print, pin_mode=args.pin_mode)
    print()
    for t in targets:
        print("%s: %s" % (t.label, installer.status(t)))
    print()
    print("Done." if ok else "Nothing was installed.")
    print("Close and reopen your slicer to see the new settings and profiles.")
    return 0 if ok else 1


# --------------------------------------------------------------------------
# Window
# --------------------------------------------------------------------------

INK = "#1b1d1f"
MUTED = "#5b5f63"
FAINT = "#8a8f94"
TEAL = "#0b6e6e"
AMBER = "#e0a23a"
BLUE = "#3b6e8f"
LOCKED_BG = "#f1efea"


def _capsule(canvas, x, y, w, h, fill):
    r = h / 2.0
    canvas.create_oval(x, y, x + h, y + h, fill=fill, outline=fill)
    canvas.create_oval(x + w - h, y, x + w, y + h, fill=fill, outline=fill)
    canvas.create_rectangle(x + r, y, x + w - r, y + h, fill=fill, outline=fill)


def draw_art(canvas, width, height):
    """The picture on the thank-you screen: a nozzle laying wall beads that are
    staggered by half a layer (drawn, so no image file is needed)."""
    canvas.create_rectangle(0, 0, width, height, fill="#101317", outline="")
    for x in range(0, width, 40):
        canvas.create_line(x, 0, x, height, fill="#1f262d")
    for y in range(0, height, 40):
        canvas.create_line(0, y, width, y, fill="#1f262d")
    cx = width // 2
    canvas.create_rectangle(cx - 30, 30, cx + 30, 100, fill="#2f363e", outline="")
    canvas.create_rectangle(cx - 22, 42, cx + 22, 48, fill="#47515b", outline="")
    canvas.create_rectangle(cx - 22, 56, cx + 22, 62, fill="#47515b", outline="")
    canvas.create_polygon(cx - 18, 100, cx + 18, 100, cx + 8, 138, cx - 8, 138, fill="#8a939c", outline="")
    canvas.create_polygon(cx - 8, 138, cx + 8, 138, cx + 3, 150, cx - 3, 150, fill="#c2c9cf", outline="")
    canvas.create_line(cx, 152, cx, height - 190, fill="#ffd27a", width=3, dash=(4, 6))
    base = height - 60
    bead_w, bead_h, gap = 60, 30, 4
    col = 0
    x = 18
    while x < width:
        raised = col % 2 == 1
        for row in range(3):
            y = base - row * (bead_h + gap) - (17 if raised else 0)
            _capsule(canvas, x, y, bead_w, bead_h, AMBER if raised else BLUE)
        x += bead_w + gap
        col += 1
    _capsule(canvas, cx - 30, height - 200, 60, 30, "#ffd27a")
    canvas.create_text(18, height - 18, text="Z +0.0", fill=FAINT, anchor="w", font=("TkFixedFont", 10))
    canvas.create_text(width - 18, height - 18, text="Z + half a layer", fill=AMBER, anchor="e",
                       font=("TkFixedFont", 10))


def show_splash(root):
    """The one-time thank-you screen. Returns the window (it is modal)."""
    import tkinter as tk

    win = tk.Toplevel(root)
    win.title(lock.SPLASH_TITLE)
    win.configure(bg="#e6e3dc")
    win.resizable(False, False)
    win.transient(root)
    if not lock.ADDMAN_APPROVED:
        tk.Label(win, text=lock.PROPOSAL_NOTE, bg=INK, fg="#f4f2ec", anchor="w", padx=14, pady=6,
                 font=("TkDefaultFont", 9, "bold")).pack(fill="x")
    card = tk.Frame(win, bg="#faf9f6", highlightthickness=1, highlightbackground="#cfcbc2")
    card.pack(padx=16, pady=16)
    art = tk.Canvas(card, width=330, height=570, highlightthickness=0, bd=0)
    art.pack(side="left")
    draw_art(art, 330, 570)
    side = tk.Frame(card, bg="#faf9f6", width=500, height=570)
    side.pack(side="left", fill="both")
    side.pack_propagate(False)
    logo = None
    if os.path.isfile(LOGO):
        try:
            logo = tk.PhotoImage(file=LOGO)
            factor = max(1, (logo.width() + 239) // 240, (logo.height() + 79) // 80)
            if factor > 1:
                logo = logo.subsample(factor)
        except Exception:
            logo = None
    if logo is not None:
        lab = tk.Label(side, image=logo, bg="#faf9f6", anchor="w")
        lab.image = logo
        lab.pack(anchor="w", padx=28, pady=(26, 8))
    else:
        box = tk.Canvas(side, width=220, height=66, bg="#faf9f6", highlightthickness=0)
        box.create_rectangle(2, 2, 218, 64, outline="#9a958b", dash=(6, 4), width=2)
        box.create_text(110, 33, text="ADDMAN logo\n(supplied by ADDMAN)", fill=MUTED, justify="center",
                        font=("TkDefaultFont", 10, "bold"))
        box.pack(anchor="w", padx=28, pady=(26, 8))
    tk.Label(side, text=lock.SPLASH_TITLE, bg="#faf9f6", fg=INK, anchor="w", justify="left",
             wraplength=440, font=("TkDefaultFont", 18, "bold")).pack(fill="x", padx=28, pady=(6, 10))
    for para in lock.SPLASH_PARAGRAPHS:
        tk.Label(side, text=para, bg="#faf9f6", fg="#3a3d40", anchor="w", justify="left", wraplength=440,
                 font=("TkDefaultFont", 11)).pack(fill="x", padx=28, pady=(0, 10))
    tk.Label(side, text=lock.SPLASH_SMALL, bg="#faf9f6", fg=MUTED, anchor="w", justify="left",
             wraplength=440, font=("TkDefaultFont", 9)).pack(fill="x", padx=28)
    bottom = tk.Frame(side, bg="#faf9f6")
    bottom.pack(side="bottom", fill="x", padx=28, pady=(0, 22))

    def thanks():
        lock.mark_splash_seen()
        win.grab_release()
        win.destroy()

    tk.Button(bottom, text=lock.SPLASH_BUTTON, command=thanks, bg=TEAL, fg="white",
              activebackground="#095858", activeforeground="white", relief="flat", bd=0,
              padx=56, pady=12, font=("TkDefaultFont", 20, "bold"), cursor="hand2").pack(anchor="w")
    tk.Label(bottom, text="Shown once. Read it again with 'Patent notice' in the Shift-LoK box.",
             bg="#faf9f6", fg=MUTED, anchor="w", font=("TkDefaultFont", 9)).pack(anchor="w", pady=(8, 0))
    win.protocol("WM_DELETE_WINDOW", thanks)
    win.bind("<Return>", lambda _e: thanks())
    win.update_idletasks()
    try:
        x = root.winfo_rootx() + max(0, (root.winfo_width() - win.winfo_width()) // 2)
        y = root.winfo_rooty() + max(0, (root.winfo_height() - win.winfo_height()) // 3)
        win.geometry("+%d+%d" % (x, y))
        win.grab_set()
    except Exception:
        pass
    win.focus_set()
    return win


def run_gui(screenshot=None):
    import tkinter as tk
    from tkinter import ttk

    try:                      # optional crash-code plug-in, see the README
        import errcode
        errcode.install(app=APP_NAME)
    except Exception:
        pass

    root = tk.Tk()
    root.title(TITLE)
    try:
        icon = tk.PhotoImage(file=os.path.join(HERE, "icons", "lokwalls-64.png"))
        root.iconphoto(True, icon)
    except Exception:
        pass
    root.minsize(900, 760)
    root.geometry("940x860")
    pad = {"padx": 12, "pady": 4}

    tk.Label(root, text="WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN", bg="#fab219",
             fg="#0b0b0b", font=("TkDefaultFont", 10, "bold"), pady=6).pack(fill="x")
    head = tk.Frame(root)
    head.pack(fill="x", padx=12, pady=(10, 0))
    tk.Label(head, text=APP_NAME, font=("TkDefaultFont", 15, "bold"), anchor="w").pack(side="left")
    tk.Label(head, text="v%s • %s" % (__version__, __build_date__[:10]), fg=MUTED,
             font=("TkFixedFont", 9)).pack(side="right")
    tk.Label(root, anchor="w", justify="left", wraplength=880,
             text="Stronger walls for Cura, PrusaSlicer and OrcaSlicer: the inner walls are changed so "
                  "that they key into each other. Your slicer then does it automatically every time you "
                  "export or print.").pack(fill="x", **pad)

    targets = installer.find_targets()
    box = ttk.LabelFrame(root, text="1.  Slicers found on this computer")
    box.pack(fill="x", padx=12, pady=6)
    checks = []
    describe_labels = []
    if not targets:
        tk.Label(box, anchor="w", justify="left", wraplength=860, fg="#d03b3b",
                 text="None found. Start Cura, PrusaSlicer or OrcaSlicer once so it creates its settings, "
                      "then open this installer again.").pack(fill="x", padx=8, pady=8)
    for target in targets:
        usable = not installer.describe(target).startswith("too old")
        var = tk.BooleanVar(value=usable)
        row = tk.Frame(box)
        row.pack(fill="x", padx=6, pady=1)
        cb = ttk.Checkbutton(row, text=target.label, variable=var, width=24)
        cb.pack(side="left")
        if not usable:
            cb.state(["disabled"])
        lab = tk.Label(row, text=installer.describe(target), anchor="w", fg="#52514e")
        lab.pack(side="left")
        describe_labels.append((target, lab))
        checks.append((target, var))

    pats = ttk.LabelFrame(root, text="2.  Patterns   (settings for PrusaSlicer and OrcaSlicer; "
                                     "Cura has these in its own Walls section)")
    pats.pack(fill="x", padx=12, pady=6)
    pats.columnconfigure(0, weight=1, uniform="p")
    pats.columnconfigure(1, weight=1, uniform="p")
    flat_before, shift_before = installer.saved_settings()

    # ---- FlatLock card (always available)
    fcard = tk.Frame(pats, highlightthickness=2, highlightbackground=TEAL, padx=10, pady=8)
    fcard.grid(row=0, column=0, sticky="nsew", padx=(6, 4), pady=6)
    top = tk.Frame(fcard)
    top.pack(fill="x")
    tk.Label(top, text="FlatLock", font=("TkDefaultFont", 13, "bold")).pack(side="left")
    tk.Label(top, text="Available", fg="#0b5c5c", bg="#ddf0ee", padx=8,
             font=("TkDefaultFont", 9, "bold")).pack(side="right")
    tk.Label(fcard, anchor="w", justify="left", wraplength=400, fg="#3a3d40",
             text="Neighbouring inner walls alternate fat and thin, swapping every layer. Same layer "
                  "height, no tool path moved. Profiles: '<yours> + FlatLock'.").pack(fill="x", pady=(4, 6))
    amplitude = tk.IntVar(value=int(round(flat_before.amplitude * 100)))
    surface = tk.StringVar(value=surface_name(flat_before))
    slow_fat = tk.BooleanVar(value=flat_before.slow_fat)
    row = tk.Frame(fcard)
    row.pack(fill="x")
    tk.Label(row, text="Strength (%)", width=16, anchor="w").pack(side="left")
    ttk.Spinbox(row, from_=5, to=45, increment=5, width=5, textvariable=amplitude).pack(side="left")
    row = tk.Frame(fcard)
    row.pack(fill="x", pady=2)
    tk.Label(row, text="Surface protection", width=16, anchor="w").pack(side="left")
    for label, value in (("Balanced", "balanced"), ("Maximum", "max"), ("Off", "off")):
        ttk.Radiobutton(row, text=label, value=value, variable=surface).pack(side="left", padx=2)
    ttk.Checkbutton(fcard, text="Print fat walls slower so the hot end keeps up", variable=slow_fat).pack(
        anchor="w", pady=(2, 0))

    # ---- Shift-LoK card (locked until the code is entered)
    scard = tk.Frame(pats, padx=10, pady=8)
    normal_bg = scard.cget("bg")
    scard.grid(row=0, column=1, sticky="nsew", padx=(4, 6), pady=6)
    walls = tk.StringVar(value=shift_before.raise_walls)
    slow_thick = tk.BooleanVar(value=shift_before.slow_thick)
    wheels = [tk.StringVar(value="0") for _ in range(lock.DIGITS)]
    unlock_msg = tk.StringVar(value="")

    def build_shift_card():
        for child in scard.winfo_children():
            child.destroy()
        unlocked = lock.is_unlocked()
        bg = normal_bg if unlocked else LOCKED_BG
        scard.configure(bg=bg, highlightthickness=2,
                        highlightbackground=TEAL if unlocked else "#b9b4aa")
        top = tk.Frame(scard, bg=bg)
        top.pack(fill="x")
        tk.Label(top, text="Shift-LoK", bg=bg, fg=INK if unlocked else "#6e7277",
                 font=("TkDefaultFont", 13, "bold")).pack(side="left")
        if unlocked:
            tk.Label(top, text="Unlocked", fg="#0b5c5c", bg="#ddf0ee", padx=8,
                     font=("TkDefaultFont", 9, "bold")).pack(side="right")
            tk.Label(scard, bg=bg, anchor="w", justify="left", wraplength=400, fg="#3a3d40",
                     text="Every other inner wall half a layer higher, like brickwork. Profiles: "
                          "'<yours> + Shift-LoK'.").pack(fill="x", pady=(4, 6))
            ttk.Radiobutton(scard, text="Raise walls 1, 3, 5 ...  (default; 2 or more walls)", value="odd",
                            variable=walls).pack(anchor="w")
            ttk.Radiobutton(scard, text="Raise walls 2, 4, 6 ...  (kinder to the surface; 3 or more walls)",
                            value="even", variable=walls).pack(anchor="w")
            ttk.Checkbutton(scard, text="Print the thick first bead slower (recommended)",
                            variable=slow_thick).pack(anchor="w", pady=(2, 4))
            ttk.Button(scard, text="Patent notice", command=lambda: show_splash(root)).pack(anchor="w")
            return
        tk.Label(top, text="Locked", fg="#7a4900", bg="#fbebcb", padx=8,
                 font=("TkDefaultFont", 9, "bold")).pack(side="right")
        tk.Label(scard, text=lock.LOCKED_TEXT, bg=bg, fg=MUTED, anchor="w", justify="left",
                 wraplength=400).pack(fill="x", pady=(4, 6))
        tk.Label(scard, text=lock.CODE_TEXT, bg=bg, fg=MUTED, anchor="w", justify="left",
                 wraplength=400, font=("TkDefaultFont", 9)).pack(fill="x")
        row = tk.Frame(scard, bg=bg)
        row.pack(fill="x", pady=6)
        dial = tk.Frame(row, bg=INK, padx=6, pady=6)
        dial.pack(side="left")
        spins = []
        for i, var in enumerate(wheels):
            sp = tk.Spinbox(dial, from_=0, to=9, wrap=True, width=2, textvariable=var, state="readonly",
                            justify="center", font=("TkFixedFont", 18, "bold"), readonlybackground="#f4f2ec",
                            fg=INK, buttonbackground="#2c2f33", relief="flat")
            sp.pack(side="left", padx=2)
            spins.append(sp)

        def typed(event, i):
            if event.char and event.char in "0123456789":
                wheels[i].set(event.char)
                if i + 1 < len(spins):
                    spins[i + 1].focus_set()
                return "break"
            if event.keysym == "BackSpace" and i > 0:
                spins[i - 1].focus_set()
                return "break"
            return None

        for i, sp in enumerate(spins):
            sp.bind("<Key>", lambda e, i=i: typed(e, i))
            sp.bind("<Return>", lambda _e: do_unlock())
        ttk.Button(row, text="Unlock", command=lambda: do_unlock()).pack(side="left", padx=10)
        tk.Label(scard, textvariable=unlock_msg, bg=bg, fg="#b03030", anchor="w", justify="left",
                 wraplength=400).pack(fill="x")
        tk.Label(scard, text=lock.GET_CODE_TEXT, bg=bg, fg="#0b5c5c", anchor="w",
                 font=("TkDefaultFont", 9, "bold")).pack(fill="x")

    build_shift_card()

    # ---- PinLoK row (a separate switch, not a wall pattern)
    pcard = tk.Frame(pats, highlightthickness=2, highlightbackground=TEAL, padx=10, pady=6)
    pcard.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=6, pady=(0, 6))
    top = tk.Frame(pcard)
    top.pack(fill="x")
    tk.Label(top, text="PinLoK (pinned infill)", font=("TkDefaultFont", 13, "bold")).pack(side="left")
    tk.Label(top, text="Available, new", fg="#0b5c5c", bg="#ddf0ee", padx=8,
             font=("TkDefaultFont", 9, "bold")).pack(side="right")
    tk.Label(pcard, anchor="w", justify="left", wraplength=860, fg="#3a3d40",
             text="Every few layers, plastic is pushed down into the gaps of Grid infill so the infill holds "
                  "across layers. Adds print time. Profiles: '<yours> + PinLoK' (Grid 35 %). In Cura: "
                  "Walls > Pinned Infill.").pack(fill="x", pady=(2, 4))
    row = tk.Frame(pcard)
    row.pack(fill="x")
    tk.Label(row, text="Mode", width=16, anchor="w").pack(side="left")
    pin_mode = tk.StringVar(value=installer.saved_pin_mode())
    ttk.Combobox(row, textvariable=pin_mode, values=installer.PIN_MODES, state="readonly",
                 width=12).pack(side="left")
    tk.Label(row, text="potato = small quick pins for stock printers (Ender 3); performance = fast hot ends",
             fg="#555").pack(side="left", padx=8)

    agree = tk.BooleanVar(value=False)
    warn = ttk.LabelFrame(root, text="3.  Please read")
    warn.pack(fill="x", padx=12, pady=6)
    warn_text = tk.Label(warn, anchor="w", justify="left", wraplength=880)
    warn_text.pack(fill="x", padx=8, pady=(6, 2))
    ttk.Checkbutton(warn, text="I understand", variable=agree,
                    command=lambda: refresh()).pack(anchor="w", padx=8, pady=(0, 6))

    buttons = tk.Frame(root)
    buttons.pack(fill="x", padx=12, pady=4)
    install_btn = ttk.Button(buttons, text="Install")
    install_btn.pack(side="left")
    remove_btn = ttk.Button(buttons, text="Remove")
    remove_btn.pack(side="left", padx=8)
    check_btn = ttk.Button(buttons, text="Check")
    check_btn.pack(side="left")
    ttk.Button(buttons, text="G-code viewer\u2026", command=lambda: open_viewer()).pack(side="left", padx=8)
    ttk.Button(buttons, text="EpoxyLoK tubes\u2026", command=lambda: open_epoxy()).pack(side="left")
    ttk.Button(buttons, text="Close", command=root.destroy).pack(side="right")

    status = tk.Label(root, text=STATUS, bd=1, relief="sunken", anchor="w", padx=6)
    status.pack(side="bottom", fill="x")
    tk.Label(root, text=COPYRIGHT, anchor="w", fg="#898781", font=("TkDefaultFont", 8)).pack(
        side="bottom", fill="x", padx=12)

    out = tk.Text(root, height=6, wrap="word", state="disabled")
    out.pack(fill="both", expand=True, padx=12, pady=(4, 6))

    def open_viewer():
        """The G-code viewer is its own window; it can cut the model at any angle."""
        import subprocess
        try:
            subprocess.Popen([sys.executable, os.path.join(HERE, "view.py")], cwd=HERE)
        except OSError as exc:
            log("Could not start the viewer: %s" % exc)

    def open_epoxy():
        """EpoxyLoK for PrusaSlicer/OrcaSlicer is its own window (it needs numpy; nothing else here does).
        In Cura, EpoxyLoK is the tool-bar icon and the Extensions menu of the installed plug-in."""
        import subprocess
        try:
            subprocess.Popen([sys.executable, os.path.join(HERE, "epoxy.py")], cwd=HERE)
        except OSError as exc:
            log("Could not start EpoxyLoK: %s" % exc)

    def log(text):
        out.configure(state="normal")
        out.insert("end", text + "\n")
        out.see("end")
        out.configure(state="disabled")
        root.update_idletasks()

    def chosen():
        return [t for t, var in checks if var.get()]

    def refresh():
        text = DISCLAIMER
        if lock.is_unlocked():
            text += "\n\n" + SHIFT_DISCLAIMER
        warn_text.configure(text=text)
        for target, lab in describe_labels:
            lab.configure(text=installer.describe(target))
        if agree.get() and targets:
            install_btn.state(["!disabled"])
        else:
            install_btn.state(["disabled"])

    def do_unlock():
        code = "".join(v.get() for v in wheels)
        try:
            lock.unlock(code)
        except lock.WrongCode as exc:
            unlock_msg.set(str(exc))
            return
        count = installer.spread_unlock(targets)
        build_shift_card()
        agree.set(False)              # there is something new to read
        refresh()
        log("Shift-LoK is unlocked on this computer%s." % (
            " (and in %d installed copies)" % count if count else ""))
        log("Tick 'I understand' and press Install to add '+ Shift-LoK' profiles. Restart Cura to see "
            "Shift-LoK in its Interlocking Wall Pattern setting.")
        log("")
        if not lock.splash_seen():
            show_splash(root)

    def do_install():
        picked = chosen()
        if not picked:
            log("Tick at least one slicer first.")
            return
        try:
            flat, shift = make_settings(amplitude.get(), surface.get(), slow_fat.get(),
                                        walls.get(), slow_thick.get())
        except (ValueError, tk.TclError):
            log("FlatLock strength must be a number from 5 to 45.")
            return
        ok = installer.install(picked, flat, shift, log, pin_mode=pin_mode.get())
        log("Done. Close and reopen your slicer to see the changes." if ok else "Nothing was installed.")
        log("")
        do_check()

    def do_remove():
        picked = chosen()
        if not picked:
            log("Tick at least one slicer first.")
            return
        installer.uninstall(picked, log)
        log("")

    def do_check():
        # what is really there now, read from disk and from the slicers' own logs
        log("Shift-LoK: %s" % ("unlocked" if lock.is_unlocked() else "locked"))
        for target, _var in checks:
            log("%s: %s" % (target.label, installer.status(target)))
        log("")

    install_btn.configure(command=do_install)
    remove_btn.configure(command=do_remove)
    check_btn.configure(command=do_check)
    refresh()
    log("Ready. Tick 'I understand' under 'Please read', then press Install.")
    if screenshot:
        _screenshot_mode(root, screenshot, show_splash)
    root.mainloop()
    return 0


def _screenshot_mode(root, what, splash):
    """Developer aid (--screenshot main|splash): open a given state for a picture."""
    if what == "splash":
        root.after(400, lambda: splash(root))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Install FlatLock and Shift-LoK into Cura, PrusaSlicer "
                                                 "and OrcaSlicer.")
    parser.add_argument("--cli", action="store_true", help="use the terminal instead of a window")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation (terminal mode)")
    parser.add_argument("--uninstall", action="store_true", help="remove FlatLock + Shift-LoK again")
    parser.add_argument("--check", action="store_true",
                        help="only say what is installed now and whether the slicers have loaded it")
    parser.add_argument("--unlock", metavar="CODE", help="unlock Shift-LoK with the five-digit code")
    parser.add_argument("--only", help="comma-separated: cura,prusa,orca")
    parser.add_argument("--amplitude", type=float, default=None, help="FlatLock strength in percent (default 25)")
    parser.add_argument("--surface", choices=sorted(fl.SURFACE_PRESETS), default=None,
                        help="FlatLock surface protection (default balanced)")
    parser.add_argument("--no-slow-fat", action="store_true", help="FlatLock: do not slow down fat walls")
    parser.add_argument("--walls", choices=sl.WALL_CHOICES, default=None,
                        help="Shift-LoK: which inner walls to raise: odd = 1, 3, 5.. (default), even = 2, 4, 6..")
    parser.add_argument("--pin-mode", choices=("potato", "balanced", "performance"), default=None,
                        help="PinLoK mode for PrusaSlicer/OrcaSlicer: potato (default, stock printers), "
                             "balanced or performance")
    parser.add_argument("--no-slow-thick", action="store_true",
                        help="Shift-LoK: do not slow down the thick first beads")
    parser.add_argument("--screenshot", choices=("main", "splash"), help=argparse.SUPPRESS)
    parser.add_argument("--version", action="version",
                        version="%s %s (Built %s) WORK IN PROGRESS" % (APP_NAME, __version__, __build_date__))
    args = parser.parse_args(argv)
    if args.cli or args.uninstall or args.yes or args.check or args.unlock is not None:
        return run_cli(args)
    try:
        return run_gui(args.screenshot)
    except Exception as exc:              # no tkinter or no display: fall back to the terminal
        print("Could not open a window (%s). Using the terminal instead.\n" % (exc,))
        return run_cli(args)


if __name__ == "__main__":
    sys.exit(main())
