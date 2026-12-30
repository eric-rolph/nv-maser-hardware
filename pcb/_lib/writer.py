"""A circuit as data, written as a KiCad project that needs no outside library.

The generator of a board describes the circuit and the layout, and this
module writes the files that KiCad's rule checks and exports read::

    from pcblib import footprints, symbols, writer

    circuit = writer.Circuit("rc_lowpass", title="RC low-pass")
    circuit.part("R1", symbols.resistor(), "1k", footprints.chip("0603"), MPN="...")
    circuit.part("C1", symbols.capacitor(), "100n", footprints.chip("0603", "C"))
    circuit.net("OUT", ("R1", "2"), ("C1", "1"))
    ...
    board = writer.Board(circuit, width=30.0, height=20.0)
    board.place("R1", 10.0, 10.0)
    board.track("OUT", [board.pad("R1", "2"), board.pad("C1", "1")])
    writer.write(circuit, board, out_dir)

``write`` puts into the folder: ``<name>.kicad_sch``, ``<name>.kicad_pcb``,
``<name>.kicad_pro``, the library of exactly the symbols and footprints that
the board uses (``<name>.kicad_sym``, ``<name>.pretty/``) and the two tables
that point KiCad to them, relative to the project. A folder written this way
opens in KiCad and passes its checks on a machine that has no KiCad library
installed.

Every part that has a wrong way round carries a mark on the silkscreen (see
``pcblib.footprints``), and the project states what the board house can make
(:data:`HOUSE_LIMITS`), so that KiCad's rule check fails a track, a gap, a
hole or a ring that is too small. A net that needs more distance gets a net
class: ``board.net_class("HV", ["DRAIN"], clearance=1.5)``.

What it does not do: route. Tracks, vias and zones are given by the
generator, as lists of points. Every part stands on the front side. The
schematic joins pins by net labels, not by drawn wires.

The files are in the format of KiCad 8, which later versions read. They are
the same in every run: no time stamp, and identifiers derived from names.
"""

from __future__ import annotations

import dataclasses
import json
import math
from pathlib import Path

from .footprints import MARK_LINE, Footprint
from .sexpr import Q, dumps, uid
from .symbols import Symbol, expression

SCH_VERSION, PCB_VERSION = 20231120, 20240108
GENERATOR = [["generator", Q("pcblib")], ["generator_version", Q("8.0")]]
Point = tuple[float, float]
_FONT = ["effects", ["font", ["size", 1.27, 1.27]]]
_HIDDEN = ["effects", ["font", ["size", 1.27, 1.27]], ["hide", "yes"]]


class CircuitError(ValueError):
    """The description of the circuit or of the layout contradicts itself."""


@dataclasses.dataclass(frozen=True)
class HouseLimits:
    """The smallest features a board house makes, in mm: the floor of KiCad's rule check."""

    track: float
    clearance: float
    ring: float  # copper around a plated hole
    hole: float = 0.2
    copper_to_edge: float = 0.4
    hole_to_hole: float = 0.45


HOUSE_SOURCE = "https://jlcpcb.com/capabilities/pcb-capabilities, read 2026-12-29"
# (copper layers, copper weight in oz) -> what one usual board house states. The ring is that
# of a plated hole with a part in it (for 1 oz the page calls it the absolute minimum), the hole
# is its preferred smallest via hole, the distance of holes that of pad holes, the distance from
# copper to the edge that of a scored edge (a routed one allows 0.2 mm). A board can ask for more. Another house or another process: pass ``limits=HouseLimits(...)`` with its source
# in the generator.
HOUSE_LIMITS = {
    (2, 1): HouseLimits(track=0.10, clearance=0.10, ring=0.18),
    (4, 1): HouseLimits(track=0.09, clearance=0.09, ring=0.15),
    (2, 2): HouseLimits(track=0.16, clearance=0.16, ring=0.254),
    (4, 2): HouseLimits(track=0.15, clearance=0.15, ring=0.254),
}


@dataclasses.dataclass(frozen=True)
class NetClass:
    name: str
    nets: tuple[str, ...]
    clearance: float
    track_width: float


