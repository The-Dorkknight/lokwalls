# Research notes

Everything found while building LoK Walls, in one place. **Not legal advice; the author is not a lawyer.** Facts are as read on 6 to 8 October 2026. Where something is an inference rather than a source, it says so. Links to the primary sources are in [PATENTS.md](PATENTS.md).

## 1. The two ideas

- **FlatLock** (flat fat/thin walls): alternate inner wall lines get more and less plastic, swapped every layer. No Z change. A strength model shows no gain from it (-8 % across-layer pull, -3 % slide, 0 % sideways), so it is offered as an experiment, not a promise.
- **Shift-LoK** (brick layers): every other inner wall printed half a layer higher. The model shows the wall breaking along a stepped surface instead of a flat one (+1 % across-layer pull, +33 % slide, +38 % sideways, with wide ranges). Others have measured 10 to 14 % more force in a straight pull at 0.25 mm layers and an insignificant change at 0.2 and 0.3 mm (CNC Kitchen). Nobody has measured LoK Walls output.

## 2. Prior art (public before the first ADDMAN filing, 26 November 2019)

- PrusaSlicer issue #1823, February 2019: shifting alternate perimeters by half a layer ("hexagonal walls").
- US 5,653,925 (Stratasys, filed 1995, expired 2015): beads in a hexagonal array offset by half a bead diameter sideways. Not the same thing, and about porosity.
- Free scripts publicly available since: TengerTechnologies/Bricklayers, GeekDetour/BrickLayers, an OrcaSlicer pull request (#8181).
- Press: Fabbaloo and Hackaday articles on the patent confusion around brick layers.
- Whether any of this invalidates a claim is a question for a patent attorney. The author takes no position.

## 3. The patent family (holder: Addman Intermediate Holdings, LLC; inventor Mark Saberton)

See the table in [PATENTS.md](PATENTS.md). In short: US 11,331,848 and US 11,813,789 granted (11,813,789's claim 3 is the one about alternating bead heights); US 12,017,407 granted; four US applications pending; EP 21175830.5 pending (six third-party observations on file). No other country found. The live EPO Register could not be read automatically, so European status comes from Google Patents' copy.

## 4. UK position (the author lives in the UK) - the author's reading, to be checked by a professional

- No UK patent in this family was found, so nothing can currently be infringed in the UK. The pending EP application could later be granted and validated in the UK.
- If it were granted: Patents Act 1977 s.60(5)(a) leaves out acts done privately and for non-commercial purposes, and (b) experimental acts. These protect the person printing; they may not protect whoever supplies the tool.
- s.69 gives limited rights for the period between publication of an application and grant; conditions apply.
- s.64 (prior use) can protect someone who was already doing the act before the priority date; whether it fits here is unknown.
- Realistic outcome if ADDMAN objects: a letter, or a GitHub takedown request under GitHub's policy against content that infringes patents (not a DMCA notice, which is copyright only). Nothing in the research suggests suing a hobbyist is likely. That is a guess about behaviour, not a fact.
- United States: no general private-use exemption for a patented method; the experimental-use defence is very narrow (Madey v. Duke). That is why Shift-LoK is not offered for use in the US without ADDMAN's permission.

## 5. Why the lock and the ADDMAN letter

The cautious route that still lets hobbyists benefit: ship Shift-LoK switched off, ask ADDMAN for permission, and if they agree let them publish a five-digit code (no account, no email) that unlocks it for non-commercial use, with a thank-you screen crediting them. The letter is [ADDMAN_LETTER.md](ADDMAN_LETTER.md). The more detailed text for ADDMAN's lawyers was kept aside on purpose and is not in this repository.

How the lock is built (`lokwalls/lock.py`): a SHA-256 fingerprint of SALT+code; a valid `unlock.json` must carry a proof that is in the accepted list, so a hand-made file fails; it is copied into the Cura plug-in folder because Cura (and Flatpak slicers) may not see `~/.lokwalls`. Public source means it can be bypassed; it is a courtesy, not protection.

## 6. Lessons from the author's earlier Cura projects (Hybrid Supports, SlicerSwap)

Found in past chats and applied to the Cura installer here:

- Cura wants a package layout, `plugins/<ID>/<ID>/`, and a record of the package in `packages.json` (`installed.<ID>.package_info`); that record is what Marketplace > Manage lists. Stale `to_remove` / `to_install` entries for the same ID would undo the install, so they are cleared.
- A plug-in id is the folder that holds `__init__.py`.
- Injecting a setting into Cura's "shell" category works; the drop-down is built at Cura start, so the Shift-LoK option appears only after unlocking and restarting Cura.
- "Loaded plugin X" in Cura's log is not proof it works; the **Check** button also wants "Booting Cura took" after it.
- Show a one-time message in Cura saying where the new setting is.

## 7. How things were tested

See "Tested and not tested" in the README. Real Cura 5.11 (AppImage, driven by `tools/cura_selftest`), PrusaSlicer 2.8.1 on the command line, the installer GUI under a virtual screen, 167 unit tests. Nothing printed.

## 8. Open questions

- Will ADDMAN agree, and with what wording? Nothing is published until they answer.
- Does the real thing work in the OrcaSlicer window, on macOS, on Windows? Unknown.
- Do the parts get stronger? Unknown; needs printed and broken test bars.

## 9. "Variable first layer" idea (13 October 2026): is there a design-around?

The idea as understood: let alternate walls start at a different height, then over-extrude the first bead of the higher wall to fill the gap down to the bed, so no half-layer bead is needed.

What the claims of US 11,813,789 say, from a machine summary of Google Patents (not verbatim and not checked against the PDF; read the real text before relying on any of it):

- Claims 1 and 2: three or more layers; the bottom and top layers have a bead between two neighbours that is lowered, by halving its flow rate (claim 1) or doubling its feed rate (claim 2), relative to its neighbours.
- Claim 3: the bottom and top layers are laid "in alternating bead height layers of a first height and a second height", with uniform-height layers in between. Claim 4: the end beads of the bottom and top layers are the first (lower) height.

Engineering reading:

- A wall that starts half a layer higher leaves a half-layer gap under it. Filling it with one over-extruded bead makes that bead 1.5 layers thick next to normal-height neighbours: alternating bead heights in the bottom layer. This is what Shift-LoK's thick first bead already does, so it is the same geometry reached a different way, not a different design.
- If "alternating by 1 layer" means a whole-layer offset, the layer boundaries of neighbouring walls line up again (they are one layer apart, which is the same grid). There is no stagger and no benefit.
- A global variable first-layer height moves every wall by the same amount, so nothing is staggered either.
- A real half-layer stagger needs some beads to differ in height at the bottom and top. That follows from the geometry, so any way of printing it is likely to land in or near claim 3. Whether the exact wording is avoided is a question for a patent attorney; "equivalents" doctrines in the US and UK can reach near-copies. The author takes no position and does not recommend relying on this as a loophole.
- Ways that avoid height differences altogether move the seam sideways instead (FlatLock, hexagonal packing). The strength model shows no gain for FlatLock.

Status: not built, not tested. Nothing in the app depends on this.

## 10. Is there a way round the patent that still gains at least 7 % strength? (13 Oct 2026)

Not legal advice. Short answer: the model found no design that both avoids bead-height differences and reaches +7 % in the load direction that matters for layer splitting (Z tension).

**Model sweep** (`tools/strength_sim/explore.py`, results in `results/explore.jsonl`; 5 walls, 0.2 mm layers, same lattice model as §4; change against a stock wall; two bead-corner roundings). Columns: Z tension / sideways (x) / slide (shear).

| Pattern | corner 0.22 | corner 0.10 |
|---|---|---|
| half-layer stagger (Shift-LoK) | 0 / +36 / +32 | +9 / +5 / +34 |
| quarter-layer | -1 / -9 / +31 | -5 / +18 / +27 |
| third-layer | 0 / +12 / +40 | +1 / +9 / +36 |
| three-phase (0, 1/3, 2/3) | +1 / +16 / +47 | +4 / +5 / +46 |
| four-phase (0, 1/4, 1/2, 3/4) | +3 / -12 / +50 | +1 / +2 / +51 |
| inner walls 0.3 mm vs 0.2 | -6 / +9 / -6 | -1 / +11 / -2 |
| alternate walls 0.3 mm | -10 / +3 / -10 | -1 / -8 / -2 |
| alternate walls 0.4 mm | -11 / -50 / -11 | -2 / -51 / -2 |

What it says:
- Z tension: the only result at or above +7 % is the half-layer stagger with sharp bead corners (+9 %), and the same pattern gives 0 % with rounder corners. That is within the model's noise, so +7 % in Z is not shown for any pattern. Mixed layer heights per wall lose strength in the model.
- Slide (shear) gains are large (+27 to +51 %) for every staggered pattern, including quarter, third and multi-phase ones. Multi-phase patterns give the most shear gain without using one half-layer step. But any stagger needs the wall start and end heights to differ, so the bottom/top bead-height point in §9 still applies; smaller steps do not remove it.
- The model is more pessimistic than CNC Kitchen's measurements (+10 to +14 % at 0.25 mm layers) and has not been checked against a physical test. Only a printed and pulled test bar can settle a +7 % claim.

**Non-planar / variable layer height prior art (found by search, not a full freedom-to-operate search):**
- Variable layer height is old: Stratasys US 5,653,925 (1995, expired 2015) and adaptive slicing in the research literature; slicers ship it today.
- Non-planar sine-wave printing: TenTech's open-source script (2025, no strength data published).
- Not all of it has expired. US 11,865,787 B2 (variable thickness / non-parallel layers, robotic deposition, 2018 priority) and Autodesk US 10,005,126 B2 were listed as active; their expiry and claim scope were not verified here. CN 122442952 A (alternating line width per layer; one applicant example +6.25 % Z tension) is a Chinese application and resembles FlatLock.
- So the assumption that all variable-layer-height patents have expired is not safe. An expired general patent also does not free a specific later one (the ADDMAN claims are about the bead heights themselves).

**Untested ideas not run:** a genuinely wavy (non-planar) wall where layers cross each other; modelling it needs a 3-D model, which this 2-D section tool cannot do.

## 11. Squish-LoK and wide flat inner beads (13 Oct 2026)

Two ideas from Matthew, run through the same 2-D model (`tools/strength_sim/squish.py`, `wide.py`; results in `results/squish.jsonl`, `results/wide.jsonl`). Change against a stock wall: Z tension / sideways / slide, for rounder (0.22, corners less filled) and sharper (0.10, corners better filled) bead corners. A model, not a print test.

**Squish-LoK** (as understood: normal beads laid first, then a "squish" bead laid last in the layer with extra flow at the same 0.2 mm height, so it pushes into the notches beside the round beads).

| Pattern | corner 0.22 | corner 0.10 |
|---|---|---|
| middle wall +15 % / +30 % flow | -1 / 0 / -1 | 0 / 0 / 0 |
| walls 2 and 4 +30 % flow | 0 / 0 / -1 | -1 / 0 / -1 |
| every 2nd layer +30 % | -6 / +14 / +1 | -2 / -28 / -2 |
| every 3rd layer +30 % | -6 / +4 / +1 | -4 / -19 / -3 |
| every 3rd layer, staggered per wall | -5 / +2 / -3 | +1 / +2 / +4 |
| outer walls, every 2nd layer | -8 / +10 / -6 | -4 / +5 / -3 |

No gain in Z. Why: in a normal wall the gaps between round beads are only about 1 to 3 % of the cross-section, so there is little to fill. Most of the extra plastic has nowhere to go (5 to 13 % of it could not be placed in the model); on a real printer it would bulge the outer surface or build nozzle pressure. Plastic also cannot be forced into corners sharper than surface tension allows, whatever the flow. Squish-LoK as modelled is not worth building.

**Wide flat inner beads** (Matthew: outer beads stay about nozzle width, inner beads much wider, all 0.2 mm high, so there are fewer vertical seams). Widths in units of one normal bead (0.45 mm); same total wall thickness as six normal walls.

| Layout | corner 0.22 | corner 0.10 |
|---|---|---|
| 1-2-2-1 (inner beads 2x wide) | +9 / 0 / +9 | +4 / +6 / +4 |
| 1-4-1 (one 4x core bead) | +13 / 0 / +13 | +5 / +6 / +5 |
| sideways brick bond 1-2-2-1 / 1-1-2-1-1 | +3 / 0 / +4 | +3 / +4 / +3 |
| sideways brick bond 1-3-1-1 / 1-1-3-1 | +6 / 0 / +6 | +3 / +5 / +4 |

Wide inner beads were the best Z result in all the model runs so far (+4 to +13 %), with fewer voids. Moving the seams sideways on alternate layers did worse than plain wide beads, because it adds seams. The model does not know how a 0.4 mm nozzle flattens a bead much wider than itself (the outer part of the bead is not pressed by the nozzle tip), so the 2x and 4x results are optimistic.

Real test data agrees on the direction: CNC Kitchen (0.4 mm nozzle, PLA, 0.16 mm layers) found layer adhesion rose with extrusion width up to about 150 % (0.6 mm) and then fell, and 2 perimeters at 200 % were the strongest hooks; surface defects appeared from about 160 %. Source: https://www.cnckitchen.com/blog/the-effect-of-extrusion-width-on-strength-and-quality-of-3d-prints

Practical point: this needs no plug-in. Cura, PrusaSlicer and OrcaSlicer already set outer and inner wall line widths separately. Suggested starting point to print-test: outer wall 0.42, inner walls 0.6 (150 %), compared with all walls 0.42 at the same total wall thickness.

Patents (not legal advice): plain wider inner walls use no height differences, so the bead-height claims of US 11,813,789 do not obviously apply. The sideways brick bond is closer to US 11,331,848: its claim 1 needs crosswise end beads of half width alternating between layers, and claim 2 adds medial beads offset sideways between layers. A layout without those half-width crosswise end beads does not match claim 1 word for word, but ask a patent attorney before relying on that. CN 122442952 A (alternating line widths per layer) is also close to the brick-bond version.

## 12. Squish-KeyLoK: deliberate sideways gaps filled from above (13 Oct 2026)

Idea (Matthew): mixed-width beads with the seams moved sideways on alternate layers (1-2-2-1 / 1-1-2-1-1, so every inner seam sits under the middle of a bead in the next layer), leave a deliberate 0.05 to 0.10 mm gap at each inner seam, and over-extrude the bead above by the gap's volume so it pushes a key down into the slot. All layers stay 0.2 mm; the outer shell seams stay closed. Script: `tools/strength_sim/keylok.py` and `brittle.py`; results `results/keylok.jsonl`, `results/brittle.jsonl`.

![Model cross-sections: no gap, and 0.10 / 0.05 mm gaps with keys](docs/images/model-keylok-sections.webp)

The keys do form in the model with 0.10 mm gaps (T-shaped beads, top right). With 0.05 mm gaps, or with stiffer plastic (sharper corner limit 0.22), the slots partly stay empty.

**Tough limit** (every weld holds until all give together), change against six normal walls, Z / sideways / slide:

| Case | corner 0.22 | corner 0.10 |
|---|---|---|
| seams moved sideways, no gap | +3 / 0 / +4 | +3 / +4 / +3 |
| 0.05 mm gap + key | +3 / 0 / +7 | 0 / +6 / +2 |
| 0.10 mm gap + key | 0 / 0 / +5 | +1 / +6 / +2 |
| 0.10 mm gap + key, 1.5x fill | +3 / 0 / +8 | 0 / +6 / +1 |
| 0.10 mm gap left empty | +3 / -35 / +8 | -3 / -77 / +13 |

**Brittle pull** (welds snap one by one, so a crack can run along a layer line; average of three random weld-strength seeds; Z only):

| Case | corner 0.22 | corner 0.10 |
|---|---|---|
| wide inner beads 1-2-2-1 (section 11) | +5 % | 0 % |
| seams moved sideways, no gap | -2 % | -3 % |
| 0.05 mm gap + key | -3 % | -11 % |
| 0.10 mm gap + key | -11 % | -19 % |
| 0.10 mm gap + key, 1.5x fill | -2 % | -6 % |
| 0.10 mm gap left empty | -14 % | -22 % |

![Where the welds broke in the brittle pull: stock wall and 0.10 mm keys](docs/images/model-keylok-crack.webp)

Why the keys did not stop the crack: the crack still ran straight along one layer line and simply cut across the top of each key. A 0.1 mm key is a thin neck with sharp corners at its root, so it concentrates stress rather than spreading it, and the slot takes away weld contact from the beads beside it. The idea that "the whole layer won't delaminate" would need keys much wider and deeper than 0.1 mm, which is in effect a half-layer stagger (section 9 and the patent question again).

Printing doubt: 0.05 to 0.1 mm is about the size of normal bead-width variation, so on a real printer the gaps would partly close by themselves, and the over-extrusion meant for them would end up elsewhere.

Verdict: not worth building as modelled. The plain wide inner beads in section 11 remain the best idea found, and need no plug-in.

## 13. How wide, and would thin 0.1 mm layers help? (13 Oct 2026)

**Model, inner bead width sweep** (0.2 mm layers, outer beads 0.45 mm, across-layer Z, rounder / sharper corners): 0.6 mm (1.33x) +4 / +2 %; 0.68 mm (1.5x) +4 / +1 %; 0.9 mm (2x) +9 / +4 %; 1.8 mm (4x) +13 / +5 %. The model keeps improving with width because it only sees fewer seams and voids. It has no limit from the nozzle, so it cannot show where returns fall off.

**Where the real limit is** (sources below; none measured by the author):
- CNC Kitchen (0.4 mm nozzle, PLA): layer adhesion peaked at about 150 % width (0.6 mm) and fell beyond; 200 % gave the strongest hooks; surface defects from about 160 %.
- Bambu Studio's wiki recommends line widths of 0.75x to 1.5x the nozzle (0.3 to 0.6 mm for a 0.4 nozzle).
- On the Bambu forum, one user estimates the flat tip of a Bambu 0.4 nozzle at about 0.8 mm (not measured) and says lines up to roughly flat size plus layer height (about 1.0 mm at 0.2 mm layers) print well. A bead wider than the flat is not pressed down at its edges. Clone nozzles vary: measure the tip flat yourself.
- Flow: volume per second = width x layer height x speed. A 0.8 mm line at 0.2 mm and 200 mm/s needs 32 mm3/s, which is likely above what the hotend and filament profile allow, so the printer slows down. Check the filament profile's max volumetric speed.
- Suggested print test: inner walls 0.6, 0.7 and 0.8 mm against 0.42 mm, outer wall 0.42 mm, same total wall thickness.

**Thin 0.1 mm layers to make beads less round:** in the model's geometry the rounded corners scale with layer height, so a 0.45 x 0.1 mm bead has the same shape as a 0.9 x 0.2 mm bead, with half the notch size. But there are twice as many layer lines, and the wall breaks at the weakest one. CNC Kitchen's layer-height test (0.4 mm nozzle, PLA) found 0.15 mm strongest across layers, with 0.05 to 0.2 mm all similar: "going below 0.15 mm buys you nothing but print time". Above 0.2 mm (half the nozzle) strength dropped sharply. Source: https://www.cnckitchen.com/blog/the-influence-of-layer-height-on-the-strength-of-fdm-3d-prints
Staggering 0.1 mm layers by half a layer is still a height stagger, so the bead-height point from section 9 applies to it too.

## 14. Other ways to raise Z strength / stop delamination (13 Oct 2026)

Found by web search; the author has tested none of them. Ordered roughly from "settings you can change today" to "lab methods".

| Method | What it does | Evidence found | Notes |
|---|---|---|---|
| Print temperature | Hotter melt fuses layers better, up to a point | CNC Kitchen: PLA layer strength 37 MPa at 200 °C, peak 40 MPa at 230 °C, 32 MPa at 270 °C; PETG 18 MPa at 200 °C, peak 32 MPa at 245 °C (about +78 %) | Biggest cheap lever for PETG. https://www.cnckitchen.com/blog/the-influence-of-extrusion-temperature-on-layer-adhesion |
| Layer height at or below half the nozzle | Thick layers bond badly | CNC Kitchen: 0.3 mm on a 0.4 nozzle held about half the load; 0.15 mm strongest | Section 13 |
| Wider inner lines | Fewer seams, more pressure | CNC Kitchen: adhesion peaks about 150 % width | Section 11 and 13 |
| Less part cooling, slower, enclosure | Warmer layer below when the next arrives | Widely advised; no measured source found in this search | Unverified here |
| Dry filament | Moisture makes bubbles at layer lines | CNC Kitchen suspected moisture in its temperature test | Unverified as a number |
| Salt (powder) remelting | Part buried in fine salt and re-melted in an oven | CNC Kitchen: ABS layer strength +150 % (14 MPa to about 90 % of dogbone strength); PLA and PETG "close to ideal part strength" | Post-process; pores, tight threads; under 1 % size change. https://cnckitchen.com/blog/testing-the-strength-of-3d-prints-re-melted-in-salt |
| Annealing (oven, no support) | Crystallises PLA | CNC Kitchen: no change in layer adhesion; up to 10 % warping | Does not fuse layers. https://cnckitchen.com/blog/better-performing-3d-prints-with-annealing-but-part-1-pla |
| Z-pinning | Vertical holes left in the part are later filled with continuous strands that cross many layers | Duty et al., ORNL, Additive Manufacturing vol. 27 (2019): Z strength and toughness up by more than 3.5x in PLA and CF-PLA; largest pin volume about isotropic | Closest to "the layers can't delaminate". Could be done in G-code (hollow vertical channels, then fill). Patent status not checked. https://ornl.gov/publication/z-pinning-approach-3d-printing-mechanically-isotropic-materials |
| Laser pre-heating | Laser heats the layer just ahead of the nozzle | Ravi, Deshpande, Hsu, J. Manufacturing Processes 24 (2016): about +50 % bond strength | Hardware. ASU patent US 10,710,353 (priority 2015), status not checked |
| Infrared pre-heating | IR lamp heats the top layer | Kishore et al., ORNL, Additive Manufacturing 14 (2017): "significant improvements" (no number in the abstract) | Large-format printers |
| Microwave welding of CNT-coated filament | Nanotube coating heats at layer joins | Sweeney, Green et al., Texas A&M, Science Advances (2017): reported 275 % stronger | Special filament; licensed to Essentium, patent-pending in 2017 |

Z-pinning looked the most promising here because it is pure toolpath, but see section 15: the big published gain was in sparse infill, and in solid walls it came out weaker than normal printing.

### The "stepped walls for domes" feature

This is most likely Cura's experimental **Use Adaptive Layers** (in Cura since about 2017 per All3DP) or PrusaSlicer's **Variable layer height**: thinner layers where the surface is shallow, like the top of a dome, to reduce the staircase effect. Settings in Cura: Maximum Variation, Variation Step Size, Topography Size. https://all3dp.com/2/cura-adaptive-layers-simply-explained/

Prior art: adaptive slicing is academic work from the 1990s, e.g. Dolenc and Mäkelä, "Slicing procedures for layered manufacturing techniques", Computer-Aided Design (1994), and Sabourin, Houser and Bøhn, "Adaptive slicing using stepwise uniform refinement", Rapid Prototyping Journal (1996), https://www.emeraldinsight.com/insight/content/doi/10.1108/13552549610153370/full/html. A review: https://emerald.com/insight/content/doi/10.1108/13552540310502185/full/html.

Relevance to LoK Walls: adaptive layers change the height of the whole layer, so every wall moves together. Nothing is staggered and it gives no interlock. It is prior art for varying layer height, not for brick layers. The bead-height wording in US 11,813,789 claim 3 is about neighbouring beads of different heights in the same bottom or top layer, which adaptive layers do not do.

## 15. Z-pinning in walls: does it work? (13 Oct 2026)

Matthew's version: over-extruded filament "rebar" in a 0.5 x 0.5 mm channel, 4 mm deep, staggered, gripping the channel walls.

What ORNL actually did (papers read 13 Oct 2026):
- Duty et al., Solid Freeform Fabrication 2018 (https://utw10945.utweb.utexas.edu/sites/default/files/2018/198%20ZPinningApproachforReducingMechanicalAnisotr.pdf): pins in the voids of a 35 % rectilinear infill, 8 layers deep, a new set every 4 layers (A-B staggered), nozzle held still over the void, 240 C. Z strength 2.8 MPa without pins, 7.2 MPa with 80 % pin volume (vs 5.1 MPa for 55 % infill of similar weight). Pin volume above 100 % spilled between layers and caused print problems; 80 % was called the practical maximum. The big ">3.5x" figure is relative to weak sparse infill.
- ORNL, Solid Freeform Fabrication 2019 (https://utw10945.utweb.utexas.edu/sites/default/files/2019/147%20Increasing%20the%20Interlayer%20Bond%20of%20Fused%20Filament%20F.pdf): pins in a SOLID printed wall (CF-PLA, 245 C). Solid wall, no pauses: 33 MPa. Same with a 55 s pause every 4th layer: 12 MPa. Pinned: 16 to 17 MPa. So the pins beat the paused wall by about 40 % but the pinned wall was about half as strong as a normal wall, because the pauses let layers cool. Cracks followed seams between under-filled pins; over-fill was dragged to the next pin as strings; fill near 100 % was hard to reach in solid parts.

Rough numbers for the 0.5 x 0.5 x 4 mm pin (the author's arithmetic, not tested):
- Volume 1 mm3, about 0.42 mm of 1.75 mm filament.
- A pin can add at most its own cross-section of solid plastic across a layer line. With solid PLA about 60 MPa and layer bond about 40 MPa (CNC Kitchen), the gain is about half the share of the cross-section taken by pins. +7 % needs pins over about 14 % of the wall cross-section: in a 2 mm thick wall, one 0.5 x 0.5 pin about every 0.9 mm along the wall. Every pin also breaks the wall beads around it and needs a stop.
- Pull-out is not the limit: the pin's side bond (about 2 mm perimeter x 2 mm depth) is stronger than the pin itself, so a thin pin snaps rather than pulls out.
- Filling: a 0.4 nozzle's tip is wider than 0.5 mm, so it cannot enter; it can only sit on the mouth and push. Whether PLA reaches the bottom of a 4 mm x 0.5 mm hole before freezing is unknown; ORNL used about 8 layers.

Verdict: in walls, pins are unlikely to reach +7 % without the pauses and broken beads costing more than they give; ORNL's own solid-wall test came out weaker. In sparse infill, pins are well supported by the papers (they tie top and bottom skins through the infill). A "pinned infill" option could be worth a print test later.

Patent: UT-Battelle's application US 2018/0311891 A1 "Z-axis improvement in additive manufacturing" (priority 28 April 2017) covers leaving voids and filling them so the fill reaches down into earlier layers. Google Patents lists it as abandoned (its assumption, not a legal finding) with no granted family member found. A published abandoned application is prior art and not an enforceable patent, but other patents may exist; not legal advice. https://patents.google.com/patent/US20180311891A1/en

## 16. Sparse squish: pinned infill, modelled and built as PinLoK (13 Oct 2026)

Matthew's reading of the ORNL results: sparse infill gives the pin room to go (less volume to fill, less back pressure) and a scaffold to grip. Modelled with `tools/strength_sim/sparse.py`: a 2-D section through the middle of a row of Grid cells (the lines across the section show as one bead per cell pitch; the channels are the gaps), 16 layers, pins pushed every N layers into alternate channels (A/B), each pin filling a share of the open channel under the nozzle from the bottom up. Infill core only, no walls or skins.

Change in Z strength against plain flat solid infill (lines touching, 96 % dense here; pinned versions end up at 99 %). **Theoretical simulation results, not tests.** All rows come from one run with one baseline: `results/pinlok_modes.jsonl` (an earlier draft of this section divided some values by the solid case of a different run; corrected here).

| Case (Grid 35 % unless stated) | Tough limit (all welds hold until all go) | Brittle pull (welds snap one by one, 3 seeds) |
|---|---|---|
| No pins | -75 % | -76 % |
| Grid 40 %, no pins | -71 % | -73 % |
| ORNL-style: each pin fills 80 % of its open gap, every 4 layers | +24 % | +14 % |
| Potato mode (every 2 layers, tops 1.5 layers down, 3 mm3 cap) | **+21 %** | **+16 %** |
| Balanced mode (every 4, tops 2.5 layers down, 8 mm3 cap) | **+26 %** | **+18 %** |
| Performance mode (every 4, tops 1.5 layers down, 12 mm3 cap) | **+27 %** | **+18 %** |
| The same three modes with tops a whole 1 or 2 layers down | +19 to +27 % | +3 to +5 % |
| The same, Grid 40 % | +20 to +27 % | 0 to +3 % |

**Late discovery: pin tops must not sit on a layer line.** With tops a whole number of layers below the nozzle, every pin's top joint lies in the same plane as an infill layer line, and the crack-running pull gained only +3 to +5 %. Topping up to 1.5 or 2.5 layers below the nozzle puts the joint half-way through an infill layer, and the gain went to +16 to +18 %. The engine's modes were changed to this (it also tracks each channel's exact pin top, so the fractional depth doesn't drift). In a real print the top of a pin won't be perfectly flat, so how much of this survives is unknown.

![Model: Grid 35 % without and with pins](docs/images/model-pinlok-section.webp)

Reading: pins turn sparse infill into nearly solid infill, but solid infill whose material runs up through several layers in staggered columns, so a crack along one layer line has to break pins. Compared with ordinary solid infill of the same weight the shipped modes give +21 to +27 % (tough) and +16 to +18 % (brittle) in the simulation. This is the best Z result from any idea modelled in this project. Assumptions that flatter it: each pin fills its channel from the bottom and bonds to the channel sides as well as a normal weld; no cooling penalty for the stops (ORNL's solid-wall test, section 15, lost strength because of them). Not modelled: walls and skins, 3-D shape of the pins, ooze and strings.

**Built as PinLoK** (`pinlok/engine.py`, [HOW_PINLOK_WORKS.md](HOW_PINLOK_WORKS.md)). Design points from this work:
- Pins are only placed in gaps that have been open for at least the pin spacing, are 0.8 to 2.6 mm across, are mostly surrounded by infill (never a hole through the part), and let the nozzle stand 0.4 mm clear of every line of the layer.
- Each pin tops its gap up to a fixed depth below the nozzle (1.5 or 2.5 layers). A first version filled a fixed share of a capped depth; on a tall part that leaves pins further and further behind the nozzle (a 0.8 share of 8 layers every 8 layers loses 1.6 layers per cycle). The fixed-depth rule settles to the same pin size every cycle (tested).
- Modes, after Matthew asked for a "potato" printer setting where slow pushing risks plastic hardening in the gap: **potato** = pins every 2 layers, tops 1.5 layers down, at most 3 mm3 each, 3 mm3/s (each push about a second); **balanced** = every 4 layers, tops 2.5 layers down, up to 8 mm3, 3 mm3/s; **performance** = every 4 layers, tops 1.5 layers down, up to 12 mm3, 8 mm3/s.
- Retracts only for the first and last hop and hops over 5 mm, because a Bowden extruder would otherwise make thousands of retractions on one part.
- An independent review (a separate agent reading the code cold, 13 Oct 2026) found no nozzle-crash risk in ordinary files but six real defects, all fixed: pins were inserted inside one object's cancel-object label (now each object's pins get their own label, and the block goes at the end of the layer, outside every label); multi-extruder files (now refused); G91 at the end of a layer (now skipped); retraction length under-measured when the slicer retracts partly during a wipe (now measured as the whole pull-back); firmware retraction (now G10/G11); travel with G0 could change the G0 feed rate on some Marlin builds (now G1 only, feed rate restored).
- Infill that works: Grid at about 35 %, or Rectilinear at about 15 to 20 % (alternate layers cross, which also leaves square gaps). Gyroid and similar have no straight gaps.

Costs measured on G-code (30 x 30 x 15 mm block, 2 walls, Grid 35 %, PrusaSlicer 2.8.1 estimate 32 min): potato 2379 pins, 4.3 cm3, about 46 min extra; balanced 1152 pins, 4.0 cm3, about 35 min; performance 1152 pins, 4.1 cm3, about 19 min (PinLoK's own time estimate).

Checked: own tests; real PrusaSlicer 2.8.1 files (Grid 25/35/50 %, Rectilinear 15 to 35 %, Gyroid); real Cura 5.11 driven by `tools/cura_selftest` with Grid 35 % and potato mode (rewritten on save, second save unchanged, viewer checks: every original move identical, every pin over a gap). Not checked: any real print.

## 17. Thermal mass, other infills, rim and corner pins, chamber shapes (24 Oct 2026)

Matthew's ideas, in his words: sparse infill may pin better than walls because a few thin strands have little thermal mass (and the gap is an insulating air pocket); open-cell Cubic might work because its layers lean; Gyroid would be best but filling it is harder; delamination starts at the outer walls, so pinning only the 4 corners might give "60 % of PinLoK" without the wasted plastic and time; and chambers made for pins could have better shapes: a "nail" with a head at each end (the bottom head with a conical roof so it prints, the top one flat, later: with a downward funnel so the plastic is led into the shaft instead of jamming), or easy-to-print profiles such as a star with filleted tips or an L. **Everything below is a model or a G-code count, not a test. Nothing was printed.**

### 17.1 Thermal mass

Not testable with this project's model, which knows nothing about heat. What the sources say:
- ORNL's pinned solid wall (section 15) lost most of its strength to the pauses, not to the pins: the same wall with 55 s pauses and no pins dropped from 33 to 12 MPa; pinned, it was 16 to 17 MPa.
- A new finding from the chamber model (17.4): a pin made in several pours is itself layered, with a weld between each pour. In solid plastic that leaves it no stronger than the plastic around it. In sparse infill the pin's gain comes mostly from filling empty space with plastic that runs across layer lines.
- The thin-strand idea is plausible (less cold plastic to heat at the joint, air around it) but unproven here. Edwards (2022, *IMA Journal of Applied Mathematics* 87(2), 291-313, https://doi.org/10.1093/imamat/hxac006) models weld temperature against the substrate's temperature history; the abstract does not quantify strand size, so this stays an open question for a real test.

### 17.2 Which infill types leave room for pins

PrusaSlicer 2.8.1 command line, the 30 x 30 x 15 mm cube, 2 perimeters, 0.2 mm layers, each infill at 20 % and 35 %, then PinLoK potato mode. "Extra plastic" is the pins' plastic against the whole print. "Depth" is how many layers an average pin reaches from its bottom to its top. The viewer's checks passed on every file (every original move unchanged, every pin over a gap).

| Infill | 20 %: pins / extra plastic | 35 %: pins / extra plastic | Depth at 35 % (layers) |
|---|---|---|---|
| Grid | 340 / +19 % | 2448 / +66 % | 3.9 |
| Rectilinear | 3060 / +74 % | 0 (gaps too narrow) | - |
| Line | 2428 / +74 % | 0 (gaps too narrow) | - |
| Triangles | 168 / +7 % | 1900 / +69 % | 3.9 |
| Stars | 678 / +24 % | 1001 / +44 % | 2.5 |
| Cubic | 305 / +13 % | 1414 / +43 % | 4.3 |
| Adaptive Cubic | 183 / +10 % | 577 / +23 % | 5.1 |
| Support Cubic | 145 / +8 % | 350 / +16 % | 5.7 |
| Honeycomb | 262 / +11 % | 2677 / +34 % | 4.0 |
| 3D Honeycomb | 2306 / +68 % | 318 / +1 % | 7.3 |
| Gyroid | 165 / +8 % | 1680 / +14 % | 4.2 |
| Aligned Rectilinear | 33 / +2 % | 68 / +3 % | 3.6 |
| Lightning | 5 / 0 % | 6 / 0 % | - |

Reading:
- Matthew was right that Cubic and Gyroid leave room: their gaps lean or wander, but straight down from any gap there is open space for a few layers, and PinLoK finds it. They take far less plastic than Grid (Gyroid 35 %: +14 % against +66 %), because each pin is small.
- **Whether those small pins do anything is unknown.** The 2-D model can only draw straight Grid gaps. A Gyroid pin that reaches 4 layers down still crosses 4 layer lines; how much that adds across a whole part needs a 3-D model or, better, a print.
- **Safety fix found doing this.** The engine used to size a pin by the deepest point under the opening. In leaning gaps that is deeper than the space under the rest of the opening, so the pin could have been too big (Cubic 35 %: 3527 mm³ before, 2827 mm³ now). Now each pixel of the opening has its own floor and the pin is sized like water poured into it, never more than the room really there; the floor is never below the bed. Grid results are unchanged.

### 17.3 Pins only near the walls ("rim") or only at the corners

Built into the engine as an experimental setting (`zone = rim` or `corners`, `zone_width` in mm; see HOW_PINLOK_WORKS.md). On the Grid 35 % cube: all gaps 2448 pins; rim 5 mm 1428; rim 3 mm 1020; corners 5 mm 272 (about a ninth of the plastic); corners 3 mm 36.

Modelled with `tools/strength_sim/pinzone.py`: a 2-D vertical section right across a part, 2 walls each side and 6 Grid 35 % gaps between them, PinLoK potato pins in all 6 gaps, the outer 1 or 2 gaps at each side, or none. Pulled straight across the layers, and also **bent** across them (one side stretched, the other squeezed; new "bend" load in `model.py`). Share of the full PinLoK gain against share of the extra plastic:

| Pins in | Share of the extra plastic | Straight pull, tough | Straight pull, brittle | Bending, tough | Bending, brittle |
|---|---|---|---|---|---|
| all gaps | 100 % | 100 % | 100 % | 100 % | 100 % |
| 2 gaps next to each wall | 67 % | 66 % | 63 % | 66 % | 36 % |
| 1 gap next to each wall | 33 % | 32 % | 33 % | 32 % | 21 % |

(Absolute numbers, against the same section with no pins, which is mostly air: all gaps +255 % plastic, +329 % / +272 % pull, +314 % / +346 % bending. The meaningful comparison for the full version stays section 16: against solid infill of the same weight, +21 to +27 %.)

Reading: in this model there is **no free lunch**. Strength comes back in proportion to the plastic put in, and in brittle bending a rim of pins does worse per gram than pinning everywhere. Why, in the model: layer joints only break by being pulled apart, never by being squeezed, so in bending the squeezed side needs very little room and most of the section ends up in tension, much like a straight pull. A crack that starts at the unpinned walls simply runs on through the unpinned middle.

Corners could not be modelled (they need 3-D). Simple beam arithmetic for a 30 x 30 mm square section with 5 x 5 mm corner zones: the corners are 11 % of the area and about 23 % of the bending stiffness about one axis. In torsion a rectangular bar has no shear stress at its corners at all (plain elastic theory), so corner pins would do nothing there. So "4 corners for 60 %" does not hold up in this model; a guess from the same reasoning would be nearer 10 to 20 %. Corners may still matter for cracks that start at corners for other reasons (warping, thermal shrinkage), which the model does not include. The setting stays in for anyone who wants to test that.

Also tried: leaving out every other pin to save plastic. It saves nothing: a gap open from the top always fills from the bottom, so the next pin just fills what the missing one would have (the same plastic as pinning every time, and the same strength to within about 5 % in the model).

### 17.4 Pin chamber shapes

If pins go into chambers made for them (holes in the model, so the slicer prints a wall around each), the chamber can have any shape. Modelled with `tools/strength_sim/chambers.py`: an idealised 2-D section through solid plastic (rectangular beads, every weld half as strong as solid plastic), chambers 10 layers tall in 4 staggered columns 2.4 mm apart, 2 layers of plain plastic between one chamber and the next. The plastic is the same in every case (a filled chamber replaces plastic that would have been there). Pulled straight across the layers, tough limit:

| Chamber (vertical profile) | Filled like PinLoK (a pour every 2 layers) | Filled in one pour when complete |
|---|---|---|
| none (plain solid) | 0 % | 0 % |
| straight, 0.8 mm | +1 % | +5 % |
| straight, 1.6 mm | +1 % | - |
| nail: 0.8 mm shaft, 1.6 mm heads, bottom head with 45-degree roof, top head flat | +1 % | +7 % |
| nail with a 45-degree funnel into the shaft under the top head | +1 % | +8 % |

(The brittle version of this model gave the same number for every case: with rectangular beads the stress is even everywhere, so the first weld to break decides it and the chambers never come into play. Only the tough numbers are reported.)

Reading:
- **Filled the PinLoK way, a pin in solid plastic does nothing**: each pour is a layer of its own, and a crack steps through the pour joints. This is a second reason, besides ORNL's pauses, why pinning solid walls is hard.
- **A pin poured in one piece helps a little, and heads help it more**: +5 % straight, +7 % with nail heads, +8 % with the funnel. The heads anchor the pin mechanically, so a crack near one end cannot simply pull it out.
- Matthew's funnel point also matters for filling: pushed in from the top, plastic stalls where a narrow shaft meets a wide step. TU Delft (below) found that top-down filling "struggles to produce consistent pins", and its review of earlier work describes "material accumulates prematurely, creating voids at the base of the pin". A one-piece fill of a 10-layer chamber from the top is exactly that case. Their answer was a slender 0.2 mm nozzle that goes down into the chamber and extrudes while rising ("bottom-up"), which a normal printer cannot do.
- **Star, L and other cross-sections** cannot be drawn in a vertical slice. Arithmetic: a pin is used fully when its anchorage along the sides is at least its own strength, which needs an embedded length of about (strength x area) / (weld strength x perimeter). A star or L has more perimeter per area than a circle, so it anchors in a shorter length; that is its advantage. Its disadvantage: a 0.4 mm nozzle pushing from above has to fill thin arms and inside corners that molten plastic does not fill well (the main model assumes corners sharper than about a fifth of a layer stay empty), and poorly filled pins act as cracks (TU Delft). TU Delft chose a round section for exactly this reason ("it better accommodates the radial flow from a nozzle") and a cylinder with two truncated cones at its ends, close to Matthew's nail with funnels.

**Verdict:** chamber shapes are not worth building yet. Through the top, the way a normal printer fills them, the model shows almost nothing in solid plastic, and a one-piece pour is where filling goes wrong. Nail heads with funnels are the best of the shapes tried and would be the shape to print if anyone tests one-piece pours.

### 17.5 Prior art found today

- L. Onorato, *Z-Pinning to Improve Strength of 3D Printed Liquid Crystal Polymer Parts*, MSc thesis, TU Delft, June 2025 (https://repository.tudelft.nl/file/File_8b536e90-6cb7-4a0d-a838-b3e472eabec7): chambers designed into the part (the slicer prints a wall round each), a Python script post-processing the G-code to insert pinning, pins a cylinder with truncated-cone ends in staggered columns, filled bottom-up with a 0.2 mm nozzle. Best result +40 % peak load and about ten times the energy absorbed before peak. Notes that "samples with wider holes do not exhibit greater strength or toughness", that slender pins are preferable, and that some earlier pinning was not stronger once normalised by weight. (Thesis marked confidential until June 2026; read on the TU Delft repository on 24 Oct 2026.)
- Nasirov, Pokkalla, Bales, Smith, Duty, Kunc, Kim, "Modeling the interfacial failure and resulting mechanical properties of z-pinned additively manufactured composites", *Materials Today Communications* 35 (2023) 105735 (https://impact.ornl.gov/en/publications/modeling-the-interfacial-failure-and-resulting-mechanical-propert/): pin volume was the geometric parameter with the most influence; the largest pin volume raised build-direction stiffness and strength by 40 % (CF-PLA).
- Bales, Walker, Pokkalla, Kim, Kunc, Duty, "Design and use of a penetrating deposition nozzle for Z-pinning additive manufacturing", SFF Symposium 2022 (https://www.ornl.gov/publication/design-and-use-penetrating-deposition-nozzle-z-pinning-additive-manufacturing): a fine nozzle that reaches into the pin cavity, to cut the flaws that grow with longer and wider pins.

### 17.6 What was built

- PinLoK sizes each pin by the real room under its opening (safety fix for Cubic, Gyroid, Honeycomb and other leaning gaps), never below the bed.
- `zone = all | rim | corners` and `zone_width` (pinlok.ini, or `--zone` / `--zone-width` by hand). Default stays `all`.
- The strength model gained a bending load; `pinzone.py` and `chambers.py` and their results are in `tools/strength_sim`.

### 17.7 Slanted round chambers (24 Oct 2026)

Matthew's question: a round chamber leaning a little from vertical, so that the pin does not meet every layer at the same place ("multiple Z not aligned"); the lean has to stay small so it can still be filled. Added to `chambers.py`: a round 0.8 mm bore leaning 10, 20 or 30 degrees, all columns the same way ("slant") or neighbouring columns opposite ways so they cross like an X ("xslant"). Same idealised solid section as 17.4, tough limit. **Theoretical.**

| Chamber | Pulled apart across the layers | Layers slid over each other |
|---|---|---|
| none | 0 % | 0 % |
| straight, a pour every 2 layers | +1 % | +11 % |
| straight, one pour | +5 % | +16 % |
| leaning 20 degrees, a pour every 2 layers | +1 % | - |
| leaning 10 or 20 degrees, one pour | +5 % | +17 % (20 degrees) |
| crossed X, 10, 20 or 30 degrees, one pour | +5 % | +16 % (20 degrees) |
| nail heads, one pour | +7 % | +16 % |

Reading:
- In this model the lean changes nothing that matters (within 1 %). What decides the result is how many pins cross the weakest layer line, and leaning does not change that: a 0.8 mm pin still occupies the same share of any layer it crosses. Several cases giving exactly the same number is a sign that the weakest line in this small section is one that only some columns cross; more columns, staggered so every layer line is crossed by as many pins as possible, is the lever, not the shape.
- Pins help much more against layers **sliding** (+11 to +17 %) than against layers being pulled apart (+1 to +8 %), even filled the PinLoK way.
- Things the 2-D model cannot show, either way: a real crossed pair interlocks in 3-D, and a lean resists sliding in one direction better than the other.
- Filling: for the pushed plastic to have a straight path from the opening to the bottom, the sideways drift over the chamber must stay under the bore: tan(lean) < bore / depth. For a 0.8 mm bore 2 mm deep (10 layers) that is under about 22 degrees; 10 degrees drifts 0.35 mm, 20 degrees 0.73 mm, 30 degrees 1.15 mm (no straight path). Printing such a bore is easy (a 20-degree lean is a 20-degree overhang).
- Verdict: not worth building. If chambers are ever tested, straight or nail-headed, many of them, well staggered.

Run: `python3 tools/strength_sim/chambers.py tools/strength_sim/results/chambers.jsonl 2` (pull) and `python3 tools/strength_sim/chambers.py --shear tools/strength_sim/results/chambers_shear.jsonl` (sliding).

### 17.8 Lugs and ribs every few layers (24 Oct 2026)

Matthew's last idea: every 2 or 3 layers the round chamber is offset about 0.3 mm, for grip and for a thin spot of low thermal mass for the pin to bond to. Three versions in `chambers.py` (same idealised solid section as 17.4, tough limit, **theoretical**), each 0.8 mm bore with a 0.3 mm step on alternating sides:
- **lug**: the chamber reaches 0.3 mm out into the plastic around it (a pocket the pin fills);
- **jog**: the whole bore shifts 0.3 mm (a pocket one side, a step in on the other);
- **rib** (what Matthew meant): the plastic around reaches 0.3 mm into the bore, a thin ledge the pin wraps round, and nothing is cut away.

| Chamber, one pour | Pulled apart | Slid over each other |
|---|---|---|
| straight | +5 % | +16 % |
| lug every 3 layers (every 2: the same) | +5 % | +16 % |
| jog every 3 layers | +4 % | +10 % |
| rib every 3 layers | +4 % | +10 % |
| nail heads (for comparison) | +7 % | +16 % |

Filled the PinLoK way (a pour every 2 layers) every version gave +1 % pulled apart, as before.

Reading: in this model the steps do not add grip, and the ledges (rib, jog) cost a little: where a ledge pokes in, the pin is only 0.5 mm wide, and the ledge itself is printed plastic with welds above and below it, so a crack finds a slightly easier path there. Matthew's reason for ribs is mainly thermal: a 0.3 mm ledge has little mass, so the hot pin plastic could remelt it and weld to it far better than to a cold, thick wall. That is exactly what this model cannot see (it has no heat; every weld is the same strength). If that effect is real, ribs would come out better than shown here; it needs a printed and broken test, ideally comparing straight and ribbed chambers side by side. Agreed with Matthew that cutting pockets out of the surrounding plastic (lug, jog) is the wrong way round: it removes material from the very layers that delaminate.

### 17.9 Bars across a wider chamber: "custom infill with a hole for the nozzle" (24 Oct 2026)

Matthew's idea: a round chamber with bridged bars across it, each 3 lines wide and 2 or 3 layers tall, off-centre so the nozzle can still reach down the middle, criss-crossing as they go up. The pin is poured round the bars, and the molten plastic can squish back up around them; the thin bridged bars are also low thermal mass for the pin to bond to. Modelled in `chambers.py --bars`: a 3.6 mm chamber 12 layers tall, 3 columns 5 mm apart and staggered, bars 1.35 mm wide and 3 layers tall against alternating sides with 0.8 mm left clear down the middle (bars running the other way are off-centre in the other direction and do not cross this slice). The same idealised solid section as 17.4, tough limit, **theoretical**:

| Chamber (3.6 mm) | Pulled apart | Slid over each other |
|---|---|---|
| none (plain solid) | 0 % | 0 % |
| no bars, a pour every 2 layers | 0 % | +2 % |
| with bars, a pour every 2 layers | 0 % | +2 % |
| no bars, one pour | +5 % | +24 % |
| with bars, one pour | +3 % | +15 % |

Reading: same pattern as the ribs (17.8). In this model the bars take the place of pin plastic that would have run unbroken across many layers, and a bar is itself made of layers welded together, so the pin with bars is a little weaker than the pin without. The two things that could make bars better on a real printer are exactly the ones the model leaves out: pressure (plastic squeezed up round the bars presses them harder than a plain pour presses a smooth wall) and heat (thin bridged bars warm up and weld better than a thick cold wall). Both are worth a printed test; neither can be shown here. A wide chamber poured in one go was the best result in any chamber study so far against sliding (+24 %), but a one-pour fill of a 3.6 mm, 12-layer chamber from the top is the case that fails most easily in practice (TU Delft, 17.5).

### 17.10 Which infill pins best? And how sure is the "+21 to +27 %"? (24 Oct 2026)

Matthew asked whether chambers were stronger than pins in sparse infill (no: chambers in solid plastic gained +1 to +8 % over plain solid in the chamber model, while PinLoK in Grid gained +21 to +27 % over solid infill of the same weight in the original model), and, since infill wins, which infill is best. The 2-D model only draws Grid, so two new models were built on **the real G-code PrusaSlicer made** for each infill (the 30 mm cube from 17.2, 2 perimeters, 0.2 mm layers, PinLoK potato mode, with the exact shape of every pin recorded by the engine). **Both are theoretical.**

**Model A, 3-D weakest layer (`planes.py`).** A 20 x 20 mm block of infill well inside the walls, 25 layers, rebuilt as 0.05 mm voxels: every extrusion move a strip as wide as the plastic it pushed, one layer high; every pin pour fills its spots. For every horizontal plane a crack could follow, add up what joins the two sides (a weld between two beads, or a bead and a pin, counts half; a pin running through the plane counts full). The weakest plane is the strength. Strength as a share of 100 % solid infill sliced the same way; two blocks in different places gave the same ranking.

| Infill | Pinned: strength | Pinned: weight | Pinned: strength per weight | Unpinned: strength |
|---|---|---|---|---|
| 100 % solid (reference) | 100 % | 100 % | 100 % | 100 % |
| Triangles 30 % | 130 % | 81 % | 160 % | 28 % |
| Grid 30 % | 127 % | 78 % | 162 % | 28 % |
| Triangles 35 % | 125 % | 78 % | 160 % | 33 % |
| Grid 35 % | 120 % | 75 % | 159 % | 32 % |
| Grid 40 % / 45 % / 50 % | 111 / 102 / 94 % | 73 / 71 / 68 % | 152 / 143 / 138 % | 37 / 40 / 44 % |
| Triangles 40 % / 45 % / 50 % | 118 / 111 / 104 % | 77 / 75 / 74 % | 154 / 148 / 141 % | 36 / 40 / 44 % |
| Honeycomb 35 % | 86 % | 69 % | 124 % | 34 % |
| Rectilinear 20 % | 78 % | 57 % | 137 % | 4 % |
| Line 20 % | 74 % | 55 % | 135 % | 4 % |
| 3D Honeycomb 20 % | 67 % | 68 % | 99 % | 6 % |
| Cubic 35 % | 49 % | 59 % | 82 % | 22 % |
| Stars 35 % | 31 % | 71 % | 44 % | 31 % |
| Gyroid 35 % | 24 % | 44 % | 55 % | 22 % |
| Grid 25 %, Triangles 25 %, most 20 % | no better than unpinned: some layer lines are left with no pin through them | | | |

**Model B, the 2-D spring network on a real slice (`realslice.py`).** The same spring model as everything else, but on a vertical slice cut through the real G-code (and the real pins) instead of drawn Grid. It only works for infill that holds together within one flat slice (Grid, Triangles and solid do; Gyroid, Cubic and the like hold together in 3-D, so a flat slice through them carries almost nothing and they cannot be compared this way). Averaged over two slice positions, tough limit:

| | Strength (share of solid) | Weight (share of solid) | Strength per weight |
|---|---|---|---|
| 100 % solid | 100 % | 100 % | 100 % |
| Grid 35 % pinned | 73 % | 73 % | 100 % |
| Triangles 35 % pinned | 75 % | 76 % | 99 % |
| Grid 30 % pinned | 75 % | 76 % | 98 % |
| Grid 35 % unpinned | 35 % | 35 % | 98 % |

**What this says.**
- **The ranking is clear in both models: Grid and Triangles at 30 to 35 % are the best infills for PinLoK**, with nothing between them. Honeycomb is next. Cubic, Gyroid, Stars, Adaptive and Support Cubic, Lightning and Aligned Rectilinear gain little or nothing: their gaps lean or wander, so the pins are short and do not line up into columns across every layer line. Below about 30 % some layers get no pins at all (gaps wider than the 2.6 mm limit), which leaves an unpinned layer line, the weak spot. **Grid 35 % stays the default**: it is as good as 30 % and keeps a margin from that limit; Triangles 30 to 35 % is an equal alternative.
- **The size of PinLoK's advantage over solid infill of the same weight depends on the model**, and that is an important correction to the headline number. Model B, where every bead is a perfect rectangle touching its neighbours over its whole width, finds pinned Grid **about as strong per gram as solid infill (no advantage)**: it is about twice as strong as the same Grid unpinned, but for about twice the plastic. Model A gives pinned Grid a large advantage per gram, and the original drawn-Grid model gave +21 to +27 % against solid infill of the same weight. The difference is how much of each bead really touches the bead above and below it. Real printed beads are rounded, so the touching strip (the "neck") is narrower than the bead, while a pin is poured flat and touches fully. Making Model A's beads touch only 0.05 mm less on each side drops solid infill to 43 % of its no-neck value while pinned Grid keeps 90 % of its value; at 0.1 mm, solid falls to 10 %. So **PinLoK's advantage over plain solid infill rests on how narrow real bead necks are**, which no model here can tell; a printed and broken test of pinned Grid against solid infill of the same weight is the only way to settle it.
- What does not depend on that: against the same sparse infill without pins, pinning roughly doubles the strength across the layers in every model. The plastic roughly doubles too.

Files: `tools/strength_sim/planes.py`, `realslice.py`, results in `results/planes.jsonl`, `planes_neck.jsonl`, `realslice.jsonl`. The engine gained an optional record of each pin's exact shape (`Engine.trace`) for these models; it does not change the G-code.

## 18. EpoxyLoK tubes: getting them into the slicers (23 Dec 2026)

EpoxyLoK (engine 0.3.1-wip, its own research and patent notes live in the separate EpoxyLoK project) was added to LoK Walls as a Cura control panel and as a window for PrusaSlicer and OrcaSlicer. Findings from making it work with the real programs:

- **PrusaSlicer 2.8.1** opens a 3MF whose `Metadata/Slic3r_PE_model.config` lists two volumes of one object (triangle ranges `firstid`/`lastid`) with `volume_type` `ModelPart` and `NegativeVolume`. Its command line sliced such files and the holes came out walled and open in every case.
- **OrcaSlicer 2.3.1 does not read those volume types**: it loaded the same file as one merged part, so the tubes would have been filled in. It needs its own (BambuStudio-style) 3MF: a top object with two `<component>`s pointing into `3D/Objects/object_1.model`, parts stored round the object's middle, and `Metadata/model_settings.config` with `subtype="normal_part"` and `subtype="negative_part"`. Hence two project files, one per slicer.
- OrcaSlicer's command line refuses printer/process presets marked `"from": "User"` ("process not compatible with printer") and does not follow `inherits` in files it is given; complete presets marked as system presets work (`tests/epoxylok/orca_presets.py`). Without `G92 E0` in the layer-change G-code it refuses to slice relative-E files.
- PrusaSlicer 2.8.1's Linux AppImage would not start, even on the command line, without `libwebkit2gtk-4.1`.
- Every check had a control: the same part sliced without the tubes must fail the check (it did, 8 of 8), so a "pass" means the holes are really there.
- The STL-only route (add `-tubes.stl` by hand as a negative volume) was not tested: where each slicer places a part loaded from a file is not certain, which is why the project files exist.
- **Cura**: the stand-alone EpoxyLoK wrapper became a part of the LoK Walls extension (one plug-in, one menu, its own tool). Tested through the LoK Walls installer in real Cura 5.13.0 and 5.14.0: 42 of 42 checks each. A simulated drag on the model does nothing in Cura even with no panel open, so "drag straight after opening" stays untested there; clicks straight after opening were tested.
