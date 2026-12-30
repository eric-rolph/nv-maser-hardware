"""Land patterns as functions: every size is a parameter.

A footprint is built by a function and carries its own name, pads and
outline; nothing is read from a KiCad library package. The default sizes are
those of named footprints of the KiCad footprint library, version 10.0.9,
read from its files on 2026-12-29 (each function names its file): they are
that library's IPC-7351 nominal patterns. They are a starting point, not the
data sheet of a part: check a part against its own data sheet, and pass the
sizes that differ.

Lengths are millimetres. A footprint has its origin where KiCad's has it:
the centre for a surface-mount part, pin 1 for most through-hole parts.

**Marks.** A part that can be placed the wrong way round has a mark at pad 1,
on the silkscreen beside the body (visible when the part is fitted) and on
the assembly layer inside it: a bar for a cathode, a plus sign for the
positive lead of a polarised capacitor, a dot for pin 1. Every pattern with
more than two pins has the dot; diodes have the bar. Give ``mark=CATHODE`` or
``mark=PLUS`` to a chip or a leaded pattern for a part with a polarity. The
writer refuses a diode, or a part with three or more different pins, on a
pattern without a mark.
"""

from __future__ import annotations

import dataclasses

_KICAD = "KiCad footprint library 10.0.9, read 2026-12-29"

CATHODE, PLUS, PIN_1 = "cathode", "plus", "pin 1"
# The silkscreen of a usual board house: lines of 0.15 mm or more, 0.15 mm or more from a pad
# (jlcpcb.com/capabilities/pcb-capabilities, read 2026-12-29). The gap is a little wider.
MARK_LINE = 0.15
_MARK_GAP = 0.2
_DOT_RADIUS = 0.2


@dataclasses.dataclass(frozen=True)
class Pad:
    number: str
    x: float
    y: float
    width: float
    height: float
    drill: float = 0.0  # 0: surface mount
    shape: str = "roundrect"  # roundrect, rect, circle, oval

    @property
    def through(self) -> bool:
        return self.drill > 0


@dataclasses.dataclass(frozen=True)
class Footprint:
    name: str
    description: str
    source: str  # where the sizes come from
    pads: tuple[Pad, ...]
    body: tuple[float, float, float, float]  # x0, y0, x1, y1 of the part outline
    courtyard: tuple[float, float, float, float]
    mark: str = ""  # CATHODE, PLUS, PIN_1, or nothing for a part that has no wrong way round
    # The mark: ("line", x0, y0, x1, y1) and ("dot", x, y, radius), on F.SilkS and on F.Fab.
    silk: tuple[tuple, ...] = ()
    fab: tuple[tuple, ...] = ()

    @property
    def through(self) -> bool:
        return any(pad.through for pad in self.pads)

    def pad(self, number: str) -> Pad:
        found = [pad for pad in self.pads if pad.number == str(number)]
        if not found:
            raise KeyError(
                f"{self.name} has no pad {number!r} (it has {sorted({p.number for p in self.pads})})"
            )
        return found[0]


def _n(value: float) -> str:
    return f"{value:g}".replace(".", "p")


def _around(pads, body, margin=0.25):
    xs = [p.x - p.width / 2 for p in pads] + [p.x + p.width / 2 for p in pads] + [body[0], body[2]]
    ys = (
        [p.y - p.height / 2 for p in pads] + [p.y + p.height / 2 for p in pads] + [body[1], body[3]]
    )
    return (
        round(min(xs) - margin, 3),
        round(min(ys) - margin, 3),
        round(max(xs) + margin, 3),
        round(max(ys) + margin, 3),
    )


def _box(pad: Pad) -> tuple[float, float, float, float]:
    return (
        pad.x - pad.width / 2,
        pad.y - pad.height / 2,
        pad.x + pad.width / 2,
        pad.y + pad.height / 2,
    )


