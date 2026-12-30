"""The circuit of the driver board as data, for the board and for its testbenches.

One stage (:func:`stage`) serves all nine channels; only values differ. The
testbenches build their schematics from the same functions, so what is
simulated is what is laid out.

How a stage works. The error amplifier adds three currents at its summing
node ``SUM_n``, held at ground: from the converter, from minus the reference
(so that mid-scale means no current) and from the sense resistor that closes
the path of the coil to ground. Its output drives a complementary pair of
transistors, one on each rail. A resistor past the base-emitter junctions
carries the first milliamperes, so that the loop stays closed around zero.
The second amplifier of the package multiplies the sense voltage for the
read-back and for the fault detection.

Direction of the current: a code above mid-scale drives current out of the
terminal marked + (the side of the sense resistor), through the coil and into
the terminal marked -.
"""

from __future__ import annotations

import nucleo
import params as p
from params import farads, ohms
from pcblib import footprints as fp
from pcblib import symbols, writer

MODELS = "../../../_lib/models"  # from the folder of the testbenches
_KICAD = "KiCad footprint library 10.0.9, read 2026-12-29"


# --------------------------------------------------------------------------- #
# land patterns that only this board uses
# --------------------------------------------------------------------------- #


def dpak() -> fp.Footprint:
    """TO-252-2 (DPAK): leads 1 and 3, tab 2."""
    pads = (
        fp.Pad("1", -5.04, -2.28, 2.2, 1.2),
        fp.Pad("2", 1.26, 0.0, 6.4, 5.8),
        fp.Pad("3", -5.04, 2.28, 2.2, 1.2),
    )
    return fp.Footprint(
        "TO-252-2", "TO-252-2 (DPAK), tab is pad 2", f"{_KICAD}: Package_TO_SOT_SMD.pretty, TO-252-2",
        pads, (-2.0, -3.3, 4.2, 3.3), (-6.39, -3.5, 4.71, 3.5),
    )  # fmt: skip


def wqfn16() -> fp.Footprint:
    """The TI package RTE0016D: 16 leads at 0.5 mm, 3 x 3 mm, thermal pad 17."""
    pads = []
    for i in range(4):
        pads.append(fp.Pad(str(1 + i), -1.4375, -0.75 + 0.5 * i, 0.875, 0.25))
    for i in range(4):
        pads.append(fp.Pad(str(5 + i), -0.75 + 0.5 * i, 1.4375, 0.25, 0.875))
    for i in range(4):
        pads.append(fp.Pad(str(9 + i), 1.4375, 0.75 - 0.5 * i, 0.875, 0.25))
    for i in range(4):
        pads.append(fp.Pad(str(13 + i), 0.75 - 0.5 * i, -1.4375, 0.25, 0.875))
    pads.append(fp.Pad("17", 0.0, 0.0, 0.8, 0.8))
    return fp.Footprint(
        "WQFN-16_RTE0016D", "WQFN-16, 3 x 3 mm, pitch 0.5 mm, thermal pad 17",
        f"{_KICAD}: Package_DFN_QFN.pretty, Texas_RTE0016D_WQFN-16-1EP_3x3mm_P0.5mm_EP0.8x0.8mm",
        tuple(pads), (-1.5, -1.5, 1.5, 1.5), (-2.13, -2.13, 2.13, 2.13),
    )  # fmt: skip


def vssop10() -> fp.Footprint:
    return fp.gullwing(
        "VSSOP-10_P0p5", 10, pitch=0.5, row=2.1, pad_width=1.5, pad_height=0.28, body=(3.0, 3.0),
        source=f"{_KICAD}: Package_SO.pretty, MSOP-10_3x3mm_P0.5mm (pads 0.28 mm wide, for a gap of 0.22 mm)",
    )  # fmt: skip


def terminal(poles: int) -> fp.Footprint:
    """Screw terminal of the Phoenix family PT 1,5/n-5,0-H; the wires enter from +y."""
    pads = tuple(
        fp.Pad(str(i + 1), 5.0 * i, 0.0, 2.6, 2.6, 1.3, "rect" if i == 0 else "circle")
        for i in range(poles)
    )
    end = 5.0 * (poles - 1)
    return fp.Footprint(
        f"PT-1p5-{poles}-5p0-H", f"screw terminal, {poles} poles, pitch 5 mm",
        f"{_KICAD}: TerminalBlock_Phoenix.pretty, TerminalBlock_Phoenix_PT-1,5-{poles}-5.0-H",
        pads, (-2.5, -4.0, end + 2.5, 5.0), (-3.0, -4.5, end + 3.0, 5.5),
    )  # fmt: skip


