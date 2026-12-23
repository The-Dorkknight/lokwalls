# Third-party notices

LoK Walls' licence ([PolyForm Noncommercial 1.0.0](LICENSE.md)) covers only the code and documents written for LoK Walls. Everything named below belongs to its own authors and keeps its own licence.

**LoK Walls is not affiliated with, endorsed by or supported by UltiMaker, Prusa Research, the OrcaSlicer project, Bambu Lab, Elegoo, Flashforge, ADDMAN, Local Motors, RapidFlight, Markforged, Stratasys, CNC Kitchen or anyone else named here.** Product names are used only to say what LoK Walls works with.

## Code

LoK Walls contains **no third-party code**. The engines, installer and viewer use only the Python standard library; EpoxyLoK needs numpy (below).

- LoK Walls merges the author's own earlier apps FlatLock, FlatLock + PinLoK and EpoxyLoK. Same author, same licence.
- The Cura plug-in talks to Cura and Uranium through their plug-in interfaces when Cura loads it. Cura and Uranium are LGPL-3.0 and are not included here: <https://github.com/Ultimaker/Cura>, <https://github.com/Ultimaker/Uranium>.
- Adding a setting to an already loaded printer definition is not something Cura offers officially. The plug-in uses the same approach that community setting plug-ins use, notably those by fieldOfView (<https://github.com/fieldOfView>). No code was copied.
- The profile formats and the way post-processing scripts are started were learned by reading the public source of PrusaSlicer 2.8.1 (<https://github.com/prusa3d/PrusaSlicer>, AGPL-3.0) and OrcaSlicer 2.3.1 (<https://github.com/SoftFever/OrcaSlicer>, AGPL-3.0). No code was copied.
- EpoxyLoK (`epoxylok/`, in the Cura plug-in as `epoxylok/`, with `ControlPanel.py/.qml`) comes from the author's separate EpoxyLoK project (0.3.1-wip). Same author, same licence. Its PrusaSlicer/OrcaSlicer window needs numpy (<https://numpy.org>, BSD-3-Clause), which you install yourself; inside Cura it uses the numpy Cura ships. The two slicers' project formats it writes were learned from files those programs write themselves; no code was copied.
- The PinLoK idea and its sources are under Ideas below.
- The drawing tools in `tools/flatlock` use matplotlib if you install it (<https://matplotlib.org>); the strength model in `tools/strength_sim` also uses numpy and scipy.

## Test files

`tests/fixtures/*.gcode.gz` are G-code files produced by running PrusaSlicer 2.8.1, OrcaSlicer 2.3.1 and CuraEngine 5.11.0 on `tests/fixtures/fixture.stl` (a small part made for these tests). They contain start and end G-code and settings comments that come from those slicers' bundled printer profiles. See `tests/fixtures/README.md`.

## Ideas

- **PinLoK** follows Oak Ridge National Laboratory's published Z-pinning work: Duty et al., Solid Freeform Fabrication Symposium 2018 (<https://utw10945.utweb.utexas.edu/sites/default/files/2018/198%20ZPinningApproachforReducingMechanicalAnisotr.pdf>) and 2019 (<https://utw10945.utweb.utexas.edu/sites/default/files/2019/147%20Increasing%20the%20Interlayer%20Bond%20of%20Fused%20Filament%20F.pdf>), and <https://ornl.gov/publication/z-pinning-approach-3d-printing-mechanically-isotropic-materials>. No code from them (none was published) was used.
- **EpoxyLoK**: filling printed channels with epoxy was published long before (see the paper [Resin to Believe](https://github.com/The-Dorkknight/resin-to-believe), section 14).
- Layer-strength measurements quoted in [RESEARCH.md](RESEARCH.md) are from CNC Kitchen (<https://www.cnckitchen.com>).
- **Brick layers** (not in this app, but the yardstick in the research): PrusaSlicer feature request #1823 (<https://github.com/prusa3d/PrusaSlicer/issues/1823>), CNC Kitchen's "Brick Layers" article (<https://www.cnckitchen.com/blog/brick-layers-make-3d-prints-stronger>), the scripts by TenTech (<https://github.com/TengerTechnologies/Bricklayers>) and Geek Detour (<https://github.com/GeekDetour/BrickLayers>), and the OrcaSlicer pull request #8181 (<https://github.com/OrcaSlicer/OrcaSlicer/pull/8181>). Patented by ADDMAN; see [PATENTS.md](PATENTS.md).

## Patents

See [PATENTS.md](PATENTS.md). Nothing in this repository is legal advice, and the licence gives no rights under anyone else's patents.
