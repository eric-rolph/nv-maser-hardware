"""The route of machined parts: a solid of the kernel, its STEP file and its views.

A part that is milled, turned, wire-cut or bent is built with build123d in
its generator. This module writes what the gate and the shop need from that
solid::

    import build123d as bd
    from cadlib import brep, drawing

    plate = bd.Box(length, width, thickness) - bd.Cylinder(bore / 2, thickness)
    brep.export(plate, out, "plate")           # plate.step and plate.stl
    visible, hidden = brep.view_edges(plate, "top")
    sheet.view("top", at=(80.0, 100.0)).edges(visible, hidden)

``<part>.step`` is committed; ``<part>.stl`` is the mesh that the mesh checks
of the gate read, written anew in every run and not committed.

Needs the optional group ``cad`` of ``pyproject.toml``. Importing this module
without build123d raises ``ModuleNotFoundError``; the gate reports the cases
of such a generator as blocked.
"""

from __future__ import annotations

from pathlib import Path

import build123d as bd

Point = tuple[float, float]

# The header of a STEP file carries the time of writing. A fixed one keeps the
# file the same from run to run; the day is that of the first design basis.
TIMESTAMP = "2026-12-29T00:00:00"
# How finely a curved face is cut into triangles. A cylinder meshed with these
# values has its volume within 0.05 % of the exact one, half of what the case
# ::step allows between the mesh and the STEP file.
MESH_TOLERANCE_MM = 0.005
MESH_ANGLE_RAD = 0.05
# A view: where the eye stands, seen from the part, and which axis of the part
# points up on the sheet. To the right is then: front x, top x, right y.
VIEWS = {
    "front": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
    "top": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)),
    "right": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
}
_PLANES = {"XY": bd.Plane.XY, "XZ": bd.Plane.XZ, "YZ": bd.Plane.YZ}
_CURVE_POINTS = 33


def export(part, out_dir: str | Path, name: str) -> dict:
    """Write ``<name>.step`` and ``<name>.stl`` of one solid into ``out_dir``.

    Returns what was written, for the generator to print or to pass on:
    volume in mm3 and the two corners of the bounding box.
    """
    solids = part.solids()
    if len(solids) != 1:
        raise ValueError(f"{name}: a part is one solid, this shape holds {len(solids)}")
    out = Path(out_dir)
    bd.export_step(part, str(out / f"{name}.step"), timestamp=TIMESTAMP)
    bd.export_stl(
        part,
        str(out / f"{name}.stl"),
        tolerance=MESH_TOLERANCE_MM,
        angular_tolerance=MESH_ANGLE_RAD,
    )
    box = part.bounding_box()
    return {
        "volume_mm3": float(solids[0].volume),
        "bbox_min": (box.min.X, box.min.Y, box.min.Z),
        "bbox_max": (box.max.X, box.max.Y, box.max.Z),
    }


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _points(edge) -> list[Point]:
    """An edge of a projection as points (a straight edge as its two ends)."""
    count = 2 if edge.geom_type == bd.GeomType.LINE else _CURVE_POINTS
    return [
        (position.X, position.Y)
        for position in (edge.position_at(index / (count - 1)) for index in range(count))
    ]


def view_edges(part, view: str = "front") -> tuple[list[list[Point]], list[list[Point]]]:
    """The visible and the hidden edges of a part in one of :data:`VIEWS`.

    Each edge is a list of points in the coordinates of the part: in the
    front view x is the x of the part and y its z; in the top view x and y
    are those of the part; in the right view x is the y of the part and y
    its z. A dimension is therefore placed at the coordinates that the
    generator already has. Hidden lines are removed by the kernel.
    """
    eye_from, up, right = VIEWS[view]
    box = part.bounding_box()
    corners = [
        (x, y, z)
        for x in (box.min.X, box.max.X)
        for y in (box.min.Y, box.max.Y)
        for z in (box.min.Z, box.max.Z)
    ]
    centre = tuple(sum(c[i] for c in corners) / 8.0 for i in range(3))
    far = 10.0 * max(box.size.X, box.size.Y, box.size.Z, 1.0)
    eye = tuple(c + far * d for c, d in zip(centre, eye_from, strict=True))
    project = getattr(part, "drawing_view", None) or part.project_to_viewport
    projected = project(eye, up, centre)
    visible, hidden = ([_points(edge) for edge in edges] for edges in projected[:2])
    found = [point for line in (*visible, *hidden) for point in line]
    if not found:
        return [], []
    # The kernel returns the edges in the plane of the view with an origin of
    # its own; the outline of the part says where that origin lies.
    shift_x = min(_dot(c, right) for c in corners) - min(x for x, _ in found)
    shift_y = min(_dot(c, up) for c in corners) - min(y for _, y in found)

    def placed(lines):
        return sorted(
            [(round(x + shift_x, 3) + 0.0, round(y + shift_y, 3) + 0.0) for x, y in line]
            for line in lines
        )

    return placed(visible), placed(hidden)


def section_loops(part, plane: str = "XZ", offset_mm: float = 0.0) -> list[list[Point]]:
    """The closed outlines of the faces that a plane cuts through a part.

    ``plane`` is XY, XZ or YZ, moved ``offset_mm`` along its normal. The
    points are the two coordinates of the part that lie in the plane (x and
    z for XZ), so the loops can be drawn over the matching view and hatched
    with ``View.hatch``. Holes are loops of their own.
    """
    cut = _PLANES[plane].offset(offset_mm)
    axes = {"XY": (0, 1), "XZ": (0, 2), "YZ": (1, 2)}[plane]
    loops = []
    for face in bd.section(part, section_by=cut).faces():
        for wire in [face.outer_wire(), *face.inner_wires()]:
            points: list[Point] = []
            for edge in wire.order_edges() if hasattr(wire, "order_edges") else wire.edges():
                count = 2 if edge.geom_type == bd.GeomType.LINE else 33
                for index in range(count - 1):
                    p = edge.position_at(index / (count - 1))
                    xyz = (p.X, p.Y, p.Z)
                    points.append((round(xyz[axes[0]], 3) + 0.0, round(xyz[axes[1]], 3) + 0.0))
            loops.append(points)
    return sorted(loops)
