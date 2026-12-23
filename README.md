**WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN.** Proof of concept, version `0.3.0-wip` (built 2026-12-23). It has **not been printed on a real printer yet**, and every strength figure below comes from a computer model, not a test.

<p align="center"><img src="docs/images/icon-512.png" width="96" alt="LoK Walls icon"></p>

# LoK Walls: FlatLock + PinLoK + EpoxyLoK

**Experiments in making 3D prints hold together better across their layers, for Cura, PrusaSlicer and OrcaSlicer, set up with one click and then done by the slicer automatically.**

LoK Walls is now one app: it takes in the separate LoK Walls app and the EpoxyLoK Cura plug-in, so there is one installer, one Cura plug-in and one repository.

Source-available · Non-commercial. Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE.md): you may use, change and share it for non-commercial purposes. It comes **as is, with no warranty and no liability**. It rewrites the G-code that drives your printer, so watch your first prints. Copyright Matthew Armstrong ([The-Dorkknight](https://github.com/The-Dorkknight)).

| | What it does | Status |
|---|---|---|
| **PinLoK** (pinned infill) | Every few layers, plastic is pushed down into the open gaps of Grid infill ("pins"), tying the infill together across layers. A **potato** mode for stock printers. | Experimental. In simulation (**theoretical, not tested**): about twice as strong across the layers as the same infill without pins (for about twice the plastic); against solid infill of the same weight anywhere from about the same to +27 %, depending on the model. Costs extra plastic and time. |
| **FlatLock** (walls) | Alternate inner walls get fat and thin; fat and thin swap on the next layer. Every layer keeps its normal height. | Experimental. The strength model shows **no gain** for it, only a small loss in a straight pull. Here to be printed and broken, not as a promise. |
| **EpoxyLoK tubes** | Leaves a few upright holes in a part to fill with epoxy, or M3 rod, after printing. In Cura: a tool-bar icon and control panel. For PrusaSlicer and OrcaSlicer: a window that writes ready-made project files with the holes set as negative volumes. Both check the sliced result. | Experimental. Tested in real Cura 5.13 and 5.14 and with the real PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 command lines. **Simulated only, never filled or pulled.** Does nothing for strength before a crack. US users: read [PATENTS.md](PATENTS.md#epoxylok-tubes). |

Each is separate. In Cura, FlatLock and PinLoK are settings in the Walls section and EpoxyLoK has its own tool-bar icon. In PrusaSlicer and OrcaSlicer, pick a "+ PinLoK" or a "+ FlatLock" profile; EpoxyLoK makes project files there. Running FlatLock and PinLoK on one file works from the command line (`--pattern flat --pins`) and in Cura.

**Half-layer staggered walls ("brick layers") are not in this app.** That technique is patented by ADDMAN (Addman Intermediate Holdings, LLC); see [PATENTS.md](PATENTS.md). Nothing here changes the height of a bead.

The full story is in two papers: **[A Bonding Experience](https://github.com/The-Dorkknight/a-bonding-experience)** (FlatLock, PinLoK and every idea that was tried and dropped) and **[Resin to Believe](https://github.com/The-Dorkknight/resin-to-believe)** (EpoxyLoK).

## PinLoK (pinned infill)

Grid infill leaves straight open gaps running up through the part. Every 2 layers (potato mode) or 4 layers (balanced and performance), PinLoK stops over half of those gaps and pushes a measured blob of plastic down into each one. It pools at the bottom and fills the gap from below, crossing several layer lines and gripping the infill lines around it; the other half get theirs on the next pin layer, so the joints never line up. The idea is Oak Ridge National Laboratory's published "Z-pinning".

![Model cross-section: plain Grid infill, and the same with pins](docs/images/model-pinlok-section.webp)

- **Modes:** *potato* (default: small pins, at most 3 mm³, each pushed in about a second at 3 mm³/s, so a stock hot end never leaves plastic half-way down a gap long enough to harden), *balanced* (bigger pins every 4 layers), *performance* (the same pushed at 8 mm³/s for fast hot ends).
- **Needs** Grid infill at about 35 % (the "+ PinLoK" profiles are set up that way). Gaps narrower than 0.8 mm or wider than 2.6 mm are skipped, and so are holes through the part. Cubic, Gyroid, Honeycomb and others also get (smaller) pins and use much less plastic, but whether those pins add strength is unknown: [which infill](HOW_PINLOK_WORKS.md#which-infill).
- **Experimental:** pins only near the walls or corners (`zone` in `pinlok.ini`). Uses less plastic, but in the model the gain drops at least as fast: [where on the part](HOW_PINLOK_WORKS.md#where-on-the-part-experimental).
- **Costs** about 60 % more plastic and 1.5 to 2.5 times the print time on a solid block. The slicer's time estimate does not know about the pins.
- **Simulated result** (theoretical, not a test): against plain flat solid infill of almost the same weight, +21 to +27 % when every weld holds until all go, +16 to +18 % when they snap one by one. A second model on real sliced G-code, with perfectly touching beads, finds **no advantage per gram** over solid infill (about twice the strength of the same infill unpinned, for about twice the plastic): the advantage depends on how much of each rounded bead really touches the next, which only a print can settle ([details](RESEARCH.md)). Best infill in every model: **Grid or Triangles at 30 to 35 %**.

![An OrcaSlicer 2.3.1 cube after PinLoK in the viewer: every pink dot is a pin](docs/images/viewer-pinlok-3d.webp)

Plain-English details, costs and limits: [HOW_PINLOK_WORKS.md](HOW_PINLOK_WORKS.md). The model: [tools/strength_sim](tools/strength_sim/README.md).

## FlatLock

A normal print stacks every wall line exactly on top of the one below, so the seams between lines run straight up through the part. FlatLock makes every other inner line fat (125 % of the plastic at the default strength) and the lines between them thin (75 %), then swaps them on the next layer. The seam between two neighbours moves a little sideways each layer. Nothing moves up or down. The outer wall, infill, supports and everything else are untouched.

![Cross-section before and after FlatLock](docs/images/flatlock-cross-section.webp)

In the strength model FlatLock comes out at about -8 % in a straight pull across the layers (-17 to -4 % over the assumptions tried), -3 % when the layers slide and 0 % when the walls are pulled apart sideways. Do not choose it expecting stronger parts; choose it if you want to find out.

Plain-English details: [HOW_FLATLOCK_WORKS.md](HOW_FLATLOCK_WORKS.md).

## EpoxyLoK tubes

**In Cura**, load a model and click the EpoxyLoK icon in the tool bar (or Extensions > LoK Walls > EpoxyLoK: control panel...): **Add tubes**, slice, **Check slice**.

![The EpoxyLoK control panel in Cura 5.14](docs/images/epoxylok-cura-panel.webp)

**For PrusaSlicer and OrcaSlicer**, a separate window (**EpoxyLoK tubes window…** in the installer, or the `EpoxyLoK-*` launchers): pick a model STL, set your layer height, line width and walls, press **Make tubes**. You get the model with the tubes already set as negative volumes, as a PrusaSlicer project and as an OrcaSlicer project, plus the plan. Slice as usual, then **Check sliced G-code…** confirms that every hole is open, walled and has its recesses. Needs numpy (FlatLock and PinLoK do not).

![The EpoxyLoK window](docs/images/epoxylok-window.webp)

![A layer from OrcaSlicer 2.3.1 with the tubes, and without](docs/images/epoxylok-orca-layer.webp)

Settings, filling, rough (simulated) figures and limits: [HOW_EPOXYLOK_WORKS.md](HOW_EPOXYLOK_WORKS.md).

## What exists and what does not

| | Status |
|---|---|
| PinLoK engine | Works on real G-code from PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 (Grid infill), and on Cura G-code. Own tests. **Never printed.** |
| FlatLock engine | Works on real G-code from PrusaSlicer 2.8.1, OrcaSlicer 2.3.1 and Cura 5.11. Own tests and an independent checker. **Never printed.** |
| PrusaSlicer: "+ FlatLock" and "+ PinLoK" profile copies | PrusaSlicer 2.8.1 on the command line loaded them and ran the installed program on export. Not clicked through in the PrusaSlicer window. |
| OrcaSlicer: the same profile copies | Made for a real OrcaSlicer 2.3.1 printer (Elegoo Neptune 4). OrcaSlicer's command line sliced with their settings, but it does not run post-processing scripts, so the engines were run on its output by hand. **Not tried inside the OrcaSlicer window** (it would not start in the test machine). |
| Installer window | Works on Linux with Python 3.12 (driven under a virtual screen: Install pressed, profiles made). macOS and Windows launchers exist but have **not been run**. |
| G-code viewer: 3D, cut at any angle, cross-section, original-against-processed checks | Works under a virtual screen with real PrusaSlicer and OrcaSlicer files. Not used on a real desktop. See [VIEWER.md](VIEWER.md). |
| Cura 5 plug-in "LoKWalls": FlatLock and PinLoK in the Walls section, EpoxyLoK icon and panel | Installed by this installer into the real Cura 5.13.0 and 5.14.0 (Linux AppImages, driven automatically): FlatLock and PinLoK applied when Cura saves, not twice on a second save, the viewer's checks pass; the EpoxyLoK panel passed 42 of 42 checks in each. Not used by a person with a real mouse. |
| EpoxyLoK tubes window and project files | The PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 command lines sliced the project files; the check passed 8 of 8 and failed all 8 controls without tubes. The window driven by a script under a virtual screen. Not opened in the slicers' windows. |
| A real print, and proof that parts get stronger | **Does not exist.** |
| Bambu Studio, SuperSlicer, multi-material prints | Not supported. |

## Install

You need **Python 3.8 or newer**. Open your slicer once first (so it has a settings folder, and pick your printer), then close it.

| System | What to do |
|---|---|
| **Linux Mint / Ubuntu / Debian** | Double-click `Install-Linux.sh` and choose *Run*. If it says the window toolkit is missing: `sudo apt install python3-tk`. |
| **Fedora / Arch** | The same; the toolkit is `sudo dnf install python3-tkinter` or `sudo pacman -S tk`. |
| **macOS** | Double-click `Install-Mac.command` (first time: right-click, *Open*). Needs Python 3 from [python.org](https://www.python.org/downloads/macos/). *Not tested on a Mac.* |
| **Windows** | Double-click `Install-Windows.bat`. Needs Python 3 from [python.org](https://www.python.org/downloads/windows/). *Not tested on Windows.* |

![The installer window after Install](docs/images/installer.webp)

The window lists the slicers it found. Set FlatLock's strength and PinLoK's mode if you like, read the notice, tick **I understand**, press **Install**, then reopen your slicer.

What the installer does, and nothing else:

- **Cura 5:** copies the plug-in into `plugins/LoKWalls/LoKWalls/` and adds it to Cura's `packages.json` record, the way Cura's own package manager does (a copy of an existing file is kept once as `packages.json.bak`; a damaged file is never overwritten). It then shows under Marketplace > Manage. The EpoxyLoK icon only appears once a model is loaded.
- **PrusaSlicer and OrcaSlicer:** puts the engines and two small settings files in `~/.lokwalls` (inside the slicer's own folder for a Flatpak slicer; that route is untested);
- makes a **copy** of each print (PrusaSlicer) or process (OrcaSlicer) profile called "*name* + FlatLock" (at least 4 walls) and "*name* + PinLoK" (Grid infill at 35 %), with the post-processing line already in it. **Your own profiles are never edited.** Profiles made by the author's older separate apps (FlatLock, LoK Walls) are left alone;
- **Remove** takes all of that out again for the slicers that are ticked.

No terminal is needed. With one: `python3 install.py --cli`, `python3 install.py --check`, `python3 install.py --uninstall --yes`, `python3 install.py --version`.

## Using it

### Cura

1. In the print settings search for `lok` (or open **Walls**).
2. For FlatLock set **Interlocking Wall Pattern** to *FlatLock*.
3. For PinLoK tick **Pinned Infill (PinLoK)**, pick a **PinLoK Mode**, and set **Infill Pattern** to *Grid* at about 35 %.
4. Slice and save or print as usual. A short message says what was changed. On first start Cura shows a one-time message saying where the settings are.

### PrusaSlicer and OrcaSlicer

Pick a print profile whose name ends in **+ PinLoK** or **+ FlatLock**. Slice and export as usual. PrusaSlicer may ask once whether it may run the script. Binary G-code (`.bgcode`) cannot be processed: switch it off in *Configuration > Preferences > Other*.

### Settings

| Setting | Default | Meaning |
|---|---|---|
| PinLoK mode | potato | *potato*, *balanced* or *performance* (see [PinLoK](#pinlok-pinned-infill)). |
| FlatLock strength | 25 % | How much fatter and thinner the alternate lines are. |
| FlatLock surface protection | balanced | How gently the wall next to the outer wall is treated (*balanced*, *max*, *off*). |
| FlatLock slow fat walls | on | Fat lines are printed slower so plastic per second stays what the slicer planned. |

In Cura they are in the Walls section. For PrusaSlicer and OrcaSlicer they are in the installer window, as installer options (`--pin-mode`, `--amplitude`, `--surface`, `--no-slow-fat`), and in the plain text files `~/.lokwalls/pinlok.ini` and `~/.lokwalls/flatlock.ini`.

### Did it work?

Open the exported G-code in a text editor and go to the end: there is a line `; PinLoK ... applied` or `; FlatLock ... applied` saying what was done. For PrusaSlicer and OrcaSlicer, `~/.lokwalls/pinlok.log` and `flatlock.log` get one line per export. **Check** in the installer reads them, and for Cura it reads Cura's own log and says whether Cura loaded the plug-in *and finished starting*.

## Looking at the result: the G-code viewer

The built-in viewer cuts the model at **any angle**, shows the **cross-section** next to the original, shows PinLoK's pins as pink dots, and **checks** the processed file against the original (every original move must be unchanged, every pin must sit over a gap). Start it with `View-Gcode-Linux.sh` / `View-Gcode-Mac.command` / `View-Gcode-Windows.bat`, the **G-code viewer…** button in the installer, or `python3 view.py file.gcode --original before.gcode`.

![The viewer's checks on an OrcaSlicer file after PinLoK](docs/images/viewer-checks.webp)

It shows what the G-code asks for, not a print. Details and limits: [VIEWER.md](VIEWER.md).

## Troubleshooting

| Problem | What to try |
|---|---|
| No LoK Walls settings in Cura | Cura 5 only. Restart Cura, then press **Check** in the installer. Look under Marketplace > Manage Installed Plugins too. |
| No EpoxyLoK icon in Cura | Load a model first: Cura hides plug-in icons until then. Or use Extensions > LoK Walls. |
| "Shift-LoK is not part of this version" | A "+ Shift-LoK" profile from an old private test build. Press **Remove**, then **Install** again. |
| No "+ ..." profiles | Open the slicer once, pick your printer, close it, run the installer again. |
| "no pins added ... No open gaps were found" | Use Grid infill at about 35 % (the "+ PinLoK" profiles do). Lightning and Aligned Rectilinear leave almost no room for pins. |
| "some layers skipped because of an object label still open" | Your slicer labels objects in a way PinLoK cannot place pins around safely. Turn off object labels / exclude objects and export again, and please report it with the G-code. |
| "this file uses Bambu object labels (M624)" | Not supported; switch off exclude objects. |
| "none of it qualified" (FlatLock) | No inner wall has the same wall straight below and above (too few walls, only sloped walls). |
| "cannot read binary G-code" | Switch off binary G-code in PrusaSlicer. |
| "left the G-code untouched: ... G90 ... M83" | Put `M83` right after the `G90` in your custom start G-code. |
| Strings or blobs around pins | Check retraction is on; try *performance* mode on a fast hot end, *potato* on a slow one. |
| The nozzle knocks something | **Stop the print and report it** with the G-code. This must never happen. |
| Want it gone | Run the installer and press **Remove**. |

## Known limitations

- **Never printed.** Everything here was checked on G-code, not on a machine.
- **The preview does not show it.** Drag the exported G-code back into the slicer, or use the viewer.
- **PinLoK** adds print time the slicer does not know about, many short lifts and pushes, and (in potato mode on a Bowden printer) a few hundred extra retractions per small part. It is made for Grid infill; other infill types get smaller pins whose effect is unknown, and Rectilinear only works at low density (about 20 %). Multi-extruder files and Bambu object labels are refused; Klipper and Marlin cancel-object labels are respected (tested on files, not on a printer).
- **FlatLock** only changes inner walls that have the same wall straight below and above (the "+ FlatLock" profiles use at least 4 walls); sloped walls, the first layer and the top are left alone.
- **One extruder only.**
- **Cura freezes while it works** on the G-code (about 0.7 MB of G-code per second on the test machine). Not timed on old hardware.
- **Unusual G-code is refused, not guessed at:** binary G-code, line numbers, scientific notation, `G90` after `M83` with unknown firmware, layers with relative moves.
- **Flatpak slicers:** the installer has a route for them that is untested.

## Tested and not tested

**Tested on 23 December 2026 (this merged version, Linux container, no printer):**

- 120 automated tests plus 56 EpoxyLoK tests, Python 3.13 (earlier versions also with 3.11 and 3.12).
- **Cura 5.13.0 and 5.14.0** (AppImages, virtual screen): this installer installed the plug-in, Cura loaded it and finished starting, and a test plug-in (`tools/cura_selftest`) sliced a 30 mm cube with FlatLock and PinLoK (potato, Grid 35 %): the G-code was rewritten when Cura saved it, identical when saved a second time, and the viewer's checks pass. FlatLock alone: FlatLock's independent checker passes. The EpoxyLoK panel test (`tests/epoxylok/cura_panel`): 42 of 42 checks in each version, including 20 clicks on the model while the panel redraws.
- **PrusaSlicer 2.8.1** (command line): this installer made "+ FlatLock" and "+ PinLoK" copies of a print profile; exporting a 30 mm cube with each ran the installed program (FlatLock: 95 % of the inner wall interlocked; PinLoK: 2379 pins on 33 layers).
- **EpoxyLoK** project files sliced by the real PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 command lines in four cases, each with a control without tubes: 16 of 16 as expected. The EpoxyLoK engine against the real CuraEngine 5.14: 19 of 19.
- The installer window opened under a virtual screen (picture above).

**Earlier tests** (23 and 24 October 2026, on the same engines):

- **PrusaSlicer 2.8.1** (command line): the installer made "+ FlatLock" and "+ PinLoK" copies of a user print profile; exporting a 30 mm cube with each ran the installed program. PinLoK (potato): 2448 pins on 34 layers. FlatLock: 97 % of the inner wall interlocked; the result is identical, apart from two header comments, to running FlatLock by hand, and FlatLock's independent checker passes on it.
- **OrcaSlicer 2.3.1** (command line, Elegoo Neptune 4 profiles, Klipper with object labels): the installer made 6 "+ FlatLock" and 6 "+ PinLoK" copies of the printer's process profiles. OrcaSlicer's command line does not run post-processing scripts, so the engines were run on its output by hand. This found a real bug, now fixed and independently reviewed: OrcaSlicer closes the object label only after the next layer has started, and PinLoK used to give up on every such layer (0 pins). Now: 2373 pins, every original move unchanged, every pin over a gap.
- The installer window: opened, *I understand* ticked and **Install** pressed by a script under a virtual screen; profiles and engines were made for both slicers.
- **24 October:** PinLoK on 13 PrusaSlicer infill types at 20 % and 35 % (26 files): the viewer's checks pass on all of them (every original move unchanged, every pin over a gap). This found that pins in leaning gaps (Cubic and others) could be sized bigger than the room under them; fixed.

**Not tested**

- A real print. Filling with epoxy. Cura with a real mouse and graphics card; a drag on the model straight after the EpoxyLoK panel opens (the test's simulated drag moves nothing even with no panel open). EpoxyLoK together with FlatLock or PinLoK on one print. The EpoxyLoK project files opened in the PrusaSlicer or OrcaSlicer window. Strength. Surface finish. Stringing. Any printer firmware.
- The OrcaSlicer window loading the generated profiles (OrcaSlicer would not start on the test machine), and the PrusaSlicer window listing them.
- macOS, Windows, Flatpak, Python 3.8 to 3.10, any slicer version not named above.
- The viewer on a real desktop and on old computers.
- The GitHub workflows in `.github/workflows`.

## For the curious

- [HOW_PINLOK_WORKS.md](HOW_PINLOK_WORKS.md), [HOW_FLATLOCK_WORKS.md](HOW_FLATLOCK_WORKS.md), [HOW_EPOXYLOK_WORKS.md](HOW_EPOXYLOK_WORKS.md): what each reads, changes and never does.
- [RESEARCH.md](RESEARCH.md): all the research notes and sources, including the ideas that lost. [PATENTS.md](PATENTS.md): what the author found about patents (not legal advice).
- The papers [A Bonding Experience](https://github.com/The-Dorkknight/a-bonding-experience) and [Resin to Believe](https://github.com/The-Dorkknight/resin-to-believe): the whole story, with the jokes.
- [VIEWER.md](VIEWER.md): the G-code viewer. `tools/cura_selftest` and `tests/epoxylok/cura_panel`: the real-Cura tests.
- `python3 -m unittest discover -s tests -v` runs the tests (no slicer needed); `python3 -m pytest tests/epoxylok` runs the EpoxyLoK ones (needs numpy and pytest).
- `python3 pinlok/engine.py file.gcode --mode potato` and `python3 flatlock/engine.py file.gcode -o out.gcode` run the engines by hand.
- [`tools/strength_sim`](tools/strength_sim/README.md) is the strength model (needs `numpy` and `scipy`), including the brick-layer reference runs the other ideas were measured against.
- [docs/lokwalls-guide.pdf](docs/lokwalls-guide.pdf): this README and the EpoxyLoK guide as one PDF (`tools/build_guide_pdf.py`). [marketplace/](marketplace/README.md): the Cura Marketplace package and its listing text.
- [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [THIRD_PARTY.md](THIRD_PARTY.md)

## Thanks

To Chad Duty and colleagues at Oak Ridge National Laboratory for publishing the Z-pinning work PinLoK is built on, and to Stefan Hermann of CNC Kitchen for years of public layer-strength tests. Brick layers were worked out in public by the author of [PrusaSlicer issue #1823](https://github.com/prusa3d/PrusaSlicer/issues/1823), [GeekDetour/BrickLayers](https://github.com/GeekDetour/BrickLayers) and [TengerTechnologies/Bricklayers](https://github.com/TengerTechnologies/Bricklayers), and patented by ADDMAN; this app leaves them out. Not affiliated with any of them, or with UltiMaker, Prusa Research or the OrcaSlicer project.
