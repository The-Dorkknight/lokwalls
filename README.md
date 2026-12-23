**WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN.** Proof of concept, version `0.2.0-wip`. It has **not been printed on a real printer yet**.

**PRIVATE TEST BUILD.** Shift-LoK is covered by ADDMAN patents and ADDMAN has **not** been asked or given permission yet. Do not publish or share this build. See [PUBLISHING.md](PUBLISHING.md).

<p align="center"><img src="docs/images/icon-512.png" width="96" alt="LoK Walls icon"></p>

# LoK Walls: FlatLock + Shift-LoK + PinLoK

**Ways of making 3D prints hold together better across their layers, for Cura, PrusaSlicer and OrcaSlicer, set up with one click and then done by the slicer automatically.**

Source-available · Non-commercial. Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE.md): you may use, change and share it for non-commercial purposes. It comes **as is, with no warranty and no liability**. It rewrites the G-code that drives your printer, so watch your first prints. Copyright Matthew Armstrong ([The-Dorkknight](https://github.com/The-Dorkknight)).

| Pattern | What it does | Status |
|---|---|---|
| **FlatLock** | Alternate inner walls get fat and thin; fat and thin swap on the next layer. Every layer keeps its normal height. | Available. A [strength model](#what-a-strength-model-says) shows **no gain** for it, only a small loss in a straight pull. Experimental. |
| **Shift-LoK** | Every other inner wall is printed **half a layer higher**, like brickwork. | **Locked.** ADDMAN holds patents on this. It stays switched off until ADDMAN gives permission. See [Shift-LoK and the lock](#shift-lok-and-the-lock). |
| **PinLoK** | Every few layers, plastic is pushed down into the open gaps of Grid infill ("pins"), tying the infill together across layers. A **potato** mode for stock printers. | Available, new, experimental. In simulation (theoretical, not tested): about twice as strong across the layers as the same infill without pins; against solid infill of the same weight from about the same to +27 %, depending on the model. Costs extra time and plastic. See [PinLoK](#pinlok-pinned-infill). |

| **EpoxyLoK tubes** (new, TEST15) | Upright holes left in a part to fill with epoxy, or M3 rod, after printing. In Cura: its own tool-bar icon and control panel. For PrusaSlicer and OrcaSlicer: a window that writes ready-made project files with the holes as negative volumes. Both check the sliced result. From the separate EpoxyLoK project. | Experimental. Tested in real Cura 5.13 and 5.14 and with the PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 command lines. **Simulated only, never filled or pulled**; no help before a crack. US users: [PATENTS.md](PATENTS.md#epoxylok-tubes). See [HOW_EPOXYLOK_WORKS.md](HOW_EPOXYLOK_WORKS.md). |

Pick one wall pattern per print (FlatLock or Shift-LoK). PinLoK is separate and can be added to either, or used alone.

## FlatLock

A normal print stacks every wall line exactly on top of the one below, so the seams between lines run straight up through the part. FlatLock makes every other inner line fat (125 % of the plastic at the default strength) and the lines between them thin (75 %), then swaps them on the next layer. The seam between two neighbours moves a little sideways each layer. Nothing moves up or down. The outer wall, infill, supports and everything else are untouched.

![Cross-section before and after FlatLock](docs/images/flatlock-cross-section.webp)

Plain-English details: [HOW_FLATLOCK_WORKS.md](HOW_FLATLOCK_WORKS.md).

## PinLoK (pinned infill)

Grid infill leaves straight open gaps running up through the part. Every 2 layers (potato mode) or 4 layers (balanced and performance), PinLoK stops over half of those gaps and pushes a measured blob of plastic down into each one. It pools at the bottom and fills the gap from below, crossing several layer lines and gripping the infill lines around it; the other half get theirs on the next pin layer, so the joints never line up. The idea is Oak Ridge National Laboratory's published "Z-pinning".

![Model cross-section: plain Grid infill, and the same with pins](docs/images/model-pinlok-section.webp)

- **Modes:** *potato* (default: small pins, at most 3 mm³, each pushed in about a second at 3 mm³/s, so a stock hot end never leaves plastic half-way down a gap long enough to harden), *balanced* (bigger pins every 4 layers), *performance* (the same pushed at 8 mm³/s for fast hot ends).
- **Needs** Grid infill at about 35 %. Gaps narrower than 0.8 mm or wider than 2.6 mm are skipped, and so are holes through the part.
- **Costs** about 60 % more plastic and 1.5 to 2.5 times the print time on a solid block (the slicer's time estimate does not know).
- **Simulated result** (theoretical, not a test): against plain flat solid infill of almost the same weight, +21 to +27 % when every weld holds until all go, +16 to +18 % when they snap one by one. A second model on real sliced G-code, with perfectly touching beads, finds **no advantage per gram** over solid infill (about twice the strength of the same infill unpinned, for about twice the plastic): the advantage depends on how much of each rounded bead really touches the next, which only a print can settle ([details](RESEARCH.md) section 17.10). The research paper with all of this is in [`paper/`](paper/).

Plain-English details, costs and limits: [HOW_PINLOK_WORKS.md](HOW_PINLOK_WORKS.md). Research behind it: [RESEARCH.md](RESEARCH.md) sections 14 to 16.

## Shift-LoK and the lock

Shift-LoK prints **every other inner wall half a layer higher** than its neighbours, so a raised wall bridges the joint between two layers of the walls beside it. The walls to be raised are taken out of their normal place and printed last in the layer; the first raised bead gets 1.5 times the plastic and is printed slower, the last gets half and ends flat.

![Cross-section before and after Shift-LoK](docs/images/shiftlok-cross-section.webp)

Plain-English details: [HOW_SHIFTLOK_WORKS.md](HOW_SHIFTLOK_WORKS.md).

**ADDMAN holds patents on half-layer staggered walls** (US 11,813,789 among others; European application EP 21175830.5 is pending). So Shift-LoK ships **greyed out**. The plan, if ADDMAN agrees:

- ADDMAN publishes one **five-digit code** on its own website. No account, no email address, the same code for everybody.
- You type it in once, in the installer window (or `python3 install.py --unlock 12345`). Shift-LoK then stays unlocked on that computer for good.
- The first time it opens, a thank-you screen explains the patent situation and thanks ADDMAN, with a big **Thanks!** button.

![The thank-you screen](docs/images/splash.webp)

**What the lock is and is not.** It is a courtesy lock: only a SHA-256 fingerprint of the code is in the source, nothing is sent anywhere, nothing is checked online. The source is public, so anyone determined can get round it. That is accepted. Its job is to make the default "Shift-LoK is off until ADDMAN says yes". It is **not** legal protection and does not give anyone rights under any patent. The licence covers my code only.

**For testing now:** the test code is `54321`. It exists only in this private test build. Before anything is published, ADDMAN's real code is set with `python3 tools/set_unlock_code.py NNNNN --replace` (see [PUBLISHING.md](PUBLISHING.md)) and the wording of the thank-you screen is whatever ADDMAN agrees to. Until `ADDMAN_APPROVED` is set in `lokwalls/lock.py`, every screen says "TEST BUILD". To show ADDMAN's real logo, put `addman-logo.png` in `assets/` (only with their permission; without it a plain placeholder is drawn).

## Where it may be used

**Not legal advice. I am not a lawyer.**

- **FlatLock:** I know of no patent on it, but I have not done a full search. Use it at your own risk.
- **Shift-LoK:** there are **granted United States patents** on this way of printing. **If you are in the United States, do not use Shift-LoK** unless ADDMAN's permission (the published code) says you may. Outside the US I found no granted patent in that family; one European application is pending.
- Nothing in the program looks at your location. What is lawful where you live is your responsibility.
- The licence gives **no rights under anybody's patents**, and allows **non-commercial use only**.

Details with links to every source: [PATENTS.md](PATENTS.md) and [RESEARCH.md](RESEARCH.md).

## What exists and what does not

| | Status |
|---|---|
| Engines (FlatLock, Shift-LoK) | Work on real G-code from Cura 5.11, PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1. Both have their own tests. |
| PinLoK engine | Works on real G-code from Cura 5.11 (inside Cura, through the plug-in) and PrusaSlicer 2.8.1 (Grid infill), and on the OrcaSlicer test files. Own tests. **Never printed.** |
| Lock, unlock code, thank-you screen | Work in the installer window (driven and photographed under Linux), in the terminal, and in Cura. |
| Cura 5 plug-in "LoKWalls" with a pattern drop-down and the PinLoK switch in Walls | Works in real Cura 5.11 (Linux, driven automatically from start-up to saved G-code). Installed as a proper Cura package, so it shows in Cura's package record. Cura only offers Shift-LoK after it is unlocked **and Cura is restarted**. |
| PrusaSlicer: "+ FlatLock", "+ Shift-LoK" and "+ PinLoK" profile copies | Works from the PrusaSlicer 2.8.1 command line. Not clicked through in the PrusaSlicer window. |
| OrcaSlicer: the same profile copies | Engine tested on real OrcaSlicer G-code. **The profiles have not been tried inside OrcaSlicer.** |
| G-code viewer: 3D, cut at any angle, cross-section, original-against-processed checks | Works in a virtual-screen test with real Cura and OrcaSlicer files. Not used on a real desktop yet, not timed on old computers. See [VIEWER.md](VIEWER.md). |
| One-step installer window | Works on Linux with Python 3.12. macOS and Windows launchers exist but have **not been run**. |
| A real print, and proof that parts get stronger | **Does not exist.** |
| Seeing the result in the slicer's preview | Not possible, see [Known limitations](#known-limitations). |
| Bambu Studio, SuperSlicer, Cura 4, multi-material prints | Not supported. |

## What a strength model says

**A model, not a measurement: theoretical simulation results. Nothing was printed or broken.** Assumptions and everything it leaves out: [tools/strength_sim/README.md](tools/strength_sim/README.md).

A cross-section of a 5-wall, 0.2 mm-layer wall was built bead by bead in a computer, with welds half as strong as solid plastic, and pulled apart three ways.

| Load | Shift-LoK (staggered) | FlatLock (fat/thin) |
|---|---|---|
| Pulled apart across the layers | **+1 %** (-7 to +10) | -8 % (-17 to -4) |
| Layers slid over each other | **+33 %** (+23 to +36) | -3 % (-7 to -1) |
| Walls pulled apart sideways | **+38 %** (+9 to +90) | 0 % (-14 to +9) |

*First number: base assumptions. In brackets: the range over every other assumption tried.*

![Model result: change in strength compared with normal walls](docs/images/shiftlok-strength-chart.webp)

- FlatLock shows no gain in this model. It is here because it is a different, simpler idea and I wanted to compare them honestly; do not choose it expecting stronger parts.
- **Measured by others** (about the staggering idea, not this code): CNC Kitchen pulled brick-layer test parts apart (0.25 mm layers, 4 perimeters) and measured 14 % more force in PLA and 10 % in PETG. At 0.2 and 0.3 mm layers he saw a slight increase he called "probably not statistically significant".

Nobody has printed and broken anything made with LoK Walls. Treat any strength gain as unproven.

## EpoxyLoK tubes

![The EpoxyLoK control panel in Cura](docs/images/epoxylok-cura-panel.webp)

In **Cura**, load a model and click the EpoxyLoK icon in the tool bar (or Extensions > FlatLock + Shift-LoK > EpoxyLoK: control panel...): **Add tubes**, slice, **Check slice**. For **PrusaSlicer and OrcaSlicer**, press **EpoxyLoK tubes…** in the installer (or the `EpoxyLoK-*` launchers): it writes the model with its holes as a project file for each slicer, and checks the G-code afterwards (needs numpy).

![A layer from OrcaSlicer 2.3.1 with the tubes, and without](docs/images/epoxylok-orca-layer.webp)

Details: [HOW_EPOXYLOK_WORKS.md](HOW_EPOXYLOK_WORKS.md).

## Install

You need **Python 3.8 or newer**. Open your slicer once first (so it has a settings folder), then close it.

| System | What to do |
|---|---|
| **Linux Mint / Ubuntu / Debian** | Double-click `Install-Linux.sh` and choose *Run*. If it says the window toolkit is missing: `sudo apt install python3-tk`. |
| **Fedora / Arch** | The same; the toolkit is `sudo dnf install python3-tkinter` or `sudo pacman -S tk`. |
| **macOS** | Double-click `Install-Mac.command` (first time: right-click, *Open*). Needs Python 3 from [python.org](https://www.python.org/downloads/macos/). *Not tested on a Mac.* |
| **Windows** | Double-click `Install-Windows.bat`. Needs Python 3 from [python.org](https://www.python.org/downloads/windows/). *Not tested on Windows.* |

![The installer window, Shift-LoK unlocked](docs/images/installer-unlocked.webp)

The window lists the slicers it found, has FlatLock ready to go, and shows Shift-LoK greyed out with a box for the five-digit code. Read the notice, tick the box, press **Install**, then reopen your slicer.

What the installer does, and nothing else:

- **Cura 5:** copies the plug-in into `plugins/LoKWalls/LoKWalls/` and adds it to Cura's `packages.json` record (a copy of an existing file is kept once as `packages.json.bak`). An older flat copy from earlier test builds is replaced.
- **PrusaSlicer and OrcaSlicer:** puts the engines and a small settings file in `~/.lokwalls`, and makes a **copy** of each print profile called "*name* + FlatLock" (at least 4 walls), "*name* + PinLoK" (Grid infill at 35 %) and, once unlocked, "*name* + Shift-LoK" (at least 3 walls). Your own profiles are never edited. Profiles from the older separate FlatLock or Shift-LoK apps are left alone.
- **Remove** takes all of that out again for the slicers that are ticked.

No terminal is needed. With one: `python3 install.py --cli`, `python3 install.py --unlock 12345`, `python3 install.py --check`, `python3 install.py --uninstall --yes`.

## Using it

### Cura

1. In the print settings search for `interlocking` (or open **Walls**).
2. Set **Interlocking Wall Pattern** to *FlatLock* (or *Shift-LoK*, once unlocked and Cura restarted).
3. For PinLoK, tick **Pinned Infill (PinLoK)** in the same section, pick a **PinLoK Mode**, and set **Infill Pattern** to *Grid* at about 35 %.
4. Slice and save or print as usual. A short message says what was changed.

On first start after install, Cura shows a one-time message saying where the setting is.

![Cura with the settings in the Walls section](docs/images/cura-settings.webp)

### PrusaSlicer and OrcaSlicer

Pick a print profile whose name ends in **+ FlatLock**, **+ PinLoK** or **+ Shift-LoK**. Slice and export as usual. PrusaSlicer may ask once whether it may run the script. Binary G-code (`.bgcode`) cannot be processed: switch it off in *Configuration > Preferences > Other*. The OrcaSlicer profiles are untested inside OrcaSlicer.

### Settings

| Setting | Default | Meaning |
|---|---|---|
| FlatLock strength | 25 % | How much fatter and thinner the alternate lines are. |
| FlatLock surface protection | balanced | How gently the wall next to the outer wall is treated (*balanced*, *max*, *off*). |
| FlatLock slow fat walls | on | Fat lines are printed slower so plastic per second stays what the slicer planned. |
| Shift-LoK raised walls | odd (1, 3, 5) | *odd* raises the wall right behind the surface; *even* (2, 4, 6) keeps it flat and needs 3 or more walls. |
| Shift-LoK slow thick beads | on | The 1.5-layer first bead is printed slower. |
| PinLoK mode | potato | *potato*, *balanced* or *performance* (see [PinLoK](#pinlok-pinned-infill)). |

In Cura these are in the Walls section. For PrusaSlicer and OrcaSlicer they are options in the installer (`--amplitude`, `--surface`, `--no-slow-fat`, `--walls`, `--no-slow-thick`) and in the plain text files `~/.lokwalls/flatlock.ini`, `~/.lokwalls/shiftlok.ini` and `~/.lokwalls/pinlok.ini`.

### Did it work?

Open the exported G-code in a text editor and go to the end. FlatLock, Shift-LoK and PinLoK each add comment lines saying what they did (`; FlatLock ... applied`, `; Shift-LoK ... applied` or `; PinLoK ... applied`). `~/.lokwalls/flatlock.log` and `shiftlok.log` get one line per export for PrusaSlicer and OrcaSlicer. In the installer, **Check** reads Cura's own log and says whether Cura loaded the plug-in *and finished starting*.

## Looking at the result: the G-code viewer

Cura's preview can only cut a model with a flat plane. The built-in viewer cuts it at **any angle**, shows the **cross-section** (so you can see fat and thin walls, or walls staggered by half a layer, side by side with the original), and **checks** the processed file against the original. Start it with `View-Gcode-Linux.sh` / `View-Gcode-Mac.command` / `View-Gcode-Windows.bat`, the **G-code viewer…** button in the installer, or `python3 view.py file.gcode --original before.gcode`.

![A diagonal cut through a Shift-LoK file](docs/images/viewer-diagonal-cut.webp)

![Shift-LoK: raised walls half a layer higher than the original](docs/images/viewer-shiftlok-section.webp)

PinLoK pins show as pink dots in the 3D view and pink diamonds in the cross-section, and the Checks tab counts them and checks that none landed on a line.

![PinLoK pins in a Cura 5.11 file](docs/images/viewer-pinlok-section.webp)

It shows what the G-code asks for, not a print. Details and limits: [VIEWER.md](VIEWER.md).

## Troubleshooting

| Problem | What to try |
|---|---|
| No pattern setting in Cura | Cura 5 only. Restart Cura, then press **Check** in the installer. Look under Marketplace > Manage Installed Plugins too. |
| Shift-LoK missing in Cura after unlocking | Restart Cura. The list is built when Cura starts. |
| "Shift-LoK is locked" when run from a slicer | Unlock it in the installer, or remove the "+ Shift-LoK" profile. |
| "none of it qualified" | No inner wall has the same wall straight below and above (too few walls, only sloped walls). |
| "already changed by FlatLock / Shift-LoK" | The file went through one pattern already. Use one, not both. |
| "cannot read binary G-code" | Switch off binary G-code in PrusaSlicer. |
| "left the G-code untouched: ... G90 ... M83" | Put `M83` right after the `G90` in your custom start G-code. |
| Blobs or strings where Shift-LoK walls start | Raised walls add travel moves. Check retraction is on. |
| The nozzle knocks a wall | **Stop the print and report it** with the G-code. This must never happen. |
| No "+ ..." profiles | Open the slicer once, pick your printer, close it, run the installer again. |
| Want it gone | Run the installer and press **Remove**. |

## Known limitations

- **Never printed.** Everything here was checked on G-code, not on a machine.
- **The preview does not show it.** Drag the exported G-code back into the slicer to look at it.
- **Shift-LoK adds travel moves** and a thick first bead (1.5 layers); it does not check that this suits your nozzle and layer height. Only near-vertical walls are raised, and only every other one.
- **One extruder only.** Multi-material prints are untested.
- **Cura freezes while it works** (about 0.7 MB of G-code per second on the test machine). Not timed on old hardware.
- **Whole layers are skipped rather than risked:** layers with relative moves, anything printed above layer height, the layer under a ramped seam.
- **Unusual G-code is refused, not guessed at:** binary G-code, line numbers, scientific notation, `G90` after `M83` with unknown firmware.
- **"Cancel object"** (Klipper `EXCLUDE_OBJECT`, Marlin `M486`) is handled in the files tested; not tried on a printer.
- **Flatpak slicers:** the installer has a route for them that is untested.
- **The lock is a courtesy**, see above.
- **PinLoK** adds print time the slicer does not know about, many short lifts and pushes, and (in potato mode on a Bowden printer) a few hundred extra retractions per small part. It only works with infill that leaves straight gaps (Grid, or Rectilinear at about 20 %). Multi-extruder files and Bambu object labels are refused; Klipper/Marlin cancel-object labels are respected.

## Tested and not tested

**EpoxyLoK tubes (23 December 2026, TEST15):** LoK Walls installed with its own installer into the real Cura 5.13.0 and 5.14.0, EpoxyLoK panel worked by simulated mouse and keyboard: 42 of 42 checks each, LoK Walls' wall setting still present, no warnings in Cura's log. Engine against CuraEngine 5.14: 19 of 19. PrusaSlicer 2.8.1 and OrcaSlicer 2.3.1 command lines: 16 of 16 (controls without tubes fail as they must). 251 automated tests pass. **Not tested:** a drag straight after the panel opens, EpoxyLoK combined with FlatLock/Shift-LoK/PinLoK on one print, the slicers' windows, Windows, Mac, a print.

**Tested** (8 October 2026, PinLoK on 13 October, Linux container, no printer):

- The automated tests (engines, lock, installer, viewer reader and checks) (engines, lock, installer, copies in sync, escaping, Cura package record).
- Both engines on real G-code from PrusaSlicer 2.8.1, CuraEngine 5.11.0 and OrcaSlicer 2.3.1, with the independent checkers in `tools/`. (The Shift-LoK engine carries over the earlier 61-file test set and independent review; FlatLock's checks are in `tools/flatlock`.)
- The Cura plug-in inside real Cura 5.11 with the package layout: it loads, is in the package list, Cura logs "Booting Cura took" after it, the pattern setting appears (Shift-LoK only when unlocked), G-code is rewritten when Cura writes it, and writing twice does not apply it twice. Driven by `tools/cura_selftest`.
- PrusaSlicer 2.8.1 from the command line with generated "+ FlatLock" and "+ Shift-LoK" profiles; Shift-LoK refused while locked.
- The installer window under a virtual screen: locked, wrong code, right code, thank-you screen, install. Screenshots are in `docs/images`.
- PinLoK: its own tests (synthetic Cura, PrusaSlicer, OrcaSlicer and Bambu-style files, absolute and relative E, holes, grid at 0° and 45°); real PrusaSlicer 2.8.1 files sliced with Grid, Rectilinear and Gyroid infill; and the Cura plug-in in real Cura 5.11 with Grid 35 % in potato mode (G-code rewritten on save, not twice on a second save, viewer checks pass: every original move identical, every pin over a gap).

**Not tested**

- A real print. Strength. Surface finish. Stringing. Any printer firmware.
- The OrcaSlicer window loading the generated profiles; the PrusaSlicer window listing them.
- macOS, Windows, Flatpak, any slicer version not named above, Python other than 3.12 for the combined app (the earlier separate apps were tried on 3.8 to 3.13).
- The viewer on a real desktop (only a virtual screen so far), on old computers, and on macOS or Windows.
- Clicking Cura's *Save to Disk* by hand, multi-material prints, old or slow computers.
- The GitHub workflows in `.github/workflows` have not been run.
- Whether ADDMAN will agree. They have not been asked.

## For the curious

- [HOW_FLATLOCK_WORKS.md](HOW_FLATLOCK_WORKS.md), [HOW_SHIFTLOK_WORKS.md](HOW_SHIFTLOK_WORKS.md), [HOW_PINLOK_WORKS.md](HOW_PINLOK_WORKS.md): what each reads, changes and never does.
- [RESEARCH.md](RESEARCH.md): all the research notes, patent position and sources in one place.
- [PATENTS.md](PATENTS.md): the patent table. [ADDMAN_LETTER.md](ADDMAN_LETTER.md): the draft letter asking for permission.
- [PUBLISHING.md](PUBLISHING.md): how to put this on GitHub, and what must happen first.
- [VIEWER.md](VIEWER.md): the G-code viewer.
- `python3 -m unittest discover -s tests -v` runs the tests (no slicer needed).
- `python3 flatlock/engine.py file.gcode -o out.gcode`, `python3 shiftlok/engine.py ...` and `python3 pinlok/engine.py --mode potato ...` run the engines by hand.
- [`tools/strength_sim`](tools/strength_sim/README.md) is the strength model (needs `numpy`, `scipy`, `matplotlib`).
- [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [THIRD_PARTY.md](THIRD_PARTY.md)

## Other tools that do this

Shift-LoK's idea is not new: [GeekDetour/BrickLayers](https://github.com/GeekDetour/BrickLayers) and [TengerTechnologies/Bricklayers](https://github.com/TengerTechnologies/Bricklayers) (both GPL-3.0) are post-processing scripts, and an [OrcaSlicer pull request](https://github.com/OrcaSlicer/OrcaSlicer/pull/8181) adds it to the slicer. No code was copied from them ([THIRD_PARTY.md](THIRD_PARTY.md)). Their existence says nothing about what is lawful where you are.

## Thanks

To the people who worked these ideas out in public: the author of [PrusaSlicer issue #1823](https://github.com/prusa3d/PrusaSlicer/issues/1823), Stefan Hermann of CNC Kitchen, Roman Tenger and Everson Siqueira (Geek Detour), and Chad Duty and colleagues at Oak Ridge National Laboratory for the Z-pinning papers. LoK Walls is not affiliated with any of them, or with UltiMaker, Prusa Research, the OrcaSlicer project or ADDMAN.
