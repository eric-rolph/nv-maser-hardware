# software/console: console sequences and tables of the base unit

Owner package: `hw-base-safety`

| | |
|---|---|
| Unit | base unit |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-RCV-009, REQ-PLT-009, REQ-ELE-006 |
| Interfaces | IF-05 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

The sequence tables for the console, the table of Larmor frequency against magnet temperature, and the read-back of the trips, all taken from the vendored exports of the twin. Its tests live in `tests/console/`.

## When it is finished

The software is finished when every table is generated from the vendored exports, no timing or frequency is typed in, and its tests pass in the gate.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
