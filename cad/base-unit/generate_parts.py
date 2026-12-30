"""The made parts of the base unit: panels, plates, posts and the clamp of the tether.

Seven parts, each as a STEP file and a dimensioned drawing. Every size comes from
``base_unit_params.py``, where the source of each stands: the enclosure and the bought modules
have the sizes of their data sheets, and nothing here is a design number of the device.
The title block names the design basis (``hwcheck.spec``).

    python generate_parts.py [--out-dir <folder>]
"""

import argparse
from pathlib import Path

import build123d as bd
import base_unit_params as p
from cadlib import brep, drawing
from hwcheck import spec

HERE = Path(__file__).resolve().parent
ALUMINIUM = "aluminium 5052-H32 or 6061-T6"
POM = "polyoxymethylene (POM-C), natural"
EDGE = p.SIDE_T  # the panels reach over the side walls ...
LOWER = p.COVER_T  # ... and over the bottom cover


def on_panel(place):
    """From (x, z) of the enclosure to the panel, whose origin is its lower left corner."""
    return place[0] + EDGE, place[1] + LOWER


def on_plate(place):
    return place[0] - p.PLATE_X, place[1] - p.PLATE_Y


def on_deck(place):
    return place[0] - p.DECK_X, place[1] - p.DECK_Y


def slab(width, height, thickness):
    return bd.Pos(width / 2, height / 2, thickness / 2) * bd.Box(width, height, thickness)


def hole(place, diameter, thickness):
    return bd.Pos(place[0], place[1], thickness / 2) * bd.Cylinder(diameter / 2, 3 * thickness)


def window(place, size, thickness):
    return bd.Pos(place[0], place[1], thickness / 2) * bd.Box(size[0], size[1], 3 * thickness)


def cut(body, tools):
    for tool in tools:
        body = body - tool
    return body


# --------------------------------------------------------------------------- #
# the solids, each in its own coordinates: lower left corner at the origin, z up
# --------------------------------------------------------------------------- #


def front_panel():
    t = p.PANEL_T
    clamp = [(p.TETHER_XZ[0] + s * p.CLAMP_SCREW_X, p.TETHER_XZ[1] - 12.0) for s in (-1, 1)]
    return cut(
        slab(p.ENCLOSURE_W, p.ENCLOSURE_H, t),
        [
            hole(on_panel(p.TETHER_XZ), p.TETHER_HOLE_D, t),
            hole(on_panel(p.STOP_XZ), p.STOP_D, t),
            hole(on_panel(p.RESET_XZ), p.RESET_D, t),
            *(hole(on_panel(place), p.LED_D, t) for place in p.LEDS_XZ),
            *(hole(on_panel(place), 4.5, t) for place in clamp),
        ],
    )


def rear_panel():
    t = p.PANEL_T
    inlet = on_panel(p.INLET_XZ)
    pocket = bd.Pos(inlet[0], inlet[1], t) * bd.Box(*p.INLET_POCKET, 2 * p.INLET_POCKET_DEPTH)
    return cut(
        slab(p.ENCLOSURE_W, p.ENCLOSURE_H, t),
        [
            window(inlet, p.INLET_CUT, t),
            pocket,
            hole(on_panel(p.EARTH_XZ), p.EARTH_D, t),
            window(on_panel(p.LAN_XZ), p.LAN_CUT, t),
            *(hole(on_panel(place), p.PORT_D, t) for place in p.PORTS_XZ),
            *(window(on_panel(place), p.VENT_SIZE, t) for place in p.VENTS_XZ),
        ],
    )


def mounting_plate():
    t = p.PLATE_T
    supplies = [h for name in ("supply_gradient", "supply_rf", "supply_console") for h in p.supply_holes(name)]
    return cut(
        slab(p.PLATE_W, p.PLATE_D, t),
        [
            *(hole(on_plate(h), 4.5, t) for h in supplies),
            *(hole(on_plate(h), 3.2, t) for h in p.analogue_supply_holes()),
            *(window(on_plate(h), (12.0, 4.0), t) for h in p.strap_slots()),
            hole(on_plate(p.PLACES["transformer"]), 8.5, t),
            *(hole(on_plate(h), 4.5, t) for h in p.bucking_transformer_holes()),
            *(hole(on_plate(h), 4.5, t) for h in p.POST_XY),
            *(hole(on_plate(h), 4.5, t) for h in p.PLATE_FIXING_XY),
        ],
    )