def sma_diode() -> fp.Footprint:
    return fp.Footprint(
        "D_SMA", "diode SMA (DO-214AC), pad 1 cathode", f"{_KICAD}: Diode_SMD.pretty, D_SMA",
        (fp.Pad("1", -2.0, 0.0, 2.5, 1.8), fp.Pad("2", 2.0, 0.0, 2.5, 1.8)),
        (-2.3, -1.5, 2.3, 1.5), (-3.5, -1.75, 3.5, 1.75),
    )  # fmt: skip


def bulk_capacitor() -> fp.Footprint:
    return fp.Footprint(
        "CP_Elec_6.3x7.7", "aluminium capacitor, 6.3 mm, pad 1 positive",
        f"{_KICAD}: Capacitor_SMD.pretty, CP_Elec_6.3x7.7",
        (fp.Pad("1", -2.7, 0.0, 3.5, 1.6), fp.Pad("2", 2.7, 0.0, 3.5, 1.6)),
        (-3.3, -3.3, 3.3, 3.3), (-4.7, -3.55, 4.7, 3.55),
    )  # fmt: skip


def socket70() -> fp.Footprint:
    """2 x 35 socket for a morpho header; it is soldered on the back of the board.

    The pads stand as the headers of the processor board are seen from above,
    so the socket goes on the underside and the processor board hangs below.
    """
    base = fp.pin_header(2, nucleo.ROWS)
    return fp.Footprint(
        "Socket_2x35_underside", "socket 2 x 35, pitch 2.54 mm, mounted on the underside",
        base.source, base.pads, base.body, base.courtyard,
    )  # fmt: skip


# --------------------------------------------------------------------------- #
# symbols
# --------------------------------------------------------------------------- #

OPAMP = symbols.device(
    "OPA2197",
    [("3", "+INA"), ("2", "-INA"), ("5", "+INB"), ("6", "-INB")],
    [("8", "V+"), ("1", "OUTA"), ("7", "OUTB"), ("4", "V-")],
    description="dual operational amplifier",
)
COMPARATOR = symbols.device(
    "LM2901",
    [("7", "1IN+"), ("6", "1IN-"), ("5", "2IN+"), ("4", "2IN-"), ("9", "3IN+"), ("8", "3IN-"), ("11", "4IN+"), ("10", "4IN-")],
    [("3", "VCC"), ("1", "1OUT"), ("2", "2OUT"), ("14", "3OUT"), ("13", "4OUT"), ("12", "GND")],
    description="four comparators, open collector",
)  # fmt: skip
SWITCH = symbols.device(
    "74HCT4053",
    [("12", "A0"), ("13", "A1"), ("2", "B0"), ("1", "B1"), ("5", "C0"), ("3", "C1"), ("6", "E")],
    [("16", "VCC"), ("14", "A"), ("15", "B"), ("4", "C"), ("11", "S0"), ("10", "S1"), ("9", "S2"), ("7", "VEE"), ("8", "GND")],
    description="three analogue change-over switches",
)  # fmt: skip
LIMITER = symbols.device(
    "BC847BPDW1",
    [("2", "B_NPN"), ("5", "B_PNP")],
    [("6", "C_NPN"), ("1", "E_NPN"), ("4", "E_PNP"), ("3", "C_PNP")],
    prefix="Q",
    description="NPN and PNP transistor",
)
NPN = symbols.transistor("NPN_DPAK", {"B": "1", "C": "2", "E": "3"}, description="NPN power transistor")
PNP = symbols.transistor("PNP_DPAK", {"B": "1", "C": "2", "E": "3"}, description="PNP power transistor")
DAC8 = symbols.device(
    "DAC80508M",
    [("16", "VIO"), ("13", "SCLK"), ("14", "SDI"), ("15", "SDO"), ("12", "CS"), ("7", "VDD"), ("1", "REF"), ("6", "GND"), ("17", "PAD")],
    [(n, f"OUT{i}") for i, n in enumerate(("2", "3", "4", "5", "8", "9", "10", "11"))],
    description="eight 16-bit converters, power up at mid-scale, reference on",
)  # fmt: skip
DAC1 = symbols.device(
    "DAC80501M",
    [("6", "SCLK"), ("8", "SDIN"), ("7", "SYNC"), ("5", "SPI2C"), ("3", "NC"), ("9", "NC")],
    [("1", "VDD"), ("10", "VREFIO"), ("2", "VOUT"), ("4", "AGND")],
    description="16-bit converter, powers up at mid-scale, reference on",
)
FLIPFLOP = symbols.device(
    "74HCT74",
    [("4", "1PRE"), ("2", "1D"), ("3", "1CLK"), ("1", "1CLR"), ("10", "2PRE"), ("12", "2D"), ("11", "2CLK"), ("13", "2CLR")],
    [("14", "VCC"), ("5", "1Q"), ("6", "1QN"), ("9", "2Q"), ("8", "2QN"), ("7", "GND")],
    description="two D flip-flops",
)  # fmt: skip
AND = symbols.device(
    "74AHCT1G08", [("1", "A"), ("2", "B")], [("5", "VCC"), ("4", "Y"), ("3", "GND")], description="AND gate"
)  # fmt: skip


