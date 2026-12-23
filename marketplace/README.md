# Cura Marketplace package

Everything needed to put LoK Walls on the UltiMaker Cura Marketplace (contributor portal: <https://marketplace.ultimaker.com>).

| | |
|---|---|
| Package file | [`LoKWalls.curapackage`](LoKWalls.curapackage), made by `python3 tools/build_curapackage.py` (run `tools/sync_engine.py` first). Installs through Cura's own package manager: tested in real Cura 5.14.0, where it loaded, was listed as installed and passed the 42 EpoxyLoK panel checks. You can also drag it onto a Cura window (not tried by hand). |
| Package id | `LoKWalls` |
| Display name | LoK Walls |
| Version | 0.3.0 (work in progress) |
| Cura | 5.x (SDK 8.0.0). Tested in 5.13.0 and 5.14.0 on Linux |
| Licence | PolyForm Noncommercial 1.0.0 (source-available, non-commercial) |
| Source | <https://github.com/The-Dorkknight/lokwalls> |
| Icon | [`../icons/lokwalls-512.png`](../icons/lokwalls-512.png) |

## Short description

FlatLock walls, PinLoK pinned infill and EpoxyLoK epoxy tubes: experiments in holding prints together across their layers. Work in progress.

## Description

**WORK IN PROGRESS. Not yet proven on a real printer. Every strength figure is simulated.**

- **FlatLock** (Walls > Interlocking Wall Pattern): neighbouring inner walls alternate fat and thin, swapping every layer. Same layer height, no tool path moved.
- **PinLoK** (Walls > Pinned Infill): every few layers the nozzle pushes plastic down into the open gaps of Grid infill, tying it together across layers. A *potato* mode for stock printers.
- **EpoxyLoK** (its own tool-bar icon, shown once a model is loaded): upright holes left in the part to fill with epoxy or M3 rod after printing, so it can hold together after a layer cracks. A movable control panel: Add tubes, Check slice, Remove tubes. US users: read the patent notes first.

FlatLock and PinLoK change the G-code when Cura saves or sends it, so the Preview does not show them; the free LoK Walls G-code viewer does. Half-layer staggered walls ("brick layers") are not included.

## Pictures

In order, from [`../docs/images`](../docs/images) (one shared copy, not duplicated here):

1. `epoxylok-cura-panel.webp`: the EpoxyLoK control panel in Cura 5.14
2. `epoxylok-cura-check.webp`: Check slice after slicing
3. `epoxylok-orca-layer.webp`: a sliced layer with the tubes, and without
4. `viewer-pinlok-3d.webp`: PinLoK pins in the G-code viewer
5. `flatlock-cross-section.webp`: FlatLock's fat and thin walls

A picture of the settings in Cura's Walls section is still missing (take one by hand: search the settings for `lok`).

## Tags

`interlocking walls`, `pinned infill`, `z-pinning`, `epoxy reinforcement`, `layer adhesion`, `post-processing`

## Not done yet

- A real print, and the picture above.
- Submitting it: the portal asks for an account, the package file, the icon and the pictures.
