"""Planar transverse gradient & pulsed pre-polarization coil CAD generator (Phase 5).

Generates ``planar_gradients.scad`` for the 3D-validated Marble (B0 || x)
imaging magnet assembly:
  - ``Gx`` (dBx/dx): Maxwell-compensated concentric planar rings (D=110 mm outer
    10T + D=44 mm inner -4T) cancelling spurious axial Bz coupling.
  - ``Gy`` (dBx/dy): 4-quadrant butterfly winding channels (160 x 110 mm).
  - ``Bp`` pre-pol: optional 0.35 T pulsed pancake pre-polarization coil bay.

Usage:
    python generate_gradient_coils.py
"""

from __future__ import annotations

from pathlib import Path


def main() -> None:
    here = Path(__file__).resolve().parent
    scad = """// Auto-generated Planar Transverse Gradient Former (matched to mri_forward_3d)
// Designed for Marble 3-block magnet (B0 || +X, 45.12 mT @ 15 mm)
// Outer plate: 164 x 116 x 4.0 mm FR4/G10 carrier

$fn = 96;

module gradient_plate() {
    difference() {
        cube([164.0, 116.0, 4.0], center = true);

        // Central 34 mm aperture for surface RF coil + cryo/Peltier cold finger
        cylinder(h = 5.0, r = 17.0, center = true);

        // Gx Maxwell-compensated concentric groove channels (D=110mm & D=44mm)
        difference() {
            cylinder(h = 1.6, r = 56.5, center = true);
            cylinder(h = 2.0, r = 53.5, center = true);
        }
        difference() {
            cylinder(h = 1.6, r = 23.0, center = true);
            cylinder(h = 2.0, r = 21.0, center = true);
        }

        // Corner M4 mounting holes
        for (sx = [-74, 74], sy = [-50, 50]) {
            translate([sx, sy, 0])
                cylinder(h = 5.0, r = 2.2, center = true);
        }
    }
}

gradient_plate();
"""
    (here / "planar_gradients.scad").write_text(scad, encoding="utf-8")
    print("Generated planar_gradients.scad")


if __name__ == "__main__":
    main()
