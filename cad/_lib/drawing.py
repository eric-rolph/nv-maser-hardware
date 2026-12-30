"""A dimensioned drawing as an SVG sheet, in the form the gate reads.

The generator of a part builds one :class:`Sheet` from the same parameters
that shape its model, and writes it beside the model as
``<model>.drawing.svg``::

    from cadlib import drawing

    sheet = drawing.Sheet(part="spacer", title="Spacer of the fixture",
                          material="PEEK", process="cnc-plastic",
                          tolerance_mm=0.1, basis_id=basis["basis_id"], scale=2.0)
    top = sheet.view("top", at=(70.0, 90.0))
    top.rect(0.0, 0.0, length, width)
    top.circle((length / 2, width / 2), bore / 2)
    top.dimension("length", (0.0, 0.0), (length, 0.0), nominal_mm=length,
                  tolerance_mm=0.05, datum="A", method="caliper",
                  what="length over the two faces")
    top.diameter("bore", (length / 2, width / 2), bore / 2, nominal_mm=bore,
                 tolerance_mm=(0.0, 0.018), datum="A", method="pin gauge",
                 what="bore for the dowel")
    top.size((0.0, 0.0), (0.0, width), nominal_mm=width)      # the general tolerance holds
    top.size((0.0, 0.0), (length / 2, 0.0), nominal_mm=length / 2, offset_mm=-6.0)
    sheet.write(out / "spacer.drawing.svg")

``dimension`` and ``diameter`` are for a size with a tolerance of its own:
it is drawn in its view and listed in the inspection table, and the
expectation file lists it under ``critical``. ``size`` and ``size_diameter``
are for every other size and place: the nominal value alone, for which the
general tolerance of the title block holds. **A drawing is complete when the
part can be made from it alone: a size and a place for every feature.** The
case ``<model>::drawing`` compares title block, dimensions and table with the
expectation file of the part (``hwcheck.drawing``); it cannot see that a
dimension is missing.

Lengths are millimetres. A view takes points in the coordinates of the part
(x to the right, y up) and draws them at the scale of the sheet. The text is
the same on every system: coordinates are written with three decimals.
"""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from hwcheck.drawing import (
    DIMENSION_CLASS,
    ROW_CLASS,
    SIZE_CLASS,
    TABLE_CLASS,
    TITLE_CLASS,
    label_text,
    number,
)

Point = tuple[float, float]

# Line styles: (stroke width in mm, dash pattern).
STYLES = {
    "visible": (0.35, ""),
    "hidden": (0.18, "2 1"),
    "centre": (0.13, "6 1.5 1 1.5"),
    "thin": (0.13, ""),
}
SHEETS = {"A4": (297.0, 210.0), "A3": (420.0, 297.0)}
_TEXT = 3.0  # height of ordinary text, mm
_ROW = 5.0  # height of a row of a table, mm
_ROOM_FOR_ARROWS = 8.0  # a dimension line shorter than this on the sheet gets its arrows outside
# A drawn length and the size written on it may differ by this: view points are rounded to 0.001 mm.
_DRAWN_MM = 2e-3


