"""Optical detection of the spin line: light on the detector, noise of the lock, line width.

    python cad/maser-detect/analysis/detection_budget.py [--quick] [--out-dir <folder>]

1. Collection by ray tracing: from the diamond through the hole of the end plate, the
   heat stem and the lens to the detector. Checked against the closed form of the
   exchange between two coaxial discs.
2. Noise of the discriminator: first harmonic of a frequency-modulated line, with shot
   noise, amplifier noise, laser noise and the finite rate of the spins. Checked against
   a simulated photon count with a digital lock-in.
3. Line width: spectra with that noise, fitted; the spread of the fitted width against
   the change that REQ-SHM-004 asks to resolve.
"""

from __future__ import annotations

import numpy as np
from detect_common import C0, E_CHARGE, GAMMA_E_HZ, SEED, H, main, params

P = params.PARTS

# What the light and the line are taken to be. Evidence in the third column.
LIGHT = {
    "red_fraction_of_absorbed": 0.44,  # model: twin, research/system.md section 4.5 (0.27 to 0.55)
    "share_above_650nm": 0.75,  # estimate: most of the NV- band, little of the NV0 band
    "bond_and_rod": 0.80,  # estimate: 0.87 at the bond, 0.92 at the rod faces
    "dichroic": 0.93,  # estimate for a long-pass dichroic in transmission at 45 degrees
    "refractive_index_diamond": 2.41,
}
LINE = {
    # literature: 1 to 3 % for one crystal direction, continuous wave, ensembles
    # (arXiv:1707.00916, read as a search summary: UNVERIFIED); the low end is used
    "contrast_one_direction": 0.01,
    "hyperfine_share": 1.0 / 3.0,  # three equal 14N lines, no nuclear polarisation
    "intrinsic_fwhm_Hz": 1.0 / (np.pi * 0.5e-6),  # T2* of the basis, 0.5 us
    "hyperfine_splitting_Hz": 2.16e6,
    # estimate, -110 dB/Hz at 1 kHz, rising as 1/sqrt(f) below; the maker states nothing
    "laser_noise_per_rtHz": 3.0e-6,
    # Drive over saturation: it raises the contrast as s/(1+s) and the width as sqrt(1+s).
    "saturation_lock": 2.0,  # the contrast above is taken to hold here
    "saturation_width": 1.0,  # less drive for the width, so that it shows the field
    "chop_width_Hz": 300.0,  # the drive is switched on and off at this rate for a spectrum
}


def discs_closed_form(r1: float, r2: float, distance: float) -> float:
    """Fraction of the diffuse light of disc 1 that reaches the coaxial disc 2."""
    a, b = r1 / distance, r2 / distance
    x = 1.0 + (1.0 + b * b) / (a * a)
    return 0.5 * (x - np.sqrt(x * x - 4.0 * (b / a) ** 2))


def rays(rng, count: int, radius: float, half_angle: float):
    """Starting points on a disc and slopes, uniform in area and in projected solid angle."""
    r = radius * np.sqrt(rng.random(count))
    phi = 2 * np.pi * rng.random(count)
    sin_theta = np.sin(half_angle) * np.sqrt(rng.random(count))
    slope = sin_theta / np.sqrt(1.0 - sin_theta**2)
    psi = 2 * np.pi * rng.random(count)
    start = np.stack([r * np.cos(phi), r * np.sin(phi)], axis=1)
    return start, np.stack([slope * np.cos(psi), slope * np.sin(psi)], axis=1)


