"""Budgets of the base unit and the tether against the design basis, and the converter plan."""

from __future__ import annotations

import pytest


def test_power_from_the_mains(budget, basis):
    power = budget["power"]
    assert power["average_W"]["nominal"] <= basis.value("sys_base_power_avg_max_W")
    assert power["every_supply_at_rated_output_VA"] <= basis.value("sys_base_power_peak_max_W")
    # Reported as change request CR-hw-base-unit-02: the high estimate does not hold.
    assert power["average_W"]["high"] > basis.value("sys_base_power_avg_max_W")


def test_the_transformer_and_the_fuses_carry_every_supply_at_its_rating(budget, lines):
    largest = budget["power"]["every_supply_at_rated_output_VA"]
    assert largest <= 250.0  # VPM240-1040
    fuse = next(row for row in lines("supplies") if row["MPN"] == "0218002.MXP")
    assert "2 A" in fuse["Part"]
    rows = budget["mains"]["by_voltage"]
    assert [row["mains_V"] for row in rows] == [100, 120, 220, 230, 240]
    assert next(row for row in rows if row["mains_V"] == 120)["fuse_A"] == 2.0
    for row in rows:
        assert row["full_load_A"] == pytest.approx(largest / row["mains_V"], abs=0.01)
        # The fuse carries the full load and lets through at most a quarter more than the transformer is rated for.
        assert row["full_load_A"] < 0.95 * row["fuse_A"] and row["fuse_A"] * row["mains_V"] <= 1.25 * 250.0
        assert row["inrush_peak_A"] == pytest.approx(row["mains_V"] * 2**0.5 / 10.0, abs=0.1)


def test_the_supplies_get_a_voltage_they_accept(budget, lines):
    """105 to 125 V at the four supplies, from the lightest load to the full one."""
    bus = budget["mains"]["supply_bus"]
    low, high = bus["accepted_V"]
    assert (low, high) == (105.0, 125.0)
    # Why the bucking transformer is there: without it the bus is too high at nominal mains.
    assert bus["at_120_V_mains"]["without_bucking_normal_load_V"] > high
    assert low < bus["at_120_V_mains"]["full_load_V"] < bus["at_120_V_mains"]["normal_load_V"] < high
    # 114 to 126 V is 5 % about the nominal voltage.
    assert bus["mains_range_V"][0] <= 114.0 and bus["mains_range_V"][1] >= 126.0
    row = next(row for row in lines("supplies") if row["MPN"] == "F-16X")
    assert "6.3 V 3 A" in row["Part"] and budget["power"]["every_supply_at_rated_output_VA"] / 105.0 < 3.0


def test_the_pages_state_the_limits_of_the_supply_bus(budget, repo):
    page = (repo / "docs/wiring/supplies.md").read_text(encoding="utf-8")
    first_power = page.split("## First power", 1)[1]
    assert "105 to 125 V" in first_power and "within 10 %" not in first_power
    low, high = budget["mains"]["supply_bus"]["mains_range_V"]
    assert f"{low:.0f} to {high:.0f} V" in page
    for row in budget["mains"]["by_voltage"]:
        assert f"| {row['mains_V']} V | {row['primary_tap_V']} V | {row['fuse_A']:g} A | {row['full_load_A']:.2f} A | {row['inrush_peak_A']:.1f} A |" in page


def test_the_duties_and_the_normal_current_come_from_the_basis(budgets, params):
    """Numbers of the re-issue are read by their keys, not typed into the generator."""
    duty = params.pending("rf_duty_model_fraction")
    volts = params.RF_RAIL_V * budgets.RF_EFFICIENCY
    in_pulse = params.pending("rf_power_at_amplifier_connector_W") / volts
    low, nominal, high = budgets.load_currents()["rf"]
    assert low == pytest.approx(min(duty) * in_pulse)
    assert nominal == pytest.approx(max(duty) * in_pulse + 0.05)
    source = (budgets.HERE / "generate_budget.py").read_text(encoding="utf-8")
    for literal in ("0.2079", "0.0043", "0.0106", "0.0105"):
        assert literal not in source


