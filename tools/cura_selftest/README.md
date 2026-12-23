# Cura self-test (developer tool)

`ShiftLoKSelfTest` is a second, tiny Cura plug-in that drives a real Cura from start to finish so the Shift-LoK plug-in can be tested without clicking: it adds a Creality Ender-3 printer if there is none, sets 4 walls, ticks Shift-LoK, loads a model, waits for slicing, then writes the G-code three ways (untouched, through Shift-LoK, and through Shift-LoK a second time).

It does nothing unless the environment variable `SHIFTLOK_SELFTEST_STL` is set. Do not install it in the Cura you print with.

```
# copy both plug-ins into a throw-away Cura profile, then:
export SHIFTLOK_SELFTEST_STL=/path/to/model.stl
export SHIFTLOK_SELFTEST_OUT=/path/to/output-folder
cura            # on a machine without a screen: xvfb-run -s "-screen 0 1600x1000x24" cura

python3 tools/verify.py output-folder/original.gcode output-folder/shiftlok.gcode
cmp output-folder/shiftlok.gcode output-folder/second.gcode    # must be identical
```

`result.txt` in the output folder says what happened. In containers, run `ulimit -n 4096` first; the test already switches off Cura's engine crash reporter, which otherwise runs out of memory there.

Used on 6 October 2026 with the Linux AppImages of Cura 5.8.1 and 5.11.0.
