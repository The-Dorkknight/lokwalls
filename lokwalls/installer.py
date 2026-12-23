# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN.
"""Finds Cura, PrusaSlicer and OrcaSlicer on this computer and wires FlatLock and
Shift-LoK into them.

* Cura: copies one plug-in (LoKWalls) into each Cura 5.x it finds. It adds an
  "Interlocking Wall Pattern" setting to the Walls section.
* PrusaSlicer / OrcaSlicer: copies the engines to ~/.lokwalls and makes
  "<profile> + FlatLock" copies of your print profiles that already contain the
  post-processing line. "<profile> + Shift-LoK" copies are only made once
  Shift-LoK has been unlocked. Your own profiles are never edited.

Everything here only touches files inside the slicers' per-user settings
folders and ~/.lokwalls. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from collections import OrderedDict

from flatlock import engine as fl_engine
from shiftlok import engine as sl_engine

from . import __version__, lock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLUGIN_NAME = "LoKWalls"
PLUGIN_SRC = os.path.join(ROOT, "cura_plugin", PLUGIN_NAME)

# What goes into the engine folder (~/.lokwalls) and into the Cura plug-in:
# (source file, name of the copy)
ENGINE_FILES = (
    (os.path.join(HERE, "run.py"), "lokwalls.py"),
    (os.path.join(ROOT, "flatlock", "engine.py"), "flatlock_engine.py"),
    (os.path.join(ROOT, "shiftlok", "engine.py"), "shiftlok_engine.py"),
    (os.path.join(HERE, "lock.py"), "lokwalls_lock.py"),
    (os.path.join(ROOT, "pinlok", "engine.py"), "pinlok_engine.py"),
)
PLUGIN_FILES = ("__init__.py", "LoKWallsPlugin.py", "plugin.json",
                # EpoxyLoK: its control panel, tool-bar icon and the small panel beside the icon
                "EpoxyLoKPart.py", "ControlPanel.py", "ControlPanel.qml", "ToolButtonPanel.qml", "epoxylok.svg")
# Cura's own package installer puts a plug-in at plugins/<id>/<id>/ and records it in
# packages.json; that record is what Marketplace > Manage lists. We do the same.
PLUGIN_COPIES = ENGINE_FILES[1:] + tuple(      # the plug-in needs the engines and the lock,
    (os.path.join(ROOT, "epoxylok", n), os.path.join("epoxylok", n))   # and the EpoxyLoK engine
    for n in ("__init__.py", "engine.py", "cura_adapter.py"))

# Every post-processing line we write contains this word; nothing else is ever touched.
MARK = "lokwalls"
# The separate FlatLock and Shift-LoK apps (older, standalone). Profiles that call them
# are not copied: one wall pattern per file.
FOREIGN = ("flatlock", "shiftlok")


class Pattern(object):
    def __init__(self, key, name, suffix, min_walls, why, prusa=None, orca=None):
        self.key = key              # "flat", "shift" or "pins": what --pattern says
        self.name = name
        self.suffix = suffix
        self.min_walls = min_walls
        self.why = why
        self.prusa = prusa or {}    # settings a new PrusaSlicer copy gets
        self.orca = orca or {}      # settings a new OrcaSlicer copy gets

    def __repr__(self):
        return "<Pattern %s>" % self.key


FLAT = Pattern("flat", "FlatLock", " + FlatLock", 4,
               "so that FlatLock has inner walls to work with")
SHIFT = Pattern("shift", "Shift-LoK", " + Shift-LoK", 3,
                "so that a raised wall has a flat wall on both sides")
PINS = Pattern("pins", "PinLoK", " + PinLoK", 1,
               "so the infill leaves gaps the pins can fill",
               prusa={"fill_pattern": "grid", "fill_density": "35%"},
               orca={"sparse_infill_pattern": "grid", "sparse_infill_density": "35%"})
PATTERNS = (FLAT, SHIFT, PINS)
SUFFIXES = tuple(p.suffix for p in PATTERNS)

FLAT_INI = """# FlatLock settings for PrusaSlicer and OrcaSlicer ('+ FlatLock' profiles).
# (Cura has its own settings in the Walls section.)
# Run the installer again to change these, or edit this file: it is read every time you export.

# on / off switch for FlatLock
enabled = {enabled}

# How fat and thin the inner walls get, in percent. 25 = fat walls 125% flow, thin walls 75%.
amplitude = {amplitude}

# How gently to treat the inner wall that touches the outer wall:
#   balanced = half strength (default), max = leave it alone (needs 4+ walls), off = full strength
surface_protection = {surface}

# Print fat walls slower so the hot end is never asked for more plastic per second.
slow_fat_beads = {slow}

# First layer that may be changed.
start_layer = {start}
"""

SHIFT_INI = """# Shift-LoK settings for PrusaSlicer and OrcaSlicer ('+ Shift-LoK' profiles).
# (Cura has its own settings in the Walls section.)
# Run the installer again to change these, or edit this file: it is read every time you export.

# on / off switch for Shift-LoK
enabled = {enabled}

# Which inner walls are printed half a layer higher, counting inwards from the outer wall:
#   odd  = walls 1, 3, 5 ...  (default; works with 2 or more walls)
#   even = walls 2, 4, 6 ...  (the wall behind the surface stays flat; needs 3 or more walls)
raised_walls = {walls}

# Print the thick first bead of each raised wall slower so the hot end keeps up.
slow_thick_beads = {slow}

# First layer that may be changed.
start_layer = {start}
"""

PIN_INI = """# PinLoK settings for PrusaSlicer and OrcaSlicer ('+ PinLoK' profiles).
# (Cura has its own PinLoK settings in the Walls section.) Read every time you export.

# potato      = small quick pins every 2 layers, pushed at 3 mm3/s (stock Ender 3 and the like)
# balanced    = bigger pins every 4 layers, 3 mm3/s
# performance = bigger pins every 4 layers, pushed at 8 mm3/s (fast hot ends)
mode = potato

# Single settings can be overridden below the mode, for example:
# flow_rate = 4
# every = 3