def deck_plate():
    t = p.DECK_T
    return cut(
        slab(p.DECK_W, p.DECK_D, t),
        [
            *(hole(on_deck(h), 4.5, t) for h in p.POST_XY),
            *(hole(on_deck(h), p.TAP_M4, t) for h in p.gradient_board_holes()),
            *(hole(on_deck(h), p.TAP_M3, t) for name in ("safety_board", "gain_board") for h in p.reserved_board_holes(name)),
            *(hole(on_deck(h), 4.5, t) for h in p.console_box_holes()),
        ],
    )


def deck_post():
    length = p.DECK_STANDOFF
    body = bd.Pos(0, 0, length / 2) * bd.Cylinder(p.POST_D / 2, length)
    return cut(body, [bd.Pos(0, 0, z) * bd.Cylinder(p.TAP_M4 / 2, 24.0) for z in (0.0, length)])


def _bore(axis_z):
    """The bore of the clamp, along y."""
    return bd.Pos(p.CLAMP[0] / 2, p.CLAMP[1] / 2, axis_z) * bd.Rot(90, 0, 0) * bd.Cylinder(p.CLAMP_BORE_D / 2, 60.0)


def tether_clamp_base():
    """Lower half. Its front face (y = 0) stands against the panel; the axis lies 0.75 mm above its top face."""
    width, depth = p.CLAMP
    height = p.CLAMP_BASE_H
    body = bd.Pos(width / 2, depth / 2, height / 2) * bd.Box(width, depth, height)
    panel_z = height + p.CLAMP_GAP / 2 - 12.0
    tools = [_bore(height + p.CLAMP_GAP / 2)]
    for side in (-1, 1):
        x = width / 2 + side * p.CLAMP_SCREW_X
        tools.append(bd.Pos(x, 6.0, panel_z) * bd.Rot(90, 0, 0) * bd.Cylinder(p.TAP_M4 / 2, 12.0))
        tools.append(bd.Pos(x, 22.0, height - 7.0) * bd.Cylinder(p.TAP_M4 / 2, 14.0))
    return cut(body, tools)


def tether_clamp_cap():
    """Upper half, drawn as it lies on the bore side: the axis lies 0.75 mm below its lower face."""
    width, depth = p.CLAMP
    height = p.CLAMP_CAP_H
    body = bd.Pos(width / 2, depth / 2, height / 2) * bd.Box(width, depth, height)
    tools = [_bore(-p.CLAMP_GAP / 2)]
    for side in (-1, 1):
        tools.append(bd.Pos(width / 2 + side * p.CLAMP_SCREW_X, 22.0, height / 2) * bd.Cylinder(2.25, 3 * height))
    return cut(body, tools)


# --------------------------------------------------------------------------- #
# drawings
# --------------------------------------------------------------------------- #


def page(part, title, material, process, tolerance, scale):
    return drawing.Sheet(
        part=part, title=title, material=material, process=process, tolerance_mm=tolerance,
        basis_id=spec.load()["basis_id"], scale=scale,
    )  # fmt: skip


def outline(view, width, height, tolerance, *, below=-9.0, left=9.0):
    """Datums A (left edge) and B (lower edge) and the two overall sizes."""
    view.datum("A", (0.0, height * 0.55))
    view.datum("B", (width * 0.9, 0.0))
    view.dimension("width", (0.0, 0.0), (width, 0.0), nominal_mm=round(width, 2), tolerance_mm=tolerance,
                   datum="A", method="caliper", what="width over the two side edges", offset_mm=below)  # fmt: skip
    view.dimension("height", (0.0, 0.0), (0.0, height), nominal_mm=round(height, 2), tolerance_mm=tolerance,
                   datum="B", method="caliper", what="height over the lower and the upper edge", offset_mm=left)  # fmt: skip


def places(name, holes):
    """A line of the hole table: positions from the datums A and B."""
    return f"{name}: " + "; ".join(f"{x:.1f} / {y:.1f}" for x, y in holes)


