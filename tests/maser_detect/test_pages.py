"""The numbers in the wiring pages are those of the committed results."""

from detect_support import REPO, committed  # isort: skip - it sets the path of the scripts
import itertools
import math

import detect_params as params
import probe_precision


def page(name: str) -> str:
    return (REPO / "docs" / "wiring" / name).read_text(encoding="utf-8")


def test_maser_detect():
    text, d = page("maser-detect.md"), committed("detection_budget")
    drawn, width = d["discriminator"]["drawn"], d["line_width"]
    for words in (
        f"| {d['power_on_detector_W'] * 1e6:.0f} uW (",
        f"| {drawn['noise_T_per_rtHz'] * 1e6:.2f} uT/rtHz |",
        f"Shot noise alone would give {drawn['shot_noise_only_T_per_rtHz'] * 1e9:.1f} nT/rtHz",
        f"room up to {drawn['laser_noise_that_uses_the_limit_per_rtHz']:.1e} per rtHz".replace(
            "e-0", "e-"
        ),
        f"one spectrum of {width['time_per_spectrum_s']:.0f} s | {width['width_error_one_sigma'] * 100:.1f} % error",
        f"it is {width['asked_change_over_error_of_a_difference']:.1f} times the error",
        f"| {width['time_per_shim_cycle_s'] / 60:.0f} min |",
        f"+-{drawn['best_modulation_amplitude_Hz'] / 1e6:.2f} MHz",
        f"({committed('level_plan')['microwave_reading_of_the_line']['noise_T_per_rtHz'] * 1e9:.1f} nT/rtHz",
    ):
        assert words in text, words


def test_microwave_chain():
    text, d = page("microwave-chain.md"), committed("level_plan")
    ten, five = d["levels"]["10 mm and deeper"], d["levels"]["5 mm"]
    leak = d["local_oscillator_leak"]
    lost = sorted(row["inversion_lost_fraction"] for row in leak["at_larmor_offset"].values())
    null = max(row["carrier_null_for_1_percent_dB"] for row in leak["at_larmor_offset"].values())
    loops, leaking = d["loops_round_the_maser"], "2_to_1_to_2_through_the_isolation"
    bare, drawn = loops["without_isolators"], loops["as_drawn"]
    coupling = loops["external_q_to_be_set_for_20_dB"]
    for words in (
        f"| P1 | {ten['echo_at_P1_dBm']:.1f} | {five['echo_at_P1_dBm']:.1f} |",
        f"| **{ten['maser_input_P2_dBm'] - 0.001:.1f}** | **{five['maser_input_P2_dBm']:.1f}** |",
        f"digitiser | {ten['down'][-1]['level_dBm']:.1f} | {five['down'][-1]['level_dBm']:.1f} |",
        f"loses {d['loss_ahead_of_the_maser_dB'] + 0.001:.1f} dB ahead",
        f"adds {d['noise_behind_the_maser_signal_sideband_K']:.0f} K counted",
        f"and {d['noise_behind_the_maser_with_image_K']:.0f} K with the image",
        f"**{d['noise_behind_referred_to_the_maser_at_20_dB_K']['with_image']:.0f} K** at the maser",
        f"| {bare['way_dB']['2_to_3_to_1_to_2']:.1f} dB | {drawn['way_dB']['2_to_3_to_1_to_2']:.1f} dB |",
        f"| {bare['way_dB'][leaking]:.1f} dB | {drawn['way_dB'][leaking]:.1f} dB |",
        f"| {bare['sum_dB']:.1f} dB: next to oscillation | {drawn['sum_dB']:.1f} dB: gain within "
        f"{drawn['gain_may_change_by_dB']:.1f} dB |",
        f"between {round(coupling[0], -1):,.0f} and {round(coupling[1], -1):,.0f} instead of",
        f"pulled by up to {loops['resonator_pulled_by_up_to_Hz'] / 1e6:.2f} MHz",
        f"changes the gain by up to {loops['gain_change_per_degree_of_cable_phase_dB']:.1f} dB",
        f"arrive at the maser as {leak['leak_at_maser_dBm']:.0f} dBm",
        f"takes {lost[0] * 100:.0f} to {lost[1] * 100:.0f} % of the inversion",
        f"{null:.0f} dB of null",
        f"Source +{d['local_oscillator']['source_dBm']:.1f} dBm",
    ):
        assert words in text, words


def test_micro_probe():
    text, d = page("micro-probe.md"), committed("probe_precision")
    tank, coil = d["tank"], d["coil"]
    near, far = (
        sum(math.dist(a, b) for a, b in itertools.pairwise(path)) for path in params.lead_paths()
    )
    corners = [
        tank["coil_and_chips_5_percent_off"][sign]["third_chip_F"] * 1e12 for sign in ("+1", "-1")
    ]
    chips = [farad * 1e12 for farad in probe_precision.TANK["third_chip_choice_F"]]
    for words in (
        f"| {d['precision']['75_mT_per_m']['precision_per_point_T'] * 1e6:.2f} uT |",
        f"| {d['precision']['183_mT_per_m']['precision_per_point_T'] * 1e6:.2f} uT |",
        f"| **{d['noise_per_point_with_drift_T'] * 1e6:.2f} uT** |",
        f"| {d['position']['total_rms_m'] * 1e6:.0f} um |",
        f"| {tank['tuned_error'] * 100:+.2f} % |",
        f"costs {tank['receive_path_loss_dB']:.2f} dB",
        f"{tank['bandwidth_Hz'] / 1e6:.1f} MHz wide",
        f"90 degree pulse {d['precision']['0_mT_per_m']['pulse_length_s'] * 1e6:.1f} us",
        f"{near:.1f} mm from the near end of the coil to L1, {far:.1f} mm from the far end",
        f"are {coil['inductance_leads_and_board_H'] / coil['inductance_H'] * 100:.0f} % of the",
        f"it has to be {corners[0]:.0f} or {corners[1]:.0f} pF",
        f"{chips[0]:.0f} to {chips[-1]:.0f} pF, cover both",
        f"leave {tank['tuned_error_after_trim_max'] * 100:.1f} % at most",
        f"map of {d['drift']['map_time_s'] / 60:.0f} minutes",
    ):
        assert words in text, words