# Experimental: where the pins go. all = every suitable infill gap (default); rim = only gaps
# within zone_width mm of a wall; corners = only near corners of the outline. Fewer pins use less
# plastic and time, but in the strength model the gain shrinks at least as fast (see HOW_PINLOK_WORKS.md).
# zone = rim
# zone_width = 5
"""

README = """FlatLock + Shift-LoK {version} - installed {when}

lokwalls.py          the program PrusaSlicer / OrcaSlicer run on every export
                     ("--pattern flat" = FlatLock, "--pattern shift" = Shift-LoK)
flatlock_engine.py   FlatLock
shiftlok_engine.py   Shift-LoK (only runs once it has been unlocked)
lokwalls_lock.py     the Shift-LoK lock
pinlok_engine.py     PinLoK pinned infill ("--pattern pins")
pinlok.ini           PinLoK settings: potato / balanced / performance (plain text, safe to edit)
flatlock.ini         FlatLock settings (plain text, safe to edit)
shiftlok.ini         Shift-LoK settings (plain text, safe to edit)
unlock.json          only there once Shift-LoK has been unlocked
flatlock.log         one line per export saying what was done
shiftlok.log         the same for Shift-LoK
pinlok.log           the same for PinLoK

Run the installer again and press Remove to uninstall.
https://github.com/The-Dorkknight/lokwalls
"""


class Target(object):
    """One slicer installation that was found."""

    def __init__(self, kind, label, path, flatpak=False):
        self.kind = kind          # "cura", "prusa" or "orca"
        self.label = label
        self.path = path
        self.flatpak = flatpak

    def __repr__(self):
        return "<%s %s>" % (self.label, self.path)


# --------------------------------------------------------------------------
# Finding things
# --------------------------------------------------------------------------

def _home(env):
    return env.get("LOKWALLS_FAKE_HOME") or os.path.expanduser("~")


def data_dir(env=None):
    return lock.data_dir(env)


def _roots(env, platform, linux_kind):
    """Per-user settings roots: [(folder, is_flatpak)]."""
    home = _home(env)
    if platform.startswith("win"):
        appdata = env.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        return [(appdata, False)]
    if platform == "darwin":
        return [(os.path.join(home, "Library", "Application Support"), False)]
    if linux_kind == "data":
        base = env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
        sub = "data"
    else:
        base = env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
        sub = "config"
    roots = [(base, False)]
    var_app = os.path.join(home, ".var", "app")
    if os.path.isdir(var_app):
        for app_id in sorted(os.listdir(var_app)):
            roots.append((os.path.join(var_app, app_id, sub), True))
    return roots


def find_targets(env=None, platform=None):
    env = os.environ if env is None else env
    platform = platform or sys.platform
    found = []
    seen = set()

    def add(target):
        real = os.path.realpath(target.path)
        if real not in seen:
            seen.add(real)
            found.append(target)

    for root, flatpak in _roots(env, platform, "data"):
        cura = os.path.join(root, "cura")
        if os.path.isdir(cura):
            for version in sorted(os.listdir(cura), key=_version_key):
                if re.match(r"^\d+\.\d+$", version) and os.path.isdir(os.path.join(cura, version)):
                    label = "Cura %s%s" % (version, " (Flatpak)" if flatpak else "")
                    add(Target("cura", label, os.path.join(cura, version), flatpak))
    for root, flatpak in _roots(env, platform, "config"):
        for name in ("PrusaSlicer", "PrusaSlicer-alpha", "PrusaSlicer-beta"):
            path = os.path.join(root, name)
            if os.path.isdir(path) and (os.path.isdir(os.path.join(path, "print"))
                                        or os.path.isfile(os.path.join(path, "PrusaSlicer.ini"))):
                add(Target("prusa", name + (" (Flatpak)" if flatpak else ""), path, flatpak))
        for name in ("OrcaSlicer",):
            path = os.path.join(root, name)
            if os.path.isdir(path) and (os.path.isdir(os.path.join(path, "user"))
                                        or os.path.isfile(os.path.join(path, "OrcaSlicer.conf"))):
                add(Target("orca", name + (" (Flatpak)" if flatpak else ""), path, flatpak))
    return found


def _version_key(text):
    try:
        return tuple(int(p) for p in text.split("."))
    except ValueError:
        return (0,)


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

def _start(path, loader):
    try:
        return loader(path).start_layer if os.path.isfile(path) else 2   # keep a hand-edited value
    except Exception:
        return 2


def write_flat_ini(folder, settings):
    path = os.path.join(folder, "flatlock.ini")
    surface = "balanced"
    for name, value in fl_engine.SURFACE_PRESETS.items():
        if abs(value - settings.first_wall_scale) < 1e-6:
            surface = name
    text = FLAT_INI.format(enabled="yes" if settings.enabled else "no",
                           amplitude=int(round(settings.amplitude * 100)), surface=surface,
                           slow="yes" if settings.slow_fat else "no",
                           start=_start(path, fl_engine.load_settings))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def write_shift_ini(folder, settings):
    path = os.path.join(folder, "shiftlok.ini")
    text = SHIFT_INI.format(enabled="yes" if settings.enabled else "no", walls=settings.raise_walls,
                            slow="yes" if settings.slow_thick else "no",
                            start=_start(path, sl_engine.load_settings))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def saved_settings(env=None):
    """(FlatLock settings, Shift-LoK settings) from an earlier install, or the defaults."""
    folder = data_dir(env)
    out = []
    for name, eng in (("flatlock.ini", fl_engine), ("shiftlok.ini", sl_engine)):
        path = os.path.join(folder, name)
        try:
            out.append(eng.load_settings(path) if os.path.isfile(path) else eng.Settings())
        except Exception:
            out.append(eng.Settings())
    return tuple(out)


def saved_pin_mode(env=None):
    """The PinLoK mode in pinlok.ini from an earlier install, or potato."""
    path = os.path.join(data_dir(env), "pinlok.ini")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for raw in fh:
                line = raw.split("#", 1)[0].strip()
                if line.startswith("mode") and "=" in line:
                    value = line.split("=", 1)[1].strip().lower()
                    if value in PIN_MODES:
                        return value
    except OSError:
        pass
    return "potato"


# --------------------------------------------------------------------------
# The engine copy that PrusaSlicer and OrcaSlicer call
# --------------------------------------------------------------------------

def icon_fault(folder):
    """Cura crashes at start if an icon's root <svg> tag has a fill= (Cura adds its own).
    Returns a reason, or "" when every SVG in `folder` is safe."""
    import re
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith(".svg"):
            with open(os.path.join(folder, name), "r", encoding="utf-8", errors="replace") as fh:
                m = re.search(r"<svg\b[^>]*>", fh.read())
            if m and re.search(r"\sfill\s*=", m.group(0)):
                return ("the icon %s has fill= on its root <svg> tag, which makes Cura crash while it "
                        "starts" % name)
    return ""


def _copy_checked(pairs):
    """Copy (source, destination) pairs and read every copy back. Returns the names
    of copies that do not match their source."""
    bad = []
    for src, dest in pairs:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(src, dest)
    for src, dest in pairs:
        with open(src, "rb") as a, open(dest, "rb") as b:
            if a.read() != b.read():
                bad.append(os.path.basename(dest))
    return bad


def install_engine(folder, flat_settings, shift_settings, env=None, pin_mode=None):
    """Copy the runner, both engines, the lock and the settings into `folder`.
    Returns the runner's path."""
    os.makedirs(folder, exist_ok=True)
    bad = _copy_checked([(src, os.path.join(folder, name)) for src, name in ENGINE_FILES])
    if bad:
        raise IOError("%s was not copied correctly" % ", ".join(bad))
    write_flat_ini(folder, flat_settings)
    write_shift_ini(folder, shift_settings)
    pin_ini = os.path.join(folder, "pinlok.ini")
    if pin_mode or not os.path.isfile(pin_ini):     # only rewritten when a mode was chosen
        with open(pin_ini, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(PIN_INI.replace("mode = potato", "mode = %s" % (pin_mode or "potato")))
    if os.path.abspath(folder) != os.path.abspath(data_dir(env)):
        lock.copy_state(folder, env)            # a Flatpak slicer cannot see ~/.lokwalls
    with open(os.path.join(folder, "lokwalls-readme.txt"), "w", encoding="utf-8") as fh:
        fh.write(README.format(version=__version__, when=time.strftime("%Y-%m-%d %H:%M")))
    return os.path.join(folder, "lokwalls.py")


def command_for(python, script, pattern):
    """The post-processing line. Both paths are quoted so spaces are safe."""
    return '"%s" "%s" --pattern %s' % (python, script, pattern.key)


def engine_location(target, env=None):
    """(folder for the engines, python to call) for one slicer."""
    env = os.environ if env is None else env
    if target.flatpak:
        # A Flatpak slicer cannot see ~/.lokwalls or the system Python, but it can
        # always see its own settings folder and the Python inside its runtime.
        return os.path.join(target.path, "lokwalls"), "python3"
    return data_dir(env), env.get("LOKWALLS_PYTHON") or sys.executable


def pattern_of(command):
    """Which of our patterns a post-processing line runs (None if it is not ours)."""
    text = str(command).lower()
    if MARK not in text:
        return None
    for pattern in PATTERNS:
        if re.search(r"--pattern[ =]%s\b" % pattern.key, text):
            return pattern
    return None


def _foreign(command):
    text = str(command).lower()
    return MARK not in text and any(word in text for word in FOREIGN)


# --------------------------------------------------------------------------
# Cura
# --------------------------------------------------------------------------

def plugin_dir(target):
    """Where Cura keeps the plug-in: plugins/LoKWalls/LoKWalls (its own package layout)."""
    return os.path.join(target.path, "plugins", PLUGIN_NAME, PLUGIN_NAME)


def _package_info(sdk):
    return OrderedDict([
        ("package_id", PLUGIN_NAME),
        ("package_type", "plugin"),
        ("display_name", "FlatLock + Shift-LoK"),
        ("description", "Interlocking inner walls: FlatLock (fat and thin walls) and Shift-LoK "
                        "(half-layer staggered walls, locked until ADDMAN gives permission)."),
        ("package_version", __version__.split("-")[0]),
        ("sdk_version", sdk),
        ("website", "https://github.com/The-Dorkknight/lokwalls"),
        ("author", OrderedDict([("author_id", "The-Dorkknight"), ("display_name", "Matthew Armstrong"),
                                ("website", "https://github.com/The-Dorkknight")])),
        ("is_installed", True),
    ])


def _packages_path(target):
    return os.path.join(target.path, "packages.json")


def _read_packages(target):
    """packages.json as a dict (None if it is there but cannot be read)."""
    path = _packages_path(target)
    if not os.path.isfile(path):
        return OrderedDict([("version", 1)])
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh, object_pairs_hook=OrderedDict)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _ours_only(path):
    """True if packages.json holds nothing but our own entry (so we made it, and need no copy)."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict) or set((data.get("installed") or {}).keys()) != {PLUGIN_NAME}:
        return False
    return not data.get("to_remove") and not data.get("to_install") and \
        set(data.keys()) <= {"version", "installed", "to_remove", "to_install"}


def _write_packages(target, data):
    path = _packages_path(target)
    if os.path.isfile(path) and not os.path.isfile(path + ".bak") and not _ours_only(path):
        shutil.copyfile(path, path + ".bak")          # one safety copy of what Cura wrote
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, sort_keys=True, indent=4)
    os.replace(tmp, path)


def _plugin_sdk(folder):
    try:
        with open(os.path.join(folder, "plugin.json"), "r", encoding="utf-8") as fh:
            return str(json.load(fh).get("supported_sdk_versions", ["8.0.0"])[0])
    except (OSError, ValueError, IndexError):
        return "8.0.0"


def register_cura(target):
    """Record the plug-in in Cura's packages.json. Returns True/False."""
    data = _read_packages(target)
    if data is None:
        return False                     # a file Cura could not read either: leave it alone
    installed = data.setdefault("installed", OrderedDict())
    installed[PLUGIN_NAME] = OrderedDict([("package_info", _package_info(_plugin_sdk(plugin_dir(target))))])
    # a stale "remove it at next start" or "install it at next start" would undo or replace our copy
    data["to_remove"] = [i for i in (data.get("to_remove") or []) if i != PLUGIN_NAME]
    to_install = data.get("to_install")
    if isinstance(to_install, dict):
        to_install.pop(PLUGIN_NAME, None)
    data.setdefault("version", 1)
    _write_packages(target, data)
    return True


