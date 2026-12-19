# Phase 0 & Phase 1 Build Plan — NV Maser Module

> Grounded in `nv-maser-twin` simulation constraints (`config/default.yaml`,
> `scripts/halbach_tolerance_study.py`, and `phase1_validator.py`).

---

## Phase 0: Component Research, Magnet Tolerance Lock & Electronics Prep

### Key Simulation-Derived Decisions (Non-Negotiable Constraints)

1. **Halbach Segment Count = 16 or 24 (NOT 8)**
   - `nv-maser-twin/scripts/halbach_tolerance_study.py` (200 realizations per tier,
     static LSQ shim within `±1 A`, target std `≤ 11.36 µT` / `227 ppm` of 50 mT) proves:
     - **8 segments**: `1.5%` mase yield even at precision tolerances — **rejected**.
     - **16 segments** (precision: `±0.5% Br`, `±0.5°`, `±0.02 mm`): **`61.5%` yield** (median residual `10.21 µT`).
     - **24 segments** (precision): **`82.0%` yield** (median residual `8.34 µT`).
   - **Action**: Grade-sort commercial N52 NdFeB segments using a Helmholtz coil + Gaussmeter
     to select within `±0.5%` remanence before epoxy bonding into the CNC/SLA jig.

2. **Hall Sensor Density = 16 Sensors (4×4 grid), NOT 4 Sensors (2×2)**
   - Closed-loop simulation in `nv-maser-twin` shows 4 Hall sensors only constrain
     4 spatial degrees of freedom (DC, X, Y, XY), degrading 8-harmonic shimming from
     `~3330 µT` to `~4081 µT`. Moving to **16 sensors (`4×4` array)** recovers full-grid
     oracle shimming fidelity.
   - **Action**: Populate a `4×4` array of 3-axis/Z-axis Hall sensors (`MLX90393` or
     analog Hall + 16-ch ADC) around the diamond active zone in `pcb/shimming-controller/`.

3. **50 dB Passive Shielding + Separation**
   - A `1.0 mm` ASTM A753 Type 4 mu-metal shell (`inner_radius = 15 mm`) around the
     maser module (`nv_maser.physics.shielding`) attenuates stray fringe fields from the
     handheld imaging magnet by `~50 dB` (`~30 mT → < 100 µT`), keeping residual error
     well inside the `±1 A` active shim authority.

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