def collection(rng, count: int, *, lens_mm: float = params.DIAMOND_TO_LENS_MM) -> dict:
    """Share of all red light that lands on the detector, before losses in the glass."""
    source = params.basis("pump_beam_diameter_m") * 500.0
    hole = params.basis("res_can_hole_diameter_m") * 500.0
    stem_bore, stem_length = (params.basis("therm_stem_m")[i] * 1e3 for i in (1, 2))
    # 10 mm of rod and end plate count as 6.2 mm of air (twin, research/system.md 4.5)
    hole_z, saved = 6.2, 3.8
    lens_z = lens_mm - saved
    lens_radius = P["lens"]["diameter_mm"] / 2 * P["lens"]["clear_fraction"]
    half_angle = 1.02 * np.arctan((source + lens_radius) / lens_z)
    start, slope = rays(rng, count, source, half_angle)

    def radius_at(z):
        return np.hypot(*(start + slope * z).T)

    lens_only = radius_at(lens_z) <= lens_radius
    passed = (
        lens_only & (radius_at(hole_z) <= hole) & (radius_at(hole_z + stem_length) <= stem_bore / 2)
    )
    focused = slope - (start + slope * lens_z) / P["lens"]["focal_mm"]
    to_detector = (
        params.COLLECTOR["length"]
        + params.DETECTOR_GAP_MM
        + P["detector"]["sensor_depth_mm"]
        - params.LENS_PLANE_Z_MM
    )
    spot = np.hypot(*(start + slope * lens_z + focused * to_detector).T)
    on_detector = passed & (spot <= P["detector"]["active_diameter_mm"] / 2)
    projected = np.pi * np.sin(half_angle) ** 2  # projected solid angle sampled, sr
    traced = lens_only.mean() * projected / np.pi
    exact = discs_closed_form(source, lens_radius, lens_z)
    index = LIGHT["refractive_index_diamond"]
    return {
        "lens_distance_mm": lens_mm,
        "lens_to_detector_mm": to_detector,
        "validation_two_discs_traced": traced,
        "validation_two_discs_closed_form": exact,
        "validation_error": traced / exact - 1.0,
        "accepted_solid_angle_in_air_sr": on_detector.mean() * projected,
        "share_of_all_red_light": on_detector.mean() * projected / (4 * np.pi * index**2),
        "spot_radius_95_percent_mm": float(np.quantile(spot[passed], 0.95)),
        "lost_at_detector": 1.0 - on_detector.sum() / passed.sum(),
        "stopped_by_hole_and_stem": 1.0 - passed.sum() / lens_only.sum(),
    }


def line_fwhm_Hz(spread_T: float, saturation: float) -> float:
    """Full width of one line: intrinsic with drive, and field spread (Gaussian, Olivero's rule)."""
    lorentz = LINE["intrinsic_fwhm_Hz"] * np.sqrt(1.0 + saturation)
    gauss = 2.3548 * spread_T * GAMMA_E_HZ
    return 0.5346 * lorentz + np.sqrt(0.2166 * lorentz**2 + gauss**2)


def harmonic_slope(m: float) -> float:
    """d(first harmonic)/d(offset / half width) of a Lorentzian of depth 1, modulation m half widths."""
    phase = 2 * np.pi * (np.arange(4096) + 0.5) / 4096

    def harmonic(offset):
        x = offset + m * np.sin(phase)
        return 2 * np.mean(np.sin(phase) / (1 + x * x))

    return abs(harmonic(1e-4) - harmonic(-1e-4)) / 2e-4


def contrast(saturation: float) -> float:
    """Depth of one of the three lines at a drive."""
    reference = LINE["saturation_lock"]
    scale = (saturation / (1 + saturation)) / (reference / (1 + reference))
    return LINE["contrast_one_direction"] * LINE["hyperfine_share"] * scale


def follows(frequency_Hz: float, saturation: float) -> float:
    """How far the spins follow a drive that changes at a frequency.

    Without drive they return at 0.5 w from the pump (rates of the twin's memo) plus
    1/T1 at 320 K; the drive multiplies that rate by 1 + s.
    """
    rate = (0.5 * params.basis("pump_rate_min_per_s") + 1 / 4.274e-3) * (1 + saturation)
    return 1 / np.sqrt(1 + (2 * np.pi * frequency_Hz / rate) ** 2)