def unregister_cura(target):
    data = _read_packages(target)
    if not data or PLUGIN_NAME not in (data.get("installed") or {}):
        return False
    del data["installed"][PLUGIN_NAME]
    path = _packages_path(target)
    empty = (not data["installed"] and not data.get("to_remove") and not data.get("to_install")
             and set(data.keys()) <= {"version", "installed", "to_remove", "to_install"})
    if empty and not os.path.isfile(path + ".bak"):
        os.remove(path)                  # we made this file; leave no trace
    else:
        _write_packages(target, data)
    return True


def registered(target):
    data = _read_packages(target) or {}
    info = (data.get("installed") or {}).get(PLUGIN_NAME, {}).get("package_info", {})
    return info.get("package_id") == PLUGIN_NAME and info.get("package_type") == "plugin"


def install_cura(target, log, env=None):
    version = _version_key(os.path.basename(target.path))
    if version < (5, 0):
        log("%s: skipped, the plug-in needs Cura 5.0 or newer." % target.label)
        return False
    bad_icon = icon_fault(PLUGIN_SRC)
    if bad_icon:
        log("%s: NOT installed - %s. Nothing was written." % (target.label, bad_icon))
        return False
    top = os.path.join(target.path, "plugins", PLUGIN_NAME)
    if os.path.isdir(top):
        shutil.rmtree(top)               # also removes an older flat copy (earlier test builds)
    dest = plugin_dir(target)
    os.makedirs(dest)
    pairs = [(os.path.join(PLUGIN_SRC, n), os.path.join(dest, n)) for n in PLUGIN_FILES]
    pairs += [(src, os.path.join(dest, name)) for src, name in PLUGIN_COPIES]
    bad = _copy_checked(pairs)
    if bad:
        log("%s: FAILED - %s was not copied correctly." % (target.label, ", ".join(bad)))
        return False
    if not register_cura(target):
        log("%s: the plug-in files are in place, but Cura's packages.json could not be read, so the "
            "plug-in will not be listed under Marketplace > Manage. It should still load." % target.label)
    unlocked = lock.copy_state(dest, env)
    log("%s: plug-in installed and checked (%d files, listed in Cura's package record). Restart Cura, "
        "then set Walls > Interlocking Wall Pattern." % (target.label, len(pairs) + (1 if unlocked else 0)))
    log("   It also shows under Marketplace > Manage Installed Plugins, and in the Extensions menu.")
    if not unlocked:
        log("   (Shift-LoK is locked, so Cura will only offer FlatLock for now.)")
    log("   EpoxyLoK: its tool-bar icon shows once a model is loaded; the Extensions > %s menu "
        "also opens its control panel." % "FlatLock + Shift-LoK")
    if os.path.isdir(os.path.join(target.path, "plugins", "EpoxyLoK")):
        log("   Note: the separate EpoxyLoK plug-in is also installed in this Cura. Both share the same "
            "settings; you will see two EpoxyLoK icons. Remove one if that is confusing.")
    for old in ("FlatLock", "ShiftLoK"):
        if os.path.isdir(os.path.join(target.path, "plugins", old)):
            log("   Note: the separate %s plug-in is also installed in this Cura. It works on its "
                "own; switch it off there if you use the pattern setting here, so only one runs."
                % old)
    log("   After Cura has started once, press Check here to see whether Cura loaded it.")
    return True


