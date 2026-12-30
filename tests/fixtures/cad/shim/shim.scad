// Written by generate_shim.py: do not edit.
linear_extrude(height = 1)
    difference() {
        square([30, 20]);
        translate([15, 10]) circle(d = 6, $fn = 96);
    }
