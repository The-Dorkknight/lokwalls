# Patents

**Not legal advice. The author is not a lawyer.** This page says what the author found between 6 and 13 October 2026, with links, so you can check it yourself. Whether anything here falls inside anyone's patent claims is a question for a patent attorney.

## The short version

- **The licence gives you no rights under anybody else's patents**, anywhere. It only covers the author's own code ([LICENSE.md](LICENSE.md): PolyForm Noncommercial 1.0.0, non-commercial use only, no warranty, no liability).
- **EpoxyLoK tubes (US users):** check the US patents listed [below](#epoxylok-tubes) before use.
- **Half-layer staggered walls ("brick layers") are not in LoK Walls.** They are covered by ADDMAN's patents ([below](#brick-layers-addman)). Nothing in this app changes the height of a bead.
- Neither FlatLock nor PinLoK changes the height of any bead or moves any tool path sideways. FlatLock changes how much plastic goes into inner walls; PinLoK adds stops that push plastic down into the gaps of sparse infill.
- The author found documents close to each idea (below) and has not searched every country. Check your own.
- **Commercial use** is not allowed by the licence anywhere.

## PinLoK (pinned infill)

PinLoK follows Oak Ridge National Laboratory's published Z-pinning work (Duty et al., Solid Freeform Fabrication Symposium 2018 and 2019; *Additive Manufacturing* vol. 27, 2019). UT-Battelle (which runs Oak Ridge) filed US application [2018/0311891 A1](https://patents.google.com/patent/US20180311891A1/en), "Z-axis improvement in additive manufacturing" (priority 28 April 2017), covering leaving voids and filling them so the fill reaches down into earlier layers. Google Patents lists it as **abandoned** (its own assumption, not a legal finding), and the author found no granted patent in that family. The author has not searched for other patents on pinning infill. See [RESEARCH.md](RESEARCH.md), section 5.

The way PinLoK chooses gaps, sizes pins, alternates them and returns the printer to where the slicer left it is described in detail, on purpose, in this repository and in the paper *A Bonding Experience* (https://github.com/The-Dorkknight/a-bonding-experience), so that it is public prior art.

## Brick layers (ADDMAN)

Printing every other inner wall half a layer higher, like brickwork, is the best-known way to stop walls splitting between layers. Addman Intermediate Holdings, LLC ("ADDMAN") holds patents on it, all tracing back to the inventor Mark Saberton. As the author read them on 6 October 2026:

| Patent or application | Where | Status on 6 October 2026 | What its main claim is about |
|---|---|---|---|
| [US 11,331,848 B2](https://patents.google.com/patent/US11331848B2/en) "3D printing bead configuration" | United States | Granted 17 May 2022, listed as active, expected expiry 24 June 2040 | End beads laid crosswise at half width, alternating between layers. Its single independent claim does not mention bead height at all. |
| [US 11,813,789 B2](https://patents.google.com/patent/US11813789B2/en) (a division of the above) | United States | Granted 14 November 2023, listed as active, expected expiry 24 June 2040 | **Bead height.** Claim 3 covers a bottom and a top layer laid "in alternating bead height layers of a first height and a second height" with uniform layers in between. This is the one that matters for brick layers. |
| [US 12,017,407 B2](https://patents.google.com/patent/US12017407B2/en) "Interlocking infill..." | United States | Granted 25 June 2024, listed as active | Walls of alternating width with infill in the gaps. |
| US applications 17/750,890, 18/504,685, 18/753,273, 18/813,838 | United States | Pending | Further variations, including a claim to "a slicer configured to..." in 18/813,838. Pending claims can change or never be granted. |
| [EP 21175830.5](https://patents.google.com/patent/EP4094924A1/en) (published as EP 4 094 924 A1) | Europe | **Pending, not granted.** Filed 25 May 2021 in Mr Saberton's name with no priority claim. | Very broad as published: beads that "overlap one another" in "a potential shear plane". Google Patents lists six third-party observations filed against it between November 2024 and November 2025. |

The author found no member of this family in any other country. Brick layers were also worked out in public before ADDMAN's first filing (26 November 2019), for example in [PrusaSlicer issue #1823](https://github.com/prusa3d/PrusaSlicer/issues/1823) (February 2019); whether that matters for any claim is a question for a patent attorney. LoK Walls simply leaves the technique out. The author's research and strength-model runs on it, used as the yardstick for the other ideas, are in [RESEARCH.md](RESEARCH.md) and `tools/strength_sim`.

## FlatLock (fat and thin inner walls)

Two documents the author found are about walls of different widths:

- [US 12,017,407 B2](https://patents.google.com/patent/US12017407B2/en) "Interlocking infill..." (ADDMAN, from the family above; granted 25 June 2024, listed as active): walls of alternating width with **infill in the gaps** between them. FlatLock puts no infill between walls; it gives neighbouring inner walls more and less plastic, swapped every layer.
- CN 122442952 A: a published Chinese **application** (not a grant) for alternating line width from layer to layer.

The author takes no position on what either covers. Read the claims yourself.

## EpoxyLoK tubes

Upright holes filled with epoxy, or threaded rod, after printing are reinforcement fixed through the printed layers. The separate EpoxyLoK project's research (December 2026; not re-checked for this release) found:

- [US 10,967,576 B2](https://patents.google.com/patent/US10967576B2/en) and [US 11,623,401 B2](https://patents.google.com/patent/US11623401B2/en) (Local Motors, now RapidFlight): wide claims that rods or cured material fixed through the layers may fall under.
- [US 12,539,664 B2](https://patents.google.com/patent/US12539664B2/en) (Markforged, "patterned surfaces"): recessed channels filled with resin sit closer to it than smooth ones. EpoxyLoK's holes are sealed by their own walls, so no resin reaches the infill.
- [EP4454861A1](https://patents.google.com/patent/EP4454861A1/en) (Markforged): an application, still pending. No granted patent outside the US was found, but no full search was done.

**If you are in the United States, read those claims (or ask a patent attorney) before using the tubes.** The Cura panel and the window both say so.

## Sources

- Google Patents pages linked above (claims, status), read 6 to 13 October 2026. The European status of EP 21175830.5 is from Google Patents' copy of the EPO's events (the live EPO Register could not be read automatically).
- [Fabbaloo, "Patent Confusion Clouds Brick Layers 3D Printing Technique Despite Public Domain Status"](https://www.fabbaloo.com/news/patent-confusion-clouds-brick-layers-3d-printing-technique-despite-public-domain-status); [Hackaday, "Brick Layers: The Promise Of Stronger 3D Prints And Why We Cannot Have Nice Things"](https://hackaday.com/2024/11/09/brick-layers-the-promise-of-stronger-3d-prints-and-why-we-cannot-have-nice-things/).
- ORNL papers: https://utw10945.utweb.utexas.edu/sites/default/files/2018/198%20ZPinningApproachforReducingMechanicalAnisotr.pdf and https://utw10945.utweb.utexas.edu/sites/default/files/2019/147%20Increasing%20the%20Interlayer%20Bond%20of%20Fused%20Filament%20F.pdf and https://ornl.gov/publication/z-pinning-approach-3d-printing-mechanically-isotropic-materials
