"""Writes the driver board: schematic, layout, project and library.

    python generate_board.py [--out-dir <folder>]

The circuit is in ``circuit.py``, its values in ``params.py`` (which reads
the design basis), the placement and the copper areas in ``layout.py``. The
signal tracks are those of ``routes.json``, which ``route_board.py`` finds;
this script refuses them when the placement or a net has changed since.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import boardext  # noqa: E402
import layout  # noqa: E402
import params  # noqa: E402
import route_board  # noqa: E402
from hwcheck import spec  # noqa: E402
from pcblib import writer  # noqa: E402


def board():
    b = layout.build()
    routes = json.loads((HERE / "routes.json").read_text(encoding="utf-8"))
    if routes["fingerprint"] != route_board.fingerprint(b):
        raise SystemExit("routes.json belongs to another placement: run route_board.py, then this script")
    size, drill = routes["via_mm"]
    for net, found in routes["routes"].items():
        for layer, width, points in found["tracks"]:
            b.track(net, [tuple(q) for q in points], width=width, layer=layer)
        for at in found["vias"]:
            b.via(net, tuple(at), size=size, drill=drill)
    return b


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=HERE)
    out = parser.parse_args().out_dir
    if spec.load()["shim_coil_channels_count"] + 1 != params.CHANNELS:
        raise SystemExit("the board has nine channels, the design basis another number")
    b = board()
    writer.write(b.circuit, b, out)
    path = out / f"{b.circuit.name}.kicad_pro"
    path.write_text(boardext.project(path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
