"""The numbers in the wiring pages are those of the committed results."""

import pytest


@pytest.fixture
def page(detect_dir):
    return lambda name: (detect_dir.parents[1] / "docs" / "wiring" / name).read_text(
        encoding="utf-8"
    )


def test_maser_detect(page, committed):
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


def test_microwave_chain(page, committed):
    text, d = page("microwave-chain.md"), committed("level_plan")
    ten, five = d["levels"]["10 mm and deeper"], d["levels"]["5 mm"]
    leak = d["local_oscillator_leak"]
    lost = sorted(row["inversion_lost_fraction"] for row in leak["at_larmor_offset"].values())
    null = max(row["carrier_null_for_1_percent_dB"] for row in leak["at_larmor_offset"].values())
    for words in (
        f"| P1 | {ten['echo_at_P1_dBm']:.1f} | {five['echo_at_P1_dBm']:.1f} |",
        f"| **{ten['maser_input_P2_dBm'] - 0.001:.1f}** | **{five['maser_input_P2_dBm']:.1f}** |",
        f"digitiser | {ten['down'][-1]['level_dBm']:.1f} | {five['down'][-1]['level_dBm']:.1f} |",
        f"adds {d['noise_behind_the_maser_K']:.0f} K",
        f"arrive at the maser as {leak['leak_at_maser_dBm']:.0f} dBm",
        f"takes {lost[0] * 100:.0f} to {lost[1] * 100:.0f} % of the inversion",
        f"{null:.0f} dB of null",
        f"Source +{d['local_oscillator']['source_dBm']:.1f} dBm",
    ):
        assert words in text, words


def test_micro_probe(page, committed):
    text, d = page("micro-probe.md"), committed("probe_precision")
    tank = d["tank"]
    for words in (
        f"| {d['precision']['75_mT_per_m']['precision_per_point_T'] * 1e6:.2f} uT |",
        f"| {d['precision']['183_mT_per_m']['precision_per_point_T'] * 1e6:.2f} uT |",
        f"| **{d['noise_per_point_with_drift_T'] * 1e6:.2f} uT** |",
        f"| {d['position']['total_rms_m'] * 1e6:.0f} um |",
        f"| {tank['tuned_error'] * 100:+.1f} % |",
        f"costs {tank['receive_path_loss_dB']:.2f} dB",
        f"{tank['bandwidth_Hz'] / 1e6:.1f} MHz wide",
        f"90 degree pulse {d['precision']['0_mT_per_m']['pulse_length_s'] * 1e6:.1f} us",
        f"map of {d['drift']['map_time_s'] / 60:.0f} minutes",
    ):
        assert words in text, words
