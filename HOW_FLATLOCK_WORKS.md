# How FlatLock works

**WORK IN PROGRESS.** This describes version `0.2.0-wip`. It has not been proven on a real printer, and a [strength model](tools/strength_sim/README.md) shows no strength gain for this pattern.

Plain English first, details after.

## The idea in one picture

![Cross-section before and after](docs/images/flatlock-cross-section.webp)

A normal print stacks every wall line exactly on top of the one below. The seams between neighbouring lines run straight up through the part, and so do the weak joints between layers.

FlatLock makes every other inner wall line fat and the ones between them thin, then swaps fat and thin on the next layer. A fat line is wider than normal, a thin one narrower, so the seam between two neighbours moves a little to one side on one layer and to the other side on the next. Each fat line overlaps the edges of the two lines below it. Nothing moves up or down: every layer keeps its normal height.

With the default strength of 25 % a fat line gets 125 % of the normal plastic and a thin one 75 %. Together they use the same plastic as two normal lines. Because the wall next to the surface is treated more gently, one layer can end up a few percent over and the next a few percent under; over every pair of layers it evens out.

## What it reads

- The finished G-code file, exactly as Cura, PrusaSlicer or OrcaSlicer wrote it.
- The comments slicers put in that file to say what is being printed: `;TYPE:WALL-INNER`, `;TYPE:Perimeter`, `;TYPE:Inner wall`, `; FEATURE: Inner wall` and their outer-wall versions, plus the layer markers (`;LAYER:12`, `;LAYER_CHANGE`, `; CHANGE_LAYER`).
- `~/.lokwalls/flatlock.ini` for your settings (PrusaSlicer and OrcaSlicer), or Cura's own settings (the Cura plug-in).

It reads nothing else. It does not use the network and does not look at your models.

## What it changes

Only two kinds of numbers, and only on inner-wall lines that qualify:

1. the **E** value (how much filament to push) is multiplied by the fat or thin factor,
2. the **F** value (speed) of fat lines is divided by the same factor, so plastic per second stays what the slicer planned. The original speed is put back on the very next move.

At the very end of the file it adds a few comment lines saying what it did.

