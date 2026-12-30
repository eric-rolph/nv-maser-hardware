"""Fixture of the harness: a printed block with a slot, drawn with OpenSCAD.

Not a part of the device: its sizes are made up. It shows the whole route of
a printed or cast part: the model as OpenSCAD text and its dimensioned
drawing, both written from the same numbers.

    python generate_block.py [--out-dir <folder>]
"""

import argparse
from pathlib import Path

from cadlib import drawing
from hwcheck import spec

# Made-up sizes of the fixture, in millimetres. A generator of the device
# reads its sizes from the design basis: spec.load().value("<key>") * 1000.0.
LENGTH, WIDTH, HEIGHT = 30.0, 20.0, 10.0
SLOT_WIDTH, SLOT_DEPTH = 6.0, 4.0


def scad() -> str:
    left = (LENGTH - SLOT_WIDTH) / 2.0
    return (
        "// Written by generate_block.py: do not edit.\n"
        "difference() {\n"
        f"    cube([{LENGTH:g}, {WIDTH:g}, {HEIGHT:g}]);\n"
        f"    translate([{left:g}, -1, {HEIGHT - SLOT_DEPTH:g}])\n"
        f"        cube([{SLOT_WIDTH:g}, {WIDTH + 2:g}, {SLOT_DEPTH + 1:g}]);\n"
        "}\n"
    )


def sheet(basis_id: str) -> drawing.Sheet:
    page = drawing.Sheet(
        part="block",
        title="Printed block with a slot (fixture of the harness)",
        material="PLA",
        process="fdm",
        tolerance_mm=0.5,
        basis_id=basis_id,
        scale=2.0,
    )
    left = (LENGTH - SLOT_WIDTH) / 2.0
    floor = HEIGHT - SLOT_DEPTH
    front = page.view("front", at=(40.0, 110.0))
    front.polyline(
        [
            (0.0, 0.0),
            (LENGTH, 0.0),
            (LENGTH, HEIGHT),
            (left + SLOT_WIDTH, HEIGHT),
            (left + SLOT_WIDTH, floor),
            (left, floor),
            (left, HEIGHT),
            (0.0, HEIGHT),
        ],
        closed=True,
    )
    front.datum("A", (0.0, HEIGHT / 2.0))
    front.datum("B", (LENGTH / 4.0, 0.0))
    front.dimension(
        "length",
        (0.0, 0.0),
        (LENGTH, 0.0),
        nominal_mm=LENGTH,
        tolerance_mm=0.5,
        datum="A",
        method="caliper",
        what="length over the two end faces",
        offset_mm=-12.0,
    )
    front.dimension(
        "slot-width",
        (left, HEIGHT),
        (left + SLOT_WIDTH, HEIGHT),
        nominal_mm=SLOT_WIDTH,
        tolerance_mm=(0.0, 1.0),
        datum="A",
        method="gauge block",
        what="width of the slot, never under size",
        offset_mm=18.0,
    )
    front.dimension(
        "floor",
        (LENGTH, 0.0),
        (LENGTH, floor),
        nominal_mm=floor,
        tolerance_mm=0.5,
        datum="B",
        method="depth gauge",
        what="material left under the slot",
        offset_mm=-26.0,
    )
    # Every other size and place: the general tolerance holds.
    front.size((LENGTH, 0.0), (LENGTH, HEIGHT), nominal_mm=HEIGHT, offset_mm=-12.0)
    front.size((0.0, HEIGHT), (left, HEIGHT), nominal_mm=left, offset_mm=10.0)
    top = page.view("top", at=(40.0, 200.0))
    top.rect(0.0, 0.0, LENGTH, WIDTH)
    top.line((left, 0.0), (left, WIDTH))
    top.line((left + SLOT_WIDTH, 0.0), (left + SLOT_WIDTH, WIDTH))
    top.size((LENGTH, 0.0), (LENGTH, WIDTH), nominal_mm=WIDTH, offset_mm=-12.0)
    page.note("The slot runs through the whole width.")
    page.note("Fixture of the gate. Not a part of the device.")
    return page


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    (out / "block.scad").write_text(scad(), encoding="utf-8", newline="\n")
    sheet(spec.load()["basis_id"]).write(out / "block.drawing.svg")


if __name__ == "__main__":
    main()