def morpho(connector: str) -> symbols.Symbol:
    names = nucleo.PINS[connector]
    return symbols.device(
        f"NUCLEO_{connector}",
        [(str(i + 1), names[i]) for i in range(0, 70, 2)],
        [(str(i + 1), names[i]) for i in range(1, 70, 2)],
        prefix="J",
        description=f"morpho connector {connector} of the NUCLEO-H753ZI",
    )


# --------------------------------------------------------------------------- #
# parts
# --------------------------------------------------------------------------- #

# value in ohm -> part number of the 0.1 % thin-film chips in 0603 (25 ppm/K)
PRECISION = {
    2320.0: "RT0603BRD072K32L",
    2740.0: "RT0603BRD072K74L",
    10e3: "RT0603BRD0710KL",
    20e3: "RT0603BRD0720KL",
    64.9e3: "RT0603BRD0764K9L",
    75e3: "RT0603BRD0775KL",
}
SENSE = {1.0: "CRM2512-FX-1R00ELF", 0.5: "CRM2512-FX-R500ELF"}
EMITTER = {1.5: "RC2010FK-071R5L", 0.68: "RL2010FK-070R68L"}


def _e96(value: float) -> str:
    """Yageo RC0603FR-07: the value as the part number writes it."""
    for factor, letter in ((1e6, "M"), (1e3, "K"), (1.0, "R")):
        if value >= factor:
            text = f"{value / factor:.4g}"
            head, _, tail = text.partition(".")
            return f"RC0603FR-07{head}{letter}{tail}L"
    raise ValueError(value)


CAPACITOR = {  # value -> (size, part number), all 50 V or 25 V, X7R or C0G
    "330p": ("0603", "CL10C331JB8NNNC"),
    "1n": ("0603", "CL10B102KB8NNNC"),
    "2.2n": ("0603", "CL10B222KB8NNNC"),
    "3.3n": ("0603", "CL10B332KB8NNNC"),
    "10n": ("0603", "CL10B103KB8NNNC"),
    "100n": ("0603", "CC0603KRX7R9BB104"),
    "220n": ("0603", "CL10B224KA8NNNC"),
    "1u": ("0603", "CL10B105KA8NNNC"),
    "10u": ("1206", "CL31B106KAHNNNE"),
}