def discriminator(power_W: float, *, laser_noise: float | None = None, spread_T: float) -> dict:
    detector, response = P["detector"], P["responsivity_A_per_W"]["value"]
    current = response * power_W
    volts = current * detector["gain_V_per_A"]
    shot = np.sqrt(2 * E_CHARGE / current)
    amplifier = (
        detector["output_noise_V_rms"] / np.sqrt(detector["bandwidth_Hz"] * np.pi / 2) / volts
    )
    # 16-bit converter at 1 MHz with 12 effective bits over 3.3 V (estimate)
    converter = 3.3 / 2**12 / np.sqrt(12) / np.sqrt(0.5e6) / min(volts, params.SIGNAL_TARGET_V)
    laser = LINE["laser_noise_per_rtHz"] if laser_noise is None else laser_noise
    total = np.sqrt(shot**2 + amplifier**2 + converter**2 + laser**2)
    half = line_fwhm_Hz(spread_T, LINE["saturation_lock"]) / 2
    grid = np.linspace(0.2, 2.0, 91)
    slopes = np.array([harmonic_slope(m) for m in grid])
    m = float(grid[slopes.argmax()])
    follow = follows(params.MODULATION_HZ, LINE["saturation_lock"])
    depth = contrast(LINE["saturation_lock"])
    slope = depth * follow * slopes.max() / half  # per Hz
    to_field = np.sqrt(2) / slope / GAMMA_E_HZ
    return {
        "power_on_detector_W": power_W,
        "photocurrent_A": current,
        "photon_rate_per_s": power_W * 700e-9 / (H * C0),
        "output_V": volts,
        "relative_noise_per_rtHz": {
            "shot": shot,
            "amplifier": amplifier,
            "converter": converter,
            "laser": laser,
            "total": total,
        },
        "line_fwhm_Hz": 2 * half,
        "best_modulation_amplitude_Hz": m * half,
        "spin_response_at_modulation": follow,
        "slope_per_Hz": slope,
        "noise_T_per_rtHz": total * to_field,
        "shot_noise_only_T_per_rtHz": shot * to_field,
        "laser_noise_that_uses_the_limit_per_rtHz": np.sqrt(
            max(
                (params.basis("lock_discriminator_noise_max_T_per_rtHz") / to_field) ** 2
                - total**2
                + laser**2,
                0.0,
            )
        ),
    }


def lockin_validation(rng, seconds: float) -> dict:
    """Photon count, sample by sample, through a digital lock-in, against the closed form."""
    rate, sample_Hz, update = 2.0e12, 40000.0, params.basis("lock_update_rate_min_Hz")
    per_sample, block = rate / sample_Hz, int(sample_Hz / update)
    half, m, depth = 450e3, 0.7, 0.01
    count = int(seconds * update)
    phase = 2 * np.pi * params.MODULATION_HZ * np.arange(block) / sample_Hz
    signal = 1 - depth / (1 + (m * np.sin(phase)) ** 2)
    counts = rng.normal(per_sample * signal, np.sqrt(per_sample * signal), size=(count, block))
    offsets = (
        2 * (counts * np.sin(phase)).mean(axis=1) / per_sample / (depth * harmonic_slope(m) / half)
    )
    # single-sided density of an average over T is variance x 2 T
    simulated = offsets.std(ddof=1) * np.sqrt(2 / update)
    closed = np.sqrt(2) * np.sqrt(2 / rate) * half / (depth * harmonic_slope(m))
    return {
        "updates": count,
        "simulated_Hz_per_rtHz": simulated,
        "closed_form_Hz_per_rtHz": closed,
        "error": simulated / closed - 1.0,
        "statistical_error": 1 / np.sqrt(2 * count),
    }


