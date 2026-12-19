# 1.47 GHz Dielectric TE₀₁δ Microwave Cavity CAD

Parametric OFHC copper + dielectric resonator designs solved by
`nv_maser.physics.cavity_geometry` with rigorous PEC shielded BCs
($E_{\phi}(b)=0$, $E_{\phi}(\pm H/2)=0$ → $\sinh$ axial tail) to hit
**1.4700 GHz** inside the **38 mm** clear bore of the 50 mT split-ring
Halbach (`cad/maser-halbach/`, $R_{\text{in}} = 19.01$ mm):

| Variant | Dielectric / Shield | `r_diel` / `h_diel` | $R_{\text{shield}}$ / OD | $V_{\text{mode}}$ | $Q_0$ / $Q_L$ | $R_{\text{th}}$ | Notes |
|---|---|---|---|---|---|---|---|
| `cavity_1470mhz_tio2.scad` | TiO₂ rutile ($\epsilon_r=85$, $\tan\delta=5e-5$) / OFHC Cu | $15.45$ mm / $16.0$ mm | $16.5$ mm / $35.0$ mm (fits 38 mm bore, 1.5 mm clearance) | $1.96$ cm³ | $6,947$ / $4,632$ | $3.1$ °C/W | Corrected shielded frequency is $1.459$ GHz (within 11 MHz) — requires $R_{\text{sh}}=16.5$ mm to reach 1.47 GHz for eps=85 |
| `cavity_1470mhz_tio2_r15_legacy.scad` | TiO₂ / OFHC Cu R15 small shield (legacy) | $14.50$ mm / $16.0$ mm | $15.0$ mm / $32.0$ mm | $1.57$ cm³ | $6,652$ / $4,435$ | $3.1$ °C/W | Shows frequency shift $2.26 → 1.548$ GHz when shield correction applied — proves 15 mm shield cannot host TiO2 at 1.47 GHz |
| `cavity_1470mhz_srtio3.scad` | SrTiO₃ ($\epsilon_r=300$, $\tan\delta=3e-4$) | $6.885$ mm / $10.0$ mm | $15.0$ mm / $32.0$ mm | $0.32$ cm³ | $3,175$ / $2,117$ | $3.1$ °C/W | Compact high-epsilon solution with native $C=5.54$ at 10 ppm and $3–10$ ppm masing threshold ($C=3.58–17.33$); ideal for direct NV readout |
| `cavity_1470mhz_srtio3_slotted_ag.scad` | SrTiO₃ / slotted $2 µm$ Ag-on-PEEK low-eddy shield | $6.885$ mm / $10.0$ mm | $15.0$ mm / $32.0$ mm | $0.32$ cm³ | $~3,100$ / $~2,050$ | $3.1$ °C/W | Suppresses $< 200$ kHz Johnson eddy floor to $~21$ fT/√Hz (vs $467$ fT solid Cu) for coil-free baseband FM / Floquet NV readout ($1.4–2.1$ fT/√Hz, crossover $448$ kHz FM / $2.13$ MHz Floquet) |

All housings share $24.0$ mm internal height ($+2.0$ mm endcaps), $2.4$ mm 532 nm
optical ports ($\ge 2$ mm constraint), and dual SMA inductive coupling ports.