def cura_load_state(target):
    """What Cura's own log says, as (state, detail). The last time Cura started with the
    plug-in in place decides:
      "ok"       it loaded the plug-in AND finished starting afterwards
      "unsure"   it loaded the plug-in but never finished starting (it may have crashed)
      "error"    it logged an error about the plug-in after loading it
      "never"    no sign in the log that Cura has started with it
    A line that says "Loaded plugin" is not proof: a plug-in can load and still crash Cura."""
    path = os.path.join(target.path, "cura.log")
    word = "Loaded plugin %s " % PLUGIN_NAME
    seen = None                     # (version, date and time) of the last load
    finished = False
    error = None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if word in line:
                    seen = (line.rsplit(word, 1)[1].strip(), line[:16])
                    finished = False
                    error = None
                elif seen is not None:
                    if "Booting Cura took" in line:
                        finished = True
                    elif PLUGIN_NAME in line and (" - ERROR - " in line or " - CRITICAL - " in line
                                                  or "Traceback" in line):
                        error = line.strip()[:200]
    except OSError:
        return "never", None
    if seen is None:
        return "never", None
    if error:
        return "error", (seen, error)
    return ("ok" if finished else "unsure"), seen


def cura_loaded(target):
    """(version, date and time) when Cura has loaded the plug-in and finished starting, else None."""
    state, detail = cura_load_state(target)
    return detail if state == "ok" else None


def uninstall_cura(target, log):
    top = os.path.join(target.path, "plugins", PLUGIN_NAME)
    done = False
    if os.path.isdir(top):
        shutil.rmtree(top)
        done = True
    if unregister_cura(target):
        done = True
    if done:
        log("%s: plug-in removed." % target.label)
    return done


# --------------------------------------------------------------------------
# PrusaSlicer
# --------------------------------------------------------------------------

def escape_cstyle(text):
    """PrusaSlicer's escaping for one string inside a list setting (escape_strings_cstyle)."""
    if not text or any(c in text for c in ' ;\t\\"\r\n'):
        out = ['"']
        for c in text:
            if c in '\\"':
                out.append("\\" + c)
            elif c == "\r":
                out.append("\\r")
            elif c == "\n":
                out.append("\\n")
            else:
                out.append(c)
        out.append('"')
        return "".join(out)
    return text


def split_scripts(text):
    """Split a PrusaSlicer list setting at the ';' that are not inside double quotes."""
    parts = []
    cur = []
    quoted = False
    k = 0
    while k < len(text):
        c = text[k]
        if c == "\\" and quoted and k + 1 < len(text):
            cur.append(text[k:k + 2])
            k += 2
            continue
        if c == '"':
            quoted = not quoted
        if c == ";" and not quoted:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        k += 1
    parts.append("".join(cur))
    return [part for part in parts if part.strip()]


