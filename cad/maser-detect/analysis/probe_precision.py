"""NMR micro-probe: coil, tank, signal, field precision per point, position and drift.

    python cad/maser-detect/analysis/probe_precision.py [--quick] [--out-dir <folder>]

A train of spin echoes (CPMG, the sequence the console runs for imaging) is read at a
fixed frequency. The shape of an echo is summed over the sample with the profile of the
finite solenoid; the field is the slope of the phase across the echo, a weighted fit over
all echoes. The spread of simulated, noisy trains is compared with the bound of Cramer
and Rao. The tank is solved as a
ladder of complex impedances, with the parts of pcb/probe-tank.
"""

from __future__ import annotations

import numpy as np
from detect_common import GAMMA_P, K_B, MU0, SEED, H, main, params

F0 = params.basis("shim_map_probe_frequency_Hz")
W0 = 2 * np.pi * F0
P = params.PROBE
HBAR = H / (2 * np.pi)
TEMPERATURE = 298.0

# Choices and estimates of this package
NMR = {
    "proximity_factor": 1.6,  # estimate for ten turns at twice the wire pitch
    "solder_and_tank_ohm": 0.03,  # estimate: joints and chip capacitors
    "t1_s": 0.10,  # water doped with copper sulphate (estimate; adjust the dose to it)
    "t2_s": 0.08,
    "line_broadening_T": 1.0e-6,  # estimate: probe materials, full width as a field
    "repetition_s": 0.30,
    "echo_spacing_s": 1.0e-3,
    "echo_count": 64,
    "read_half_s": 0.35e-3,  # window on each side of the echo, clear of the pulses
    "pulse_power_W": 0.5,
    # As built, 0.067 mT rms over the map (tier "specified" of the basis). If all of it is
    # one linear term over +-1.55 mm, that is 75 mT/m; the tier "catalogue" gives 183.
    "gradient_T_per_m": 0.075,
    "gradient_worst_T_per_m": 0.183,
    "time_per_point_s": 10.0,
}
# Parts of the tank and the switch; pcb/probe-tank/generate_board.py places these values.
TANK = {
    "tune_F": [270e-12, 220e-12, 82e-12],  # across the coil, C0G, 5 %; the third is selected
    "match_F": [68e-12],  # in series to the 50 ohm line
    "trim_step_F": 9.0e-12,  # steps in which the third chip can be chosen (E24, 75 / 82 / 91 pF)
    "quarter_wave_H": 390e-9,
    "quarter_wave_F": 180e-12,
    "quarter_wave_Q": 60.0,
}


def coil() -> dict:
    radius = (P["capillary_od"] + P["wire"]) / 2e3
    length, turns, wire = P["coil_length"] / 1e3, P["coil_turns"], P["wire"] / 1e3
    area = np.pi * radius**2
    nagaoka = 1 / (1 + 0.9 * radius / length - 0.02 * (radius / length) ** 2)
    inductance = MU0 * turns**2 * area / length * nagaoka
    # Two straight leads side by side: mu0 l ln(d / r) / pi
    lead = P["lead_length"] / 1e3
    leads = MU0 / np.pi * lead * np.log(P["lead_spacing"] / 1e3 / (wire / 2))
    rho = 1.72e-8
    skin = np.sqrt(2 * rho / (W0 * MU0))
    wound = turns * np.hypot(2 * np.pi * radius, length / turns)

    def resistance(metres):  # round wire, current in one skin depth
        depth = skin * (1 - np.exp(-wire / 2 / skin))
        return rho * metres / (np.pi * (wire - depth) * depth)

    ohm = resistance(wound) * NMR["proximity_factor"] + resistance(2 * lead)
    ohm += NMR["solder_and_tank_ohm"]
    total = inductance + leads
    return {
        "inductance_coil_H": inductance,
        "inductance_leads_H": leads,
        "inductance_H": total,
        "resistance_ohm": ohm,
        "skin_depth_m": skin,
        "q": W0 * total / ohm,
        "field_per_ampere_centre_T": MU0 * turns / np.hypot(length, 2 * radius),
    }


def tank_impedance(frequency, c: dict, tune_F: float, match_F: float):
    w = 2 * np.pi * np.asarray(frequency, float)
    branch = c["resistance_ohm"] + 1j * w * c["inductance_H"]
    parallel = 1 / (1 / branch + 1j * w * tune_F)
    return parallel + 1 / (1j * w * match_F)