def _c(value: float) -> str:
    """A coordinate of the sheet: three decimals, no trailing zeros, never -0."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _limits(tolerance_mm) -> tuple[float, float]:
    if isinstance(tolerance_mm, (int, float)):
        if tolerance_mm <= 0:
            raise ValueError("a tolerance is a positive number, or (lower, upper)")
        return -float(tolerance_mm), float(tolerance_mm)
    lower, upper = tolerance_mm
    if not lower < upper:
        raise ValueError("the lower deviation must be below the upper one")
    return float(lower), float(upper)


def _held_to_scale(where: str, drawn_mm: float, nominal_mm: float, to_scale: bool) -> None:
    """Refuse a size that is not the length it is drawn at."""
    if to_scale and abs(drawn_mm - nominal_mm) > _DRAWN_MM:
        raise ValueError(
            f"{where}: the line is drawn {number(drawn_mm)} mm long and says {number(nominal_mm)} "
            "mm. If the view is not to scale there, say to_scale=False: the size is then underlined"
        )


@dataclasses.dataclass(frozen=True)
class Dimension:
    """One toleranced dimension, as the drawing and its inspection table show it."""

    id: str
    what: str
    nominal_mm: float
    lower_mm: float
    upper_mm: float
    datum: str
    method: str
    prefix: str = ""

    def attributes(self) -> str:
        pairs = {
            "data-id": self.id,
            "data-prefix": self.prefix,
            "data-nominal-mm": repr(float(self.nominal_mm)),
            "data-lower-mm": repr(float(self.lower_mm)),
            "data-upper-mm": repr(float(self.upper_mm)),
            "data-datum": self.datum,
            "data-method": self.method,
        }
        return " ".join(f"{name}={quoteattr(value)}" for name, value in pairs.items())

    def label(self) -> str:
        return label_text(self.prefix, self.nominal_mm, self.lower_mm, self.upper_mm)


def _diameter(count: int) -> str:
    return f"{count}x \u2300" if count > 1 else "\u2300"


class View:
    """One view of the part on the sheet."""

    def __init__(self, sheet: Sheet, name: str, at: Point, scale: float) -> None:
        self.sheet, self.name, self.at, self.scale = sheet, name, at, scale
        self._items: list[str] = []

    # -- coordinates ------------------------------------------------------ #

    def to_sheet(self, point: Point) -> Point:
        return (self.at[0] + self.scale * point[0], self.at[1] - self.scale * point[1])

    def _path(self, points: list[Point], closed: bool) -> str:
        on_sheet = [self.to_sheet(p) for p in points]
        text = "M " + " L ".join(f"{_c(x)} {_c(y)}" for x, y in on_sheet)
        return text + (" Z" if closed else "")

    @staticmethod
    def _stroke(style: str) -> str:
        width, dash = STYLES[style]
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        return f'fill="none" stroke="black" stroke-width="{width}"{extra}'

    # -- geometry --------------------------------------------------------- #

    def polyline(
        self, points: list[Point], *, closed: bool = False, style: str = "visible"
    ) -> None:
        if len(points) >= 2:
            self._items.append(
                f'<path d="{self._path(list(points), closed)}" {self._stroke(style)}/>'
            )

    def line(self, start: Point, end: Point, *, style: str = "visible") -> None:
        self.polyline([start, end], style=style)

    def rect(
        self, x: float, y: float, width: float, height: float, *, style: str = "visible"
    ) -> None:
        self.polyline(
            [(x, y), (x + width, y), (x + width, y + height), (x, y + height)],
            closed=True,
            style=style,
        )

    def circle(
        self, centre: Point, radius: float, *, style: str = "visible", mark: bool = True
    ) -> None:
        x, y = self.to_sheet(centre)
        self._items.append(
            f'<circle cx="{_c(x)}" cy="{_c(y)}" r="{_c(radius * self.scale)}" {self._stroke(style)}/>'
        )
        if mark:
            reach = radius + 2.0 / self.scale
            self.line(
                (centre[0] - reach, centre[1]), (centre[0] + reach, centre[1]), style="centre"
            )
            self.line(
                (centre[0], centre[1] - reach), (centre[0], centre[1] + reach), style="centre"
            )

    def edges(self, visible: list[list[Point]], hidden: list[list[Point]] | None = None) -> None:
        """Projected edges, as ``cadlib.brep.view_edges`` returns them."""
        for points in hidden or []:
            self.polyline(points, style="hidden")
        for points in visible:
            self.polyline(points, style="visible")

    def hatch(self, loops: list[list[Point]], *, spacing_mm: float = 2.0) -> None:
        """Hatch the cut faces of a section: closed loops, holes included (even-odd)."""
        step = spacing_mm / self.scale
        segments = [
            (loop[i], loop[(i + 1) % len(loop)])
            for loop in loops
            if len(loop) >= 3
            for i in range(len(loop))
        ]
        if not segments:
            return
        # Lines x - y = c, at 45 degrees; each crosses the loops an even number of times.
        values = [p[0] - p[1] for segment in segments for p in segment]
        count = int(math.floor((max(values) - min(values)) / step))
        for index in range(1, count + 1):
            c = min(values) + index * step
            hits = []
            for (x1, y1), (x2, y2) in segments:
                d1, d2 = x1 - y1 - c, x2 - y2 - c
                if (d1 < 0) != (d2 < 0):
                    t = d1 / (d1 - d2)
                    hits.append((x1 + t * (x2 - x1), y1 + t * (y2 - y1)))
            hits.sort()
            for start, end in zip(hits[0::2], hits[1::2], strict=False):
                self.line(start, end, style="thin")
        for loop in loops:
            self.polyline(loop, closed=True, style="visible")

    def label(self, text: str, at: Point, *, size: float = _TEXT) -> None:
        x, y = self.to_sheet(at)
        self._items.append(self.sheet.text(text, x, y, size=size))

    def datum(self, letter: str, at: Point) -> None:
        """The mark of a datum face or axis: a framed letter at a point of the part."""
        x, y = self.to_sheet(at)
        self._items.append(
            f'<g class="hw-datum" data-datum={quoteattr(letter)}>'
            f'<rect x="{_c(x - 2.5)}" y="{_c(y - 2.5)}" width="5" height="5" fill="white" '
            f'stroke="black" stroke-width="0.25"/>'
            + self.sheet.text(letter, x, y + 1.1, anchor="middle")
            + "</g>"
        )

    # -- dimensions ------------------------------------------------------- #

    def dimension(
        self,
        ident: str,
        start: Point,
        end: Point,
        *,
        nominal_mm: float,
        tolerance_mm,
        datum: str,
        method: str,
        what: str,
        offset_mm: float = 10.0,
        to_scale: bool = True,
    ) -> Dimension:
        """A linear dimension with a tolerance of its own, between two points of the part.

        The dimension line is drawn ``offset_mm`` of the sheet beside the
        line from ``start`` to ``end``: to its left for a positive offset,
        seen from ``start`` (below a line that runs to the right is negative).
        The distance of the two points must be the nominal size, unless
        ``to_scale=False`` says that the view is not to scale there.
        """
        lower, upper = _limits(tolerance_mm)
        item = Dimension(ident, what, float(nominal_mm), lower, upper, datum, method)
        parts = self._linear(
            f"dimension {ident}", item.label(), start, end, item.nominal_mm, offset_mm, to_scale
        )
        self._add(item, parts)
        return item

    def size(
        self,
        start: Point,
        end: Point,
        *,
        nominal_mm: float,
        offset_mm: float = 10.0,
        to_scale: bool = True,
    ) -> None:
        """A plain linear dimension: the nominal size alone, the general tolerance holds.

        For every size and place that needs no tolerance of its own. Placed
        like :meth:`dimension`; not in the inspection table.
        """
        text = number(float(nominal_mm))
        self._plain(
            "", nominal_mm, self._linear("size", text, start, end, nominal_mm, offset_mm, to_scale)
        )

    def _plain(self, prefix: str, nominal_mm: float, parts: list[str]) -> None:
        self._items.append(
            f'<g class="{SIZE_CLASS}" data-prefix={quoteattr(prefix)} '
            f'data-nominal-mm="{float(nominal_mm)!r}">' + "".join(parts) + "</g>"
        )

    def _linear(
        self,
        where: str,
        text: str,
        start: Point,
        end: Point,
        nominal_mm: float,
        offset_mm: float,
        to_scale: bool,
    ) -> list[str]:
        a, b = self.to_sheet(start), self.to_sheet(end)
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        if length == 0:
            raise ValueError(f"{where}: the two points are the same")
        _held_to_scale(where, math.dist(start, end), nominal_mm, to_scale)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        nx, ny = uy, -ux  # to the left of a -> b on a sheet whose y runs down
        p, q = (
            (a[0] + nx * offset_mm, a[1] + ny * offset_mm),
            (b[0] + nx * offset_mm, b[1] + ny * offset_mm),
        )
        over = math.copysign(1.5, offset_mm)
        parts = [
            f'<path d="M {_c(a[0])} {_c(a[1])} L {_c(p[0] + nx * over)} {_c(p[1] + ny * over)}" {self._stroke("thin")}/>',
            f'<path d="M {_c(b[0])} {_c(b[1])} L {_c(q[0] + nx * over)} {_c(q[1] + ny * over)}" {self._stroke("thin")}/>',
        ]
        angle = math.degrees(math.atan2(uy, ux))
        # Read from below or from the right of the sheet; the text stands on its line.
        flipped = angle >= 90 or angle < -90
        if flipped:
            angle += 180
        up = (math.sin(math.radians(angle)), -math.cos(math.radians(angle)))
        # A text longer than its line clears the ends of the extension lines, or, where
        # the part lies on its side of the line, stands behind the end of the line.
        fits = 0.6 * _TEXT * len(text) < length
        towards_part = (up[0] * nx + up[1] * ny) * offset_mm < 0
        rise = 1.0 if fits else 2.2
        inward, tail = 1.0, 0.0
        if length < _ROOM_FOR_ARROWS:  # the arrows point at the line from outside
            inward, tail = -1.0, 5.0
        if tail == 0.0 and (fits or not towards_part):
            where_text = ((p[0] + q[0]) / 2 + up[0] * rise, (p[1] + q[1]) / 2 + up[1] * rise)
            anchor = "middle"
        else:
            reach = tail + 1.0
            where_text = (q[0] + ux * reach - up[0], q[1] + uy * reach - up[1])
            anchor = "end" if flipped else "start"
        parts += [
            f'<path d="M {_c(p[0] - ux * tail)} {_c(p[1] - uy * tail)} '
            f'L {_c(q[0] + ux * tail)} {_c(q[1] + uy * tail)}" {self._stroke("thin")}/>',
            self._arrow(p, (inward * ux, inward * uy)),
            self._arrow(q, (-inward * ux, -inward * uy)),
            self.sheet.text(text, *where_text, anchor=anchor, rotate=angle, underline=not to_scale),
        ]
        return parts

    def diameter(
        self,
        ident: str,
        centre: Point,
        radius: float,
        *,
        nominal_mm: float,
        tolerance_mm,
        datum: str,
        method: str,
        what: str,
        angle_deg: float = 45.0,
        leader_mm: float = 12.0,
        count: int = 1,
        to_scale: bool = True,
    ) -> Dimension:
        """The diameter of a circle of the view with a tolerance of its own, on a leader.

        ``count`` says how many equal circles the view has: ``4x`` before the size.
        """
        lower, upper = _limits(tolerance_mm)
        item = Dimension(
            ident, what, float(nominal_mm), lower, upper, datum, method, prefix=_diameter(count)
        )
        parts = self._leader(
            f"dimension {ident}",
            item.label(),
            centre,
            radius,
            item.nominal_mm,
            angle_deg,
            leader_mm,
            to_scale,
        )
        self._add(item, parts)
        return item

    def size_diameter(
        self,
        centre: Point,
        radius: float,
        *,
        nominal_mm: float,
        angle_deg: float = 45.0,
        leader_mm: float = 12.0,
        count: int = 1,
        to_scale: bool = True,
    ) -> None:
        """A plain diameter: the nominal size alone, the general tolerance holds."""
        prefix = _diameter(count)
        text = prefix + number(float(nominal_mm))
        parts = self._leader(
            "size", text, centre, radius, nominal_mm, angle_deg, leader_mm, to_scale
        )
        self._plain(prefix, nominal_mm, parts)

    def _leader(
        self,
        where: str,
        text: str,
        centre: Point,
        radius: float,
        nominal_mm: float,
        angle_deg: float,
        leader_mm: float,
        to_scale: bool,
    ) -> list[str]:
        _held_to_scale(where, 2.0 * radius, nominal_mm, to_scale)
        c = self.to_sheet(centre)
        ux, uy = math.cos(math.radians(angle_deg)), -math.sin(math.radians(angle_deg))
        on = (c[0] + ux * radius * self.scale, c[1] + uy * radius * self.scale)
        out = (on[0] + ux * leader_mm, on[1] + uy * leader_mm)
        side = 1.0 if ux >= 0 else -1.0
        shelf = (out[0] + side * 3.0, out[1])
        return [
            f'<path d="M {_c(on[0])} {_c(on[1])} L {_c(out[0])} {_c(out[1])} L {_c(shelf[0])} {_c(shelf[1])}" '
            f"{self._stroke('thin')}/>",
            self._arrow(on, (ux, uy)),
            self.sheet.text(
                text,
                shelf[0] + side,
                shelf[1] + 1.0,
                anchor="start" if side > 0 else "end",
                underline=not to_scale,
            ),
        ]

    def _add(self, item: Dimension, parts: list[str]) -> None:
        if any(item.id == other.id for other in self.sheet.dimensions):
            raise ValueError(f"the dimension {item.id!r} is drawn twice")
        self.sheet.dimensions.append(item)
        self._items.append(
            f'<g class="{DIMENSION_CLASS}" {item.attributes()}>' + "".join(parts) + "</g>"
        )

    @staticmethod
    def _arrow(tip: Point, direction: Point) -> str:
        """A filled arrow head whose tip is at ``tip`` and whose shaft runs along ``direction``."""
        ux, uy = direction
        back = (tip[0] + ux * 2.5, tip[1] + uy * 2.5)
        left = (back[0] - uy * 0.5, back[1] + ux * 0.5)
        right = (back[0] + uy * 0.5, back[1] - ux * 0.5)
        return (
            f'<path d="M {_c(tip[0])} {_c(tip[1])} L {_c(left[0])} {_c(left[1])} '
            f'L {_c(right[0])} {_c(right[1])} Z" fill="black" stroke="none"/>'
        )

    def svg(self) -> str:
        x, y = self.at
        caption = self.sheet.text(
            f"{self.name} ({self.sheet.scale_text(self.scale)})", x, y + 8.0, size=2.5
        )
        return (
            f'<g class="hw-view" data-view={quoteattr(self.name)}>'
            + "".join(self._items)
            + caption
            + "</g>"
        )


class Sheet:
    """The drawing of one part: views, title block and inspection table."""

    def __init__(
        self,
        *,
        part: str,
        title: str,
        material: str,
        process: str,
        tolerance_mm: float,
        basis_id: str,
        scale: float = 1.0,
        size: str = "A3",
    ) -> None:
        self.part, self.title, self.material, self.process = part, title, material, process
        self.tolerance_mm, self.basis_id, self.scale = (
            float(tolerance_mm),
            str(basis_id),
            float(scale),
        )
        self.width, self.height = SHEETS[size]
        self.views: list[View] = []
        self.dimensions: list[Dimension] = []
        self.notes: list[str] = []

    def view(self, name: str, at: Point, *, scale: float | None = None) -> View:
        """A view whose part origin lies at ``at`` on the sheet (mm from the top left)."""
        view = View(self, name, at, self.scale if scale is None else float(scale))
        self.views.append(view)
        return view

    def note(self, text: str) -> None:
        self.notes.append(text)

    @staticmethod
    def scale_text(scale: float) -> str:
        return f"{scale:g}:1" if scale >= 1 else f"1:{1 / scale:g}"

    @staticmethod
    def text(
        content: str,
        x: float,
        y: float,
        *,
        size: float = _TEXT,
        anchor: str = "start",
        rotate: float = 0.0,
        underline: bool = False,
    ) -> str:
        line = ' text-decoration="underline"' if underline else ""
        turn = f' transform="rotate({_c(rotate)} {_c(x)} {_c(y)})"' if rotate else ""
        return (
            f'<text x="{_c(x)}" y="{_c(y)}" font-family="sans-serif" font-size="{_c(size)}" '
            f'text-anchor="{anchor}"{line}{turn}>{escape(content)}</text>'
        )

    def _table(
        self, x: float, y: float, widths: list[float], rows: list[list[str]], groups: list[str]
    ) -> str:
        """Rows of text cells in a ruled table; ``groups`` opens the <g> of each row."""
        out = []
        for index, (cells, group) in enumerate(zip(rows, groups, strict=True)):
            top = y + index * _ROW
            parts = [
                f'<rect x="{_c(x)}" y="{_c(top)}" width="{_c(sum(widths))}" height="{_c(_ROW)}" '
                'fill="none" stroke="black" stroke-width="0.18"/>'
            ]
            left = x
            for cell, width in zip(cells, widths, strict=True):
                parts.append(self.text(cell, left + 1.0, top + _ROW - 1.5, size=2.6))
                left += width
            out.append(group + "".join(parts) + "</g>")
        return "".join(out)

    def _title_block(self) -> str:
        rows = [
            ["Part", self.part],
            ["Title", self.title],
            ["Material", self.material],
            ["Process", self.process],
            ["General tolerance", f"\u00b1{number(self.tolerance_mm)} mm unless stated"],
            ["Design basis", self.basis_id],
            ["Scale", self.scale_text(self.scale) + ", dimensions in mm"],
            ["Status", "controlling document of the part; nothing has been built or measured"],
        ]
        widths = [32.0, 108.0]
        x, y = self.width - 10.0 - sum(widths), self.height - 10.0 - len(rows) * _ROW
        attributes = {
            "data-part": self.part,
            "data-material": self.material,
            "data-process": self.process,
            "data-general-tolerance-mm": number(self.tolerance_mm),
            "data-basis-id": self.basis_id,
        }
        opened = (
            f'<g class="{TITLE_CLASS}" '
            + " ".join(f"{name}={quoteattr(value)}" for name, value in attributes.items())
            + ">"
        )
        return opened + self._table(x, y, widths, rows, ["<g>"] * len(rows)) + "</g>"

    def _inspection_table(self) -> str:
        head = [
            "Dimension",
            "What is measured",
            "Nominal",
            "Smallest",
            "Largest",
            "Datum",
            "Inspection",
        ]
        widths = [28.0, 70.0, 18.0, 18.0, 18.0, 14.0, 44.0]
        rows, groups = [head], ['<g class="hw-inspection-head">']
        for item in self.dimensions:
            rows.append(
                [
                    item.id,
                    item.what,
                    item.prefix + number(item.nominal_mm),
                    number(item.nominal_mm + item.lower_mm),
                    number(item.nominal_mm + item.upper_mm),
                    item.datum,
                    item.method,
                ]
            )
            groups.append(f'<g class="{ROW_CLASS}" {item.attributes()}>')
        x, y = self.width - 10.0 - sum(widths), 10.0
        return f'<g class="{TABLE_CLASS}">' + self._table(x, y, widths, rows, groups) + "</g>"

    def svg(self) -> str:
        if not self.dimensions:
            raise ValueError("a drawing needs at least one toleranced dimension")
        notes = "".join(
            self.text(note, 14.0, self.height - 14.0 - index * 4.5, size=2.6)
            for index, note in enumerate(reversed(self.notes))
        )
        body = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{_c(self.width)}mm" height="{_c(self.height)}mm" '
            f'viewBox="0 0 {_c(self.width)} {_c(self.height)}">',
            f"<title>{escape(self.part)}: {escape(self.title)}</title>",
            f'<rect x="5" y="5" width="{_c(self.width - 10)}" height="{_c(self.height - 10)}" fill="white" '
            'stroke="black" stroke-width="0.5"/>',
            *(view.svg() for view in self.views),
            self._inspection_table(),
            self._title_block(),
            f'<g class="hw-notes">{notes}</g>' if notes else "",
            "</svg>",
        ]
        return "\n".join(line for line in body if line) + "\n"

    def write(self, path: str | Path) -> Path:
        path = Path(path)
        path.write_text(self.svg(), encoding="utf-8", newline="\n")
        return path


def write_dxf(
    path: str | Path,
    *,
    polylines: list[tuple[list[Point], bool]] | None = None,
    circles: list[tuple[Point, float]] | None = None,
    layer: str = "OUTLINE",
) -> Path:
    """A flat outline as an ASCII DXF file (release 12 entities, millimetres).

    ``polylines`` holds ``(points, closed)``; ``circles`` holds
    ``(centre, radius)``. The file is what a laser, a punch or a wire machine
    is given: one layer, no dimensions.
    """

    def n(value: float) -> str:
        return _c(value)

    out = ["999", "units: millimetres", "0", "SECTION", "2", "ENTITIES"]
    for points, closed in polylines or []:
        out += ["0", "POLYLINE", "8", layer, "66", "1", "70", "1" if closed else "0"]
        for x, y in points:
            out += ["0", "VERTEX", "8", layer, "10", n(x), "20", n(y), "30", "0"]
        out += ["0", "SEQEND", "8", layer]
    for (x, y), radius in circles or []:
        out += ["0", "CIRCLE", "8", layer, "10", n(x), "20", n(y), "30", "0", "40", n(radius)]
    out += ["0", "ENDSEC", "0", "EOF"]
    path = Path(path)
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    return path
