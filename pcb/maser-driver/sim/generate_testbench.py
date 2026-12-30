"""The testbenches of the driver board, built from the circuit of the board itself.

Every testbench takes its stages, references and protection circuits from
``circuit.py``; it adds supplies, the coils of ``coil_loads.json`` and
sources in place of the converters and of the processor.

    python generate_testbench.py [--out-dir <folder>]

Each testbench is a KiCad project in a folder of its own. ``hwcheck.yaml`` in
it holds the analyses and the limits that are numbers of the design basis;
the limits of the rebuild plan are held by ``tests/boards/test_maser_driver.py``,
which runs the same testbenches.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import circuit as board  # noqa: E402
import params as p  # noqa: E402
from hwcheck import spec  # noqa: E402
from pcblib import symbols, writer  # noqa: E402

MID = p.VREF_V
SOFTEST = min(range(1, p.SHIM_CHANNELS + 1), key=lambda n: p.load(n)[0])  # least resistance
STIFFEST = max(range(1, p.SHIM_CHANNELS + 1), key=lambda n: p.load(n)[0])


class Bench:
    def __init__(self, name: str, title: str) -> None:
        self.c = writer.Circuit(name, title=title)
        self.b = board.Builder(self.c, sim=True)

    def source(self, ref: str, plus: str, minus: str, params: str, kind: str = "DC") -> None:
        self.c.part(ref, symbols.source(), "source", sim={"Device": "V", "Type": kind, "Params": params, "Pins": "1=+ 2=-"})  # fmt: skip
        self.c.net(plus, (ref, "1"))
        self.c.net(minus, (ref, "2"))

    def r(self, ref: str, value: str, a: str, b: str) -> None:
        self.c.part(ref, symbols.resistor(), value)
        self.c.net(a, (ref, "1"))
        self.c.net(b, (ref, "2"))

    def coil(self, n: int, *, switches: bool = False) -> None:
        """The coil of channel ``n`` with its cable, and a zero source VM<n> that reads its current.

        With ``switches`` the net CLOSED_n opens the cable when it falls and SHORT_n joins the
        two terminals when it rises.
        """
        ohm, henry = p.load(n)
        first = f"RET_{n}"
        if switches:
            self.switch(f"XO{n}", first, f"CO_{n}", f"CLOSED_{n}")
            self.switch(f"XS{n}", first, f"OUT_{n}", f"SHORT_{n}")
            first = f"CO_{n}"
        self.source(f"VM{n}", first, f"CA_{n}", "dc=0 ac=0")
        self.r(f"RL{n}", f"{ohm + p.CABLE_OHM:.4f}", f"CA_{n}", f"CB_{n}")
        self.c.part(f"L{n}", symbols.inductor(), f"{henry * 1e6:.3f}u")
        self.c.net(f"CB_{n}", (f"L{n}", "1"))
        self.c.net(f"OUT_{n}", (f"L{n}", "2"))

    def pwl(self, ref: str, net: str, *points: tuple[float, float]) -> None:
        """A source to ground through the points (seconds, volts)."""
        text = " ".join(f"{t:g} {v:g}" for t, v in points)
        self.source(ref, net, "GND", f'pwl="{text}"', "PWL")

    def switch(self, ref: str, a: str, z: str, control: str) -> None:
        self.c.part(ref, SWITCH, "BENCH_SWITCH", sim={"Library": f"{board.MODELS}/bench_switch.lib", "Name": "BENCH_SWITCH", "Device": "SUBCKT", "Pins": "1=A 2=B 3=CTL 4=REF"})  # fmt: skip
        for net, pin in ((a, "1"), (z, "2"), (control, "3"), ("GND", "4")):
            self.c.net(net, (ref, pin))

    def supplies(self) -> None:
        self.source("VP", "VP5", "GND", f"dc={p.RAIL_V:g} ac=0")
        self.source("VN", "VN5", "GND", f"dc={-p.RAIL_V:g} ac=0")

    def write(self, out: Path) -> None:
        self.c.text(".options reltol=1e-3 abstol=1e-9 vntol=1e-6 gmin=1e-11 itl1=500 itl2=500 itl4=100")
        writer.write(self.c, None, out / self.c.name.removesuffix("_tb"))


def drive() -> Bench:
    """All nine stages into their coils, every converter at the same voltage: range, linearity, dissipation."""
    t = Bench("drive_tb", "Testbench: nine stages into their coils, direct current")
    t.supplies()
    t.source("V1", "CODE", "GND", f"dc={MID:g} ac=0")
    t.source("V2", "VREF", "GND", f"dc={p.VREF_V:g} ac=0")
    t.source("V3", "VREF_LOCK", "GND", f"dc={p.VREF_V:g} ac=0")
    board.references(t.b)
    for n in range(1, p.CHANNELS + 1):
        t.r(f"RD{n}", "1m", "CODE", f"DAC_{n}")
        board.stage(t.b, n)
        t.coil(n)
    t.r("RFLT", "4.7k", "VP5", "FLT")
    return t


def loop(n: int, name: str) -> Bench:
    """One stage with its loop opened at the sense line (AC source VB) and the converter as V1."""
    t = Bench(name, f"Testbench: control loop of channel {n}")
    t.supplies()
    t.source("V1", f"DAC_{n}", "GND", f"dc={MID:g} ac=0")
    t.source("V2", "VREF", "GND", f"dc={p.VREF_V:g} ac=0")
    t.source("V3", "VREF_LOCK", "GND", f"dc={p.VREF_V:g} ac=0")
    board.references(t.b)
    board.stage(t.b, n, break_loop=True)
    t.source("VB", f"RETF_{n}", f"RET_{n}", "dc=0 ac=1")
    t.coil(n)
    t.r("RFLT", "4.7k", "VP5", "FLT")
    return t


def noise() -> Bench:
    """The lock stage with the noise of converter and reference: noise of the coil current."""
    n = p.LOCK_CHANNEL
    t = Bench("noise_tb", "Testbench: current noise of the lock stage")
    t.supplies()
    t.source("V1", "DACI", "GND", f"dc={MID:g} ac=1")
    t.source("V2", "REFI", "GND", f"dc={p.VREF_V:g} ac=0")
    for ref, a, z in (("X1", "DACI", f"DAC_{n}"), ("X2", "REFI", "VREF_LOCK"), ("X3", "REFI", "VREF")):
        t.c.part(ref, NOISY, "DAC_SOURCE", sim={"Library": f"{board.MODELS}/dac80508m.lib", "Name": "DAC_SOURCE", "Device": "SUBCKT", "Pins": "1=IN 2=OUT 3=GND"})  # fmt: skip
        for net, pin in ((a, "1"), (z, "2"), ("GND", "3")):
            t.c.net(net, (ref, pin))
    board.references(t.b)
    board.stage(t.b, n)
    t.coil(n)
    t.r("RFLT", "4.7k", "VP5", "FLT")
    return t


NOISY = symbols.device("DAC_SOURCE", [("1", "IN")], [("2", "OUT"), ("3", "GND")], description="converter with its noise")


SWITCH = symbols.device("BENCH_SWITCH", [("1", "A"), ("2", "B")], [("3", "CTL"), ("4", "REF")], description="ideal switch")

# The course of the arming testbench, in seconds. The supplies rise first; then the converters
# go to both ends of their range while the outputs are not armed; then the outputs are armed at
# the current of the self test, and five faults follow, each cleared and armed again.
ARMED_AT = 0.030
FAULTS = {
    "open_shim": 0.060,
    "short_shim": 0.110,
    "open_lock": 0.160,
    "short_lock": 0.210,
    "ground_lock": 0.260,  # the terminal of the amplifier touches ground
}
REPAIR, REARM = 0.012, 0.020


def arming() -> Bench:
    """Two shim stages and the lock stage with the protection circuit: power-up, arming, five faults."""
    t = Bench("arming_tb", "Testbench: power-up, arming and faults of the coils")
    rise = 6e-3
    t.pwl("VP", "VP5", (0, 0), (1e-3, 0), (rise, p.RAIL_V))
    t.pwl("VN", "VN5", (0, 0), (1e-3, 0), (rise, -p.RAIL_V))
    t.pwl("V4", "V3V3", (0, 0), (1e-3, 0), (rise, 3.3))
    t.pwl("V2", "VREF", (0, 0), (1e-3, 0), (rise, p.VREF_V))
    t.pwl("V3", "VREF_LOCK", (0, 0), (1e-3, 0), (rise, p.VREF_V))
    test = MID + 0.6 * p.SHIM_CURRENT_A / p.SHIM.amps_per_volt  # 0.6 of the rated current of a shim channel
    t.pwl("V1", "CODE", (0, 0), (1e-3, 0), (rise, MID), (10e-3, MID), (10.1e-3, p.DAC_SPAN_V), (16e-3, p.DAC_SPAN_V),
          (16.1e-3, 0), (22e-3, 0), (22.1e-3, test))  # fmt: skip
    edge = 10e-6
    points = [(0.0, 0.0), (ARMED_AT, 0.0), (ARMED_AT + edge, 3.3)]
    for at in FAULTS.values():
        points += [(at + REPAIR, 3.3), (at + REPAIR + edge, 0.0), (at + REARM, 0.0), (at + REARM + edge, 3.3)]
    t.pwl("V5", "ARM", *points)
    channels = [SOFTEST, STIFFEST, p.LOCK_CHANNEL]
    for ref, name, channel, kind in (
        ("V6", "open_shim", SOFTEST, "CLOSED"), ("V7", "short_shim", SOFTEST, "SHORT"),
        ("V8", "open_lock", p.LOCK_CHANNEL, "CLOSED"), ("V9", "short_lock", p.LOCK_CHANNEL, "SHORT"),
        ("V10", "ground_lock", p.LOCK_CHANNEL, "GROUND"),
    ):  # fmt: skip
        at, rest = FAULTS[name], 1.0 if kind == "CLOSED" else 0.0
        t.pwl(ref, f"{kind}_{channel}", (0, rest), (at, rest), (at + edge, 1 - rest),
              (at + REPAIR + 1e-3, 1 - rest), (at + REPAIR + 1e-3 + edge, rest))  # fmt: skip
    board.references(t.b)
    board.protection(t.b, channels)
    for n in channels:
        t.r(f"RD{n}", "1m", "CODE", f"DAC_{n}")
        board.stage(t.b, n)
        t.coil(n, switches=n != STIFFEST)
    t.switch("XG", f"OUT_{p.LOCK_CHANNEL}", "GND", f"GROUND_{p.LOCK_CHANNEL}")
    return t


def shim_loop() -> Bench:
    return loop(STIFFEST, "loop_shim_tb")


def lock_loop() -> Bench:
    return loop(p.LOCK_CHANNEL, "loop_lock_tb")


BENCHES = [drive, shim_loop, lock_loop, noise, arming]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=HERE)
    out = parser.parse_args().out_dir
    spec.load()
    for bench in BENCHES:
        bench().write(out)


if __name__ == "__main__":
    main()
