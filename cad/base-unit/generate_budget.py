"""Budgets of the base unit and the tether: power, pulses, converters, masses.

Writes ``budget.json``. Closed-form sums, no simulation: every input is a number of the
design basis, of a data sheet or of a study of the twin, or an engineering estimate, and
says which. Each power has a low, a nominal and a high value.

    python generate_budget.py [--out-dir <folder>]
"""

import argparse
import json
import math
from pathlib import Path

import base_unit_params as p
from hwcheck import spec

HERE = Path(__file__).resolve().parent
LB_PER_FOOT = 0.45359237 / 0.3048
MAINS_V = 125.0  # the voltage at which the maker states the input currents

# Supply: rail V, rated output A, input A at MAINS_V and rated output (Acopian, "Input
# current and fuse rating", PDF of 71 pages read 2026-12-29).
SUPPLIES = {
    "console": (p.CONSOLE_RAIL_V, 2.1, 0.40),
    "gradient": (p.GRADIENT_RAIL_V, 1.1, 0.58),
    "rf": (p.RF_RAIL_V, 0.6, 0.54),
    "analogue": (5.0, 0.5, 0.19),
}
POWER_FACTOR = (0.6, 0.7, 0.85)  # of a linear supply with a capacitor input: estimate
FIXED_LOSS_W = (0.5, 1.0, 1.5)  # iron loss of each supply: estimate
TRANSFORMER_LOSS_W = (3.0, 4.5, 7.5)  # 250 VA toroid 2, 3, 5 W and bucking transformer 1, 1.5, 2.5 W: estimates

# The transformers. Triad VPM240-1040: 250 VA, 120 V at full load with the nominal mains on its
# primary tap, regulation 5.9 % (series data sheet of 2019-06-03). Triad F-16X: 6.3 V at 3 A with
# 115 V, regulation 15 % typical (data sheet of 2023-04-28).
TOROID_VA, TOROID_V, TOROID_REGULATION = 250.0, 120.0, 0.059
BUCK_V, BUCK_A, BUCK_PRIMARY_V, BUCK_REGULATION = 6.3, 3.0, 115.0, 0.15
SUPPLY_INPUT_V = (105.0, 125.0)  # maker's page of the four supplies
INRUSH_OHM = 10.0  # Ametherm SL2210008, cold
MAINS = ((100, 100, 2.5), (120, 120, 2.0), (220, 220, 1.25), (230, 240, 1.25), (240, 240, 1.25))  # mains, tap, fuse
RF_EFFICIENCY = 0.45  # of a 100 W class amplifier in its pulse: design basis, REQ-SYS-006
OPA549_QUIESCENT_A = (0.026, 0.026, 0.035)  # each, data sheet, typical and largest
FITTED_CHANNELS = 2


def three(low, nominal, high):
    return {"low": round(low, 2), "nominal": round(nominal, 2), "high": round(high, 2)}


def load_currents() -> dict[str, tuple[float, float, float]]:
    """Average current drawn from each rail, A: low, nominal, high."""
    basis = spec.load()
    operating = basis.value("grad_current_operating_max_A")
    limit = p.pending("grad_rms_current_limit_A")
    normal_rms = p.pending("grad_rms_current_normal_use_model_A")
    pulses = [FITTED_CHANNELS * rms**2 / operating for rms in (0.0, normal_rms, limit)]
    logic = (0.03, 0.04, 0.06)  # converters, references, regulators of the board: estimate
    gradient = [2 * FITTED_CHANNELS * OPA549_QUIESCENT_A[i] + logic[i] + pulses[i] for i in range(3)]
    in_pulse = p.pending("rf_power_at_amplifier_connector_W") / RF_EFFICIENCY / p.RF_RAIL_V
    passive = p.pending("rf_duty_model_fraction")
    duty = (min(passive), max(passive), p.pending("rf_duty_with_damping_fraction"))  # the last is the limit asked for
    idle = (0.0, 0.05, 0.10)  # of the gated module: estimate, asked in the request for quotation
    return {
        "console": (1.0, 1.2, 2.0),  # 6 W average is the estimate of the system memo, 2 A the most by the data sheet
        "gradient": tuple(gradient),
        "rf": tuple(duty[i] * in_pulse + idle[i] for i in range(3)),
        "analogue": (0.06, 0.10, 0.30),  # head, gain block, trips, lamps: estimate
    }


