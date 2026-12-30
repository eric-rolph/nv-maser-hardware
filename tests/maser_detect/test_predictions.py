"""The predictions of hw-maser-detect against the requirements they serve.

Nothing here was measured: a test shows that the design on paper meets the number of the
design basis, that the models agree with a closed form or a second method, and that the
committed results are those of the scripts as they are now.
"""

import math
import shutil

import detect_params as params
import detection_budget
import level_plan
import numpy as np
import probe_precision
import pytest
import yaml
from detect_common import rounded

from hwcheck import sim, spec
from hwcheck.core import Context


@pytest.fixture(scope="module")
def basis():
    return spec.load()


def flat(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from flat(value, f"{path}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from flat(value, f"{path}/{index}")
    else:
        yield path, node


@pytest.mark.parametrize(
    "module", [detection_budget, probe_precision, level_plan], ids=lambda m: m.__name__
)
def test_the_committed_results_are_those_of_the_script(committed, module):
    """Full run, same seed: every number within 0.5 % (5 % where it is a sampled error)."""
    now = dict(flat(rounded(module.run())))
    then = dict(
        flat({k: v for k, v in committed(module.__name__).items() if k in module.run(True)})
    )
    assert set(now) == set(then)
    for path, value in now.items():
        if isinstance(value, float) and "error" not in path and "against_bound" not in path:
            assert then[path] == pytest.approx(value, rel=5e-3, abs=1e-15), path


def test_the_pending_numbers_are_those_of_the_reissue_once_it_is_vendored(basis):
    """Until then each one is new or changed; afterwards none may contradict the basis."""
    _, pending = params._sources()
    text = (params.HERE / "_pending_basis.yaml").read_text(encoding="utf-8")
    source = yaml.safe_load(text)["source"].replace(",", " ").split()
    if basis["basis_id"] in source:
        other = [key for key, value in pending.items() if basis.get(key) != value]
        assert other == [], "the vendored basis differs: delete these from _pending_basis.yaml"
    else:
        same = [key for key, value in pending.items() if basis.get(key) == value]
        assert same == [], "in the vendored basis already: delete these from _pending_basis.yaml"


# --- detection of the spin line ---------------------------------------------------------


def test_the_collection_model_agrees_with_the_closed_form_of_two_discs(committed):
    found = committed("detection_budget")["collection"]
    assert abs(found["validation_error"]) < 0.005
    # and the closed form with a textbook case: equal discs one radius apart
    assert detection_budget.discs_closed_form(1.0, 1.0, 1.0) == pytest.approx(0.381966, abs=1e-6)


def test_the_noise_formula_agrees_with_a_simulated_photon_count(committed):
    found = committed("detection_budget")["validation_lock_in"]
    assert abs(found["error"]) < 0.03


def test_the_light_on_the_detector_is_more_than_the_lock_was_designed_with(committed):
    """10 uW is the collected power behind the noise estimate of the twin's magnet memo."""
    doc = committed("detection_budget")
    assert doc["power_on_detector_W"] == pytest.approx(159e-6, rel=0.02)
    assert doc["discriminator"]["half"]["power_on_detector_W"] > 5 * doc["power_asked_W"]
    assert doc["collection"]["lost_at_detector"] < 0.01
    assert doc["green_leak_on_detector_W"] < 1e-3 * doc["power_on_detector_W"]


def test_the_discriminator_meets_req_lck_003_over_the_band_of_collection(basis, committed):
    limit = basis.value("lock_discriminator_noise_max_T_per_rtHz")
    band = committed("detection_budget")["discriminator"]
    for case in band.values():
        assert case["noise_T_per_rtHz"] < limit / 3
        assert case["output_V"] < params.PARTS["detector"]["output_max_V"]
    # The capture range lies inside the half width of the line.
    half = band["drawn"]["line_fwhm_Hz"] / 2 / detection_budget.GAMMA_E_HZ
    assert half > basis.value("lock_capture_range_T")


def test_an_update_holds_whole_periods_of_the_modulation():
    per_update = params.MODULATION_HZ / params.basis("lock_update_rate_min_Hz")
    assert per_update == int(per_update) >= 2
    assert params.MODULATION_HZ < params.PARTS["synthesiser"]["external_fm_max_Hz"]


def test_the_line_width_is_resolved_as_req_shm_004_asks(committed):
    """A change of 5 % is at least three times the error of a difference of two spectra."""
    width = committed("detection_budget")["line_width"]
    assert width["asked_change"] == 0.05
    assert width["asked_change_over_error_of_a_difference"] > 3
    assert width["width_error_one_sigma"] == pytest.approx(
        width["width_error_cramer_rao"], rel=0.15
    )


# --- micro-probe ------------------------------------------------------------------------


def test_the_probe_frequency_is_that_of_the_working_field(basis):
    line = basis.value("maser_b0_T") * probe_precision.GAMMA_P / (2 * math.pi)
    assert probe_precision.F0 == pytest.approx(line, rel=1e-4)


def test_the_precision_model_agrees_with_simulated_echoes(committed):
    for case in committed("probe_precision")["precision"].values():
        assert abs(case["simulated_against_bound"]) < 0.06


def test_the_probe_meets_the_map_noise_of_req_shm_003_within_ten_seconds(basis, committed):
    doc = committed("probe_precision")
    limit = basis.value("shim_map_noise_max_T")
    assert doc["assumed"]["time_per_point_s"] <= 10.0
    assert doc["noise_per_point_with_drift_T"] < limit / 2
    for case in doc["precision"].values():  # also in the worst gradient
        assert case["precision_per_point_T"] < limit / 2


def test_a_map_without_returning_to_the_centre_would_fail(committed):
    """The drift of the magnet is what the procedure has to take out."""
    drift = committed("probe_precision")["drift"]
    assert drift["drift_during_map_T"] > 10 * committed("probe_precision")["limit_T"]
    assert probe_precision.drift(15.0, 125)["left_after_correction_rms_T"] > 5e-7


def test_the_position_budget_is_inside_req_shm_003(basis, committed):
    position = committed("probe_precision")["position"]
    assert position["total_rms_m"] < basis.value("shim_map_position_error_max_m")


def test_the_inductance_formula_agrees_with_the_sum_over_rings(committed):
    """Second method: ten circular turns, self and mutual inductance by elliptic integrals."""
    p = params.PROBE
    radius, wire = (p["capillary_od"] + p["wire"]) / 2e3, p["wire"] / 1e3
    z = (np.arange(p["coil_turns"]) + 0.5) * p["coil_length"] / p["coil_turns"] / 1e3

    def elliptic(m):  # K and E by the arithmetic-geometric mean
        a, b, total, factor = 1.0, math.sqrt(1 - m), m / 2, 0.5
        while abs(a - b) > 1e-14:
            a, b, c = (a + b) / 2, math.sqrt(a * b), (a - b) / 2
            factor *= 2
            total += factor * c * c
        k = math.pi / (2 * a)
        return k, k * (1 - total)

    def mutual(distance):
        m = 4 * radius**2 / (4 * radius**2 + distance**2)
        k, e = elliptic(m)
        root = math.sqrt(m)
        return probe_precision.MU0 * radius * ((2 / root - root) * k - 2 / root * e)

    own = probe_precision.MU0 * radius * (math.log(8 * radius / (wire / 2)) - 2)
    total = sum(
        own if i == j else mutual(abs(z[i] - z[j])) for i in range(z.size) for j in range(z.size)
    )
    assert probe_precision.coil()["inductance_coil_H"] == pytest.approx(total, rel=0.06)


def test_the_tank_is_tuned_within_one_percent_as_drawn_and_after_the_choice_of_c3(committed):
    tank = committed("probe_precision")["tank"]
    assert abs(tank["tuned_error"]) < 0.01
    assert tank["tuned_error_after_trim_max"] < 0.01
    assert tank["reflected_power_at_probe_frequency"] < 0.1
    for corner in tank["coil_and_chips_5_percent_off"].values():
        assert 33e-12 < corner["third_chip_F"] < 150e-12  # the range of chips that is bought


def test_ngspice_finds_the_tank_at_the_same_frequency(repo_context, tmp_path, committed):
    """The drawn tank in the circuit simulator, against the model that chose its values."""
    c, tank = probe_precision.coil(), probe_precision.TANK
    netlist = "\n".join(
        [
            "* tank of the micro-probe on a matched line; v(g) is the reflection coefficient",
            "V1 s 0 dc 0 ac 1",
            "R0 s p 50",
            f"CM p a {sum(tank['match_F'])}",
            f"CT a 0 {sum(tank['tune_F'])}",
            f"LC a b {c['inductance_H']}",
            f"RC b 0 {c['resistance_ohm']}",
            "EG g 0 VALUE={2*V(p)-V(s)}",
            "RG g 0 1k",
        ]
    )
    deck = tmp_path / "tank.cir"
    measures = [{"meas": "ac fmin min_at vm(g) from=15Meg to=24Meg", "name": "fmin"}]
    deck.write_text(sim.deck(netlist, ["ac lin 9001 15Meg 24Meg"], measures), encoding="utf-8")
    found = sim.measured(sim.simulate(repo_context, deck), "fmin")
    assert found == pytest.approx(committed("probe_precision")["tank"]["tuned_Hz"], rel=2e-3)
    assert found == pytest.approx(probe_precision.F0, rel=0.01)


@pytest.fixture
def repo_context(request, repo_root):
    with Context(repo_root) as ctx:
        try:
            ctx.tools.command("ngspice")
        except Exception as exc:  # the gate's own rule: blocked, or failed under --require-tools
            if request.config.getoption("--require-tools"):
                pytest.fail(f"a required tool is missing: {exc}", pytrace=False)
            pytest.skip(str(exc))
        yield ctx


@pytest.fixture(scope="session")
def repo_root(detect_dir):
    return detect_dir.parents[1]


# --- microwave chain --------------------------------------------------------------------


def test_the_input_of_the_maser_stays_below_echo_and_compression(committed):
    """REQ-MSR-008: 10 dB or more below the echo of the imaging protocol."""
    doc = committed("level_plan")
    for station in doc["levels"].values():
        assert station["below_the_echo_dB"] >= doc["backoff_asked_dB"] == 10.0
        assert station["below_compression_dB"] > 6.0


def test_the_relay_at_p1_is_that_of_req_msr_006():
    relay = params.PARTS["relay"]
    assert relay["loss_low_band_dB"] <= params.basis("msr_relay_insertion_loss_max_dB")
    assert relay["isolation_dB"] >= params.basis("msr_relay_isolation_min_dB")


def test_one_oscillator_drives_both_mixers_within_the_range_of_the_modules(committed):
    """REQ-MSR-007 and REQ-ELE-005."""
    lo, parts = committed("level_plan")["local_oscillator"], params.PARTS
    assert lo["source_dBm"] < lo["source_max_dBm"]
    assert lo["source_max_Hz"] >= params.basis("ele_synthesiser_frequency_max_Hz")
    maser = params.basis("maser_frequency_Hz")
    assert tuple(params.basis("ele_circulator_band_Hz")) == parts["circulator"]["band_Hz"]
    for f in (maser, *lo["frequency_Hz"]):
        assert parts["mixer"]["band_Hz"][0] < f < parts["mixer"]["band_Hz"][1]
        assert parts["circulator"]["band_Hz"][0] < f < parts["circulator"]["band_Hz"][1]


def test_friis_and_the_sum_of_levels():
    assert level_plan.added_noise_K([(20.0, 100.0), (0.0, 300.0)]) == pytest.approx(103.0)
    assert level_plan.lossy(3.0103) == (pytest.approx(-3.0103), pytest.approx(290.0, rel=1e-4))
    rows = level_plan.walk(-90.0, [("a", -3.0), ("b", 20.0)])
    assert [row["level_dBm"] for row in rows] == [-93.0, -73.0]


def test_the_leak_of_the_oscillator_must_be_nulled(committed):
    """Without the null the carrier takes more than a tenth of the inversion: a design rule."""
    leak = committed("level_plan")["local_oscillator_leak"]["at_larmor_offset"]
    assert all(row["inversion_lost_fraction"] > 0.1 for row in leak.values())
    assert all(row["carrier_null_for_1_percent_dB"] < 25 for row in leak.values())


def test_the_scripts_write_their_results_where_they_are_told(tmp_path, detect_dir):
    import subprocess
    import sys

    script = detect_dir / "analysis" / "level_plan.py"
    subprocess.run(
        [sys.executable, str(script), "--quick", "--out-dir", str(tmp_path)],
        check=True,
        capture_output=True,
    )
    assert (tmp_path / "level_plan.results.json").read_bytes().count(b"\r") == 0
    shutil.rmtree(tmp_path)
