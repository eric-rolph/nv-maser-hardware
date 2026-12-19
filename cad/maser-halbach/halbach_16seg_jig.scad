// Auto-generated K=2 Halbach assembly jig (16 segments)
// Matched to nv-maser-twin HalbachConfig: R_in=7.0 mm, R_out=15.0 mm
// Pocket tolerance: +/-0.02 mm (precision buildability tier)

$fn = 96;

num_segments = 16;
r_in = 7.0;
r_mid = 11.0000;
r_jig_outer = 21.0;
jig_h = 27.0;
pocket_w = 3.0400;
pocket_t = 3.0400;
pocket_l = 25.1000;

difference() {
    // Outer non-magnetic body (SLA/PEEK/7075-Al) with shim winding lip
    union() {
        cylinder(h = jig_h, r = r_jig_outer, center = true);
        translate([0, 0, jig_h/2 - 1.5])
            cylinder(h = 3.0, r = r_jig_outer + 2.0, center = true);
        translate([0, 0, -jig_h/2 + 1.5])
            cylinder(h = 3.0, r = r_jig_outer + 2.0, center = true);
    }

    // Central bore for microwave cavity + diamond mount
    cylinder(h = jig_h + 2.0, r = r_in, center = true);

    // K=2 Halbach magnet pockets around ring
    for (i = [0 : num_segments - 1]) {
        phi = i * 360 / num_segments;
        rotate([0, 0, phi])
            translate([r_mid, 0, 0])
                cube([pocket_t, pocket_w, pocket_l], center = true);
    }
}
