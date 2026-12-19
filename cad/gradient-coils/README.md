# Planar Transverse Gradient Coils CAD

2-axis planar gradient carrier (`planar_gradients.scad`, `164 × 116 × 4.0 mm`)
matched to the **Marble (`B₀ ∥ +X`)** single-sided imaging magnet (`nv_maser.physics.mri_forward_3d`):

- **`Gx` (`∂Bx/∂x`)**: Maxwell-compensated concentric planar loops (`D=110 mm, +10T`
  and `D=44 mm, -4T`) cancelling spurious center $B_z$ coupling (`1.33 mT/m/A`).
- **`Gy` (`∂Bx/∂y`)**: 4-quadrant planar butterfly (`160 × 110 mm`, `10.13 mT/m/A`).
- Central `34 mm` aperture accommodates the `30 mm` surface RF coil (`pcb/rf-coil/`)
  and optional `77 K` cryo-Litz / `200 K` Peltier cooling finger.
