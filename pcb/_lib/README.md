# pcb/_lib: symbols, footprints and the writer of the board generators

Owner package: `hw-gate`

| | |
|---|---|
| Unit | all units |
| State | the writer, the symbols and the footprints are written and tested on two fixture boards; no board of the device uses them yet |
| Requirements to meet | REQ-SYS-009 |

Only the owner package writes in this folder; the board packages that follow (`hw-head-electronics` first) may add to it as owners of the shared files of their wave. It is installed as the Python package `pcblib` (see `pyproject.toml`). It holds no design number: a generator passes in what it reads from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

| Module | Holds | Names a generator uses |
|---|---|---|
| `pcblib.writer` | a circuit as data, written as a KiCad project: schematic, board, project file and the library of exactly the symbols and footprints the board uses | `Circuit`, `Circuit.part`, `Circuit.net`, `Circuit.not_connected`, `Circuit.text`, `Board`, `Board.place`, `Board.pad`, `Board.track`, `Board.via`, `Board.zone`, `Board.net_class`, `HouseLimits`, `HOUSE_LIMITS`, `write`, `files` |
| `pcblib.symbols` | schematic symbols as functions | `resistor`, `capacitor`, `capacitor_polarised`, `inductor`, `diode`, `pin_diode`, `thermistor`, `fuse`, `source`, `device`, `transistor`, `connector`, `coax`, `power_flag` |
| `pcblib.footprints` | land patterns as functions, every size a parameter | `chip` (0603 to 2512), `sod`, `sot23`, `sc70`, `soic`, `gullwing`, `dpak2`, `to220`, `inline`, `pin_header`, `dip`, `coax_vertical`, `module`, `two_pin_tht` |
| `models/` | device cards of the circuit simulator, each with where it comes from | see [models/README.md](models/README.md) |

These names are stable: a design package may rely on them.

**A project written by `pcblib.writer` names no library outside its own folder.** The symbols and footprints of a board are written beside it (`<board>.kicad_sym`, `<board>.pretty/`) with the two tables that point KiCad to them, so the board opens and passes KiCad's checks on a machine without any KiCad library package; the case `::library` holds every KiCad file to that.

**The default sizes of a land pattern are those of the KiCad footprint library**, version 10.0.9, read from its files on 2026-12-29; each function names the file. They are that library's IPC-7351 nominal patterns and a starting point, not the data sheet of a part: check every part against its own data sheet and pass the sizes that differ. A symbol states no part either: which pin number is the gate of a transistor comes from the data sheet, through the generator. Patterns without a default (`module`, `two_pin_tht`, a coaxial jack other than the SMA one) take every size from the data sheet, which their `source` argument names.

**A part with a wrong way round has a mark at pad 1**, on the silkscreen beside the body and on the assembly layer: a bar for a cathode, a plus for a positive lead, a dot for pin 1. Patterns with more than two pins and the small-outline diodes have it by themselves. A chip or a leaded part with a polarity asks for it: `chip("0805", mark=footprints.CATHODE)`, `two_pin_tht(..., mark=footprints.PLUS)`. The writer refuses a diode, a polarised capacitor or any part of three or more pins on a pattern without a mark.

**The rule check knows what a board house can make.** `Board(copper_layers=2, copper_oz=1)` writes the smallest track, gap, ring, hole and distances of `HOUSE_LIMITS` into the project; the source and the day it was read stand beside the table. They are limits, not targets: the defaults of a board (0.25 mm tracks, 0.2 mm gaps) are well above them. `Board.net_class("HV", ["DRAIN"], clearance=1.5, track_width=1.0)` gives some nets more; which distance a voltage needs is for the board package to state with its source.

## A part of your own

A symbol or a footprint that only one board needs is built in the generator of that board, in its own folder, with the same functions: `symbols.device("OPTO", left, right)` for a box with named pins, `footprints.module(name, pins, drill=..., pad=..., body=..., source="<data sheet, page, day read>")` for a land pattern. The writer puts it into the library of that board like any other. Give it a name that no pattern of this folder has. If a second board needs it, it moves here.

Complete examples to copy: [tests/fixtures/boards](../../tests/fixtures/boards/README.md).

## Limits of the writer

It does not route: tracks, vias and zones are given by the generator as lists of points. Every part stands on the front side. The schematic joins pins by net labels, not by drawn wires, and every symbol with more than two pins is a box. The files are in the format of KiCad 8, which KiCad 10 reads.

## When it is finished

The library is finished for a board when that board's generator produces its schematic and layout through it and the gate's cases for the board pass.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
