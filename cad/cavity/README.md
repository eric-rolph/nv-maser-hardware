# 1.47 GHz Dielectric TE₀₁δ Microwave Cavity CAD

Parametric OFHC copper + dielectric resonator designs solved by
`nv_maser.physics.cavity_geometry` to hit **1.4700 GHz** inside the **38 mm**
clear bore of the 50 mT split-ring Halbach (`cad/maser-halbach/`):

| Variant | Dielectric / Shield | `r_diel` / `h_diel` | `V_mode` | `Q₀` / `Q_L` | `R_th` | Masing Threshold (`[NV⁻]`) |
|---|---|---|---|---|---|---|
| `cavity_1470mhz_tio2.scad` | TiO₂ rutile (`ε_r=85`) / OFHC Cu | `13.30 mm` / `16.0 mm` | `1.48 cm³` | `11,281` / `7,521` | `3.1 °C/W` | `≥ 3 ppm` (`C=3.58` at 3 ppm, `11.87` at 10 ppm) |
| `cavity_1470mhz_srtio3.scad` | SrTiO₃ (`ε_r=300`) / OFHC Cu | `6.885 mm` / `10.0 mm` | `0.30 cm³` | `3,302` / `2,201` | `3.1 °C/W` | `≥ 3 ppm` (`C=5.22` at 3 ppm, `17.33` at 10 ppm) |
| `cavity_1470mhz_srtio3_slotted_ag.scad` | SrTiO₃ / slotted `2 µm` Ag-on-PEEK | `6.885 mm` / `10.0 mm` | `0.30 cm³` | `~3,100` / `~2,050` | `3.1 °C/W` | Suppresses `< 200 kHz` eddy Nyquist floor `< 1 fT/√Hz` for coil-free NV readout (`nv_maser.physics.direct_nv_readout`) |

All housings share `30.0 mm` ID / `32.0 mm` OD envelopes, `2.4 mm` 532 nm
optical ports (`≥ 2 mm` constraint), and dual SMA inductive coupling ports.
