"""The predictions of hw-maser-detect against the requirements they serve.

Nothing here was measured: a test shows that the design on paper meets the number of the
design basis, that the models agree with a closed form or a second method, and that the
committed results are those of the scripts as they are now.
"""

from detect_support import DETECT, REPO, committed  # isort: skip - it sets the path of the scripts
import math
import re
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
def test_the_committed_results_are_those_of_the_script(module):
    """Full run, same seed: every number within 0.5 %, sampled errors within 5 %.

    None is left out: the errors carry REQ-SHM-004 and the validation of the models. An
    error of a validation is the small difference of two large numbers: 1e-4 is allowed.
    """
    now = rounded(module.run())
    document = committed(module.__name__)
    about = {"script", "nature", "basis_id", "seed", "quick", "versions", "run_time_s"}
    assert set(document) == set(now) | about
    assert document["quick"] is False
    now, then = dict(flat(now)), dict(flat({key: document[key] for key in now}))
    assert set(now) == set(then)
    for path, value in now.items():
        if not isinstance(value, float):
            assert then[path] == value, path
        elif "error" in path or "against_bound" in path:
            assert then[path] == pytest.approx(value, rel=0.05, abs=allowed(path)), path
        else:
            assert then[path] == pytest.approx(value, rel=5e-3, abs=1e-15), path


def allowed(path: str) -> float:
    """Absolute tolerance of a sampled error; none for the width, which REQ-SHM-004 rests on."""
    return 1e-4 if "validation" in path or "against_bound" in path else 0.0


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


def test_the_collection_model_agrees_with_the_closed_form_of_two_discs():
    found = committed("detection_budget")["collection"]
    assert abs(found["validation_error"]) < 0.005
    # and the closed form with a textbook case: equal discs one radius apart
    assert detection_budget.discs_closed_form(1.0, 1.0, 1.0) == pytest.approx(0.381966, abs=1e-6)


def test_the_noise_formula_agrees_with_a_simulated_photon_count():
    found = committed("detection_budget")["validation_lock_in"]
    assert abs(found["error"]) < 0.03


def test_the_light_on_the_detector_is_more_than_the_lock_was_designed_with():
    """10 uW is the collected power behind the noise estimate of the twin's magnet memo."""
    doc = committed("detection_budget")
    assert doc["power_on_detector_W"] == pytest.approx(159e-6, rel=0.02)
    assert doc["discriminator"]["half"]["power_on_detector_W"] > 5 * doc["power_asked_W"]
    assert doc["collection"]["lost_at_detector"] < 0.01
    assert doc["green_leak_on_detector_W"] < 1e-3 * doc["power_on_detector_W"]


def test_the_discriminator_meets_req_lck_003_over_the_band_of_collection(basis):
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


def test_the_line_width_is_resolved_as_req_shm_004_asks():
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


def test_the_precision_model_agrees_with_simulated_echoes():
    for case in committed("probe_precision")["precision"].values():
        assert abs(case["simulated_against_bound"]) < 0.06


def test_the_probe_meets_the_map_noise_of_req_shm_003_within_ten_seconds(basis):
    doc = committed("probe_precision")
    limit = basis.value("shim_map_noise_max_T")
    assert doc["assumed"]["time_per_point_s"] <= 10.0
    assert doc["noise_per_point_with_drift_T"] < limit / 2
    for case in doc["precision"].values():  # also in the worst gradient
        assert case["precision_per_point_T"] < limit / 2


def test_a_map_without_returning_to_the_centre_would_fail():
    """The drift of the magnet is what the procedure has to take out."""
    drift = committed("probe_precision")["drift"]
    assert drift["drift_during_map_T"] > 10 * committed("probe_precision")["limit_T"]
    assert probe_precision.drift(15.0, 125)["left_after_correction_rms_T"] > 5e-7


def test_the_position_budget_is_inside_req_shm_003(basis):
    position = committed("probe_precision")["position"]
    assert position["total_rms_m"] < basis.value("shim_map_position_error_max_m")


