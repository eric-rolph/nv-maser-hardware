"""Parameterized K=2 Halbach assembly jig & shim former generator.

Generates OpenSCAD (``.scad``) assembly jigs and segment magnetization angle CSV
tables matching ``nv-maser-twin`` ``HalbachConfig`` parameters:
  - Bore inner radius: 7.0 mm (14 mm bore)
  - Magnet ring outer radius: 15.0 mm
  - Segment counts: 16 or 24 (per twin buildability study: 8 segments fail;
    16-24 precision segments reach 61.5%-82.0% mase yield after 1 static shim)
  - K=2 dipolar Halbach angle law: theta_i = 2 * phi_i

Usage:
    python generate_halbach_jig.py
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HalbachJigSpec:
    num_segments: int = 16
    r_in_mm: float = 7.0
    r_out_mm: float = 15.0
    segment_width_mm: float = 3.0
    segment_thickness_mm: float = 3.0
    segment_length_mm: float = 25.0
    pocket_clearance_mm: float = 0.02  # precision-tier radial position tolerance
    jig_outer_radius_mm: float = 21.0
    jig_height_mm: float = 27.0


def generate_segments_csv(spec: HalbachJigSpec, out_path: Path) -> None:
    r_mid = (spec.r_in_mm + spec.r_out_mm) / 2.0
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "segment_index",
                "azimuth_phi_deg",
                "magnetization_theta_deg",
                "center_x_mm",
                "center_y_mm",
                "pocket_width_mm",
                "pocket_depth_mm",
            ]
        )
        for i in range(spec.num_segments):
            phi_deg = i * (360.0 / spec.num_segments)
            theta_deg = (2.0 * phi_deg) % 360.0
            phi_rad = math.radians(phi_deg)
            cx = r_mid * math.cos(phi_rad)
            cy = r_mid * math.sin(phi_rad)
            writer.writerow(
                [
                    i,
                    f"{phi_deg:.3f}",
                    f"{theta_deg:.3f}",
                    f"{cx:.4f}",
                    f"{cy:.4f}",
                    f"{spec.segment_width_mm + 2 * spec.pocket_clearance_mm:.3f}",
                    f"{spec.segment_thickness_mm + 2 * spec.pocket_clearance_mm:.3f}",
                ]
            )


def generate_scad(spec: HalbachJigSpec, out_path: Path) -> None:
    r_mid = (spec.r_in_mm + spec.r_out_mm) / 2.0
    pw = spec.segment_width_mm + 2 * spec.pocket_clearance_mm
    pt = spec.segment_thickness_mm + 2 * spec.pocket_clearance_mm
    pl = spec.segment_length_mm + 0.1

    scad = f"""// Auto-generated K=2 Halbach assembly jig ({spec.num_segments} segments)
// Matched to nv-maser-twin HalbachConfig: R_in={spec.r_in_mm} mm, R_out={spec.r_out_mm} mm
// Pocket tolerance: +/-{spec.pocket_clearance_mm:.2f} mm (precision buildability tier)

$fn = 96;

num_segments = {spec.num_segments};
r_in = {spec.r_in_mm};
r_mid = {r_mid:.4f};
r_jig_outer = {spec.jig_outer_radius_mm};
jig_h = {spec.jig_height_mm};
pocket_w = {pw:.4f};
pocket_t = {pt:.4f};
pocket_l = {pl:.4f};

difference() {{
    // Outer non-magnetic body (SLA/PEEK/7075-Al) with shim winding lip
    union() {{
        cylinder(h = jig_h, r = r_jig_outer, center = true);
        translate([0, 0, jig_h/2 - 1.5])
            cylinder(h = 3.0, r = r_jig_outer + 2.0, center = true);
        translate([0, 0, -jig_h/2 + 1.5])
            cylinder(h = 3.0, r = r_jig_outer + 2.0, center = true);
    }}

    // Central bore for microwave cavity + diamond mount
    cylinder(h = jig_h + 2.0, r = r_in, center = true);

    // K=2 Halbach magnet pockets around ring
    for (i = [0 : num_segments - 1]) {{
        phi = i * 360 / num_segments;
        rotate([0, 0, phi])
            translate([r_mid, 0, 0])
                cube([pocket_t, pocket_w, pocket_l], center = true);
    }}
}}
"""
    out_path.write_text(scad, encoding="utf-8")


def main() -> None:
    here = Path(__file__).resolve().parent
    configs = [
        HalbachJigSpec(num_segments=16, segment_width_mm=3.0, segment_thickness_mm=3.0),
        HalbachJigSpec(num_segments=24, segment_width_mm=2.0, segment_thickness_mm=3.0),
    ]
    for spec in configs:
        r_mid = (spec.r_in_mm + spec.r_out_mm) / 2.0
        r_inner_face = r_mid - spec.segment_thickness_mm / 2.0
        pitch = 2.0 * math.pi * r_inner_face / spec.num_segments
        pw = spec.segment_width_mm + 2 * spec.pocket_clearance_mm
        if pitch <= pw + 0.25:
            raise ValueError(
                f"{spec.num_segments} segments overlap: pitch={pitch:.2f} mm <= pocket={pw:.2f} mm"
            )
        generate_segments_csv(spec, here / f"halbach_{spec.num_segments}seg_segments.csv")
        generate_scad(spec, here / f"halbach_{spec.num_segments}seg_jig.scad")
        print(
            f"Generated {spec.num_segments}-segment jig (.scad) and segment table (.csv) "
            f"[min web={pitch - pw:.2f} mm]"
        )


if __name__ == "__main__":
    main()
