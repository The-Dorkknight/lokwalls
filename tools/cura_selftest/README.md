# Cura self-test (developer tool)

`LoKWallsSelfTest` is a second, tiny Cura plug-in that drives a real Cura from start to finish so the LoK Walls plug-in can be tested without clicking: it adds a Creality Ender-3 printer if there is none, sets the walls, picks FlatLock (and PinLoK if asked), loads a model, waits for slicing, then writes the G-code three ways: untouched (`original.gcode`), as Cura's own Save does (`changed.gcode`), and a second time (`second.gcode`, which must be the same: nothing is done twice).

It does nothing unless `LOKWALLS_SELFTEST_STL` is set. Do not install it in the Cura you print with. The other variables are listed at the top of `LoKWallsSelfTest/__init__.py`.

```
# install LoK Walls into a throw-away Cura profile, copy LoKWallsSelfTest next to it, then:
export LOKWALLS_SELFTEST_STL=/path/to/model.stl
export LOKWALLS_SELFTEST_OUT=/path/to/output-folder
export LOKWALLS_SELFTEST_PINS=potato        # optional: PinLoK as well
cura            # on a machine without a screen: xvfb-run -s "-screen 0 1600x1000x24" cura

cmp output-folder/changed.gcode output-folder/second.gcode    # must be identical
python3 view.py output-folder/changed.gcode --original output-folder/original.gcode
```

`result.txt` in the output folder says what happened. In containers, run `ulimit -n 4096` first; the test already switches off Cura's engine crash reporter, which otherwise runs out of memory there.

The EpoxyLoK control panel has its own real-Cura test: `tests/epoxylok/cura_panel/run.sh`.