def tuned_at(c: dict, tune_F: float, match_F: float) -> tuple[float, float]:
    """Frequency of the best match to 50 ohm and the power reflected there."""
    grid = np.linspace(0.85, 1.15, 60001) * F0
    z = tank_impedance(grid, c, tune_F, match_F)
    gamma = np.abs((z - 50) / (z + 50)) ** 2
    best = gamma.argmin()
    return float(grid[best]), float(gamma[best])


def exact_match(c: dict) -> tuple[float, float]:
    """Tuning and matching capacitance for exactly 50 ohm at F0 (closed form)."""
    x, r = W0 * c["inductance_H"], c["resistance_ohm"]
    g, b = r / (r * r + x * x), x / (r * r + x * x)
    # Re(Z) = g / (g^2 + (wC - b)^2) = 50, on the inductive side
    offset = np.sqrt(g / 50 - g * g)
    tune = (b - offset) / W0
    return tune, 1 / (W0 * offset / (g * g + offset * offset))


def tank(c: dict) -> dict:
    tune, match = sum(TANK["tune_F"]), sum(TANK["match_F"])
    ideal = exact_match(c)
    at, reflected = tuned_at(c, tune, match)
    step = tuned_at(c, tune + TANK["trim_step_F"], match)[0] - at
    # A coil and capacitors 5 % off are brought back by the choice of the third chip: the
    # value it then needs, and what is left when it comes in steps.
    corner = {}
    for sign in (-1, 1):
        off = {**c, "inductance_H": c["inductance_H"] * (1 + 0.05 * sign)}
        fixed = sum(TANK["tune_F"][:2]) * (1 + 0.05 * sign)
        corner[f"{sign:+d}"] = {
            "tuned_error_before": tuned_at(off, tune * (1 + 0.05 * sign), match)[0] / F0 - 1,
            "third_chip_F": exact_match(off)[0] - fixed,
        }
    z = tank_impedance(F0, c, tune, match)
    lost = abs((z - 50) / (z + 50)) ** 2
    # quarter-wave section: C - L - C between the tank and the preamplifier
    w, coil_z = W0, W0 * TANK["quarter_wave_H"]
    series = coil_z / TANK["quarter_wave_Q"] + 1j * coil_z
    shunt = 1j * w * TANK["quarter_wave_F"]
    a = (
        np.array([[1, 0], [shunt, 1]])
        @ np.array([[1, series], [0, 1]])
        @ np.array([[1, 0], [shunt, 1]])
    )
    s21 = 2 / (a[0, 0] + a[0, 1] / 50 + a[1, 0] * 50 + a[1, 1])
    shorted = abs(a[0, 1] / a[1, 1])  # impedance seen from the tank with the diodes on
    return {
        "exact_tune_F": ideal[0],
        "exact_match_F": ideal[1],
        "fitted_tune_F": tune,
        "fitted_match_F": match,
        "tuned_Hz": at,
        "tuned_error": at / F0 - 1,
        "reflected_power_at_probe_frequency": lost,
        "trim_step_relative": step / F0,
        "tuned_error_after_trim_max": abs(step / F0) / 2,
        "coil_and_chips_5_percent_off": corner,
        "receive_path_loss_dB": -20 * np.log10(abs(s21)),
        "receive_path_ohm_during_pulse": shorted,
        "bandwidth_Hz": 2 * F0 / c["q"],  # matched to 50 ohm the Q is halved
    }


def sample(c: dict):
    """Points of the sample, their volume and the field of one ampere (transverse to B0)."""
    r_max, half, turns = P["capillary_id"] / 2e3, P["water_column"] / 2e3, P["coil_turns"]
    n_r, n_z = 6, 121
    r = (np.arange(n_r) + 0.5) / n_r * r_max
    z = (np.arange(n_z) + 0.5) / n_z * 2 * half - half
    rr, zz = np.meshgrid(r, z, indexing="ij")
    volume = 2 * np.pi * rr * (r_max / n_r) * (2 * half / n_z)
    a, lc = (P["capillary_od"] + P["wire"]) / 2e3, P["coil_length"] / 1e3
    field = (
        MU0
        * turns
        / (2 * lc)
        * ((zz + lc / 2) / np.hypot(zz + lc / 2, a) - (zz - lc / 2) / np.hypot(zz - lc / 2, a))
    )
    return rr.ravel(), zz.ravel(), volume.ravel(), field.ravel()


