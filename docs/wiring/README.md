# docs/wiring: interfaces and wiring pages

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | all units |
| State | `interfaces.yaml` exists; no wiring page yet |
| Requirements to meet | REQ-SYS-005, REQ-ELE-005, REQ-ELE-006, REQ-MSR-006 |

| File | Owner package | Holds |
|---|---|---|
| `interfaces.yaml` | `hw-foundation`, then `hw-base-safety` and `hw-maser-firmware` | the interfaces IF-01 to IF-12 as checked data; each connector is chosen by the package named for it there and entered by the package that owns the file at that time |
| `README.md` | `hw-foundation`, then `hw-base-safety` | this page |
| `head.md` | `hw-head-electronics` | wiring inside the head |
| `base-unit.md`, `tether.md`, `supplies.md`, `interlock.md` | `hw-base-safety` | wiring of the base unit and its bought modules, the tether, the supplies, the laser interlock chain |
| `maser-module.md`, `microwave-chain.md` | `hw-maser-firmware` | wiring of the maser module and of its bought microwave modules |

A file has one owner package at a time, and only that package changes it.

A bought module is finished when its wiring page names every connection by the conductor of `interfaces.yaml` it uses, and the parts list of its unit has its line. `python -m hwcheck spec interfaces` checks every number of `interfaces.yaml` against the design basis; a wiring page states no number that is not in that file or in the design basis.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../VERIFICATION.md).
