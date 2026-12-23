# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
"""Installer tests: everything happens inside a throw-away fake home folder."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import gen_flatlock  # noqa: E402
import gen_shiftlok  # noqa: E402
from flatlock import engine as fl  # noqa: E402
from lokwalls import installer, lock  # noqa: E402
from shiftlok import engine as sl  # noqa: E402

CODE = "54321"     # the test code; tools/set_unlock_code.py changes it

BUNDLE = """# test vendor bundle in PrusaSlicer's format
[vendor]
name = TestVendor

[print:*common*]
layer_height = 0.2
perimeters = 2
fill_density = 15%
post_process =
compatible_printers_condition = printer_model=~/(TEST).*/

[print:*0.20mm*]
inherits = *common*
layer_height = 0.20

[print:*strong*]
perimeters = 3
fill_density = 40%

[print:0.20mm NORMAL @TEST]
inherits = *0.20mm*

[print:0.20mm STRONG @TEST]
inherits = *0.20mm*; *strong*
renamed_from = "0.20mm OLD @TEST"

[print:0.30mm DRAFT @OTHER]
inherits = *common*
layer_height = 0.3

[filament:Generic PLA @TEST]
filament_type = PLA
"""


def slurp(path, mode="r"):
    with open(path, mode) as fh:
        return fh.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)




FLAT_CMD = '"/usr/bin/python3" "%s" --pattern flat'
SHIFT_CMD = '"/usr/bin/python3" "%s" --pattern shift'


class Base(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.env = {"LOKWALLS_FAKE_HOME": self.home, "LOKWALLS_PYTHON": "/usr/bin/python3"}
        self.lines = []

    def tearDown(self):
        shutil.rmtree(self.home)

    def log(self, text):
        self.lines.append(text)

    def install(self, targets, env=None, flat=None, shift=None):
        return installer.install(targets, flat or fl.Settings(), shift or sl.Settings(), self.log,
                                 env or self.env)

    def unlock(self):
        lock.unlock(CODE, env=self.env)

    def data(self):
        return os.path.join(self.home, ".lokwalls")

    def run_installed(self, *args):
        env = dict(os.environ, **self.env)
        return subprocess.run([sys.executable, os.path.join(self.data(), "lokwalls.py")] + list(args),
                              capture_output=True, text=True, env=env)

    def all_files(self):
        found = {}
        for root, _dirs, files in os.walk(self.home):
            for name in files:
                p = os.path.join(root, name)
                found[p] = slurp(p, "rb")
        return found

    def linux(self):
        home = self.home
        write(os.path.join(home, ".local/share/cura/5.11/cura.log"), "")
        write(os.path.join(home, ".local/share/cura/4.13/cura.log"), "")
        write(os.path.join(home, ".config/PrusaSlicer/PrusaSlicer.ini"),
              "[presets]\nfilament = Generic PLA @TEST\nprint = 0.20mm NORMAL @TEST\nprinter = Test\n")
        write(os.path.join(home, ".config/PrusaSlicer/vendor/TestVendor.ini"), BUNDLE)
        write(os.path.join(home, ".config/PrusaSlicer/print/My PETG.ini"),
              "inherits = 0.20mm NORMAL @TEST\nlayer_height = 0.2\nperimeters = 6\npost_process = /opt/other.sh\n")
        orca = os.path.join(home, ".config/OrcaSlicer")
        write(os.path.join(orca, "OrcaSlicer.conf"), json.dumps({
            "app": {"preset_folder": "", "version": "2.3.1"},
            "presets": {"process": "0.20mm Standard @Test", "machine": "Test 0.4"}}) + "\n# MD5 checksum 00\n")
        write(os.path.join(orca, "system/Test/process/fdm_process_common.json"), json.dumps({
            "type": "process", "name": "fdm_process_common", "from": "system", "instantiation": "false",
            "wall_loops": "2", "post_process": []}))
        for name in ("0.20mm Standard @Test", "0.16mm Fine @Test"):
            write(os.path.join(orca, "system/Test/process/%s.json" % name), json.dumps({
                "type": "process", "name": name, "inherits": "fdm_process_common", "from": "system",
                "setting_id": "GP004", "instantiation": "true", "version": "01.09.00.14"}))
        write(os.path.join(orca, "user/default/process/Mine.json"), json.dumps({
            "from": "User", "inherits": "0.20mm Standard @Test", "name": "Mine",
            "print_settings_id": "Mine", "version": "2.3.1.0", "wall_loops": "6"}))
        return installer.find_targets(self.env, "linux")

    def pdir(self):
        return os.path.join(self.home, ".config/PrusaSlicer/print")

    def odir(self):
        return os.path.join(self.home, ".config/OrcaSlicer/user/default/process")


class Detection(Base):
    def test_linux(self):
        targets = self.linux()
        self.assertEqual([t.label for t in targets], ["Cura 4.13", "Cura 5.11", "PrusaSlicer", "OrcaSlicer"])
        self.assertIn("too old", installer.describe(targets[0]))

    def test_macos(self):
        base = os.path.join(self.home, "Library", "Application Support")
        write(os.path.join(base, "cura/5.10/cura.log"), "")
        write(os.path.join(base, "PrusaSlicer/PrusaSlicer.ini"), "")
        write(os.path.join(base, "OrcaSlicer/OrcaSlicer.conf"), "{}")
        labels = [t.label for t in installer.find_targets(self.env, "darwin")]
        self.assertEqual(labels, ["Cura 5.10", "PrusaSlicer", "OrcaSlicer"])

    def test_windows(self):
        appdata = os.path.join(self.home, "AppData", "Roaming")
        write(os.path.join(appdata, "cura/5.9/cura.log"), "")
        write(os.path.join(appdata, "OrcaSlicer/OrcaSlicer.conf"), "{}")
        env = dict(self.env, APPDATA=appdata)
        labels = [t.label for t in installer.find_targets(env, "win32")]
        self.assertEqual(labels, ["Cura 5.9", "OrcaSlicer"])

    def test_flatpak(self):
        write(os.path.join(self.home, ".var/app/com.prusa3d.PrusaSlicer/config/PrusaSlicer/PrusaSlicer.ini"), "")
        targets = installer.find_targets(self.env, "linux")
        self.assertEqual(targets[0].label, "PrusaSlicer (Flatpak)")
        folder, python = installer.engine_location(targets[0], self.env)
        self.assertTrue(folder.startswith(targets[0].path))
        self.assertEqual(python, "python3")

    def test_nothing(self):
        self.assertEqual(installer.find_targets(self.env, "linux"), [])


class Locked(Base):
    """Before the code is entered: FlatLock everywhere, Shift-LoK nowhere."""

    def test_full_round_trip(self):
        targets = self.linux()
        before = self.all_files()
        ok = self.install(targets)
        self.assertEqual(ok, 3, self.lines)
        self.assertFalse(lock.is_unlocked(env=self.env))

        # nothing that existed before was edited
        for p, data in before.items():
            self.assertEqual(slurp(p, "rb"), data, p)

        # Cura: one plug-in with both engines and the lock, but no unlock
        plugin = os.path.join(self.home, ".local/share/cura/5.11/plugins/LoKWalls/LoKWalls")
        self.assertEqual(sorted(os.listdir(plugin)),
                         ["ControlPanel.py", "ControlPanel.qml", "EpoxyLoKPart.py", "LoKWallsPlugin.py",
                          "ToolButtonPanel.qml", "__init__.py", "epoxylok", "epoxylok.svg", "flatlock_engine.py",
                          "lokwalls_lock.py", "pinlok_engine.py", "plugin.json", "shiftlok_engine.py"])
        self.assertEqual(sorted(os.listdir(os.path.join(plugin, "epoxylok"))),
                         ["__init__.py", "cura_adapter.py", "engine.py"])
        self.assertFalse(os.path.exists(os.path.join(self.home, ".local/share/cura/4.13/plugins")))
        meta = json.loads(slurp(os.path.join(plugin, "plugin.json")))
        self.assertEqual(meta["supported_sdk_versions"], ["8.0.0"])
        self.assertIn("Cura will only offer FlatLock", " ".join(self.lines))

        # shared engine folder
        self.assertEqual(sorted(os.listdir(self.data())),
                         ["flatlock.ini", "flatlock_engine.py", "lokwalls-readme.txt", "lokwalls.py",
                          "lokwalls_lock.py", "pinlok.ini", "pinlok_engine.py", "shiftlok.ini", "shiftlok_engine.py"])
        command = FLAT_CMD % os.path.join(self.data(), "lokwalls.py")

        # PrusaSlicer: user profile copied, built-in one and its sibling flattened; FlatLock only
        names = sorted(n for n in os.listdir(self.pdir()) if " + " in n)
        self.assertEqual(names, ["0.20mm NORMAL @TEST + FlatLock.ini", "0.20mm NORMAL @TEST + PinLoK.ini",
                                 "0.20mm STRONG @TEST + FlatLock.ini", "0.20mm STRONG @TEST + PinLoK.ini",
                                 "My PETG + FlatLock.ini", "My PETG + PinLoK.ini"])
        pins = installer.read_ini(os.path.join(self.pdir(), "0.20mm NORMAL @TEST + PinLoK.ini"))
        self.assertEqual(pins["fill_pattern"], "grid")
        self.assertEqual(pins["fill_density"], "35%")
        self.assertIn("--pattern pins", pins["post_process"])
        mine = installer.read_ini(os.path.join(self.pdir(), "My PETG + FlatLock.ini"))
        self.assertEqual(mine["perimeters"], "6")
        self.assertEqual(mine["post_process"], "/opt/other.sh;" + installer.escape_cstyle(command))
        normal = installer.read_ini(os.path.join(self.pdir(), "0.20mm NORMAL @TEST + FlatLock.ini"))
        self.assertEqual(normal["inherits"], "0.20mm NORMAL @TEST")
        self.assertEqual(normal["layer_height"], "0.20")
        self.assertEqual(normal["perimeters"], str(installer.FLAT.min_walls))
        self.assertEqual(normal["fill_density"], "15%")
        self.assertEqual(normal["post_process"], installer.escape_cstyle(command))
        self.assertIn("compatible_printers_condition", normal)
        strong = installer.read_ini(os.path.join(self.pdir(), "0.20mm STRONG @TEST + FlatLock.ini"))
        self.assertEqual(strong["fill_density"], "40%")       # second parent wins
        self.assertNotIn("renamed_from", strong)

        # OrcaSlicer
        made = sorted(n for n in os.listdir(self.odir()) if " + " in n and n.endswith(".json"))
        self.assertEqual(made, ["0.16mm Fine @Test + FlatLock.json", "0.16mm Fine @Test + PinLoK.json",
                                "0.20mm Standard @Test + FlatLock.json", "0.20mm Standard @Test + PinLoK.json",
                                "Mine + FlatLock.json", "Mine + PinLoK.json"])
        pins = json.loads(slurp(os.path.join(self.odir(), "0.20mm Standard @Test + PinLoK.json")))
        self.assertEqual(pins["sparse_infill_pattern"], "grid")
        self.assertEqual(pins["sparse_infill_density"], "35%")
        std = json.loads(slurp(os.path.join(self.odir(), "0.20mm Standard @Test + FlatLock.json")))
        self.assertEqual(std["inherits"], "0.20mm Standard @Test")
        self.assertEqual(std["name"], "0.20mm Standard @Test + FlatLock")
        self.assertEqual(std["print_settings_id"], "0.20mm Standard @Test + FlatLock")
        self.assertEqual(std["from"], "User")
        self.assertEqual(std["post_process"], [command])
        self.assertEqual(std["wall_loops"], str(installer.FLAT.min_walls))
        self.assertEqual(std["version"], "01.09.00.14")
        info = slurp(os.path.join(self.odir(), "0.20mm Standard @Test + FlatLock.info"))
        self.assertIn("base_id = GP004", info)
        mine = json.loads(slurp(os.path.join(self.odir(), "Mine + FlatLock.json")))
        self.assertEqual(mine["wall_loops"], "6")
        self.assertEqual(mine["inherits"], "0.20mm Standard @Test")
        self.assertIn("Shift-LoK is locked, so only '+ FlatLock' and '+ PinLoK' profiles were made", " ".join(self.lines))

        # installing twice makes no duplicates and no "+ FlatLock + FlatLock"
        count = sum(len(f) for _r, _d, f in os.walk(self.home))
        self.install(targets)
        self.assertEqual(count, sum(len(f) for _r, _d, f in os.walk(self.home)))

        # remove: back to exactly what was there
        installer.uninstall(targets, self.log, self.env, "linux")
        self.assertEqual(before, self.all_files())

    def test_installed_runner_does_flatlock_and_refuses_shiftlok(self):
        targets = [t for t in self.linux() if t.kind == "prusa"]
        flat = fl.Settings()
        flat.amplitude = 0.30
        self.install(targets, flat=flat)
        gcode = os.path.join(self.home, "part.gcode")
        write(gcode, gen_flatlock.tower("prusa", walls=4, layers=8))
        r = self.run_installed("--pattern", "flat", gcode)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("; FlatLock 0.2.0-wip applied (amplitude 30%", slurp(gcode))
        self.assertIn("interlocked", slurp(os.path.join(self.data(), "flatlock.log")))
        # locked: the file is left exactly as it was and the slicer is told why
        text = gen_shiftlok.tower("prusa", walls=4, layers=8)
        write(gcode, text)
        r = self.run_installed("--pattern", "shift", gcode)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Shift-LoK is locked", r.stderr)
        self.assertEqual(slurp(gcode), text)
        self.assertIn("LOCKED", slurp(os.path.join(self.data(), "shiftlok.log")))
        # no pattern: refused, nothing changed
        r = self.run_installed(gcode)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(slurp(gcode), text)
        # switching FlatLock off in its settings file leaves G-code alone
        text = gen_flatlock.tower("prusa", walls=4, layers=8)
        write(gcode, text)
        ini = os.path.join(self.data(), "flatlock.ini")
        write(ini, slurp(ini).replace("enabled = yes", "enabled = no"))
        r = self.run_installed("--pattern", "flat", gcode)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(slurp(gcode), text)

    def test_a_forged_unlock_file_does_not_unlock(self):
        write(os.path.join(self.data(), "unlock.json"), json.dumps({"unlocked": True, "proof": "0" * 64}))
        self.assertFalse(lock.is_unlocked(env=self.env))
        write(os.path.join(self.data(), "unlock.json"), "not json")
        self.assertFalse(lock.is_unlocked(env=self.env))


class Unlocked(Base):
    def test_unlock_then_install_adds_shiftlok(self):
        targets = self.linux()
        self.install(targets)                       # first locked ...
        self.unlock()                               # ... then the code is entered
        self.assertTrue(lock.is_unlocked(env=self.env))
        cura = os.path.join(self.home, ".local/share/cura/5.11/plugins/LoKWalls/LoKWalls")
        self.assertEqual(installer.spread_unlock(targets, self.env), 1)
        self.assertTrue(os.path.isfile(os.path.join(cura, "unlock.json")))
        before = self.all_files()
        self.lines = []
        self.assertEqual(self.install(targets), 3, self.lines)
        self.assertNotIn("Shift-LoK is locked", " ".join(self.lines))
        self.assertIn("checked (16 files", " ".join(self.lines))     # 15 + the unlock
        runner = os.path.join(self.data(), "lokwalls.py")

        prusa = sorted(n for n in os.listdir(self.pdir()) if " + " in n and "PinLoK" not in n)
        self.assertEqual(prusa, ["0.20mm NORMAL @TEST + FlatLock.ini", "0.20mm NORMAL @TEST + Shift-LoK.ini",
                                 "0.20mm STRONG @TEST + FlatLock.ini", "0.20mm STRONG @TEST + Shift-LoK.ini",
                                 "My PETG + FlatLock.ini", "My PETG + Shift-LoK.ini"])
        shift = installer.read_ini(os.path.join(self.pdir(), "0.20mm NORMAL @TEST + Shift-LoK.ini"))
        self.assertEqual(shift["post_process"], installer.escape_cstyle(SHIFT_CMD % runner))
        self.assertEqual(shift["perimeters"], str(installer.SHIFT.min_walls))
        orca = sorted(n for n in os.listdir(self.odir()) if " + " in n and n.endswith(".json"))
        self.assertEqual(len(orca), 9)             # FlatLock, Shift-LoK and PinLoK copies of 3
        std = json.loads(slurp(os.path.join(self.odir(), "0.20mm Standard @Test + Shift-LoK.json")))
        self.assertEqual(std["post_process"], [SHIFT_CMD % runner])
        self.assertEqual(std["wall_loops"], "3")

        # the earlier FlatLock copies were not rewritten
        for p, data in before.items():
            self.assertEqual(slurp(p, "rb"), data, p)

        # status says both
        prusa_t = [t for t in targets if t.kind == "prusa"][0]
        self.assertIn("3 '+ FlatLock', 3 '+ Shift-LoK' and 3 '+ PinLoK' profiles", installer.status(prusa_t, self.env))
        cura_t = [t for t in targets if t.path.endswith("5.11")][0]
        self.assertIn("Shift-LoK unlocked", installer.status(cura_t, self.env))

        # remove everything: the unlock stays (it is permanent), nothing else of ours does
        installer.uninstall(targets, self.log, self.env, "linux")
        left = self.all_files()
        ours = [p for p in left if ".lokwalls" in p]
        self.assertEqual([os.path.basename(p) for p in ours], ["unlock.json"])
        self.assertTrue(lock.is_unlocked(env=self.env))
        self.assertFalse(any(" + " in os.path.basename(p) for p in left), sorted(left))

    def test_installed_runner_does_shiftlok_once_unlocked(self):
        targets = [t for t in self.linux() if t.kind == "prusa"]
        self.unlock()
        shift = sl.Settings()
        shift.raise_walls = "even"
        self.install(targets, shift=shift)
        gcode = os.path.join(self.home, "part.gcode")
        write(gcode, gen_shiftlok.tower("prusa", walls=4, layers=8))
        r = self.run_installed("--pattern", "shift", gcode)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("raised walls 2, 4, 6", slurp(gcode))
        self.assertIn("raised", slurp(os.path.join(self.data(), "shiftlok.log")))
        # never both on one file: FlatLock leaves a Shift-LoK file alone
        done = slurp(gcode)
        r = self.run_installed("--pattern", "flat", gcode)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("already changed by Shift-LoK", r.stdout)
        self.assertEqual(slurp(gcode), done)
        # and the other way round
        write(gcode, gen_flatlock.tower("prusa", walls=4, layers=8))
        self.run_installed("--pattern", "flat", gcode)
        done = slurp(gcode)
        r = self.run_installed("--pattern", "shift", gcode)
        self.assertIn("already changed by FlatLock", r.stdout)
        self.assertEqual(slurp(gcode), done)

    def test_wrong_codes(self):
        for bad in ("", "1234", "123456", "abcde", "00000"):
            with self.assertRaises(lock.WrongCode):
                lock.unlock(bad, env=self.env)
        self.assertFalse(lock.is_unlocked(env=self.env))
        self.assertFalse(os.path.exists(self.data()))
        lock.unlock("5 4-3 21", env=self.env)            # spaces and dashes are forgiven
        self.assertTrue(lock.is_unlocked(env=self.env))

    def test_splash_is_shown_once(self):
        self.unlock()
        self.assertFalse(lock.splash_seen(self.env))
        lock.mark_splash_seen(self.env)
        self.assertTrue(lock.splash_seen(self.env))
        lock.unlock(CODE, env=self.env)                  # unlocking again keeps it seen
        self.assertTrue(lock.splash_seen(self.env))
        text = lock.splash_text()
        self.assertIn("thanks to ADDMAN", text)
        if not lock.ADDMAN_APPROVED:
            self.assertTrue(text.startswith("TEST BUILD"))

    def test_flatpak_engine_folder_gets_the_unlock(self):
        write(os.path.join(self.home, ".var/app/com.prusa3d.PrusaSlicer/config/PrusaSlicer/PrusaSlicer.ini"),
              "[presets]\nprint = Mine\n")
        write(os.path.join(self.home, ".var/app/com.prusa3d.PrusaSlicer/config/PrusaSlicer/print/Mine.ini"),
              "perimeters = 3\n")
        targets = installer.find_targets(self.env, "linux")
        self.install(targets)
        folder = installer.engine_location(targets[0], self.env)[0]
        self.assertFalse(os.path.isfile(os.path.join(folder, "unlock.json")))
        self.unlock()
        self.assertEqual(installer.spread_unlock(targets, self.env), 1)
        self.assertTrue(os.path.isfile(os.path.join(folder, "unlock.json")))
        self.install(targets)
        cmd = installer.read_ini(os.path.join(targets[0].path, "print", "Mine + Shift-LoK.ini"))["post_process"]
        self.assertIn("python3", cmd)
        self.assertIn("--pattern shift", cmd)


class Careful(Base):
    """Cases found by independent reviews: the installer must never damage what it did not make."""

    def test_profiles_of_the_separate_apps_are_not_copied_or_touched(self):
        # profiles made by the older, separate FlatLock / Shift-LoK apps
        targets = self.linux()
        self.unlock()
        old_flat = os.path.join(self.pdir(), "My PETG + FlatLock.ini")
        write(old_flat, "perimeters = 4\npost_process = \"/usr/bin/python3\" \"/home/x/.flatlock/flatlock.py\"\n")
        write(os.path.join(self.pdir(), "Other + Shift-LoK.ini"),
              "perimeters = 4\npost_process = \"/usr/bin/python3\" \"/home/x/.shiftlok/shiftlok.py\"\n")
        write(os.path.join(self.pdir(), "Third.ini"),
              "perimeters = 4\npost_process = \"/usr/bin/python3\" \"/home/x/.flatlock/flatlock.py\"\n")
        before = slurp(old_flat, "rb")
        self.install(targets)
        made = os.listdir(self.pdir())
        self.assertNotIn("Third + FlatLock.ini", made)       # already runs FlatLock
        self.assertNotIn("Third + Shift-LoK.ini", made)
        self.assertEqual(slurp(old_flat, "rb"), before)
        self.assertIn("My PETG + Shift-LoK.ini", made)
        self.assertIn("made by the separate FlatLock or Shift-LoK app", " ".join(self.lines))
        installer.uninstall(targets, self.log, self.env, "linux")
        self.assertTrue(os.path.isfile(old_flat))

    def test_users_own_similar_names_are_never_touched(self):
        targets = self.linux()
        self.unlock()
        prusa_own = os.path.join(self.pdir(), "My PETG + Shift-LoK.ini")
        write(prusa_own, "perimeters = 9\npost_process = \n")
        orca_own = os.path.join(self.odir(), "Mine + FlatLock.json")
        write(orca_own, json.dumps({"from": "User", "name": "Mine + FlatLock", "version": "2.3.1.0",
                                    "wall_loops": "9"}))
        write(orca_own[:-5] + ".info", "sync_info = \nuser_id = 123\nsetting_id = ABC\nbase_id = GP004\nupdated_time = 1\n")
        before = self.all_files()
        self.install(targets)
        for p in (prusa_own, orca_own, orca_own[:-5] + ".info"):
            self.assertEqual(slurp(p, "rb"), before[p], p)
        self.assertTrue(any("left your own profile" in line for line in self.lines), self.lines)
        installer.uninstall(targets, self.log, self.env, "linux")
        self.assertEqual(before, self.all_files())

    def test_reinstall_keeps_edits_and_refreshes_the_command(self):
        targets = [t for t in self.linux() if t.kind != "cura"]
        self.unlock()
        self.install(targets)
        prusa = os.path.join(self.pdir(), "0.20mm NORMAL @TEST + Shift-LoK.ini")
        orca = os.path.join(self.odir(), "0.20mm Standard @Test + FlatLock.json")
        write(prusa, slurp(prusa).replace("perimeters = 3", "perimeters = 7"))
        data = json.loads(slurp(orca))
        data["wall_loops"] = "7"
        write(orca, json.dumps(data))
        info = slurp(orca[:-5] + ".info")
        # same command: nothing is rewritten at all
        snapshot = (slurp(prusa, "rb"), slurp(orca, "rb"))
        self.install(targets)
        self.assertEqual(snapshot, (slurp(prusa, "rb"), slurp(orca, "rb")))
        # Python moved: only the command changes, and each copy keeps its own pattern
        env = dict(self.env, LOKWALLS_PYTHON="/opt/new/python3")
        self.install(targets, env)
        ini = installer.read_ini(prusa)
        self.assertEqual(ini["perimeters"], "7")
        self.assertIn("/opt/new/python3", ini["post_process"])
        self.assertIn("--pattern shift", ini["post_process"])
        self.assertNotIn("/usr/bin/python3", ini["post_process"])
        data = json.loads(slurp(orca))
        self.assertEqual(data["wall_loops"], "7")
        self.assertEqual(len(data["post_process"]), 1)
        self.assertIn("/opt/new/python3", data["post_process"][0])
        self.assertIn("--pattern flat", data["post_process"][0])
        self.assertEqual(info, slurp(orca[:-5] + ".info"))

    def test_refreshing_the_command_keeps_scripts_the_user_added(self):
        targets = [t for t in self.linux() if t.kind == "prusa"]
        self.install(targets)
        prusa = os.path.join(self.pdir(), "0.20mm NORMAL @TEST + FlatLock.ini")
        ini = installer.read_ini(prusa)
        mine = installer.escape_cstyle("/home/me/my script.sh --flag;x")
        write(prusa, slurp(prusa).replace("post_process = " + ini["post_process"],
                                          "post_process = /opt/first.sh;" + ini["post_process"] + ";" + mine))
        env = dict(self.env, LOKWALLS_PYTHON="/opt/new/python3")
        self.install(targets, env)
        parts = installer.split_scripts(installer.read_ini(prusa)["post_process"])
        self.assertEqual(len(parts), 3, parts)
        self.assertEqual(parts[0], "/opt/first.sh")
        self.assertIn("/opt/new/python3", parts[1])
        self.assertEqual(parts[2], mine)

    def test_split_scripts(self):
        self.assertEqual(installer.split_scripts('a;"b;c";d'), ["a", '"b;c"', "d"])
        self.assertEqual(installer.split_scripts('"x \\"y;z\\" w";q'), ['"x \\"y;z\\" w"', "q"])
        self.assertEqual(installer.split_scripts(""), [])

    def test_pattern_of(self):
        self.assertIs(installer.pattern_of('"py" "/h/.lokwalls/lokwalls.py" --pattern flat'), installer.FLAT)
        self.assertIs(installer.pattern_of('"py" "/h/.lokwalls/lokwalls.py" --pattern shift'), installer.SHIFT)
        self.assertIs(installer.pattern_of(installer.escape_cstyle('"py" "C:\\x\\lokwalls.py" --pattern shift')),
                      installer.SHIFT)
        self.assertIsNone(installer.pattern_of('"py" "/h/.shiftlok/shiftlok.py"'))
        self.assertIsNone(installer.pattern_of('/opt/lokwalls-thing.sh --pattern flatter'))

    def test_installing_again_keeps_the_earlier_choices(self):
        sys.path.insert(0, ROOT)
        import install as front
        targets = [t for t in self.linux() if t.kind == "prusa"]
        flat = fl.Settings()
        flat.amplitude = 0.35
        flat.first_wall_scale = 0.0
        shift = sl.Settings()
        shift.raise_walls = "even"
        shift.slow_thick = False
        self.install(targets, flat=flat, shift=shift)
        ini = os.path.join(self.data(), "shiftlok.ini")
        write(ini, slurp(ini).replace("enabled = yes", "enabled = no"))
        old = dict(os.environ)
        os.environ.update(self.env)
        try:
            f, s = front.make_settings()            # nothing chosen this time
            self.assertEqual((s.raise_walls, s.slow_thick, s.enabled), ("even", False, False))
            self.assertEqual((round(f.amplitude, 2), front.surface_name(f)), (0.35, "max"))
            self.assertEqual(front.make_settings(walls="odd")[1].raise_walls, "odd")
        finally:
            os.environ.clear()
            os.environ.update(old)
        self.install(targets, flat=f, shift=s)
        got = sl.load_settings(ini)
        self.assertEqual((got.raise_walls, got.slow_thick, got.enabled), ("even", False, False))
        self.assertEqual(round(fl.load_settings(os.path.join(self.data(), "flatlock.ini")).amplitude, 2), 0.35)

    def test_status_is_read_from_disk_and_from_the_slicers_logs(self):
        targets = self.linux()
        cura = [t for t in targets if t.kind == "cura" and t.path.endswith("5.11")][0]
        prusa = [t for t in targets if t.kind == "prusa"][0]
        self.assertEqual(installer.status(cura, self.env), "not installed")
        self.assertEqual(installer.status(prusa, self.env), "not installed")
        self.install(targets)
        self.assertIn("checked (15 files", " ".join(self.lines))
        self.assertIn("has not loaded it yet", installer.status(cura, self.env))
        self.assertIn("Shift-LoK locked", installer.status(cura, self.env))
        self.assertIn("no export has run them yet", installer.status(prusa, self.env))
        # what Cura writes when it starts with the plug-in in place
        loaded = ("2026-10-08 09:47:22,995 - INFO - [MainThread] UM.PluginRegistry.loadPlugin [540]: "
                  "Loaded plugin LoKWalls 0.2.0\n")
        booted = ("2026-10-08 09:47:41,001 - DEBUG - [MainThread] cura.CuraApplication.run [944]: "
                  "Booting Cura took 18.0 seconds\n")
        # loaded but Cura never finished starting (it may have crashed): NOT confirmed
        write(os.path.join(cura.path, "cura.log"), loaded)
        text = installer.status(cura, self.env)
        self.assertIn("NOT CONFIRMED", text)
        self.assertIsNone(installer.cura_loaded(cura))
        # loaded and Cura finished starting
        write(os.path.join(cura.path, "cura.log"), loaded + booted)
        self.assertIn("loaded 0.2.0 on 2026-10-08 09:47 and finished starting", installer.status(cura, self.env))
        # an earlier good start does not count if the latest start crashed after loading
        write(os.path.join(cura.path, "cura.log"), loaded + booted + loaded.replace("09:47", "10:15"))
        self.assertIn("NOT CONFIRMED", installer.status(cura, self.env))
        # an error about the plug-in after loading it
        write(os.path.join(cura.path, "cura.log"), loaded + "2026-10-08 09:47:30,000 - ERROR - [MainThread] "
              "LoKWallsPlugin._addSettings [1]: LoKWalls could not add its settings\n" + booted)
        self.assertIn("logged an error", installer.status(cura, self.env))
        write(os.path.join(cura.path, "cura.log"), loaded + booted)
        # and what the engines write when a slicer runs them
        write(os.path.join(self.data(), "flatlock.log"), "2026-10-08 10:01:02  part.gcode: FlatLock: x\n")
        write(os.path.join(self.data(), "shiftlok.log"), "2026-10-08 11:01:02  part.gcode: LOCKED\n")
        self.assertIn("the engines last ran on 2026-10-08 11:01:02", installer.status(prusa, self.env))
        # a damaged copy is noticed
        os.remove(os.path.join(self.data(), "lokwalls.py"))
        self.assertIn("engines are missing", installer.status(prusa, self.env))
        os.remove(os.path.join(installer.plugin_dir(cura), "shiftlok_engine.py"))
        self.assertIn("incomplete", installer.status(cura, self.env))

    def test_removing_one_slicer_keeps_the_engine_the_others_use(self):
        targets = self.linux()
        self.install(targets)
        installer.uninstall([t for t in targets if t.kind == "cura"], self.log, self.env, "linux")
        self.assertTrue(os.path.isfile(os.path.join(self.data(), "lokwalls.py")))
        installer.uninstall([t for t in targets if t.kind == "prusa"], self.log, self.env, "linux")
        self.assertTrue(os.path.isfile(os.path.join(self.data(), "lokwalls.py")))   # OrcaSlicer still uses it
        installer.uninstall([t for t in targets if t.kind == "orca"], self.log, self.env, "linux")
        self.assertFalse(os.path.exists(self.data()))

    def test_pin_mode_is_written_and_kept(self):
        targets = [t for t in self.linux() if t.kind == "prusa"]
        self.install(targets)
        ini = os.path.join(self.data(), "pinlok.ini")
        self.assertIn("mode = potato", slurp(ini))
        self.assertEqual(installer.saved_pin_mode(self.env), "potato")
        installer.install(targets, fl.Settings(), sl.Settings(), self.log, self.env, pin_mode="performance")
        self.assertIn("mode = performance", slurp(ini))
        self.assertEqual(installer.saved_pin_mode(self.env), "performance")
        self.install(targets)                       # no mode chosen: the earlier choice stays
        self.assertIn("mode = performance", slurp(ini))
        import importlib.util
        spec = importlib.util.spec_from_file_location("pl_installed", os.path.join(self.data(), "pinlok_engine.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.load_settings(ini).mode, "performance")

    def test_remove_leaves_other_files_in_the_folder(self):
        shared = os.path.join(self.home, "my scripts")
        env = dict(self.env, LOKWALLS_HOME=shared)
        write(os.path.join(shared, "my_other_script.py"), "print('mine')\n")
        targets = [t for t in self.linux() if t.kind == "prusa"]
        self.install(targets, env)
        self.assertTrue(os.path.isfile(os.path.join(shared, "lokwalls.py")))
        ini = installer.read_ini(os.path.join(self.pdir(), "My PETG + FlatLock.ini"))
        self.assertIn("my scripts", ini["post_process"])
        installer.uninstall(targets, self.log, env, "linux")
        self.assertEqual(os.listdir(shared), ["my_other_script.py"])

    def test_settings_files_keep_a_hand_edited_start_layer(self):
        targets = [t for t in self.linux() if t.kind == "prusa"]
        self.install(targets)
        for name in ("flatlock.ini", "shiftlok.ini"):
            ini = os.path.join(self.data(), name)
            write(ini, slurp(ini).replace("start_layer = 2", "start_layer = 5"))
        shift = sl.Settings()
        shift.raise_walls = "even"
        self.install(targets, shift=shift)
        got = sl.load_settings(os.path.join(self.data(), "shiftlok.ini"))
        self.assertEqual((got.start_layer, got.raise_walls), (5, "even"))
        self.assertEqual(fl.load_settings(os.path.join(self.data(), "flatlock.ini")).start_layer, 5)

    def test_orca_makers_with_the_same_base_file_name(self):
        self.linux()
        orca = os.path.join(self.home, ".config/OrcaSlicer")
        # a second maker whose common file says something different; "Aaa" sorts first
        write(os.path.join(orca, "system/Aaa/process/fdm_process_common.json"), json.dumps({
            "type": "process", "name": "fdm_process_common", "from": "system", "instantiation": "false",
            "wall_loops": "8", "post_process": ["/opt/aaa.sh"]}))
        # and our maker's own base runs a script of its own
        write(os.path.join(orca, "system/Test/process/fdm_process_common.json"), json.dumps({
            "type": "process", "name": "fdm_process_common", "from": "system", "instantiation": "false",
            "wall_loops": "2", "post_process": ["/opt/test.sh"]}))
        targets = [t for t in installer.find_targets(self.env, "linux") if t.kind == "orca"]
        self.install(targets)
        std = json.loads(slurp(os.path.join(self.odir(), "0.20mm Standard @Test + FlatLock.json")))
        self.assertEqual(std["wall_loops"], "4")                  # 2 from Test (raised to 4), not 8 from Aaa
        self.assertEqual(std["post_process"][0], "/opt/test.sh")
        self.assertEqual(len(std["post_process"]), 2)
        mine = json.loads(slurp(os.path.join(self.odir(), "Mine + FlatLock.json")))
        self.assertEqual(mine["post_process"][0], "/opt/test.sh")   # inherited script kept
        self.assertEqual(mine["wall_loops"], "6")


class CuraPackageRecord(Base):
    """Cura lists a plug-in under Marketplace > Manage only if packages.json says so, and only
    finds it at plugins/<id>/<id>. (Found with the Hybrid Supports plug-in, 0.1.1 to 0.1.2.)"""

    def cura(self):
        targets = self.linux()
        return [t for t in targets if t.kind == "cura" and t.path.endswith("5.11")][0]

    def record(self, cura):
        return json.loads(slurp(os.path.join(cura.path, "packages.json")))

    def test_install_writes_the_layout_and_the_record_cura_itself_writes(self):
        cura = self.cura()
        write(os.path.join(cura.path, "packages.json"), json.dumps({
            "version": 1, "installed": {"Other": {"package_info": {"package_id": "Other"}}},
            "to_remove": ["LoKWalls", "Keep"], "to_install": {"LoKWalls": {"x": 1}, "Else": {}},
            "dismissed": ["d"]}))
        self.install([cura])
        folder = installer.plugin_dir(cura)
        self.assertTrue(folder.endswith(os.path.join("plugins", "LoKWalls", "LoKWalls")))
        self.assertTrue(os.path.isfile(os.path.join(folder, "__init__.py")))
        self.assertFalse(os.path.isfile(os.path.join(cura.path, "plugins", "LoKWalls", "plugin.json")))
        rec = self.record(cura)
        info = rec["installed"]["LoKWalls"]["package_info"]
        self.assertEqual((info["package_id"], info["package_type"], info["package_version"], info["sdk_version"]),
                         ("LoKWalls", "plugin", "0.2.0", "8.0.0"))
        self.assertEqual(info["display_name"], "FlatLock + Shift-LoK")
        self.assertIn("author_id", info["author"])
        self.assertIn("Other", rec["installed"])                  # other packages kept
        self.assertEqual(rec["to_remove"], ["Keep"])               # a stale "remove us" is cleared
        self.assertEqual(list(rec["to_install"]), ["Else"])        # and a stale "install us"
        self.assertEqual(rec["dismissed"], ["d"])
        self.assertTrue(os.path.isfile(os.path.join(cura.path, "packages.json.bak")))
        self.assertTrue(installer.registered(cura))
        self.assertNotIn("NOT in Cura's package record", installer.status(cura, self.env))

    def test_install_without_a_record_file_and_reinstall(self):
        cura = self.cura()
        self.assertFalse(os.path.exists(os.path.join(cura.path, "packages.json")))
        self.install([cura])
        self.assertTrue(installer.registered(cura))
        self.assertFalse(os.path.exists(os.path.join(cura.path, "packages.json.bak")))   # nothing to back up
        self.install([cura])
        self.assertEqual(list(self.record(cura)["installed"]), ["LoKWalls"])

    def test_an_older_flat_copy_is_replaced(self):
        cura = self.cura()
        flat = os.path.join(cura.path, "plugins", "LoKWalls")
        write(os.path.join(flat, "plugin.json"), "{}")
        write(os.path.join(flat, "__init__.py"), "")
        self.assertIn("older flat copy", installer.status(cura, self.env))
        self.install([cura])
        self.assertFalse(os.path.exists(os.path.join(flat, "plugin.json")))
        self.assertTrue(os.path.isfile(os.path.join(installer.plugin_dir(cura), "plugin.json")))

    def test_an_unreadable_record_is_left_alone(self):
        cura = self.cura()
        write(os.path.join(cura.path, "packages.json"), "{not json")
        self.install([cura])
        self.assertEqual(slurp(os.path.join(cura.path, "packages.json")), "{not json")
        self.assertTrue(os.path.isfile(os.path.join(installer.plugin_dir(cura), "__init__.py")))
        self.assertIn("could not be read", " ".join(self.lines))

    def test_remove_takes_out_the_files_and_only_our_record(self):
        cura = self.cura()
        write(os.path.join(cura.path, "packages.json"), json.dumps({
            "version": 1, "installed": {"Other": {"package_info": {"package_id": "Other"}}}}))
        self.install([cura])
        installer.uninstall([cura], self.log, self.env, "linux")
        self.assertFalse(os.path.exists(os.path.join(cura.path, "plugins", "LoKWalls")))
        self.assertEqual(list(self.record(cura)["installed"]), ["Other"])
        self.assertEqual(installer.status(cura, self.env), "not installed")

    def test_status_notices_a_missing_record(self):
        cura = self.cura()
        self.install([cura])
        rec = self.record(cura)
        del rec["installed"]["LoKWalls"]
        write(os.path.join(cura.path, "packages.json"), json.dumps(rec))
        self.assertIn("NOT in Cura's package record", installer.status(cura, self.env))

    def test_unlock_reaches_the_new_folder(self):
        cura = self.cura()
        self.install([cura])
        self.unlock()
        self.assertEqual(installer.spread_unlock([cura], self.env), 1)
        self.assertTrue(os.path.isfile(os.path.join(installer.plugin_dir(cura), "unlock.json")))


class Icons(unittest.TestCase):
    """Cura crashes while starting if an icon has fill= on its root <svg> tag (Cura adds its own)."""

    def test_our_icons_are_safe(self):
        self.assertEqual(installer.icon_fault(installer.PLUGIN_SRC), "")

    def test_root_fill_is_refused_and_nothing_written(self):
        src = tempfile.mkdtemp()
        try:
            for n in os.listdir(installer.PLUGIN_SRC):
                p = os.path.join(installer.PLUGIN_SRC, n)
                if os.path.isfile(p):
                    shutil.copy(p, src)
            with open(os.path.join(src, "epoxylok.svg"), "w") as fh:
                fh.write('<svg xmlns="http://www.w3.org/2000/svg" fill="#000"><path d="M0 0h1v1z"/></svg>')
            self.assertIn("root <svg>", installer.icon_fault(src))
            cura = os.path.join(src, "cura", "5.13")
            os.makedirs(cura)
            old, installer.PLUGIN_SRC = installer.PLUGIN_SRC, src
            lines = []
            try:
                ok = installer.install_cura(installer.Target("cura", "Cura 5.13", cura), lines.append)
            finally:
                installer.PLUGIN_SRC = old
            self.assertFalse(ok)
            self.assertIn("Nothing was written", " ".join(lines))
            self.assertEqual(os.listdir(cura), [])
        finally:
            shutil.rmtree(src)


class Copies(unittest.TestCase):
    """The Cura plug-in must carry exact copies (run tools/sync_engine.py)."""

    def test_plugin_copies_match(self):
        for src, name in installer.PLUGIN_COPIES:
            with open(src, "rb") as a, open(os.path.join(installer.PLUGIN_SRC, name), "rb") as b:
                self.assertEqual(a.read(), b.read(), "run tools/sync_engine.py (%s)" % name)

    def test_versions_agree(self):
        from lokwalls import __build_date__, __version__
        self.assertEqual((fl.__version__, fl.__build_date__), (__version__, __build_date__))
        self.assertEqual((sl.__version__, sl.__build_date__), (__version__, __build_date__))
        meta = json.loads(slurp(os.path.join(installer.PLUGIN_SRC, "plugin.json")))
        self.assertEqual(meta["version"], __version__.split("-")[0])

    def test_the_lock_holds_no_code(self):
        text = slurp(os.path.join(ROOT, "lokwalls", "lock.py"))
        self.assertFalse(CODE in text, "the code itself must not be in lock.py")
        self.assertTrue(lock.check(CODE))


class Escaping(unittest.TestCase):
    def test_prusaslicer_escaping(self):
        self.assertEqual(installer.escape_cstyle("/opt/a.sh"), "/opt/a.sh")
        self.assertEqual(installer.escape_cstyle('"/usr/bin/python3" "/home/me/.lokwalls/lokwalls.py" --pattern flat'),
                         '"\\"/usr/bin/python3\\" \\"/home/me/.lokwalls/lokwalls.py\\" --pattern flat"')
        self.assertEqual(installer.escape_cstyle('"C:\\Py\\python.exe" "C:\\x y\\lokwalls.py"'),
                         '"\\"C:\\\\Py\\\\python.exe\\" \\"C:\\\\x y\\\\lokwalls.py\\""')

    def test_double_click_launchers(self):
        for name in ("Install-Linux.sh", "Install-Mac.command", "EpoxyLoK-Linux.sh", "EpoxyLoK-Mac.command"):
            path = os.path.join(ROOT, name)
            self.assertTrue(os.path.isfile(path), name)
            with open(path, "rb") as fh:
                data = fh.read()
            self.assertTrue(data.startswith(b"#!/bin/sh\n"), name)
            self.assertNotIn(b"\r", data, name)
            if os.name == "posix":
                self.assertTrue(os.access(path, os.X_OK), "%s is not executable" % name)
        for name, script in (("Install-Windows.bat", b"install.py"), ("EpoxyLoK-Windows.bat", b"epoxy.py")):
            with open(os.path.join(ROOT, name), "rb") as fh:
                data = fh.read()
            self.assertIn(script, data)
            if os.name == "posix":         # (a Windows checkout converts line ends by itself)
                self.assertEqual(data.count(b"\r\n"), data.count(b"\n"), "%s needs CRLF line ends" % name)

    def test_installer_cli(self):
        home = tempfile.mkdtemp()
        try:
            env = dict(os.environ, LOKWALLS_FAKE_HOME=home, HOME=home, XDG_CONFIG_HOME=os.path.join(home, "c"),
                       XDG_DATA_HOME=os.path.join(home, "d"), APPDATA=os.path.join(home, "a"))
            r = subprocess.run([sys.executable, os.path.join(ROOT, "install.py"), "--version"],
                               capture_output=True, text=True, env=env)
            self.assertIn(fl.__version__, r.stdout)
            r = subprocess.run([sys.executable, os.path.join(ROOT, "install.py"), "--unlock", "11111"],
                               capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("does not unlock", r.stdout)
            r = subprocess.run([sys.executable, os.path.join(ROOT, "install.py"), "--unlock", CODE],
                               capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("Shift-LoK is unlocked on this computer", r.stdout)
            self.assertIn("thanks to ADDMAN", r.stdout)
            self.assertTrue(lock.is_unlocked(env={"LOKWALLS_FAKE_HOME": home}))
        finally:
            shutil.rmtree(home)


if __name__ == "__main__":
    unittest.main()
