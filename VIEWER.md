# The G-code viewer

**WORK IN PROGRESS.** Version `0.2.0-wip`. It shows what a G-code file *asks the printer to do*. It is not a photograph of a print, and it has never been compared with a real print.

Cura's own preview can only cut the model with a flat (horizontal) plane. This viewer cuts it at **any angle**, shows the **cross-section** where the cut slices through the plastic, and **checks** a processed file against the original.

## Opening it

| How | What to do |
|---|---|
| Any system | Double-click `View-Gcode-Linux.sh`, `View-Gcode-Mac.command` or `View-Gcode-Windows.bat`. Or drop a `.gcode` file onto the launcher. |
| From the installer | Press **G-code viewer…**. |
| Terminal | `python3 view.py file.gcode` or `python3 view.py processed.gcode --original before.gcode`. |
| No window | `python3 view.py processed.gcode --original before.gcode --text` prints the checks. |

It needs Python 3.8+ and the window toolkit (`python3-tk` on Linux), like the installer. Nothing is sent anywhere.

**To compare**, export the same model twice from your slicer: once with the pattern set to *off* (the original), once with FlatLock or Shift-LoK. Open the processed file, then press **Compare…** and choose the original.

## The three tabs

![A diagonal cut through a Shift-LoK file](docs/images/viewer-diagonal-cut.webp)

**3D view.** Drag to turn, right-drag to move, wheel to zoom, double-click to reset. Tick *Cut the model* and use the plane controls:

- **Tilt**: 0° is an upright cut, 90° is flat (what Cura does), anything in between is a diagonal cut.
- **Turn round**: which way the plane faces.
- **Position**: where the plane sits, from one side of the model to the other.
- Presets *Flat*, *Front*, *Side*, *Diagonal*, *Corner*; *Show the other side* keeps the other half.
- The layer sliders hide layers; the tick boxes along the bottom hide features (outer wall, infill, …).

**Cross-section.** Shows where the plane slices through the plastic, one little oval per bead. With a vertical cut (tilt 0°) the ovals are drawn to scale, so you can see whether walls are fat and thin or staggered:

![Shift-LoK: raised walls half a layer higher](docs/images/viewer-shiftlok-section.webp)

![FlatLock: fat and thin walls](docs/images/viewer-flatlock-section.webp)

Left is the original, right the processed file, same plane and scale. Wheel zooms towards the pointer; click a bead to read its layer, height, estimated line width, flow and speed. With a tilted cut the beads are shown as dots, because their true shape depends on the angle.

**Checks.** Facts about the file, then (if an original is loaded) original against processed, each marked PASS, WARN, FAIL or INFO:

![Checks tab](docs/images/viewer-checks.webp)

| Check | What it means |
|---|---|
| Same number of layers | Nothing was added or lost. |
| Total plastic, and the biggest change on one layer | The processed file pushes about the same amount of filament. |
| Outer wall, skin, infill, support, … every move identical | Everything that should not change did not: same place, same height, plastic within 0.2 %, same speed. |
| Inner wall length | The walls still cover the same ground. |
| Nothing printed lower than the layer height | The nozzle is never asked to go below what the slicer planned. |
| Raised by at most half a layer | Shift-LoK's raised walls are not higher than promised. |
| Peak flow | The printer is not asked for more plastic per second than before (check your hot end's limit). |
| PinLoK pins | How many pins and how much plastic they add, and whether every pin sits over an open gap (at least 0.35 mm from the lines of its layer). The plastic check above counts moving beads only; the pins are reported on their own line. |

**PinLoK pins** are plastic pushed without moving, so they are not beads: the 3D view shows each as a pink dot where the nozzle stopped (bigger dot, more plastic), and the cross-section shows the pins within 1 mm of the plane as pink diamonds. The viewer cannot know how deep each pin ran.

![PinLoK pins in the cross-section](docs/images/viewer-pinlok-section.webp)

**Colour by** (left): feature; *height above layer* (grey = normal, red = raised half a layer); *line width* (blue thin, red fat); flow rate; speed; layer.

The button **Run the full independent checker** runs `tools/shiftlok/verify.py` and/or `tools/flatlock/verify.py` (their own readers, ten checks for Shift-LoK) on the two files and shows the output.

## What it can and cannot tell you

- Line widths and flow are **estimates** from the plastic pushed, the move length and the layer height. They assume a 1.75 mm filament unless the file says otherwise, and one-layer-high beads (so Shift-LoK's first thick bead looks wider than it is).
- It checks that the G-code is **consistent with** what FlatLock and Shift-LoK promise. It cannot tell you whether the plastic will bond, whether the part will be stronger, or how the printer's firmware will cope. Nothing here has been printed.
- It does not draw travel moves, retractions as events, or the first lines of the start G-code (before the first layer). Retraction and travel totals are shown as numbers.
- Arcs (`G2`/`G3`) are drawn as short straight pieces. Binary G-code (`.bgcode`) cannot be read.
- It reads each file in a stream. A 27 MB file took about 4 seconds to open and about 250 MB of memory on the test computer (a fast one); big files are thinned while you turn them and drawn fully when you let go. **Not timed on old hardware.**
- The checks were run on four real original-and-processed pairs (Cura with Shift-LoK, Cura with FlatLock, OrcaSlicer and Cura Benchy) and all passed once a rounding false alarm was fixed. Those files were made by this project's own engines. That the checks catch damage is shown only on synthetic files in the tests (a changed outer wall, a lowered nozzle, over-raised beads, extra flow).
