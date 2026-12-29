# verification: bench procedures and the gate before human contact

Owner package: `hw-procedures`

| | |
|---|---|
| Unit | all units |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-SYS-010 |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

One procedure per bench test of the design basis (T-V1 to T-V18 on the imaging path, T-M0 to T-M13 on the maser module), `GATE.md` with the conditions that must hold before any human contact, and the folder for measurement records. The manifest over all requirements (`manifest.json`) is written by `hw-release`.

## When it is finished

A procedure is finished when it names the requirements it proves, the equipment with the accuracy it needs, the hazards, the steps, the quantity measured, the twin's prediction (a file and a key in `spec/twin_exports/`), the pass threshold of the design basis, and the record to keep. No procedure has been carried out: nothing has been built.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../docs/VERIFICATION.md).