def read_ini(path):
    """PrusaSlicer preset file -> OrderedDict(key -> raw value text)."""
    data = OrderedDict()
    with open(path, "r", encoding="utf-8", errors="surrogateescape") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            if not line.strip() or line.lstrip().startswith(("#", ";", "[")):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
                data[key.strip()] = value.strip()
    return data


def read_bundle(path):
    """PrusaSlicer vendor bundle -> {section name: OrderedDict}."""
    sections = OrderedDict()
    current = None
    with open(path, "r", encoding="utf-8", errors="surrogateescape") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", ";")):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                current = sections.setdefault(stripped[1:-1], OrderedDict())
                continue
            if current is not None and "=" in line:
                key, value = line.split("=", 1)
                current[key.strip()] = value.strip()
    return sections


def flatten_bundle_preset(sections, kind, name, _depth=0):
    """Resolve the 'inherits' chain of a system preset. Returns OrderedDict or None."""
    section = sections.get("%s:%s" % (kind, name))
    if section is None or _depth > 20:
        return None
    result = OrderedDict()
    parents = [p.strip() for p in section.get("inherits", "").split(";") if p.strip()]
    for parent in parents:
        got = flatten_bundle_preset(sections, kind, parent, _depth + 1)
        if got is None:
            return None
        result.update(got)
    for key, value in section.items():
        if key != "inherits":
            result[key] = value
    return result


def _prusa_selected(config_dir):
    path = os.path.join(config_dir, "PrusaSlicer.ini")
    section = None
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.strip()
                if line.startswith("["):
                    section = line.strip("[]")
                elif section == "presets" and line.startswith("print") and "=" in line:
                    key, value = line.split("=", 1)
                    if key.strip() == "print":
                        return value.strip()
    return None


def _tag(name):
    return name.rsplit("@", 1)[1].strip() if "@" in name else None




def _write_prusa_preset(path, data):
    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as fh:
        fh.write("# generated by FlatLock + Shift-LoK %s on %s\n" % (__version__, time.strftime("%Y-%m-%d %H:%M:%S")))
        for key, value in data.items():
            fh.write("%s = %s\n" % (key, value))


def _kept_note(target, name, scripts):
    if _foreign(scripts):
        return ("%s: left '%s' alone: it was made by the separate FlatLock or Shift-LoK app. "
                "Remove it with that app's installer if you want this one to make it."
                % (target.label, name))
    return "%s: left your own profile '%s' alone (it does not call LoK Walls)." % (target.label, name)


def install_prusa(target, commands, log):
    """commands: [(Pattern, post-processing line)], one per pattern to install.
    Returns {pattern key: [profile names]}."""
    print_dir = os.path.join(target.path, "print")
    os.makedirs(print_dir, exist_ok=True)
    made = OrderedDict((pattern.key, []) for pattern, _command in commands)
    kept = []

    def emit(name, data):
        existing = data.get("post_process", "").strip()
        if MARK in existing.lower() or _foreign(existing):
            return
        for pattern, command in commands:
            ours = escape_cstyle(command)
            new_name = name + pattern.suffix
            dest = os.path.join(print_dir, new_name + ".ini")
            if os.path.isfile(dest):
                # Never overwrite a profile that is already there.
                current = read_ini(dest)
                scripts = current.get("post_process", "")
                if pattern_of(scripts) is not pattern:
                    kept.append(_kept_note(target, new_name, scripts))   # not one of ours
                    continue
                if ours not in scripts:
                    # one of ours from an earlier install: only refresh our own command
                    # (Python or the engine folder may have moved), keep every other edit,
                    # including other scripts the user added to this copy
                    parts = [ours if pattern_of(part) is pattern else part for part in split_scripts(scripts)]
                    current["post_process"] = ";".join(parts)
                    _write_prusa_preset(dest, current)
                made[pattern.key].append(new_name)
                continue
            copy = OrderedDict(data)
            copy["post_process"] = (existing + ";" + ours) if existing and existing != '""' else ours
            try:
                walls = int(float(copy.get("perimeters", "2")))
            except ValueError:
                walls = pattern.min_walls
            if walls < pattern.min_walls:
                copy["perimeters"] = str(pattern.min_walls)
            copy.update(pattern.prusa)
            _write_prusa_preset(dest, copy)
            made[pattern.key].append(new_name)

    # 1. every profile the user made
    user_names = set()
    for fname in sorted(os.listdir(print_dir)):
        if not fname.lower().endswith(".ini"):
            continue
        name = fname[:-4]
        if name.endswith(SUFFIXES):
            continue
        user_names.add(name)
        emit(name, read_ini(os.path.join(print_dir, fname)))

    # 2. the built-in profile in use now, and its siblings for the same printer
    selected = _prusa_selected(target.path)
    anchor = selected
    if selected in user_names:
        anchor = read_ini(os.path.join(print_dir, selected + ".ini")).get("inherits", "").strip() or None
    vendor_dir = os.path.join(target.path, "vendor")
    if anchor and os.path.isdir(vendor_dir):
        for fname in sorted(os.listdir(vendor_dir)):
            if not fname.lower().endswith(".ini"):
                continue
            try:
                sections = read_bundle(os.path.join(vendor_dir, fname))
            except OSError:
                continue
            if ("print:" + anchor) not in sections:
                continue
            tag = _tag(anchor)
            names = [anchor]
            if tag:
                for sec in sections:
                    if sec.startswith("print:") and not sec.startswith("print:*"):
                        cand = sec[len("print:"):]
                        if cand != anchor and _tag(cand) == tag:
                            names.append(cand)
            for name in names:
                if name in user_names:
                    continue
                flat = flatten_bundle_preset(sections, "print", name)
                if flat is None:
                    log("%s: could not read built-in profile '%s', skipped." % (target.label, name))
                    continue
                flat.pop("renamed_from", None)
                data = OrderedDict([("inherits", name)])
                data.update(flat)
                emit(name, data)
            break
    _report(target, made, kept, log, "PrusaSlicer", "print", "perimeters")
    return made


