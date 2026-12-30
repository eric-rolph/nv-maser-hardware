"""Collector of the red light at the free port of a beam tube: one turned, light-tight body.

The spigot enters the port by more than the overlap that REQ-LAS-001 asks of a joint, the
flange is screwed on, the detector closes the back through the lens-tube thread. Inside
stand, from the front, the lens on its shoulder, a ring, the filter, a ring.

    python generate_collector.py [--out-dir <folder>]
"""

import argparse
import sys
from pathlib import Path

import build123d as bd

from cadlib import brep, drawing
from hwcheck import spec

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect_params as params  # noqa: E402

NAME = "collector-body"
MATERIAL = "aluminium 6061-T6, black anodised"
C = params.COLLECTOR


def solid():
    overlap = spec.load().value("laser_joint_overlap_min_m") * 1000.0
    if C["spigot_length"] < overlap:
        raise ValueError(f"the spigot overlaps {C['spigot_length']} mm, {overlap} mm are asked for")

    def disc(diameter, z0, z1):
        return bd.Pos(0, 0, (z0 + z1) / 2) * bd.Cylinder(diameter / 2, z1 - z0)

    part = (
        disc(C["spigot_od"], -C["spigot_length"], 1.0)
        + disc(C["flange_od"], 0.0, C["flange_thickness"])
        + disc(C["body_od"], 1.0, C["length"])
    )
    part -= disc(C["spigot_id"], -C["spigot_length"] - 1, 0.0)
    part -= disc(C["aperture"], -1.0, C["shoulder_z"] + 1)
    part -= disc(C["thread_bore"], C["shoulder_z"], C["length"] + 1)
    for index in range(params.PORT_SCREW_COUNT):
        place = bd.Rot(0, 0, 45 + 360 / params.PORT_SCREW_COUNT * index) * bd.Pos(
            params.PORT_SCREW_PCD_MM / 2, 0, C["flange_thickness"] / 2
        )
        part -= place * bd.Cylinder(params.PORT_SCREW_CLEARANCE_MM / 2, C["flange_thickness"] + 2)
    return part


def sheet(part, basis_id: str) -> drawing.Sheet:
    page = drawing.Sheet(
        part=NAME,
        title="Collector body for the red light",
        material=MATERIAL,
        process="turned",
        tolerance_mm=0.1,
        basis_id=basis_id,
        scale=2.0,
    )
    # The view is drawn from the front end of the spigot, so that its name stands below it.
    spigot, shoulder, length = C["spigot_length"], C["shoulder_z"], C["length"]
    cut = page.view("section through the axis", at=(75.0, 215.0))
    cut.hatch([[(x, z + spigot) for x, z in loop] for loop in brep.section_loops(part, "XZ")])
    cut.line((0.0, -2.0), (0.0, spigot + length + 2.0), style="centre")
    cut.datum("A", (-C["flange_od"] / 2, spigot))
    cut.datum("B", (-C["spigot_od"] / 2, 4.0))
    cut.dimension(
        "overlap",
        (C["spigot_od"] / 2, 0.0),
        (C["spigot_od"] / 2, spigot),
        nominal_mm=spigot,
        tolerance_mm=0.1,
        datum="A",
        method="depth gauge",
        what="length of the spigot, overlap of the joint",
        offset_mm=-14.0,
    )
    cut.dimension(
        "length",
        (C["body_od"] / 2, spigot),
        (C["body_od"] / 2, spigot + length),
        nominal_mm=length,
        tolerance_mm=0.1,
        datum="A",
        method="height gauge",
        what="flange face to back face",
        offset_mm=-24.0,
    )
    cut.dimension(
        "shoulder",
        (-C["body_od"] / 2, spigot),
        (-C["body_od"] / 2, spigot + shoulder),
        nominal_mm=shoulder,
        tolerance_mm=0.1,
        datum="A",
        method="depth gauge",
        what="shoulder that the lens rests on",
        offset_mm=30.0,
    )
    top = page.view("top", at=(215.0, 190.0), scale=1.5)
    top.edges(*brep.view_edges(part, "top"))
    top.diameter(
        "thread-bore",
        (0.0, 0.0),
        C["thread_bore"] / 2,
        nominal_mm=C["thread_bore"],
        tolerance_mm=(0.0, 0.1),
        datum="B",
        method="bore gauge",
        what="bore before the thread is cut",
    )
    top.diameter(
        "spigot",
        (0.0, 0.0),
        C["spigot_od"] / 2,
        nominal_mm=C["spigot_od"],
        tolerance_mm=(-0.04, 0.0),
        datum="A",
        method="micrometer",
        what="spigot, slides into the port of 30 H8",
        angle_deg=200.0,
    )
    page.note(
        f"Outside diameters: flange {C['flange_od']} mm, {C['flange_thickness']} mm thick; body {C['body_od']} mm. "
        f"Bore of the spigot {C['spigot_id']} mm, aperture at the shoulder {C['aperture']} mm."
    )
    page.note(
        "Thread 1.035 inch - 40 (SM1) full length of the bore of 25.7 mm, from the back to the lens shoulder."
    )
    page.note(
        f"{params.PORT_SCREW_COUNT} holes {params.PORT_SCREW_CLEARANCE_MM} mm for M4 on a circle of "
        f"{params.PORT_SCREW_PCD_MM} mm."
    )
    page.note(
        "Black anodise inside and outside after the thread is cut; no bare metal in the bore."
    )
    return page


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    part = solid()
    print(brep.export(part, out, NAME))
    sheet(part, params.basis_id()).write(out / f"{NAME}.drawing.svg")


if __name__ == "__main__":
    main()