def _apart(one, other, gap: float) -> bool:
    """True when two boxes are at least ``gap`` apart along x or along y."""
    return (
        one[0] - other[2] >= gap - 1e-9
        or other[0] - one[2] >= gap - 1e-9
        or one[1] - other[3] >= gap - 1e-9
        or other[1] - one[3] >= gap - 1e-9
    )


def _beside_pad_1(pads, body, half_x: float, half_y: float) -> tuple[float, float, int, int]:
    """Where a mark of that half size goes: beside pad 1, clear of the body and of every pad.

    The nearest of the four sides of the pad; returns the centre and the side as a direction.
    """
    box = _box(pads[0])
    found = []
    for order, (sx, sy) in enumerate(((0, -1), (-1, 0), (0, 1), (1, 0))):
        for limits in (box, body):  # beside the pad, or, if the body is in the way, beside the body
            x = (
                pads[0].x
                if not sx
                else (limits[0] if sx < 0 else limits[2]) + sx * (half_x + _MARK_GAP)
            )
            y = (
                pads[0].y
                if not sy
                else (limits[1] if sy < 0 else limits[3]) + sy * (half_y + _MARK_GAP)
            )
            mark = (x - half_x, y - half_y, x + half_x, y + half_y)
            if _apart(mark, body, 0.05) and all(_apart(mark, _box(p), _MARK_GAP) for p in pads):
                away = abs(x - pads[0].x) + abs(y - pads[0].y)
                found.append((round(away, 6), order, round(x, 3), round(y, 3), sx, sy))
                break
    if not found:
        raise ValueError("there is no room for a mark beside pad 1")
    return min(found)[2:]


def _marks(mark: str, pads, body) -> tuple[tuple, tuple]:
    """The mark of a pattern on the silkscreen and on the assembly layer."""
    if not mark:
        return (), ()
    if mark not in (CATHODE, PLUS, PIN_1):
        raise ValueError(f"no such mark: {mark!r}")
    width, height = body[2] - body[0], body[3] - body[1]
    if mark == PIN_1:
        x, y, _, _ = _beside_pad_1(pads, body, _DOT_RADIUS, _DOT_RADIUS)
        small = round(min(_DOT_RADIUS, 0.15 * width, 0.15 * height), 3)
        inside = (
            round(min(max(pads[0].x, body[0] + 2 * small), body[2] - 2 * small), 3),
            round(min(max(pads[0].y, body[1] + 2 * small), body[3] - 2 * small), 3),
        )
        return (("dot", x, y, _DOT_RADIUS),), (("dot", *inside, small),)
    # Two leads in line with x: the mark stands at the end of pad 1.
    side = -1 if pads[0].x < pads[1].x else 1
    middle = (body[1] + body[3]) / 2
    end = body[0] if side < 0 else body[2]
    outer = min(body[0], _box(pads[0])[0]) if side < 0 else max(body[2], _box(pads[0])[2])
    if mark == CATHODE:
        half = round(max(height, pads[0].height) / 2, 3)
        x = round(outer + side * (_MARK_GAP + MARK_LINE / 2), 3)
        inner = round(end - side * 0.2 * width, 3)
        return (("line", x, middle - half, x, middle + half),), (
            ("line", inner, body[1], inner, body[3]),
        )
    arm = 0.4
    x = round(outer + side * (_MARK_GAP + MARK_LINE / 2 + arm), 3)
    small = round(min(arm, 0.15 * width, 0.3 * height), 3)
    inner = round(end - side * 2 * small, 3)

    def cross(at: float, half: float) -> tuple:
        return (
            ("line", round(at - half, 3), middle, round(at + half, 3), middle),
            ("line", at, round(middle - half, 3), at, round(middle + half, 3)),
        )

    return cross(x, arm), cross(inner, small)