class Builder:
    """Adds parts to a circuit; with ``sim`` the parts carry their device cards and no footprint."""

    def __init__(self, circuit: writer.Circuit, sim: bool = False) -> None:
        self.c, self.sim = circuit, sim

    def r(self, ref: str, value: float, a: str, b: str, *, kind: str = "") -> None:
        size = "0603"
        if kind == "precision":
            mpn = PRECISION[value]
        elif kind == "sense":
            mpn, size = SENSE[value], "2512"
        elif kind == "emitter":
            mpn, size = EMITTER[value], "2010"
        elif kind == "link":
            mpn, size = "RC1206JR-070RL", "1206"
        else:
            mpn = _e96(value)
        self._two(ref, symbols.resistor(), ohms(value), fp.chip(size), mpn, a, b)

    def cap(self, ref: str, value: str, a: str, b: str) -> None:
        size, mpn = CAPACITOR[value]
        self._two(ref, symbols.capacitor(), value, fp.chip(size, "C"), mpn, a, b)

    def _two(self, ref, symbol, value, footprint, mpn, a, b) -> None:
        self.c.part(ref, symbol, value, None if self.sim else footprint, MPN=mpn)
        self.c.net(a, (ref, "1"))
        self.c.net(b, (ref, "2"))

    def ic(self, ref, symbol, value, footprint, mpn, nets: dict[str, str], card: str = "", order: str = "") -> None:
        """A part with many pins. ``order`` lists the pin numbers in the order of the card's nodes."""
        sim = None
        if self.sim:
            if not card:
                raise ValueError(f"{ref} has no device card")
            library, name = card.split(":")
            sim = {
                "Library": f"{MODELS}/{library}", "Name": name, "Device": "SUBCKT",
                "Pins": " ".join(f"{pin}={node}" for pin, node in (item.split("=") for item in order.split())),
            }  # fmt: skip
        self.c.part(ref, symbol, value, None if self.sim else footprint, sim=sim, MPN=mpn)
        for pin in symbol.pins:
            net = nets.get(pin.number)
            if net is None:
                self.c.not_connected(ref, pin.number)
            else:
                self.c.net(net, (ref, pin.number))


OPAMP_ORDER = "1=OUTA 2=INNA 3=INPA 4=VN 5=INPB 6=INNB 7=OUTB 8=VP"
COMPARATOR_ORDER = "1=O1 2=O2 3=VP 4=N2 5=P2 6=N1 7=P1 8=N3 9=P3 10=N4 11=P4 12=VN 13=O4 14=O3"


def opamp(b: Builder, ref: str, nets: dict[str, str]) -> None:
    b.ic(ref, OPAMP, "OPA2197", fp.soic(8), "OPA2197IDR", nets, "opa2197.lib:OPA2197", OPAMP_ORDER)


def comparator(b: Builder, ref: str, nets: dict[str, str]) -> None:
    b.ic(ref, COMPARATOR, "LM2901", fp.soic(14), "LM2901BIDR", nets, "lm2901.lib:LM2901", COMPARATOR_ORDER)


