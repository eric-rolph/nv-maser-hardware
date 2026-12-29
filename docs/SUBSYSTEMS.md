# Targets and subsystems

> [!WARNING]
> **Note of 2026-12-29: this page describes a concept that has been retired. Read this first.**
>
> - **This is a research design, not a medical device.** Nothing has been built or measured. No part of it may touch a person before the gate of the design basis has been met and recorded.
> - **The maser is not in the head and gives no imaging benefit.** The design is now three units: a head that images with a conventional receiver, a base unit, and a maser research module in its own chassis that stands apart from the head and is not in the imaging path. The maser that this page puts into the probe could not have worked at its operating point.
> - **The numbers below are superseded by the vendored design basis**, [`spec/design_basis.yaml`](../spec/design_basis.yaml): operating point, magnets, laser, targets, masses and every hazard figure. Do not order, build or judge a risk from this page. The hazards themselves remain: strong magnets, radio-frequency power, and two Class 4 laser sources in the maser module.
> - **The drawings, boards, firmware and parts lists of the retired concept have been removed.** New ones return in later packages, unit by unit; each folder names the package that owns it. Until then the repository holds the verification gate ([docs/VERIFICATION.md](VERIFICATION.md)), the design basis, the interfaces between the units and the rules for parts lists.
>
> Everything below this note is kept as history until the page is rewritten for the three-unit design. Links below may point to files that were removed.

<!-- hwcheck: history from here -->

