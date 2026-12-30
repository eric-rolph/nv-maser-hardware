"""Schematic symbols as functions.

A symbol is built by a function and carries its own drawing and pins;
nothing is read from a KiCad library package. Two-terminal parts stand
upright with pin 1 at the top. Everything with more pins is a box with named
pins on its left and right side: plain, and enough for a schematic that a
generator writes and a rule check reads.

A symbol states no part: which pin number is the gate of a transistor
depends on its package and is given by the generator, from the data sheet.

Lengths are millimetres on KiCad's grid of 1.27.
"""

from __future__ import annotations

import dataclasses

from .sexpr import Q

GRID = 1.27


@dataclasses.dataclass(frozen=True)
class Pin:
    number: str
    name: str
    x: float  # where a wire connects
    y: float
    angle: int  # direction of the pin line from that point towards the body: 0, 90, 180, 270
    length: float = 2.54
    kind: str = "passive"  # KiCad's electrical type


@dataclasses.dataclass(frozen=True)
class Symbol:
    name: str
    prefix: str
    description: str
    pins: tuple[Pin, ...]
    graphics: tuple[list, ...]
    half_height: float
    power: bool = False
    polarised: bool = False  # two pins, and a wrong way round: its footprint needs a mark

    def pin(self, number: str) -> Pin:
        found = [pin for pin in self.pins if pin.number == str(number)]
        if not found:
            raise KeyError(
                f"symbol {self.name} has no pin {number!r} (it has {[p.number for p in self.pins]})"
            )
        return found[0]


def _stroke(width: float = 0.254) -> list:
    return ["stroke", ["width", width], ["type", "default"]]


def _line(*points, fill: str = "none") -> list:
    return [
        "polyline",
        ["pts", *(["xy", x, y] for x, y in points)],
        _stroke(),
        ["fill", ["type", fill]],
    ]


def _rect(x0, y0, x1, y1, fill: str = "none") -> list:
    return ["rectangle", ["start", x0, y0], ["end", x1, y1], _stroke(), ["fill", ["type", fill]]]


def _circle(x, y, radius) -> list:
    return ["circle", ["center", x, y], ["radius", radius], _stroke(), ["fill", ["type", "none"]]]


def _two_pin(
    name: str,
    prefix: str,
    description: str,
    graphics: list,
    names=("~", "~"),
    polarised: bool = False,
) -> Symbol:
    pins = (Pin("1", names[0], 0.0, 3.81, 270, 1.27), Pin("2", names[1], 0.0, -3.81, 90, 1.27))
    return Symbol(name, prefix, description, pins, tuple(graphics), 3.81, polarised=polarised)


def resistor() -> Symbol:
    return _two_pin("R", "R", "resistor", [_rect(-1.016, -2.54, 1.016, 2.54)])


def thermistor() -> Symbol:
    return _two_pin(
        "TH",
        "TH",
        "thermistor",
        [_rect(-1.016, -2.54, 1.016, 2.54), _line((-1.778, -1.905), (1.778, 1.905))],
    )


def fuse() -> Symbol:
    return _two_pin(
        "F", "F", "fuse", [_rect(-0.762, -2.54, 0.762, 2.54), _line((0.0, -2.54), (0.0, 2.54))]
    )


def capacitor() -> Symbol:
    plates = [
        _line((-2.032, 0.762), (2.032, 0.762)),
        _line((-2.032, -0.762), (2.032, -0.762)),
        _line((0.0, 2.54), (0.0, 0.762)),
        _line((0.0, -2.54), (0.0, -0.762)),
    ]
    return _two_pin("C", "C", "capacitor", plates)


def capacitor_polarised() -> Symbol:
    """An electrolytic or tantalum capacitor: pin 1 (top) is the positive lead."""
    plates = [
        _rect(-2.032, 0.508, 2.032, 1.016),
        _line((-2.032, -0.762), (2.032, -0.762)),
        _line((0.0, 2.54), (0.0, 1.016)),
        _line((0.0, -2.54), (0.0, -0.762)),
        _line((-1.778, 1.905), (-1.016, 1.905)),
        _line((-1.397, 1.524), (-1.397, 2.286)),
    ]
    return _two_pin(
        "C_POL",
        "C",
        "polarised capacitor, pin 1 positive",
        plates,
        names=("+", "-"),
        polarised=True,
    )


def inductor() -> Symbol:
    return _two_pin("L", "L", "inductor", [_rect(-1.016, -2.54, 1.016, 2.54, fill="outline")])


def diode(name: str = "D", description: str = "diode") -> Symbol:
    """A diode: pin 1 is the cathode (top), pin 2 the anode."""
    shape = [
        _line((-1.27, -1.27), (1.27, -1.27), (0.0, 1.27), (-1.27, -1.27)),
        _line((-1.27, 1.27), (1.27, 1.27)),
        _line((0.0, 2.54), (0.0, 1.27)),
        _line((0.0, -2.54), (0.0, -1.27)),
    ]
    return _two_pin(
        name, "D", description + ", pin 1 cathode", shape, names=("K", "A"), polarised=True
    )


