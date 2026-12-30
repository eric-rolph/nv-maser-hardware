"""Tank and passive transmit/receive switch of the NMR micro-probe, on one long board.

The front edge stands in the slot of the former, 8.5 mm behind the centre of the coil:
tuning and matching capacitors. A 50 ohm line runs through the stem to the back, more
than 90 mm outside the magnet: the diode switch and the two coaxial jacks.

    python generate_board.py [--out-dir <folder>]
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DETECT = HERE.parents[1] / "cad" / "maser-detect"
sys.path[:0] = [str(DETECT / "analysis"), str(DETECT)]

import detect_params as params  # noqa: E402
import probe_precision as model  # noqa: E402

from hwcheck import spec  # noqa: E402
from pcblib import footprints, symbols, writer  # noqa: E402
from pcblib.footprints import Footprint, Pad  # noqa: E402

# Vishay VJ non-magnetic series, C0G, 0805, 5 %, copper termination (code C), 50 V: the
# part numbers are composed from the ordering code of the series (document 45227), which
# was read as a search summary only: UNVERIFIED.
NON_MAGNETIC = "VJ0805A{code}JCAAT"
LINE_WIDTH = 3.0  # 50 ohm on 1.6 mm of FR4 over the plane


def picofarad(farad: float) -> tuple[str, str]:
    """Value and three-digit code of a capacitor from 10 to 999 pF."""
    value = round(farad * 1e12)
    if not 10 <= value <= 999:
        raise ValueError(f"no code for {value} pF here")
    return f"{value}p", f"{value // 10 ** (len(str(value)) - 2)}{len(str(value)) - 2}"


def inductor_1008() -> Footprint:
    return Footprint(
        "L_1008",
        "chip inductor 1008 (2520 metric)",
        "KiCad footprint library 10.0.9: Inductor_SMD.pretty/L_1008_2520Metric",
        (Pad("1", -1.075, 0.0, 1.25, 2.2), Pad("2", 1.075, 0.0, 1.25, 2.2)),
        (-1.25, -1.0, 1.25, 1.0),
        (-1.95, -1.35, 1.95, 1.35),
    )


def antiparallel():
    """Both diodes of a BAV99 between two nodes: pins 1 and 2 together, pin 3 the other."""
    return symbols.device(
        "BAV99",
        [("1", "A1"), ("2", "K2")],
        [("3", "K1/A2")],
        prefix="D",
        description="double diode in series, used antiparallel",
    )


def circuit() -> writer.Circuit:
    basis, tank = spec.load(), model.TANK
    line_mhz = basis.value("maser_b0_T") * model.GAMMA_P / (2 * model.np.pi) / 1e6
    c = writer.Circuit(
        "probe-tank",
        title="Micro-probe: tank and passive switch",
        notes=[
            f"Proton line at the working field of the maser magnet: {line_mhz:.3f} MHz",
            "C3 is chosen on the bench: 33 to 180 pF bring the tank to the line",
            "Nothing here has been built or measured",
        ],
    )
    chip = footprints.chip("0805", "C")
    leads = footprints.two_pin_tht(
        "PROBE_COIL_LEADS",
        pitch=params.PROBE["lead_spacing"],
        drill=0.5,
        pad=1.3,
        body=(5.0, 1.0),
        source="cad/maser-detect/detect_params.py: two leads of 0.1 mm wire",
    )
    c.part(
        "L1",
        symbols.inductor(),
        f"{model.coil()['inductance_H'] * 1e9:.0f}n",
        leads,
        MPN="PROBE-COIL-REV1",
    )
    for ref, farad in zip(("C1", "C2", "C3"), tank["tune_F"], strict=True):
        value, code = picofarad(farad)
        c.part(ref, symbols.capacitor(), value, chip, MPN=NON_MAGNETIC.format(code=code))
    value, code = picofarad(tank["match_F"][0])
    c.part("C4", symbols.capacitor(), value, chip, MPN=NON_MAGNETIC.format(code=code))
    value, code = picofarad(tank["quarter_wave_F"])
    for ref in ("C5", "C6"):
        c.part(ref, symbols.capacitor(), value, chip, MPN=NON_MAGNETIC.format(code=code))
    c.part(
        "L2",
        symbols.inductor(),
        f"{tank['quarter_wave_H'] * 1e9:.0f}n",
        inductor_1008(),
        MPN="1008CS-391",
    )
    for ref in ("D1", "D2"):
        c.part(ref, antiparallel(), "BAV99", footprints.sot23(3), MPN="BAV99,215")
    for ref, name in (("J1", "TX"), ("J2", "RX")):
        c.part(ref, symbols.coax(), name, footprints.coax_vertical(), MPN="132134")

    c.net("COIL", ("L1", "1"), ("C1", "1"), ("C2", "1"), ("C3", "1"), ("C4", "1"))
    c.net("PORT", ("C4", "2"), ("D1", "3"), ("C5", "1"), ("L2", "1"))
    c.net("TX", ("D1", "1"), ("D1", "2"), ("J1", "1"))
    c.net("RX", ("L2", "2"), ("C6", "1"), ("D2", "3"), ("J2", "1"))
    c.net(
        "GND",
        ("L1", "2"),
        ("C1", "2"),
        ("C2", "2"),
        ("C3", "2"),
        ("C5", "2"),
        ("C6", "2"),
        ("D2", "1"),
        ("D2", "2"),
        ("J1", "2"),
        ("J2", "2"),
    )
    return c


def board(c: writer.Circuit) -> writer.Board:
    size = params.BOARD
    b = writer.Board(
        c, width=size["length"], height=size["width"], thickness=size["thickness"], track_width=0.5
    )
    # Front: the leads of the coil arrive at the two holes, the tank stands between two bars.
    # Their places are those that the model of the tank counts the copper for.
    b.place("L1", size["coil_holes_at"], 2.5, rotation=270.0)
    for ref, x in zip(("C1", "C2", "C3"), size["tank_chips_at"], strict=True):
        b.place(ref, x, 5.0, rotation=270.0)
        for pin, net, bar in (("1", "COIL", 2.5), ("2", "GND", 7.5)):
            b.track(net, [b.pad(ref, pin), (x, bar)], width=size["bar_width"])
    b.place("C4", 16.0, 2.5)
    b.track("COIL", [b.pad("L1", "1"), b.pad("C4", "1")], width=size["bar_width"])
    b.track("GND", [b.pad("L1", "2"), (14.5, 7.5)], width=size["bar_width"])
    for x in (7.25, 10.75, 14.5):
        b.via("GND", (x, 7.5))
    b.track("PORT", [b.pad("C4", "2"), (18.5, 2.5), (20.5, 5.0)], width=1.0)
    b.track("PORT", [(20.5, 5.0), (116.0, 5.0)], width=LINE_WIDTH)

    # Back: the quarter-wave section to the receiver on the upper edge, the transmit
    # diodes on the lower one.
    b.place("C5", 119.5, 3.5, rotation=270.0)
    b.place("L2", 124.5, 2.5)
    b.track("PORT", [(116.0, 5.0), (118.0, 2.5), b.pad("C5", "1"), b.pad("L2", "1")], width=1.0)
    b.place("D1", 122.0, 7.5, rotation=180.0)
    b.track("PORT", [(116.0, 5.0), (117.5, 7.5), b.pad("D1", "3")], width=1.0)
    b.place("C6", 129.5, 3.5, rotation=270.0)
    b.place("D2", 134.0, 3.5, rotation=180.0)
    b.track(
        "RX", [b.pad("L2", "2"), b.pad("C6", "1"), (131.0, 2.5), (132.0, 3.5), b.pad("D2", "3")]
    )
    for ref in ("C5", "C6"):
        x, y = b.pad(ref, "2")
        b.track("GND", [(x, y), (x + 1.8, y)])
        b.via("GND", (x + 1.8, y))
    one, two = b.pad("D2", "1"), b.pad("D2", "2")
    b.track("GND", [one, (136.8, one[1]), (136.8, two[1]), two])
    b.via("GND", (136.8, 3.5))

    b.place("J1", 154.0, 5.0)
    b.place("J2", 166.0, 5.0)
    one, two = b.pad("D1", "1"), b.pad("D1", "2")
    b.track("TX", [one, (125.0, one[1]), (125.0, two[1]), two])
    b.track("TX", [(125.0, 7.5), (147.0, 7.5), (149.5, 5.0), b.pad("J1", "1")], width=1.0)
    b.track("RX", [b.pad("C6", "1"), (131.0, 0.95), (159.0, 0.95)], width=0.3)
    b.track("RX", [(159.0, 0.95), (160.0, 1.95), (160.0, 5.0), b.pad("J2", "1")], width=0.3)
    # The plane begins behind the leads, so that no copper face stands before the coil.
    x0, x1, y0, y1 = size["plane_from"], size["length"] - 0.5, 0.5, size["width"] - 0.5
    b.zone("GND", "B.Cu", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    return b


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=HERE)
    out = parser.parse_args().out_dir
    c = circuit()
    writer.write(c, board(c), out)


if __name__ == "__main__":
    main()
