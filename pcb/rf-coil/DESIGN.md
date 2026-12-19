# Surface RF Coil & T/R Switch PCB — Design (Phase 3)

Patient-facing `1.92 MHz` (`45.1 mT` Marble) / `2.13 MHz` (`50 mT`) transmit/receive
PCB coil matched to `nv_maser.physics.surface_coil.SurfaceCoilConfig`:

- **Topology**: 5-turn `30 mm` diameter flat spiral (`coil_geometry = "spiral"`,
  $B_1 \parallel z \perp B_0$ on the Marble transverse magnet), with optional
  butterfly (`B₁ ∥ x`) jumper option.
- **Electrical properties (`compute_coil_properties` @ 1.92 MHz)**:
  `R_ac ≈ 0.25 Ω`, `L ≈ 0.85 µH`, `SRF ≈ 387 MHz`, `Q ≈ 80` tuned with high-Q
  non-magnetic porcelain capacitors (`C_tune` / `C_match` π-network to `50 Ω`).
- **T/R Switch**: Crossed PIN-diode / passive limiter + λ/4 lumped isolator
  providing `> 60 dB` isolation between the `10 W` TX pulse and the maser up-converter.
