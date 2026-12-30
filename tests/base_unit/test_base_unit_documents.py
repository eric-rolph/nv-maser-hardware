"""The wiring pages and the request for quotation say what the requirements ask."""

from __future__ import annotations

import re

import pytest
import yaml

from hwcheck import spec


@pytest.fixture(scope="module")
def page(repo):
    return lambda name: (repo / name).read_text(encoding="utf-8")


def test_the_request_for_the_rf_amplifier_has_every_field_of_the_requirement(page, basis, params):
    text = page("docs/sourcing/request_rf-amplifier.md")
    fields = set(re.findall(r"^\| ([A-Z][^|]*?) \|", text, flags=re.MULTILINE))
    assert {
        "Frequency", "Peak power into 50 ohm", "Largest power", "Pulse length", "Duty", "Average power",
        "Output impedance while driven", "Output impedance after the drive ends", "Phase-reversed segment",
        "Start of the pulse", "Blanking", "Noise at the output, gated off", "Gate", "Load", "Supply", "Converters",
    } <= fields  # fmt: skip
    low, high = (f / 1e6 for f in params.pending("ele_rf_frequency_range_Hz"))
    assert f"| Frequency | {low:.1f} to {high:.1f} MHz;" in text
    assert f"| Blanking | {params.pending('ele_rf_blanking_min_dB'):.0f} dB or more" in text
    assert f"| Pulse length | up to {params.pending('ele_rf_pulse_length_max_s') * 1e6:.0f} us" in text
    low, high = params.pending("rf_source_resistance_range_ohm")
    assert f"| Output impedance while driven | between {low:.0f} and {high:.0f} ohm" in text
    held = params.pending("rf_source_stated_time_after_pulse_s") * 1e6
    assert f"| Output impedance after the drive ends | the same, for {held:.0f} us" in text
    assert f"| Duty | up to {params.pending('rf_duty_with_damping_fraction') * 100:.1f} %" in text
    assert f"more than {params.pending('rf_peak_power_max_W'):.0f} W at the coil" in text
    assert f"{params.pending('rf_power_at_amplifier_connector_W'):.0f} W or more at the connector" in text
    assert basis.value("rf_peak_power_min_W") <= 110.0


def test_the_console_is_the_one_the_basis_names(page, basis, lines):
    assert basis.value("rx_console").startswith("Red Pitaya SDRlab 122-16")
    row = next(row for row in lines("console") if row["MPN"] == "IZD0021")
    assert "SDRlab 122-16" in row["Notes"] and "16 bit" in row["Part"] and "two" in row["Part"]
    assert basis.value("rx_adc_bits_count") == 16 and basis.value("rx_adc_channels_count") == 2
    text = page("docs/wiring/console.md")
    assert re.search(r"^\| IN1 .*rx0", text, flags=re.MULTILINE)
    assert re.search(r"^\| IN2 .*rx1", text, flags=re.MULTILINE)


def test_two_means_of_protection_are_named_for_supply_and_data_link(page):
    text = page("docs/wiring/supplies.md")
    table = text.split("## Two means of patient protection, by path", 1)[1].split("##", 1)[0]
    rows = [[c.strip() for c in line.strip("|").split("|")] for line in table.splitlines() if line.startswith("| ")][1:]
    by_path = {row[0]: row[1:] for row in rows}
    mains, link = by_path["mains to the conductors and the braid of the head"], by_path["computer to the console"]
    assert "VPM240-1040" in mains[0] and "two means" in mains[2]
    assert "MED MI 1005" in link[0] and "two means" in link[2]


def test_the_tether_page_names_every_conductor_once(page, repo, params):
    text = page("docs/wiring/tether.md").split("## Conductors", 1)[1].split("## Connectors", 1)[0]
    rows = [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines() if line.startswith("| ")][1:]
    names = [name.strip() for row in rows for name in row[0].split(",")]
    assert len(names) == len(set(names))
    count = {kind: sum(kind == n[0] for n in names) for kind in "XGCPB"}
    assert count["X"] == params.pending("sys_tether_coax_count")
    assert count["G"] == 2 * params.pending("sys_tether_power_pair_count")
    assert count["C"] == params.pending("sys_tether_signal_core_count")
    assert count["P"] == 3 and count["B"] == 1
    doc = yaml.safe_load((repo / "docs/wiring/interfaces.yaml").read_text(encoding="utf-8"))
    conductors = {c["id"] for c in doc["interfaces"]["IF-04"]["conductors"]}
    used = {ident for row in rows for ident in re.findall(r"`([a-z-]+)`", row[1])}
    assert used == conductors


def test_the_interfaces_of_the_base_unit_are_decided(repo):
    doc = yaml.safe_load((repo / "docs/wiring/interfaces.yaml").read_text(encoding="utf-8"))
    for ident in ("IF-04", "IF-05"):
        assert "to be chosen" not in doc["interfaces"][ident]["connector"], ident
        assert "hw-base-unit" in spec.PACKAGES and "hw-base-unit" in doc["interfaces"][ident]["packages"]


def test_a_claim_nobody_read_at_its_source_is_not_in_a_verified_line(lines):
    row = next(row for row in lines("console") if row["MPN"] == "MED MI 1005")
    assert row["Status"] == "verified-page"
    assert "patient" not in row["Part"]
    assert "two means of patient protection" in row["Notes"] and "UNVERIFIED" in row["Notes"]


def test_open_lines_are_counted_in_the_summary(page, lines):
    rows = [row for name in ("console", "gradient-amp", "rf-amplifier", "supplies", "enclosure", "tether") for row in lines(name)]
    unverified = sum(row["Status"] == "unverified" for row in rows)
    counted = int(re.search(r"## Unverified lines \((\d+)\)", page("bom/base-unit/SUMMARY.md")).group(1))
    assert counted >= unverified > 0