def _report(target, made, kept, log, slicer, kind, walls_word):
    for note in kept:
        log(note)
    by_key = dict((p.key, p) for p in PATTERNS)
    for key, names in made.items():
        pattern = by_key[key]
        if names:
            log("%s: %d %s profile%s ready, for example '%s'." % (
                target.label, len(names), pattern.name, "" if len(names) == 1 else "s",
                names[min(1, len(names) - 1)]))
            if pattern.min_walls > 1:
                log("   (New copies use at least %d %s, %s.)" % (pattern.min_walls, walls_word, pattern.why))
            else:
                log("   (New copies use Grid infill at 35%, so the infill leaves gaps the pins can fill.)")
    if any(made.values()):
        log("   Restart %s and pick a '+ FlatLock'%s%s %s profile to use it." % (
            slicer, ", '+ Shift-LoK'" if made.get("shift") else "",
            " or '+ PinLoK'" if made.get("pins") else "", kind))
    else:
        log("%s: found no %s profile to copy. Open %s once, pick your printer, "
            "then run this installer again." % (target.label, kind, slicer))


def _scripts_of(path):
    """The post-processing lines of one profile file, as one lower-case string."""
    try:
        if path.lower().endswith(".json"):
            scripts = _read_json(path).get("post_process") or []
            if isinstance(scripts, str):
                scripts = [scripts]
            return "\n".join(str(item) for item in scripts)
        return read_ini(path).get("post_process", "")
    except (ValueError, OSError):
        return ""


def _ours(path, pattern=None):
    """Does this profile file run one of our patterns (or this one)? So we only ever
    remove our own."""
    found = pattern_of(_scripts_of(path))
    return found is not None and (pattern is None or found is pattern)


def _prusa_profiles(target, pattern=None):
    print_dir = os.path.join(target.path, "print")
    if not os.path.isdir(print_dir):
        return []
    return [os.path.join(print_dir, f) for f in sorted(os.listdir(print_dir))
            if f.endswith(tuple(s + ".ini" for s in SUFFIXES)) and _ours(os.path.join(print_dir, f), pattern)]


def uninstall_prusa(target, log):
    removed = 0
    for path in _prusa_profiles(target):
        try:
            os.remove(path)
            removed += 1
        except OSError:
            pass
    if removed:
        log("%s: removed %d profile%s." % (target.label, removed, "" if removed == 1 else "s"))
    return removed


# --------------------------------------------------------------------------
# OrcaSlicer
# --------------------------------------------------------------------------