def _make(name, description, source, pads, body, margin=0.25, mark="") -> Footprint:
    pads = tuple(pads)
    silk, fab = _marks(mark, pads, body)
    yard = _around(pads, body, margin)
    for shape in silk:  # the mark keeps its place clear of the neighbours too
        kind, *numbers = shape
        reach = numbers[2] if kind == "dot" else MARK_LINE / 2
        points = [numbers[:2]] if kind == "dot" else [numbers[:2], numbers[2:]]
        for x, y in points:
            yard = (
                min(yard[0], round(x - reach - 0.05, 3)),
                min(yard[1], round(y - reach - 0.05, 3)),
                max(yard[2], round(x + reach + 0.05, 3)),
                max(yard[3], round(y + reach + 0.05, 3)),
            )
    if mark == CATHODE and "cathode" not in description:
        description += ", pad 1 cathode"
    elif mark == PLUS:
        description += ", pad 1 positive"
    return Footprint(name, description, source, pads, body, yard, mark, silk, fab)


# size: (pad centre x, pad width, pad height, body length, body width)
_CHIP_R = {
    "0603": (0.825, 0.8, 0.95, 1.6, 0.825),
    "0805": (0.9125, 1.025, 1.4, 2.0, 1.25),
    "1206": (1.4625, 1.125, 1.75, 3.2, 1.6),
    "1210": (1.4625, 1.125, 2.65, 3.2, 2.5),
    "2010": (2.3125, 1.225, 2.65, 5.0, 2.5),
    "2512": (2.9625, 1.225, 3.35, 6.3, 3.2),
}
_CHIP_C = {
    "0603": (0.775, 0.9, 0.95, 1.6, 0.8),
    "0805": (0.95, 1.0, 1.45, 2.0, 1.25),
    "1206": (1.475, 1.15, 1.8, 3.2, 1.6),
    "1210": (1.475, 1.15, 2.7, 3.2, 2.5),
}


def chip(
    size: str = "0603",
    kind: str = "R",
    *,
    centre=None,
    pad_width=None,
    pad_height=None,
    mark: str = "",
) -> Footprint:
    """A two-terminal chip: 0603 to 2512 (``kind`` R) or 0603 to 1210 (``kind`` C).

    Resistors, thermistors and chip fuses take the pattern R, ceramic
    capacitors the pattern C. Defaults: Resistor_SMD.pretty/R_<size>_*Metric
    and Capacitor_SMD.pretty/C_<size>_*Metric. ``mark`` is for a chip with a
    polarity: ``CATHODE`` for a light-emitting diode, ``PLUS`` for a tantalum
    capacitor.
    """
    table = {"R": _CHIP_R, "C": _CHIP_C}[kind]
    if size not in table:
        raise KeyError(f"no chip pattern {kind} {size}: one of {', '.join(table)}")
    x, width, height, length, body_width = table[size]
    x, width, height = centre or x, pad_width or width, pad_height or height
    name = f"{kind}_{size}" + (
        ""
        if (centre, pad_width, pad_height) == (None, None, None)
        else f"_x{_n(x)}_{_n(width)}x{_n(height)}"
    )
    name += f"_{mark}" if mark else ""
    return _make(
        name,
        f"chip {size}, pattern {kind}",
        f"{_KICAD}: {'Resistor' if kind == 'R' else 'Capacitor'}_SMD.pretty, {kind}_{size}",
        [Pad("1", -x, 0.0, width, height), Pad("2", x, 0.0, width, height)],
        (-length / 2, -body_width / 2, length / 2, body_width / 2),
        mark=mark,
    )


def sod(size: str = "123", *, centre=None, pad_width=None, pad_height=None) -> Footprint:
    """A small-outline diode, SOD-123 or SOD-323; pad 1 is the cathode.

    Defaults: Diode_SMD.pretty/D_SOD-123 and D_SOD-323.
    """
    x, width, height, length, body_width = {
        "123": (1.65, 0.9, 1.2, 2.7, 1.6),
        "323": (1.05, 0.6, 0.45, 1.7, 1.25),
    }[size]
    x, width, height = centre or x, pad_width or width, pad_height or height
    return _make(
        f"SOD-{size}",
        f"diode SOD-{size}, pad 1 cathode",
        f"{_KICAD}: Diode_SMD.pretty, D_SOD-{size}",
        [Pad("1", -x, 0.0, width, height), Pad("2", x, 0.0, width, height)],
        (-length / 2, -body_width / 2, length / 2, body_width / 2),
        mark=CATHODE,
    )


