# cad/maser-resonator: resonator, diamond mounts and heat stems

Owner package: `hw-maser-module`

| | |
|---|---|
| Unit | maser research module |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-GMD-007, REQ-RES-005, REQ-RES-006, REQ-RES-007, REQ-RES-008, REQ-RES-009, REQ-RES-013, REQ-THM-003, REQ-THM-004 |
| Interfaces | IF-07, IF-08, IF-09, IF-11 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

Generators, models and expectation files of the can and its lid with their heat stems, the ceramic ring, the spacer tubes, the rods of both diamond mounts, the outline of the diamond plates, the coupling loop with its two cables, and the lapping fixture.

## When it is finished

A part of this folder is finished when all of this holds:

- Its generator (`generate_<part>.py`) takes every dimension from the design basis through `hwcheck.spec`, or from the vendored exports of the twin through `hwcheck.exports`. No design number is typed in.
- Its model has an expectation file that names the process and the general tolerance, the smallest wall and the smallest feature, and what the rendered solid must be.
- It renders as the declared solid, and the parts list of its unit has the line that buys or makes it.
- It has a dimensioned drawing (`<part>.drawing.svg`) that its generator writes, with every critical dimension of the expectation file: nominal size, tolerance, datum and inspection method (`::drawing`). If it is machined, turned, wire-cut or bent, it is modelled with the solid kernel and has a STEP file beside the drawing (`::step`); a part cut from sheet or by wire also has a DXF outline. **A machined part without a drawing or an exchange file is not finished**, and the gate says so.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
