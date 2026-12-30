// Acopian supply in case G5, terminal strip and fuse on the face at y = 0.
// Written by generate_envelopes.py; sizes in base_unit_params.py. Design basis DB-2026-12-29-R1.
union() {
  translate([0.000, 0.000, 0.000]) cube([130.048, 129.286, 87.376]);
  translate([20.000, -19.812, 5.000]) cube([90.000, 20.812, 60.000]);
}
