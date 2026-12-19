"""Parameterized Marble (2007) 3-block transverse single-sided magnet CAD.

Matches ``nv_maser.physics.halbach_3d.MarbleMagnetConfig`` (validated in 3D via
``magpylib`` to yield B0 || x = 45.12 mT @ 15 mm depth, 5270 ppm over a 6 mm
sphere, 947 g magnet mass, and exact B1 perp B0 orthogonality with a flat
spiral surface coil).

Usage:
    python generate_marble_jig.py
"""

from __future__ import annotations

import csv
from pathlib import Path


def main() -> None:
    here = Path(__file__).resolve().parent
    # Exact optimized Marble 3-block parameters (mm)
    x_out, w_out, h_out = 29.49, 18.71, 33.32
    w_ctr, h_ctr, dz_ctr = 23.72, 31.30, 7.60
    length_y = 63.50
    tol = 0.05

    with (here / "marble_blocks.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["block", "x_mm", "y_mm", "z_center_mm", "width_x_mm", "length_y_mm", "height_z_mm", "polarization"])
        w.writerow(["left_outer", -x_out, 0.0, -h_out / 2.0, w_out, length_y, h_out, "+X (1.45 T)"])
        w.writerow(["center_recessed", 0.0, 0.0, -(dz_ctr + h_ctr / 2.0), w_ctr, length_y, h_ctr, "+X (1.45 T)"])
        w.writerow(["right_outer", x_out, 0.0, -h_out / 2.0, w_out, length_y, h_out, "+X (1.45 T)"])

    body_x = 2.0 * (x_out + w_out / 2.0 + 4.0)
    body_y = length_y + 8.0
    body_z = max(h_out, dz_ctr + h_ctr) + 4.0

    scad = f"""// Auto-generated Marble (2007) 3-block transverse single-sided magnet jig
// B0 || +X = 45.12 mT @ 15 mm depth (orthogonal to flat spiral B1 || Z)
// Total N52 mass = 947 g; housing tolerance = +/-{tol:.2f} mm

difference() {{
    translate([0, 0, -{body_z/2:.2f}])
        cube([{body_x:.2f}, {body_y:.2f}, {body_z:.2f}], center = true);

    // Left outer block pocket
    translate([-{x_out:.2f}, 0, -{h_out/2:.2f}])
        cube([{w_out+2*tol:.2f}, {length_y+2*tol:.2f}, {h_out+1:.2f}], center = true);

    // Right outer block pocket
    translate([{x_out:.2f}, 0, -{h_out/2:.2f}])
        cube([{w_out+2*tol:.2f}, {length_y+2*tol:.2f}, {h_out+1:.2f}], center = true);

    // Recessed center block pocket (recess dz = {dz_ctr:.2f} mm creates B0 || X sweet spot)
    translate([0, 0, -{dz_ctr + h_ctr/2:.2f}])
        cube([{w_ctr+2*tol:.2f}, {length_y+2*tol:.2f}, {h_ctr+1:.2f}], center = true);
}}
"""
    (here / "marble_3block_jig.scad").write_text(scad, encoding="utf-8")
    print("Generated marble_3block_jig.scad and marble_blocks.csv")


if __name__ == "__main__":
    main()
