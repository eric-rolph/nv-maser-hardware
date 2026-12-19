// Auto-generated 3D split-ring K=2 Halbach assembly jig (2x24 segments)
// Validated in 3D via nv_maser.physics.halbach_3d (magpylib): B0 = 49.96 mT at bore center
// R_in = 19.04 mm (38 mm bore for cavity + shim liner), axial gap = 5.05 mm
// Pocket tolerance: +/-0.02 mm (precision buildability tier)

$fn = 96;

num_segments = 24;
r_in = 19.0400;
r_mid = 20.5400;
r_jig_outer = 26.0000;
jig_h = 39.0500;
z_off = 10.0250;
pocket_w = 2.0400;
pocket_t = 3.0400;
pocket_l = 15.0800;

difference() {
    // Outer non-magnetic body (SLA/PEEK/7075-Al) sized to nest inside 54 mm ID mu-metal can
    cylinder(h = jig_h, r = r_jig_outer, center = true);

    // Central 38 mm bore for 1.47 GHz cavity + 8-channel shim coil former (r=15.5 mm)
    cylinder(h = jig_h + 2.0, r = r_in, center = true);

    // 4x optical / RF feedthrough side ports in the midplane axial gap
    for (a = [0, 90, 180, 270]) {
        rotate([0, 0, a])
            rotate([0, 90, 0])
                cylinder(h = r_jig_outer * 2.5, r = 2.0, center = true);
    }

    // Bottom & Top Halbach magnet pockets (separated by axial_gap_mm = 5.05 mm)
    for (z_sign = [-1, 1]) {
        for (i = [0 : num_segments - 1]) {
            phi = i * 360 / num_segments;
            rotate([0, 0, phi])
                translate([r_mid, 0, z_sign * z_off])
                    cube([pocket_t, pocket_w, pocket_l], center = true);
        }
    }
}