def power() -> dict:
    rows, totals = {}, [0.0, 0.0, 0.0]
    for name, currents in load_currents().items():
        _volts, rated, amps = SUPPLIES[name]
        full = amps * MAINS_V
        values = [currents[i] / rated * full * POWER_FACTOR[i] + FIXED_LOSS_W[i] for i in range(3)]
        rows[name] = {"rail_A": three(*currents), "mains_W": three(*values), "full_load_VA": round(full, 1)}
        totals = [totals[i] + values[i] for i in range(3)]
    totals = [totals[i] + TRANSFORMER_LOSS_W[i] for i in range(3)]
    everything = sum(row["full_load_VA"] for row in rows.values()) + TRANSFORMER_LOSS_W[2]
    basis = spec.load()
    return {
        "per_supply": rows,
        "average_W": three(*totals),
        "limit_average_W": basis.value("sys_base_power_avg_max_W"),
        "every_supply_at_rated_output_VA": round(everything, 1),
        "every_supply_at_rated_output_what": "sum of the rated input currents at 125 V and the losses of the transformers. Not a bound: while the capacitors charge after switching on, a supply runs in its current limit, whose level is on no page that was read",
        "limit_peak_W": basis.value("sys_base_power_peak_max_W"),
    }


def bus_voltage(mains: float, load_va: float, *, bucked: bool = True) -> float:
    """Voltage at the four supplies with ``mains`` (1.0 is nominal on its tap) and a load.

    Straight lines between the voltages without load and at full load of each transformer.
    The bucking transformer has its primary across the bus and its 6.3 V winding in series,
    opposed, so the bus is the secondary voltage divided by 1 + its ratio.
    """
    secondary = mains * TOROID_V * (1.0 + TOROID_REGULATION * (1.0 - load_va / TOROID_VA))
    if not bucked:
        return secondary
    share = load_va / TOROID_V / BUCK_A
    return secondary / (1.0 + BUCK_V * (1.0 + BUCK_REGULATION * (1.0 - share)) / BUCK_PRIMARY_V)


def mains() -> dict:
    """What the supplies get from the mains, and fuse and inrush for each mains voltage."""
    largest = power()["every_supply_at_rated_output_VA"]
    currents = load_currents()
    normal = sum(currents[name][1] / rated * amps * MAINS_V for name, (_v, rated, amps) in SUPPLIES.items())
    full = largest - TRANSFORMER_LOSS_W[2]
    low, high = SUPPLY_INPUT_V
    return {
        "what": "calculated from the data sheets of both transformers; the regulation of the smaller one is a typical value",
        "supply_bus": {
            "accepted_V": list(SUPPLY_INPUT_V),
            "normal_load_VA": round(normal, 1),
            "full_load_VA": round(full, 1),
            "at_120_V_mains": {
                "without_bucking_no_load_V": round(bus_voltage(1.0, 0.0, bucked=False), 1),
                "without_bucking_normal_load_V": round(bus_voltage(1.0, normal, bucked=False), 1),
                "no_load_V": round(bus_voltage(1.0, 0.0), 1),
                "normal_load_V": round(bus_voltage(1.0, normal), 1),
                "full_load_V": round(bus_voltage(1.0, full), 1),
            },
            "mains_range_V": [round(120.0 * low / bus_voltage(1.0, full), 1), round(120.0 * high / bus_voltage(1.0, normal), 1)],
            "mains_range_what": "with the 120 V tap: 105 V left at full load, 125 V reached with the normal load",
        },
        "by_voltage": [
            {
                "mains_V": volts,
                "primary_tap_V": tap,
                "fuse_A": fuse,
                "full_load_A": round(largest / volts, 2),
                "inrush_peak_A": round(volts * math.sqrt(2.0) / INRUSH_OHM, 1),
                "bus_normal_load_V": round(bus_voltage(volts / tap, normal), 1),
            }
            for volts, tap, fuse in MAINS
        ],
    }