def draw_front(solid):
    s = page("front_panel", "Front panel, seen from outside", ALUMINIUM, "cnc-metal", 0.2, 0.5)
    v = s.view("front, outside face", at=(30.0, 190.0))
    v.edges(*brep.view_edges(solid, "top"))
    outline(v, p.ENCLOSURE_W, p.ENCLOSURE_H, 0.2)
    v.diameter("tether-hole", on_panel(p.TETHER_XZ), p.TETHER_HOLE_D / 2, nominal_mm=p.TETHER_HOLE_D, tolerance_mm=(0.0, 0.3),
               datum="A", method="caliper", what="hole for the tether, 5 mm of air all round", angle_deg=60.0)  # fmt: skip
    v.diameter("stop-hole", on_panel(p.STOP_XZ), p.STOP_D / 2, nominal_mm=p.STOP_D, tolerance_mm=(0.0, 0.4),
               datum="A", method="pin gauge", what="hole for the stop button", angle_deg=120.0)  # fmt: skip
    v.diameter("lamp-hole", on_panel(p.LEDS_XZ[1]), p.LED_D / 2, nominal_mm=p.LED_D, tolerance_mm=(0.0, 0.15),
               datum="A", method="pin gauge", what="holes for the three lamps", angle_deg=100.0)  # fmt: skip
    clamp = [(p.TETHER_XZ[0] + k * p.CLAMP_SCREW_X, p.TETHER_XZ[1] - 12.0) for k in (-1, 1)]
    for line in (
        "Start from the bought panel RM4U19BKFP, which has the assembly holes of the enclosure; they are not drawn.",
        "Hole centres from A / B, +-0.2 mm. Deburr both faces.",
        places("tether, dia 26", [on_panel(p.TETHER_XZ)]),
        places("clamp screws, dia 4.5", [on_panel(c) for c in clamp]),
        places("stop, dia 22.3", [on_panel(p.STOP_XZ)]) + ";  " + places("reset, dia 16.2", [on_panel(p.RESET_XZ)]),
        places("lamps, dia 8.0", [on_panel(c) for c in p.LEDS_XZ]),
    ):
        s.note(line)
    return s


def draw_rear(solid):
    s = page("rear_panel", "Rear panel, seen from inside", ALUMINIUM, "cnc-metal", 0.2, 0.5)
    v = s.view("rear, inside face", at=(30.0, 190.0))
    v.edges(*brep.view_edges(solid, "top"))
    outline(v, p.ENCLOSURE_W, p.ENCLOSURE_H, 0.2)
    x, z = on_panel(p.INLET_XZ)
    w, h = p.INLET_CUT
    v.dimension("inlet-width", (x - w / 2, z + h / 2), (x + w / 2, z + h / 2), nominal_mm=w, tolerance_mm=(-0.05, 0.1),
                datum="A", method="caliper", what="cut-out of the mains inlet, short side", offset_mm=16.0)  # fmt: skip
    v.dimension("inlet-height", (x + w / 2, z - h / 2), (x + w / 2, z + h / 2), nominal_mm=h, tolerance_mm=(-0.05, 0.1),
                datum="B", method="caliper", what="cut-out of the mains inlet, long side", offset_mm=-16.0)  # fmt: skip
    c = s.view("section through the inlet, enlarged", at=(300.0, 232.0), scale=1.0)
    t, f = p.PANEL_T, p.INLET_POCKET_DEPTH
    half, land = p.INLET_POCKET[1] / 2, h / 2
    c.polyline([(-half - 12, 0), (-land, 0), (-land, t - f), (-half, t - f), (-half, t), (-half - 12, t)], closed=True)
    c.polyline([(half + 12, 0), (land, 0), (land, t - f), (half, t - f), (half, t), (half + 12, t)], closed=True)
    c.datum("C", (half + 8, 0.0))
    c.dimension("inlet-land", (land, 0.0), (land, t - f), nominal_mm=round(t - f, 2), tolerance_mm=0.05, datum="C",
                method="micrometer", what="panel left at the inlet, which its snap-in clips take", offset_mm=10.0)  # fmt: skip
    for line in (
        "Start from the bought panel RM4U19BKFP. Hole centres from A / B, +-0.2 mm. Deburr both faces.",
        "Corners of the inlet cut-out: radius 0.3 mm at most (file or broach). Pocket 38 x 57, 0.7 deep, on this face.",
        "Paint removed to bare metal round the earth stud on this face, diameter 14.",
        places("inlet", [(x, z)]) + ";  " + places("earth stud, dia 5.3", [on_panel(p.EARTH_XZ)]),
        places("network opening, 20 x 18", [on_panel(p.LAN_XZ)]),
        places("ports, dia 16", [on_panel(c) for c in p.PORTS_XZ]),
        f"vents: {len(p.VENTS_XZ)} slots 5 x 45, pitch 12, first at " + "{:.1f} / {:.1f}".format(*on_panel(p.VENTS_XZ[0])),
    ):
        s.note(line)
    return s


