"""The made parts of the NMR micro-probe: former, stem and the adapter to the stage.

Coordinates of all three: z along the bore of the magnet, 0 at the centre of the coil.

    python generate_probe.py [--out-dir <folder>]
"""

import argparse
import sys
from pathlib import Path

import build123d as bd

from cadlib import brep, drawing
from hwcheck import spec

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect_params as params  # noqa: E402

F, S, A, P, B = params.FORMER, params.STEM, params.ADAPTER, params.PROBE, params.BOARD


def check_travel() -> float:
    """The probe reaches every point of the map without touching the shim cubes; the air left."""
    extent = max(spec.load().value("shim_map_half_extent_m")) * 1000.0
    free = params.basis("res_free_cylinder_in_magnet_min_m") * 1000.0
    air = free / 2 - max(F["nose_od"], S["od"]) / 2 - extent * 2**0.5
    if air < 1.0:
        raise ValueError(f"only {air:.2f} mm between the probe and the shim cubes")
    return air


def rod(diameter, z0, z1, x=0.0, y=0.0):
    return bd.Pos(x, y, (z0 + z1) / 2) * bd.Cylinder(diameter / 2, z1 - z0)


def former():
    half = F["nose_length"] / 2
    back = half + F["spigot_length"]
    slot_front = back - F["slot_depth"]
    part = rod(F["nose_od"], -half, half) + rod(F["spigot_od"], half - 1, back)
    part -= bd.Box(30, F["bay_width"], F["bay_length"])
    part -= rod(F["capillary_hole"], -half - 1, slot_front + 1)
    part -= bd.Pos(0, 0, slot_front + 10) * bd.Box(30, F["slot_width"], 20)
    for side in (-1, 1):
        part -= rod(F["lead_hole"], 0, slot_front + 1, x=side * P["lead_spacing"] / 2)
    return part


def stem():
    z0 = F["nose_length"] / 2
    return rod(S["od"], z0, z0 + S["length"]) - rod(S["id"], z0 - 1, z0 + S["length"] + 1)


def adapter():
    """Own coordinates: x across, y up from the stage, z along the stem from the front face."""
    width, thick, depth = A["base"]
    part = bd.Pos(0, thick / 2, depth / 2) * bd.Box(width, thick, depth)
    part += bd.Pos(0, A["height"] / 2, depth / 2) * bd.Box(A["block_width"], A["height"], depth)
    part -= rod(A["bore"], -1, depth + 1, y=A["axis_height"])
    top = (A["axis_height"] + A["height"]) / 2 + 1
    part -= bd.Pos(0, top, depth / 2) * bd.Box(
        A["slit"], A["height"] - A["axis_height"] + 2, depth + 2
    )
    along_x = bd.Rot(0, 90, 0)
    for z in (depth * 0.25, depth * 0.75):
        for sign, bore in ((-1, A["clamp_tap"]), (1, A["clamp_clearance"])):
            part -= bd.Pos(sign * 10, A["clamp_height"], z) * along_x * bd.Cylinder(bore / 2, 20)
    upright = bd.Rot(90, 0, 0)
    for side in (-1, 1):
        x = side * A["slot_pitch"] / 2
        part -= bd.Pos(x, thick / 2, depth / 2) * bd.Box(
            A["slot_length"], thick + 2, A["slot_width"]
        )
        for end in (-1, 1):
            part -= (
                bd.Pos(x + end * A["slot_length"] / 2, thick / 2, depth / 2)
                * upright
                * bd.Cylinder(A["slot_width"] / 2, thick + 2)
            )
    return part


def page(name, title, material, process, tolerance, scale):
    return drawing.Sheet(
        part=name,
        title=title,
        material=material,
        process=process,
        tolerance_mm=tolerance,
        basis_id=params.basis_id(),
        scale=scale,
    )


