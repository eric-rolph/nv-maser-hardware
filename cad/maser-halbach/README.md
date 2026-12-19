# Maser Halbach Array CAD

Parametric K=2 dipolar Halbach assembly jigs matching `nv-maser-twin`'s
`HalbachConfig` (`R_in = 7.0 mm`, `R_out = 15.0 mm`, `±0.02 mm` precision pocket
clearance) and `scripts/halbach_tolerance_study.py`:

- **16-segment jig** (`halbach_16seg_jig.scad`, `halbach_16seg_segments.csv`):
  Minimum viable precision segment count (`61.5%` mase yield after 1 static shim).
- **24-segment jig** (`halbach_24seg_jig.scad`, `halbach_24seg_segments.csv`):
  Higher-margin build (`82.0%` mase yield after 1 static shim).

## Regenerate & Export STL

```bash
python generate_halbach_jig.py
openscad -o halbach_16seg_jig.stl halbach_16seg_jig.scad
```

Check `halbach_*_segments.csv` column `magnetization_theta_deg` ($\theta_i = 2\phi_i$)
for each magnet's dipole orientation prior to bonding.
