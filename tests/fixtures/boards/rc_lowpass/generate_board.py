"""Fixture of the harness: an RC low-pass on a two-layer board.

Not a board of the device: its values are made up. It shows the whole route
of a board: the circuit as data, and from it the schematic, the layout and
the library of the project, all written by ``pcblib.writer``.

    python generate_board.py [--out-dir <folder>]
"""

# hwcheck: no-spec -- fixture of the harness, it holds no number of the device

import argparse
from pathlib import Path

from pcblib import footprints, symbols, writer

R_OHM, C_FARAD = "1k", "100n"  # made-up values: corner at 1 / (2 pi R C) = 1.59 kHz


def circuit() -> writer.Circuit:
    c = writer.Circuit("rc_lowpass", title="RC low-pass (fixture of the harness)")
    header = footprints.pin_header(1, 2)
    c.part("J1", symbols.connector(2), "IN", header, MPN="FIXTURE-HEADER-2")
    c.part("J2", symbols.connector(2), "OUT", header, MPN="FIXTURE-HEADER-2")
    c.part("R1", symbols.resistor(), R_OHM, footprints.chip("0603"), MPN="FIXTURE-R-1K")
    c.part("C1", symbols.capacitor(), C_FARAD, footprints.chip("0603", "C"), MPN="FIXTURE-C-100N")
    c.net("IN", ("J1", "1"), ("R1", "1"))
    c.net("OUT", ("R1", "2"), ("C1", "1"), ("J2", "1"))
    c.net("GND", ("J1", "2"), ("C1", "2"), ("J2", "2"))
    return c


def board(c: writer.Circuit) -> writer.Board:
    b = writer.Board(c, width=30.0, height=16.0)
    b.place("J1", 4.0, 6.0)
    b.place("J2", 26.0, 6.0)
    b.place("R1", 12.0, 6.0)
    b.place("C1", 19.0, 8.0, rotation=270.0)  # pad 1 up, towards the signal
    b.track("IN", [b.pad("J1", "1"), b.pad("R1", "1")])
    out = b.pad("C1", "1")
    b.track("OUT", [b.pad("R1", "2"), (out[0], 6.0), b.pad("J2", "1")])
    b.track("OUT", [(out[0], 6.0), out])
    ground = b.pad("C1", "2")
    # Ground runs on the back, between the two headers; the capacitor reaches it through a via.
    via = (ground[0], 11.5)
    b.track(
        "GND", [b.pad("J1", "2"), (4.0, 11.5), via, (26.0, 11.5), b.pad("J2", "2")], layer="B.Cu"
    )
    b.via("GND", via)
    b.track("GND", [ground, via])
    return b


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    c = circuit()
    writer.write(c, board(c), out)


if __name__ == "__main__":
    main()
