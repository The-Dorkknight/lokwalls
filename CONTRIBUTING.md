# Contributing

Thank you for looking. LoK Walls (FlatLock + Shift-LoK) is a work in progress and the most useful things right now are:

1. **Print results.** Print the same part with and without the pattern, break both, and say what happened. Photos of the outside surface help too.
2. **"It did not work in my slicer" reports**, with the slicer name and version, your operating system and the G-code file (zipped).
3. **macOS, Windows and Flatpak** try-outs of the installer.

Shift-LoK is locked and not offered for use in the United States without ADDMAN's permission ([PATENTS.md](PATENTS.md)). Please do not send Shift-LoK print results made there.

## Reporting a problem

Use the bug form at <https://github.com/The-Dorkknight/lokwalls/issues>. It asks for the version (`python3 install.py --version`), your system, the slicer and the last lines of `~/.lokwalls/flatlock.log or shiftlok.log`.

## Changing the code

- Python 3.8 compatible, standard library only (the engine has to run inside Cura's own Python).
- `flatlock/engine.py`, `shiftlok/engine.py` and `lokwalls/lock.py` are the single sources. After changing any of them run `python3 tools/sync_engine.py`, which copies them into the Cura plug-in; a test fails if you forget.
- Run `python3 -m unittest discover -s tests -v` before sending anything. No slicer is needed for the tests.
- The engine's promises are listed in [HOW_FLATLOCK_WORKS.md](HOW_FLATLOCK_WORKS.md) and [HOW_SHIFTLOK_WORKS.md](HOW_SHIFTLOK_WORKS.md) and enforced by `tools/*/verify.py`. A change that breaks one of them needs a very good reason.
- Do not write test results, measurements or compatibility claims into the documents unless you ran them. Say plainly what was not tested.

## Licence of contributions

LoK Walls is source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). By sending a contribution you agree that it is provided under the same licence and that you have the right to provide it. Third-party code keeps its own licence and must be listed in [THIRD_PARTY.md](THIRD_PARTY.md).

Do not commit the real unlock code anywhere in the open; only its fingerprint belongs in the source (`tools/set_unlock_code.py`).
