# assembly: assembly guides

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | all units |
| State | empty: no file of the table exists yet |
| Requirements to meet | REQ-PLT-011, REQ-PLT-013, REQ-MAG-003, REQ-MAG-006, REQ-SYS-010 |

| File | Owner package | Holds |
|---|---|---|
| `README.md` | `hw-foundation`, then `hw-procedures` | this page |
| every other `*.md` | `hw-procedures` | the guides: head magnet, head, base unit, maser magnet, resonator and diamond, optics and enclosure |
| `data/head_forces.yaml` | `hw-head-mech` | forces on cubes and chains of the plate, from the twin's exports |
| `data/magnet_forces.yaml` | `hw-maser-magnet` | forces on bars and half-stacks of the maser magnet, from the twin's exports |

A file has one owner package, and only that package changes it. The folder was laid out by `hw-foundation`, which removed the parts lists, guides and boards of the retired concept.

A guide is finished when every force, order of steps and safe distance it states comes from a file under `data/` or from the design basis, and it names the hazards of the step before the step. The guide of the retired concept was removed; nothing here has been assembled.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../docs/VERIFICATION.md).
