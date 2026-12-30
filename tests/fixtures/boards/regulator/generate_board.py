"""Fixture of the harness: a regulator stage on a two-layer board with a ground plane.

Not a board of the device: parts and values are made up. Beside the RC
low-pass it exercises what a real board needs: a through-hole power device,
a turned part, vias and a copper zone.

    python generate_board.py [--out-dir <folder>]
"""

# hwcheck: no-spec -- fixture of the harness, it holds no number of the device

import argparse
from pathlib import Path

from pcblib import footprints, symbols, writer


def circuit() -> writer.Circuit:
    c = writer.Circuit("regulator", title="Regulator stage (fixture of the harness)")
    header = footprints.pin_header(1, 2)
    regulator = symbols.device(
        "REG", [("1", "IN")], [("3", "OUT"), ("2", "GND")], description="three-pin regulator"
    )
    c.part("J1", symbols.connector(2), "IN", header, MPN="FIXTURE-HEADER-2")
    c.part("J2", symbols.connector(2), "OUT", header, MPN="FIXTURE-HEADER-2")
    c.part("D1", symbols.diode(), "D", footprints.sod("123"), MPN="FIXTURE-DIODE")
    c.part("U1", regulator, "REG", footprints.to220(3), MPN="FIXTURE-REG")
    c.part("C1", symbols.capacitor(), "1u", footprints.chip("0805", "C"), MPN="FIXTURE-C-1U")
    c.part("C2", symbols.capacitor(), "10u", footprints.chip("1206", "C"), MPN="FIXTURE-C-10U")
    c.net("VIN", ("J1", "1"), ("D1", "2"))
    c.net("VPROT", ("D1", "1"), ("C1", "1"), ("U1", "1"))
    c.net("OUT", ("U1", "3"), ("C2", "1"), ("J2", "1"))
    c.net("GND", ("J1", "2"), ("C1", "2"), ("U1", "2"), ("C2", "2"), ("J2", "2"))
    return c


def board(c: writer.Circuit) -> writer.Board:
    b = writer.Board(c, width=40.0, height=24.0, track_width=0.5)
    b.place("J1", 4.0, 9.0)
    b.place("D1", 11.0, 9.0, rotation=180.0)  # anode towards the input
    b.place("C1", 17.0, 9.0, rotation=270.0)
    b.place("U1", 22.0, 16.0)
    b.place("C2", 31.0, 9.0, rotation=270.0)
    b.place("J2", 36.0, 9.0)
    b.track("VIN", [b.pad("J1", "1"), b.pad("D1", "2")])
    c1, c2 = b.pad("C1", "1"), b.pad("C2", "1")
    b.track(
        "VPROT", [b.pad("D1", "1"), (15.0, 9.0), (15.0, c1[1]), c1, (22.0, c1[1]), b.pad("U1", "1")]
    )
    out = b.pad("U1", "3")
    b.track("OUT", [out, (out[0], c2[1]), c2, (36.0, c2[1]), b.pad("J2", "1")])
    # Ground is a plane on the back; the two chip capacitors reach it through vias.
    b.zone("GND", "B.Cu")
    for ref, via_y in (("C1", 12.5), ("C2", 13.5)):
        pad = b.pad(ref, "2")
        b.track("GND", [pad, (pad[0], via_y)])
        b.via("GND", (pad[0], via_y))
    return b


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    c = circuit()
    writer.write(c, board(c), out)


if __name__ == "__main__":
    main()
