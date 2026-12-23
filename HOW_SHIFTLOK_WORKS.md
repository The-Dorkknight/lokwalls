# How Shift-LoK works

**WORK IN PROGRESS.** This describes version `0.2.0-wip`. It has not been proven on a real printer. Shift-LoK is locked until ADDMAN gives permission, and is not for use in the United States ([PATENTS.md](PATENTS.md)).

Shift-LoK does not slice anything. Your slicer makes the G-code exactly as it always does, and Shift-LoK then changes a small part of it.

## The idea

A normal wall is a stack of beads. Every bead in a layer ends at the same height, so the joints between layers form flat sheets through the whole wall, and that is where prints split.

Shift-LoK prints every other inner wall half a layer higher. Count the walls inwards from the surface: the outer wall is wall 0 and is never touched; by default walls 1, 3, 5 ... are raised and walls 2, 4, 6 ... stay where they are. A raised bead now straddles the joint between two layers of its neighbours on both sides.

To make that work, three things change in a layer:

| | Height of the nozzle | Plastic | When it is printed |
|---|---|---|---|
| A raised bead | half a layer higher | the normal amount | **last**, after everything else on the layer |
| The **first** raised bead of a wall | half a layer higher | 1.5 times (it fills one and a half layers) | last, and slower |
| The **last** bead of a raised wall | the normal height | half (only half a layer is left to fill) | in its normal place |

Raised walls have to be printed last because a nozzle is wider than the hole it prints through. If a raised bead were already standing when the nozzle came to print the wall beside it at the normal height, the flat tip of the nozzle would plough through it.

## What it reads

- **Which lines are inner walls.** Slicers label what they print: `;TYPE:WALL-INNER` (Cura), `;TYPE:Perimeter` (PrusaSlicer), `;TYPE:Inner wall` or `; FEATURE: Inner wall` (OrcaSlicer). Outer walls are read too, but only to measure against.
- **Where each layer starts** (`;LAYER:n`, `;LAYER_CHANGE`, `; CHANGE_LAYER`) and the height most of it is printed at.
- **Which inner wall is which.** For every piece of inner wall it measures the distance to the nearest outer wall. Walls sit at regular distances, so that gives the wall number. Pieces that do not fit the pattern (thin gaps, odd corners) are called irregular and left alone.
- **What the printer was doing:** absolute or relative extrusion, how far and how fast the slicer retracts, the travel speed, which tool is active, which object is being printed (for "cancel object"), and the acceleration, jerk and pressure-advance commands in force.

## How it decides

A piece of inner wall is raised only if all of this is true:

1. It is an inner wall with the right number (1, 3, 5 ... or 2, 4, 6 ...).
2. **The same wall is straight below it** on the layer underneath, and **straight above it** on the next layer, within a quarter of a wall spacing sideways. This is checked every half millimetre along the wall, and where the answer changes the exact spot is searched for. Sloped walls, overhangs, the first and the last layer of a wall all fail this test and stay flat.
3. The stretch that qualifies is at least 3 mm long. Shorter ones are not worth a trip.
4. It is printed at the layer's own height, by the tool that finishes the layer.

And a whole layer is left alone if:

- it is the first layer, or there is no layer above it,
- it contains relative moves (`G91`) or switches between absolute and relative extrusion,
- anything on it is printed higher than the layer itself,
- anything on the **next** layer asks for a Z lower than the raised beads would be (a seam that ramps up, for example),
- the layers are thinner than 0.04 mm.

The raised height is half the layer height, or half the next layer's height if that is smaller, so the next layer's nozzle always clears it.

Then the plastic is worked out from what is underneath: a bead gets exactly enough to fill the gap between the top of the bead below it and its own top. That one rule gives the 1.5 times first bead, the normal raised beads and the half last bead, and it works with changing layer heights.

## How it writes

- **Everything that is not a raised wall stays in its place**, in the same order, with the same coordinates.
- **Where a raised wall used to be**, nothing is printed. If the slicer pushed the filament forward just before that wall, that push is held back until something is really printed, so no blob is left behind. If the nozzle is now somewhere other than the slicer assumes, a travel move takes it there, with a retraction if the trip is longer than 1.5 mm.
- **At the end of the layer** comes a block between `;SHIFTLOK_RAISED_WALLS_START` and `;SHIFTLOK_RAISED_WALLS_END`: the nozzle rises half a layer, and each raised stretch is printed with the slicer's own speed, retraction length and speed, and the acceleration and pressure-advance commands that were in force for that wall. Then those settings are put back to what the layer ended with.
- **The nozzle never goes back down** after the block. The next layer starts from where the last raised wall ended.
- Raised walls of an object are wrapped in that object's own "cancel object" markers.
- With absolute extrusion, every later E value is shifted so the totals stay right.
- A wall line that only partly qualifies is cut in two (arcs too).

## The promises, and the checker

`tools/shiftlok/verify.py` is a second program with its own G-code reader. It shares no code with the engine. Give it the original and the processed file and it checks:

1. Everything that is not an inner wall is printed exactly as before: same place, same height, same plastic, same speed, same order.
2. Every bit of inner wall is still printed exactly once, along the same path.
3. An inner wall is either at its normal height or raised by at most half a layer, and never lower. Raised beads are never faster than the slicer chose.
4. Beads stack up without gaps or overlaps: the bottom of every inner-wall bead is where the top of the bead below it is.
5. Every raised bead has an inner wall above it on the next layer.
6. The nozzle never moves lower than a raised bead while it is close to it.
7. The filament is not pulled back when a line starts printing, and none is pushed out while standing still.
8. No command was lost or reordered, and nothing unexpected was added.
9. Every line is printed with the same acceleration, jerk and pressure-advance settings, and inside the same "cancel object" markers, as in the original.
10. The nozzle is never lower than something already printed beside it more often than in the original; no move leaves the area or the speed range the original uses; no more long travel is done with the filament pushed forward.

Where a raised wall starts or stops, the spot is found to a fraction of a millimetre, not exactly. So check 4 allows up to one millimetre in a row, and 2 % in total, where the heights do not meet exactly.

The test suite runs this checker on every result, and also breaks correct results on purpose to make sure the checker notices.

## Safety nets inside the engine

- If anything cannot be read with certainty, the file is left exactly as the slicer made it and a message says why.
- Every wall line that is cut up must be accounted for from end to end, and every millimetre taken out must be put back. If not, it stops and leaves the file alone.
- The thick first beads and the half last beads should cancel out. If the plastic on the inner walls would change by more than 6 %, it stops and leaves the file alone.
- A file is written to a temporary name first and only then swapped in.
- G-code that already went through Shift-LoK, or through the sister project FlatLock, is left as it is.

## How the slicers run it

- **Cura:** the plug-in adds an Interlocking Wall Pattern setting (and two Shift-LoK settings once unlocked) to the Walls section. When Cura is about to save or send G-code, the plug-in hands the G-code to the engine and puts the result back. Nothing is written to disk by the plug-in.
- **PrusaSlicer and OrcaSlicer:** both can run a "post-processing script" on every exported file. The installer makes copies of your print profiles that name `~/.lokwalls/lokwalls.py --pattern shift` as that script. The slicer starts it with the path of the G-code file, and it changes the file in place.

## What it never does

- It never touches the outer wall, infill, supports, bridges or skirts.
- It never lowers the nozzle below the height the slicer chose.
- It never edits your own slicer profiles; it only adds copies.
- It never uses the network.
- It does not look at where you are.
