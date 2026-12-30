# Phase 0 & Phase 1 Build Plan — NV Maser Module

> [!WARNING]
> **Note of 2026-12-29: this page describes a concept that has been retired. Read this first.**
>
> - **This is a research design, not a medical device.** Nothing has been built or measured. No part of it may touch a person before the gate of the design basis has been met and recorded.
> - **The maser is not in the head and gives no imaging benefit.** The design is now three units: a head that images with a conventional receiver, a base unit, and a maser research module in its own chassis that stands apart from the head and is not in the imaging path. The maser that this page puts into the probe could not have worked at its operating point.
> - **The numbers below are superseded by the vendored design basis**, [`spec/design_basis.yaml`](../../spec/design_basis.yaml): operating point, magnets, laser, targets, masses and every hazard figure. Do not order, build or judge a risk from this page. The hazards themselves remain: strong magnets, radio-frequency power, and two Class 4 laser sources in the maser module.
> - **The drawings, boards, firmware and parts lists of the retired concept have been removed.** New ones return in later packages, unit by unit; each folder names the package that owns it. Until then the repository holds the verification gate ([docs/VERIFICATION.md](../VERIFICATION.md)), the design basis, the interfaces between the units and the rules for parts lists.
>
> Everything below this note is kept as history until the page is rewritten for the three-unit design. Links below may point to files that were removed. The build stages of the design basis (the head first, the maser module after it, each behind its own tests) replace the phases of this plan.

<!-- hwcheck: history from here -->

> Grounded in `nv-maser-twin` simulation constraints (`config/default.yaml`,
> `scripts/halbach_tolerance_study.py`, and `phase1_validator.py`).

---

## Phase 0: Component Research, Magnet Tolerance Lock & Electronics Prep

### Key Simulation-Derived Decisions (Non-Negotiable Constraints)

1. **3D Split-Ring Halbach (`R_in = 19.0 mm`, `2×16` N52 bars) — NOT `R_in = 7 mm`**
   - 3D `magpylib` verification (`nv_maser.physics.halbach_3d`) caught that an
     infinite-2D `R_in = 7 mm, R_out = 15 mm` N52 cylinder actually produces
     `243–1040 mT` in 3D (nowhere near `50 mT` / `1.47 GHz`), and a single finite
     30 mm ring suffers `214 µT` midplane saddle curvature.
   - **Verified 3D geometry**: Two `16`-segment rings of `3×3×15 mm` N52 bars at
     `r_mid = 20.51 mm` (`38 mm` bore, fitting the `1.47 GHz` dielectric cavity
     and shim liner) separated by an `axial_gap = 5.04 mm` produce **`49.96 mT`**
     with **`3.63 µT` ideal std** (`32.4 g` magnet mass).
   - Across 50 3D Monte Carlo builds with real `30-turn` Biot-Savart coils (`R = 0.32 Ω`,
     `L = 11.7 µH`, `16 mW` typical dissipation), **precision sorting (`±0.5% Br`,
     `±0.5°`, `±0.02 mm`) achieves `98.0%` mase yield** (`6.80 µT` median std vs
     `11.36 µT` limit), whereas standard (`1%`) drops to `36.0%`.
   - **Action**: Grade-sort commercial `3×3×15 mm` N52 segments to `±0.5%`
     remanence before bonding into the `cad/maser-halbach/` split-ring jig.

2. **Hall Sensor Density = 16 Sensors (4×4 grid), NOT 4 Sensors (2×2)**
   - Closed-loop simulation in `nv-maser-twin` shows 4 Hall sensors only constrain
     4 spatial degrees of freedom (DC, X, Y, XY), degrading 8-harmonic shimming.
     Moving to **16 sensors (`4×4` array)** with `100 nT` noise + RBF field
     reconstruction maintains **`97.0%` closed-loop masing** against thermal drift,
     50 Hz mains hum, transient spikes, and shielded stray fields.
   - **Action**: Populate a `4×4` array of Hall sensors (`MLX90393`) in `pcb/shimming-controller/`.