def former_sheet(part):
    p = page(
        "probe-former",
        "Former of the micro-probe with the coil bay",
        "PCTFE rod (Kel-F), unfilled",
        "cnc-plastic",
        0.05,
        5.0,
    )
    half = F["nose_length"] / 2
    # The sections are drawn from the front end of the nose, so that their names stand below.
    shoulder, end, bay = 2 * half, 2 * half + F["spigot_length"], F["bay_length"] / 2

    def raised(plane):
        return [[(u, z + half) for u, z in loop] for loop in brep.section_loops(part, plane)]

    cut = p.view("section across the bay", at=(70.0, 200.0))
    cut.hatch(raised("XZ"))
    cut.line((0.0, -1.5), (0.0, end + 1.5), style="centre")
    cut.datum("A", (-F["nose_od"] / 2, shoulder))
    cut.datum("B", (-F["nose_od"] / 2, 1.5))
    cut.dimension(
        "coil-centre",
        (F["nose_od"] / 2, half),
        (F["nose_od"] / 2, shoulder),
        nominal_mm=half,
        tolerance_mm=0.05,
        datum="A",
        method="optical comparator",
        what="shoulder to the middle of the bay",
        offset_mm=-10.0,
    )
    cut.dimension(
        "spigot-length",
        (F["spigot_od"] / 2, shoulder),
        (F["spigot_od"] / 2, end),
        nominal_mm=F["spigot_length"],
        tolerance_mm=0.05,
        datum="A",
        method="caliper",
        what="length of the spigot in the stem",
        offset_mm=-16.0,
    )
    side = p.view("section across the slot", at=(165.0, 200.0))
    side.hatch(raised("YZ"))
    side.dimension(
        "bay",
        (F["bay_width"] / 2, half - bay),
        (F["bay_width"] / 2, half + bay),
        nominal_mm=F["bay_length"],
        tolerance_mm=0.05,
        datum="A",
        method="optical comparator",
        what="length of the bay for the coil",
        offset_mm=-24.0,
    )
    side.dimension(
        "board-slot",
        (-F["slot_width"] / 2, end),
        (F["slot_width"] / 2, end),
        nominal_mm=F["slot_width"],
        tolerance_mm=(0.0, 0.1),
        datum="B",
        method="pin gauge",
        what="slot for the edge of the board",
        offset_mm=8.0,
    )
    top = p.view("top", at=(285.0, 130.0), scale=4.0)
    top.edges(*brep.view_edges(part, "top"))
    top.diameter(
        "capillary-hole",
        (0.0, 0.0),
        F["capillary_hole"] / 2,
        nominal_mm=F["capillary_hole"],
        tolerance_mm=(0.0, 0.04),
        datum="B",
        method="pin gauge",
        what="hole for the capillary, on the axis within 0.02",
        leader_mm=30.0,
    )
    top.diameter(
        "spigot",
        (0.0, 0.0),
        F["spigot_od"] / 2,
        nominal_mm=F["spigot_od"],
        tolerance_mm=(-0.05, 0.0),
        datum="B",
        method="micrometer",
        what="spigot, glued into the stem",
        angle_deg=200.0,
    )
    p.note(
        f"Nose {F['nose_od']} mm, bay {F['bay_width']} mm wide and open to both sides, slot {F['slot_depth']} mm deep."
    )
    p.note(
        f"Two lead holes {F['lead_hole']} mm, {P['lead_spacing']} mm apart, from the bay into the slot."
    )
    p.note(
        "Machine dry, clean in isopropanol: no oil, no marker, no metal chips in the bay (they carry protons or magnetise)."
    )
    p.note(
        f"Coil: {P['coil_turns']} turns of enamelled copper {P['wire']} mm over {P['coil_length']} mm on the capillary, "
        "centred in the bay; fixed with cyanoacrylate at both ends."
    )
    return p