def draw_plate(solid):
    s = page("mounting_plate", "Mounting plate, on protective earth", ALUMINIUM, "cnc-metal", 0.2, 0.4)
    v = s.view("top", at=(30.0, 230.0))
    v.edges(*brep.view_edges(solid, "top"))
    outline(v, p.PLATE_W, p.PLATE_D, 0.5)
    holes = [on_plate(h) for h in p.supply_holes("supply_gradient")]
    v.dimension("supply-across", holes[0], holes[2], nominal_mm=round(holes[2][0] - holes[0][0], 2), tolerance_mm=0.2,
                datum="A", method="caliper", what="holes of a supply case, across (4.5 in)", offset_mm=-6.0)  # fmt: skip
    v.dimension("supply-along", holes[0], holes[1], nominal_mm=round(holes[1][1] - holes[0][1], 2), tolerance_mm=0.2,
                datum="B", method="caliper", what="holes of a supply case, along (3.0 in)", offset_mm=5.0)  # fmt: skip
    supplies = [on_plate(h) for n in ("supply_gradient", "supply_rf", "supply_console") for h in p.supply_holes(n)]
    for line in (
        "Hole centres from A / B, +-0.2 mm. Deburr both faces. Bare metal at the earth bond, diameter 14.",
        places("supplies, 8-32, dia 4.5", supplies[:6]),
        places("  and", supplies[6:]),
        places("analogue supply, 4-40, dia 3.2", [on_plate(h) for h in p.analogue_supply_holes()]),
        places("strap slots, 12 x 4 along A", [on_plate(h) for h in p.strap_slots()]),
        places("transformer, dia 8.5", [on_plate(p.PLACES["transformer"])])
        + ";  " + places("small transformer, dia 4.5", [on_plate(h) for h in p.bucking_transformer_holes()]),
        places("posts, dia 4.5", [on_plate(h) for h in p.POST_XY]),
        places("fixing to the enclosure, dia 4.5", [on_plate(h) for h in p.PLATE_FIXING_XY]),
    ):
        s.note(line)
    return s


def draw_deck(solid):
    s = page("deck_plate", "Deck: the floating signal ground", ALUMINIUM, "cnc-metal", 0.2, 0.5)
    v = s.view("top", at=(30.0, 150.0))
    v.edges(*brep.view_edges(solid, "top"))
    outline(v, p.DECK_W, p.DECK_D, 0.5)
    posts = [on_deck(h) for h in p.POST_XY]
    v.dimension("post-pitch", posts[0], posts[2], nominal_mm=round(posts[2][0] - posts[0][0], 2), tolerance_mm=0.2,
                datum="A", method="caliper", what="outer posts, across", offset_mm=-16.0)  # fmt: skip
    for line in (
        "Hole centres from A / B, +-0.2 mm. Deburr both faces. Not painted, not anodised: the deck is the signal ground.",
        "The studs of the spacers end 2.5 mm deep in the tapped holes: the RF module and the console box lie flat under the deck.",
        "No conductor from the deck to protective earth. The holes of the RF module are drilled to the drawing that comes with it.",
        places("posts, dia 4.5", posts),
        places("gradient amplifier, dia 3.3, tapped M4", [on_deck(h) for h in p.gradient_board_holes()]),
        places("safety board, dia 2.5, tapped M3", [on_deck(h) for h in p.reserved_board_holes("safety_board")]),
        places("gain board, dia 2.5, tapped M3", [on_deck(h) for h in p.reserved_board_holes("gain_board")]),
        places("console box, dia 4.5 (drill the box through these)", [on_deck(h) for h in p.console_box_holes()]),
    ):
        s.note(line)
    return s


