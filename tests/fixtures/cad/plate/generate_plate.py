"""Fixture of the harness: a milled plate with a bore, modelled with the solid kernel.

Not a part of the device: its sizes are made up. It shows the whole route of
a machined part: the solid, its STEP file and mesh, and a drawing whose
views are projections of that solid.

    python generate_plate.py [--out-dir <folder>]
"""

import argparse
from pathlib import Path

import build123d as bd

from cadlib import brep, drawing
from hwcheck import spec

# Made-up sizes of the fixture, in millimetres. A generator of the device
# reads its sizes from the design basis: spec.load().value("<key>") * 1000.0.
LENGTH, WIDTH, THICKNESS, BORE = 40.0, 24.0, 6.0, 8.0


def solid():
    centre = bd.Pos(LENGTH / 2.0, WIDTH / 2.0, THICKNESS / 2.0)
    return centre * bd.Box(LENGTH, WIDTH, THICKNESS) - centre * bd.Cylinder(BORE / 2.0, THICKNESS)


def sheet(plate, basis_id: str) -> drawing.Sheet:
    page = drawing.Sheet(
        part="plate",
        title="Milled plate with a bore (fixture of the harness)",
        material="PEEK",
        process="cnc-plastic",
        tolerance_mm=0.1,
        basis_id=basis_id,
        scale=2.0,
    )
    top = page.view("top", at=(40.0, 120.0))
    top.edges(*brep.view_edges(plate, "top"))
    top.datum("A", (0.0, WIDTH / 2.0))
    top.dimension(
        "length",
        (0.0, 0.0),
        (LENGTH, 0.0),
        nominal_mm=LENGTH,
        tolerance_mm=0.05,
        datum="A",
        method="caliper",
        what="length over the two end faces",
        offset_mm=-12.0,
    )
    top.diameter(
        "bore",
        (LENGTH / 2.0, WIDTH / 2.0),
        BORE / 2.0,
        nominal_mm=BORE,
        tolerance_mm=(0.0, 0.04),
        datum="A",
        method="pin gauge",
        what="bore for the dowel, never under size",
        angle_deg=60.0,
        leader_mm=24.0,
    )
    # Every other size and place: the general tolerance holds.
    top.size((LENGTH, 0.0), (LENGTH, WIDTH), nominal_mm=WIDTH, offset_mm=-12.0)
    top.size((0.0, WIDTH), (LENGTH / 2.0, WIDTH), nominal_mm=LENGTH / 2.0, offset_mm=8.0)
    top.size((0.0, WIDTH / 2.0), (0.0, WIDTH), nominal_mm=WIDTH / 2.0, offset_mm=12.0)
    # Section through the axis of the bore, drawn in place of the front view.
    cut = page.view("section through the bore", at=(40.0, 190.0))
    cut.hatch(brep.section_loops(plate, "XZ", offset_mm=-WIDTH / 2.0))
    cut.datum("B", (LENGTH / 4.0, 0.0))
    cut.dimension(
        "thickness",
        (LENGTH, 0.0),
        (LENGTH, THICKNESS),
        nominal_mm=THICKNESS,
        tolerance_mm=0.05,
        datum="B",
        method="micrometer",
        what="thickness over the two large faces",
        offset_mm=-12.0,
    )
    page.note("The bore goes through the whole thickness.")
    page.note("Fixture of the gate. Not a part of the device.")
    return page


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    plate = solid()
    brep.export(plate, out, "plate")
    sheet(plate, spec.load()["basis_id"]).write(out / "plate.drawing.svg")


if __name__ == "__main__":
    main()
