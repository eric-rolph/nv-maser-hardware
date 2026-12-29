# bom/head: parts lists of the head

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | head |
| State | empty: no file of the table exists yet |
| Requirements to meet | REQ-SYS-002, REQ-SYS-004, REQ-ELE-002 |

| File | Owner package | Holds |
|---|---|---|
| `mechanics.csv` | `hw-head-mech` | cubes, tray, housing, former, fasteners, fixtures |
| `electronics.csv` | `hw-head-electronics` | front-end board, capacitor cards, gradient board, screen, sensors, wiring |
| `SUMMARY.md` | generated | written by `python -m hwcheck bom --write-summary`; whoever changes a list regenerates it |

A file has one owner package, and only that package changes it. The folder was laid out by `hw-foundation`, which removed the parts lists, guides and boards of the retired concept.

No laser, switching converter, fan or RG316 cable may be on a list of this folder, and no steel or ferrite body above the volume limit of the design basis (REQ-SYS-004). The gate applies these rules to every line: see `bom/RULES.yaml`.

## Rules of a parts list

The columns, the statuses of a price and the parts that must not be on a list are in [bom/RULES.yaml](../RULES.yaml) and explained in [bom/README.md](../README.md). In short: every bought line needs a manufacturer part number, a vendor, a price with its currency and the day it was read, and a status. A line whose status is `unverified` is counted and listed in `SUMMARY.md`; it is never hidden. Nothing has been ordered.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
