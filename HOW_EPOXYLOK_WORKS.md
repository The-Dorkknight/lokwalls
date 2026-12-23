<!--
Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
-->
# How EpoxyLoK works (PrusaSlicer and OrcaSlicer)

**WORK IN PROGRESS. Simulated only: nothing has been printed, filled or pulled.** Epoxy does not make a part
stronger before a crack. **If you are in the US, read [PATENTS.md](PATENTS.md#epoxylok-tubes) before use.**

EpoxyLoK leaves a few upright holes ("tubes") in a part. After printing you fill them with thin epoxy, or
slide in M3 threaded rod and lock it with epoxy plugs, so the part can still hang together if a layer
cracks right across. It comes from the separate EpoxyLoK project (engine 0.3.1-wip). In LoK Walls it is a **control panel in
Cura** and a **window for PrusaSlicer and OrcaSlicer**; FlatLock, Shift-LoK and PinLoK do not use it, and it
does not use them.

## In Cura

Install LoK Walls into Cura as usual. Load a model: the EpoxyLoK icon appears in the tool bar on the left
(Cura hides plug-in icons until a model is loaded). Click it, or use **Extensions > FlatLock + Shift-LoK >
EpoxyLoK: control panel...**. The panel is a normal window: move it, resize it, keep it open while you work.

![The EpoxyLoK control panel in Cura 5.14](docs/images/epoxylok-cura-panel.webp)

- **Add tubes** puts an "EpoxyLoK tubes" cutting mesh into the scene. Your model is never changed; layer
  height, line width and walls are read from its settings.
- Slice, then **Check slice** reads Cura's own result and says, tube by tube, whether every hole is open
  and walled.
- **Remove tubes** takes only the tubes away. If Cura offers auto-support for "EpoxyLoK tubes", say no.
- Settings are kept under the same names as the stand-alone EpoxyLoK plug-in. If both are installed you
  see two EpoxyLoK icons; remove one.

![Check slice in Cura 5.14](docs/images/epoxylok-cura-check.webp)

## In PrusaSlicer and OrcaSlicer

![The EpoxyLoK window](docs/images/epoxylok-window.webp)

1. Open **EpoxyLoK tubes…** in the installer window, or double-click `EpoxyLoK-Linux.sh` /
   `EpoxyLoK-Mac.command` / `EpoxyLoK-Windows.bat` (you can drop a model `.stl` on them).
2. **Model STL…**, then set **Layer height**, **Wall line width** and **Walls** to what you will slice with
   (they decide where the recesses go and how far apart the tubes must be). Press **Make tubes**.
   Progress and a running time show while it works; **Cancel** stops it.
3. Next to the model you get four files:

| File | What it is |
|---|---|
| `part-tubes-prusaslicer.3mf` | the model with the tubes already set as a **negative volume**. Open it in PrusaSlicer |
| `part-tubes-orcaslicer.3mf` | the same for OrcaSlicer (a **negative part**) |
| `part-tubes.stl` | only the tubes, in the model's own coordinates, to add by hand |
| `part-tubes.json` | the plan. Keep it: the check needs it |

   The 3MF files carry only shapes, so your printer, filament and print settings stay as they are. The
   part lands with its middle at X 100 Y 100; press **A** (arrange) if your bed is smaller. Move and turn
   the whole object as you like, but **never the tubes on their own**.
4. Slice and save the G-code, then press **Check sliced G-code…**. It finds the part in the file and
   checks every tube, layer by layer: a hole that is open, a wall round it, the recesses stepping out,
   and for staples both links clear. A tube that is not right is named, with the height where it goes wrong.

![A layer sliced by OrcaSlicer 2.3.1 from the -orcaslicer.3mf (left) and the same part without tubes (right)](docs/images/epoxylok-orca-layer.webp)

## What the settings do

| Setting | Meaning |
|---|---|
| Filled with | **Epoxy** (2 mm holes with small recesses, so cured epoxy is locked in even if it does not stick) or **M3 threaded rod** (straight 3.2 mm holes with a taper at each end for an epoxy plug, or 2.5 mm holes to screw the rod into) |
| Tubes | **Separate**, or **stapled pairs**: a groove in the top face and a buried link at the bottom join two tubes into one closed loop (epoxy only) |
| Placement | near the outside, or spread evenly |
| Bottom | closed (a skin under each tube), or open (stand the part on tape when filling) |
| Most tubes, Tube diameter, Closest spacing, Shortest tube | what they say. Too short a part gets no tubes and the window says why |

Everything else keeps the engine's defaults. The command line has all of them:
`python3 epoxy.py --help`, for example `python3 epoxy.py part.stl -o tubes.stl --json plan.json --join pairs`
and `python3 epoxy.py --check part.gcode --tubes plan.json`.

## Filling

Separate tubes: fill each from the bottom up with a syringe. Staples: inject into one leg from the bottom
until epoxy rises in the other, then flood the top groove last. M3 rod with plugs: tape over the bottom
hole, fill the bottom taper, push the rod in, let it set, then fill the top taper. Clean the oil off the
rod first.

## Rough figures (simulated only)

For the 60 × 20 × 40 mm test bar with 4 tubes of 2 mm the engine says: after a layer has cracked right
across, about 635 N if the epoxy still sticks and about 444 N if it has let go; M3 rod with plugs about
3572 N even if the epoxy never sticks (the rod itself breaks at about 2110 N each, class 4.8). These are
the EpoxyLoK model's numbers, not tests, and only 2 mm tubes, 0.4 mm recesses and 8 mm staples were
simulated; other sizes are scaled.

## Tested and not tested

- **Tested in Cura (23 Dec 2026):** LoK Walls installed by its own installer into the real **Cura 5.13.0 and
  5.14.0** (Linux AppImages, virtual screen), then the panel worked by simulated mouse and keyboard: 42 of 42
  checks passed in each, including Add, Check and Remove for separate tubes, M3 rod and stapled pairs, the
  model moved with and without its tubes, 20 clicks on the model while the panel redraws, a click straight after opening it from the icon, close and reopen,
  other tools still working, no warnings in Cura's log, and the LoK Walls wall setting still there. The
  EpoxyLoK engine against the real CuraEngine 5.14: 19 of 19 (`tests/epoxylok/run_engine.py`).
- **Tested for PrusaSlicer/OrcaSlicer (23 Dec 2026):** the 3MF files sliced by the real **PrusaSlicer 2.8.1** and **OrcaSlicer
  2.3.1** command lines on Linux (Ender-3 V2 profile in OrcaSlicer), four cases (separate, stapled pairs,
  M3 rod, open bottom on a block): 8 of 8 passed the check, and all 8 controls sliced without the tubes
  failed it, as they must. 56 unit tests. The window was driven by a script under a virtual screen.
- **Not tested:** a drag on the model straight after the panel opens (the test's simulated drag moves nothing in Cura even with no panel open, so it proves nothing); EpoxyLoK and a LoK Walls pattern (FlatLock, Shift-LoK, PinLoK) on the same print; opening the 3MF files in the slicers' windows (only their command lines), adding
  `-tubes.stl` by hand as a negative volume (the slicer may place it differently; use the 3MF files),
  Windows and Mac, a real mouse, a real print, real epoxy, a real pull.
- Fixed layer height only (no variable layer height). Upright tubes only. The check needs the slicer's
  outer-wall comments to find the part (PrusaSlicer and OrcaSlicer write them); otherwise give
  `--offset X Y` on the command line.
- Needs **numpy** for the PrusaSlicer/OrcaSlicer window (FlatLock, Shift-LoK and PinLoK do not; Cura brings its own). Without it the window says how to get it.
