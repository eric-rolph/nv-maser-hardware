"""The gradient amplifier: the pinned design, its parts list and the simulated channel."""

from __future__ import annotations

import json
import math

import pytest

# The 23 lines of docs/tables/bom_1.2.csv at the pinned commit, by part number.
PUBLISHED = """DAC80504RTER ADS8684IDBTR ADUM4150BRIZ L7805CV L78L12ABD-TR 530102B00150G 115000F00000G
0026013115 0039012040 0039301102 0039012100 0039000047 54602-908LF PWR163S-25-R200FE OPA549T REF5025AIDR
INA149AIDR MC74HC1G04DTT1G UCD1V101MCL6GS T495C226K025ATE275 GRM21BR6YA106ME43L 36-25522-ND 732-12638-ND""".split()
LIMIT_TOLERANCE_A = 0.5  # OPA549 data sheet SBOS093E, largest


@pytest.fixture(scope="module")
def manifest(repo):
    return json.loads((repo / "pcb/gradient-amp/manifest.json").read_text(encoding="utf-8"))


def test_the_pinned_commit_holds_a_fabrication_set_and_a_parts_list(manifest):
    design = next(d for d in manifest["designs"] if d["name"] == "GPA-FHDO")
    assert design["commit"] == "a41dcc6eee76add7220592124cc5ee3170b07bb8"
    paths = {kind: [f["path"] for f in design["files"] if f["kind"] == kind] for kind in
             ("fabrication", "parts list", "schematic", "layout", "licence", "guide")}  # fmt: skip
    gerbers = [p.rsplit("/", 1)[1] for p in paths["fabrication"] if p.endswith(".gbr")]
    assert sorted(g for g in gerbers if g.startswith("copper")) == [
        "copper_bottom_l4.gbr", "copper_inner_l2.gbr", "copper_inner_l3.gbr", "copper_top_l1.gbr"]  # fmt: skip
    assert {"profile.gbr", "soldermask_top.gbr", "soldermask_bottom.gbr"} <= set(gerbers)
    assert any(p.endswith(".xln") for p in paths["fabrication"]), "a drill file"
    assert "docs/tables/bom_1.2.csv" in paths["parts list"]
    assert all(paths.values())
    for row in design["files"]:
        assert len(row["blob"]) == 40 and row["bytes"] > 0


def test_third_party_names_every_pin_of_the_manifest(repo, manifest):
    page = (repo / "third_party/README.md").read_text(encoding="utf-8")
    for design in manifest["designs"]:
        assert design["repository"] in page and design["commit"] in page


def test_a_changed_or_missing_file_is_found(manifest, check_upstream):
    trees = {
        d["name"]: {f["path"]: {"blob": f["blob"], "bytes": f["bytes"]} for f in d["files"]}
        for d in manifest["designs"]
    }
    assert check_upstream.problems(manifest, trees) == []
    tree = trees["GPA-FHDO"]
    changed, missing = "docs/tables/bom_1.2.csv", "GPA PCB files/GPA_dortmund.kicad_pcb"
    tree[changed] = {**tree[changed], "blob": "0" * 40}
    del tree[missing]
    found = check_upstream.problems(manifest, trees)
    assert len(found) == 2 and any(changed in f for f in found) and any(missing in f for f in found)


def test_no_file_of_the_published_design_is_copied_here(repo, manifest):
    here = {p.name for p in (repo / "pcb/gradient-amp").rglob("*") if p.is_file()}
    there = {f["path"].split("/")[-1] for d in manifest["designs"] for f in d["files"]}
    assert here & there <= {"README.md"}


def test_every_line_of_the_published_parts_list_has_a_status(lines):
    rows = {row["MPN"]: row for row in lines("gradient-amp")}
    assert len(PUBLISHED) == 23
    assert set(PUBLISHED) <= set(rows)
    assert all(row["Status"] in ("verified-page", "quotation", "unverified") for row in rows.values())


def test_the_hardware_limit_holds_with_its_tolerance(channel, basis):
    largest = basis.value("grad_current_hardware_limit_A")
    operating = basis.value("grad_current_operating_max_A")
    assert channel.current_limit() + LIMIT_TOLERANCE_A <= largest
    assert channel.current_limit() - LIMIT_TOLERANCE_A >= operating
    # Why the board is changed: as published, pin 8 goes to the negative supply directly.
    assert channel.current_limit(0.0) + LIMIT_TOLERANCE_A > largest
    assert operating < channel.full_scale_current() * 0.98 and channel.full_scale_current() * 1.03 <= largest


def test_the_recorded_cases_meet_the_edge_and_the_margin(results, channel, params, basis):
    rise_us = basis.value("grad_rise_time_max_s") * 1e6
    margin = math.degrees(params.pending("rx_stability_phase_margin_min_rad"))
    assert margin == pytest.approx(45.0)
    ours = [c for c in results["cases"] if c["damping_capacitor_F"] < 0.9e-9]
    published = [c for c in results["cases"] if c["damping_capacitor_F"] == 1e-9]
    assert len(ours) == 8 and len(published) == 4
    for case in ours:
        assert case["time_to_operating_current_us"] <= rise_us
        assert case["phase_margin_deg"] >= margin and case["mirror_phase_margin_deg"] >= margin
        assert case["plateau_A"] >= basis.value("grad_current_operating_max_A")
        peak = case["plateau_A"] * (1 + case["overshoot_percent"] / 100)
        assert peak <= basis.value("grad_current_hardware_limit_A")
    # The published capacitors are too slow for this load, which is why they are changed.
    assert all(case["time_to_operating_current_us"] > rise_us for case in published)


def test_the_load_is_that_of_the_eddy_current_study(results, params):
    for case in results["cases"]:
        axis, copper = case["axis"], 1 + 0.00393 * (case["copper_C"] - 20.0)
        ohms = params.pending(f"grad_{axis}_resistance_ohm") + params.pending("sys_tether_gradient_pair_resistance_ohm")
        assert case["load_ohm"] == pytest.approx(ohms * copper, abs=2e-4)


def test_the_loop_measurement_agrees_with_a_closed_form(ngspice, characterise):
    check = characterise.check_method()
    assert check["crossover_Hz"] == pytest.approx(check["crossover_closed_form_Hz"], rel=2e-3)
    assert check["phase_margin_deg"] == pytest.approx(check["phase_margin_closed_form_deg"], abs=0.1)


def test_the_record_is_what_the_simulation_gives_now(ngspice, characterise, channel, results):
    again = characterise.case("y", 60.0, channel.C_DAMP)
    recorded = next(c for c in results["cases"] if c["axis"] == "y" and c["copper_C"] == 60.0
                    and c["damping_capacitor_F"] == channel.C_DAMP and c["supply_V"] == channel.SUPPLY_V)  # fmt: skip
    for name, value in recorded.items():
        if isinstance(value, float):
            assert again[name] == pytest.approx(value, rel=0.02, abs=0.1), name


def test_the_edge_fails_on_a_lower_rail(ngspice, characterise, channel, basis):
    """The rail of 28 V is needed: at 26 V the more resistive winding misses the edge."""
    rise_us = basis.value("grad_rise_time_max_s") * 1e6
    assert characterise.case("y", 60.0, channel.C_DAMP, 26.5)["time_to_operating_current_us"] <= rise_us
    assert characterise.case("y", 60.0, channel.C_DAMP, 26.0)["time_to_operating_current_us"] > rise_us
