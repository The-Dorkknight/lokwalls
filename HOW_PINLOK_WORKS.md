# How PinLoK works

**Work in progress. Not printed on a real printer yet.** Nobody has printed or broken a part made with PinLoK. The strength numbers below come from a computer model, not a test.

## The idea

Sparse infill such as **Grid** leaves straight, open gaps running up through the part, one in each square of the grid. Every few layers PinLoK stops the nozzle over half of those gaps and pushes a measured blob of plastic down into each one: a *pin*. The plastic pools at the bottom of the gap and fills it from below, so it crosses several layer lines and grips the infill lines on all four sides. On the next pin layer the other half of the gaps get theirs. The two halves (call them A and B, like the black and white squares of a chess board) take turns, so the joints between one pin and the next never line up across the part.

![Model cross-section: plain Grid infill, and the same with pins](docs/images/model-pinlok-section.webp)

The idea is Oak Ridge National Laboratory's published "Z-pinning" (see [RESEARCH.md](RESEARCH.md), sections 15 and 16). Their test parts with pins in 35 % infill were more than twice as strong across the layers as the same infill without pins.

## What it changes in the G-code

At the end of a pin layer, after everything the slicer printed on that layer (and its retraction, wipe or Z move), PinLoK adds a short block:

1. pull the filament back, if the slicer has not already, by the amount your slicer uses (measured from the file, wipe included), and lift 0.6 mm;
2. for each pin: move over the gap, lower to the layer height, push the filament forward again, push the pin out slowly, wait a moment, lift;
3. go back to exactly where the slicer left the nozzle (same X, Y and Z), leave the filament pulled back by exactly as much as the slicer had it, switch the extruder back to absolute mode if the file uses it (with the E position the slicer expects), and restore the slicer's feed rate.

It never changes, moves or deletes a line your slicer wrote. Between neighbouring pins (less than 5 mm apart) it only lifts, so a Bowden printer is not asked for thousands of retractions. A file is only ever processed once.

Safety rules:

- **Cancel object** (Klipper `EXCLUDE_OBJECT`, Marlin/Prusa `M486`): each pin belongs to the object whose infill surrounds it and is wrapped in that object's own label, so cancelling an object also cancels its pins. Bambu-style labels (`M624`) are not supported: PinLoK then adds nothing and says so.
- **More than one extruder** (multi-material, IDEX): PinLoK adds nothing and says so.
- **Firmware retraction** (`G10`/`G11` and no E retractions in the file): PinLoK uses `G10`/`G11` too.
- **Relative moves** (`G91`) still on at the end of a layer, or an object label still open there: that layer gets no pins.

## Where it puts pins

PinLoK draws a map of every layer at 0.2 mm resolution and remembers, for every spot, the last layer that put plastic there. A gap qualifies when:

- it has been open for at least the pin spacing (2 or 4 layers);
- it is between 0.8 mm and 2.6 mm across: narrower gaps would block before they fill, wider ones are too big for one blob to reach the sides;
- most of what surrounds it is infill, not wall, so a hole through the part is never filled;
- the nozzle can sit at least 0.4 mm away from every line of the current layer.

Cura does not write the filament diameter into its G-code; if the lines come out implausibly thin for 1.75 mm filament, PinLoK assumes 2.85 mm (the Cura plug-in passes the real diameter).

Each pin tops its gap up to a fixed depth below the nozzle (1.5 or 2.5 layers: half-way through a layer on purpose, see below), so pins keep up with the part however tall it is. Each gap remembers the exact top of its last pin, so the half layer doesn't drift.

A pin is never bigger than the room really under its opening. Every 0.2 mm spot of the opening has its own floor (the last plastic printed there), and the pin is sized like water poured into it. In Grid infill all the floors are the same; in Cubic, Gyroid, Honeycomb and other infill whose gaps lean, the opening only goes straight down for a few layers, and this keeps the pin from overflowing. Nothing is ever counted below the bed.

## Which infill

Measured on G-code (PrusaSlicer 2.8.1, a 30 x 30 x 15 mm cube with 2 perimeters, potato mode), not on a printer. Extra plastic is the pins' share against the whole print:

| Infill at 35 % | Pins | Extra plastic |
|---|---|---|
| **Grid** (what the "+ PinLoK" profiles and the Cura instructions use, and the only one the strength model covers) | 2448 | +66 % |
| Triangles | 1900 | +69 % |
| Stars | 1001 | +44 % |
| Cubic | 1414 | +43 % |
| Honeycomb | 2677 | +34 % |
| Adaptive Cubic | 577 | +23 % |
| Gyroid | 1680 | +14 % |
| Rectilinear or Line | none: gaps too narrow (at 20 % they work, +74 %) | |
| Lightning, Aligned Rectilinear | almost none | |

Cubic and Gyroid leave room for small pins and use much less plastic, but **nobody knows yet whether those small pins add strength**; the 2-D model can only draw Grid. The full table, with 20 % too, is in [RESEARCH.md](RESEARCH.md) section 17.2.

## Where on the part (experimental)

`zone` in `~/.lokwalls/pinlok.ini` (or `--zone` by hand) limits where pins go:

