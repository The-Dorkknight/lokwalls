# Publishing LoK Walls

This build is meant to be public: it has no Shift-LoK code (see [PATENTS.md](PATENTS.md)).

## With GitHub Desktop

1. Unzip `lokwalls-0.3.0-wip.zip`.
2. In GitHub Desktop: **File > Add Local Repository** and pick the `lokwalls` folder. If it says it is not a repository, choose *create a repository here*.
3. Commit everything, then **Publish repository** with the name `lokwalls`. Untick *Keep this code private*.
4. On github.com, once:
   - **Settings > Pages**: *Deploy from a branch*, `main`, `/docs`. The page is then at <https://the-dorkknight.github.io/lokwalls/>.
   - **About** (the cog on the repo page): website as above, and these topics: `pinned-infill`, `z-pinning`, `interlocking-walls`, `epoxy-reinforcement`, `layer-adhesion`, `cura-plugin`, `prusaslicer-postprocessing`, `orcaslicer-postprocessing`, `gcode-postprocessor`, `fdm-strength`.
   - **Actions** tab: the workflows have never run. A red run says which test fails on which system.
   - A release: **Releases > Draft a new release**, tag `v0.3.0-wip`, tick *pre-release*. The `release` workflow attaches the Cura plug-in folder as a zip.

## If the older FlatLock + PinLoK repository is already public

LoK Walls replaces it (same engines, plus Cura and EpoxyLoK). Put one line at the top of its README, "Moved: this app is now part of LoK Walls, https://github.com/The-Dorkknight/lokwalls", then **Settings > Archive this repository**. Archiving keeps it readable and its links working; nothing is deleted. The installer leaves profiles made by the older app alone, so remove them with that app's installer first, or keep them.

## Cura Marketplace

`.github/workflows/release.yml` zips `cura_plugin/LoKWalls`. A Marketplace submission also needs a package page (pictures, description); that is not prepared yet.