def gullwing(
    name: str,
    pins: int,
    *,
    pitch: float,
    row: float,
    pad_width: float,
    pad_height: float,
    body: tuple[float, float],
    source: str,
    skip: tuple[int, ...] = (),
) -> Footprint:
    """Two rows of leads, numbered down the left row and up the right one.

    ``row`` is the distance of a pad centre from the middle; ``skip`` leaves
    positions out (a five-lead SOT-23 has no lead in the middle of its right
    row) and the leads that remain are numbered in order.
    """
    side = (pins + len(skip)) // 2
    places = [(-row, (index - (side - 1) / 2) * pitch) for index in range(side)]
    places += [(row, ((side - 1) / 2 - index) * pitch) for index in range(side)]
    pads, number = [], 0
    for position, (x, y) in enumerate(places, start=1):
        if position in skip:
            continue
        number += 1
        pads.append(Pad(str(number), x, round(y, 4), pad_width, pad_height))
    return _make(
        name,
        f"{pins} gull-wing leads, pitch {pitch:g} mm",
        source,
        pads,
        (-body[0] / 2, -body[1] / 2, body[0] / 2, body[1] / 2),
        mark=PIN_1,
    )


def sot23(pins: int = 3) -> Footprint:
    """SOT-23 with 3, 5 or 6 leads. Defaults: Package_TO_SOT_SMD.pretty/SOT-23, SOT-23-5, SOT-23-6."""
    source = f"{_KICAD}: Package_TO_SOT_SMD.pretty, SOT-23{'' if pins == 3 else f'-{pins}'}"
    if pins == 3:
        pads = [
            Pad("1", -0.9375, -0.95, 1.475, 0.6),
            Pad("2", -0.9375, 0.95, 1.475, 0.6),
            Pad("3", 0.9375, 0.0, 1.475, 0.6),
        ]
        return _make(
            "SOT-23", "SOT-23, 3 leads", source, pads, (-0.65, -1.45, 0.65, 1.45), mark=PIN_1
        )
    if pins not in (5, 6):
        raise KeyError("SOT-23 has 3, 5 or 6 leads")
    return gullwing(
        f"SOT-23-{pins}",
        pins,
        pitch=0.95,
        row=1.1375,
        pad_width=1.325,
        pad_height=0.6,
        body=(1.6, 2.9),
        source=source,
        skip=(5,) if pins == 5 else (),
    )


def sc70(pins: int = 5) -> Footprint:
    """SC-70 with 5 or 6 leads. Defaults: Package_TO_SOT_SMD.pretty/SOT-353_SC-70-5, SOT-363_SC-70-6."""
    if pins not in (5, 6):
        raise KeyError("SC-70 has 5 or 6 leads here")
    return gullwing(
        f"SC-70-{pins}",
        pins,
        pitch=0.65,
        row=0.8375,
        pad_width=1.025,
        pad_height=0.35,
        body=(1.25, 2.0),
        skip=(5,) if pins == 5 else (),
        source=f"{_KICAD}: Package_TO_SOT_SMD.pretty, SOT-3{'5' if pins == 5 else '6'}3_SC-70-{pins}",
    )


def soic(
    pins: int = 8,
    *,
    pitch: float = 1.27,
    row: float = 2.475,
    pad_width: float = 1.95,
    pad_height: float = 0.6,
    body: tuple[float, float] = (3.9, 4.9),
) -> Footprint:
    """A small-outline package. Defaults: Package_SO.pretty/SOIC-8_3.9x4.9mm_P1.27mm."""
    length = body[1] if pins == 8 else (pins / 2 - 1) * pitch + 1.09
    return gullwing(
        f"SOIC-{pins}_P{_n(pitch)}_R{_n(row)}",
        pins,
        pitch=pitch,
        row=row,
        pad_width=pad_width,
        pad_height=pad_height,
        body=(body[0], length),
        source=f"{_KICAD}: Package_SO.pretty, SOIC-8_3.9x4.9mm_P1.27mm (row, pad, pitch)",
    )