def test_the_inductance_agrees_with_the_integral_over_the_wound_wire():
    """Second method: Neumann's integral over the helix, for the coil of the model."""
    p = params.PROBE
    assert probe_precision.coil()["inductance_coil_H"] == pytest.approx(
        probe_precision.neumann([(helix(p["coil_turns"]), p["wire"] / 2, False)]), rel=0.02
    )


def helix(turns: float):
    p = params.PROBE
    radius, steps = (p["capillary_od"] + p["wire"]) / 2, int(96 * turns) + 1
    angle = np.linspace(0, 2 * np.pi * turns, steps)
    z = np.linspace(-p["coil_length"] / 2, p["coil_length"] / 2, steps)
    return np.stack([-radius * np.cos(angle), radius * np.sin(angle), z], axis=1)


def test_coil_leads_and_board_agree_with_one_integral_over_the_whole_path():
    """The coil and its leads do not couple, as the model takes it.

    Half a turn more or less brings the two ends of the winding to opposite sides, as the
    leads are drawn; the mean of both stands for ten turns.
    """
    turns, wire = params.PROBE["coil_turns"], params.PROBE["wire"] / 2
    near, far = ([(x, 0.0, z) for x, z in path] for path in params.lead_paths())
    edge, board = params.board_edge_z(), params.BOARD
    plane, chip = edge + board["plane_from"], edge + board["tank_chips_at"][0]
    side, strip = near[-1][0], 0.2235 * (board["bar_width"] + 0.035)
    whole = []
    for wound in (turns - 0.5, turns + 0.5):
        path = [
            (helix(wound), wire, False),
            (near, wire, False),
            ([near[-1], (side, 0.0, plane)], strip, False),
            ([(s * side, 0.0, z) for s, z in ((1, plane), (1, chip), (-1, chip), (-1, plane))],
             strip, True),
            ([(-side, 0.0, plane), far[-1]], strip, False),
            (far[::-1], wire, False),
        ]  # fmt: skip
        whole.append(probe_precision.neumann(path, image_at_mm=2 * board["thickness"]))
    c = probe_precision.coil()
    parts = c["inductance_coil_H"] + c["inductance_leads_and_board_to_each_chip_H"][0]
    assert parts == pytest.approx(np.mean(whole), rel=0.02)


def test_the_integral_agrees_with_closed_forms():
    """A ring, and two long wires side by side; the image of a wire in a plane."""
    angle = np.linspace(0, 2 * np.pi, 289)
    ring = np.stack([0.8 * np.cos(angle), 0.8 * np.sin(angle), 0 * angle], axis=1)
    closed = probe_precision.MU0 * 0.8e-3 * (math.log(8 * 0.8 / 0.05) - 2)
    assert probe_precision.neumann([(ring, 0.05, False)]) == pytest.approx(closed, rel=5e-3)

    def mutual(distance, length=20.0):  # two parallel wires of the same length, in mm
        return 2e-10 * (
            length * math.asinh(length / distance) - math.hypot(length, distance) + distance
        )

    wires = [
        ([(2.5, 0.0, 0.0), (2.5, 0.0, 20.0)], 0.05, True),
        ([(-2.5, 0.0, 20.0), (-2.5, 0.0, 0.0)], 0.05, True),
    ]
    free = 2 * (mutual(0.05) - mutual(5.0))
    assert probe_precision.neumann(wires) == pytest.approx(free, rel=5e-3)
    over_plane = free - 2 * (mutual(3.2) - mutual(math.hypot(5.0, 3.2)))
    found = probe_precision.neumann(wires, image_at_mm=3.2)
    assert found == pytest.approx(over_plane, rel=5e-3)


