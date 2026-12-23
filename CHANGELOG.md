# Changelog

All notable changes to LoK Walls. Versions follow [Semantic Versioning](https://semver.org/).

## [0.3.0-wip] - 2026-12-23

**Work in progress. Not printed. Every strength figure comes from a computer model.**

### Changed
- **One app.** LoK Walls now takes in the separate FlatLock + PinLoK app (PrusaSlicer and OrcaSlicer) and the EpoxyLoK Cura plug-in: one installer, one Cura plug-in ("LoKWalls"), one runner, one repository. Settings folder `~/.lokwalls`; Cura menu **Extensions > LoK Walls**.
- **Half-layer staggered walls (Shift-LoK) are not in this app.** Its engine and all its settings are gone from the installer, the Cura plug-in and the runner. The technique is patented by ADDMAN ([PATENTS.md](PATENTS.md)). Nothing in LoK Walls changes the height of a bead; the G-code viewer now flags any raised bead.
- The installer window has three cards: FlatLock, PinLoK and EpoxyLoK (with a button for the PrusaSlicer/OrcaSlicer tubes window).
- Leftovers of earlier private test builds are cleaned up: Install removes their old engine files; Remove also takes out old "+ Shift-LoK" profile copies, and **Check** points them out. If such a profile is used anyway, the runner leaves the G-code exactly as the slicer made it and says why.
- The G-code viewer, issue forms and docs come from the FlatLock + PinLoK app (made for a public release). The research notes keep everything, including the brick-layer runs the other ideas were measured against.

### Added
- `tools/cura_selftest/run.sh`: installs LoK Walls with its own installer into a throwaway Cura and slices a model with FlatLock and PinLoK.
- `tools/strength_sim/infillcmp.py` and its results (from FlatLock + PinLoK).

### Tested
- 120 automated tests and 56 EpoxyLoK tests.
- Real Cura 5.13.0 and 5.14.0: FlatLock and PinLoK applied on save (not twice on a second save, viewer checks pass, FlatLock's independent checker passes); EpoxyLoK panel 42 of 42 checks in each.
- Real PrusaSlicer 2.8.1 command line with the installer's "+ FlatLock" and "+ PinLoK" profiles; EpoxyLoK project files in PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 (16 of 16 with controls).

### Known gaps
- No real print, strength test or firmware test. Cura with a real mouse; a drag straight after the EpoxyLoK panel opens; EpoxyLoK with FlatLock or PinLoK on one print; the slicers' windows; macOS, Windows, Flatpak; the GitHub workflows.

## Earlier, as separate apps

### EpoxyLoK (Cura plug-in) 0.3.1-wip - 2026-12-23

The engine and the Cura control panel came from this separate project; it was first built into the private LoK Walls test builds the same day (Cura tool-bar icon, the standard movable, resizable control panel with the click fix, installer copies with a check for icons that would crash Cura, real-Cura tests in 5.13 and 5.14).

### FlatLock + PinLoK 0.2.0-wip - 2026-12-23

**Work in progress. Not printed. Strength figures are simulated.**

Added:
- **EpoxyLoK tubes** (engine 0.3.1-wip from the separate EpoxyLoK project): a window (**EpoxyLoK tubes…** in the installer, `epoxy.py`, `EpoxyLoK-Linux.sh` / `-Mac.command` / `-Windows.bat`) that plans upright holes to fill with epoxy or M3 rod after printing, writes the model with the holes as negative volumes as a PrusaSlicer project and an OrcaSlicer project (plus the tubes STL and the plan), and checks the sliced G-code. Progress, running time and Cancel while it works. Needs numpy; without it, it says how to get it. [HOW_EPOXYLOK_WORKS.md](HOW_EPOXYLOK_WORKS.md).
- `tests/epoxylok`: 56 tests (engine and window work), and `run_slicers.py`, which slices the project files with the real PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 command lines and checks them against controls without tubes (16 of 16 as expected).
- EpoxyLoK patent notes for US users in [PATENTS.md](PATENTS.md#epoxylok-tubes).

### FlatLock + PinLoK 0.1.1-wip - 2026-10-24

**Work in progress. Not printed. Strength figures are simulated.**

Fixed:
- PinLoK sizes each pin by the real room under its opening (every spot of the opening has its own floor). In infill whose gaps lean or narrow lower down (Cubic, Gyroid, Honeycomb ...) pins could otherwise have been bigger than the space below them (Cubic 35 %: 3527 mm3 of pins before, 2827 now). The floor is never taken below the bed. Grid results are unchanged.

Added:
- Experimental `zone` setting: pins in all gaps (default), only near the walls (`rim`) or only near corners (`corners`), with `zone_width` in mm. In `pinlok.ini` or `--zone` / `--zone-width`. In the model the gain falls at least as fast as the plastic saved: see HOW_PINLOK_WORKS.md.
- Research (RESEARCH.md section 10): which of 13 infill types leave room for pins and how much plastic they take; thermal-mass idea; rim and corner pins; pin chamber shapes (nail heads, funnel, slanted and crossed bores, sliding load); new prior art (TU Delft 2025 thesis, ORNL 2022 and 2023).
- Strength model: bending load (`mode="bend"`), `pinzone.py` (where pins go) and `chambers.py` (chamber shapes), with results.
- Which infill pins best, on real sliced G-code (`planes.py`, `realslice.py`): Grid or Triangles at 30 to 35 %. **Correction:** a model with perfectly touching beads finds pinned Grid no stronger per gram than solid infill; the earlier +21 to +27 % depends on rounded beads touching less than their full width. README and HOW_PINLOK_WORKS.md say so.
- 2 new tests (110).

### FlatLock + PinLoK 0.1.0-wip - 2026-10-23

First release of this app. **Work in progress: many features may be broken. Not printed on a real printer. Every strength figure comes from a computer model.**

Added:
- **PinLoK** (pinned infill): every few layers plastic is pushed down into the open gaps of Grid infill, A and B halves taking turns, pin tops ending half-way through a layer. Modes potato (default, for stock printers), balanced and performance. Respects Klipper and Marlin cancel-object labels; refuses multi-extruder files and Bambu labels. [HOW_PINLOK_WORKS.md](HOW_PINLOK_WORKS.md).
- **FlatLock** (fat and thin inner walls, swapping every layer). [HOW_FLATLOCK_WORKS.md](HOW_FLATLOCK_WORKS.md).
- Installer for **PrusaSlicer and OrcaSlicer** (window and terminal, double-click launchers for Linux, macOS and Windows): makes "+ FlatLock" and "+ PinLoK" copies of your profiles, never edits your own, leaves profiles of the author's other apps alone. Settings and logs in `~/.lokwalls`.
- One runner the slicers call: ``--pattern flat|pins`` (`--pattern flat --pins` runs both).
- G-code viewer: 3D, cut at any angle, cross-section, pins shown as pink dots, checks of the processed file against the original. [VIEWER.md](VIEWER.md).
- PinLoK strength model ([tools/strength_sim](tools/strength_sim/README.md)) and its results.
- [RESEARCH.md](RESEARCH.md), [PATENTS.md](PATENTS.md); the full story is the paper [A Bonding Experience](https://github.com/The-Dorkknight/a-bonding-experience).
- 108 automated tests, including real PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 Grid-infill files.

Fixed (found while testing that release):
- PinLoK added no pins at all to OrcaSlicer files with object labels (Klipper `EXCLUDE_OBJECT`), because OrcaSlicer closes the label only after the next layer has started. Pins now go straight after the label closes, as long as only harmless commands (fan, extruder reset, speed limits) came in between; anything else, such as a pause or homing in custom layer-change G-code, means that layer gets no pins. Reviewed independently.
- PinLoK's settings and log folder now follows its installed copy (it used to look in a fixed folder, which a Flatpak slicer cannot see).
- The viewer counts pins that come after the next layer's marker as belonging to the layer just printed.

Known gaps:
- No real-world print, strength test or firmware test. FlatLock shows no strength gain in the model.
- Profiles not tried inside the OrcaSlicer or PrusaSlicer windows; macOS, Windows, Flatpak untested; workflows never run.

### LoK Walls private test builds 0.2.0-wip - October to December 2026

Not published. FlatLock and PinLoK in one Cura plug-in with an *Interlocking Wall Pattern* drop-down and a *Pinned Infill* switch, the installer with the Cura package record (`plugins/LoKWalls/LoKWalls/` and `packages.json`, never overwriting a damaged file, the **Check** button that wants "Booting Cura took"), the G-code viewer and the strength-model explorations now in `tools/strength_sim` (`explore.py`, `squish.py`, `wide.py`, `keylok.py`, `brittle.py`). These builds also carried a Shift-LoK engine, which this release leaves out.

### FlatLock 0.1.1-wip

FlatLock was first released on its own (separate app, same author, same licence). Its profiles are left alone by this installer.
