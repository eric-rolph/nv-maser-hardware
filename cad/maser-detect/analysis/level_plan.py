"""Levels of the microwave chain: from the imaging echo at port P1 to the second digitiser.

    python cad/maser-detect/analysis/level_plan.py [--quick] [--out-dir <folder>]

Sums of decibels, Friis' formula, and two estimates that decide how the chain is run:
the leak of the local oscillator into the maser, and the noise of a microwave reading of
the spin line (the alternative to the optical detector).
"""

from __future__ import annotations

import numpy as np
from detect_common import GAMMA_E_HZ, K_B, H, main, params

P = params.PARTS
# Twin, research/_verify_imaging.md row 20 and VI-012 (model): peak echo of the imaging
# protocol at the station of 10 mm behind the coil's match, and the input level at which
# the maser compresses. Both were computed for the first chain; S19 has not been run.
ECHO_10MM_dBm = -91.5
COMPRESSION_dBm = -94.6
# The echo at 5 mm is stronger by the ratio of the planning SNR (DESIGN_BASIS.md 6.7,
# 36.9 against 15.1 with the bring-up amplifier).
ECHO_5MM_dBm = ECHO_10MM_dBm + 20 * np.log10(36.9 / 15.1)
MASER_GAIN_dB = 20.0
PAD_dB = {"10 mm and deeper": 3.0, "5 mm": 10.0}


def walk(level: float, stages) -> list[dict]:
    rows = []
    for name, gain in stages:
        level += gain
        rows.append({"after": name, "gain_dB": gain, "level_dBm": level})
    return rows


def up_path(pad: float) -> list[tuple[str, float]]:
    cable = -P["cable_x_band_dB"]["value"]
    return [
        ("transfer relay K1 (P1)", -P["relay"]["loss_low_band_dB"]),
        ("low-pass 5 MHz", -P["lowpass"]["loss_dB"]),
        ("pad", -pad),
        ("up-converter U1, one sideband", -P["mixer"]["conversion_loss_dB"]),
        ("coupler DC1, through", -P["coupler"]["loss_dB"]),
        ("transfer relay K2", -P["relay"]["loss_x_band_dB"]),
        ("circulator, 1 to 2 (P2)", -P["circulator"]["loss_dB"]),
        ("cable to the coupling loop", cable),
    ]


def down_path() -> list[tuple[str, float]]:
    return [
        ("maser, reflection gain", MASER_GAIN_dB),
        ("cable from the coupling loop", -P["cable_x_band_dB"]["value"]),
        ("circulator, 2 to 3", -P["circulator"]["loss_dB"]),
        ("transfer relay K2", -P["relay"]["loss_x_band_dB"]),
        ("X-band low-noise amplifier", P["x_lna"]["gain_dB"]),
        ("down-converter U2", -P["mixer"]["conversion_loss_dB"]),
        ("amplifier at the Larmor frequency", P["rf_lna"]["gain_dB"]),
        ("low-pass 5 MHz", -P["lowpass"]["loss_dB"]),
    ]


def added_noise_K(stages) -> float:
    """Friis: (gain in dB, noise temperature at the input of the stage), in order."""
    total, gain = 0.0, 1.0
    for gain_dB, kelvin in stages:
        total += kelvin / gain
        gain *= 10 ** (gain_dB / 10)
    return total


def lossy(loss_dB: float) -> tuple[float, float]:
    return -loss_dB, 290.0 * (10 ** (loss_dB / 10) - 1)


def amplifier(name: str) -> tuple[float, float]:
    return P[name]["gain_dB"], 290.0 * (10 ** (P[name]["noise_figure_dB"] / 10) - 1)


def leak(loaded_q: float) -> dict:
    """The local oscillator reaches the maser a Larmor frequency below the line."""
    f = params.basis("maser_frequency_Hz")
    at_maser = P["mixer"]["lo_dBm"] - P["mixer"]["lo_rf_isolation_dB"]
    at_maser -= sum(
        -g
        for name, g in up_path(0.0)
        if name.startswith(("coupler", "transfer relay K2", "circ", "cable"))
    )
    rows = {}
    for larmor in params.basis("emi_operating_band_Hz"):
        resonator = 10 * np.log10(1 + (2 * loaded_q * larmor / f) ** 2)
        # photons in the mode, over-coupled: n = 4 P / (h f kappa)
        kappa = 2 * np.pi * f / loaded_q
        photons = 4 * 1e-3 * 10 ** ((at_maser - resonator) / 10) / (H * f * kappa)
        rabi = 2 * 2 * np.pi * params.basis("res_single_spin_coupling_Hz") * np.sqrt(photons)
        detuning, t2 = 2 * np.pi * larmor, params.basis("diamond_t2star_s")
        rate = rabi**2 * t2 / 2 / (1 + (detuning * t2) ** 2)  # Lorentzian wing: upper bound
        pump = 0.5 * params.basis("pump_rate_min_per_s") + 1 / 4.274e-3
        rows[f"{larmor / 1e6:.2f}_MHz"] = {
            "resonator_rejection_dB": resonator,
            "flip_rate_per_s": rate,
            "inversion_lost_fraction": 2 * rate / (pump + 2 * rate),
            "carrier_null_for_1_percent_dB": max(0.0, 10 * np.log10(2 * rate / pump / 0.01)),
        }
    return {"leak_at_maser_dBm": at_maser, "at_larmor_offset": rows}


