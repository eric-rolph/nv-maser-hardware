# cad/maser-magnet: jig, closing fixture, shim tray and coil former of the maser magnet

Owner package: `hw-maser-magnet`

| | |
|---|---|
| Unit | maser research module |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-MAG-001, REQ-MAG-003, REQ-MAG-005, REQ-MAG-006, REQ-MAG-007, REQ-SHM-001, REQ-SHM-003, REQ-SHM-006, REQ-LCK-001, REQ-LCK-002 |
| Interfaces | IF-07, IF-10 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

Generators, models and expectation files of the two jig halves and their cover plates, the closing fixture with its gap stop, the shim tray, the former of the shim and lock coils, the cradle, the probe holder and the seat of the bar gauge, with the block and winding tables they are drawn from.

## When it is finished

A part of this folder is finished when all of this holds:

- Its generator (`generate_<part>.py`) takes every dimension from the design basis through `hwcheck.spec`, or from the vendored exports of the twin through `hwcheck.exports`. No design number is typed in.
- Its model has an expectation file that names the process and the general tolerance, the smallest wall and the smallest feature, and what the rendered solid must be.
- It renders as the declared solid, and the parts list of its unit has the line that buys or makes it.
- It has a dimensioned drawing (`<part>.drawing.svg`) that its generator writes, with every critical dimension of the expectation file: nominal size, tolerance, datum and inspection method (`::drawing`). If it is machined, turned, wire-cut or bent, it is modelled with the solid kernel and has a STEP file beside the drawing (`::step`); a part cut from sheet or by wire also has a DXF outline. **A machined part without a drawing or an exchange file is not finished**, and the gate says so.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
