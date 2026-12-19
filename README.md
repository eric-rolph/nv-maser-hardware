# NV Maser "Tricorder" — Handheld MRI Probe Hardware

Physical implementation of a **handheld, maser-enhanced medical imaging probe** — a room-temperature NV-diamond maser combined with a single-sided permanent magnet, producing MRI-contrast tissue images in an ultrasound-like form factor.

> **Digital twin companion**: Simulation, ML controller, and physics validation live in → [`nv-maser-twin`](https://github.com/eric-rolph/nv-maser-twin).  
> The design review lives at → `nv-maser-twin/docs/research/handheld-maser-probe-architecture.md`

---

## Product Vision

**"MRI contrast in the palm of your hand."**

A handheld probe placed on the patient's body — like an ultrasound transducer — produces tissue-contrast images (T1, T2, proton density) within 30–120 seconds on a connected tablet. No bore, no shielded room, no cryogenics. Designed for emergency medical triage: hemorrhage detection, fracture assessment, compartment syndrome, tissue characterization.

---

## System Overview

The device consists of a **handheld probe** connected by cable to a **tablet** (with optional cloud processing). The probe contains two magnet systems: a single-sided imaging magnet and the NV maser module.

```
┌───────────── PROBE HEAD (< 1.5 kg) ──────────────────────┐
│                                                            │
│  ┌─── Maser Module (~50 mm cube) ─────────────────────┐   │
│  │  Mini Halbach (50 mT, 14 mm bore)                   │   │
│  │  NV diamond + TE₀₁₁ microwave cavity                │   │
│  │  532 nm DPSS laser (2W) + optics                     │   │
│  │  8 shimming coils + control MCU                      │   │
│  │  Up-conversion mixer (2 MHz → 1.47 GHz)              │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                            │
│  ┌─── Single-Sided Imaging Magnet ────────────────────┐   │
│  │  Sweet-spot barrel array (NdFeB N52)                │   │
│  │  B₀ = 50 mT at 20 mm depth sweet spot              │   │
│  │  Built-in gradient ~5-15 T/m (depth encoding)       │   │
│  │  Lateral gradient coils (2D in-plane encoding)      │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                            │
│  ┌─── Patient-Facing RF Coil ─────────────────────────┐   │
│  │  Flat spiral surface coil (30 mm dia, 5 turns)      │   │
│  │  T/R switch + matching network                      │   │
│  │  Optional Peltier cooler (→ 200 K for SNR boost)    │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                            │
│  ┌─── Probe Electronics ──────────────────────────────┐   │
│  │  RF transmitter (~10 W peak), maser control MCU     │   │
│  │  ADC, pulse sequence controller                     │   │
│  └─────────────────────────────────────────────────────┘   │
└──────────────────────────┬─────────────────────────────────┘
                           │ USB-C cable
                    ┌──────▼──────┐
                    │   TABLET    │ → App: scan, reconstruct, AI assist
                    └──────┬──────┘
                           │ WiFi (optional)
                    ┌──────▼──────┐
                    │    CLOUD    │ → ML recon, AI diagnostics, remote review
                    └─────────────┘
```

---

## Target Specifications

### Probe-Level Targets

| Parameter | Target | Rationale |
|---|---|---|
| **Probe weight** | < 1.5 kg | One-hand operation |
| **Probe dimensions** | ~8 × 8 × 12 cm | Ultrasound-transducer size class |
| **Imaging depth** | 5–25 mm (diagnostic to 15 mm) | Subcutaneous tissue, tendons, bone interface |
| **Lateral FOV** | 3–8 cm | Region of clinical interest |
| **Resolution** | 1–3 mm in-plane, 1–5 mm depth | Hemorrhage, fracture, edema detection |
| **Acquisition time** | 15–120 s per view | Emergency triage pace |
| **Contrast** | T1, T2, proton density | Tissue typing (fluid vs. solid) |
| **Power** | < 100 W total | Battery-operable |
| **Connectivity** | USB-C to tablet | Standard clinical workflow |
| **Cryogenics** | None | Room-temperature maser advantage |

### Maser Module Specs (from Digital Twin)

| Parameter | Target | Source |
|---|---|---|
| **B₀ field** | 50 mT (NV lower branch ν₋ ≈ 1.47 GHz) | Default config |
| **Field uniformity** | < 100 ppm over active zone | Shimming spec |
| **Cavity Q (unloaded)** | ≥ 10,000 | Wang 2024 baseline |
| **Cavity Q (Q-boosted)** | ≥ 100,000 (target ~650,000) | Wang 2024 |
| **Cavity mode** | TE₀₁₁ at ~1.47 GHz | Matched to NV transition |
| **Mode volume** | ~0.5 cm³ | Typical for 12 mm bore |
| **Diamond** | CVD, 10 ppm NV⁻, 0.5 mm thick | Kersten 2026 params |
| **T₂\*** | ≥ 1 µs | Required for gain |
| **Cooperativity** | C > 1 (masing threshold) | Cavity QED |
| **Optical pump** | 532 nm, 2–4 W CW | Breeze 2018, ISC pathway |
| **Shim coils** | 8 independent gradient coils | Digital twin model |
| **Maser gain** | ≥ 20 dB (regenerative: 30–60 dB near threshold) | Primary SNR advantage |
| **Noise temperature** | < 10 K (quantum limit: 0.07 K) | Room-temp quantum amplifier |
| **Gain bandwidth** | ≥ 50 kHz | Matches NMR readout BW |

### Single-Sided Imaging Magnet Specs

| Parameter | Target | Rationale |
|---|---|---|
| **Magnet type** | Sweet-spot barrel (concentric NdFeB rings) | Quasi-homogeneous region for T2 sequences |
| **B₀ at sweet spot** | 50 mT | Matches proton Larmor ~2.13 MHz |
| **Sweet spot depth** | 15–25 mm from surface | Clinically useful tissue depth |
| **Sweet spot size** | ~10 mm dia × 5 mm deep | Uniform region for multi-echo |
| **Homogeneity in sweet spot** | < 500 ppm | Enables CPMG sequences |
| **Built-in gradient** | ~5–15 T/m | Depth encoding |
| **Outer diameter** | ~6–8 cm | Handheld form factor |
| **Magnet mass** | < 1.0 kg | Weight budget |
| **Material** | N52 NdFeB | Maximum remanence |

---

## Subsystems & Work Packages

### 1. NV Maser Module

The maser module is the core technology differentiator — a room-temperature quantum-limited amplifier.

#### 1a. Maser Halbach Permanent Magnet Array

**Goal**: Generate a uniform 50 mT static field across the diamond volume.

- **Design**: 3D split-ring K=2 (dipolar) Halbach cylinder (`2×16` N52 `3×3×15 mm` bars, `r_mid = 20.51 mm`, `axial_gap = 5.04 mm` — validated in 3D `magpylib` to hit `49.96 mT` and cancel finite-length saddle curvature)
- **Geometry**: `38 mm` bore (`R_in = 19.01 mm`, houses 1.47 GHz resonator + shim liner), `32.4 g` magnet mass, `±0.5% Br` sorted (`98%` mase yield with `16 mW` Biot-Savart shims)
- **Isolation**: `54 mm ID` mu-metal shield (`1 mm` ASTM A753 Type 4, `61.2 dB` attenuation, `82.7 g`) to reject stray field from imaging magnet
- **Simulations**: 3D `magpylib` model (`halbach_3d.py`, `calibration/halbach_16seg_split_3d_50mt_ref.npz`)
- **CAD**: `cad/maser-halbach/` (`generate_halbach_jig.py` → split-ring `.scad` + segment table)
- **Status**: 🟡 In progress — 3D-validated reference maps, BOM, and OpenSCAD split-ring jig generated

#### 1b. Microwave Cavity

**Goal**: TE₀₁δ resonator at ~1.47 GHz with Q ≥ 10,000, optical access.

- **Material**: OFHC copper housing (`32 mm` OD fits `38 mm` Halbach bore) + TiO₂ (`Q₀ ≈ 11,281`) or SrTiO₃ (`V_m ≈ 0.30 cm³`), plus slotted `2 µm` Ag-on-PEEK shield option (`< 1 fT/√Hz` low-frequency eddy noise for direct NV readout)
- **Design**: Cylindrical, with `2.4 mm` optical port (532 nm) and SMA coupling ports
- **Q-boost**: Optional electronic feedback loop (Wang 2024 design)
- **CAD**: `cad/cavity/` (`generate_cavity_cad.py` → `cavity_1470mhz_*.scad`)
- **Status**: 🟡 In progress — EM-solved dimensions & OpenSCAD geometry generated

#### 1c. Optical Pump System

**Goal**: 532 nm CW laser delivering 2–4 W to the diamond face.

- **Laser**: Miniature DPSS 532 nm, fiber-coupled for probe integration
- **Thermal**: Heat sink for quantum defect (~60% of absorbed power)
- **Safety**: Fully enclosed in probe housing; interlock switches
- **BOM**: `bom/optical/bom.csv`
- **Status**: 🟡 In progress — BOM drafted

#### 1d. Active Shimming Electronics

**Goal**: 8-channel current driver for gradient shim coils on the maser Halbach.

- **MCU**: STM32H743 (or ESP32-S3) running LSQ / ONNX-exported CNN at < 1 ms
- **DAC**: 16-bit, 8-channel (`DAC8568`) + 8× bipolar `±1 A` drivers (`OPA548` + `INA240`)
- **Hall Array**: 16× `MLX90393` (`4×4` grid across active zone — matches twin finding that 4 sensors under-constrain 8 coils)
- **PCB**: `pcb/shimming-controller/` (`DESIGN.md`, `generate_schematic.py`, `.kicad_pro`)
- **BOM**: `bom/electronics/shimming_controller_bom.csv`
- **Firmware**: `firmware/shimming-controller/` (`platformio.ini`, `src/main.cpp` `1 kHz` ISR loop)
- **Status**: 🟡 In progress — BOM, design spec, SKiDL schematic, and PlatformIO firmware drafted

### 2. Single-Sided Imaging Magnet

**Goal**: Generate a ~45–50 mT sweet-spot field at 15–20 mm depth outside the probe surface.

- **Design**: Marble (2007) 3-block transverse ($B_0 \parallel x$) magnet **or** concentric NdFeB ring barrel (`ring_z_offsets_mm`). Note: a flat spiral surface RF coil produces $B_1 \parallel z$, so $B_1 \perp B_0$ excitation on axis requires a **transverse** ($B_0 \parallel x$) magnet (`nv_maser.physics.halbach_3d.MarbleMagnetConfig`: `45.1 mT @ 15 mm`, `947 g`, `|Bx|/|B| = 1.00`) or a butterfly/figure-8 RF coil.
- **Built-in gradient**: ~5-15 T/m provides depth encoding
- **Optimization**: Digital twin `single_sided_magnet.py` & `halbach_3d.py` (`magpylib`-validated)
- **Delivery**: Custom magnet assembly — 3D-printed alignment jig + commercial N52 magnets
- **Key challenge**: Magnetic isolation from maser Halbach (distance + `54 mm ID` mu-metal, `61.2 dB` attenuation)
- **CAD**: `cad/imaging-magnet/` (`generate_marble_jig.py` → `marble_3block_jig.scad`, `marble_blocks.csv`)
- **Status**: 🟡 In progress — Marble 3-block jig CAD & block schedule generated

### 3. Surface RF Coil & Receive Chain

**Goal**: Transmit RF excitation and receive NMR signals from tissue through probe surface.

- **Coil**: Flat spiral PCB coil, ~30 mm diameter, 5 turns (`B₁ ∥ z ⊥ B₀` with Marble magnet); optional `77 K` Cu-RRR6 / YBCO HTS cold-finger option
- **T/R switch**: PIN diode or MEMS switch (>60 dB isolation)
- **Up-conversion**: **Manley-Rowe GaAs varactor parametric up-converter (`MA46H200`, `G_MR ≤ +28.3 dB`)** replaces lossy passive input mixer (`-6.5 dB`)
- **LO source**: DDS or PLL locked to maser carrier frequency (`1.468 GHz`)
- **Optional cooling**: `200 K` Peltier or `77 K` LN₂ cryo-finger (`77 K` Cu-RRR6 + varactor reaches `T_sys = 81.7 K`)
- **PCB & BOM**: `pcb/rf-coil/` + `bom/electronics/rf_coil_bom.csv`
- **Status**: 🟡 In progress — SKiDL schematic, layout design, and BOM drafted

### 4. Lateral Gradient Coils

**Goal**: Planar gradient coils on the probe face for 2D in-plane spatial encoding.

- **Design**: 2-axis Marble-matched transverse gradient coils (`Gx` Maxwell-compensated `110/44 mm` concentric rings for `∂Bx/∂x`; `Gy` 4-quadrant butterfly for `∂Bx/∂y`) + optional `0.35 T` pulsed pre-polarization pancake coil bay
- **Gradient strength**: ≤ 50 mT/m per axis
- **Driver**: 3-channel current amplifier (~5A, ~50W per channel)
- **Location**: Integrated into imaging magnet face or behind RF coil
- **CAD**: `cad/gradient-coils/` (`generate_gradient_coils.py` → `planar_gradients.scad`)
- **Status**: 🟡 In progress — compensated transverse gradient CAD generated

### 5. Signal Chain & Readout

**Goal**: Digitize the maser-amplified NMR signal and stream to tablet.

- **Up-conversion**: `MA46H200` GaAs varactor parametric up-converter (`1.92 MHz → 1.47 GHz`, `+28 dB` ideal gain)
- **Maser output**: ~1.47 GHz, post-amplification (`SKYFR-001800` circulator + `TQP3M9037` LNA)
- **Down-conversion**: `ADE-25MH+` mixer to baseband (DC – 50 kHz)
- **ADC**: 16-bit, ≥ 200 kHz sampling (`ADS8860`)
- **Interface**: USB-C data stream to tablet
- **PCB & BOM**: `pcb/signal-chain/` + `bom/electronics/signal_chain_bom.csv`
- **Status**: 🟡 In progress — SKiDL schematic, parametric frequency plan, and BOM updated

### 6. NV Diamond

**Goal**: Source a CVD diamond with appropriate NV⁻ concentration.

- **Spec**: Type IIa CVD, [NV⁻] ~ 10 ppm (~1.76×10¹⁷/cm³), [N_s] < 50 ppm
- **Dimensions**: ~3×3×0.5 mm (thickness along cavity axis)
- **Suppliers**: Element Six, Applied Diamond, Sumitomo, Delaware Diamond Knives
- **Characterization**: ODMR linewidth → T₂*, PL intensity → NV concentration
- **Status**: 🔲 Not started — requires sourcing quotes

### 7. Probe Housing & Integration

**Goal**: Package all subsystems into a handheld ergonomic enclosure.

- **Material**: 3D-printed (SLA/MJF) or injection-molded polycarbonate
- **Thermal management**: Heat sinks for laser and maser, forced air if needed
- **Ergonomics**: Pistol-grip or transducer-style handle
- **Cable**: USB-C (power + data), possibly with separate power connector for gradient amps
- **CAD**: `cad/probe-housing/` (`generate_probe_housing.py` → `probe_housing.scad`)
- **Status**: 🟡 In progress — enclosure CAD scaffold generated; Phase 1 assembly procedure in `assembly/phase1-maser-assembly.md`

---

## Repository Structure

```
nv-maser-hardware/
├── README.md               This file
├── AGENTS.md               AI collaboration guide
├── docs/
│   ├── research/           Literature notes, supplier comparisons
│   └── plans/              Build plans, phase breakdown
├── pcb/                    KiCad projects
│   ├── shimming-controller/
│   ├── rf-coil/            Surface coil PCB
│   └── signal-chain/       Readout electronics
├── cad/                    FreeCAD / Fusion 360 / STEP files
│   ├── maser-halbach/      Maser module Halbach array
│   ├── imaging-magnet/     Single-sided sweet-spot magnet
│   ├── cavity/             Microwave cavity
│   ├── gradient-coils/     Planar lateral gradient coils
│   └── probe-housing/      Handheld enclosure
├── firmware/               MCU firmware (C/C++, PlatformIO)
│   └── shimming-controller/
├── bom/                    Bills of materials (CSV/spreadsheet)
│   ├── optical/
│   ├── electronics/
│   └── mechanical/
├── assembly/               Assembly instructions, photos
└── calibration/            Measured data fed back to digital twin
```

---

## Interface with Digital Twin

The two repos communicate through well-defined interfaces:

| Direction | What | Format |
|---|---|---|
| **Twin → Hardware** | Target specs (field, Q, thermal) | Documented in this README |
| **Twin → Hardware** | Trained controller weights | ONNX file (`checkpoints/model.onnx`) |
| **Twin → Hardware** | Coil geometry parameters | `config/default.yaml` → coil section |
| **Hardware → Twin** | Measured B₀ field maps | `.npz` arrays in `calibration/` |
| **Hardware → Twin** | Measured cavity Q, NV T₂* | Updated `config/` YAML overrides |
| **Hardware → Twin** | Calibration data | Feeds `nv-maser-twin` re-training |

When hardware measurements are available, the digital twin can be re-trained on real data instead of synthetic physics — closing the simulation-reality gap.

---

## Build Phases (Revised for Handheld Probe)

| Phase | Scope | Deliverable | Dependencies |
|---|---|---|---|
| **Phase 0: Research & Simulation** | Literature, sweet-spot magnet optimization in digital twin | Validated magnet design, SNR predictions | None |
| **Phase 1: Maser Module** | Build NV maser (Halbach + cavity + diamond + laser + shims) | Working maser oscillation at 1.47 GHz | Phase 0 |
| **Phase 2: Single-Sided Magnet** | Design barrel array, order NdFeB, 3D-print jig, assemble, field-map | Measured sweet-spot at target depth | Phase 0 |
| **Phase 3: Surface Coil & Receive** | PCB coil, T/R switch, up-conversion mixer, maser integration | NMR signal detected from water phantom | Phases 1, 2 |
| **Phase 4: First Depth Profile** | Combine all, acquire from layered phantom | 1D T2 depth profile on screen | Phase 3 |
| **Phase 5: Lateral Gradients** | Planar gradient coils, pulse sequencer | 2D encoded raw k-space data | Phase 4 |
| **Phase 6: Reconstruction** | NUFFT + compressed sensing on tablet app | First 2D image displayed | Phases 4, 5 |
| **Phase 7: Probe Integration** | 3D-printed housing, cable, thermal management | Handheld prototype | Phase 6 |
| **Phase 8: Phantom Validation** | Tissue-mimicking phantoms, SNR/resolution measurements | Validated performance metrics | Phase 7 |
| **Phase 9: Tissue Imaging** | Ex vivo tissue, then in vivo (forearm skin) | First human tissue image | Phase 8 |

---

## Getting Started

```bash
# Clone
git clone https://github.com/eric-rolph/nv-maser-hardware.git
cd nv-maser-hardware

# Initialize git
git init  # if starting fresh locally
```

### Prerequisites

- [KiCad 8+](https://www.kicad.org/) — PCB design
- [FreeCAD](https://www.freecadweb.org/) or Fusion 360 — mechanical CAD
- [PlatformIO](https://platformio.org/) — firmware build system
- [Python 3.10+](https://python.org/) — scripting, data analysis

---

## References

### Source Papers (shared with digital twin)
- **Breeze et al.** (2018), Nature 555, 493 — First room-temperature maser with NV diamond
- **Kollarics et al.** (2024), Science Advances, PMC11135399 — NV spin T₁ characterization
- **Wang et al.** (2024), Advanced Science, PMC11425272 — Electronic Q-boosting, noise temperature
- **Long et al.** (2025), Communications Engineering, PMC12241473 — Pulsed pump masing
- **Kersten et al.** (2026), Nature Physics, PMC12811124 — Spectral dynamics, dipolar refilling

### Hardware References
- **Jin et al.** (2015), Nat. Commun. 6, 8251 — NV maser concept and diamond cavity QED
- **Halbach** (1980), NIM 169 — Halbach permanent magnet arrays
- Various application notes for DAC/ADC selection (TI, Analog Devices)

### Single-Sided NMR/MRI References
- **Blümich et al.** (2008), Progress in NMR Spectroscopy 52, 197 — NMR-MOUSE review
- **Casanova et al.** (2011), Single-Sided NMR (Springer) — Comprehensive textbook
- **Marble et al.** (2007), J. Magn. Reson. 186, 100 — Optimized single-sided magnet for NMR
- **Cooley et al.** (2021), Sci. Adv. 7, eabf8467 — Portable single-sided MRI
- **Prado** (2003), J. Magn. Reson. 166, 228 — Sweet-spot magnet design

---

## License

MIT
