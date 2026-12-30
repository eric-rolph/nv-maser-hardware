# docs/wiring: interfaces and wiring pages

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | all units |
| State | `interfaces.yaml` and the wiring pages of the base unit and of the maser's detection chain exist; the pages of the head, the trips, the laser interlock and the maser controller do not |
| Requirements to meet | REQ-SYS-005, REQ-ELE-005, REQ-ELE-006, REQ-MSR-006 |

| File | Owner package | Holds |
|---|---|---|
| `interfaces.yaml` | `hw-foundation`, then `hw-gate` and after it the owner of the shared files of each wave | the interfaces IF-01 to IF-12 as checked data; each connector is chosen by the package named for it there and entered by the package that owns the file at that time |
| `README.md` | `hw-foundation`, then `hw-gate` | this page |
| `head.md` | `hw-head-electronics` | wiring inside the head |
| `base-unit.md`, `tether.md`, `supplies.md`, `console.md` | `hw-base-unit` | wiring of the base unit and its bought modules, the tether, the supplies, the console |
| `interlock.md`, `trips.md` | `hw-base-safety` | the laser interlock chain; the trips that act without a processor |
| `maser-controller.md` | `hw-maser-driver` | controller, driver board and the coils of the maser magnet |
| `maser-detect.md`, `microwave-chain.md`, `micro-probe.md` | `hw-maser-detect` | detection path, the bought microwave modules, the micro-probe |

A file has one owner package at a time, and only that package changes it.

A bought module is finished when its wiring page names every connection by the conductor of `interfaces.yaml` it uses, and the parts list of its unit has its line. `python -m hwcheck spec interfaces` checks every number of `interfaces.yaml` against the design basis; a wiring page states no number that is not in that file or in the design basis.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../VERIFICATION.md).