def width_resolution(rng, budget: dict, trials: int) -> dict:
    """Spectra of three equal lines with the noise of the budget, fitted for the width."""
    points, dwell, drive, chop = 61, 0.25, LINE["saturation_width"], LINE["chop_width_Hz"]
    split = LINE["hyperfine_splitting_Hz"] / 1e6
    half0 = line_fwhm_Hz(params.basis("shim_spread_after_shimming_max_T"), drive) / 2e6
    depth = contrast(drive)
    x = np.linspace(-4.5, 4.5, points)  # MHz
    noise = budget["relative_noise_per_rtHz"]
    laser = noise["laser"] * np.sqrt(params.MODULATION_HZ / chop)
    noise = np.sqrt(noise["total"] ** 2 - noise["laser"] ** 2 + laser**2)
    # Demodulated at the chop: the first harmonic of a square wave is 2/pi of its height.
    noise *= np.sqrt(2) / (2 / np.pi * follows(chop, drive))
    sigma = noise / np.sqrt(2 * dwell)

    def model(p):
        base, d, centre, half = p
        return base - d * sum(1 / (1 + ((x - centre - k * split) / half) ** 2) for k in (-1, 0, 1))

    truth = np.array([1.0, depth, 0.0, half0])
    step = np.array([1e-6, 1e-6, 1e-5, 1e-5])

    def jacobian(p):
        return np.stack(
            [
                (model(p + step * e) - model(p - step * e)) / (2 * s)
                for e, s in zip(np.eye(4), step, strict=True)
            ],
            axis=1,
        )

    widths = []
    for _ in range(trials):
        y, p = model(truth) + rng.normal(0, sigma, points), truth * [1, 1.1, 1, 1.1]
        for _ in range(8):
            p = p + np.linalg.lstsq(jacobian(p), y - model(p), rcond=None)[0]
        widths.append(p[3])
    j = jacobian(truth)
    bound = sigma * np.sqrt(np.linalg.inv(j.T @ j)[3, 3]) / half0
    relative = np.std(widths, ddof=1) / half0
    asked = params.basis("shim_line_width_resolution_fraction")
    return {
        "points": points,
        "fwhm_Hz": 2e6 * half0,
        "time_per_spectrum_s": points * dwell,
        "time_per_shim_cycle_s": points * dwell * params.basis("shim_spectra_per_cycle_count"),
        "width_error_one_sigma": relative,
        "width_error_cramer_rao": bound,
        "asked_change": asked,
        "asked_change_over_error_of_a_difference": asked / (np.sqrt(2) * relative),
    }


def run(quick: bool = False) -> dict:
    rng, count = np.random.default_rng(SEED), 200_000 if quick else 4_000_000
    collected = collection(rng, count)
    absorbed = params.basis("pump_power_absorbed_nominal_W")
    red = absorbed * LIGHT["red_fraction_of_absorbed"]
    losses = (
        LIGHT["share_above_650nm"]
        * LIGHT["bond_and_rod"]
        * LIGHT["dichroic"]
        * P["lens"]["transmission"]
        * P["filter"]["transmission"]
    )
    power = red * collected["share_of_all_red_light"] * losses
    spread = params.basis("shim_spread_after_shimming_max_T")
    limit = params.basis("lock_discriminator_noise_max_T_per_rtHz")
    band = {
        name: discriminator(factor * power, spread_T=spread)
        for name, factor in (("half", 0.5), ("drawn", 1.0), ("double", 2.0))
    }
    # The number the magnet memo of the twin rests on: 10 uW collected.
    memo = discriminator(10e-6, spread_T=spread)
    # Green light that comes back along the axis and leaks through dichroic and filter
    # (0.118 W, twin memo; 1 % through the dichroic, estimate; filter from its page).
    green = 0.118 * 0.01 * 10 ** -P["filter"]["blocking_od"]
    return {
        "assumed": {"light": LIGHT, "line": LINE, "modulation_Hz": params.MODULATION_HZ},
        "collection": collected,
        "collection_against_lens_distance": [
            {key: entry[key] for key in ("lens_distance_mm", "share_of_all_red_light")}
            for entry in (collection(rng, count // 10, lens_mm=d) for d in (80.0, 100.0, 130.0))
        ],
        "red_light_made_W": red,
        "transmission_of_the_parts": losses,
        "power_on_detector_W": power,
        "power_asked_W": 10e-6,
        "margin_over_asked": power / 10e-6,
        "green_leak_on_detector_W": green,
        "discriminator": band,
        "discriminator_at_asked_power": memo,
        "limit_T_per_rtHz": limit,
        "margin_noise": limit / band["drawn"]["noise_T_per_rtHz"],
        "validation_lock_in": lockin_validation(rng, 5.0 if quick else 50.0),
        "line_width": width_resolution(rng, band["half"], 50 if quick else 400),
    }


if __name__ == "__main__":
    main("detection_budget", run)
