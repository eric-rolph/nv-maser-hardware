"""Fixture of the harness: the testbench of the RC low-pass.

The circuit of the board with a source at its input, as a schematic of its
own. The gate exports the simulator netlist from it and measures the corner
frequency (``hwcheck.yaml`` beside it holds the analysis and the limits).

    python generate_testbench.py [--out-dir <folder>]
"""

# hwcheck: no-spec -- fixture of the harness, it holds no number of the device

import argparse
from pathlib import Path

from pcblib import symbols, writer

R_OHM, C_FARAD = "1k", "100n"  # the values of generate_board.py


def circuit() -> writer.Circuit:
    c = writer.Circuit("lowpass_tb", title="Testbench of the RC low-pass (fixture of the harness)")
    c.part(
        "V1",
        symbols.source(),
        "AC 1",
        sim={"Device": "V", "Type": "DC", "Params": "dc=0 ac=1", "Pins": "1=+ 2=-"},
    )
    c.part("R1", symbols.resistor(), R_OHM)
    c.part("C1", symbols.capacitor(), C_FARAD)
    c.net("IN", ("V1", "1"), ("R1", "1"))
    c.net("OUT", ("R1", "2"), ("C1", "1"))
    c.net("GND", ("V1", "2"), ("C1", "2"))
    return c


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    writer.write(circuit(), None, parser.parse_args().out_dir)


if __name__ == "__main__":
    main()
