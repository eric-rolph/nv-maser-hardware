// Auto-generated Marble (2007) 3-block transverse single-sided magnet jig
// B0 || +X = 45.12 mT @ 15 mm depth (orthogonal to flat spiral B1 || Z)
// Total N52 mass = 947 g; housing tolerance = +/-0.05 mm

difference() {
    translate([0, 0, -21.45])
        cube([85.69, 71.50, 42.90], center = true);

    // Left outer block pocket
    translate([-29.49, 0, -16.66])
        cube([18.81, 63.60, 34.32], center = true);

    // Right outer block pocket
    translate([29.49, 0, -16.66])
        cube([18.81, 63.60, 34.32], center = true);

    // Recessed center block pocket (recess dz = 7.60 mm creates B0 || X sweet spot)
    translate([0, 0, -23.25])
        cube([23.82, 63.60, 32.30], center = true);
}
