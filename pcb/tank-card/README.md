# pcb/tank-card: plug-in capacitor cards of the tank, one per depth station

Owner package: `hw-head-electronics`

| | |
|---|---|
| Unit | head |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-RFC-006, REQ-RFC-007 |
| Interfaces | IF-03 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

The cards that carry the two tank capacitors of one depth station, with the capacitor values taken from the design basis.

## When it is finished

A board of this folder is finished when the folder holds all of this:

- the schematic (`<board>.kicad_sch`), which passes the electrical rules check;
- the layout (`<board>.kicad_pcb`), which passes the design rules check, including the comparison with the schematic;
- the fabrication outputs that `kicad-cli` exports from that layout: Gerber and drill files, the position file and the parts list;
- a parts list under `bom/` whose lines are orderable and match the netlist.

**A board without a layout is not finished**: a schematic alone cannot be ordered. The gate runs the two rules checks today. It does not yet export the fabrication outputs and compare them with committed ones; that case comes with the first board.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