def _read_json(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    # OrcaSlicer.conf ends with a "# MD5 checksum ..." line
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    return json.loads(text, object_pairs_hook=OrderedDict)


def _orca_selected(config_dir):
    path = os.path.join(config_dir, "OrcaSlicer.conf")
    if not os.path.isfile(path):
        return None, None, None
    try:
        conf = _read_json(path)
    except (ValueError, OSError):
        return None, None, None
    presets = conf.get("presets") or {}
    app = conf.get("app") or {}
    return presets.get("process"), app.get("preset_folder") or None, app.get("version")


class OrcaSystem(object):
    """The built-in process profiles OrcaSlicer has unpacked into <settings>/system.

    Different printer makers reuse file names such as fdm_process_common, so
    every lookup remembers which maker's folder it started in."""

    def __init__(self, config_dir):
        self.by_name = {}                      # name -> [(vendor, path)]
        system = os.path.join(config_dir, "system")
        if os.path.isdir(system):
            for vendor in sorted(os.listdir(system)):
                folder = os.path.join(system, vendor, "process")
                if not os.path.isdir(folder):
                    continue
                for root, _dirs, files in os.walk(folder):
                    for fname in sorted(files):
                        if fname.lower().endswith(".json"):
                            self.by_name.setdefault(fname[:-5], []).append((vendor, os.path.join(root, fname)))

    def read(self, name, vendor=None):
        """(profile data, vendor) or (None, None)."""
        found = self.by_name.get(name or "") or []
        pick = None
        for item in found:
            if item[0] == vendor:
                pick = item
                break
        if pick is None and found:
            pick = found[0]
        if pick is None:
            return None, None
        try:
            return _read_json(pick[1]), pick[0]
        except (ValueError, OSError):
            return None, None

    def value(self, name, key, vendor=None, _depth=0):
        """What a built-in profile ends up with for `key` (walks 'inherits')."""
        data, vendor = self.read(name, vendor)
        if data is None or _depth > 20:
            return None
        if key in data:
            return data[key]
        return self.value(data.get("inherits"), key, vendor, _depth + 1)

    def scripts(self, name, vendor=None):
        value = self.value(name, "post_process", vendor)
        if isinstance(value, str):
            return [value] if value else []
        return [item for item in (value or []) if item]

    def siblings(self, name):
        tag = _tag(name)
        if not tag:
            return []
        return sorted(n for n in self.by_name if n != name and _tag(n) == tag)


def _write_orca_preset(folder, name, data, base_id):
    with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=4, ensure_ascii=False)
        fh.write("\n")
    info = os.path.join(folder, name + ".info")
    if not os.path.isfile(info):
        with open(info, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("sync_info = \nuser_id = \nsetting_id = \nbase_id = %s\nupdated_time = %d\n"
                     % (base_id or "", int(time.time())))



def install_orca(target, commands, log):
    """commands: [(Pattern, post-processing line)]. Returns {pattern key: [profile names]}."""
    selected, preset_folder, app_version = _orca_selected(target.path)
    user_root = os.path.join(target.path, "user")
    folders = []
    if os.path.isdir(user_root):
        folders = [d for d in sorted(os.listdir(user_root)) if os.path.isdir(os.path.join(user_root, d))]
    if preset_folder and preset_folder not in folders:
        folders.append(preset_folder)
    if not folders:
        folders = ["default"]
    system = OrcaSystem(target.path)
    made = OrderedDict((pattern.key, []) for pattern, _command in commands)
    kept = []
    for folder_name in folders:
        process_dir = os.path.join(user_root, folder_name, "process")
        os.makedirs(process_dir, exist_ok=True)
        user_names = set()

        def emit(name, data, base_id, inherited_scripts, inherited_walls):
            scripts = data.get("post_process")
            if scripts is None:
                scripts = inherited_scripts        # keep whatever the parent profile already runs
            if isinstance(scripts, str):
                scripts = [scripts] if scripts else []
            scripts = [item for item in scripts if item]
            if any(MARK in item.lower() or _foreign(item) for item in scripts):
                return
            for pattern, command in commands:
                new_name = name + pattern.suffix
                dest = os.path.join(process_dir, new_name + ".json")
                if os.path.isfile(dest):
                    # Never overwrite a profile that is already there.
                    if not _ours(dest, pattern):
                        kept.append(_kept_note(target, new_name, _scripts_of(dest)))
                        continue
                    try:
                        current = _read_json(dest)
                    except (ValueError, OSError):
                        kept.append(_kept_note(target, new_name, ""))
                        continue
                    have = current.get("post_process") or []
                    if isinstance(have, str):
                        have = [have]
                    if command not in have:
                        # one of ours from an earlier install: only refresh the command
                        current["post_process"] = [i for i in have if pattern_of(i) is not pattern] + [command]
                        _write_orca_preset(process_dir, new_name, current, base_id)
                    made[pattern.key].append(new_name)
                    continue
                copy = OrderedDict(data)
                copy["post_process"] = scripts + [command]
                try:
                    walls = int(float(copy.get("wall_loops") or inherited_walls or 2))
                except (TypeError, ValueError):
                    walls = pattern.min_walls
                if walls < pattern.min_walls:
                    copy["wall_loops"] = str(pattern.min_walls)
                copy.update(pattern.orca)
                copy["name"] = new_name
                copy["print_settings_id"] = new_name
                copy["from"] = "User"
                _write_orca_preset(process_dir, new_name, copy, base_id)
                made[pattern.key].append(new_name)

        anchor = selected
        for fname in sorted(os.listdir(process_dir)):
            if not fname.lower().endswith(".json"):
                continue
            name = fname[:-5]
            if name.endswith(SUFFIXES):
                continue
            try:
                data = _read_json(os.path.join(process_dir, fname))
            except (ValueError, OSError):
                log("%s: could not read '%s', skipped." % (target.label, fname))
                continue
            user_names.add(name)
            parent_name = data.get("inherits") or None
            if name == selected:
                anchor = parent_name
            parent, vendor = system.read(parent_name)
            base_id = parent.get("setting_id", "") if parent else ""
            emit(name, data, base_id, system.scripts(parent_name, vendor),
                 system.value(parent_name, "wall_loops", vendor))

        parent, vendor = system.read(anchor)
        if parent is not None:
            for name in [anchor] + system.siblings(anchor):
                if name in user_names:
                    continue
                parent, vendor = system.read(name)
                if parent is None or str(parent.get("instantiation", "true")).lower() == "false":
                    continue
                data = OrderedDict()
                data["from"] = "User"
                data["inherits"] = name
                data["is_custom_defined"] = "0"
                data["version"] = parent.get("version") or app_version or "2.3.0.0"
                emit(name, data, parent.get("setting_id", ""), system.scripts(name, vendor),
                     system.value(name, "wall_loops", vendor))
    _report(target, made, kept, log, "OrcaSlicer", "process", "wall loops")
    return made


def _orca_profiles(target, pattern=None):
    found = []
    user_root = os.path.join(target.path, "user")
    if os.path.isdir(user_root):
        for folder_name in sorted(os.listdir(user_root)):
            process_dir = os.path.join(user_root, folder_name, "process")
            if not os.path.isdir(process_dir):
                continue
            for fname in sorted(os.listdir(process_dir)):
                path = os.path.join(process_dir, fname)
                if fname.endswith(tuple(s + ".json" for s in SUFFIXES)) and _ours(path, pattern):
                    found.append(path)
    return found


def uninstall_orca(target, log):
    removed = 0
    for path in _orca_profiles(target):
        try:
            os.remove(path)
            info = path[:-5] + ".info"
            if os.path.isfile(info):
                os.remove(info)
            removed += 1
        except OSError:
            pass
    if removed:
        log("%s: removed %d profile%s." % (target.label, removed, "" if removed == 1 else "s"))
    return removed


# --------------------------------------------------------------------------
# Everything at once
# --------------------------------------------------------------------------

OUR_FILES = tuple(name for _src, name in ENGINE_FILES) + (
    "flatlock.ini", "shiftlok.ini", "pinlok.ini", "flatlock.log", "flatlock.log.old", "shiftlok.log",
    "shiftlok.log.old", "pinlok.log", "pinlok.log.old", "lokwalls-readme.txt")
# unlock.json is deliberately NOT in this list: the unlock is permanent, so removing the
# app from the slicers keeps it in ~/.lokwalls (delete that file by hand to lock again).


def _remove_engine(folder, keep_unlock=True):
    """Remove only the files we put there; the folder goes only if that empties it."""
    if not os.path.isfile(os.path.join(folder, "lokwalls.py")):
        return False
    names = OUR_FILES if keep_unlock else OUR_FILES + (lock.STATE_FILE,)
    for name in names:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            os.remove(path)
    cache = os.path.join(folder, "__pycache__")
    if os.path.isdir(cache):
        shutil.rmtree(cache)
    try:
        os.rmdir(folder)
    except OSError:
        pass                                    # something else is in there (unlock.json): leave it
    return True


PIN_MODES = ("potato", "balanced", "performance")


def install(targets, flat_settings, shift_settings, log, env=None, pin_mode=None):
    """Install into the given targets. Returns the number that worked."""
    env = os.environ if env is None else env
    unlocked = lock.is_unlocked(env=env)
    ok = 0
    for target in targets:
        try:
            if target.kind == "cura":
                ok += 1 if install_cura(target, log, env) else 0
                continue
            folder, python = engine_location(target, env)
            script = install_engine(folder, flat_settings, shift_settings, env, pin_mode)
            commands = [(FLAT, command_for(python, script, FLAT))]
            if unlocked:
                commands.append((SHIFT, command_for(python, script, SHIFT)))
            commands.append((PINS, command_for(python, script, PINS)))
            if target.kind == "prusa":
                made = install_prusa(target, commands, log)
            else:
                made = install_orca(target, commands, log)
            ok += 1 if any(made.values()) else 0
            if target.flatpak:
                log("   (Flatpak: the engines were placed inside the slicer's own folder, %s. "
                    "This route is untested.)" % folder)
        except Exception as exc:
            log("%s: FAILED - %r" % (target.label, exc))
    if not unlocked and any(t.kind != "cura" for t in targets):
        log("Shift-LoK is locked, so only '+ FlatLock' and '+ PinLoK' profiles were made. Unlock it and press "
            "Install again to add '+ Shift-LoK' profiles.")
    if any(t.kind != "cura" and not t.flatpak for t in targets):
        log("Settings saved in %s" % data_dir(env))
    return ok


def spread_unlock(targets, env=None):
    """After unlocking: copy unlock.json into every installed Cura plug-in and Flatpak
    engine folder, which may not be able to see ~/.lokwalls. Returns how many."""
    count = 0
    for target in targets:
        if target.kind == "cura":
            folder = plugin_dir(target)
        elif target.flatpak:
            folder = engine_location(target, env)[0]
        else:
            continue
        if os.path.isfile(os.path.join(folder, "lokwalls_lock.py")) and lock.copy_state(folder, env):
            count += 1
    return count


def uninstall(targets, log, env=None, platform=None):
    env = os.environ if env is None else env
    count = 0
    for target in targets:
        try:
            if target.kind == "cura":
                count += 1 if uninstall_cura(target, log) else 0
            elif target.kind == "prusa":
                count += 1 if uninstall_prusa(target, log) else 0
            else:
                count += 1 if uninstall_orca(target, log) else 0
            if target.flatpak and target.kind != "cura":
                _remove_engine(os.path.join(target.path, "lokwalls"), keep_unlock=False)
        except Exception as exc:
            log("%s: FAILED - %r" % (target.label, exc))
    # The shared engine stays for as long as any profile anywhere still calls it.
    folder = data_dir(env)
    if os.path.isfile(os.path.join(folder, "lokwalls.py")):
        still = []
        for target in find_targets(env, platform):
            if target.flatpak:
                continue
            if target.kind == "prusa" and _prusa_profiles(target):
                still.append(target.label)
            elif target.kind == "orca" and _orca_profiles(target):
                still.append(target.label)
        if still:
            log("Kept %s because %s still use%s it." % (folder, " and ".join(still), "s" if len(still) == 1 else ""))
        elif _remove_engine(folder):
            log("Removed the engines from %s" % folder)
            if lock.is_unlocked(env=env):
                log("   (The Shift-LoK unlock stays in %s, so you do not need the code again.)" % folder)
            count += 1
    if not count:
        log("Nothing to remove: FlatLock + Shift-LoK was not installed.")
    return count


def describe(target):
    """One plain line saying what Install will do for this slicer."""
    if target.kind == "cura":
        if _version_key(os.path.basename(target.path)) < (5, 0):
            return "too old (needs Cura 5.0 or newer)"
        return "adds an Interlocking Wall Pattern setting and a Pinned Infill switch to Walls"
    name = "print" if target.kind == "prusa" else "process"
    return "adds '+ FlatLock', '+ PinLoK'%s copies of your %s profiles" % (
        " and '+ Shift-LoK'" if lock.is_unlocked() else "", name)


def _last_line(path):
    last = None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.strip():
                    last = line.strip()
    except OSError:
        pass
    return last


def status(target, env=None):
    """One plain line saying what is installed for this slicer right now, from what is
    really on disk and in the slicer's own log (never from memory of what was done)."""
    env = os.environ if env is None else env
    if target.kind == "cura":
        folder = plugin_dir(target)
        flat = os.path.join(target.path, "plugins", PLUGIN_NAME, "plugin.json")
        if not os.path.isfile(os.path.join(folder, "plugin.json")):
            if os.path.isfile(flat):
                return "an older flat copy is installed: press Install again to update it"
            return "not installed"
        try:
            with open(os.path.join(folder, "flatlock_engine.py"), "r", encoding="utf-8") as fh:
                text = fh.read(4000)
            match = re.search(r'__version__ = "([^"]+)"', text)
            version = match.group(1) if match else "?"
            if not os.path.isfile(os.path.join(folder, "shiftlok_engine.py")):
                raise OSError
        except OSError:
            return "plug-in folder is incomplete: press Install again"
        shift = "Shift-LoK unlocked" if lock.is_unlocked([folder], env) else "Shift-LoK locked"
        listed = "" if registered(target) else ", NOT in Cura's package record (press Install again)"
        state, detail = cura_load_state(target)
        head = "plug-in %s is in place (%s%s)" % (version, shift, listed)
        if state == "never":
            return head + "; Cura has not loaded it yet (start Cura, then Check)"
        if state == "unsure":
            return (head + "; NOT CONFIRMED: Cura's log says it loaded the plug-in on %s but Cura never "
                    "finished starting afterwards. Cura may have crashed: start Cura again and press "
                    "Check." % detail[1])
        if state == "error":
            return head + "; Cura loaded it but logged an error: %s" % detail[1]
        return head + "; Cura's log says it loaded %s on %s and finished starting" % (
            detail[0], detail[1])
    lister = _prusa_profiles if target.kind == "prusa" else _orca_profiles
    flat = lister(target, FLAT)
    shift = lister(target, SHIFT)
    pins = lister(target, PINS)
    if not flat and not shift and not pins:
        return "not installed"
    folder, _python = engine_location(target, env)
    if not os.path.isfile(os.path.join(folder, "lokwalls.py")):
        return "%d profiles call LoK Walls but the engines are missing: press Install again" % (
            len(flat) + len(shift) + len(pins))
    text = "%d '+ FlatLock', %d '+ Shift-LoK' and %d '+ PinLoK' profiles, engines in place" % (
        len(flat), len(shift), len(pins))
    if shift and not lock.is_unlocked([folder], env):
        text += " (but Shift-LoK is locked, so those profiles will refuse to run)"
    last = []
    for name in ("flatlock.log", "shiftlok.log", "pinlok.log"):
        line = _last_line(os.path.join(folder, name))
        if line:
            last.append(line[:19])
    if last:
        # (PrusaSlicer and OrcaSlicer share one engine folder and its logs)
        return text + "; the engines last ran on " + max(last)
    return text + "; no export has run them yet"