The full target specs for the probe, and the parts chosen for each subsystem so far. Everything here is a goal or a design choice. This repo holds no measurements. For what the current design reaches in simulation, see the [README](../README.md#targets-and-the-current-design).

| Looking for | Section |
|---|---|
| What the whole probe should do | [Probe targets](#probe-targets) |
| What the maser needs | [Maser module targets](#maser-module-targets) |
| What the imaging magnet needs | [Imaging magnet targets](#imaging-magnet-targets) |
| Parts, boards and drawings | [Subsystems](#subsystems) |

## Probe targets

| Property | Target | Why |
|---|---|---|
| Weight | < 1.5 kg | One-hand use |
| Size | ~8 × 8 × 12 cm | About the size of an ultrasound transducer |
| Imaging depth | 5–25 mm, best to 15 mm | Tissue under the skin, tendons, bone surface |
| Width of view | 3–8 cm | Region of interest |
| Resolution | 1–3 mm across, 1–5 mm in depth | Enough for bleeding, fracture and swelling |
| Scan time | 15–120 s per view | Emergency triage pace |
| Contrast | T1, T2, proton density | Tells fluid from solid tissue |
| Power | < 100 W total | Could run on a battery |
| Connection | USB-C to a tablet, optional Wi-Fi to the cloud | – |
| Cryogenics | None | The maser works at room temperature |

## Maser module targets

| Property | Target | Source |
|---|---|---|
| Field | 50 mT, where the NV lower branch ν₋ is about 1.47 GHz | Twin default config |
| Field evenness | < 100 ppm over the active zone | Shimming spec |
| Cavity Q, unloaded | ≥ 10,000 | Wang 2024 baseline |
| Cavity Q with electronic boost | ≥ 100,000, aiming for ~650,000 | Wang 2024 |
| Cavity mode | TE₀₁δ at ~1.47 GHz | Matched to the NV transition |
| Mode volume | ~0.5 cm³ | Early estimate. The drawn cavities are 1.96 and 0.32 cm³ |
| Diamond | CVD, 10 ppm NV⁻, 0.5 mm thick | Kersten 2026 |
| T₂* | ≥ 1 µs | Needed for gain |
| Cooperativity | C > 1 | Masing threshold |
| Optical pump | 532 nm, 2–4 W continuous | Breeze 2018, through intersystem crossing |
| Shim coils | 8, each driven separately | Twin coil model |
| Maser gain | ≥ 20 dB, or 30–60 dB near threshold | Main signal advantage |
| Noise temperature | < 10 K (quantum limit 0.07 K) | Low-noise amplifier at room temperature |
| Gain bandwidth | ≥ 50 kHz | Matches the NMR readout |

## Imaging magnet targets

These were written for a barrel of concentric rings. The current drawing is the Marble three-block magnet instead, because a flat spiral coil picks up nothing on the axis of a barrel magnet.

| Property | Target | Why |
|---|---|---|
| Field at the sweet spot | 50 mT, about 2.13 MHz for hydrogen | Matches the receiver |
| Sweet spot depth | 15–25 mm from the surface | Useful tissue depth |
| Sweet spot size | ~10 mm across × 5 mm deep | Even enough for repeated echoes |
| Evenness in the sweet spot | < 500 ppm | Allows CPMG sequences |
| Built-in gradient | ~5–15 T/m | Tells depths apart |
| Outer diameter | ~6–8 cm | Fits in a hand |
| Weight | < 1.0 kg | Leaves room for the rest |
| Material | N52 NdFeB | Strongest common grade |

## Subsystems

### Maser ring magnet

- **Design:** a split-ring Halbach magnet, two rings of 16 N52 bars (3×3×15 mm). The bar centres are at 20.51 mm radius and the rings are 5.04 mm apart.
- **Size:** 38 mm bore (19.01 mm inner radius), 32.4 g of magnets, jig 52 mm across.
- **Predicted field:** 49.99 mT with perfect parts. Sort the bars to ±0.5% strength.
- **Shield:** a mu-metal can with a 54 mm inner diameter and 1 mm wall (ASTM A753 Type 4, 82.7 g). It should cut the imaging magnet's stray field by 61.2 dB.
- **Files:** [drawings](../cad/maser-halbach/README.md), [parts](../bom/mechanical/maser_halbach_bom.csv), [simulated map](../calibration/README.md) (`halbach_16seg_split_3d_50mt_ref.npz`).

### Microwave cavity

- **Design:** a cylindrical TE₀₁δ resonator in copper, with a 2.4 mm port for the laser and SMA ports for coupling.

| Property | TiO₂ puck | SrTiO₃ puck |
|---|---|---|
| Copper can, outer diameter | 35 mm | 32 mm |
| Mode volume | 1.96 cm³ | 0.32 cm³ |
| Q unloaded / loaded | 6,947 / 4,632 | 3,175 / 2,117 |
| Frequency | 1.459 GHz | 1.479 GHz |

- **Low-noise option:** a slotted shield of 2 µm silver on PEEK, for reading the field directly with the diamond. It is predicted to add about 21 fT/√Hz of noise at the diamond, against 467 fT/√Hz for solid copper.
- **Q-boost:** optional electronic feedback, after Wang 2024.
- **Files:** [drawings](../cad/cavity/README.md).

### Laser and optics

- **Laser:** a small 532 nm DPSS module, 2–4 W, coupled by fibre.
- **Heat:** about 60% of the absorbed light becomes heat and needs a heat sink. Keep the diamond below 400 K.
- **Safety:** fully enclosed, with interlock switches. See [Safety](../README.md#safety).
- **Files:** [parts](../bom/optical/bom.csv).

### Shim electronics

- **Controller:** STM32H743 (ESP32-S3 is the alternative), running a least-squares solver or the ONNX network. Target: under 1 ms.
- **Drivers:** a 16-bit, 8-channel DAC (`DAC8568`) and eight ±1 A stages (`OPA548`, `INA240`).
- **Sensors:** 16 `MLX90393` Hall sensors in a 4×4 grid. The twin found that 4 sensors are too few for 8 coils.
- **Firmware:** a draft polling loop with a 1 kHz target. It commands 0 A until a calibrated matrix is added. There is no record of a run on a board.
- **Files:** [board design](../pcb/shimming-controller/DESIGN.md), [parts](../bom/electronics/shimming_controller_bom.csv), [firmware](../firmware/shimming-controller/README.md).

### Imaging magnet

- **Design:** the Marble (2007) three-block magnet, with its field along x, parallel to the skin. Predicted: 45.1 mT at 15 mm, 947 g.
- **Alternative:** a barrel of concentric rings. It needs a butterfly or figure-8 coil, because a flat spiral coil has no sensitivity on its axis.
- **Main difficulty:** keeping its field out of the maser. The plan is distance plus the mu-metal can.
- **Assembly:** a 3D-printed jig with commercial N52 magnets.
- **Files:** [drawings and block list](../cad/imaging-magnet/README.md).

### Surface coil and receiver

- **Coil:** a flat spiral on a circuit board, 30 mm across, 5 turns.
- **Transmit/receive switch:** PIN diodes in the parts list, or MEMS, with more than 60 dB of isolation.
- **Up-converter:** a `MA46H200` GaAs varactor, up to +28.3 dB in theory. It replaces a passive mixer that lost 6.5 dB.
- **Reference oscillator:** a DDS or PLL at 1.468 GHz, locked to the maser carrier.
- **Optional cooling:** a Peltier cooler to 200 K, or a 77 K cold finger with a copper or YBCO superconducting coil. With 77 K copper the model gives 81.7 K of system noise.
- **Files:** [board design](../pcb/rf-coil/DESIGN.md), [parts](../bom/electronics/rf_coil_bom.csv).

### Gradient coils

- **Design:** two axes matched to the Marble magnet. `Gx` is a pair of rings, 110 and 44 mm across. `Gy` is a four-part butterfly.
- **Optional:** space for a coil that gives a 0.35 T pre-polarising pulse.
- **Strength:** up to 50 mT/m per axis. The drawings predict 1.33 mT/m per amp for `Gx` and 10.13 for `Gy`, so at 5 A `Gx` gives about 7 mT/m.
- **Drivers:** 3 channels, about 5 A and 50 W each.
- **Place:** in the face of the imaging magnet, or behind the RF coil.
- **Files:** [drawings](../cad/gradient-coils/README.md).

### Signal chain

- **In:** the up-converter takes 1.92 MHz to 1.47 GHz.
- **After the maser:** a `SKYFR-001800` circulator and a `TQP3M9037` amplifier.
- **Back down:** an `ADE-25MH+` mixer to DC–50 kHz.
- **ADC:** `ADS8860`, 16-bit, at least 200 kHz.
- **Out:** USB-C to the tablet.
- **Files:** [board design](../pcb/signal-chain/DESIGN.md), [parts](../bom/electronics/signal_chain_bom.csv).

### NV diamond

- **Spec:** Type IIa CVD, about 10 ppm NV⁻ (1.76 × 10¹⁸ per cm³), under 50 ppm of single nitrogen.
- **Size:** about 3 × 3 × 0.5 mm, with the thickness along the cavity axis.
- **Suppliers to ask:** Element Six, Applied Diamond, Sumitomo, Delaware Diamond Knives.
- **Tests on arrival:** ODMR linewidth for T₂*, photoluminescence for NV concentration.
- **Files:** [sourcing notes](research/diamond-and-cavity-sourcing.md).

### Housing

- **Material:** 3D-printed (SLA or MJF) or moulded polycarbonate.
- **Cooling:** heat sinks for the laser and maser, forced air if needed.
- **Grip:** pistol grip or transducer style.
- **Cable:** USB-C for power and data, perhaps with separate power for the gradient drivers.
- **Files:** [drawing](../cad/probe-housing/README.md).

## Folders

| What is inside | Folder |
|---|---|
| OpenSCAD drawings and the Python scripts that write them | `cad/` |
| Board designs, netlist scripts, KiCad project files | `pcb/` |
| Shim controller code (C++, PlatformIO) | `firmware/` |
| Parts lists as CSV | `bom/` |
| Field maps shared with the twin | `calibration/` |
| Assembly guide | `assembly/` |
| Build plan, sourcing notes, this page | `docs/` |
