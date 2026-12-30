"""Fixture of the harness: the RC low-pass itself, once, for the board and for its testbench.

``generate_board.py`` and ``sim/generate_testbench.py`` both call
:func:`low_pass`, so the circuit that is simulated is the circuit that is
built: same parts, same values, same nets.
"""

from pcblib import footprints, symbols, writer

R_OHM, C_FARAD = "1k", "100n"  # made-up values: corner at 1 / (2 pi R C) = 1.59 kHz


def low_pass(c: writer.Circuit, *, on_board: bool) -> None:
    """Add R1 and C1 and the nets IN, OUT and GND that they join.

    In a testbench (``on_board`` false) the parts have no footprint.
    """
    r, k = (footprints.chip("0603"), footprints.chip("0603", "C")) if on_board else (None, None)
    c.part("R1", symbols.resistor(), R_OHM, r, MPN="FIXTURE-R-1K")
    c.part("C1", symbols.capacitor(), C_FARAD, k, MPN="FIXTURE-C-100N")
    c.net("IN", ("R1", "1"))
    c.net("OUT", ("R1", "2"), ("C1", "1"))
    c.net("GND", ("C1", "2"))