@dataclasses.dataclass
class Part:
    ref: str
    symbol: Symbol
    value: str
    footprint: Footprint | None
    fields: dict[str, str]
    sim: dict[str, str]


class Circuit:
    """Parts and the nets that join their pins."""

    def __init__(self, name: str, *, title: str = "", notes: list[str] | None = None) -> None:
        self.name, self.title = name, title or name
        self.parts: dict[str, Part] = {}
        self.nets: dict[str, list[tuple[str, str]]] = {}
        self.open_pins: set[tuple[str, str]] = set()
        self.texts: list[str] = list(notes or [])

    def part(
        self,
        ref: str,
        symbol: Symbol,
        value: str,
        footprint: Footprint | None = None,
        *,
        sim: dict[str, str] | None = None,
        **fields: str,
    ) -> Part:
        """Add a part. ``fields`` become fields of the symbol (``MPN="..."``).

        ``sim`` holds KiCad's simulation fields without their prefix:
        ``{"Device": "V", "Params": "dc=0 ac=1"}`` becomes ``Sim.Device`` and
        ``Sim.Params``. A part without a footprint is not on the board (a
        source of a testbench).
        """
        if ref in self.parts:
            raise CircuitError(f"the part {ref} is added twice")
        self.parts[ref] = Part(ref, symbol, str(value), footprint, dict(fields), dict(sim or {}))
        return self.parts[ref]

    def net(self, name: str, *pins: tuple[str, str]) -> None:
        """Join pins: ``net("OUT", ("R1", "2"), ("C1", "1"))``. May be called again to add pins."""
        for ref, pin in pins:
            if ref not in self.parts:
                raise CircuitError(f"net {name}: there is no part {ref}")
            self.parts[ref].symbol.pin(pin)
            taken = self.net_of(ref, str(pin))
            if taken is not None or (ref, str(pin)) in self.open_pins:
                raise CircuitError(
                    f"net {name}: pin {pin} of {ref} is already on {taken or 'no net, by declaration'}"
                )
            self.nets.setdefault(name, []).append((ref, str(pin)))

    def not_connected(self, ref: str, *pins: str) -> None:
        """Declare pins that are left open on purpose."""
        for pin in pins:
            self.parts[ref].symbol.pin(pin)
            if self.net_of(ref, str(pin)) is not None:
                raise CircuitError(f"pin {pin} of {ref} is on a net and cannot be declared open")
            self.open_pins.add((ref, str(pin)))

    def text(self, line: str) -> None:
        """A line of text on the sheet; one that begins with a dot is a directive of the simulator."""
        self.texts.append(line)

    def net_of(self, ref: str, pin: str) -> str | None:
        for name, pins in self.nets.items():
            if (ref, str(pin)) in pins:
                return name
        return None

    def check(self) -> None:
        """Every pin is on a net of at least two pins, or declared open."""
        problems = []
        for part in self.parts.values():
            for pin in part.symbol.pins:
                if (
                    self.net_of(part.ref, pin.number) is None
                    and (part.ref, pin.number) not in self.open_pins
                ):
                    problems.append(
                        f"pin {pin.number} ({pin.name}) of {part.ref} is on no net and not declared open"
                    )
        for name, pins in self.nets.items():
            if len(pins) < 2:
                problems.append(f"net {name} has one pin only ({pins[0][0]} pin {pins[0][1]})")
        if problems:
            raise CircuitError("; ".join(problems))

    def symbols(self) -> list[Symbol]:
        found: dict[str, Symbol] = {}
        for part in self.parts.values():
            other = found.setdefault(part.symbol.name, part.symbol)
            if other != part.symbol:
                raise CircuitError(f"two different symbols are both called {part.symbol.name}")
        return [found[name] for name in sorted(found)]

    def footprints(self) -> list[Footprint]:
        found: dict[str, Footprint] = {}
        for part in self.parts.values():
            if part.footprint is None:
                continue
            other = found.setdefault(part.footprint.name, part.footprint)
            if other != part.footprint:
                raise CircuitError(
                    f"two different footprints are both called {part.footprint.name}"
                )
        return [found[name] for name in sorted(found)]