| zone | Pins go | Grid 35 % cube |
|---|---|---|
| `all` (default) | every suitable gap | 2448 pins |
| `rim` | only gaps within `zone_width` mm (default 5) of a wall | 1428 pins (5 mm), 1020 (3 mm) |
| `corners` | only gaps near corners of the outline (and round holes) | 272 pins (5 mm) |

![Where the pins go with each zone, seen from above](docs/images/pinlok-zones.webp)

Fewer pins use less plastic and time. But in the strength model the gain shrinks at least as fast as the plastic: pins in the gap next to each wall gave about a third of the full gain for a third of the plastic in a straight pull, and only a fifth of it in brittle bending. Corners could not be modelled; arithmetic suggests far less than half the gain. Details: [RESEARCH.md](RESEARCH.md) section 17.3.

(In Cura the zone cannot be chosen yet; the plug-in always pins all gaps.)


## Modes

| Mode | Pins | Push speed | For |
|---|---|---|---|
| **potato** (default) | small (at most 3 mm³), every 2 layers | 3 mm³/s, each push about a second | stock Ender 3 and other slow hot ends: short pushes, so plastic does not sit half-way down a gap and harden before the pin is finished |
| **balanced** | bigger (at most 8 mm³), every 4 layers | 3 mm³/s | the rhythm Oak Ridge used |
| **performance** | bigger (at most 12 mm³), every 4 layers | 8 mm³/s | hot ends that melt plastic quickly |

## What it costs

Measured on the G-code, not on a printer, for a 30 x 30 x 15 mm block with 2 walls and Grid 35 % (PrusaSlicer 2.8.1 default printer, slicer's own estimate 32 minutes):

| Mode | Pins | Extra plastic | Extra time (PinLoK's own estimate) |
|---|---|---|---|
| potato | 2379 | 4.3 cm³ | about 46 minutes |
| balanced | 1152 | 4.0 cm³ | about 35 minutes |
| performance | 1152 | 4.1 cm³ | about 19 minutes |

The slicer planned 6.8 cm³ for this block, so the pins add about 60 % more plastic: they turn 35 % infill into nearly solid infill, and the print takes roughly 1.5 to 2.5 times as long. The slicer's time estimate and the printer's progress display do not know about the pins.

## What the model says (theoretical)

**These are simulation results, not tests.** The 2-D strength model in `tools/strength_sim/sparse.py` (infill core only, no walls or skins) compared pinned Grid 35 % infill with plain flat solid infill of almost the same weight (all from `results/pinlok_modes.jsonl`):

| | Every weld holding until all go | Welds snapping one by one |
|---|---|---|
| Potato mode | +21 % | +16 % |
| Balanced mode | +26 % | +18 % |
| Performance mode | +27 % | +18 % |
| Pin tops on a layer line (the first version) | +19 to +27 % | +3 to +5 % |
| Grid 35 % with no pins | -75 % | -76 % |

Why the pin tops end 1.5 or 2.5 layers below the nozzle: with a whole number, each pin's top joint lies in the same plane as an infill layer line, and a crack running along that line hardly notices the pins.

The model assumes each pin fills its gap with a flat top and bonds to the sides as well as a normal weld. It knows nothing about cooling: Oak Ridge found that long stops in a **solid** wall cost more than pins gave back. Treat these numbers as a reason to print a test, nothing more.

**A second opinion (24 Oct 2026).** Two newer models built on real sliced G-code ([RESEARCH.md](RESEARCH.md) section 17.10) agree that **Grid or Triangles at 30 to 35 %** are the best infills for pins, and that pins roughly double the strength across the layers compared with the same infill unpinned. But one of them, where every bead is a perfect rectangle touching its neighbours over its whole width, finds pinned Grid **no stronger per gram than solid infill**. The advantage in the table above comes from rounded beads touching each other over less than their full width while a pin, poured flat, touches fully. How big that effect is on a real printer is unknown.

## Use it

- **Cura:** Walls section, tick **Pinned Infill (PinLoK)**, pick **PinLoK Mode**, set Infill Pattern to **Grid** at about 35 %.
- **PrusaSlicer / OrcaSlicer:** pick a print profile ending in **+ PinLoK** (the installer made it with Grid 35 %). Change the mode in `~/.lokwalls/pinlok.ini`.
- **By hand:** `python3 pinlok/engine.py file.gcode --mode potato` (or through the runner: `lokwalls.py --pattern pins file.gcode`; `--pattern flat --pins` runs FlatLock first, then PinLoK).
- **Check it:** open the result in the G-code viewer. Pins show as pink dots in the 3D view and pink diamonds in the cross-section, and the Checks tab says how many pins there are and whether any of them landed on a line instead of over a gap.

![PinLoK pins in a real Cura 5.11 file, cross-section in the viewer](docs/images/viewer-pinlok-section.webp)

## Not tested

A real print. Whether the pins really fill their gaps on a real printer, whether they string, whether nozzle ooze during the pushes leaves blobs, how a Bowden extruder copes with the extra retractions (about 300 on the test block in potato mode), strength. Whether the small pins in Cubic, Gyroid and similar infill add strength. Whether `rim` or `corners` zones do anything useful on a real part.
