// Auto-generated 1.47 GHz TE01delta dielectric cavity (TiO2 (eps_r=85, Q0~6947) -- corrected shielded Rsh=16.5mm OD=35mm fits 38mm bore)
// Fits inside 38 mm bore of split-ring Halbach (32.0 mm housing OD)
// Solved via nv_maser.physics.cavity_geometry: f0 = 1.4700 GHz

$fn = 96;

r_shield = 16.500;
h_shield = 24.000;
r_outer  = 17.500;
h_outer  = 28.000;
wall     = 1.000;
r_diel   = 15.450;
h_diel   = 16.000;

module copper_housing() {
    difference() {
        cylinder(h = h_outer, r = r_outer, center = true);
        cylinder(h = h_shield, r = r_shield, center = true);
        // 532 nm optical pump & PL ports along +/- y (2.4 mm dia >= 2 mm spec)
        rotate([90, 0, 0])
            cylinder(h = r_outer * 2.5, r = 1.2, center = true);
        // SMA coupling loop ports along +/- x
        rotate([0, 90, 0])
            cylinder(h = r_outer * 2.5, r = 2.1, center = true);
    }
}

module dielectric_resonator() {
    difference() {
        cylinder(h = h_diel, r = r_diel, center = true);
        // Central bore for 3x3x0.5 mm diamond + sapphire carrier
        cylinder(h = h_diel + 1.0, r = 2.2, center = true);
    }
}

copper_housing();
%dielectric_resonator();
