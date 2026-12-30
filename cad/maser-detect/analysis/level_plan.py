"""Levels of the microwave chain: from the imaging echo at port P1 to the second digitiser.

    python cad/maser-detect/analysis/level_plan.py [--quick] [--out-dir <folder>]

Sums of decibels, Friis' formula, and two estimates that decide how the chain is run:
the leak of the local oscillator into the maser, and the noise of a microwave reading of
the spin line (the alternative to the optical detector).
"""

from __future__ import annotations

import numpy as np
from detect_common import GAMMA_E_HZ, K_B, H, main, params, spin_return_rate

P = params.PARTS
# Twin, research/_verify_imaging.md row 20 and VI-012 (model): peak echo of the imaging
# protocol at the station of 10 mm behind the coil's match, and the input level at which
# the maser compresses. Both were computed for the first chain; S19 has not been run.
ECHO_10MM_dBm = -91.5
COMPRESSION_dBm = -94.6
# The echo at 5 mm is stronger by the ratio of the planning SNR with the bring-up amplifier.
SNR = params.basis("perf_snr_per_root_second_bring_up_amplifier_model")
ECHO_5MM_dBm = ECHO_10MM_dBm + 20 * np.log10(SNR[0] / SNR[1])
IMAGE_INPUT_K = 300.0  # what enters port 2 beside the line: the resonator reflects room noise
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
        ("isolator IS1", -P["isolator"]["loss_dB"]),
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
        ("isolator IS2", -P["isolator"]["loss_dB"]),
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
        if name.startswith(("coupler", "isolator", "transfer relay K2", "circ", "cable"))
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
        pump = spin_return_rate()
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
    relax = spin_return_rate()
    rate = 2.0 * relax / 2  # saturation 2 = 2 W / relaxation
    rabi = np.sqrt(2 * rate / t2)
    photons = (rabi / (2 * 2 * np.pi * params.basis("res_single_spin_coupling_Hz"))) ** 2
    watt = photons * H * f * (2 * np.pi * f / loaded_q) / 4
    at_p2 = 10 * np.log10(watt / 1e-3)
    from_source = at_p2 + P["coupler"]["coupling_dB"] + P["relay"]["loss_x_band_dB"]
    from_source += P["circulator"]["loss_dB"] + P["cable_x_band_dB"]["value"]
    return {"flip_rate_per_s": rate, "at_P2_dBm": at_p2, "at_the_source_dBm": from_source}


def loops(external_q: float) -> dict:
    """Ways round from the maser to itself: its own gain against the reflections of the chain.

    Worst phases; amplitudes add. A loop of 0 dB would oscillate.
    """
    circulator, relay = P["circulator"]["loss_dB"], P["relay"]["loss_x_band_dB"]
    cable, isolator = P["cable_x_band_dB"]["value"], P["isolator"]
    module = P["return_loss_dB"]["amplifier_and_mixer"]

    def of_vswr(vswr):
        return (vswr - 1) / (vswr + 1)

    def amplitude(dB):
        return 10 ** (dB / 20)

    guarded = of_vswr(isolator["vswr"]) + amplitude(
        -module - isolator["loss_dB"] - isolator["isolation_dB"]
    )
    through = MASER_GAIN_dB - 2 * cable
    at_port_2 = of_vswr(P["return_loss_dB"]["circulator_vswr"])
    result = {}
    for name, reflection in (("without_isolators", amplitude(-module)), ("as_drawn", guarded)):
        way = {
            "2_to_3_to_1_to_2": amplitude(through - 3 * circulator - 4 * relay) * reflection**2,
            "2_to_1_to_2_through_the_isolation": amplitude(
                through - P["circulator"]["isolation_dB"] - circulator - 2 * relay
            )
            * reflection,
        }
        total = sum(way.values())
        result[name] = {
            "way_dB": {key: 20 * np.log10(value) for key, value in way.items()},
            "sum_dB": 20 * np.log10(total),
            "gain_may_change_by_dB": -20 * np.log10(1 - total) if total < 1 else None,
        }
    # The match of port 2 itself reflects straight back, and no isolator helps there. Its
    # phase is steady over the narrow line, so it acts as a change of the coupling, which
    # is set with the chain connected.
    port = amplitude(through) * at_port_2
    seen = (port + sum(amplitude(v) for v in result["as_drawn"]["way_dB"].values())) / amplitude(
        MASER_GAIN_dB
    )
    f = params.basis("maser_frequency_Hz")
    return {
        **result,
        "at_the_match_of_port_2_dB": 20 * np.log10(port),
        "reflection_seen_by_the_maser_dB": 20 * np.log10(seen),
        "external_q_to_be_set_for_20_dB": [
            external_q * (1 - seen) / (1 + seen),
            external_q * (1 + seen) / (1 - seen),
        ],
        "resonator_pulled_by_up_to_Hz": f / (2 * external_q) * 2 * seen / (1 - seen**2),
        "gain_change_per_degree_of_cable_phase_dB": 8.686
        * amplitude(MASER_GAIN_dB)
        * seen
        * np.pi
        / 180,
    }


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
        P["cable_x_band_dB"]["value"]
        + P["circulator"]["loss_dB"]
        + P["relay"]["loss_x_band_dB"]
        + P["isolator"]["loss_dB"]
    )
    ahead_of_mixer = [lossy(x_band), amplifier("x_lna")]
    behind = added_noise_K(
        [*ahead_of_mixer, lossy(P["mixer"]["conversion_loss_dB"]), amplifier("rf_lna")]
    )
    # U2 has no image filter: the noise 2 f_L below the line, which the maser does not
    # amplify but the X-band amplifier does, falls on the signal.
    image = IMAGE_INPUT_K + added_noise_K(ahead_of_mixer)
    ahead_dB = -sum(g for _, g in up_path(PAD_dB["10 mm and deeper"]))
    external = params.basis("perf_maser_external_q_design")
    loaded = 1 / (1 / external + 1 / params.basis("res_q0_planning")[0])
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
            "image_input_K": IMAGE_INPUT_K,
        },
        "parts": {
            key: P[key]
            for key in (
                "relay",
                "lowpass",
                "mixer",
                "coupler",
                "circulator",
                "isolator",
                "return_loss_dB",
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
        "noise_behind_the_maser_signal_sideband_K": behind,
        "noise_behind_the_maser_with_image_K": behind + image,
        "noise_behind_referred_to_the_maser_at_20_dB_K": {
            "signal_sideband": behind / 10 ** (MASER_GAIN_dB / 10),
            "with_image": (behind + image) / 10 ** (MASER_GAIN_dB / 10),
        },
        "loops_round_the_maser": loops(external),
        "local_oscillator": lo,
        "local_oscillator_leak": leak(loaded),
        "odmr_drive": drive_for_odmr(loaded),
        "microwave_reading_of_the_line": microwave_reading(),
    }


if __name__ == "__main__":
    main("level_plan", run)