def test_no_supply_is_asked_for_more_than_it_gives(budget, budgets):
    for name, row in budget["power"]["per_supply"].items():
        assert row["rail_A"]["high"] <= budgets.SUPPLIES[name][1], name


def test_the_capacitors_carry_the_pulses(budget, params, results):
    pulses = budget["pulses"]
    assert pulses["both_rails_at_once_W"] == pytest.approx(698.0, abs=1.0)
    lowest = params.GRADIENT_RAIL_V - pulses["gradient_rail_sag_at_the_end_of_the_edge_V"]
    assert lowest >= 26.5  # tests/base_unit/test_gradient_amp.py: the edge holds down to here
    assert any(case["supply_V"] == pytest.approx(lowest, abs=0.01) for case in results["cases"])


def test_mass_of_the_tether(budget, params, basis, lines):
    tether = budget["tether"]
    parts = sum(item["value"] for item in tether["items_kg_per_m"].values())
    assert tether["total_kg_per_m"] == pytest.approx(parts, abs=1e-3)
    assert tether["total_kg_per_m"] <= params.pending("sys_tether_mass_per_length_max_kg_per_m")
    # The limit of the first issue cannot be met with the conductors of the same requirement.
    if basis["basis_id"] == "DB-2026-12-29":
        assert tether["total_kg_per_m"] > basis.value("sys_tether_mass_per_length_max_kg_per_m")
    enough = {"RG_400_/U": 3, "M22759/11-18": 4, "M22759/11-26": 13}
    for row in lines("tether"):
        if row["MPN"] in enough:
            metres = float(row["Qty"]) / enough[row["MPN"]]
            assert metres >= basis.value("sys_tether_length_m") + 0.5, row["MPN"]


@pytest.mark.parametrize(
    ("frequency", "station", "expected"),
    [(200e3, 2.4413e6, [2.4e6]), (1.0e6, 2.4413e6, []), (150e3, 2.186e6, [2.1e6, 2.25e6]), (5.0e6, 2.186e6, [])],
)
def test_harmonics_inside_the_keep_out(budgets, frequency, station, expected):
    assert list(budgets.hits(frequency, [station], 100e3).values()) == [expected]


def test_converter_plan(budget, basis):
    plan = budget["converters"]
    assert plan["stations_Hz"] == basis.value("plate_larmor_Hz")
    for unit in plan["list"]:
        inside = [f for found in unit.get("harmonics_inside", {}).values() for f in found]
        if inside and not unit["blanked"]:
            # The one contradiction of the basis: the console it names. It is filed, not hidden.
            assert unit["unit"] == "console board" and "CR-hw-base-unit-01" in unit["verdict"]
        else:
            assert unit["verdict"] in ("met", "open")
    assert sum(unit["verdict"].startswith("NOT MET") for unit in plan["list"]) == 1


def test_supplies_are_linear_and_fed_by_the_medical_transformer(lines):
    rows = {row["MPN"]: row for row in lines("supplies")}
    supplies = [row for row in rows.values() if row["Manufacturer"] == "Acopian"]
    assert len(supplies) == 4
    assert all(row["Part"].startswith("Linear supply") and row["Status"] == "verified-page" for row in supplies)
    assert "UL 60601-1" in rows["VPM240-1040"]["Part"]


def test_pending_numbers_equal_the_basis_once_it_has_them(params, basis, repo):
    """Once a later basis is vendored, a pending number that differs from its key fails here."""
    import yaml

    entries = yaml.safe_load((repo / "cad/base-unit/_pending_basis.yaml").read_text(encoding="utf-8"))
    for key, entry in entries["values"].items():
        assert set(entry) == {"value", "state", "source"} and entry["source"] in entries["sources"]
        if key in basis and basis["basis_id"] != params.FIRST_ISSUE:
            assert basis.value(key) == pytest.approx(entry["value"]), key
