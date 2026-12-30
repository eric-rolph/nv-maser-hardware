"""One output channel of the GPA-FHDO gradient amplifier, as a circuit for the simulator.

The connections were read from page 3 of the schematic of the published design
(``GPA_dortmund_2.kicad_sch`` at the commit in ``manifest.json``); the schematic
itself is not copied. The channel is a push-pull Howland current source: U11
senses the current across the shunt R49 and drives one end of the load, U12
mirrors it about half the supply and drives the other end.

Three values differ from the published parts list. README.md says why:

* C43, C44: 470 pF instead of 1 nF (rise time into this load);
* a resistor from pin 8 (current limit) of each OPA549 to the negative supply
  instead of the direct connection;
* the supply is 28 V.

The parameters of this file are choices of the board, not design numbers of the
device; the load, the limits and the pulse come from the design basis.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "cad" / "base-unit"))

import base_unit_params as params  # noqa: E402  (the parameter library of the base unit)
from pcblib import symbols, writer  # noqa: E402

SUPPLY_V = params.GRADIENT_RAIL_V
R_SHUNT = 0.2  # R49, PWR163S-25-R200FE
R_FEEDBACK = 10e3  # R36, R38
R_INPUT_FIXED = 10e3  # R42, R43
R_INPUT_SET = 3.3e3  # R41, R44: sets the amperes per volt, here for the 8 A range
R_LIMIT = 820.0  # pin 8 of each OPA549 to its negative supply (added)
# The data sheet gives 0.5 A at most for a limit of 5 A and nothing for another one. The
# limit is a product of a gain, a reference and a resistor: the same fraction is taken here.
LIMIT_TOLERANCE = 0.10
C_DAMP = 470e-12  # C43, C44 (published: 1 nF)
V_REFERENCE = 2.5
V_DAC_MAX = 5.0  # full scale of the DAC80504 with its own reference and gain 2
MODEL = "../../_lib/models/opa549.lib"
START_S = 20e-6  # the command steps here


def amperes_per_volt(shunt: float = R_SHUNT) -> float:
    """Output current per volt of the DAC away from the reference."""
    return R_FEEDBACK / (R_INPUT_FIXED + R_INPUT_SET) / shunt


def current_limit(resistor: float = R_LIMIT) -> float:
    """Current limit of an OPA549 (data sheet SBOS093E): 15800 x 4.75 V / (7500 ohm + R)."""
    return 15800.0 * 4.75 / (7500.0 + resistor)


def resistor_for(limit: float) -> float:
    """The resistor that gives a limit: how the simulation gets a device at an end of its tolerance."""
    return 15800.0 * 4.75 / limit - 7500.0


def full_scale_current() -> float:
    """The largest current that the DAC can command."""
    return (V_DAC_MAX - V_REFERENCE) * amperes_per_volt()


def eng(value: float) -> str:
    return f"{value:.6g}"


def circuit(
    name: str,
    title: str,
    *,
    load_r: float,
    load_l: float,
    dac_v: float,
    width_s: float,
    supply_v: float = SUPPLY_V,
    damp_f: float = C_DAMP,
    limit_ohm: float = R_LIMIT,
) -> writer.Circuit:
    """The channel with its load, driven by a step of the DAC to ``dac_v``."""
    c = writer.Circuit(name, title=title)
    # The simulator takes its smallest steps from here; '.options' stays with the netlist.
    c.text(".options method=gear reltol=1e-4")
    opamp = symbols.device(
        "OPA549", [("1", "INP"), ("2", "INN"), ("6", "LIM")], [("3", "VP"), ("5", "OUT"), ("4", "VM")]
    )
    sim = {
        "Device": "SUBCKT",
        "Library": MODEL,
        "Name": "OPA549",
        "Pins": "1=INP 2=INN 3=VP 4=VM 5=OUT 6=LIM",
    }
    for ref in ("U11", "U12"):
        c.part(ref, opamp, "OPA549", sim=sim)
    source = symbols.source()

    def volts(ref: str, params_: str, kind: str = "DC", value: str = "V") -> None:
        c.part(ref, source, value, sim={"Device": "V", "Type": kind, "Params": params_, "Pins": "1=+ 2=-"})

    volts("V1", f"dc={eng(supply_v)}", value="VCC")
    volts("V2", f"dc={eng(V_REFERENCE)}", value="REF")
    volts(
        "V3",
        f"y1={eng(V_REFERENCE)} y2={eng(dac_v)} td={eng(START_S)} tr=0.5u tf=0.5u tw={eng(width_s)} per=1",
        kind="PULSE",
        value="DAC",
    )
    # Break of the loop for the loop gain: 0 V at the operating point, 1 V in the ac analysis.
    volts("V4", "dc=0 ac=1", value="LOOP")
    volts("V5", "dc=0", value="SENSE")  # reads the current of the load
    for ref, value in {
        "R36": R_FEEDBACK, "R37": 1e3, "R38": R_FEEDBACK, "R39": 1e3, "R40": 10e3,
        "R41": R_INPUT_SET, "R42": R_INPUT_FIXED, "R43": R_INPUT_FIXED, "R44": R_INPUT_SET,
        "R45": 2e3, "R46": 2e3, "R47": 2e3, "R48": 2e3, "R49": R_SHUNT,
        "R901": limit_ohm, "R902": limit_ohm, "R903": load_r,
    }.items():  # fmt: skip
        c.part(ref, symbols.resistor(), eng(value))
    for ref, value in {"C43": damp_f, "C44": damp_f, "C45": 1e-9}.items():
        c.part(ref, symbols.capacitor(), eng(value))
    c.part("L901", symbols.inductor(), eng(load_l))

    c.net("GND", ("V1", "2"), ("V2", "2"), ("V3", "2"), ("U11", "4"), ("U12", "4"), ("R48", "2"),
          ("R901", "2"), ("R902", "2"))  # fmt: skip
    c.net("VCC", ("V1", "1"), ("U11", "3"), ("U12", "3"), ("R47", "1"))
    c.net("REF", ("V2", "1"), ("R43", "1"))
    c.net("DAC", ("V3", "1"), ("R42", "1"))
    c.net("NA", ("R42", "2"), ("R41", "1"), ("C45", "1"))
    c.net("NB", ("R43", "2"), ("R44", "1"), ("C45", "2"))
    c.net("INM", ("R41", "2"), ("R40", "1"), ("R36", "1"), ("C44", "2"), ("U11", "2"))
    c.net("INP", ("R44", "2"), ("R40", "2"), ("R38", "1"), ("C43", "2"), ("V4", "2"))
    c.net("INPB", ("V4", "1"), ("U11", "1"))
    c.net("PUSH", ("U11", "5"), ("R36", "2"), ("R37", "1"), ("R49", "1"), ("R46", "1"))
    c.net("X1", ("R37", "2"), ("C44", "1"))
    c.net("SHUNT", ("R49", "2"), ("R38", "2"), ("R39", "1"), ("V5", "1"))
    c.net("X2", ("R39", "2"), ("C43", "1"))
    c.net("LOAD1", ("V5", "2"), ("L901", "1"))
    c.net("LOAD2", ("L901", "2"), ("R903", "1"))
    c.net("PULL", ("R903", "2"), ("U12", "5"), ("R45", "1"))
    c.net("M2", ("R45", "2"), ("R46", "2"), ("U12", "2"))
    c.net("P2", ("R47", "2"), ("R48", "1"), ("U12", "1"))
    c.net("LIM1", ("U11", "6"), ("R901", "1"))
    c.net("LIM2", ("U12", "6"), ("R902", "1"))
    return c


def load(axis: str, temperature_c: float = 20.0) -> tuple[float, float]:
    """Resistance and inductance of a winding of the gradient board with the pair of the tether."""
    copper = 1.0 + 0.00393 * (temperature_c - 20.0)
    resistance = params.pending(f"grad_{axis}_resistance_ohm") + params.pending(
        "sys_tether_gradient_pair_resistance_ohm"
    )
    inductance = params.pending(f"grad_{axis}_inductance_H") + params.pending(
        "sys_tether_gradient_pair_inductance_H"
    )
    return resistance * copper, inductance