def signal(c: dict, gradient: float) -> dict:
    """EMF of the decay and the precision of one shot, in a gradient along the coil."""
    r, z, volume, b1 = sample(c)
    b0 = W0 / GAMMA_P
    protons = 2 * 6.02214076e23 * 997.0 / 0.018015
    m0 = protons * (GAMMA_P * HBAR) ** 2 * b0 / (4 * K_B * TEMPERATURE)
    current = np.sqrt(2 * NMR["pulse_power_W"] / c["resistance_ohm"])
    rotating = b1 * current / 2
    pulse = np.pi / 2 / (GAMMA_P * rotating.max())
    # repetition three times T1: 95 % of the magnetisation
    recovered = 1 - np.exp(-NMR["repetition_s"] / NMR["t1_s"])
    weight = W0 * b1 * m0 * recovered * volume * np.sin(GAMMA_P * rotating * pulse)
    half = NMR["read_half_s"]
    n = max(400, int(2 * half * GAMMA_P * gradient * P["water_column"] / 1e3 / 0.1))
    t = half * ((np.arange(n) + 0.5) / n * 2 - 1)  # time from the centre of the echo
    dt = 2 * half / n
    spectrum = np.exp(1j * GAMMA_P * gradient * np.outer(t, z)) @ weight
    centres = NMR["echo_spacing_s"] * np.arange(1, NMR["echo_count"] + 1)
    # Free diffusion of water in the gradient, 2.3e-9 m2/s
    lost = (GAMMA_P * gradient * NMR["echo_spacing_s"]) ** 2 * 2.3e-9 / 12
    train = np.exp(-centres * (1 / NMR["t2_s"] + lost))
    broadening = np.exp(-np.abs(t) * GAMMA_P * NMR["line_broadening_T"] / 2)
    decay = spectrum * broadening
    noise_figure = params.PARTS["rf_lna"]["noise_figure_dB"]
    loss = tank(c)["receive_path_loss_dB"]
    density = np.sqrt(4 * K_B * TEMPERATURE * c["resistance_ohm"]) * 10 ** (
        (noise_figure + loss) / 20
    )
    # Only the first lobe counts: later ones depend on the shape of the sample and on
    # field terms that are not known, so they are not used.
    below = np.abs(t)[np.abs(decay) < 0.3 * np.abs(decay).max()]
    lobe = np.abs(t) < (below.min() if below.size else np.inf)
    t, decay = t[lobe], decay[lobe] * np.sqrt((train**2).sum())  # echoes added by weight
    # Phase of an echo of amplitude A(t) with noise: weights A^2; offset and slope fitted.
    amplitude = np.abs(decay)
    sigma = density / np.sqrt(dt)  # each quadrature of the analytic signal
    w = amplitude**2 / sigma**2
    mean = (w * t).sum() / w.sum()
    bound = 1 / np.sqrt((w * (t - mean) ** 2).sum()) / GAMMA_P
    return {
        "t": t,
        "decay": decay,
        "weights": w,
        "mean": mean,
        "sigma": sigma,
        "emf_peak_V": np.abs(spectrum).max(),
        "noise_V_per_rtHz": density,
        "snr_in_1_kHz": np.abs(spectrum).max() / (density * np.sqrt(1000.0)),
        "pulse_length_s": pulse,
        "pulse_current_A": current,
        "coil_voltage_peak_V": current * W0 * c["inductance_H"],
        "precision_one_shot_T": bound,
        "echo_used_half_width_s": float(t[-1]),
        "active_volume_m3": (volume * b1).sum() ** 2 / (volume * b1**2).sum(),
        "sensitive_length_rms_m": np.sqrt((volume * b1**2 * z**2).sum() / (volume * b1**2).sum()),
    }


def monte_carlo(rng, s: dict, trials: int) -> float:
    """Spread of the fitted field over simulated noisy trains of echoes, in tesla."""
    reference = s["decay"]
    shape = (trials, reference.size)
    noisy = reference + s["sigma"] * (rng.normal(size=shape) + 1j * rng.normal(size=shape))
    # Phase against the noise-free echo, linearised by the weights
    phase = np.imag(noisy * np.conj(reference)) / np.abs(reference) ** 2
    lever = s["weights"] * (s["t"] - s["mean"])
    return float((phase @ lever / (lever * (s["t"] - s["mean"])).sum()).std(ddof=1) / GAMMA_P)


