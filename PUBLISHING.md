# Publishing LoK Walls

**Do not publish this yet.** This is a private test build. Shift-LoK is covered by ADDMAN patents and ADDMAN has not been asked. Keep the repository private (or just on your computer) until they reply.

## Testing it now

Unzip, open the folder, and double-click `Install-Linux.sh` (Linux, choose *Run*) or `Install-Mac.command` (Mac, first time right-click, *Open*). Windows: `Install-Windows.bat`. The test unlock code is **54321**. The window and the screens say "TEST BUILD".

## Changing the unlock code

```
python3 tools/set_unlock_code.py 12345            adds 12345; old codes keep working
python3 tools/set_unlock_code.py 12345 --replace  12345 becomes the only code
```
Only a fingerprint goes into `lokwalls/lock.py`. The 54321 test code should be replaced (`--replace`) with ADDMAN's real code before anything is public. To unlock for a single machine without the window: `python3 install.py --unlock 12345`. To lock again: delete `~/.lokwalls/unlock.json` and the `unlock.json` in the Cura plug-in folder.

## When ADDMAN agrees

1. Get from them: the code, the wording they accept, whether the logo may be shown and the web address of the code page.
2. Edit `lokwalls/lock.py`: set `ADDMAN_URL`, adjust the `SPLASH_*` texts, set `ADDMAN_APPROVED = True` (this removes the "TEST BUILD" banners). Put their logo at `assets/addman-logo.png`.
3. `python3 tools/set_unlock_code.py NNNNN --replace`, then `python3 -m unittest discover -s tests` (one test checks the code itself is not in the files).
4. Edit README.md and PATENTS.md so the wording matches what they agreed, and remove the private-test banners.
5. Publish.

If they say no: remove Shift-LoK (the `shiftlok/` folder, the engine copies, the unlock code) rather than publishing it locked, and publish FlatLock only.

## With GitHub Desktop

1. Unzip. 2. **File > Add Local Repository** and pick the folder (if it says it is not a repository, choose *create a repository here*). 3. Commit, then **Publish repository**, name `lokwalls`. **Keep this code private stays ticked** until ADDMAN has answered. 4. When it is time to go public: Repository settings on github.com > change visibility.

One-time clicks on github.com after going public: **Settings > Pages** (Deploy from a branch, `main`, `/docs`); check the **Actions** tab (the workflows have never been run, a red run tells you which test fails on which system).

GitHub can take a repository down under its own rules if a patent holder complains. Keep the zip.
