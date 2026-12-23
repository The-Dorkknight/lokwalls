# EpoxyLoK tests

- `test_engine.py`, `meshes.py`: the EpoxyLoK engine's own tests (EpoxyLoK 0.3.1-wip).
- `test_window.py`: the PrusaSlicer/OrcaSlicer window's work without a window.
- `run_engine.py`: the engine against the real CuraEngine, with controls that must fail.
- `cura_panel/run.sh` + `PanelCheck/`: installs LoK Walls **with its own installer** into a throwaway Cura
  profile and works the EpoxyLoK control panel in the real Cura with simulated mouse and keyboard.
- `run_slicers.py` + `orca_presets.py`: real PrusaSlicer and OrcaSlicer command lines, with controls.

```
python3 -m pytest -q tests/epoxylok                                                  # numpy, pytest
python3 tests/epoxylok/run_engine.py --cura <unpacked Cura AppImage>
tests/epoxylok/cura_panel/run.sh <unpacked Cura AppImage> 5.14 bar.stl <out folder>    # bar: 60 x 20 x 40 mm
python3 tests/epoxylok/orca_presets.py <OrcaSlicer>/resources /tmp/orca
xvfb-run -a python3 tests/epoxylok/run_slicers.py --prusa <PrusaSlicer AppRun> --orca <OrcaSlicer AppRun> \
    --orca-settings /tmp/orca/machine.json /tmp/orca/process.json
```

Results on 23 December 2026 (Linux, unpacked AppImages, virtual screen): Cura 5.13.0 42/42 and 5.14.0
42/42; CuraEngine 5.14 19/19; PrusaSlicer 2.8.1 + OrcaSlicer 2.3.1 16/16. Run `ulimit -n 4096` first in
containers. A 10 mm tall bar gets no tubes (shortest tube 15 mm): use one at least 20 mm tall.
