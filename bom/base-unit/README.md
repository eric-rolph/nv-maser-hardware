# bom/base-unit: parts lists of the base unit

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | base unit |
| State | the lists of `hw-base-unit` exist: `console.csv`, `gradient-amp.csv`, `rf-amplifier.csv`, `supplies.csv`, `enclosure.csv`, `tether.csv`; those of `hw-base-safety` do not yet |
| Requirements to meet | REQ-SYS-006, REQ-RCV-009, REQ-ELE-003, REQ-SAF-008 |

| File | Owner package | Holds |
|---|---|---|
| `safety.csv`, `gain.csv` | `hw-base-safety` | trip board; gain block and reference channel |
| every other `*.csv` | `hw-base-unit` | console, RF amplifier, gradient amplifier, supplies, tether |
| `SUMMARY.md` | generated | written by `python -m hwcheck bom --write-summary` |

A file has one owner package, and only that package changes it. The folder was laid out by `hw-foundation`, which removed the parts lists, guides and boards of the retired concept.

The base unit is built from bought modules and two small boards. A bought module has a wiring page under `docs/wiring/` besides its line here.

## Rules of a parts list

The columns, the statuses of a price and the parts that must not be on a list are in [bom/RULES.yaml](../RULES.yaml) and explained in [bom/README.md](../README.md). In short: every bought line needs a manufacturer part number, a vendor, a price with its currency and the day it was read, and a status. A line whose status is `unverified` is counted and listed in `SUMMARY.md`; it is never hidden. Nothing has been ordered.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
