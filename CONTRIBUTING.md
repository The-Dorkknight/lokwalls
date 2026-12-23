# Contributing

Thank you for looking. LoK Walls (FlatLock, PinLoK and EpoxyLoK) is a work in progress and the most useful things right now are:

1. **Print results.** Print the same part with and without FlatLock, PinLoK or EpoxyLoK tubes, break both, and say what happened. Photos of the outside surface help too.
2. **"It did not work in my slicer" reports**, with the slicer name and version, your operating system and the G-code file (zipped).
3. **macOS, Windows and Flatpak** try-outs of the installer.

## Reporting a problem

Use the bug form at <https://github.com/The-Dorkknight/lokwalls/issues>. It asks for the version (`python3 install.py --version`), your system, the slicer and the last lines of `~/.lokwalls/flatlock.log` or `pinlok.log`.

## Changing the code

- Python 3.8 compatible, standard library only (the engines have to run inside Cura's own Python). EpoxyLoK is the exception: it needs numpy, which Cura ships.
- `flatlock/engine.py`, `pinlok/engine.py` and `epoxylok/` are the single sources. After changing any of them run `python3 tools/sync_engine.py`, which copies them into the Cura plug-in; a test fails if you forget.
- Run `python3 -m unittest discover -s tests -v` before sending anything. No slicer is needed for the tests. `python3 -m pytest tests/epoxylok` runs the EpoxyLoK ones (numpy, pytest).
- The engine's promises are listed in [HOW_FLATLOCK_WORKS.md](HOW_FLATLOCK_WORKS.md), [HOW_PINLOK_WORKS.md](HOW_PINLOK_WORKS.md) and [HOW_EPOXYLOK_WORKS.md](HOW_EPOXYLOK_WORKS.md), and checked by `tools/flatlock/verify.py`, the viewer's checks and the EpoxyLoK slice check. A change that breaks one of them needs a very good reason.
- Shift-LoK (half-layer staggered walls, ADDMAN's patented technique) is not part of this app; please do not send it as a contribution.
- Do not write test results, measurements or compatibility claims into the documents unless you ran them. Say plainly what was not tested.

## Licence of contributions

LoK Walls is source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). By sending a contribution you agree that it is provided under the same licence and that you have the right to provide it. Third-party code keeps its own licence and must be listed in [THIRD_PARTY.md](THIRD_PARTY.md).