3. **61 dB Passive Shielding + Separation**
   - A `1.0 mm` ASTM A753 Type 4 mu-metal shell (`inner_radius = 27 mm`, `54 mm ID`,
     `82.7 g`) enclosing the split-ring Halbach (`nv_maser.physics.shielding`)
     attenuates stray fringe fields from the handheld imaging magnet by `61.2 dB`
     (`30 mT → 26 µT`), well inside the `0.354 mT/A` Biot-Savart shim authority.

### Phase 0 Exit Criteria

- [x] Export simulation reference `.npz` maps (`calibration/`).
- [x] Draft BOMs for shimming electronics, optics, and Halbach/cavity mechanics (`bom/`).
- [x] Author shimming controller SKiDL schematic-as-code & layout spec (`pcb/shimming-controller/`).
- [x] Create parameterized 16/24-segment Halbach assembly jig CAD (`cad/maser-halbach/`).
- [ ] Request CVD `[NV⁻] ~10 ppm` diamond quotes and OFHC copper CNC quotes.
- [ ] Grade-sort N52 magnet lot and measure baseline Hall probe map.

---

## Phase 1: Maser Module Assembly & First Oscillation (`1.47 GHz`)

### Step-by-Step Integration Order

1. **Halbach Array Assembly (`cad/maser-halbach/`)**
   - Print/machine the 16-segment (or 24-segment) assembly jig (`R_in = 7.0 mm`, `R_out = 15.0 mm`).
   - Verify individual segment dipole vector + remanence (`±0.5%`), bond step-by-step
     using non-magnetic alignment pins (Loctite EA 9462 / epoxy, wear eye/pinch PPE).
   - Map bore `B_z(x, y)` on a `32×32` or `64×64` grid (`±5 mm`) and save per
     `calibration/FORMAT.md` as `calibration/halbach_phase1_YYYYMMDD.npz`.
   - Validate in `nv-maser-twin` (`compare_maps`, `calibration.reference_map_path`).

2. **8-Channel Shim Coils & Controller (`pcb/shimming-controller/`)**
   - Wind or flex-etch the 8 spatial-harmonic shim coils (`X, Y, X²-Y², XY, Z2, X3, Y3, XY(X²-Y²)`)
     matching `CoilConfig` (`R_coil ≈ 6.0 mm`, `L ≈ 100 µH`, `R ≈ 5 Ω`, `±1 A` max).
   - Bring up `shimming-controller` PCB (`DAC8568` + `OPA548`/bipolar current drivers + MCU).
   - Run closed-loop static shim via `nv-maser-twin` least-squares / ONNX controller;
     verify shimmed uniformity `< 100 ppm` (or `< 227 ppm` std) via Hall map.

3. **TE₀₁₁ Microwave Cavity (`cad/cavity/`)**
   - Machine OFHC copper cylinder (`f_0 ≈ 1.47 GHz`, `Q_0 ≥ 10,000`), add 532 nm optical
     port (`≥ 2 mm` bore) and adjustable SMA inductive coupling loop (`β ≈ 0.5`).
   - Verify unloaded/loaded `Q` and center frequency on a VNA (`S11` dip at `1.47 ± 0.05 GHz`).

4. **Optical Pump & Diamond Integration (`bom/optical/`)**
   - Mount `3×3×0.5 mm` CVD NV⁻ diamond (`~10 ppm`) at the cavity magnetic antinode
     (high thermal conductivity sapphire/diamond mount to copper heat sink; keep `T < 400 K`).
   - Enclose 532 nm `2–4 W` CW pump path with Class-4 interlock switch.
   - Verify ODMR `ν₋ = D − γ_e B₀ ≈ 1.47 GHz` at `50 mT`, then step pump power toward
     threshold (`Q_m ≤ Q_L`, `C > 1` per `nv_maser.physics.phase1_validator`).

### Phase 1 Acceptance Gate (Matches `nv-maser-twin` `phase1_validator.py`)

- Cavity center frequency: `1.47 GHz ± 50 MHz`
- Loaded quality factor: `Q_L ≥ 10,000` (with optional electronic Q-boost loop per Wang 2024)
- Shimmed active-zone field std: `≤ 11.4 µT` (`< 227 ppm` of 50 mT; target `< 100 ppm`)
- Detectable stimulated emission peak on spectrum analyzer (`≥ -100 dBm`, twin predicts `≈ -69.5 dBm` CW)
