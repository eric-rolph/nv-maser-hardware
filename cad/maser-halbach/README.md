# Maser Halbach Array CAD (`50.0 mT` 3D Split-Ring)

Parametric K=2 dipolar split-ring Halbach assembly jigs validated in 3D via
`nv-maser-twin` (`nv_maser.physics.halbach_3d` / `magpylib`):

- **Why split-ring at `R_in ≈ 19 mm`?**
  An earlier 2D estimate (`R_in = 7 mm`, `R_out = 15 mm`) produces `243–1040 mT`
  in 3D (far off the `50 mT` / `1.47 GHz` NV point) and has too small a bore for
  a `1.47 GHz` resonator. Opening the ring to `r_mid = 20.51 mm` (`38 mm` bore)
  and splitting into two axial rings (`gap = 5.04 mm`) cancels finite-length
  midplane curvature, delivering **`49.96 mT`** at **`3.63 µT` ideal std**
  (and **`98.0%` mase yield** at precision tolerances with `16 mW` Biot-Savart shims).
- **16×2-segment jig** (`halbach_16seg_jig.scad`, `halbach_16seg_segments.csv`):
  `32` N52 `3×3×15 mm` bars (`32.4 g` total magnet mass), `54 mm` outer jig OD
  (fits inside `54 mm ID` mu-metal shield can).
- **24×2-segment jig** (`halbach_24seg_jig.scad`, `halbach_24seg_segments.csv`):
  `48` N52 `2×3×15 mm` bars (`r_mid = 20.54 mm`, `gap = 5.05 mm`).

## Regenerate & Export STL

```bash
python generate_halbach_jig.py
openscad -o halbach_16seg_jig.stl halbach_16seg_jig.scad
```

Check `halbach_*_segments.csv` (`ring`, `center_z_mm`, `magnetization_theta_deg`)
for exact orientation ($\theta_i = 2\phi_i$) of both top and bottom rings prior
to bonding.
