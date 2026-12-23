# Patents, and where Shift-LoK may be used

**Not legal advice. The author is not a lawyer.** This page says what the author found on 6 October 2026, with links, so you can check it yourself.

## The short version

- **Shift-LoK ships locked and is not offered for use in the United States** unless ADDMAN has given permission (see the README, "Shift-LoK and the lock"). There are granted US patents on this way of printing (staggered wall beads, with thicker and thinner beads at the bottom and top of the wall). Whether those patents are valid, and how far they reach, is disputed. That is exactly why the author cannot offer Shift-LoK to anyone there. If you are in the United States, please do not use Shift-LoK to make prints.
- **The author cannot check where you are.** Nothing in the program looks at your location, nothing stops it from running, and GitHub gives the author no way to limit downloads by country. Whether using it is lawful where you live is your responsibility, as it is with any tool.
- **The notice travels with the program.** "Shift-LoK is not offered for use in the United States without ADDMAN's permission" is a Required Notice under the licence: anyone who passes Shift-LoK on has to pass that line on with it.
- **EpoxyLoK tubes (US users):** check the US patents listed [below](#epoxylok-tubes) before use.
- **The licence gives you no rights under anybody else's patents**, anywhere. It only covers the author's own code ([LICENSE.md](LICENSE.md): PolyForm Noncommercial 1.0.0, non-commercial use only, no warranty, no liability).
- **Outside the United States** the author found no granted patent in this family. One European application is still pending. That can change; see below.

## The patents the author knows about

All of these trace back to one inventor, Mark Saberton, and are now assigned to Addman Intermediate Holdings, LLC ("ADDMAN").

| Patent or application | Where | Status on 6 October 2026 | What its main claim is about |
|---|---|---|---|
| [US 11,331,848 B2](https://patents.google.com/patent/US11331848B2/en) "3D printing bead configuration" | United States | Granted 17 May 2022, listed as active, expected expiry 24 June 2040 | End beads laid crosswise at half width, alternating between layers. Its single independent claim does not mention bead height at all. |
| [US 11,813,789 B2](https://patents.google.com/patent/US11813789B2/en) (a division of the above) | United States | Granted 14 November 2023, listed as active, expected expiry 24 June 2040 | **Bead height.** Claim 3 covers a bottom and a top layer laid "in alternating bead height layers of a first height and a second height" with uniform layers in between. This is the one that matters for brick layers. |
| [US 12,017,407 B2](https://patents.google.com/patent/US12017407B2/en) "Interlocking infill..." | United States | Granted 25 June 2024, listed as active | Walls of alternating width with infill in the gaps. |
| US applications 17/750,890, 18/504,685, 18/753,273, 18/813,838 | United States | Pending | Further variations, including a claim to "a slicer configured to..." in 18/813,838. Pending claims can change or never be granted. |
| [EP 21175830.5](https://patents.google.com/patent/EP4094924A1/en) (published as EP 4 094 924 A1) | Europe | **Pending, not granted.** Filed 25 May 2021 in Mr Saberton's name with no priority claim. | Very broad as published: beads that "overlap one another" in "a potential shear plane". Google Patents lists six third-party observations filed against it between November 2024 and November 2025. |

The author found no member of this family in any other country.

## If you are in the United States

In US law there is no general exemption for private or non-commercial use of a patented method. Printing a part with staggered walls there could be claimed to infringe US 11,813,789 for as long as it stands. The author has not taken a position on whether it would, and you should not take the author's word either way. So:

- do not use Shift-LoK there,
- the author gives no support for using it there,
- and nothing on this page, or in the dispute about these patents, is a promise that you would be safe.

## If you are somewhere else

- **Europe:** a pending application is not a granted patent and cannot be used to stop anyone. If it is ever granted, the patent would only apply in the countries where it is put into force, and in most European countries acts done privately and for non-commercial purposes, and acts done for experimental purposes, are outside a patent's reach (for example [Article 27(a) and (b) of the Unified Patent Court Agreement](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:42013A0620(01)), section 11 of the German Patent Act, section 60(5) of the UK Patents Act 1977 and Article 103 of the Portuguese industrial property code). Those exemptions are for the person doing the printing. They do not automatically cover someone who supplies the means to do it, which is one more reason this project would have to be looked at again if a European patent were granted. Be aware that a granted European patent can let its owner claim reasonable compensation going back to the publication of the application ([Article 67 EPC](https://www.epo.org/en/legal/epc/2020/a67.html)), with conditions that differ from country to country.
- **Everywhere else:** the author does not know of a patent, and has not searched every country. Check your own.
- **Commercial use** is not allowed by the licence anywhere. If you want to use brick layers in a business, talk to a patent attorney, not to this page.

## You would not be the first

Shifting alternate walls by half a layer was proposed in public before the first of these patents was filed (26 November 2019):

- [PrusaSlicer issue #1823](https://github.com/prusa3d/PrusaSlicer/issues/1823), "Alternating perimeter layers (hexagonal walls)", from February 2019 (the European Patent Office's file dates it 14 February 2019): "Even columns are shifted by half of layer in z dimension. Each string is touching others in 6 spots (hexagon) instead of 4 in the standard one."
- [US 5,653,925](https://patents.google.com/patent/US5653925A/en) (Stratasys, filed 1995, expired 2015) describes beads arranged in a hexagonal array, with beads in neighbouring layers "laterally offset from each other by half a diameter". That is the sideways version of the same packing. It does not describe shifting alternate walls up by half a layer, and it was written about porosity, not strength.

Other free tools that do the same job have been public for a long time, among them [TengerTechnologies/Bricklayers](https://github.com/TengerTechnologies/Bricklayers) and [GeekDetour/BrickLayers](https://github.com/GeekDetour/BrickLayers) (both GPL-3.0), and an open [OrcaSlicer pull request](https://github.com/OrcaSlicer/OrcaSlicer/pull/8181). Shift-LoK copies no code from them. Their existence says nothing about what is lawful where you are.

## PinLoK (pinned infill)

PinLoK has nothing to do with the ADDMAN patents: it does not change wall heights or widths. It follows Oak Ridge National Laboratory's published Z-pinning work. UT-Battelle (which runs Oak Ridge) filed US application [2018/0311891 A1](https://patents.google.com/patent/US20180311891A1/en), "Z-axis improvement in additive manufacturing" (priority 28 April 2017), covering leaving voids and filling them so the fill reaches down into earlier layers. Google Patents lists it as **abandoned** (its own assumption, not a legal finding), and the author found no granted patent in that family. The author has not searched for other patents on this; see RESEARCH.md section 15.

## EpoxyLoK tubes

Upright holes filled with epoxy, or threaded rod, after printing are reinforcement fixed through the printed layers. The separate EpoxyLoK project's research (December 2026; not re-checked for this build) found:

- [US 10,967,576 B2](https://patents.google.com/patent/US10967576B2/en) and [US 11,623,401 B2](https://patents.google.com/patent/US11623401B2/en) (Local Motors, now RapidFlight): wide claims that rods or cured material fixed through the layers may fall under.
- [US 12,539,664 B2](https://patents.google.com/patent/US12539664B2/en) (Markforged, "patterned surfaces"): recessed channels filled with resin sit closer to it than smooth ones. EpoxyLoK's holes are sealed by their own walls, so no resin reaches the infill.
- [EP4454861A1](https://patents.google.com/patent/EP4454861A1/en) (Markforged): an application, still pending. No granted patent outside the US was found, but no full search was done.

**If you are in the United States, read those claims (or ask a patent attorney) before using the tubes.** The Cura panel and the window both say so.

## If you act for ADDMAN

Please use the issue tracker or the contact on the author's GitHub profile. The author wants to talk: see [ADDMAN_LETTER.md](ADDMAN_LETTER.md).

## Sources

- Google Patents pages linked in the table (claims, status, citations), read 6 October 2026. The live EPO Register could not be read automatically; the European status above is from Google Patents' copy of the EPO's events.
- [35 U.S.C. 271](https://www.law.cornell.edu/uscode/text/35/271) (US infringement); [Madey v. Duke University](https://unctad.org/ippcaselaw/madey-v-duke-university-307-f3d-1351-fed-cir-2002) (how narrow the US experimental-use defence is).
- [Unified Patent Court Agreement](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:42013A0620(01)), Articles 25 to 27; [German Patent Act](https://www.gesetze-im-internet.de/englisch_patg/englisch_patg.html), sections 10 and 11; [UK Patents Act 1977, section 60](https://www.legislation.gov.uk/ukpga/1977/37/section/60); [Portuguese Código da Propriedade Industrial](https://www.pgdlisboa.pt/leis/lei_mostra_articulado.php?nid=2979&tabela=leis), Articles 102 and 103.
- [Fabbaloo, "Patent Confusion Clouds Brick Layers 3D Printing Technique Despite Public Domain Status"](https://www.fabbaloo.com/news/patent-confusion-clouds-brick-layers-3d-printing-technique-despite-public-domain-status); [Hackaday, "Brick Layers: The Promise Of Stronger 3D Prints And Why We Cannot Have Nice Things"](https://hackaday.com/2024/11/09/brick-layers-the-promise-of-stronger-3d-prints-and-why-we-cannot-have-nice-things/).