If the file uses absolute E values (Cura's default), every later E value in the file is shifted by the small running difference so the printer still pushes exactly the amounts the slicer asked for everywhere else.

## What it never does

- It never adds, deletes or reorders a line. The output has the same lines in the same order.
- It never changes an X, Y or Z position, a temperature, a fan speed or a retraction.
- It never touches the outer wall, infill, top and bottom skin, supports, skirts, bridges or overhangs.
- It never edits your own slicer profiles. The installer makes copies.
- If anything goes wrong, it leaves the G-code file exactly as the slicer made it and tells the slicer, which shows you the message.

## When it refuses

FlatLock would rather do nothing than guess. It stops, changes nothing and says why when it meets:

- binary G-code (`.bgcode`),
- numbered lines (`N10 G1 ...`) or numbers in scientific notation,
- a `G90` or `G91` after `M82`/`M83` followed by extrusion, when it cannot tell which firmware the file is for. Klipper, RepRapFirmware and older Marlin keep `M83` in force after a `G90`; Marlin 2 does not. PrusaSlicer and OrcaSlicer write the firmware type into the file (`gcode_flavor`), and FlatLock follows that. Cura does not, so there the fix is to put `M83` (or `M82`) after the `G90` in your custom G-code.
- a result where fat and thin do not cancel (see the safety net below).

## How it decides which lines qualify

For every layer:

1. **Find the walls.** Collect each continuous run of inner-wall and outer-wall moves.
2. **Measure.** Cut each inner wall into pieces about 4 mm long. For several points on every piece, measure the distance to the nearest outer wall on the same layer.
3. **Number the walls.** The inner wall nearest the outer wall is wall 1, the next one in is wall 2, and so on. The spacing between walls is worked out from the measurements themselves, so it does not matter which slicer or line width you use. (As a cross-check it also estimates the spacing from the amount of plastic, which works for both Cura's and PrusaSlicer's way of sizing lines.)
4. **Pick fat or thin.** Wall number plus layer number: even means fat, odd means thin. That single rule gives the checkerboard, and because the wall number comes from the distance to the surface it lines up from one layer to the next without the layers having to be printed in the same order.
5. **Check the neighbours.** A piece is only changed if all of these are true:
   - the inner wall right beside it is being changed too (so a fat line always has a thin neighbour making room for it, and the other way round),
   - the layer below has the same-numbered wall in the same place, and so does the layer above,
   - the outer surface has moved less than a quarter of a wall spacing between those layers (so the wall is close to vertical and fat really lands on thin).
6. **Go gently near the surface.** Wall 1 touches the outer wall, so by default it only gets half the strength. "Maximum" surface protection leaves it alone completely.

Anything that fails a check is printed exactly as the slicer intended. The summary at the end of the file lists how many metres were left alone and why.

A last safety net: after working through the file FlatLock adds up the plastic on the inner walls before and after. Fat and thin should cancel. If the total has moved by more than 6 % something was misread, and it throws its work away and reports an error instead.

![Two layers from above](docs/images/flatlock-top-view.webp)

## How each slicer runs it

**Cura.** The plug-in adds an Interlocking Wall Pattern setting, plus FlatLock's three settings, to the Walls section of every printer. Whenever Cura is about to write G-code (for example *Save to Disk*), it announces that to its plug-ins first. If the pattern is set to FlatLock, it passes Cura's G-code through the engine and hands it back. The first time it runs, the plug-in also adds its settings to your list of visible settings so you do not have to hunt for them (Cura then shows your visibility preset as *Custom*). It marks the G-code so a second save does not process it twice.

**PrusaSlicer and OrcaSlicer.** Both have a *post-processing scripts* setting inside the print (process) profile: a command the slicer runs on the G-code file when it exports or uploads it. The installer:

- copies the engine to `~/.lokwalls/lokwalls.py --pattern flat`,
- makes a copy of each of your own print profiles named `<name> + FlatLock`, and of the built-in profile you last used plus its siblings for the same printer,
- puts the command `"<your python>" "~/.lokwalls/lokwalls.py" --pattern flat` into those copies, keeping any script that was already there,
- raises the wall count in the copies to 4 if it was lower.

Choosing a `+ FlatLock` profile is the on switch. Choosing the normal profile is the off switch.

For built-in PrusaSlicer profiles the copy has to contain every setting written out in full, because PrusaSlicer fills in anything missing from its defaults rather than from the parent profile. For OrcaSlicer the copy only lists what is different and names its parent, which is how OrcaSlicer stores its own user profiles.

## Files it creates

| Where | What |
|---|---|
| `~/.lokwalls/lokwalls.py` | the engine PrusaSlicer and OrcaSlicer call |
| `~/.lokwalls/flatlock.ini` | your settings |
| `~/.lokwalls/flatlock.log` | one line per export |
| Cura: `plugins/LoKWalls/` in Cura's data folder | the plug-in |
| PrusaSlicer: `print/<name> + FlatLock.ini` | profile copies |
| OrcaSlicer: `user/<id>/process/<name> + FlatLock.json` and `.info` | profile copies |

**Remove** in the installer deletes exactly these and nothing else. A profile you named `something + FlatLock` yourself is never overwritten and never removed unless it actually calls FlatLock. Running the installer again does not overwrite copies it made earlier (it only refreshes the command inside them if Python or FlatLock moved), so your edits to them stay. `~/.lokwalls` is kept for as long as any slicer's profiles still use it, and other files you may have put in that folder are left alone.

## Why pure Python

The engine is one file with no dependencies so the same copy can run inside Cura (which brings its own Python) and from any Python 3.8+ that PrusaSlicer or OrcaSlicer can call, with nothing to compile. It streams the file three layers at a time, so memory use stays around 25 MB whatever the file size. It handles roughly 1 MB of G-code per second on the test machine. A compiled core would be faster and may come later.

## Checking it yourself

`tools/flatlock/verify.py before.gcode after.gcode` re-reads both files with a separate, much simpler G-code reader and confirms the promises above: same lines, same positions, only inner-wall flow changed, only allowed factors used, fat walls slowed, and fat always over thin wherever two changed walls overlap. The test suite runs that check on G-code from all three slicers.
