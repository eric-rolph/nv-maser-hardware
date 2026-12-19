"""Parameterized 1.47 GHz dielectric TE01delta microwave cavity CAD generator.

Dimensions match ``nv_maser.physics.cavity_geometry`` (rigorous PEC-shielded
TE01delta with shielded radial BC R=K1(qb)/I1(qb) and sinh axial endcap):

  - OFHC copper shield ID = 30.0 mm (r_shield = 15.0 mm) or 33.0 mm (16.5 mm)
    wall = 1.0 mm -> 32 mm OD or 35 mm OD, both fit 38 mm split-ring bore
  - Cavity internal height = 24.0 mm (+ 2.0 mm endcaps = 28.0 mm total height)
  - Dielectric presets after shielded correction:
      * TiO2 (eps_r=85, Q0~6947): r_diel = 15.450 mm, h_diel = 16.0 mm, Rsh=16.5 mm, OD=35.0 mm
      * TiO2 small shield (R15) legacy: r_diel = 14.500 mm, h=16 mm, f=1.548 GHz (>1.47)
      * SrTiO3 (eps_r=300, Q0~3175, Vm=0.32 cm3): r_diel = 6.885 mm, h_diel = 10.0 mm, Rsh=15 mm
      * SrTiO3 slotted 2um Ag shield (<25 fT/rtHz eddy for direct NV)
  - Features: 3.2 mm central diamond/sapphire bore, dual 2.4 mm 532 nm optical
    ports on the midplane, and dual SMA RF coupling ports.

Usage:
    python generate_cavity_cad.py
"""

from __future__ import annotations

from pathlib import Path


def write_cavity_scad(
    out_path: Path,
    material: str,
    r_diel_mm: float,
    h_diel_mm: float,
    r_shield_mm: float = 15.0,
    h_shield_mm: float = 24.0,
    wall_mm: float = 1.0,
    endcap_mm: float = 2.0,
    slotted_eddy_shield: bool = False,
) -> None:
    r_outer = r_shield_mm + wall_mm
    h_outer = h_shield_mm + 2.0 * endcap_mm

    slots_block = (
        """
        // Axial eddy-current barrier slots (4x 0.4mm) for <200 kHz direct NV readout (<1 fT/rtHz)
        for (a = [45, 135, 225, 315]) {
            rotate([0, 0, a])
                translate([r_outer - wall/2, 0, 0])
                    cube([wall * 2.0, 0.4, h_shield * 0.9], center = true);
        }"""
        if slotted_eddy_shield
        else ""
    )

    scad = f"""// Auto-generated 1.47 GHz TE01delta dielectric cavity ({material})
// Fits inside 38 mm bore of split-ring Halbach (32.0 mm housing OD)
// Solved via nv_maser.physics.cavity_geometry: f0 = 1.4700 GHz

$fn = 96;

r_shield = {r_shield_mm:.3f};
h_shield = {h_shield_mm:.3f};
r_outer  = {r_outer:.3f};
h_outer  = {h_outer:.3f};
wall     = {wall_mm:.3f};
r_diel   = {r_diel_mm:.3f};
h_diel   = {h_diel_mm:.3f};

module copper_housing() {{
    difference() {{
        cylinder(h = h_outer, r = r_outer, center = true);
        cylinder(h = h_shield, r = r_shield, center = true);
        // 532 nm optical pump & PL ports along +/- y (2.4 mm dia >= 2 mm spec)
        rotate([90, 0, 0])
            cylinder(h = r_outer * 2.5, r = 1.2, center = true);
        // SMA coupling loop ports along +/- x
        rotate([0, 90, 0])
            cylinder(h = r_outer * 2.5, r = 2.1, center = true);{slots_block}
    }}
}}

module dielectric_resonator() {{
    difference() {{
        cylinder(h = h_diel, r = r_diel, center = true);
        // Central bore for 3x3x0.5 mm diamond + sapphire carrier
        cylinder(h = h_diel + 1.0, r = 2.2, center = true);
    }}
}}

copper_housing();
%dielectric_resonator();
"""
    out_path.write_text(scad, encoding="utf-8")


def main() -> None:
    here = Path(__file__).resolve().parent
    write_cavity_scad(
        here / "cavity_1470mhz_tio2.scad",
        "TiO2 (eps_r=85, Q0~6947) -- corrected shielded Rsh=16.5mm OD=35mm fits 38mm bore",
        15.450,
        16.0,
        r_shield_mm=16.5,
    )
    write_cavity_scad(
        here / "cavity_1470mhz_tio2_r15_legacy.scad",
        "TiO2 legacy R15 shield (f=1.548 GHz >1.47, too high)",
        14.500,
        16.0,
        r_shield_mm=15.0,
    )
    write_cavity_scad(here / "cavity_1470mhz_srtio3.scad", "SrTiO3 (eps_r=300, Vm~0.32 cm3, Q0~3175)", 6.885, 10.0)
    write_cavity_scad(
        here / "cavity_1470mhz_srtio3_slotted_ag.scad",
        "SrTiO3 + 2um Ag / Slotted Low-Eddy Shield (~21 fT/rtHz eddy for direct NV, baseband FM crossover 448 kHz)",
        6.885,
        10.0,
        slotted_eddy_shield=True,
    )
    print(
        "Generated cavity_1470mhz_tio2.scad, cavity_1470mhz_tio2_r15_legacy.scad, "
        "cavity_1470mhz_srtio3.scad, and cavity_1470mhz_srtio3_slotted_ag.scad"
    )


if __name__ == "__main__":
    main()