# --------------------------------------------------------------------------- #
# schematic
# --------------------------------------------------------------------------- #


def _places(circuit: Circuit) -> dict[str, Point]:
    """Where each part stands on the sheet: rows of six, on the grid."""
    places, x, y, tallest = {}, 38.1, 38.1, 0.0
    for index, part in enumerate(circuit.parts.values()):
        if index and index % 6 == 0:
            x, y, tallest = 38.1, y + 2 * tallest + 33.02, 0.0
        tallest = max(tallest, part.symbol.half_height)
        places[part.ref] = (x, round(y + 1.27 * round(part.symbol.half_height / 1.27), 2))
        x += 58.42
    return places


def schematic(circuit: Circuit) -> str:
    """The text of ``<name>.kicad_sch``."""
    circuit.check()
    name, root = circuit.name, uid(circuit.name, "sheet")
    items: list[list] = []
    for part in circuit.parts.values():
        symbol = part.symbol
        x, y = _places(circuit)[part.ref]
        footprint = f"{name}:{part.footprint.name}" if part.footprint else ""
        fields = {**part.fields, **{f"Sim.{key}": value for key, value in part.sim.items()}}
        properties = [
            [
                "property",
                Q("Reference"),
                Q(part.ref),
                ["at", x + 3.81, y - symbol.half_height - 3.81, 0],
                ["effects", ["font", ["size", 1.27, 1.27]], ["justify", "left"]],
            ],
            [
                "property",
                Q("Value"),
                Q(part.value),
                ["at", x + 3.81, y - symbol.half_height - 1.27, 0],
                ["effects", ["font", ["size", 1.27, 1.27]], ["justify", "left"]],
            ],
            ["property", Q("Footprint"), Q(footprint), ["at", x, y, 0], _HIDDEN],
            ["property", Q("Datasheet"), Q(""), ["at", x, y, 0], _HIDDEN],
            ["property", Q("Description"), Q(symbol.description), ["at", x, y, 0], _HIDDEN],
            *(
                ["property", Q(key), Q(value), ["at", x, y, 0], _HIDDEN]
                for key, value in sorted(fields.items())
            ),
        ]
        on_board = part.footprint is not None
        items.append(
            [
                "symbol",
                ["lib_id", Q(f"{name}:{symbol.name}")],
                ["at", x, y, 0],
                ["unit", 1],
                ["exclude_from_sim", "no"],
                ["in_bom", on_board],
                ["on_board", on_board],
                ["dnp", "no"],
                ["uuid", uid(name, "symbol", part.ref)],
                *properties,
                *(
                    ["pin", Q(pin.number), ["uuid", uid(name, "pin", part.ref, pin.number)]]
                    for pin in symbol.pins
                ),
                [
                    "instances",
                    [
                        "project",
                        Q(name),
                        ["path", Q(f"/{root}"), ["reference", Q(part.ref)], ["unit", 1]],
                    ],
                ],
            ]
        )
        for pin in symbol.pins:
            at = (round(x + pin.x, 2), round(y - pin.y, 2))
            net = circuit.net_of(part.ref, pin.number)
            if net is None:
                items.append(
                    ["no_connect", ["at", *at], ["uuid", uid(name, "nc", part.ref, pin.number)]]
                )
                continue
            # The label points away from the body: opposite to the pin line.
            angle = {0: 180, 180: 0, 270: 90, 90: 270}[pin.angle]
            items.append(
                [
                    "global_label",
                    Q(net),
                    ["shape", "passive"],
                    ["at", *at, angle],
                    [
                        "effects",
                        ["font", ["size", 1.27, 1.27]],
                        ["justify", "right" if angle in (180, 270) else "left"],
                    ],
                    ["uuid", uid(name, "label", part.ref, pin.number)],
                    [
                        "property",
                        Q("Intersheetrefs"),
                        Q("${INTERSHEET_REFS}"),
                        ["at", 0, 0, 0],
                        _HIDDEN,
                    ],
                ]
            )
    for index, line in enumerate(circuit.texts):
        items.append(
            [
                "text",
                Q(line),
                ["exclude_from_sim", "no"],
                ["at", 38.1, 15.24 + 3.81 * index, 0],
                ["effects", ["font", ["size", 1.27, 1.27]], ["justify", "left", "bottom"]],
                ["uuid", uid(name, "text", index)],
            ]
        )
    doc = [
        "kicad_sch",
        ["version", SCH_VERSION],
        *GENERATOR,
        ["uuid", root],
        ["paper", Q("A3")],
        ["title_block", ["title", Q(circuit.title)]],
        ["lib_symbols", *(expression(symbol, name) for symbol in circuit.symbols())],
        *items,
        ["sheet_instances", ["path", Q("/"), ["page", Q("1")]]],
    ]
    return dumps(doc) + "\n"