def stage(b: Builder, n: int, *, break_loop: bool = False) -> None:
    """Channel ``n``: from the converter output ``DAC_n`` to the terminals ``RET_n`` (+) and ``OUT_n`` (-)."""
    s = p.stage(n)
    minus = "VREFN_LOCK" if n == p.LOCK_CHANNEL else "VREFN"
    level = "VREF_LOCK" if n == p.LOCK_CHANNEL else "VREF"

    def net(name: str) -> str:
        return f"{name}_{n}"

    def ref(letter: str, number: int) -> str:
        return f"{letter}{n}{number:02d}"

    feedback = net("RETF") if break_loop else net("RET")
    # current command and error amplifier
    b.r(ref("R", 1), s.r_cmd, net("DAC"), net("SUM"), kind="precision")
    b.r(ref("R", 2), s.r_cmd, minus, net("SUM"), kind="precision")
    b.r(ref("R", 3), s.r_fb, feedback, net("SUM"), kind="precision")
    b.r(ref("R", 4), s.r_z, net("SUM"), net("ZC"))
    b.cap(ref("C", 1), farads(s.c_z), net("ZC"), net("DRV"))
    opamp(b, ref("U", 1), {
        "1": net("DRV"), "2": net("SUM"), "3": "GND", "4": "VN5",
        "5": "GND", "6": net("MN"), "7": net("MON"), "8": "VP5",
    })  # fmt: skip
    # output stage with its current limit
    b.r(ref("R", 5), s.r_base, net("DRV"), net("BN"))
    b.r(ref("R", 6), s.r_base, net("DRV"), net("BP"))
    b.r(ref("R", 7), s.r_bypass, net("DRV"), net("OUT"))
    b.ic(ref("Q", 1), NPN, "MJD44H11", dpak(), "MJD44H11T4G",
         {"1": net("BN"), "2": "VP5", "3": net("EN")}, "mjd44h11.lib:MJD44H11", "1=B 2=C 3=E")  # fmt: skip
    b.ic(ref("Q", 2), PNP, "MJD45H11", dpak(), "MJD45H11T4G",
         {"1": net("BP"), "2": "VN5", "3": net("EP")}, "mjd44h11.lib:MJD45H11", "1=B 2=C 3=E")  # fmt: skip
    b.r(ref("R", 8), s.r_emitter, net("EN"), net("OUT"), kind="emitter")
    b.r(ref("R", 9), s.r_emitter, net("EP"), net("OUT"), kind="emitter")
    b.ic(ref("Q", 3), LIMITER, "BC847BPDW1", fp.sc70(6), "BC847BPDW1T1G",
         {"1": net("OUT"), "2": net("EN"), "6": net("BN"), "4": net("OUT"), "5": net("EP"), "3": net("BP")},
         "bc847bpdw1.lib:BC847BPDW1", "1=EN 2=BN 3=CP 4=EP 5=BP 6=CN")  # fmt: skip
    # sense resistor, damping of the coil and cable, rail capacitors beside the transistors
    b.r(ref("R", 10), s.r_sense, net("RET"), "GND", kind="sense")
    b.r(ref("R", 11), p.R_SNUB, net("OUT"), net("SN"))
    b.cap(ref("C", 2), farads(p.C_SNUB), net("SN"), net("RET"))
    b.cap(ref("C", 3), "10u", "VP5", "GND")
    b.cap(ref("C", 4), "10u", "VN5", "GND")
    # monitor and its level shift into the range of the processor
    b.r(ref("R", 12), s.r_m1, net("RET"), net("MN"), kind="precision")
    b.r(ref("R", 13), s.r_m2, net("MN"), net("MON"), kind="precision")
    b.r(ref("R", 14), p.R_LEVEL, net("MON"), net("ADC"), kind="precision")
    b.r(ref("R", 15), p.R_LEVEL, level, net("ADC"), kind="precision")
    b.cap(ref("C", 5), farads(p.C_ADC), net("ADC"), "GND")
    # fault detection: the coil against its expected resistance, and the summing node against zero
    b.r(ref("R", 16), s.r_x1, net("OUT"), net("X"))
    b.r(ref("R", 17), s.r_x2, net("MON"), net("X"))
    b.cap(ref("C", 6), farads(s.c_x2), net("MON"), net("X"))
    b.r(ref("R", 18), s.r_x3, net("X"), "GND")
    b.cap(ref("C", 7), farads(s.c_x), net("X"), "GND")
    b.r(ref("R", 19), p.R_FILTER, net("SUM"), net("SF"))
    b.cap(ref("C", 8), farads(s.c_s), net("SF"), "GND")
    comparator(b, ref("U", 2), {
        "7": "THP", "6": net("X"), "1": "FLT",
        "5": net("X"), "4": "THN", "2": "FLT",
        "9": "THP", "8": net("SF"), "14": "FLT",
        "11": net("SF"), "10": "THN", "13": "FLT",
        "3": "VP5", "12": "VN5",
    })  # fmt: skip
    b.cap(ref("C", 9), "100n", "VP5", "GND")
    b.cap(ref("C", 10), "100n", "VN5", "GND")


def references(b: Builder) -> None:
    """Minus the two references, and the window of the fault comparators."""
    opamp(b, "U3", {
        "1": "VREFN", "2": "RI1", "3": "GND", "4": "VN5",
        "5": "GND", "6": "RI2", "7": "VREFN_LOCK", "8": "VP5",
    })  # fmt: skip
    b.r("R1", 10e3, "VREF", "RI1", kind="precision")
    b.r("R2", 10e3, "RI1", "VREFN", kind="precision")
    b.r("R3", 10e3, "VREF_LOCK", "RI2", kind="precision")
    b.r("R4", 10e3, "RI2", "VREFN_LOCK", kind="precision")
    b.r("R5", p.R_TH_TOP, "VREF", "THP")
    b.r("R6", p.R_TH_BOTTOM, "THP", "GND")
    b.r("R7", p.R_TH_TOP, "VREFN", "THN")
    b.r("R8", p.R_TH_BOTTOM, "THN", "GND")
    b.cap("C1", "100n", "THP", "GND")
    b.cap("C2", "100n", "THN", "GND")
    b.cap("C3", "100n", "VP5", "GND")
    b.cap("C4", "100n", "VN5", "GND")


