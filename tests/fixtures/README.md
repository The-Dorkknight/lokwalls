# Test fixtures

Real G-code, so the tests exercise what slicers actually write. All were sliced on 5 October 2026 from `fixture.stl`, a 26 x 18 x 3.2 mm block with a 7 mm hole and one sloped end, made for these tests. 0.2 mm layers, 4 walls, 0.4 mm nozzle, 1.75 mm filament unless noted.

| File | Made with | Notes |
|---|---|---|
| `prusaslicer-2.8.1_classic_relative.gcode.gz` | PrusaSlicer 2.8.1 command line, default printer | classic perimeters, relative E |
| `prusaslicer-2.8.1_arachne_absolute.gcode.gz` | PrusaSlicer 2.8.1 command line, default printer | Arachne perimeters, absolute E |
| `orcaslicer-2.3.1_neptune4_klipper.gcode.gz` | OrcaSlicer 2.3.1 command line, bundled "Elegoo Neptune 4 (0.4 nozzle)" profiles | Klipper flavour, relative E, Arachne |
| `orcaslicer-2.3.1_bambu-a1_arcs.gcode.gz` | OrcaSlicer 2.3.1 command line, bundled "Bambu Lab A1 0.4 nozzle" profiles | `; FEATURE:` comments, `G2`/`G3` arcs. `G92 E0` was added to the layer-change G-code because the command line demanded it. |
| `curaengine-5.11.0_absolute.gcode.gz` | CuraEngine 5.11.0 with `fdmprinter.def.json` | absolute E, 2.85 mm filament (the definition's default) |
| `curaengine-5.11.0_relative.gcode.gz` | same | relative E |
| `prusaslicer-2.8.1_grid35_cube.gcode.gz` | PrusaSlicer 2.8.1 command line, a 30 x 30 x 15 mm cube, 23 October 2026 | 2 perimeters, Grid 35 %, Marlin 2, relative E (for PinLoK) |
| `orcaslicer-2.3.1_neptune4_grid35_cube.gcode.gz` | OrcaSlicer 2.3.1 command line, the same cube, bundled "Elegoo Neptune 4 (0.4 nozzle)" profiles, 23 October 2026 | Grid 35 %, Klipper object labels that close after the next layer's marker (for PinLoK) |

The files contain start and end G-code and settings comments from those slicers' bundled profiles; see [THIRD_PARTY.md](../../THIRD_PARTY.md).

`tests/gen.py` makes the small synthetic towers the other tests use.

`review/` holds small hand-built files, one for each fault an independent review found; see [review/README.md](review/README.md).