def pulses() -> dict:
    """What the two pulsed rails give from their capacitors."""
    basis = spec.load()
    current = basis.value("grad_current_operating_max_A") * 1.0125
    length = basis.value("grad_pulse_length_s")
    rf_power = p.pending("rf_power_at_amplifier_connector_W") / RF_EFFICIENCY
    rf_current = rf_power / p.RF_RAIL_V
    rf_length = p.pending("ele_rf_pulse_length_max_s")
    gradient_power = FITTED_CHANNELS * current * p.GRADIENT_RAIL_V

    def sag(amperes, seconds, farads):
        return amperes * p.BANK_ESR + amperes * seconds / farads

    return {
        "gradient_rail_W": round(gradient_power, 1),
        "rf_rail_W": round(rf_power, 1),
        "both_rails_at_once_W": round(gradient_power + rf_power, 1),
        "gradient_rail_sag_V": round(sag(FITTED_CHANNELS * current, length, p.GRADIENT_BANK_F), 3),
        "gradient_rail_sag_at_the_end_of_the_edge_V": round(sag(FITTED_CHANNELS * current, 30e-6, p.GRADIENT_BANK_F), 3),
        "rf_rail_sag_V": round(sag(rf_current, rf_length, p.RF_BANK_F), 3),
        "energy_in_the_banks_J": round(0.5 * (p.GRADIENT_BANK_F * p.GRADIENT_RAIL_V**2 + p.RF_BANK_F * p.RF_RAIL_V**2), 1),
    }


def hits(frequency: float, stations: list[float], keep_out: float) -> dict[str, list[float]]:
    """Harmonics of a converter inside the keep-out of each station, in Hz."""
    found = {}
    for station in stations:
        first, last = math.ceil((station - keep_out) / frequency), math.floor((station + keep_out) / frequency)
        found[f"{station / 1e6:.4f} MHz"] = [n * frequency for n in range(max(first, 1), last + 1)]
    return found


def converters() -> dict:
    stations = [float(f) for f in spec.load().value("plate_larmor_Hz")]
    keep_out = p.pending("emi_converter_harmonic_keepout_Hz")
    console = 200e3
    return {
        "stations_Hz": stations,
        "keep_out_Hz": keep_out,
        "list": [
            {"unit": "four supplies", "kind": "linear, no switching converter", "source": "maker's page",
             "verdict": "met"},
            {"unit": "gradient amplifier", "kind": "linear output stage and linear regulators, no switching converter",
             "source": "schematic of the pinned design", "verdict": "met"},
            {"unit": "network isolator", "kind": "passive transformers", "source": "shop page of the vendor",
             "verdict": "met"},
            {"unit": "console board", "kind": "converters on the board, about 200 kHz, frequency moves with the input voltage",
             "frequency_Hz": console, "harmonics_inside": hits(console, stations, keep_out),
             "source": "one user's near-field probe: github.com/pavel-demin/red-pitaya-notes issue 1059, comment of 2022-08-20; no data of the maker",
             "blanked": False, "verdict": "NOT MET, change request CR-hw-base-unit-01"},
            {"unit": "RF amplifier module", "kind": "not stated by the maker", "source": "UNVERIFIED, asked in the request for quotation",
             "blanked": True, "verdict": "open"},
        ],
    }  # fmt: skip