def symbol_library(circuit: Circuit) -> str:
    """The text of ``<name>.kicad_sym``: the symbols that the circuit uses."""
    doc = [
        "kicad_symbol_lib",
        ["version", SCH_VERSION],
        *GENERATOR,
        *(expression(symbol, None) for symbol in circuit.symbols()),
    ]
    return dumps(doc) + "\n"


# --------------------------------------------------------------------------- #
# board
# --------------------------------------------------------------------------- #

_COPPER = {2: ["F.Cu", "B.Cu"], 4: ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]}
_LAYER_NUMBERS = {"F.Cu": 0, "In1.Cu": 1, "In2.Cu": 2, "B.Cu": 31}
_OTHER_LAYERS = [
    [34, Q("B.Paste"), "user"],
    [35, Q("F.Paste"), "user"],
    [36, Q("B.SilkS"), "user", Q("B.Silkscreen")],
    [37, Q("F.SilkS"), "user", Q("F.Silkscreen")],
    [38, Q("B.Mask"), "user"],
    [39, Q("F.Mask"), "user"],
    [44, Q("Edge.Cuts"), "user"],
    [46, Q("B.CrtYd"), "user", Q("B.Courtyard")],
    [47, Q("F.CrtYd"), "user", Q("F.Courtyard")],
    [48, Q("B.Fab"), "user"],
    [49, Q("F.Fab"), "user"],
]


def _text(value: str, at: tuple, layer: str, size: float = 1.0, hide: bool = False) -> list:
    return [
        ["at", *at],
        ["layer", Q(layer)],
        *([["hide", "yes"]] if hide else []),
        ["effects", ["font", ["size", size, size], ["thickness", round(size * 0.15, 3)]]],
        Q(value),
    ]


