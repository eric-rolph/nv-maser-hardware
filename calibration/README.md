# Calibration Field Maps

> [!WARNING]
> **Note of 2026-12-29: this page describes a concept that has been retired.** Its numbers are superseded by the vendored design basis, [`spec/design_basis.yaml`](../spec/design_basis.yaml). The four reference maps it lists were maps of the retired magnets and have been removed, because they would mislead a first measurement; no reference map exists for the magnets of the design basis yet. It is kept as history until its owner package rewrites or replaces it.

<!-- hwcheck: history from here -->

This directory holds reference and measured magnetic field maps in the canonical
`.npz` `FieldMap` format specified in [`FORMAT.md`](FORMAT.md).

## Simulation Baselines (from `nv-maser-twin`)

| File | Description | Active Radius | Unshimmed Uniformity (p-p) | Notes |
|---|---|---|---|---|
| `halbach_16seg_split_3d_50mt_ref.npz` | **3D `magpylib` split-ring 2×16 N52 (`r_mid=20.51 mm, gap=5.04 mm`, seed 42)** | 3.0 mm | 1646.4 ppm (`49.94 mT`) | **Primary 3D build target** (`98.0%` mase yield with 3D Biot-Savart shims) |
| `ideal_b0_50mt_ref.npz` | Ideal uniform 50 mT reference (`python -m nv_maser fieldmap`) | 3.0 mm | 0.0 ppm | Commissioning reference baseline |
| `halbach_16seg_precision_ref.npz` | 2D multipole 16-segment K=2 Halbach (`0.5% Br / 0.5° / 0.02 mm`, seed 42) | 3.0 mm | 3356.0 ppm | 2D multipole model (`61.5%` mase yield after 1 static shim) |
| `halbach_24seg_precision_ref.npz` | 2D multipole 24-segment K=2 Halbach (`0.5% Br / 0.5° / 0.02 mm`, seed 42) | 3.0 mm | 2740.1 ppm | 2D multipole model (`82.0%` mase yield after 1 static shim) |

## Comparing Hardware Measurements Against Simulation

Once the physical Halbach array is assembled and mapped with a 3-axis Hall probe
(save per `FORMAT.md` as `halbach_phase1_YYYYMMDD.npz`):

```python
from nv_maser.calibration import compare_maps, load_field_map, uniformity_ppm

measured = load_field_map("calibration/halbach_phase1_YYYYMMDD.npz")
sim_ref = load_field_map("calibration/halbach_16seg_precision_ref.npz")

print(f"Measured uniformity: {uniformity_ppm(measured):.1f} ppm")
diff = compare_maps(measured, sim_ref)
print(f"RMS residual vs twin: {diff.rms_residual_ppm:.1f} ppm, r={diff.correlation:.4f}")
```

To re-train or evaluate the digital twin directly on the measured magnet:

```yaml
# override.yaml in nv-maser-twin
calibration:
  reference_map_path: ../nv-maser-hardware/calibration/halbach_phase1_YYYYMMDD.npz
```