def test_the_leads_of_the_model_are_those_of_the_drawn_parts():
    """Board edge from the STEP file of the former, holes and chips from the board file."""
    bd = pytest.importorskip("build123d")
    solid = bd.import_step(DETECT / "probe-former.step").solids()[0]
    # Beside the lead hole the material ends where the slot begins.
    low, high = 6.5, 15.0
    x = (params.PROBE["lead_spacing"] + params.FORMER["lead_hole"]) / 2 + 0.8
    assert solid.is_inside((x, 0, low)) and not solid.is_inside((x, 0, high))
    while high - low > 1e-3:
        middle = (low + high) / 2
        low, high = (middle, high) if solid.is_inside((x, 0, middle)) else (low, middle)
    assert params.board_edge_z() == pytest.approx(low, abs=0.01)

    text = (REPO / "pcb" / "probe-tank" / "probe-tank.kicad_pcb").read_text(encoding="utf-8")
    placed = {}
    for block in text.split("(footprint ")[1:]:
        reference = re.search(r'"Reference"\s+"(\w+)"', block)
        at = re.search(r"\(at ([-\d.]+) ([-\d.]+)", block)
        placed[reference.group(1)] = float(at.group(1))
    edges = [
        float(v)
        for block in re.findall(r"\(gr_(?:line|rect)(?:(?!\(gr_).)*?Edge\.Cuts", text, re.DOTALL)
        for v in re.findall(r"\((?:start|end) ([-\d.]+)", block)
    ]
    front = min(edges)
    assert max(edges) - front == pytest.approx(params.BOARD["length"])
    assert placed["L1"] - front == pytest.approx(params.BOARD["coil_holes_at"], abs=0.01)
    chips = [placed[ref] - front for ref in ("C1", "C2", "C3")]
    assert chips == pytest.approx(params.BOARD["tank_chips_at"], abs=0.01)

    # and the ends of the leads are the ends of the coil and the holes of the board
    near, far = params.lead_paths()
    half = params.PROBE["coil_length"] / 2
    assert (near[0][1], far[0][1]) == (half, -half)
    assert near[-1][1] == far[-1][1] == pytest.approx(low + placed["L1"] - front, abs=0.02)


def test_the_tank_is_tuned_within_one_percent_as_drawn_and_after_the_choice_of_c3():
    """As drawn, and with coil and chips 5 % off, from the chips that are bought."""
    tank, bought = committed("probe_precision")["tank"], probe_precision.TANK["third_chip_choice_F"]
    assert abs(tank["tuned_error"]) < 0.01
    assert tank["tuned_error_after_trim_max"] < 0.01
    assert tank["reflected_power_at_probe_frequency"] < 0.1
    for corner in tank["coil_and_chips_5_percent_off"].values():
        # not at the end of the selection: 5 pF, a tenth of the change, stay in hand
        assert bought[0] + 5e-12 < corner["third_chip_F"] < bought[-1] - 5e-12
        assert abs(corner["tuned_error_after"]) < 0.01
    lines = (REPO / "bom" / "test-equipment" / "micro-probe.csv").read_text(encoding="utf-8")
    assert f"{bought[0] * 1e12:.0f} to {bought[-1] * 1e12:.0f} pF" in lines


def test_ngspice_finds_the_tank_at_the_same_frequency(repo_context, tmp_path):
    """The drawn tank in the circuit simulator, against the model that chose its values."""
    c, tank = probe_precision.coil(), probe_precision.TANK
    to_chip = c["inductance_leads_and_board_to_each_chip_H"]  # stretches between the chips
    netlist = "\n".join(
        [
            "* tank of the micro-probe on a matched line; v(g) is the reflection coefficient",
            "V1 s 0 dc 0 ac 1",
            "R0 s p 50",
            f"CM p c3 {sum(tank['match_F'])}",
            f"C1 c1 0 {tank['tune_F'][0]}",
            f"C2 c2 0 {tank['tune_F'][1]}",
            f"C3 c3 0 {tank['tune_F'][2]}",
            f"CS c1 0 {tank['stray_F']}",
            f"L12 c1 c2 {to_chip[1] - to_chip[0]}",
            f"L23 c2 c3 {to_chip[2] - to_chip[1]}",
            f"LC c1 b {c['inductance_coil_H'] + to_chip[0]}",
            f"RC b 0 {c['resistance_ohm']}",
            "EG g 0 VALUE={2*V(p)-V(s)}",
            "RG g 0 1k",
        ]
    )
    deck = tmp_path / "tank.cir"
    measures = [{"meas": "ac fmin min_at vm(g) from=15Meg to=24Meg", "name": "fmin"}]
    deck.write_text(sim.deck(netlist, ["ac lin 9001 15Meg 24Meg"], measures), encoding="utf-8")
    found = sim.measured(sim.simulate(repo_context, deck), sim.result_name(0))
    assert found == pytest.approx(committed("probe_precision")["tank"]["tuned_Hz"], rel=2e-3)
    assert found == pytest.approx(probe_precision.F0, rel=0.01)


