"""Parameterized 3D split-ring K=2 Halbach assembly jig & shim former generator.

Generates OpenSCAD (``.scad``) assembly jigs and segment magnetization angle CSV
tables validated in 3D via ``nv_maser.physics.halbach_3d`` (magpylib):

  - Previous infinite-2D assumption (R_in=7 mm, R_out=15 mm) yielded 243-1040 mT
    in 3D and left no room for a 1.47 GHz cavity.
  - This 3D split-ring geometry places 2 axial rings separated by an axial gap
    (cancelling finite-length midplane saddle curvature):
      * 16x2 (3x3x15 mm N52): r_mid = 20.51 mm (R_in = 19.01 mm), gap = 5.04 mm
        -> B0 = 49.96 mT, ideal std = 3.63 uT (6x6 mm), 98% mase yield w/ 16 mW shims
      * 24x2 (2x3x15 mm N52): r_mid = 20.54 mm (R_in = 19.04 mm), gap = 5.05 mm
        -> B0 = 49.96 mT, ideal std = 3.62 uT (6x6 mm)

Usage:
    python generate_halbach_jig.py
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HalbachSplitJigSpec:
    num_segments: int = 16
    r_mid_mm: float = 20.51
    axial_gap_mm: float = 5.04
    segment_width_mm: float = 3.0
    segment_thickness_mm: float = 3.0
    segment_length_mm: float = 15.0
    pocket_clearance_mm: float = 0.02  # precision-tier radial position tolerance
    shim_liner_radius_mm: float = 15.5  # matches BiotSavartShimConfig
    jig_outer_radius_mm: float = 26.0
    wall_margin_mm: float = 2.0

    @property
    def r_in_mm(self) -> float:
        return self.r_mid_mm - self.segment_thickness_mm / 2.0

    @property
    def jig_height_mm(self) -> float:
        return self.axial_gap_mm + 2.0 * self.segment_length_mm + 2.0 * self.wall_margin_mm


def generate_segments_csv(spec: HalbachSplitJigSpec, out_path: Path) -> None:
    z_off = spec.axial_gap_mm / 2.0 + spec.segment_length_mm / 2.0
    pw = spec.segment_width_mm + 2 * spec.pocket_clearance_mm
    pt = spec.segment_thickness_mm + 2 * spec.pocket_clearance_mm
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "ring",
                "segment_index",
                "azimuth_phi_deg",
                "magnetization_theta_deg",
                "center_x_mm",
                "center_y_mm",
                "center_z_mm",
                "pocket_width_mm",
                "pocket_depth_mm",
            ]
        )
        for ring_name, z_sign in (("bottom", -1.0), ("top", 1.0)):
            for i in range(spec.num_segments):
                phi_deg = i * (360.0 / spec.num_segments)
                theta_deg = (2.0 * phi_deg) % 360.0
                phi_rad = math.radians(phi_deg)
                cx = spec.r_mid_mm * math.cos(phi_rad)
                cy = spec.r_mid_mm * math.sin(phi_rad)
                writer.writerow(
                    [
                        ring_name,
                        i,
                        f"{phi_deg:.3f}",
                        f"{theta_deg:.3f}",
                        f"{cx:.4f}",
                        f"{cy:.4f}",
                        f"{z_sign * z_off:.4f}",
                        f"{pw:.3f}",
                        f"{pt:.3f}",
                    ]
                )


def generate_scad(spec: HalbachSplitJigSpec, out_path: Path) -> None:
    pw = spec.segment_width_mm + 2 * spec.pocket_clearance_mm
    pt = spec.segment_thickness_mm + 2 * spec.pocket_clearance_mm
    pl = spec.segment_length_mm + 0.08
    z_off = spec.axial_gap_mm / 2.0 + spec.segment_length_mm / 2.0

    scad = f"""// Auto-generated 3D split-ring K=2 Halbach assembly jig (2x{spec.num_segments} segments)
// Validated in 3D via nv_maser.physics.halbach_3d (magpylib): B0 = 49.96 mT at bore center
// R_in = {spec.r_in_mm:.2f} mm (38 mm bore for cavity + shim liner), axial gap = {spec.axial_gap_mm:.2f} mm
// Pocket tolerance: +/-{spec.pocket_clearance_mm:.2f} mm (precision buildability tier)

$fn = 96;

num_segments = {spec.num_segments};
r_in = {spec.r_in_mm:.4f};
r_mid = {spec.r_mid_mm:.4f};
r_jig_outer = {spec.jig_outer_radius_mm:.4f};
jig_h = {spec.jig_height_mm:.4f};
z_off = {z_off:.4f};
pocket_w = {pw:.4f};
pocket_t = {pt:.4f};
pocket_l = {pl:.4f};

difference() {{
    // Outer non-magnetic body (SLA/PEEK/7075-Al) sized to nest inside 54 mm ID mu-metal can
    cylinder(h = jig_h, r = r_jig_outer, center = true);

    // Central 38 mm bore for 1.47 GHz cavity + 8-channel shim coil former (r=15.5 mm)
    cylinder(h = jig_h + 2.0, r = r_in, center = true);

    // 4x optical / RF feedthrough side ports in the midplane axial gap
    for (a = [0, 90, 180, 270]) {{
        rotate([0, 0, a])
            rotate([0, 90, 0])
                cylinder(h = r_jig_outer * 2.5, r = 2.0, center = true);
    }}

    // Bottom & Top Halbach magnet pockets (separated by axial_gap_mm = {spec.axial_gap_mm:.2f} mm)
    for (z_sign = [-1, 1]) {{
        for (i = [0 : num_segments - 1]) {{
            phi = i * 360 / num_segments;
            rotate([0, 0, phi])
                translate([r_mid, 0, z_sign * z_off])
                    cube([pocket_t, pocket_w, pocket_l], center = true);
        }}
    }}
}}
"""
    out_path.write_text(scad, encoding="utf-8")


def main() -> None:
    here = Path(__file__).resolve().parent
    configs = [
        HalbachSplitJigSpec(
            num_segments=16,
            r_mid_mm=20.51,
            axial_gap_mm=5.04,
            segment_width_mm=3.0,
            segment_thickness_mm=3.0,
            segment_length_mm=15.0,
        ),
        HalbachSplitJigSpec(
            num_segments=24,
            r_mid_mm=20.54,
            axial_gap_mm=5.05,
            segment_width_mm=2.0,
            segment_thickness_mm=3.0,
            segment_length_mm=15.0,
        ),
    ]
    for spec in configs:
        r_inner_face = spec.r_in_mm
        pitch = 2.0 * math.pi * r_inner_face / spec.num_segments
        pw = spec.segment_width_mm + 2 * spec.pocket_clearance_mm
        if pitch <= pw + 0.25:
            raise ValueError(
                f"{spec.num_segments} segments overlap: pitch={pitch:.2f} mm <= pocket={pw:.2f} mm"
            )
        generate_segments_csv(spec, here / f"halbach_{spec.num_segments}seg_segments.csv")
        generate_scad(spec, here / f"halbach_{spec.num_segments}seg_jig.scad")
        print(
            f"Generated 2x{spec.num_segments}-segment 50 mT split-ring jig (.scad) and segment table (.csv) "
            f"[R_in={r_inner_face:.2f} mm, min web={pitch - pw:.2f} mm]"
        )


if __name__ == "__main__":
    main()
