# Changelog

All notable changes to LoK Walls (FlatLock + Shift-LoK). Versions follow [Semantic Versioning](https://semver.org/).

## [0.2.0-wip] - 2026-10-08

**Private test build. Work in progress: many features may be broken. Not printed on a real printer. ADDMAN has not been asked about Shift-LoK yet.**

### Added
- **Research paper** "A Bonding Experience" in `paper/` (also published separately). PinLoK pin tops now end 1.5 / 2.5 layers below the nozzle (half-way through a layer), which tripled the simulated gain in a crack-running pull; PinLoK numbers corrected to one consistent simulation run.
- **PinLoK** (pinned infill, 13 Oct 2026): every few layers plastic is pushed down into the open gaps of Grid infill, A and B halves taking turns. Modes potato (default: small quick pins for stock printers), balanced and performance. Works in Cura (Walls > Pinned Infill), as "+ PinLoK" PrusaSlicer/OrcaSlicer profiles (Grid 35 %), from the runner (`--pattern pins`, or `--pins` after FlatLock/Shift-LoK) and by hand. Settings in `~/.lokwalls/pinlok.ini`. The viewer shows pins and checks them. [HOW_PINLOK_WORKS.md](HOW_PINLOK_WORKS.md).
- FlatLock and Shift-LoK merged into one app: one installer, one Cura plug-in ("LoKWalls") with an *Interlocking Wall Pattern* drop-down, one runner for PrusaSlicer and OrcaSlicer (`--pattern flat|shift`). A file processed by one pattern is skipped by the other.
- Shift-LoK lock: ships locked, unlocks permanently with a five-digit code (SHA-256 fingerprint only, nothing sent anywhere). Test code in this build only. Thank-you screen for ADDMAN shown once after unlocking. Courtesy lock, not protection.
- Cura plug-in installed as a proper Cura package (`plugins/LoKWalls/LoKWalls/` plus a `packages.json` record, backup kept once); stale remove/install entries cleared; older flat copies replaced; stricter **Check** (needs Cura's "Booting Cura took" after loading); one-time message in Cura saying where the setting is.
- Installer: "+ FlatLock" and "+ Shift-LoK" profile copies, profiles from the older separate apps left alone, unlock from the window or `--unlock`.
- G-code viewer (`view.py`, `lokwalls/viewer.py`, `lokwalls/gview.py`, [VIEWER.md](VIEWER.md)): 3D view, cut with a plane at any angle, cross-section of the beads, original-side-by-side, colour by feature / height / width / flow / speed / layer, self-checks and original-against-processed checks, runs the independent checkers. Launchers for Linux, Mac and Windows and a button in the installer.
- RESEARCH.md, PUBLISHING.md, ADDMAN_LETTER.md (draft, unsent).
- Strength-model explorations: `explore.py` (other stagger patterns), `squish.py` (Squish-LoK idea), `wide.py` (wide inner beads), `keylok.py` and `brittle.py` (Squish-KeyLoK); RESEARCH.md sections 10 to 12. ADDMAN letter rewritten (informal, individual, never charging for Shift-LoK).
- 190 automated tests.

### Added (23 Dec 2026, TEST15)
- **EpoxyLoK tubes** (engine 0.3.1-wip from the separate EpoxyLoK project): upright holes to fill with epoxy or M3 rod after printing.
  - **Cura:** part of the LoK Walls plug-in. Tool-bar icon (with an "Open control panel" button beside it) and Extensions menu entries open the standard movable, resizable control panel (panel version 2, with the click fix). Add tubes / Check slice / Remove tubes; settings shared with the stand-alone EpoxyLoK plug-in ("epoxylok/" preferences). The installer copies the engine into `epoxylok/` inside the plug-in, refuses an icon with `fill=` on its root `<svg>` (Cura would crash at start), and warns if the stand-alone EpoxyLoK is also installed. `tools/sync_engine.py` keeps the copies in step.
  - **PrusaSlicer / OrcaSlicer:** **EpoxyLoK tubes…** in the installer, `epoxy.py` and `EpoxyLoK-*` launchers: a window that writes the model with its holes as a negative volume, as a PrusaSlicer project and as an OrcaSlicer project, plus the tubes STL and the plan, and checks the sliced G-code. Progress, running time and Cancel. Needs numpy.
  - Tests: EpoxyLoK's 49 engine tests and 7 window tests in `tests/epoxylok`; real Cura 5.13.0 and 5.14.0 panel test through the LoK Walls installer (42 of 42 each); real CuraEngine 19 of 19; real PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 command lines 16 of 16 (tubed files pass, controls without tubes fail).
- `pyproject.toml` now also lists the `pinlok` package (it was missing) and `epoxylok`.

### Fixed (24 Oct 2026)
- PinLoK sizes each pin by the real room under its opening; in leaning gaps (Cubic, Gyroid, Honeycomb ...) pins could otherwise have been bigger than the space below them. Never below the bed. Grid unchanged.

### Added (24 Oct 2026)
- Experimental PinLoK `zone` setting (all / rim / corners, `zone_width`), PrusaSlicer/OrcaSlicer only. In the model the gain falls at least as fast as the plastic saved.
- Which infill pins best on real G-code (Grid or Triangles 30 to 35 %), and a correction: with perfectly touching beads pinned Grid is no stronger per gram than solid infill (RESEARCH.md 17.10).
- RESEARCH.md section 17: 13 infill types, thermal mass, rim and corner pins, chamber shapes (incl. slanted and crossed bores), new prior art. Strength model: bending load, `pinzone.py`, `chambers.py`.

### Fixed
- PinLoK added no pins at all to OrcaSlicer files with object labels (Klipper `EXCLUDE_OBJECT`), because OrcaSlicer closes the label only after the next layer's marker. Pins now go straight after the label end when only harmless commands (fan, extruder reset, speed limits) came in between; anything else there (a pause, homing, an unknown macro) still means that layer gets no pins. Found while testing the public FlatLock + PinLoK app (23 Oct 2026), independently reviewed. New fixtures: Grid 35 % cubes from PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1.
- PinLoK's settings and log folder now follows its installed copy (a Flatpak slicer cannot see `~/.lokwalls`).
- The viewer counts pins that come after the next layer's marker as belonging to the layer just printed.

### Changed
- Settings folder is now `~/.lokwalls`.
- PATENTS.md and the README now describe Shift-LoK as locked pending ADDMAN's permission.

### Known gaps
- No real-world print, strength test or firmware test. FlatLock shows no strength gain in the model.
- Profiles not tried inside the OrcaSlicer or PrusaSlicer windows; macOS, Windows, Flatpak untested; workflows never run.

## Earlier, as separate apps

FlatLock 0.1.1-wip was released separately before this merge. The Shift-LoK history follows.

### Shift-LoK 0.1.0-wip - 2026-10-06 - 2026-10-06

First public proof of concept. **Work in progress: many features may be broken. Not yet printed on a real printer. Not offered for use in the United States ([PATENTS.md](PATENTS.md)).**

### Added
- Engine that rewrites finished G-code so that every other inner wall is printed half a layer higher than its neighbours: raised walls are moved to the end of their layer, the first raised bead of a wall gets 1.5 times the plastic (and is slowed), the last gets half and ends the wall flat.
- Reads G-code from Cura, PrusaSlicer and OrcaSlicer (including Bambu-style comments, relative and absolute extrusion, `G2`/`G3` arcs, firmware retraction, Klipper and Marlin "cancel object" markers).
- Safety rules: outer wall never touched; only walls with the same wall straight below and above are raised; the nozzle is never lowered; raised walls keep the slicer's retraction, speed, acceleration and pressure-advance settings; the file is left untouched on any error or doubt; self-checks on wall length and plastic.
- Cura 5 plug-in with three settings in the Walls section and an Extensions menu entry.
- Installer (window and terminal) with double-click launchers for Linux, macOS and Windows. It installs the Cura plug-in, creates "+ Shift-LoK" profile copies for PrusaSlicer and OrcaSlicer, reads its own work back, and has Check and Remove buttons.
- `tools/verify.py`, an independent checker with its own G-code reader (ten checks), `tools/crosssection.py` for drawings, `tools/cura_selftest` for an end-to-end test inside a real Cura, and `tools/strength_sim`, a strength model of the wall cross-section.
- Automated tests, including G-code made by the three real slicers and one test for each fault an independent review found before release.
- [PATENTS.md](PATENTS.md).

### Known gaps
- No real-world print, strength test or firmware test.
- Profiles not yet tried inside the OrcaSlicer or PrusaSlicer windows; macOS, Windows and Flatpak untested.
- See "Known limitations" and "Tested and not tested" in the README.
