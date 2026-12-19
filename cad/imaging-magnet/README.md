# Single-Sided Imaging Magnet CAD (Marble 2007 Transverse Array)

`generate_marble_jig.py` generates `marble_3block_jig.scad` and `marble_blocks.csv`
matching `nv_maser.physics.halbach_3d.MarbleMagnetConfig`:

- **Why transverse ($B_0 \parallel x$)?** Vector reciprocity verification in
  `nv_maser.physics.snr_calculator` proves a flat spiral surface coil ($B_1 \parallel z$)
  has **zero** on-axis NMR sensitivity inside an axial barrel ($B_0 \parallel z$).
  The Marble 3-block geometry aligns $B_0$ parallel to the skin ($|B_x|/|B| = 1.0000$),
  giving `74.05 µT/A` orthogonal coupling at `15 mm` depth.
- **Specs**: `45.12 mT @ 15 mm` sweet spot, `5,270 ppm` over a `6 mm` sphere,
  `947 g` N52 NdFeB (`85.7 × 71.5 × 42.9 mm` jig envelope).