FLIPFLOP_ORDER = "1=CLR1 2=D1 3=CK1 4=PR1 5=Q1 6=QN1 7=GND 8=QN2 9=Q2 10=PR2 11=CK2 12=D2 13=CLR2 14=VCC"
SWITCH_ORDER = "1=B1 2=B0 3=C1 4=C 5=C0 6=E 7=VEE 8=GND 9=SC 10=SB 11=SA 12=A0 13=A1 14=A 15=B 16=VCC"


def protection(b: Builder, channels: list[int]) -> None:
    """Supply watch, latch, arming line and the switches that hold the integrators at zero."""
    # supply watch: FLT is pulled down while +5 V is below 4.4 V or -5 V above -4.4 V
    b.r("R9", 7.68e3, "VP5", "POKP")
    b.r("R10", 10e3, "POKP", "GND")
    b.r("R11", 10e3, "VREF", "POKN")
    b.r("R12", 17.8e3, "POKN", "VN5")
    comparator(b, "U5", {
        "7": "POKP", "6": "VREF", "1": "FLT",
        "5": "GND", "4": "POKN", "2": "FLT",
        "9": "VREF", "8": "GND", "11": "VREF", "10": "GND",
        "3": "VP5", "12": "VN5",
    })  # fmt: skip
    b.cap("C5", "100n", "VP5", "GND")
    b.cap("C6", "100n", "VN5", "GND")
    # the wired-or line swings to -5 V; a resistor and a diode bring it to logic levels
    b.r("R13", 4.7e3, "V3V3", "FLT")
    b.r("R14", 10e3, "FLT", "FAULT_N")
    b.ic("D1", symbols.diode("D_SCHOTTKY", "Schottky diode"), "BAT54H", fp.sod("323"), "BAT54HT1G",
         {"1": "FAULT_N", "2": "GND"}, "bat54.lib:BAT54", "1=K 2=A")  # fmt: skip
    b.ic("U6", FLIPFLOP, "74HCT74", fp.soic(14), "SN74HCT74DR", {
        "4": "VP5", "2": "VP5", "3": "ARM", "1": "FAULT_N", "5": "LATCH", "6": "TRIP", "14": "VP5", "7": "GND",
        "10": "VP5", "12": "GND", "11": "GND", "13": "GND",
    }, "arming_logic.lib:SN74HCT74", FLIPFLOP_ORDER)  # fmt: skip
    b.ic("U7", AND, "74AHCT1G08", fp.sot23(5), "SN74AHCT1G08DBVR",
         {"1": "LATCH", "2": "ARM", "4": "ENABLE", "3": "GND", "5": "VP5"},
         "arming_logic.lib:SN74AHCT1G08", "1=A 2=B 3=GND 4=Y 5=VCC")  # fmt: skip
    b.r("R15", 10e3, "ARM", "GND")
    b.r("R16", 4.7e3, "TRIP", "TRIP_MCU")
    b.r("R17", 10e3, "TRIP_MCU", "GND")
    b.cap("C7", "100n", "VP5", "GND")
    b.cap("C8", "100n", "VP5", "GND")
    # the switches: VEE through a Schottky diode, so that VCC - VEE stays inside the rating
    b.ic("D2", symbols.diode("D_SCHOTTKY", "Schottky diode"), "BAT54H", fp.sod("323"), "BAT54HT1G",
         {"1": "VN5", "2": "VEE"}, "bat54.lib:BAT54", "1=K 2=A")  # fmt: skip
    b.cap("C9", "100n", "VEE", "GND")
    b.r("R18", 47e3, "VEE", "GND")
    for index in range((len(channels) + 2) // 3):
        group = channels[3 * index : 3 * index + 3]
        nets = {"16": "VP5", "7": "VEE", "8": "GND", "6": "GND"}
        for channel, (common, zero, select) in zip(
            group, (("14", "12", "11"), ("15", "2", "10"), ("4", "5", "9")), strict=False
        ):
            nets |= {common: f"DRV_{channel}", zero: f"SUM_{channel}", select: "ENABLE"}
        for select in ("11", "10", "9"):
            nets.setdefault(select, "GND")
        b.ic(f"U{8 + index}", SWITCH, "74HCT4053", fp.soic(16), "CD74HCT4053M96", nets,
             "cd74hct4053.lib:CD74HCT4053", SWITCH_ORDER)  # fmt: skip
        b.cap(f"C{10 + index}", "100n", "VP5", "GND")


def interfaces(b: Builder) -> None:
    """Converters, discriminator input, modulation output, interlock report, supply and connectors."""
    # converters: the versions M wake at mid-scale with their references on
    outputs = {"2": 1, "3": 2, "4": 3, "5": 4, "8": 5, "9": 6, "10": 7, "11": 8}
    b.ic("U1", DAC8, "DAC80508M", wqfn16(), "DAC80508MRTET", {
        "16": "V3V3", "13": "SPI_SCK", "14": "SPI_MOSI", "15": "SPI_MISO", "12": "CS_SHIM",
        "7": "VP5", "1": "VREF", "6": "GND", "17": "GND", **{pin: f"DAC_{n}" for pin, n in outputs.items()},
    })  # fmt: skip
    b.ic("U2", DAC1, "DAC80501M", vssop10(), "DAC80501MDGSR", {
        "6": "SPI_SCK", "8": "SPI_MOSI", "7": "CS_LOCK", "5": "GND",
        "1": "VP5", "10": "VREF_LOCK", "2": f"DAC_{p.LOCK_CHANNEL}", "4": "GND",
    })  # fmt: skip
    b.cap("C13", "100n", "VP5", "GND")
    b.cap("C14", "100n", "V3V3", "GND")
    b.cap("C15", "100n", "VREF", "GND")
    b.cap("C16", "100n", "VP5", "GND")
    b.cap("C17", "100n", "VREF_LOCK", "GND")
    b.r("R19", 10e3, "V3V3", "CS_SHIM")
    b.r("R20", 10e3, "V3V3", "CS_LOCK")
    b.r("R21", 10e3, "VREF", "ADC_VREF")
    b.cap("C18", "10n", "ADC_VREF", "GND")
    # discriminator: 0 to 10 V at 100 kohm (detector module, docs/wiring/maser-detect.md)
    # becomes 2.70 V down to 0.30 V at the processor; low-pass at 20 kHz
    opamp(b, "U4", {
        "2": "DI", "3": "DB", "1": "DO", "4": "VN5", "8": "VP5", "5": "MI", "6": "MO", "7": "MO",
    })  # fmt: skip
    b.r("R22", 100e3, "DISC", "DI")
    b.r("R23", 24e3, "DI", "DO")
    b.cap("C19", "330p", "DI", "DO")
    b.r("R24", 1.5e3, "VREF", "DB")
    b.r("R25", 10e3, "DB", "GND")
    b.r("R26", 1e3, "DO", "ADC_DISC")
    b.cap("C20", "1n", "ADC_DISC", "GND")
    b.ic("D3", symbols.device("BAT54S", [("1", "A1"), ("2", "K2")], [("3", "K1A2")], prefix="D",
                              description="two Schottky diodes in series"),
         "BAT54S", fp.sot23(3), "BAT54SLT1G", {"1": "GND", "2": "V3V3", "3": "ADC_DISC"})  # fmt: skip
    # modulation: the converter of the processor, freed of its mean value
    b.cap("C21", "1u", "MOD_DAC", "MI")
    b.r("R27", 100e3, "MI", "GND")
    b.r("R28", 47.0, "MO", "MOD")
    b.cap("C22", "100n", "VP5", "GND")
    b.cap("C23", "100n", "VN5", "GND")
    # gate: switches the microwave drive of the lock off during the echoes of a maser experiment
    b.r("R33", 47.0, "GATE_MCU", "GATE")
    # report of the laser interlock chain: a contact or an open collector to ground
    b.r("R29", 4.7e3, "V3V3", "ILK")
    b.r("R30", 1e3, "ILK", "ILK_MCU")
    b.cap("C24", "100n", "ILK_MCU", "GND")
    # light while the outputs are armed
    b.ic("D4", symbols.diode("LED", "light-emitting diode"), "ARMED", fp.chip("0603", "C"), "LTST-C190KRKT",
         {"1": "GND", "2": "LED_A"})  # fmt: skip
    b.r("R31", 1e3, "ENABLE", "LED_A")
    # supply
    fuse, tvs = symbols.fuse(), symbols.diode("D_TVS", "suppressor diode")
    for ref, a, z in (("F1", "VP5_IN", "VP5"), ("F2", "VN5_IN", "VN5")):
        b.ic(ref, fuse, "4 A", fp.chip("1206"), "0466004.NR", {"1": a, "2": z})
    b.ic("D5", tvs, "SMAJ5.0A", sma_diode(), "SMAJ5.0A", {"1": "VP5", "2": "GND"})
    b.ic("D6", tvs, "SMAJ5.0A", sma_diode(), "SMAJ5.0A", {"1": "GND", "2": "VN5"})
    bulk = symbols.capacitor()
    b.ic("C25", bulk, "220u", bulk_capacitor(), "EEE-FN1C221XP", {"1": "VP5", "2": "GND"})
    b.ic("C26", bulk, "220u", bulk_capacitor(), "EEE-FN1C221XP", {"1": "GND", "2": "VN5"})
    b.r("R32", 0.0, "VP5", "V5_NUCLEO", kind="link")
    # connectors
    header = symbols.connector
    b.ic("J1", morpho("CN11"), "NUCLEO CN11", socket70(), "SSQ-135-01-T-D", _morpho_nets("CN11"))
    b.ic("J2", morpho("CN12"), "NUCLEO CN12", socket70(), "SSQ-135-01-T-D", _morpho_nets("CN12"))
    b.ic("J3", header(3), "SUPPLY", terminal(3), "1935174", {"1": "VP5_IN", "2": "GND", "3": "VN5_IN"})
    b.ic("J4", symbols.coax(), "DISC IN", fp.coax_vertical(), "132134", {"1": "DISC", "2": "GND"})
    b.ic("J5", symbols.coax(), "MOD OUT", fp.coax_vertical(), "132134", {"1": "MOD", "2": "GND"})
    b.ic("J7", symbols.coax(), "GATE OUT", fp.coax_vertical(), "132134", {"1": "GATE", "2": "GND"})
    b.ic("J6", header(2), "INTERLOCK", terminal(2), "1935161", {"1": "ILK", "2": "GND"})
    for n in range(1, p.CHANNELS + 1):
        name = "LOCK" if n == p.LOCK_CHANNEL else f"SHIM {n}"
        b.ic(f"J{n}01", header(2), name, terminal(2), "1935161", {"1": f"RET_{n}", "2": f"OUT_{n}"})


def _morpho_nets(connector: str) -> dict[str, str]:
    nets = {str(n): name for name, (_, c, n, *_) in nucleo.SIGNALS.items() if c == connector}
    for supply, pins in nucleo.SUPPLIES.items():
        nets |= {str(n): supply for c, n in pins if c == connector}
    return nets


def board() -> writer.Circuit:
    c = writer.Circuit(
        "maser_driver",
        title="Shim and lock driver board of the maser module",
        notes=[
            "Nine linear current stages for the eight shim modes and the lock pair of the maser magnet.",
            "Channels 1 to 8: shim modes. Channel 9: lock pair. The numbers of the parts of a stage begin with its channel.",
            "Outputs stay off until the processor raises ARM; any fault clears the latch. Nothing has been built or measured.",
        ],
    )
    b = Builder(c)
    for n in range(1, p.CHANNELS + 1):
        stage(b, n)
    references(b)
    protection(b, list(range(1, p.CHANNELS + 1)))
    interfaces(b)
    for index, net in enumerate(("VP5", "VN5", "GND", "V3V3", "VEE"), start=1):
        c.part(f"#FLG{index}", symbols.power_flag(), "PWR_FLAG")
        c.net(net, (f"#FLG{index}", "1"))
    return c
