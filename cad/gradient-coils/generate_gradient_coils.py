"""Planar lateral gradient coil former CAD generator (Phase 5).

Generates ``planar_gradients.scad`` for X/Y Golay-style planar gradient PCB
winding channels mounted between the Marble imaging magnet face and surface RF coil.

Usage:
    python generate_gradient_coils.py
"""

from __future__ import annotations

from pathlib import Path


def main() -> None:
    here = Path(__file__).resolve().parent
    scad = """// Planar lateral X/Y Golay gradient coil former (matched to PlanarGradientConfig)
// Outer footprint: 76 x 76 x 3.2 mm (2 layers x 1.6 mm FR4 / 2 oz copper)

$fn = 64;

module gradient_plate() {
    difference() {
        cube([76.0, 76.0, 3.2], center = true);
        // Central 34 mm aperture for surface RF coil + cooling pad
        cylinder(h = 4.0, r = 17.0, center = true);
        // Corner M3 mounting holes
        for (sx = [-33, 33], sy = [-33, 33]) {
            translate([sx, sy, 0])
                cylinder(h = 4.0, r = 1.6, center = true);
        }
    }
}

gradient_plate();
"""
    (here / "planar_gradients.scad").write_text(scad, encoding="utf-8")
    print("Generated planar_gradients.scad")


if __name__ == "__main__":
    main()