def pin_diode() -> Symbol:
    return diode("D_PIN", "PIN diode")


def source(name: str = "VSRC", description: str = "voltage source of a testbench") -> Symbol:
    """A source for a simulation: pin 1 is the positive terminal. Set its ``sim`` fields per part."""
    shape = [
        _circle(0.0, 0.0, 2.54),
        _line((-0.635, 1.27), (0.635, 1.27)),
        _line((0.0, 0.635), (0.0, 1.905)),
    ]
    return _two_pin(name, "V", description, shape, names=("+", "-"))


def device(
    name: str,
    left: list[tuple],
    right: list[tuple] | None = None,
    *,
    prefix: str = "U",
    description: str = "",
) -> Symbol:
    """A box with pins on its left and right side, top to bottom.

    A pin is ``(number, name)`` or ``(number, name, kind)``; ``kind`` is
    KiCad's electrical type (``passive`` if not given; ``input``, ``output``,
    ``power_in``, ``power_out`` and so on).
    """
    right = right or []
    rows = max(len(left), len(right), 1)
    longest = max([len(str(p[1])) for p in (*left, *right)] or [1])
    half_width = GRID * max(4, 2 * ((longest + 3) // 2))
    half_height = GRID * (rows + 1)
    pins = []
    for side, entries in ((-1, left), (1, right)):
        for row, entry in enumerate(entries):
            number, pin_name, *kind = entry
            pins.append(
                Pin(
                    str(number),
                    str(pin_name),
                    side * (half_width + 2.54),
                    half_height - 2 * GRID * (row + 1) + GRID,
                    0 if side < 0 else 180,
                    2.54,
                    kind[0] if kind else "passive",
                )
            )
    body = _rect(-half_width, -half_height, half_width, half_height, fill="background")
    return Symbol(name, prefix, description or name, tuple(pins), (body,), half_height)


def transistor(name: str, pins: dict[str, str], *, description: str) -> Symbol:
    """A three-terminal device as a box: ``pins`` maps the terminal name to its pin number.

    ``transistor("JFET_N", {"G": "1", "D": "2", "S": "3"}, description=...)``.
    The first terminal stands on the left, the others on the right.
    """
    names = list(pins)
    return device(
        name,
        [(pins[names[0]], names[0])],
        [(pins[n], n) for n in names[1:]],
        prefix="Q",
        description=description,
    )


def connector(pins: int, name: str | None = None) -> Symbol:
    """A connector with ``pins`` pins on its left side, named by their numbers."""
    return device(
        name or f"CONN_{pins}",
        [(str(i + 1), str(i + 1)) for i in range(pins)],
        prefix="J",
        description=f"connector, {pins} pins",
    )


def coax() -> Symbol:
    """A coaxial jack: pin 1 centre, pin 2 shell."""
    return device("COAX", [("1", "In"), ("2", "Shell")], prefix="J", description="coaxial jack")


def power_flag() -> Symbol:
    """Tells the rule check that a net is driven from outside the sheet (a supply that arrives on a connector)."""
    pin = Pin("1", "pwr", 0.0, 0.0, 90, 0.0, "power_out")
    shape = _line(
        (0.0, 0.0), (0.0, 1.27), (-1.016, 1.905), (0.0, 2.54), (1.016, 1.905), (0.0, 1.27)
    )
    return Symbol("PWR_FLAG", "#FLG", "marks a net as driven", (pin,), (shape,), 2.54, power=True)


def expression(symbol: Symbol, library: str | None) -> list:
    """The symbol as KiCad writes it: in a library file, or (with ``library``) inside a schematic."""

    def text(key: str, value: str, y: float, hide: bool = False) -> list:
        effects = ["effects", ["font", ["size", 1.27, 1.27]], *([["hide", "yes"]] if hide else [])]
        return ["property", Q(key), Q(value), ["at", 0, y, 0], effects]

    pins = [
        [
            "pin",
            pin.kind,
            "line",
            ["at", pin.x, pin.y, pin.angle],
            ["length", pin.length],
            ["name", Q(pin.name), ["effects", ["font", ["size", 1.27, 1.27]]]],
            ["number", Q(pin.number), ["effects", ["font", ["size", 1.27, 1.27]]]],
        ]
        for pin in symbol.pins
    ]
    return [
        "symbol",
        Q(f"{library}:{symbol.name}" if library else symbol.name),
        *([["power"]] if symbol.power else []),
        ["pin_names", ["offset", 0.508]],
        ["exclude_from_sim", "no"],
        ["in_bom", "no" if symbol.power else "yes"],
        ["on_board", "no" if symbol.power else "yes"],
        text("Reference", symbol.prefix, symbol.half_height + 2.54),
        text("Value", symbol.name, -symbol.half_height - 2.54),
        text("Footprint", "", 0, hide=True),
        text("Datasheet", "", 0, hide=True),
        text("Description", symbol.description, 0, hide=True),
        ["symbol", Q(f"{symbol.name}_0_1"), *symbol.graphics],
        ["symbol", Q(f"{symbol.name}_1_1"), *pins],
    ]
