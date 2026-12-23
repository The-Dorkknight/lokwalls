#!/usr/bin/env python3
# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN. Not yet proven on a real printer.
"""LoK Walls installer: FlatLock, PinLoK and EpoxyLoK for Cura, PrusaSlicer and OrcaSlicer.

Double-click (or run `python3 install.py`) to open the window.
No window available?  `python3 install.py --cli --yes`  does the same from a terminal.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flatlock import engine as fl  # noqa: E402
from lokwalls import APP_NAME, __build_date__, __version__, installer  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = "%s %s (Built %s) - WORK IN PROGRESS" % (APP_NAME, __version__, __build_date__)
STATUS = "v%s • %s • work in progress" % (__version__, __build_date__)
DISCLAIMER = ("FlatLock and PinLoK are experimental. They change the G-code your slicer makes "
              "(FlatLock: how much plastic goes into each inner wall; PinLoK: adds stops that push "
              "plastic down into the gaps of the infill) and have not been proven on a real printer yet. "
              "EpoxyLoK only leaves holes in the part. Every strength figure comes from a computer model, "
              "not a test. Watch your first prints. No warranty.")
COPYRIGHT = ("Copyright Matthew Armstrong (https://github.com/The-Dorkknight). "
             "PolyForm Noncommercial License 1.0.0.")


def make_settings(amplitude=None, surface=None, slow_fat=None):
    """Earlier FlatLock settings (from an earlier install), with what was chosen now on top."""
    flat = installer.saved_settings()
    if amplitude is not None:
        flat.amplitude = float(amplitude) / 100.0
    if surface is not None:
        flat.first_wall_scale = fl.SURFACE_PRESETS[surface]
    if slow_fat is not None:
        flat.slow_fat = bool(slow_fat)
    return flat.validate()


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
        if not args.yes and not ask("Remove LoK Walls from these? [y/N] "):
            return 1
        installer.uninstall(targets, print)
        return 0
    print(DISCLAIMER)
    if not args.yes and not ask("Install? [y/N] "):
        return 1
    flat = make_settings(args.amplitude, args.surface, False if args.no_slow_fat else None)
    ok = installer.install(targets, flat, print, pin_mode=args.pin_mode)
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
TEAL = "#0b6e6e"


def run_gui():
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
             text="Experiments in holding 3D prints together across their layers, for Cura, PrusaSlicer "
                  "and OrcaSlicer. Install once; your slicer then does it every time you export or "
                  "print.").pack(fill="x", **pad)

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
    flat_before = installer.saved_settings()

    def card(col, colspan, title, badge, text):
        c = tk.Frame(pats, highlightthickness=2, highlightbackground=TEAL, padx=10, pady=8)
        c.grid(row=col[0], column=col[1], columnspan=colspan, sticky="nsew", padx=6, pady=(6, 0) if col[0] == 0 else 6)
        top = tk.Frame(c)
        top.pack(fill="x")
        tk.Label(top, text=title, font=("TkDefaultFont", 13, "bold")).pack(side="left")
        tk.Label(top, text=badge, fg="#0b5c5c", bg="#ddf0ee", padx=8,
                 font=("TkDefaultFont", 9, "bold")).pack(side="right")
        tk.Label(c, anchor="w", justify="left", wraplength=400 if colspan == 1 else 860, fg="#3a3d40",
                 text=text).pack(fill="x", pady=(4, 6))
        return c

    # ---- FlatLock
    fcard = card((0, 0), 1, "FlatLock", "Available",
                 "Neighbouring inner walls alternate fat and thin, swapping every layer. Same layer "
                 "height, no tool path moved. Profiles: '<yours> + FlatLock'.")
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

    # ---- PinLoK
    pcard = card((0, 1), 1, "PinLoK (pinned infill)", "Available",
                 "Every few layers, plastic is pushed down into the gaps of Grid infill so the infill holds "
                 "across layers. Adds print time. Profiles: '<yours> + PinLoK' (Grid 35 %). In Cura: "
                 "Walls > Pinned Infill.")
    row = tk.Frame(pcard)
    row.pack(fill="x")
    tk.Label(row, text="Mode", width=16, anchor="w").pack(side="left")
    pin_mode = tk.StringVar(value=installer.saved_pin_mode())
    ttk.Combobox(row, textvariable=pin_mode, values=installer.PIN_MODES, state="readonly",
                 width=12).pack(side="left")
    tk.Label(pcard, text="potato = small quick pins for stock printers (Ender 3);\nperformance = fast hot ends",
             fg="#555", justify="left", anchor="w").pack(fill="x", pady=(4, 0))

    # ---- EpoxyLoK
    ecard = card((1, 0), 2, "EpoxyLoK (tubes to fill with epoxy)", "Available, new",
                 "Upright holes left in the part, filled with epoxy or M3 rod after printing, so it can "
                 "hold together after a layer cracks. In Cura: its own tool-bar icon once a model is "
                 "loaded. For PrusaSlicer and OrcaSlicer: the window below writes ready-made project "
                 "files (needs numpy). US users: read PATENTS.md first.")
    ttk.Button(ecard, text="EpoxyLoK tubes window\u2026", command=lambda: open_epoxy()).pack(anchor="w")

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
        warn_text.configure(text=DISCLAIMER)
        for target, lab in describe_labels:
            lab.configure(text=installer.describe(target))
        if agree.get() and targets:
            install_btn.state(["!disabled"])
        else:
            install_btn.state(["disabled"])

    def do_install():
        picked = chosen()
        if not picked:
            log("Tick at least one slicer first.")
            return
        try:
            flat = make_settings(amplitude.get(), surface.get(), slow_fat.get())
        except (ValueError, tk.TclError):
            log("FlatLock strength must be a number from 5 to 45.")
            return
        ok = installer.install(picked, flat, log, pin_mode=pin_mode.get())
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
        for target, _var in checks:
            log("%s: %s" % (target.label, installer.status(target)))
        log("")

    install_btn.configure(command=do_install)
    remove_btn.configure(command=do_remove)
    check_btn.configure(command=do_check)
    refresh()
    log("Ready. Tick 'I understand' under 'Please read', then press Install.")
    root.mainloop()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Install LoK Walls (FlatLock, PinLoK, EpoxyLoK) into Cura, "
                                                 "PrusaSlicer and OrcaSlicer.")
    parser.add_argument("--cli", action="store_true", help="use the terminal instead of a window")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation (terminal mode)")
    parser.add_argument("--uninstall", action="store_true", help="remove LoK Walls again")
    parser.add_argument("--check", action="store_true",
                        help="only say what is installed now and whether the slicers have loaded it")
    parser.add_argument("--only", help="comma-separated: cura,prusa,orca")
    parser.add_argument("--amplitude", type=float, default=None, help="FlatLock strength in percent (default 25)")
    parser.add_argument("--surface", choices=sorted(fl.SURFACE_PRESETS), default=None,
                        help="FlatLock surface protection (default balanced)")
    parser.add_argument("--no-slow-fat", action="store_true", help="FlatLock: do not slow down fat walls")
    parser.add_argument("--pin-mode", choices=("potato", "balanced", "performance"), default=None,
                        help="PinLoK mode for PrusaSlicer/OrcaSlicer: potato (default, stock printers), "
                             "balanced or performance")
    parser.add_argument("--version", action="version",
                        version="%s %s (Built %s) WORK IN PROGRESS" % (APP_NAME, __version__, __build_date__))
    args = parser.parse_args(argv)
    if args.cli or args.uninstall or args.yes or args.check:
        return run_cli(args)
    try:
        return run_gui()
    except Exception as exc:              # no tkinter or no display: fall back to the terminal
        print("Could not open a window (%s). Using the terminal instead.\n" % (exc,))
        return run_cli(args)


if __name__ == "__main__":
    sys.exit(main())
