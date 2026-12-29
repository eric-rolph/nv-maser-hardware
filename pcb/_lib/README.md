# pcb/_lib: shared code of the board generators

Owner package: `hw-head-electronics`

| | |
|---|---|
| Unit | all units |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-SYS-009 |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

The description of a circuit as data and the writers that turn it into a KiCad schematic, a KiCad board and a circuit-simulation deck. Later board packages extend it (`hw-base-safety`, `hw-maser-firmware`); it stays one library with one owner at a time.

## When it is finished

The library is finished for a board when that board's generator produces its schematic and layout through it and the gate's cases for the board pass. It holds no design number: the generators pass in what they read from the design basis.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
