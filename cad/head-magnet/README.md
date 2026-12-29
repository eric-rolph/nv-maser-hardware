# cad/head-magnet: cassettes, tray and assembly jigs of the plate magnet

Owner package: `hw-head-mech`

| | |
|---|---|
| Unit | head |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-PLT-001, REQ-PLT-002, REQ-PLT-003, REQ-PLT-011, REQ-PLT-013 |
| Interfaces | IF-02 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

Generators, models and expectation files of the cassettes for the three cube counts along B0, the tray and lid, the end spacers, the channel in which a chain of cubes is joined, the press jig, and the block list of the plate.

## When it is finished

A part of this folder is finished when all of this holds:

- Its generator (`generate_<part>.py`) takes every dimension from the design basis through `hwcheck.spec`, or from the vendored exports of the twin through `hwcheck.exports`. No design number is typed in.
- Its model has an expectation file that names the process and the general tolerance, the smallest wall and the smallest feature, and what the rendered solid must be.
- It renders as the declared solid, and the parts list of its unit has the line that buys or makes it.
- If it is machined, turned, wire-cut, laser-cut or bent: a dimensioned drawing or an exchange file lies beside the model and the expectation file declares it under `outputs`. **A machined part without a drawing or an exchange file is not finished**, and the gate says so (`::outputs`). A part that is only printed or cast needs neither.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
