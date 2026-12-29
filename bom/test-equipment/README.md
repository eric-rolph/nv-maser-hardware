# bom/test-equipment: parts lists of the test equipment

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | test equipment |
| State | empty: no file of the table exists yet |
| Requirements to meet | REQ-SYS-010 |

| File | Owner package | Holds |
|---|---|---|
| `head.csv` | `hw-procedures-head` | instruments and consumables that the bench procedures of the head and the base unit name, with the accuracy each procedure needs |
| `maser.csv` | `hw-procedures-maser` | the same for the procedures of the maser research module |
| `micro-probe.csv` | `hw-maser-detect` | the micro-probe for the field of the maser magnet |
| `SUMMARY.md` | generated | written by `python -m hwcheck bom --write-summary` |

A file has one owner package, and only that package changes it. The folder was laid out by `hw-foundation`, which removed the parts lists, guides and boards of the retired concept.

A field probe for the assembly of the magnets belongs here. It is test equipment, not part of a unit.

## Rules of a parts list

The columns, the statuses of a price and the parts that must not be on a list are in [bom/RULES.yaml](../RULES.yaml) and explained in [bom/README.md](../README.md). In short: every bought line needs a manufacturer part number, a vendor, a price with its currency and the day it was read, and a status. A line whose status is `unverified` is counted and listed in `SUMMARY.md`; it is never hidden. Nothing has been ordered.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
