# NV Maser "Tricorder" handheld MRI probe hardware

> [!WARNING]
> **Note of 2026-12-29: this page describes a concept that has been retired. Read this first.**
>
> - **This is a research design, not a medical device.** Nothing has been built or measured. No part of it may touch a person before the gate of the design basis has been met and recorded.
> - **The maser is not in the head and gives no imaging benefit.** The design is now three units: a head that images with a conventional receiver, a base unit, and a maser research module in its own chassis that stands apart from the head and is not in the imaging path. The maser that this page puts into the probe could not have worked at its operating point.
> - **The numbers below are superseded by the vendored design basis**, [`spec/design_basis.yaml`](spec/design_basis.yaml): operating point, magnets, laser, targets, masses and every hazard figure. Do not order, build or judge a risk from this page. The hazards themselves remain: strong magnets, radio-frequency power, and two Class 4 laser sources in the maser module.
> - **The drawings, boards, firmware and parts lists of the retired concept have been removed.** New ones return in later packages, unit by unit; each folder names the package that owns it. Until then the repository holds the verification gate ([docs/VERIFICATION.md](docs/VERIFICATION.md)), the design basis, the interfaces between the units and the rules for parts lists.
>
> Everything below this note is kept as history until the page is rewritten for the three-unit design. Links below may point to files that were removed.

<!-- hwcheck: history from here -->

Design files for a handheld probe that aims to make MRI-style images of tissue just under the skin. It would use a room-temperature diamond amplifier (a maser) and a magnet that works from one side.

