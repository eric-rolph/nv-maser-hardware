# bom/maser-module: parts lists of the maser research module

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | maser research module |
| State | empty: no file of the table exists yet |
| Requirements to meet | REQ-ELE-005, REQ-PMP-006, REQ-MAG-001, REQ-GMD-007 |

| File | Owner package | Holds |
|---|---|---|
| `resonator.csv`, `optics.csv`, `enclosure.csv` | `hw-maser-module` | diamond, ceramic ring, rods, can; lasers and optics; cover, switches, sinks |
| `magnet.csv` | `hw-maser-magnet` | magnet bars, jig, shim cubes, coil wire |
| `interlock.csv` | `hw-base-safety` | interlock chain of the laser enclosure |
| `driver.csv` | `hw-maser-driver` | processor board and driver board of the shim and lock coils |
| `detect.csv`, `microwave.csv` | `hw-maser-detect` | detector and collection optics; synthesiser, amplifier, mixer, circulator |
| `SUMMARY.md` | generated | written by `python -m hwcheck bom --write-summary`; whoever changes a list regenerates it |

A file has one owner package, and only that package changes it. The folder was laid out by `hw-foundation`, which removed the parts lists, guides and boards of the retired concept.

The maser module is a research instrument in its own chassis. Nothing on these lists belongs to the imaging path.

## Rules of a parts list

The columns, the statuses of a price and the parts that must not be on a list are in [bom/RULES.yaml](../RULES.yaml) and explained in [bom/README.md](../README.md). In short: every bought line needs a manufacturer part number, a vendor, a price with its currency and the day it was read, and a status. A line whose status is `unverified` is counted and listed in `SUMMARY.md`; it is never hidden. Nothing has been ordered.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
