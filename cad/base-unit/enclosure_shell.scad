// Hammond RM4U1922VBK without its front and rear panel; the vents are not drawn.
// Written by generate_envelopes.py; sizes in base_unit_params.py. Design basis DB-2026-12-29-R1.
difference() {
  translate([-3.200, 0.000, -1.600]) cube([421.640, 552.400, 177.800]);
  translate([0.000, -1.000, 0.000]) cube([415.240, 554.400, 174.600]);
}