def _footprint_body(
    footprint: Footprint,
    ref: str,
    value: str,
    lib_id: str,
    rot: float,
    key: tuple,
    nets: dict[str, tuple[int, str]] | None,
    fields: dict[str, str] | None = None,
    description: str | None = None,
) -> list[list]:
    """The properties, outlines and pads of a footprint: in a library, or placed on a board."""

    def prop(name: str, text: str, at: tuple, layer: str, hide: bool = False) -> list:
        at_, layer_, *rest = _text(text, at, layer, hide=hide)
        return [
            "property",
            Q(name),
            rest[-1],
            at_,
            layer_,
            *rest[:-1],
            *([["uuid", uid(*key, "property", name)]] if nets is not None else []),
        ]

    x0, y0, x1, y1 = footprint.courtyard
    out = [
        prop("Reference", ref, ((x0 + x1) / 2, y0 - 1.0, rot), "F.SilkS"),
        prop("Value", value, ((x0 + x1) / 2, y1 + 1.0, rot), "F.Fab"),
        prop("Footprint", lib_id, (0, 0, rot), "F.Fab", hide=True),
        prop("Datasheet", "", (0, 0, rot), "F.Fab", hide=True),
        # On a board the description is that of the symbol, as KiCad carries it over.
        prop("Description", description or footprint.description, (0, 0, rot), "F.Fab", hide=True),
        # The fields of the symbol travel with the footprint, as KiCad keeps them.
        *(
            prop(name, text, (0, 0, rot), "F.Fab", hide=True)
            for name, text in sorted((fields or {}).items())
        ),
        ["attr", "through_hole" if footprint.through else "smd"],
    ]
    for layer, width, box in (
        ("F.CrtYd", 0.05, footprint.courtyard),
        ("F.Fab", 0.1, footprint.body),
    ):
        out.append(
            [
                "fp_rect",
                ["start", box[0], box[1]],
                ["end", box[2], box[3]],
                ["stroke", ["width", width], ["type", "solid"]],
                ["fill", "none"],
                ["layer", Q(layer)],
                *([["uuid", uid(*key, layer)]] if nets is not None else []),
            ]
        )
    for layer, width, shapes in (
        ("F.SilkS", MARK_LINE, footprint.silk),
        ("F.Fab", 0.1, footprint.fab),
    ):
        for index, (kind, *numbers) in enumerate(shapes):
            if kind == "dot":
                x, y, radius = numbers
                shape = ["fp_circle", ["center", x, y], ["end", round(x + radius, 3), y]]
                stroke, fill = 0, "solid"
            else:
                shape = ["fp_line", ["start", *numbers[:2]], ["end", *numbers[2:]]]
                stroke, fill = width, None
            out.append(
                [
                    *shape,
                    ["stroke", ["width", stroke], ["type", "solid"]],
                    *([["fill", fill]] if fill else []),
                    ["layer", Q(layer)],
                    *([["uuid", uid(*key, "mark", layer, index)]] if nets is not None else []),
                ]
            )
    for index, pad in enumerate(footprint.pads):
        layers = [Q("*.Cu"), Q("*.Mask")] if pad.through else [Q("F.Cu"), Q("F.Paste"), Q("F.Mask")]
        entry = [
            "pad",
            Q(pad.number),
            "thru_hole" if pad.through else "smd",
            pad.shape,
            ["at", pad.x, pad.y, *([rot] if rot else [])],
            ["size", pad.width, pad.height],
            *([["drill", pad.drill]] if pad.through else []),
            ["layers", *layers],
            *([["roundrect_rratio", 0.25]] if pad.shape == "roundrect" else []),
        ]
        if nets is not None:
            if pad.number in nets:
                entry.append(["net", nets[pad.number][0], Q(nets[pad.number][1])])
            entry.append(["uuid", uid(*key, "pad", index)])
        out.append(entry)
    return out


def footprint_file(footprint: Footprint) -> str:
    """The text of ``<footprint>.kicad_mod`` for the library of a board."""
    doc = [
        "footprint",
        Q(footprint.name),
        ["version", PCB_VERSION],
        *GENERATOR,
        ["layer", Q("F.Cu")],
        ["descr", Q(f"{footprint.description}. Sizes: {footprint.source}")],
        *_footprint_body(footprint, "REF**", footprint.name, "", 0, (), None),
    ]
    return dumps(doc) + "\n"