def tether() -> dict:
    """Mass per metre from the parts of bom/base-unit/tether.csv."""
    lay = 1.02  # length of a twisted core over the length of the tether: estimate
    supply_cores = 3
    signals, pairs = p.pending("sys_tether_signal_core_count"), p.pending("sys_tether_power_pair_count")
    rows = {
        "coaxial lines RG400": (p.pending("sys_tether_coax_count") * 0.064, "maker's data sheet, 64 g/m"),
        "twisted pairs AWG 18": (2 * pairs * 8.0e-3 * LB_PER_FOOT * lay, "M22759/11-18, 8 lb per 1000 ft"),
        "cores AWG 26": ((signals + supply_cores) * 1.9e-3 * LB_PER_FOOT * lay, "M22759/11-26, 1.9 lb per 1000 ft at most"),
        "braid": (3.5e-2 * LB_PER_FOOT, "Techflex MBN0.50SV, 3.5 lb per 100 ft"),
        "jacket": (math.pi / 4 * (16.0**2 - 14.5**2) * 1.2e-3, "estimate: tube 14.5 x 16 mm at 1.2 g/cm3"),
    }
    total = sum(mass for mass, _source in rows.values())
    return {
        "items_kg_per_m": {name: {"value": round(mass, 4), "source": source} for name, (mass, source) in rows.items()},
        "total_kg_per_m": round(total, 3),
        "limit_reissue_kg_per_m": p.pending("sys_tether_mass_per_length_max_kg_per_m"),
        "limit_vendored_basis_kg_per_m": spec.load().value("sys_tether_mass_per_length_max_kg_per_m"),
    }


def masses() -> dict:
    aluminium = 2.70e-6  # kg per mm3
    shell = (p.ENCLOSURE_W * p.ENCLOSURE_H - p.INNER_W * p.INNER_H) * p.INNER_D * aluminium
    items = {
        "enclosure without panels": (shell, "volume of the envelope"),
        "two panels": (2 * p.ENCLOSURE_W * p.ENCLOSURE_H * p.PANEL_T * aluminium, "volume"),
        "mounting plate and deck": ((p.PLATE_W * p.PLATE_D * p.PLATE_T + p.DECK_W * p.DECK_D * p.DECK_T) * aluminium, "volume"),
        "three supplies G5": (3 * 4.875 * 0.45359237, "maker's page, 4 lb 14 oz each"),
        "supply EB-20": (2.0625 * 0.45359237, "maker's page, 2 lb 1 oz"),
        "transformer": (2.5, "maker's data sheet"),
        "bucking transformer": (1.30 * 0.45359237, "maker's data sheet, 1.30 lb"),
        "RF module, gradient amplifier, console with box, capacitors, wiring": (4.0, "estimate"),
    }
    volume = p.ENCLOSURE_W * p.ENCLOSURE_H * p.ENCLOSURE_D * 1e-6
    return {
        "items_kg": {name: {"value": round(mass, 2), "source": source} for name, (mass, source) in items.items()},
        "total_kg": round(sum(mass for mass, _source in items.values()), 1),
        "volume_L": round(volume, 1),
    }


def air() -> dict:
    """Rise of the enclosure with no fan: the whole average power through its outer faces."""
    w, h, d = p.ENCLOSURE_W / 1e3, p.ENCLOSURE_H / 1e3, p.ENCLOSURE_D / 1e3
    area = w * d + 2 * h * (w + d)  # top and sides, not the bottom
    coefficient = 8.0  # W/m2/K, free convection and radiation of a painted box: estimate
    average = power()["average_W"]
    return {
        "area_without_bottom_m2": round(area, 3),
        "rise_K": {name: round(average[name] / area / coefficient, 1) for name in ("nominal", "high")},
        "what": "without the help of the vented covers, so an upper estimate for the mean of the faces",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=HERE)
    out = parser.parse_args().out_dir
    document = {
        "what": "budgets of the base unit and the tether; nothing has been built, weighed or measured",
        "basis_id": spec.load()["basis_id"],
        "power": power(),
        "mains": mains(),
        "pulses": pulses(),
        "converters": converters(),
        "tether": tether(),
        "masses": masses(),
        "air": air(),
    }
    (out / "budget.json").write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