def draw_post(solid):
    s = page("deck_post", "Insulating post of the deck", POM, "turned", 0.1, 1.5)
    v = s.view("front", at=(70.0, 170.0))
    v.edges(*brep.view_edges(solid, "front"))
    r, length = p.POST_D / 2, p.DECK_STANDOFF
    v.datum("A", (0.0, 0.0))
    v.dimension("length", (r, 0.0), (r, length), nominal_mm=length, tolerance_mm=0.1, datum="A",
                method="caliper", what="length over the two end faces", offset_mm=-12.0)  # fmt: skip
    v.dimension("diameter", (-r, length), (r, length), nominal_mm=p.POST_D, tolerance_mm=0.2, datum="A",
                method="caliper", what="outer diameter", offset_mm=10.0)  # fmt: skip
    s.note("Both ends: tapping drill 3.3 mm, 12 deep, thread M4, 10 deep, on the axis within 0.2 mm.")
    return s


def draw_clamp_base(solid):
    s = page("tether_clamp_base", "Clamp of the tether, lower half", POM, "cnc-plastic", 0.1, 1.5)
    width, depth = p.CLAMP
    v = s.view("front, seen from the panel", at=(40.0, 110.0))
    v.edges(*brep.view_edges(solid, "front"))
    outline(v, width, p.CLAMP_BASE_H, 0.1)
    v.diameter("bore", (width / 2, p.CLAMP_BASE_H + p.CLAMP_GAP / 2), p.CLAMP_BORE_D / 2, nominal_mm=p.CLAMP_BORE_D,
               tolerance_mm=0.1, datum="A", method="pin gauge", what="bore for the tether, both halves on a 1.5 mm shim",
               angle_deg=-60.0, leader_mm=30.0)  # fmt: skip
    t = s.view("top", at=(40.0, 190.0))
    t.edges(*brep.view_edges(solid, "top"))
    t.dimension("depth", (0.0, 0.0), (0.0, depth), nominal_mm=depth, tolerance_mm=0.1, datum="C", method="caliper",
                what="depth from the face at the panel", offset_mm=9.0)  # fmt: skip
    t.datum("C", (width * 0.5, 0.0))
    s.note("Four holes: tapping drill 3.3 mm, 12 deep (front) and 14 deep (top), thread M4. Edges of the bore rounded, 1 mm.")
    s.note("Front holes 8.0 and 48.0 from A, 10.75 from B. Top holes 8.0 and 48.0 from A, 22.0 from C.")
    return s


def draw_clamp_cap(solid):
    s = page("tether_clamp_cap", "Clamp of the tether, upper half", POM, "cnc-plastic", 0.1, 1.5)
    width, depth = p.CLAMP
    v = s.view("front", at=(40.0, 110.0))
    v.edges(*brep.view_edges(solid, "front"))
    outline(v, width, p.CLAMP_CAP_H, 0.1)
    v.dimension("crown", (width / 2, p.CLAMP_BORE_D / 2 - p.CLAMP_GAP / 2), (width / 2, p.CLAMP_CAP_H),
                nominal_mm=round(p.CLAMP_CAP_H - (p.CLAMP_BORE_D - p.CLAMP_GAP) / 2, 2), tolerance_mm=0.15, datum="B",
                method="micrometer", what="wall over the bore", offset_mm=-20.0)  # fmt: skip
    t = s.view("top", at=(40.0, 190.0))
    t.edges(*brep.view_edges(solid, "top"))
    t.dimension("depth", (0.0, 0.0), (0.0, depth), nominal_mm=depth, tolerance_mm=0.1, datum="C", method="caliper",
                what="depth from the face at the panel", offset_mm=9.0)  # fmt: skip
    t.datum("C", (width * 0.5, 0.0))
    s.note("Two through holes, dia 4.5, 8.0 and 48.0 from A, 22.0 from C. Edges of the bore rounded, 1 mm.")
    return s


PARTS = {
    "front_panel": (front_panel, draw_front),
    "rear_panel": (rear_panel, draw_rear),
    "mounting_plate": (mounting_plate, draw_plate),
    "deck_plate": (deck_plate, draw_deck),
    "deck_post": (deck_post, draw_post),
    "tether_clamp_base": (tether_clamp_base, draw_clamp_base),
    "tether_clamp_cap": (tether_clamp_cap, draw_clamp_cap),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=HERE)
    out = parser.parse_args().out_dir
    for name, (make, draw) in PARTS.items():
        solid = make()
        brep.export(solid, out, name)
        draw(solid).write(out / f"{name}.drawing.svg")


if __name__ == "__main__":
    main()
