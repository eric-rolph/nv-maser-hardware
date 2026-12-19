# Phase 1 Assembly & Commissioning Procedure

Step-by-step hardware assembly and validation procedure linking `nv-maser-hardware`
to `nv-maser-twin` verification gates.

---

## 1. Magnet Sorting & 50.0 mT Split-Ring Halbach Assembly
1. **PPE & Tools**: Wear impact eye protection and use non-magnetic brass/titanium
   tweezers. Keep ferromagnetic tools ≥ 0.5 m clear of N52 magnets.
2. **Grade-sort N52 `3×3×15 mm` bars** (lot of 45): Measure axial dipole flux at a
   fixed 10 mm jig fixture; select 32 bars within **±0.5% remanence** (`98%`
   predicted mase yield vs `36%` unsorted).
3. **Assemble 2×16 split-ring jig (`cad/maser-halbach/halbach_16seg_jig.scad`)**:
   - Insert bottom ring (`center_z = -10.02 mm`) then top ring (`+10.02 mm`),
     aligning each bar's magnetization vector strictly to `magnetization_theta_deg`
     in `halbach_16seg_segments.csv` ($\theta_i = 2\phi_i$).
   - Bond with Loctite EA-9462; cure 24 h.
4. **Baseline Field Map**: Scan `B_z(x, y)` at `z = 0` over `±5 mm` (`32×32` or
   `64×64` grid), export per `calibration/FORMAT.md` as
   `calibration/halbach_phase1_YYYYMMDD.npz`, and compare in `nv-maser-twin`
   against `calibration/halbach_16seg_split_3d_50mt_ref.npz`.

## 2. 8-Channel Shim Liner & 1.47 GHz Dielectric Cavity Integration
1. Wind 8 × 30-turn `30 AWG` circular shim coils (`D = 10 mm`, `R ≈ 0.32 Ω`) onto
   the `r = 15.5 mm` bore liner (`nv_maser.physics.halbach_3d.BiotSavartShimConfig`).
2. Assemble `TiO₂` (or `SrTiO₃`) dielectric resonator inside the `30 mm` ID OFHC
   copper housing (`cad/cavity/`) with sapphire diamond carrier (`3×3×0.5 mm`,
   `[NV⁻] ≈ 3–10 ppm`) and adjustable SMA coupling loop (`β ≈ 0.5`).
3. Measure `S11` on a VNA and adjust cavity gap/tuner to `1.470 GHz ± 5 MHz`,
   verifying `Q₀ ≥ 10,000` (`TiO₂`) or Q-boost loop (`SrTiO₃`).
4. Enclose the completed assembly inside the `54 mm ID` mu-metal shield can
   (`61.2 dB` stray-field attenuation).

## 3. Closed-Loop Shimming Commissioning & First Masing
1. Connect `pcb/shimming-controller/` + `4×4` Hall sensor carrier (`16` channels).
2. Verify active-zone field std drops below **`11.36 µT` (`< 227 ppm` of 50 mT)**.
3. **Class-4 Laser Safety Check**: Confirm enclosure interlock switch opens the
   `532 nm` (`2–4 W`) DPSS beam shutter before enabling laser power; put on OD7+
   goggles.
4. Sweep 532 nm pump power from `0.1 W → 2.0 W` while monitoring the cavity SMA
   port on a spectrum analyzer centered at `1.470 GHz`; confirm threshold onset
   (`Q_m < Q_L`, `C > 1`, `P_out ≥ -100 dBm`).

## 4. Breakthrough Bench Verification Protocol (ADR-034)
1. **Manley-Rowe Varactor Up-Converter (`pcb/signal-chain/`)**:
   - Inject a `-110 dBm`, `1.92 MHz` test tone into `NMR_2MHZ_IN` with `1.468 GHz`
     LO pump driving `MA46H200`; verify positive upper-sideband conversion gain
     (`> +15 dB` net, vs `-6.5 dB` passive DBM) and noise temperature `< 30 K`.
2. **Pulsed Superradiance & Dipolar Refilling**:
   - Drive the `10 ppm` `TiO₂` cavity with `200 µs` pulsed `532 nm` pump (`20 Hz`),
     recording transient `1.470 GHz` burst peaks and `~11.6 µs` dipolar recovery.
3. **3D Marble + Compensated Gradient Phantom Imaging**:
   - Pair `cad/imaging-magnet/marble_3block_jig.scad` (`B₀ ∥ x`) with the
     Maxwell-compensated `Gx/Gy` plate (`cad/gradient-coils/planar_gradients.scad`),
     `64`-echo CPMG matched filtering, and optional `0.35 T` pulsed pre-polarization;
     verify FISTA-TV / Unrolled MoDL removes off-resonance & gradient distortion on
     a `15 mm`-deep CuSO₄/agar hemorrhage phantom.
4. **Low-Eddy Direct NV Readout (`cad/cavity/cavity_1470mhz_srtio3_slotted_ag.scad`)**:
   - Swap to the slotted / `2 µm` Ag shield and Finemet flux concentrator at
     `B_readout = 2 mT` (`85 kHz`) to test coil-free baseband FM readout (`< 5 fT/√Hz`).
