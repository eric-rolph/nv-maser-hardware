# pcb/base-safety: trip board of the base unit

Owner package: `hw-base-safety`

| | |
|---|---|
| Unit | base unit |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-RFC-011, REQ-SAF-002, REQ-SAF-010, REQ-GRD-004, REQ-ELE-006 |
| Interfaces | IF-04 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

The board that limits the average RF power, the face temperature and the gradient current without a processor, and reports each trip to the console.

## When it is finished

A board of this folder is finished when the folder holds all of this:

- the schematic (`<board>.kicad_sch`), which passes the electrical rules check;
- the layout (`<board>.kicad_pcb`), which passes the design rules check, including the comparison with the schematic;
- the fabrication outputs that `kicad-cli` exports from that layout: Gerber and drill files, the position file and the parts list;
- a parts list under `bom/` whose lines are orderable and match the netlist.

**A board without a layout is not finished**: a schematic alone cannot be ordered. The gate runs the two rules checks today. It does not yet export the fabrication outputs and compare them with committed ones; that case comes with the first board.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
