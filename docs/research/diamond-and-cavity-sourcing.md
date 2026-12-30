# Phase 0 Research — NV Diamond, Cavity & Magnet Sourcing

> [!WARNING]
> **Note of 2026-12-29: this page describes a concept that has been retired.** Its numbers are superseded by the vendored design basis, [`spec/design_basis.yaml`](../../spec/design_basis.yaml). The diamond, the resonator and the magnet of the design basis are different parts; their sourcing notes will be written under `docs/sourcing/`. It is kept as history until its owner package rewrites or replaces it.

<!-- hwcheck: history from here -->

> Trade notes aligned with `nv-maser-twin/docs/research/four_papers_analysis.md`
> and `nv-maser-twin/scripts/halbach_tolerance_study.py`.

---

## 1. NV⁻ Diamond Gain Medium

| Parameter | Target Spec | Literature Basis | Notes |
|---|---|---|---|
| Material | Single-crystal Type IIa CVD | Breeze 2018, Kersten 2026 | Low P1 nitrogen (`[N_s] < 50 ppm`) needed to preserve `T2* ≥ 1 µs` |
| `[NV⁻]` concentration | `~5–12 ppm` (`~0.9–2.1×10¹⁸ / cm³`; twin baseline `0.6–10 ppm`) | Kollarics 2024 (`12 ppm`), Kersten 2026 (`10 ppm`) | Higher `[NV⁻]` lowers `Q_m` linearly, but excess `[N_s]` degrades `T2*` and raises optical OD |
| Orientation | `{100}` or `{111}` face | Kollarics 2024 | `{111}` plate allows aligning `B₀` along one `[111]` axis directly (`25%` resonant spins) |
| Dimensions | `3.0 × 3.0 × 0.5 mm` (`V ≈ 4.5 mm³`) | `NVConfig.diamond_thickness_mm = 0.5` | Fits inside `7 mm` Halbach / `12 mm` cavity bore; `0.5 mm` keeps single-pass 532 nm Beer-Lambert absorption reasonable |
| Target `T₂*` | `≥ 1.0 µs` (`Γ_h ≤ 318 kHz`) | `NVConfig.t2_star_us = 1.0` | Verify via pulsed/CW ODMR linewidth prior to cavity assembly |

### Prospective Suppliers (RFQ Candidates)
- **Element Six** (DNV-B1 / DNV-B14 series — commercial quantum-grade `[NV]` CVD plates; DNV-B14 is ~3.8–4.5 ppm NV).
- **Applied Diamond Inc.** (custom Type IIa CVD plates, electron-irradiated + annealed to target `[NV⁻]`).
- **Delaware Diamond Knives (DDK)** / **Sumitomo Electric** (HPHT/CVD single-crystal substrates; custom laser dicing & polishing).

---

## 2. Microwave Resonator (1.47 GHz TE₀₁₁ / TE₀₁δ)

| Option | Pros | Cons | Target Q₀ |
|---|---|---|---|
| **OFHC Copper TE₀₁₁** | Easy CNC machining, great heat sinking for `2–4 W` pump, inexpensive (`~$150`) | Large mode volume (`~140 mm` bore at 1.47 GHz without dielectric loading!) | `~10,000–20,000` |
| **Sapphire-loaded Copper (`Al₂O₃`, ε_r ≈ 9.4)** | Shrinks diameter to `~45–55 mm`, higher filling factor `η` | Dielectric ring procurement + thermal contact | `~20,000–50,000` |
| **SrTiO₃-loaded (`ε_r ≈ 300`, Long 2025)** | Ultra-compact (`~12–15 mm` fits directly in mini Halbach!) | Higher dielectric loss tangent at 1.5 GHz (`Q₀ ~ 1,000–3,000` → requires **electronic Q-boosting** per Wang 2024) | `~1,000` raw → `10⁵` Q-boosted |

**Design takeaway**: An unloaded air-filled copper TE₀₁₁ cavity at 1.47 GHz is far larger than a 14 mm Halbach bore (`λ/2 ≈ 102 mm`). Either:
1. Build a **split-ring / loop-gap / re-entrant copper resonator** or **high-ε_r dielectric resonator (`SrTiO₃` / `TiO₂` / `BaTiO₃`-ceramic)** inside the `14 mm` Halbach bore + Wang 2024 active Q-boost loop (`q_boost_gain ≈ 0.9–0.98`), **or**
2. Increase the Halbach bore to accommodate a sapphire dielectric resonator (`~35–45 mm` bore) on the benchtop Phase 1 prototype before miniaturizing for the handheld probe.

---

## 3. Permanent Magnet Halbach Segments

- **Grade**: N52 NdFeB (`B_r ≈ 1.40–1.45 T`, tempco `-0.12%/°C`).
- **Sorting protocol**: Measure relative flux of every magnet block/arc in a repeatable fixture (`±0.5%` binning); reject outliers to achieve precision-tier variance (`br_tolerance_pct = 0.5`).
- **Thermal caution**: Standard N52 max operating temp is `80 °C` (`353 K`). Keep magnet array thermally decoupled from the laser heat sink (`N52SH` / `N48H` is a safer fallback if magnet housing exceeds `60 °C`).