def stem_sheet(part):
    p = page(
        "probe-stem",
        "Stem of the micro-probe",
        "glass-epoxy tube (G10/FR4)",
        "cnc-plastic",
        0.2,
        1.0,
    )
    z0, z1 = F["nose_length"] / 2, F["nose_length"] / 2 + S["length"]
    cut = p.view("section y = 0 (x to the right, z up)", at=(60.0, 240.0))
    cut.hatch(brep.section_loops(part, "XZ"))
    cut.line((0.0, z0 - 5), (0.0, z1 + 5), style="centre")
    cut.datum("A", (-S["od"] / 2, z0))
    cut.dimension(
        "length",
        (S["od"] / 2, z0),
        (S["od"] / 2, z1),
        nominal_mm=S["length"],
        tolerance_mm=0.2,
        datum="A",
        method="caliper",
        what="length, ends square",
        offset_mm=-14.0,
    )
    top = p.view("top", at=(180.0, 200.0), scale=4.0)
    top.edges(*brep.view_edges(part, "top"))
    top.datum("B", (0.0, -S["od"] / 2))
    top.diameter(
        "outside",
        (0.0, 0.0),
        S["od"] / 2,
        nominal_mm=S["od"],
        tolerance_mm=(-0.1, 0.0),
        datum="A",
        method="micrometer",
        what="outside, sits in the clamp of the adapter",
    )
    top.diameter(
        "inside",
        (0.0, 0.0),
        S["id"] / 2,
        nominal_mm=S["id"],
        tolerance_mm=(0.0, 0.1),
        datum="B",
        method="pin gauge",
        what="inside, takes the spigot and the board",
        angle_deg=200.0,
        leader_mm=20.0,
    )
    p.note(
        "Cut from bought tube; ends square to the outside within 0.05 mm. Seal the cut ends with epoxy."
    )
    return p


def adapter_sheet(part):
    p = page(
        "probe-stage-adapter",
        "Clamp of the stem on the three-axis stage",
        "aluminium 6061-T6",
        "cnc-metal",
        0.1,
        1.5,
    )
    width, thick, depth = A["base"]
    # The part is drawn with y up: seen along z, x to the right.
    front = p.view("section through a clamp screw", at=(85.0, 130.0))
    front.hatch(brep.section_loops(part, "XY", offset_mm=depth * 0.25))
    front.datum("A", (-width / 2 + 6, 0.0))
    front.datum("B", (-A["block_width"] / 2, 15.0))
    front.dimension(
        "axis-height",
        (width / 2, 0.0),
        (width / 2, A["axis_height"]),
        nominal_mm=A["axis_height"],
        tolerance_mm=0.05,
        datum="A",
        method="height gauge",
        what="axis of the bore over the seat",
        offset_mm=-10.0,
    )
    front.diameter(
        "bore",
        (0.0, A["axis_height"]),
        A["bore"] / 2,
        nominal_mm=A["bore"],
        tolerance_mm=(0.0, 0.05),
        datum="A",
        method="pin gauge",
        what="bore for the stem, before the slit is cut",
        angle_deg=160.0,
        leader_mm=30.0,
    )
    front.dimension(
        "base-width",
        (-width / 2, 0.0),
        (width / 2, 0.0),
        nominal_mm=width,
        tolerance_mm=0.1,
        datum="B",
        method="caliper",
        what="width of the base",
        offset_mm=-18.0,
    )
    right = p.view("right", at=(60.0, 245.0))
    # view "right" shows y to the right and z up
    right.edges(*brep.view_edges(part, "right"))
    right.dimension(
        "depth",
        (0.0, 0.0),
        (0.0, depth),
        nominal_mm=depth,
        tolerance_mm=0.1,
        datum="A",
        method="caliper",
        what="depth of the clamp along the stem",
        offset_mm=10.0,
    )
    p.note(
        f"Base {A['base'][1]} mm thick, block {A['block_width']} mm wide and {A['height']} mm high, slit {A['slit']} mm."
    )
    p.note(
        f"Two clamp screws M4 at height {A['clamp_height']} mm: tap {A['clamp_tap']} mm on the left, "
        f"clearance {A['clamp_clearance']} mm on the right of the slit."
    )
    p.note(
        f"Two slots {A['slot_width']} mm for M6, {A['slot_length']} mm between end centres, "
        f"{A['slot_pitch']} mm apart, in the middle of the depth."
    )
    p.note(
        "Screws of brass or of stainless steel A4: the clamp stands more than 60 mm outside the magnet."
    )
    return p


PARTS = {
    "probe-former": (former, former_sheet),
    "probe-stem": (stem, stem_sheet),
    "probe-stage-adapter": (adapter, adapter_sheet),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    print(f"air to the shim cubes at the corner of the map: {check_travel():.2f} mm")
    for name, (build, draw) in PARTS.items():
        part = build()
        print(name, brep.export(part, out, name))
        draw(part).write(out / f"{name}.drawing.svg")


if __name__ == "__main__":
    main()