class Board:
    """The layout of a circuit: outline, places, tracks, vias and zones.

    Coordinates are millimetres from the top left corner of the outline,
    x to the right and y down, as KiCad shows them.

    ``clearance`` and ``track_width`` are the defaults of the board (the class
    ``Default``); :meth:`net_class` sets others for some nets. ``copper_oz``
    (1 or 2) and the number of layers choose the :data:`HOUSE_LIMITS` below
    which KiCad's rule check fails; ``limits`` gives others.
    """

    ORIGIN = (100.0, 100.0)  # where the corner of the outline lies on KiCad's sheet

    def __init__(
        self,
        circuit: Circuit,
        *,
        width: float,
        height: float,
        copper_layers: int = 2,
        thickness: float = 1.6,
        clearance: float = 0.2,
        track_width: float = 0.25,
        copper_oz: int = 1,
        limits: HouseLimits | None = None,
    ) -> None:
        if copper_layers not in _COPPER:
            raise CircuitError("a board has 2 or 4 copper layers")
        self.circuit, self.width, self.height = circuit, float(width), float(height)
        self.copper, self.thickness = _COPPER[copper_layers], float(thickness)
        if limits is None and (copper_layers, copper_oz) not in HOUSE_LIMITS:
            raise CircuitError(
                f"no limits are recorded for {copper_layers} layers of {copper_oz} oz copper: "
                "pass limits=HouseLimits(...) as the board house states them"
            )
        self.limits = limits or HOUSE_LIMITS[(copper_layers, copper_oz)]
        self.clearance, self.track_width = float(clearance), float(track_width)
        self._makeable("the board", self.clearance, self.track_width)
        self.classes: list[NetClass] = []
        self.places: dict[str, tuple[float, float, float]] = {}
        self.tracks: list[tuple[str, str, float, list[Point]]] = []
        self.vias: list[tuple[str, Point, float, float]] = []
        self.zones: list[tuple[str, str, list[Point]]] = []
        self.outline: list[Point] = [
            (0.0, 0.0),
            (self.width, 0.0),
            (self.width, self.height),
            (0.0, self.height),
        ]

    def _makeable(self, where: str, clearance: float, track_width: float) -> None:
        for what, value, least in (
            ("clearance", clearance, self.limits.clearance),
            ("track width", track_width, self.limits.track),
        ):
            if value < least - 1e-9:
                raise CircuitError(
                    f"{where}: a {what} of {value:g} mm is below the {least:g} mm of the board house"
                )

    def net_class(
        self,
        name: str,
        nets: list[str],
        *,
        clearance: float | None = None,
        track_width: float | None = None,
    ) -> None:
        """Give some nets a clearance and a default track width of their own.

        KiCad's rule check then holds the larger clearance around their copper, zones included.
        """
        if name == "Default" or name in {c.name for c in self.classes}:
            raise CircuitError(f"the net class {name} exists already")
        taken = {net: c.name for c in self.classes for net in c.nets}
        for net in nets:
            if self._net(net) in taken:
                raise CircuitError(f"the net {net} is already in the class {taken[net]}")
        wanted = NetClass(
            name,
            tuple(nets),
            self.clearance if clearance is None else float(clearance),
            self.track_width if track_width is None else float(track_width),
        )
        self._makeable(f"net class {name}", wanted.clearance, wanted.track_width)
        self.classes.append(wanted)

    def place(self, ref: str, x: float, y: float, rotation: float = 0.0) -> None:
        """Put a part on the front side, turned counter-clockwise by ``rotation`` degrees."""
        part = self.circuit.parts.get(ref)
        if part is None or part.footprint is None:
            raise CircuitError(f"{ref} is no part with a footprint")
        self.places[ref] = (float(x), float(y), float(rotation))

    def pad(self, ref: str, number: str) -> Point:
        """Where a pad of a placed part lies on the board: the end point of a track."""
        if ref not in self.places:
            raise CircuitError(f"{ref} is not placed yet")
        x, y, rotation = self.places[ref]
        pad = self.circuit.parts[ref].footprint.pad(number)
        turn = math.radians(rotation)
        return (
            round(x + pad.x * math.cos(turn) + pad.y * math.sin(turn), 4),
            round(y - pad.x * math.sin(turn) + pad.y * math.cos(turn), 4),
        )

    def _net(self, net: str) -> str:
        if net not in self.circuit.nets:
            raise CircuitError(f"the circuit has no net {net}")
        return net

    def track(
        self, net: str, points: list[Point], *, width: float | None = None, layer: str = "F.Cu"
    ) -> None:
        """Copper from point to point on one layer, as wide as the class of the net says or ``width``."""
        if layer not in self.copper or len(points) < 2:
            raise CircuitError(
                f"a track needs two points and one of the layers {', '.join(self.copper)}"
            )
        usual = next((c.track_width for c in self.classes if net in c.nets), self.track_width)
        self.tracks.append(
            (
                self._net(net),
                layer,
                usual if width is None else float(width),
                [(float(x), float(y)) for x, y in points],
            )
        )

    def via(self, net: str, at: Point, *, size: float = 0.8, drill: float = 0.4) -> None:
        self.vias.append((self._net(net), (float(at[0]), float(at[1])), float(size), float(drill)))

    def zone(self, net: str, layer: str, corners: list[Point] | None = None) -> None:
        """A filled area of copper on one layer (the whole board when no corners are given).

        KiCad fills it when it checks or exports the board; the file holds the outline.
        """
        if layer not in self.copper:
            raise CircuitError(f"a zone lies on one of the layers {', '.join(self.copper)}")
        self.zones.append(
            (self._net(net), layer, [(float(x), float(y)) for x, y in (corners or self.outline)])
        )

    def check(self) -> None:
        missing = sorted(
            ref
            for ref, part in self.circuit.parts.items()
            if part.footprint and ref not in self.places
        )
        if missing:
            raise CircuitError(f"not placed on the board: {', '.join(missing)}")
        for ref in sorted(self.places):
            part = self.circuit.parts[ref]
            pins = {pin.number for pin in part.symbol.pins}
            if not part.footprint.mark and (len(pins) > 2 or part.symbol.polarised):
                raise CircuitError(
                    f"{ref}: the footprint {part.footprint.name} has no mark for pad 1, and the part "
                    "can be placed the wrong way round: give the pattern a mark "
                    "(pcblib.footprints: CATHODE, PLUS, PIN_1)"
                )

    def text(self) -> str:
        """The text of ``<name>.kicad_pcb``."""
        self.circuit.check()
        self.check()
        circuit, name = self.circuit, self.circuit.name
        ox, oy = self.ORIGIN
        numbers = {net: index for index, net in enumerate(sorted(circuit.nets), start=1)}
        layers = [
            [_LAYER_NUMBERS[layer], Q(layer), "signal"] for layer in self.copper
        ] + _OTHER_LAYERS
        items: list[list] = []
        for ref in sorted(self.places):
            part = circuit.parts[ref]
            x, y, rotation = self.places[ref]
            nets = {}
            for pin in part.symbol.pins:
                net = circuit.net_of(ref, pin.number)
                if net is not None:
                    nets[pin.number] = (numbers[net], net)
            unknown = {pad.number for pad in part.footprint.pads} ^ {
                pin.number for pin in part.symbol.pins
            }
            if unknown:
                raise CircuitError(
                    f"{ref}: symbol {part.symbol.name} and footprint {part.footprint.name} "
                    f"do not have the same pins (differing: {sorted(unknown)})"
                )
            lib_id = f"{name}:{part.footprint.name}"
            items.append(
                [
                    "footprint",
                    Q(lib_id),
                    ["layer", Q("F.Cu")],
                    ["uuid", uid(name, "footprint", ref)],
                    ["at", ox + x, oy + y, *([rotation] if rotation else [])],
                    ["descr", Q(f"{part.footprint.description}. Sizes: {part.footprint.source}")],
                    ["path", Q(f"/{uid(name, 'symbol', ref)}")],
                    ["sheetname", Q("Root")],
                    ["sheetfile", Q(f"{name}.kicad_sch")],
                    *_footprint_body(
                        part.footprint,
                        ref,
                        part.value,
                        lib_id,
                        rotation,
                        (name, "footprint", ref),
                        nets,
                        part.fields,
                        part.symbol.description,
                    ),
                ]
            )
        corners = [(ox + x, oy + y) for x, y in self.outline]
        for index, (start, end) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True)):
            items.append(
                [
                    "gr_line",
                    ["start", *start],
                    ["end", *end],
                    ["stroke", ["width", 0.1], ["type", "default"]],
                    ["layer", Q("Edge.Cuts")],
                    ["uuid", uid(name, "edge", index)],
                ]
            )
        count = 0
        for net, layer, width, points in self.tracks:
            for start, end in zip(points, points[1:], strict=False):
                items.append(
                    [
                        "segment",
                        ["start", ox + start[0], oy + start[1]],
                        ["end", ox + end[0], oy + end[1]],
                        ["width", width],
                        ["layer", Q(layer)],
                        ["net", numbers[net]],
                        ["uuid", uid(name, "segment", count)],
                    ]
                )
                count += 1
        for index, (net, at, size, drill) in enumerate(self.vias):
            items.append(
                [
                    "via",
                    ["at", ox + at[0], oy + at[1]],
                    ["size", size],
                    ["drill", drill],
                    ["layers", Q(self.copper[0]), Q(self.copper[-1])],
                    ["net", numbers[net]],
                    ["uuid", uid(name, "via", index)],
                ]
            )
        for index, (net, layer, points) in enumerate(self.zones):
            items.append(
                [
                    "zone",
                    ["net", numbers[net]],
                    ["net_name", Q(net)],
                    ["layer", Q(layer)],
                    ["uuid", uid(name, "zone", index)],
                    ["hatch", "edge", 0.5],
                    ["connect_pads", ["clearance", self.clearance]],
                    ["min_thickness", 0.25],
                    ["filled_areas_thickness", "no"],
                    ["fill", "yes", ["thermal_gap", 0.5], ["thermal_bridge_width", 0.5]],
                    ["polygon", ["pts", *(["xy", ox + x, oy + y] for x, y in points)]],
                ]
            )
        doc = [
            "kicad_pcb",
            ["version", PCB_VERSION],
            *GENERATOR,
            ["general", ["thickness", self.thickness], ["legacy_teardrops", "no"]],
            ["paper", Q("A4")],
            ["layers", *layers],
            ["setup", ["pad_to_mask_clearance", 0]],
            ["net", 0, Q("")],
            *(["net", number, Q(net)] for net, number in numbers.items()),
            *items,
        ]
        return dumps(doc) + "\n"