> [!IMPORTANT]
> **This is a design, not a working device.** The repo records no built part, no measurement and no image. Every performance figure is a target or a simulation. It is not a medical device, and nothing here shows that it is safe to use on a person.
>
> **Building it is hazardous:** a Class 4 laser, strong magnets and radio power. Read [Safety](#safety) first.

## Two repos, one instrument

| What you want | Where it is | State |
|---|---|---|
| Magnet and cavity drawings, circuit designs, firmware, parts lists, build plan | This repo | Design files. Nothing recorded as built or measured |
| Physics models, shimming controller, target specs | [nv-maser-twin](https://github.com/eric-rolph/nv-maser-twin) | Runs today, simulation only |

## Safety

Read this before you order, assemble or power anything.

| Hazard | What to do |
|---|---|
| **Laser:** 532 nm green, 2–4 W, Class 4, the most dangerous laser class | Keep the whole beam path enclosed, with a tested interlock. Wear OD7+ goggles made for 532 nm. Post warning signs |
| **Magnets:** N52 blocks pinch fingers and pull in tools. The imaging magnet alone is designed at 947 g | Wear impact eye protection. Use non-magnetic tools and keep steel ones at least 0.5 m away. Keep magnets away from pacemakers, electronics and credit cards. Keep them below 80 °C |
| **Radio and microwaves:** transmit pulses of about 10 W peak, and about a milliwatt in the cavity | Shield both |
| **Electrical:** 5–24 V supplies, shim coils up to ±1 A, gradient coils about 5 A and 50 W per channel | Check what each coil can carry before you power it |
| **Cold (optional):** some receiver options use liquid nitrogen at 77 K | It causes cold burns and can displace the air in a closed room |

## How it would work

1. **Magnetise:** the imaging magnet puts a field of about 45 mT into tissue 15 mm deep.
2. **Listen:** a flat coil on the skin sends a pulse and picks up a faint 2 MHz signal.
3. **Shift:** an up-converter moves the signal to 1.47 GHz, where the maser works.
4. **Amplify:** the diamond maser boosts it while adding little noise.
5. **Rebuild:** electronics digitise it, and a tablet turns it into an image.

The maser is a diamond with nitrogen-vacancy (NV) centres, pumped by the green laser. It sits in a microwave cavity inside its own small ring magnet, and only works if that magnet's field is very even. Eight small **shim coils** correct the field.

The aim is an image within 30–120 seconds, for uses such as spotting bleeding or a fracture. None of that has been shown. The full concept is in the twin's [probe architecture draft](https://github.com/eric-rolph/nv-maser-twin/blob/main/docs/research/handheld-maser-probe-architecture.md), which still needs expert physics review.

## Where each part stands

| Part | What exists | Still missing |
|---|---|---|
| [Maser ring magnet](cad/maser-halbach/README.md) | Assembly jig drawing, magnet angles, parts list | Sorted magnets, measured field map |
| [Microwave cavity](cad/cavity/README.md) | Three drawings, plus one older version | Machined part, measured Q |
| Diamond | [Spec and supplier list](docs/research/diamond-and-cavity-sourcing.md) | Quotes. Not started |
| Laser and optics | [Parts list](bom/optical/bom.csv) | Enclosure and interlock design |
| [Shim electronics](pcb/shimming-controller/DESIGN.md) | Design, netlist script, parts list | Board layout |
| [Shim firmware](firmware/shimming-controller/README.md) | Draft code | Calibration matrix, any record of a board test |
| [Imaging magnet](cad/imaging-magnet/README.md) | Jig drawing, block list | Magnets, measured field map |
| [Coil and transmit switch](pcb/rf-coil/DESIGN.md) | Design, netlist script, parts list | Board layout |
| [Gradient coils](cad/gradient-coils/README.md) | Carrier drawing | Wound coils, drivers |
| [Signal chain](pcb/signal-chain/DESIGN.md) | Design, netlist script, parts list | Board layout |
| [Housing](cad/probe-housing/README.md) | First enclosure drawing | Fit check with the other parts |

The work is in Phase 0. Two of its exit steps are open: getting diamond and copper quotes, and sorting and measuring the first magnets. The [build plan](docs/plans/phase0-1-build-plan.md) has the checklist.

## Targets and the current design

The right-hand column comes from simulation. Several targets are not met yet.

| Property | Target | Current design, simulated |
|---|---|---|
| Maser field | 50 mT | 49.99 mT with perfect parts |
| Maser field evenness | Under 100 ppm | About 168 ppm in a typical well-sorted build. Masing needs 227 ppm or less |
| Builds with an even enough field for masing | – | 76% with magnets sorted to ±0.5%, 20% at ±1% |
| Cavity Q, unloaded | 10,000 or more | 6,947 (TiO₂) or 3,175 (SrTiO₃) |
| Diamond NV⁻ concentration | About 10 ppm | Both cavities pass threshold at 10 ppm, only SrTiO₃ at 3 ppm |
| Imaging field | 50 mT, 15–25 mm deep | 45.1 mT at 15 mm |
| Imaging field evenness | Under 500 ppm | 5,270 ppm over a 6 mm sphere |
| Imaging magnet weight | Under 1.0 kg | 947 g |
| Probe size | About 8 × 8 × 12 cm | Housing 9.2 × 8 × 13.2 cm. The gradient plate is 16.4 × 11.6 cm |
| Cooling | None | Strongest signal estimates need 77 K |

This repo has no estimate yet for total weight (target under 1.5 kg) or total power (target under 100 W).

[All targets and part choices →](docs/SUBSYSTEMS.md) · [How the simulations were run →](https://github.com/eric-rolph/nv-maser-twin/blob/main/docs/RESULTS.md)

## Check before you order parts

The files disagree in these places. Settle each one first.

1. **The TiO₂ cavity leaves no room for the shim coils.** Its copper can has a 17.5 mm outer radius. The coils are at 15.5 mm in the assembly guide and 16.5 mm in the twin. The SrTiO₃ can is 16 mm.
2. **The build plan still has old magnet and coil sizes.** Phase 1, steps 1 and 2 give a 7 mm / 15 mm ring and 5 Ω coils. Use the split ring with a 38 mm bore and 0.32 Ω coils. The driver board and its parts list also assume 5 Ω.
3. **The assembly guide expects too much of the TiO₂ cavity.** It asks for a 30 mm inner diameter and Q₀ ≥ 10,000. The drawing has 33 mm and a predicted 6,947.
4. **Measure the right field direction.** The ring magnet's field points across the bore, along x. The assembly guide and the map format call it `B_z`.
5. **The gradient plate is larger than the housing** that should hold it.
6. **Yields of 98% and 36% are out of date** in the build plan, assembly guide, CAD and calibration notes. They belong to the 15.5 mm coil position.

## Get started

```bash
git clone https://github.com/eric-rolph/nv-maser-hardware.git
cd nv-maser-hardware
```

| To do this | Use | Example |
|---|---|---|
| View drawings or export for printing | [OpenSCAD](https://openscad.org/) | `openscad -o jig.stl cad/maser-halbach/halbach_16seg_jig.scad` |
| Regenerate a drawing | [Python 3.10+](https://www.python.org/) | `python cad/maser-halbach/generate_halbach_jig.py` |
| Create a netlist for a board | Python with SKiDL | `python pcb/rf-coil/generate_schematic.py` |
| Lay out a board | [KiCad 8+](https://www.kicad.org/) | The project files are placeholders, with no schematic or layout yet |
| Build the shim firmware | [PlatformIO](https://platformio.org/) | `pio run -d firmware/shimming-controller` |
| Design new mechanical parts | [FreeCAD](https://www.freecad.org/) or Fusion 360 | Share them as STEP files |

The firmware commands 0 A on all coils until you add a calibrated control matrix.

## Trade data with the twin

| Direction | What | How |
|---|---|---|
| Twin → hardware | Target specs | [docs/SUBSYSTEMS.md](docs/SUBSYSTEMS.md) |
| Twin → hardware | Trained controller | `checkpoints/model.onnx`, which you train and export yourself |
| Twin → hardware | Coil geometry | `BiotSavartShimConfig` in the twin's `halbach_3d.py` |
| Hardware → twin | Measured field maps | `.npz` files in [calibration/](calibration/README.md), in [this format](calibration/FORMAT.md) |
| Hardware → twin | Measured cavity Q and diamond T₂* | Your own YAML settings file |

All four maps in `calibration/` today are simulated. Once real ones exist, the twin can be trained again on them.

## Build phases

| Phase | Work | Done when | Needs |
|---|---|---|---|
| **0. Research and simulation** | Literature, magnet design in the twin | Magnet design and signal predictions validated | – |
| **1. Maser module** | Ring magnet, cavity, diamond, laser, shims | The maser oscillates at 1.47 GHz | 0 |
| **2. Imaging magnet** | Order magnets, print jig, assemble, map | The field is measured at the target depth | 0 |
| **3. Coil and receiver** | Coil board, transmit switch, up-converter | A water phantom gives an NMR signal | 1, 2 |
| **4. First depth profile** | Combine everything, scan a layered phantom | A 1D T2 depth profile is on screen | 3 |
| **5. Gradients** | Planar gradient coils, pulse sequencer | 2D raw data is recorded | 4 |
| **6. Reconstruction** | Image software on the tablet | The first 2D image is shown | 4, 5 |
| **7. Integration** | Housing, cable, cooling | There is a handheld prototype | 6 |
| **8. Phantom tests** | Tissue-like phantoms | Signal and resolution are measured | 7 |
| **9. Tissue** | Ex vivo tissue, then forearm skin | The first human tissue image is taken | 8 |

Phase 9 is a long-term aim. This repo has no safety test plan or ethics approval for use on people.

Step-by-step: [build plan for phases 0 and 1](docs/plans/phase0-1-build-plan.md), [phase 1 assembly guide](assembly/phase1-maser-assembly.md).

## References

**Papers shared with the twin**

- Breeze et al. (2018), Nature 555, 493: first room-temperature maser with NV diamond
- Kollarics et al. (2024), Science Advances, PMC11135399: NV spin T₁ characterization
- Wang et al. (2024), Advanced Science, PMC11425272: electronic Q-boosting, noise temperature
- Long et al. (2025), Communications Engineering, PMC12241473: pulsed pump masing
- Kersten et al. (2026), Nature Physics, PMC12811124: spectral dynamics, dipolar refilling

**Maser and magnet hardware**

- Jin et al. (2015), Nat. Commun. 6, 8251: NV maser concept and diamond cavity QED
- Halbach (1980), NIM 169: Halbach permanent magnet arrays
- Application notes from TI and Analog Devices for DAC and ADC selection

**Single-sided NMR and MRI**

- Blümich et al. (2008), Progress in NMR Spectroscopy 52, 197: NMR-MOUSE review
- Casanova et al. (2011), Single-Sided NMR (Springer): textbook
- Marble et al. (2007), J. Magn. Reson. 186, 100: optimized single-sided magnet for NMR
- Cooley et al. (2021), Sci. Adv. 7, eabf8467: portable single-sided MRI
- Prado (2003), J. Magn. Reson. 166, 228: sweet-spot magnet design

## License

[MIT](LICENSE)
