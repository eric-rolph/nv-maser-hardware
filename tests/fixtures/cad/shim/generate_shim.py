"""Fixture of the harness: a shim cut from sheet by laser, with its flat outline.

Not a part of the device: its sizes are made up. A part cut from sheet has a
DXF outline beside its drawing, written from the same numbers.

    python generate_shim.py [--out-dir <folder>]
"""

import argparse
from pathlib import Path

from cadlib import drawing
from hwcheck import spec

# Made-up sizes of the fixture, in millimetres.
LENGTH, WIDTH, THICKNESS, HOLE = 30.0, 20.0, 1.0, 6.0


def scad() -> str:
    return (
        "// Written by generate_shim.py: do not edit.\n"
        f"linear_extrude(height = {THICKNESS:g})\n"
        "    difference() {\n"
        f"        square([{LENGTH:g}, {WIDTH:g}]);\n"
        f"        translate([{LENGTH / 2:g}, {WIDTH / 2:g}]) circle(d = {HOLE:g}, $fn = 96);\n"
        "    }\n"
    )


def sheet(basis_id: str) -> drawing.Sheet:
    page = drawing.Sheet(
        part="shim",
        title="Laser-cut shim (fixture of the harness)",
        material="polyimide sheet",
        process="laser-cut",
        tolerance_mm=0.2,
        basis_id=basis_id,
        scale=2.0,
    )
    top = page.view("top", at=(40.0, 130.0))
    top.rect(0.0, 0.0, LENGTH, WIDTH)
    top.circle((LENGTH / 2.0, WIDTH / 2.0), HOLE / 2.0)
    top.datum("A", (0.0, WIDTH / 2.0))
    top.dimension(
        "length",
        (0.0, 0.0),
        (LENGTH, 0.0),
        nominal_mm=LENGTH,
        tolerance_mm=0.2,
        datum="A",
        method="caliper",
        what="length of the outline",
        offset_mm=-12.0,
    )
    top.diameter(
        "hole",
        (LENGTH / 2.0, WIDTH / 2.0),
        HOLE / 2.0,
        nominal_mm=HOLE,
        tolerance_mm=0.15,
        datum="A",
        method="pin gauge",
        what="hole for the screw",
        angle_deg=60.0,
        leader_mm=22.0,
    )
    # Every other size and place: the general tolerance holds.
    top.size((LENGTH, 0.0), (LENGTH, WIDTH), nominal_mm=WIDTH, offset_mm=-12.0)
    top.size((0.0, WIDTH), (LENGTH / 2.0, WIDTH), nominal_mm=LENGTH / 2.0, offset_mm=8.0)
    top.size((0.0, WIDTH / 2.0), (0.0, WIDTH), nominal_mm=WIDTH / 2.0, offset_mm=12.0)
    front = page.view("front", at=(40.0, 180.0))
    front.rect(0.0, 0.0, LENGTH, THICKNESS)
    front.size((LENGTH, 0.0), (LENGTH, THICKNESS), nominal_mm=THICKNESS, offset_mm=-12.0)
    page.note(f"Cut from sheet of {THICKNESS:g} mm. Fixture of the gate. Not a part of the device.")
    return page


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    (out / "shim.scad").write_text(scad(), encoding="utf-8", newline="\n")
    sheet(spec.load()["basis_id"]).write(out / "shim.drawing.svg")
    drawing.write_dxf(
        out / "shim.dxf",
        polylines=[([(0.0, 0.0), (LENGTH, 0.0), (LENGTH, WIDTH), (0.0, WIDTH)], True)],
        circles=[((LENGTH / 2.0, WIDTH / 2.0), HOLE / 2.0)],
    )


if __name__ == "__main__":
    main()