def project(circuit: Circuit, board: Board | None) -> str:
    """The text of ``<name>.kicad_pro``: what the board house can make, and the net classes."""
    clearance, width = (board.clearance, board.track_width) if board else (0.2, 0.25)
    limits = board.limits if board else HOUSE_LIMITS[(2, 1)]
    classes = board.classes if board else []

    def entry(name: str, gap: float, track: float) -> dict:
        return {
            "name": name,
            "clearance": gap,
            "track_width": track,
            "via_diameter": 0.8,
            "via_drill": 0.4,
        }

    rules = {
        "min_clearance": limits.clearance,
        "min_track_width": limits.track,
        "min_via_annular_width": limits.ring,
        "min_via_diameter": round(limits.hole + 2 * limits.ring, 3),
        "min_through_hole_diameter": limits.hole,
        "min_copper_edge_clearance": limits.copper_to_edge,
        "min_hole_to_hole": limits.hole_to_hole,
    }
    doc = {
        "board": {"design_settings": {"rules": rules}},
        "meta": {"filename": f"{circuit.name}.kicad_pro", "version": 3},
        "net_settings": {
            "classes": [
                entry("Default", clearance, width),
                *(entry(c.name, c.clearance, c.track_width) for c in classes),
            ],
            "meta": {"version": 4},
            "netclass_patterns": [
                {"netclass": c.name, "pattern": net} for c in classes for net in c.nets
            ],
        },
    }
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def library_tables(name: str) -> dict[str, str]:
    """The two tables that point KiCad to the library of the board, beside the project."""

    def table(kind: str, target: str) -> str:
        return (
            dumps(
                [
                    kind,
                    ["version", 7],
                    [
                        "lib",
                        ["name", Q(name)],
                        ["type", Q("KiCad")],
                        ["uri", Q("${KIPRJMOD}/" + target)],
                        ["options", Q("")],
                        ["descr", Q("written by its generator")],
                    ],
                ]
            )
            + "\n"
        )

    return {
        "sym-lib-table": table("sym_lib_table", f"{name}.kicad_sym"),
        "fp-lib-table": table("fp_lib_table", f"{name}.pretty"),
    }


def files(circuit: Circuit, board: Board | None = None) -> dict[str, str]:
    """``{relative path: text}`` of the whole project."""
    name = circuit.name
    out = {
        f"{name}.kicad_sch": schematic(circuit),
        f"{name}.kicad_sym": symbol_library(circuit),
        f"{name}.kicad_pro": project(circuit, board),
        **library_tables(name),
    }
    for footprint in circuit.footprints():
        out[f"{name}.pretty/{footprint.name}.kicad_mod"] = footprint_file(footprint)
    if board is not None:
        out[f"{name}.kicad_pcb"] = board.text()
    return out


def write(circuit: Circuit, board: Board | None, out_dir: str | Path) -> list[Path]:
    """Write the project into ``out_dir`` (UTF-8, LF line endings). Returns the files."""
    written = []
    for name, text in sorted(files(circuit, board).items()):
        path = Path(out_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written