def dpak2(
    *,
    lead_x: float = -7.65,
    lead_pitch: float = 5.08,
    lead: tuple[float, float] = (4.6, 1.1),
    tab_x: float = 1.5,
    tab: tuple[float, float] = (9.4, 10.8),
) -> Footprint:
    """TO-263-2 (D2PAK): leads 1 and 3, tab 2. Defaults: Package_TO_SOT_SMD.pretty/TO-263-2."""
    pads = [
        Pad("1", lead_x, -lead_pitch / 2, *lead),
        Pad("2", tab_x, 0.0, *tab),
        Pad("3", lead_x, lead_pitch / 2, *lead),
    ]
    return _make(
        "TO-263-2",
        "TO-263-2 (D2PAK), tab is pad 2",
        f"{_KICAD}: Package_TO_SOT_SMD.pretty, TO-263-2",
        pads,
        (-3.4, -5.0, 6.2, 5.0),
        mark=PIN_1,
    )


def inline(
    name: str,
    pins: int,
    *,
    pitch: float,
    drill: float,
    pad: tuple[float, float],
    body: tuple[float, float, float, float],
    source: str,
    along: str = "x",
) -> Footprint:
    """Through-hole pins in one line, pin 1 at the origin and square."""
    pads = []
    for index in range(pins):
        x, y = (index * pitch, 0.0) if along == "x" else (0.0, index * pitch)
        pads.append(
            Pad(str(index + 1), x, y, pad[0], pad[1], drill, "rect" if index == 0 else "oval")
        )
    return _make(
        name,
        f"{pins} pins in line, pitch {pitch:g} mm, drill {drill:g} mm",
        source,
        pads,
        body,
        mark=PIN_1,
    )


def to220(
    pins: int = 3,
    *,
    pitch: float = 2.54,
    drill: float = 1.1,
    pad: tuple[float, float] = (1.905, 2.0),
) -> Footprint:
    """TO-220 standing, pins in line. Defaults: Package_TO_SOT_THT.pretty/TO-220-3_Vertical."""
    span = (pins - 1) * pitch
    return inline(
        f"TO-220-{pins}_Vertical",
        pins,
        pitch=pitch,
        drill=drill,
        pad=pad,
        body=(span / 2 - 5.0, -3.15, span / 2 + 5.0, 1.25),
        source=f"{_KICAD}: Package_TO_SOT_THT.pretty, TO-220-3_Vertical",
    )