@pytest.fixture
def repo_context(request):
    with Context(REPO) as ctx:
        try:
            ctx.tools.command("ngspice")
        except Exception as exc:  # the gate's own rule: blocked, or failed under --require-tools
            if request.config.getoption("--require-tools"):
                pytest.fail(f"a required tool is missing: {exc}", pytrace=False)
            pytest.skip(str(exc))
        yield ctx


# --- microwave chain --------------------------------------------------------------------


def test_the_input_of_the_maser_stays_below_echo_and_compression():
    """REQ-MSR-008: 10 dB or more below the echo of the imaging protocol."""
    doc = committed("level_plan")
    for station in doc["levels"].values():
        assert station["below_the_echo_dB"] >= doc["backoff_asked_dB"] == 10.0
        assert station["below_compression_dB"] > 6.0


def test_the_image_band_is_counted_in_the_noise_behind_the_maser():
    """Added once more: what enters beside the line, and what is made ahead of the mixer."""
    doc = committed("level_plan")
    one, both = (
        doc[f"noise_behind_the_maser_{name}_K"] for name in ("signal_sideband", "with_image")
    )
    ahead = level_plan.added_noise_K(
        [level_plan.lossy(0.7 + 0.4 + 0.25 + 0.5), level_plan.amplifier("x_lna")]
    )
    assert both - one == pytest.approx(300.0 + ahead, rel=1e-3)
    # behind 20 dB it stays small against the noise the basis expects of the maser
    assert doc["noise_behind_referred_to_the_maser_at_20_dB_K"]["with_image"] < 20.0


def test_the_isolators_keep_the_maser_from_hearing_itself():
    """Without them the reflections of ordinary modules bring the loop next to oscillation."""
    loops = committed("level_plan")["loops_round_the_maser"]
    assert loops["without_isolators"]["sum_dB"] > -3
    assert loops["as_drawn"]["sum_dB"] < -10
    low, high = params.basis("res_external_q_range")
    assert low < min(loops["external_q_to_be_set_for_20_dB"])
    assert high > max(loops["external_q_to_be_set_for_20_dB"])
    # one way by hand: 20 dB of gain, two cables, 3 x circulator, 4 x relay, twice 10 dB
    by_hand = 20 - 2 * 0.7 - 3 * 0.4 - 4 * 0.25 - 2 * 10
    assert loops["without_isolators"]["way_dB"]["2_to_3_to_1_to_2"] == pytest.approx(by_hand)


def test_the_relay_at_p1_is_that_of_req_msr_006():
    relay = params.PARTS["relay"]
    assert relay["loss_low_band_dB"] <= params.basis("msr_relay_insertion_loss_max_dB")
    assert relay["isolation_dB"] >= params.basis("msr_relay_isolation_min_dB")


def test_one_oscillator_drives_both_mixers_within_the_range_of_the_modules():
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


def test_the_leak_of_the_oscillator_must_be_nulled():
    """Without the null the carrier takes more than a tenth of the inversion: a design rule."""
    leak = committed("level_plan")["local_oscillator_leak"]["at_larmor_offset"]
    assert all(row["inversion_lost_fraction"] > 0.1 for row in leak.values())
    assert all(row["carrier_null_for_1_percent_dB"] < 25 for row in leak.values())


def test_the_scripts_write_their_results_where_they_are_told(tmp_path):
    import subprocess
    import sys

    script = DETECT / "analysis" / "level_plan.py"
    subprocess.run(
        [sys.executable, str(script), "--quick", "--out-dir", str(tmp_path)],
        check=True,
        capture_output=True,
    )
    assert (tmp_path / "level_plan.results.json").read_bytes().count(b"\r") == 0
    shutil.rmtree(tmp_path)
