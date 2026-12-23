# Third-party notices

LoK Walls' licence ([PolyForm Noncommercial 1.0.0](LICENSE.md)) covers only the code and documents written for LoK Walls. Everything named below belongs to its own authors and keeps its own licence.

**LoK Walls is not affiliated with, endorsed by or supported by UltiMaker, Prusa Research, the OrcaSlicer project, Bambu Lab, Elegoo, Flashforge, ADDMAN, Local Motors, RapidFlight, Markforged, Stratasys, CNC Kitchen or anyone else named here.** Product names are used only to say what LoK Walls works with.

## Code

LoK Walls contains **no third-party code**. It uses only the Python standard library.

- LoK Walls merges the author's own earlier projects FlatLock and Shift-LoK. Same author, same licence.
- The Cura plug-in talks to Cura and Uranium through their plug-in interfaces when Cura loads it. Cura and Uranium are LGPL-3.0 and are not included here: <https://github.com/Ultimaker/Cura>, <https://github.com/Ultimaker/Uranium>.
- Adding a setting to an already loaded printer definition is not something Cura offers officially. The plug-in uses the same approach that community setting plug-ins use, notably those by fieldOfView (<https://github.com/fieldOfView>). No code was copied.
- The profile formats and the way post-processing scripts are started were learned by reading the public source of PrusaSlicer 2.8.1 (<https://github.com/prusa3d/PrusaSlicer>, AGPL-3.0) and OrcaSlicer 2.3.1 (<https://github.com/SoftFever/OrcaSlicer>, AGPL-3.0). No code was copied.
- EpoxyLoK (`epoxylok/`, in the Cura plug-in as `epoxylok/`, with `ControlPanel.py/.qml`) comes from the author's separate EpoxyLoK project (0.3.1-wip). Same author, same licence. Its PrusaSlicer/OrcaSlicer window needs numpy (<https://numpy.org>, BSD-3-Clause), which you install yourself; inside Cura it uses the numpy Cura ships. The two slicers' project formats it writes were learned from files those programs write themselves; no code was copied.
- The drawing tool in `tools/` uses matplotlib if you install it (<https://matplotlib.org>); the strength model in `tools/strength_sim` also uses numpy and scipy.

## Test files

`tests/fixtures/*.gcode.gz` are G-code files produced by running PrusaSlicer 2.8.1, OrcaSlicer 2.3.1 and CuraEngine 5.11.0 on `tests/fixtures/fixture.stl` (a small part made for these tests). They contain start and end G-code and settings comments that come from those slicers' bundled printer profiles. See `tests/fixtures/README.md`.

## Ideas

Staggered ("brick layer") walls are an old idea, and Shift-LoK is far from the first tool to do them:

- PrusaSlicer feature request #1823, "Alternating perimeter layers (hexagonal walls)", 14 February 2019: <https://github.com/prusa3d/PrusaSlicer/issues/1823>
- CNC Kitchen's "Brick Layers" article and strength tests, February 2024: <https://www.cnckitchen.com/blog/brick-layers-make-3d-prints-stronger>
- Brick-layer post-processing scripts by TenTech (<https://github.com/TengerTechnologies/Bricklayers>) and Geek Detour (<https://github.com/GeekDetour/BrickLayers>), both GPL-3.0
- The OrcaSlicer pull request "Brick Layers / Staggered Perimeter implementation": <https://github.com/OrcaSlicer/OrcaSlicer/pull/8181>

The code was written without copying code from any of these. It reaches the same kind of result its own way (see [HOW_SHIFTLOK_WORKS.md](HOW_SHIFTLOK_WORKS.md)).

## Patents

See [PATENTS.md](PATENTS.md). Nothing in this repository is legal advice, and the licence gives no rights under anyone else's patents.
