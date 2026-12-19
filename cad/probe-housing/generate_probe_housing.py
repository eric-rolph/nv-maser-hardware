"""Handheld NV-Maser MRI Probe ergonomic enclosure CAD generator (Phase 7).

Houses the 54 mm ID mu-metal-shielded 50 mT split-ring Halbach maser module
(> 50 mm separation) behind the Marble 3-block imaging magnet, planar gradient
stage, and patient-facing surface RF coil within < 1.5 kg total weight.

Usage:
    python generate_probe_housing.py
"""

from __future__ import annotations

from pathlib import Path


def main() -> None:
    here = Path(__file__).resolve().parent
    scad = """// Auto-generated Handheld NV-Maser MRI Probe Housing (Phase 7)
// Envelope: ~88 x 88 x 135 mm (polycarbonate SLA/MJF shell, 3 mm walls)

$fn = 64;

wall = 3.0;
w_outer = 92.0;
d_outer = 80.0;
h_lower = 50.0;  // Imaging magnet + gradient + RF coil bay
h_upper = 82.0;  // Mu-metal-shielded 54 mm OD maser module bay

difference() {
    union() {
        // Lower patient-facing head
        translate([0, 0, h_lower / 2])
            cube([w_outer, d_outer, h_lower], center = true);
        // Upper maser module + grip transition (>= 50 mm separation)
        translate([0, 0, h_lower + h_upper / 2])
            cylinder(h = h_upper, r = 34.0, center = true);
    }

    // Lower magnet + gradient cavity
    translate([0, 0, h_lower / 2 + wall])
        cube([w_outer - 2*wall, d_outer - 2*wall, h_lower], center = true);

    // Upper 54 mm ID mu-metal shield bay (56 mm OD)
    translate([0, 0, h_lower + h_upper / 2])
        cylinder(h = h_upper + 2.0, r = 28.5, center = true);

    // Rear cable gland for USB-C + RF coax + laser fiber
    translate([0, 0, h_lower + h_upper - 2.0])
        cylinder(h = 12.0, r = 8.0, center = true);
}
"""
    (here / "probe_housing.scad").write_text(scad, encoding="utf-8")
    print("Generated probe_housing.scad")


if __name__ == "__main__":
    main()