def drive_for_odmr(loaded_q: float) -> dict:
    """Microwave power at P2 for the saturation used by the optical detection."""
    f, t2 = params.basis("maser_frequency_Hz"), params.basis("diamond_t2star_s")
    relax = 0.5 * params.basis("pump_rate_min_per_s") + 1 / 4.274e-3
    rate = 2.0 * relax / 2  # saturation 2 = 2 W / relaxation
    rabi = np.sqrt(2 * rate / t2)
    photons = (rabi / (2 * 2 * np.pi * params.basis("res_single_spin_coupling_Hz"))) ** 2
    watt = photons * H * f * (2 * np.pi * f / loaded_q) / 4
    at_p2 = 10 * np.log10(watt / 1e-3)
    from_source = at_p2 + P["coupler"]["coupling_dB"] + P["relay"]["loss_x_band_dB"]
    from_source += P["circulator"]["loss_dB"] + P["cable_x_band_dB"]["value"]
    return {"flip_rate_per_s": rate, "at_P2_dBm": at_p2, "at_the_source_dBm": from_source}


def microwave_reading() -> dict:
    """Two weak tones on the slopes of the amplifying line, during the gaps of the echoes."""
    tone = -105.0
    system = 300.0 + 75.0 + 40.0  # bath, maser design value, chain behind it (rounded)
    noise = 10 * np.log10(K_B * system / 1e-3)
    ratio = 10 ** (-(tone - noise) / 20)
    half_width = 75e3 / 2
    return {
        "tone_dBm": tone,
        "tone_over_noise_dB_Hz": tone - noise,
        "noise_T_per_rtHz": ratio * half_width / GAMMA_E_HZ,
        "note": "only where the maser amplifies; blind to a shift of the resonator, which it "
        "reads as a shift of the field",
    }


def run(quick: bool = False) -> dict:
    del quick  # nothing here is sampled
    levels = {}
    for station, pad in PAD_dB.items():
        echo = ECHO_5MM_dBm if station == "5 mm" else ECHO_10MM_dBm
        up = walk(echo, up_path(pad))
        p2 = next(r["level_dBm"] for r in up if "(P2)" in r["after"])
        levels[station] = {
            "echo_at_P1_dBm": echo,
            "pad_dB": pad,
            "up": up,
            "maser_input_P2_dBm": p2,
            "below_the_echo_dB": echo - p2,
            "below_compression_dB": COMPRESSION_dBm - p2,
            "down": walk(up[-1]["level_dBm"], down_path()),
        }
    x_band = (
        P["cable_x_band_dB"]["value"] + P["circulator"]["loss_dB"] + P["relay"]["loss_x_band_dB"]
    )
    behind = added_noise_K(
        [
            lossy(x_band),
            amplifier("x_lna"),
            lossy(P["mixer"]["conversion_loss_dB"]),
            amplifier("rf_lna"),
        ]
    )
    ahead_dB = -sum(g for _, g in up_path(PAD_dB["10 mm and deeper"]))
    # External Q for 20 dB at the design value of the basis (DESIGN_BASIS.md, REQ-RES-011)
    loaded = 1 / (1 / 4375 + 1 / params.basis("res_q0_planning")[0])
    source = P["synthesiser"]
    lo = {
        "source_dBm": P["mixer"]["lo_dBm"] + 3.0 + P["splitter"]["loss_dB"],
        "source_max_dBm": source["max_dBm"],
        "after_splitter_and_3_dB_pad_dBm": P["mixer"]["lo_dBm"],
        "frequency_Hz": [
            params.basis("maser_frequency_Hz") - f for f in params.basis("emi_operating_band_Hz")
        ],
        "source_max_Hz": source["max_Hz"],
    }
    return {
        "assumed": {
            "echo_10mm_dBm": ECHO_10MM_dBm,
            "compression_dBm": COMPRESSION_dBm,
            "maser_gain_dB": MASER_GAIN_dB,
            "loaded_q": loaded,
        },
        "parts": {
            key: P[key]
            for key in (
                "relay",
                "lowpass",
                "mixer",
                "coupler",
                "circulator",
                "x_lna",
                "rf_lna",
                "splitter",
                "cable_x_band_dB",
            )
        },
        "levels": levels,
        "backoff_asked_dB": params.basis("msr_input_backoff_min_dB"),
        "loss_ahead_of_the_maser_dB": ahead_dB,
        "noise_figure_of_the_whole_path_at_least_dB": ahead_dB,
        "noise_behind_the_maser_K": behind,
        "noise_behind_referred_to_P2_at_20_dB_K": behind / 10 ** (MASER_GAIN_dB / 10),
        "local_oscillator": lo,
        "local_oscillator_leak": leak(loaded),
        "odmr_drive": drive_for_odmr(loaded),
        "microwave_reading_of_the_line": microwave_reading(),
    }


if __name__ == "__main__":
    main("level_plan", run)