def pin_header(
    rows: int = 1, columns: int = 2, *, pitch: float = 2.54, drill: float = 1.0, pad: float = 1.7
) -> Footprint:
    """A pin header or socket of ``rows`` x ``columns`` pins, numbered across the rows.

    One row: pins run along y. Two rows: odd pins in the first row, even in
    the second. Defaults: Connector_PinHeader_2.54mm.pretty/PinHeader_1x03 and
    2x03_P2.54mm_Vertical; pass ``pitch``, ``drill`` and ``pad`` for another grid.
    """
    pads = []
    for index in range(rows * columns):
        row, column = (index % rows, index // rows)
        pads.append(
            Pad(
                str(index + 1),
                row * pitch,
                column * pitch,
                pad,
                pad,
                drill,
                "rect" if index == 0 else "circle",
            )
        )
    half = pitch / 2
    return _make(
        f"PinHeader_{rows}x{columns:02d}_P{_n(pitch)}",
        f"pin header {rows} x {columns}, pitch {pitch:g} mm",
        f"{_KICAD}: Connector_PinHeader_2.54mm.pretty, PinHeader_1x03 and 2x03_P2.54mm_Vertical",
        pads,
        (-half, -half, (rows - 1) * pitch + half, (columns - 1) * pitch + half),
        margin=0.5,
        mark=PIN_1,
    )


def dip(
    pins: int = 4, *, row: float = 7.62, pitch: float = 2.54, drill: float = 0.8, pad: float = 1.6
) -> Footprint:
    """A dual in-line package (opto-isolator, relay, module). Defaults: Package_DIP.pretty/DIP-4_W7.62mm."""
    side = pins // 2
    pads = [
        Pad(str(i + 1), 0.0, i * pitch, pad, pad, drill, "rect" if i == 0 else "circle")
        for i in range(side)
    ]
    pads += [
        Pad(str(side + i + 1), row, (side - 1 - i) * pitch, pad, pad, drill, "circle")
        for i in range(side)
    ]
    return _make(
        f"DIP-{pins}_W{_n(row)}",
        f"DIP-{pins}, rows {row:g} mm apart",
        f"{_KICAD}: Package_DIP.pretty, DIP-4_W7.62mm",
        pads,
        (0.6, -1.3, row - 0.6, (side - 1) * pitch + 1.3),
        mark=PIN_1,
    )


def coax_vertical(
    name: str = "SMA_Vertical",
    *,
    centre_drill: float = 1.5,
    centre_pad: float = 2.05,
    leg_offset: float = 2.54,
    leg_drill: float = 1.7,
    leg_pad: float = 2.25,
    body: float = 6.5,
    source: str | None = None,
) -> Footprint:
    """A coaxial jacket standing on the board: centre pin 1, four legs 2.

    Defaults: Connector_Coaxial.pretty/SMA_Amphenol_132134_Vertical. An MCX
    or another jack has other sizes: pass them from its data sheet, with a
    name of its own.
    """
    pads = [Pad("1", 0.0, 0.0, centre_pad, centre_pad, centre_drill, "circle")]
    pads += [
        Pad("2", sx * leg_offset, sy * leg_offset, leg_pad, leg_pad, leg_drill, "circle")
        for sx in (-1, 1)
        for sy in (-1, 1)
    ]
    return _make(
        name,
        "coaxial jack, vertical: pad 1 centre, pads 2 shell",
        source or f"{_KICAD}: Connector_Coaxial.pretty, SMA_Amphenol_132134_Vertical",
        pads,
        (-body / 2, -body / 2, body / 2, body / 2),
    )


def module(
    name: str,
    pins: dict[str, tuple[float, float]],
    *,
    drill: float,
    pad: float,
    body: tuple[float, float, float, float],
    source: str,
) -> Footprint:
    """A through-hole module with pins anywhere: an isolated converter, a relay, a fuse holder.

    ``pins`` maps a pin number to its place. There is no default: the places
    come from the data sheet of the part, which ``source`` names.
    """
    first = next(iter(pins))
    pads = [
        Pad(str(number), x, y, pad, pad, drill, "rect" if number == first else "circle")
        for number, (x, y) in pins.items()
    ]
    return _make(
        name,
        f"through-hole module, {len(pads)} pins",
        source,
        pads,
        body,
        margin=0.5,
        mark=PIN_1,
    )


def two_pin_tht(
    name: str,
    *,
    pitch: float,
    drill: float,
    pad: float,
    body: tuple[float, float],
    source: str,
    mark: str = "",
) -> Footprint:
    """Two wire leads ``pitch`` apart: a leaded capacitor, an axial resistor, a fuse.

    There is no default: lead spacing, wire and body come from the data sheet.
    ``mark`` is for a part with a polarity: ``PLUS`` for an electrolytic
    capacitor, ``CATHODE`` for a diode; pad 1 is that lead.
    """
    pads = [
        Pad("1", 0.0, 0.0, pad, pad, drill, "circle"),
        Pad("2", pitch, 0.0, pad, pad, drill, "circle"),
    ]
    return _make(
        name,
        f"two leads {pitch:g} mm apart, drill {drill:g} mm",
        source,
        pads,
        (pitch / 2 - body[0] / 2, -body[1] / 2, pitch / 2 + body[0] / 2, body[1] / 2),
        mark=mark,
    )
