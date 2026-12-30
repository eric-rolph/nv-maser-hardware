"""What the layout of this board needs beyond ``pcblib.writer.Board``: holes, legends, small references."""

from __future__ import annotations

import json
import re

from pcblib import writer
from pcblib.sexpr import Q, uid


_PACKAGE_REFERENCE = re.compile(
    r'(\(property\s+"Reference"\s+"U(?!1")\d+"\s+\(at )[-\d.]+ [-\d.]+([^)]*\)\s+\(layer "F\.SilkS"\)\s+'
    r"\(effects\s+\(font\s+\(size )1 1(\)\s+\(thickness )0\.15"
)
_CHIP_REFERENCE = re.compile(r'(\(property\s+"Reference"\s+"[RC]\d+"\s+\(at [^)]*\)\s+\(layer )"F\.SilkS"')


def project(text: str) -> str:
    """The project file of the writer with one rule set.

    Every surface pad of ground has a track and a via of its own to the plane
    (``route_board.py``), so one spoke to the pour around it is enough.
    """
    doc = json.loads(text)
    doc["board"]["design_settings"]["rules"]["min_resolved_spokes"] = 1
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


class Board(writer.Board):
    """A board with round holes (drawn on the outline layer) and texts on the silkscreen."""

    def __init__(self, circuit: writer.Circuit, **options) -> None:
        super().__init__(circuit, **options)
        self.holes: list[tuple[float, float, float]] = []
        self.legends: list[tuple[str, float, float, float, float]] = []

    def hole(self, x: float, y: float, diameter: float) -> None:
        """A hole without copper, cut with the outline of the board."""
        self.holes.append((x, y, diameter))

    def legend(self, text: str, x: float, y: float, size: float = 1.0, rotation: float = 0.0) -> None:
        self.legends.append((text, x, y, size, rotation))

    def text(self) -> str:
        """The board file of the writer with the holes and the legends before its last bracket."""
        name = self.circuit.name
        ox, oy = self.ORIGIN
        items = []
        for index, (x, y, diameter) in enumerate(self.holes):
            items.append([
                "gr_circle", ["center", ox + x, oy + y], ["end", ox + x + diameter / 2, oy + y],
                ["stroke", ["width", 0.1], ["type", "default"]], ["fill", "none"],
                ["layer", Q("Edge.Cuts")], ["uuid", uid(name, "hole", index)],
            ])  # fmt: skip
        for index, (text, x, y, size, rotation) in enumerate(self.legends):
            items.append([
                "gr_text", Q(text), ["at", round(ox + x, 4), round(oy + y, 4), rotation], ["layer", Q("F.SilkS")],
                ["uuid", uid(name, "legend", index)],
                ["effects", ["font", ["size", size, size], ["thickness", round(0.15 * size, 3)]]],
            ])  # fmt: skip
        body = super().text().rstrip()
        # The chips stand too close for their references on the board: those go to the drawing layer.
        # Those of the circuits go under their bodies.
        body = _PACKAGE_REFERENCE.sub(r"\g<1>0 0\g<2>0.65 0.65\g<3>0.11", body)
        body = _CHIP_REFERENCE.sub(r'\g<1>"F.Fab"', body)
        assert body.endswith(")")
        return body[:-1] + "\n" + "\n".join(writer.dumps(item) for item in items) + "\n)\n"
