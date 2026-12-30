"""Characterise one gradient channel: rise time, overshoot, stability margin, dissipation, limit.

    python pcb/gradient-amp/gradient_characterise.py            write results.json beside this file (about 20 s)
    python pcb/gradient-amp/gradient_characterise.py --quick    two cases, print only

It needs ngspice (docs/VERIFICATION.md, "Set up"). The circuit is that of gradient_channel.py, the
one that the gate simulates in sim/ and sim_limit/; here it runs over both windings, two
temperatures, the published and the chosen damping capacitor and their tolerances.

The stability margin is that of the loop around U11, which holds the load, and of the
mirror U12, each opened at the input of its amplifier: a source of 1 V stands in series
with the input, whose 6 pF draw next to no current below some MHz, so the ratio of the
voltages on its two sides is the loop gain where it crosses one. The method is checked
on an integrator with one extra pole, whose margin has a closed form.

Everything here is a model. Nothing has been built or measured.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gradient_channel as channel  # noqa: E402
from hwcheck import spec  # noqa: E402
from hwcheck.tools import ToolLocator, is_library  # noqa: E402

ROOT = HERE.parents[1]
THETA_JC = 1.4  # K/W, OPA549 data sheet
AMBIENT_C = 40.0  # inside the enclosure, estimate
DAC_FAULT_V = 5.5  # as in sim_limit/generate_testbench.py


def ngspice(deck: str) -> dict[str, float]:
    """Run a deck and return every value that ngspice printed as 'name = number'."""
    found = ToolLocator().command("ngspice")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "deck.cir"
        path.write_text(deck, encoding="utf-8", newline="\n")
        library = len(found) == 1 and is_library(found[0])
        argv = [sys.executable, "-m", "hwcheck.sim", found[0], str(path)] if library else [*found, "-b", str(path)]
        out = subprocess.run(argv, capture_output=True, text=True, timeout=120, check=False).stdout
    return {name.lower(): float(value) for name, value in re.findall(r"(\w+)\s+=\s+([-+0-9.eE]+)", out)}


def netlist(circuit, *, mirror_loop: bool = False) -> list[str]:
    """The circuit as lines of ngspice, from the same data that the schematic is written from."""
    lines = [f'.include "{(ROOT / "pcb/_lib/models/opa549.lib").as_posix()}"']
    node = {pin: name for name, pins in circuit.nets.items() for pin in pins}
    node = {pin: "0" if name == "GND" else name for pin, name in node.items()}
    for ref, part in circuit.parts.items():
        pins = [node[(ref, pin.number)] for pin in part.symbol.pins]
        if part.sim.get("Device") == "SUBCKT":
            order = [node[(ref, number)] for number in ("1", "2", "3", "4", "5", "6")]
            if ref == "U12" and mirror_loop:
                lines.append(f"V6 P2B {order[0]} dc 0 ac 1")
                order[0] = "P2B"
            lines.append(f"X{ref} {' '.join(order)} OPA549")
        elif part.sim.get("Type") == "PULSE":
            value = dict(re.findall(r"(\w+)=(\S+)", part.sim["Params"]))
            keys = ("y1", "y2", "td", "tr", "tf", "tw", "per")
            lines.append(f"{ref} {' '.join(pins)} dc {value['y1']} PULSE({' '.join(value[k] for k in keys)})")
        elif part.sim:
            params = part.sim["Params"].replace("=", " ")
            lines.append(f"{ref} {' '.join(pins)} {params.replace('ac 1', 'ac 0') if mirror_loop else params}")
        else:
            lines.append(f"{ref} {' '.join(pins)} {part.value}")
    return lines


def simulate(lines: list[str], commands: list[str]) -> dict[str, float]:
    body = [".options method=gear reltol=1e-4", ".control", "set noaskquit", *commands, ".endc", ".end", ""]
    return ngspice("\n".join(["channel", *lines, *body]))


def loop(lines: list[str], outer: str, inner: str, ref: str) -> tuple[float, float]:
    """Crossover frequency and phase margin of the loop opened between ``outer`` and ``inner``."""
    got = simulate(
        lines,
        [
            "ac dec 200 100 20meg",
            f"let t=-(v({outer})-v({ref}))/(v({inner})-v({ref}))",
            "let tdb=db(t)",
            "let tph=180/pi*cph(t)",
            "meas ac fcross when tdb=0 cross=1",
            "meas ac phcross find tph when tdb=0 cross=1",
        ],
    )
    return got["fcross"], 180.0 + got["phcross"]


def check_method() -> dict:
    """The loop measurement on a loop with a closed form: an integrator with one extra pole."""
    unity, pole = 25e3, 50e3
    lines = [
        "Bint 0 a I={(v(ref)-v(n))*1u}",
        f"Cint a 0 {1e-6 / (6.283185307 * unity):.9g}",
        "Rint a 0 1e12",
        "E1 b 0 a 0 1",
        "R1 b c 1k",
        f"C1 c 0 {1 / (6.283185307 * 1e3 * pole):.9g}",
        "V9 n c dc 0 ac 1",
        "Vref ref 0 0",
    ]
    crossover, margin = loop(lines, "c", "n", "ref")
    # |T| = (u/f) / sqrt(1 + (f/p)^2) = 1
    square = (-(pole**2) + math.sqrt(pole**4 + 4 * pole**2 * unity**2)) / 2
    exact_f = math.sqrt(square)
    exact_margin = 90.0 - math.degrees(math.atan(exact_f / pole))
    return {
        "crossover_Hz": crossover,
        "crossover_closed_form_Hz": exact_f,
        "phase_margin_deg": margin,
        "phase_margin_closed_form_deg": exact_margin,
    }


def case(axis: str, temperature_c: float, damp_f: float, supply_v: float = channel.SUPPLY_V,
         limit_ohm: float = channel.R_LIMIT) -> dict:  # fmt: skip
    basis = spec.load()
    target = basis.value("grad_current_operating_max_A")
    current = target * 1.0125
    resistance, inductance = channel.load(axis, temperature_c)
    circuit = channel.circuit(
        "case", "case", load_r=resistance, load_l=inductance,
        dac_v=channel.V_REFERENCE - current / channel.amperes_per_volt(),
        width_s=basis.value("grad_pulse_length_s"), damp_f=damp_f, supply_v=supply_v, limit_ohm=limit_ohm,
    )  # fmt: skip
    got = simulate(
        netlist(circuit),
        [
            "tran 0.1u 400u",
            "let iload=i(v5)",
            "let pout=(v(vcc)-v(push))*iload",
            "let pin=v(pull)*iload",
            "meas tran iplateau find iload at=310u",
            f"meas tran t10 when iload={0.1 * current:.6g} rise=1",
            f"meas tran t90 when iload={0.9 * current:.6g} rise=1",
            f"meas tran treach when iload={target:.6g} rise=1",
            "meas tran ipeak max iload",
            "meas tran ppush find pout at=310u",
            "meas tran ppull find pin at=310u",
        ],
    )
    f_main, pm_main = loop(netlist(circuit), "inp", "inpb", "inm")
    f_mirror, pm_mirror = loop(netlist(circuit, mirror_loop=True), "p2", "p2b", "m2")
    return {
        "axis": axis,
        "copper_C": temperature_c,
        "supply_V": round(supply_v, 2),
        "damping_capacitor_F": damp_f,
        "load_ohm": round(resistance, 4),
        "load_H": float(f"{inductance:.4g}"),
        "plateau_A": round(got["iplateau"], 3),
        "rise_10_90_us": round((got["t90"] - got["t10"]) * 1e6, 2),
        "time_to_operating_current_us": round(got["treach"] * 1e6 - 20.0, 2) if "treach" in got else None,
        "overshoot_percent": round(100.0 * (got["ipeak"] / got["iplateau"] - 1.0), 2),
        "crossover_kHz": round(f_main / 1e3, 2),
        "phase_margin_deg": round(pm_main, 1),
        "mirror_crossover_kHz": round(f_mirror / 1e3, 1),
        "mirror_phase_margin_deg": round(pm_mirror, 1),
        "dissipation_on_the_plateau_W": [round(got["ppush"], 1), round(got["ppull"], 1)],
    }


def beyond_the_limit(limit: float) -> dict:
    """The testbench of sim_limit/ with output devices whose limit is ``limit``."""
    resistance, inductance = channel.load("x", 20.0)
    circuit = channel.circuit(
        "beyond", "beyond", load_r=resistance, load_l=inductance, dac_v=DAC_FAULT_V,
        width_s=spec.load().value("grad_pulse_length_s"), limit_ohm=channel.resistor_for(limit),
    )  # fmt: skip
    got = simulate(
        netlist(circuit),
        ["tran 0.1u 400u", "let iload=abs(i(v5))", "meas tran ipeak max iload", "meas tran iheld find iload at=310u"],
    )
    return {"limit_A": round(limit, 3), "peak_A": round(got["ipeak"], 3), "held_A": round(got["iheld"], 3)}


def ends_of_the_tolerance() -> dict:
    """The edge with a limit at the low end, a command beyond it with a limit at the high end."""
    low = channel.current_limit() * (1.0 - channel.LIMIT_TOLERANCE)
    high = channel.current_limit() * (1.0 + channel.LIMIT_TOLERANCE)
    edge = case("y", 60.0, channel.C_DAMP, limit_ohm=channel.resistor_for(low))
    kept = ("axis", "copper_C", "plateau_A", "time_to_operating_current_us", "overshoot_percent")
    return {
        "what": "the tolerance is 10 % of the limit, carried over from the data sheet's 0.5 A at 5 A: not a value of the "
        "data sheet at this limit; measured per device in bring-up",
        "low": {"limit_A": round(low, 3), **{name: edge[name] for name in kept}},
        "high": beyond_the_limit(high),
    }


def held_at_limit(axis: str) -> dict:
    """The dissipation while the command holds a channel at its hardware limit, cold copper."""
    resistance, _ = channel.load(axis, 20.0)
    limit = channel.current_limit()
    per_device = (channel.SUPPLY_V * limit - limit**2 * (resistance + channel.R_SHUNT)) / 2.0
    return {
        "axis": axis,
        "current_A": round(limit, 2),
        "per_device_W": round(per_device, 1),
        "junction_above_case_K": round(per_device * THETA_JC, 0),
        "junction_C_with_the_case_at_ambient": round(AMBIENT_C + per_device * THETA_JC, 0),
    }


def results() -> dict:
    published = 1e-9
    cases = [
        case(axis, copper, damp)
        for axis in ("x", "y")
        for copper in (20.0, 60.0)
        for damp in (channel.C_DAMP, published)
    ]
    cases += [case("y", 20.0, channel.C_DAMP * f) for f in (0.95, 1.05)]
    # Both channels on the edge at once pull the rail down by what cad/base-unit/budget.json gives.
    budget = json.loads((ROOT / "cad/base-unit/budget.json").read_text(encoding="utf-8"))
    sag = budget["pulses"]["gradient_rail_sag_at_the_end_of_the_edge_V"]
    cases += [case(axis, 60.0, channel.C_DAMP, channel.SUPPLY_V - sag) for axis in ("x", "y")]
    method = {k: float(f"{v:.5g}") for k, v in check_method().items()}
    return {
        "what": "one channel of the GPA-FHDO design, as changed by this package, into the gradient board and the tether pair",
        "evidence": "model: ngspice with a card written from the data sheet of the OPA549 (pcb/_lib/models/opa549.lib)",
        "basis_id": spec.load()["basis_id"],
        "inputs": {
            "supply_V": channel.SUPPLY_V,
            "shunt_ohm": channel.R_SHUNT,
            "amperes_per_volt": round(channel.amperes_per_volt(), 4),
            "full_scale_A": round(channel.full_scale_current(), 3),
            "limit_resistor_ohm": channel.R_LIMIT,
            "current_limit_nominal_A": round(channel.current_limit(), 3),
            "current_limit_tolerance_fraction": channel.LIMIT_TOLERANCE,
        },
        "check_of_the_loop_method": method,
        "cross_check_with_the_makers_macromodel": {
            "what": "Gy at 20 C, 470 pF, a command of 8.0 A; the maker's model OPA549.LIB version 1.0 run once in the "
            "same circuit, in ngspice 47, with its enable switches replaced by resistors; the file is not kept here",
            "time_to_99_percent_us": {"makers_model": 24.6, "card": 25.2},
            "peak_A": {"makers_model": 8.23, "card": 8.28},
        },
        "cases": cases,
        "limit_at_the_ends_of_its_tolerance": ends_of_the_tolerance(),
        "held_at_the_limit": [held_at_limit("x"), held_at_limit("y")],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="two cases, print only")
    parser.add_argument("--out", type=Path, default=HERE / "results.json")
    args = parser.parse_args()
    if args.quick:
        print(json.dumps([check_method(), case("x", 20.0, channel.C_DAMP), case("y", 60.0, channel.C_DAMP)], indent=1))
        return
    args.out.write_text(json.dumps(results(), indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {args.out.name}")


if __name__ == "__main__":
    main()