def drift(point_s: float, every: int) -> dict:
    """Error left by the drift of the magnet when every n-th reading returns to the centre."""
    points = params.basis("shim_map_points_min_count")
    coefficient = params.basis("mag_drift_T_per_K")
    count = points + points // every + 2
    t = point_s * np.arange(count)
    # Room cycling 0.1 K peak with a period of 30 min seen by the magnet, on 0.3 K of
    # warm-up with a time constant of 45 min (estimates)
    kelvin = 0.1 * np.sin(2 * np.pi * t / 1800) + 0.3 * (1 - np.exp(-t / 2700))
    field = coefficient * kelvin
    reference = np.arange(count) % (every + 1) == 0
    reference[-1] = True
    left = field - np.interp(t, t[reference], field[reference])
    return {
        "map_time_s": float(t[-1]),
        "drift_during_map_T": float(np.ptp(field)),
        "return_to_centre_every_points": every,
        "left_after_correction_rms_T": float(np.sqrt(np.mean(left[~reference] ** 2))),
    }


def position() -> dict:
    """Position of the sensitive volume against the axes of the magnet, one sigma each, metres."""
    parts = {
        "micrometer_reading_and_backlash": 10e-6,
        "straightness_and_wobble_of_the_stage_at_the_tip": 15e-6,
        "coil_centre_in_the_former": 15e-6,
        "bending_and_warming_of_the_stem": 10e-6,
        "finding_the_centre_of_the_bore": 20e-6,
    }
    total = float(np.sqrt(sum(v * v for v in parts.values())))
    return {"evidence": "engineering estimates", "parts_m": parts, "total_rms_m": total}


def run(quick: bool = False) -> dict:
    rng, c = np.random.default_rng(SEED), coil()
    shots = NMR["time_per_point_s"] / NMR["repetition_s"]
    limit = params.basis("shim_map_noise_max_T")
    keep = (
        "emf_peak_V",
        "noise_V_per_rtHz",
        "snr_in_1_kHz",
        "pulse_length_s",
        "pulse_current_A",
        "coil_voltage_peak_V",
        "precision_one_shot_T",
        "echo_used_half_width_s",
        "active_volume_m3",
        "sensitive_length_rms_m",
    )
    gradients = {}
    for g in (0.0, 0.02, NMR["gradient_T_per_m"], NMR["gradient_worst_T_per_m"]):
        s = signal(c, g)
        simulated = monte_carlo(rng, s, 200 if quick else 2000)
        gradients[f"{g * 1e3:.0f}_mT_per_m"] = {
            **{key: s[key] for key in keep},
            "precision_one_shot_simulated_T": simulated,
            "simulated_against_bound": simulated / s["precision_one_shot_T"] - 1,
            "precision_per_point_T": s["precision_one_shot_T"] / np.sqrt(shots),
            "time_for_the_limit_s": max(
                NMR["repetition_s"], NMR["repetition_s"] * (s["precision_one_shot_T"] / limit) ** 2
            ),
        }
    design = gradients[f"{NMR['gradient_T_per_m'] * 1e3:.0f}_mT_per_m"]
    corrected = drift(NMR["time_per_point_s"] + 5.0, 5)
    total = np.hypot(design["precision_per_point_T"], corrected["left_after_correction_rms_T"])
    # Water in a tube across the field is shifted by its ends: chi B0 / 4 at an end, and
    # little in the coil when the ends lie outside it.
    r, half = P["capillary_id"] / 2e3, P["water_column"] / 2e3
    chi_b0 = 9.05e-6 * W0 / GAMMA_P

    def ends(z):
        return sum(1 - (half + s * z) / np.hypot(half + s * z, r) for s in (-1, 1)) * chi_b0 / 4

    edge = P["coil_length"] / 2e3
    return {
        "assumed": {**NMR, "temperature_K": TEMPERATURE},
        "coil": c,
        "tank": tank(c),
        "precision": gradients,
        "limit_T": limit,
        "precision_per_point_T": design["precision_per_point_T"],
        "drift": corrected,
        "noise_per_point_with_drift_T": total,
        "margin": limit / total,
        "position": position(),
        "position_limit_m": params.basis("shim_map_position_error_max_m"),
        "shift_across_the_coil_from_the_ends_of_the_water_T": ends(edge) - ends(0.0),
        "same_for_a_plug_that_ends_in_the_coil_T": chi_b0 / 4,
    }


if __name__ == "__main__":
    main("probe_precision", run)
