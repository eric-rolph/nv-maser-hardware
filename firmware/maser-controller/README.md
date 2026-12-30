# firmware/maser-controller: firmware of the maser controller

Owner package: `hw-maser-firmware`

| | |
|---|---|
| Unit | maser research module |
| State | empty: nothing is drawn or written here yet |
| Requirements to meet | REQ-ELE-001, REQ-ELE-006, REQ-GMD-005, REQ-LCK-003, REQ-LCK-004, REQ-SHM-007 |
| Interfaces | IF-10 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

A PlatformIO project (`platformio.ini`, `hwcheck.yaml`, `include/`, `src/`, `lib/`, `test/`) for the processor board that the design basis names: the lock on the spin line, the pump ramp with its feed-forward, and the fault handling of the twin's firmware contract.

## When it is finished

The firmware is finished when it builds for its target from a clean workspace, fits the flash and RAM limits declared in `hwcheck.yaml`, and its host tests reproduce the vectors that the twin exports (`spec/twin_exports/firmware/`). The gate has a case for each of the three. The host tests need `gcc` and `g++`; where these are missing the case is a skip that says so, and a failure with `--require-tools`.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
