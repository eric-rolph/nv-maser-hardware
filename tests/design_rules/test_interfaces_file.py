"""docs/wiring/interfaces.yaml carries the interfaces of the design basis, and its numbers are the basis's."""

import copy

import pytest
import yaml

from hwcheck import interfaces, spec


@pytest.fixture(scope="module")
def document(repo):
    return yaml.safe_load((repo / interfaces.PATH).read_text(encoding="utf-8"))["interfaces"]


def by_id(entries):
    return {entry["id"]: entry for entry in entries}


def test_twelve_of_twelve_interfaces_are_present_and_no_number_differs(repo):
    report = interfaces.check(repo)
    assert report.problems == []
    assert (report.present, report.expected, report.differ) == (12, 12, 0)
    assert report.numbers >= 50 and report.designations >= 3


def test_the_tether_is_the_one_of_the_basis(document, basis):
    """2.0 m with 3 coaxial lines, 2 pairs and 10 cores (REQ-SYS-005), read from the basis."""
    tether = document["IF-04"]
    conductors, limits = by_id(tether["conductors"]), by_id(tether["limits"])
    assert limits["length"]["value"] == basis["sys_tether_length_m"]
    assert limits["length"]["basis"] == {"key": "sys_tether_length_m"}
    counts = spec.numbers_in(basis["requirements"]["REQ-SYS-005"]["value"])
    # '2.0 m; 3 x RG400; 2 x AWG 18 twisted pair; 10 x AWG 26; +-5 V; ...'
    coax, pairs, cores = counts[1], counts[2], counts[4]
    assert conductors["coax"]["count"]["value"] == coax == len(conductors["coax"]["signals"])
    assert conductors["gradient-pairs"]["count"]["value"] == pairs
    assert len(conductors["gradient-pairs"]["signals"]) == pairs
    assert conductors["cores"]["count"]["value"] == cores
    assert (
        conductors["coax"]["cable"]["designation"] in basis["requirements"]["REQ-SYS-005"]["value"]
    )
    for name in ("coax", "gradient-pairs", "cores", "analogue-supply"):
        entry = conductors[name].get("count") or conductors[name]["voltage"]
        assert entry["basis"]["requirement"] == "REQ-SYS-005"


def test_the_named_limits_are_those_of_the_basis(document, basis):
    """600 V tank rating; 10 A; 8 channels of +-0.25 A and 1 of +-0.6 A."""
    tank = by_id(by_id(document["IF-03"]["conductors"])["tank-terminals"]["limits"])
    assert tank["tank-rating"]["value"] == basis["rf_tank_voltage_rating_min_V"]
    gradient = by_id(by_id(document["IF-04"]["conductors"])["gradient-pairs"]["limits"])
    assert gradient["hardware-limit"]["value"] == basis["grad_current_hardware_limit_A"]
    coils = by_id(document["IF-10"]["conductors"])
    assert coils["shim-channels"]["count"]["value"] == basis["shim_coil_channels_count"]
    assert (
        by_id(coils["shim-channels"]["limits"])["shim-current"]["value"]
        == basis["shim_coil_current_max_A"]
    )
    lock = coils["lock-channel"]
    words = basis["requirements"]["REQ-ELE-001"]["value"]
    assert lock["count"]["basis"]["text"] in words
    assert spec.numbers_in(lock["count"]["basis"]["text"]) == [lock["count"]["value"]]
    current = by_id(lock["limits"])["lock-current"]
    assert current["basis"]["text"] in words
    assert [float(n) for n in spec.numbers_in(current["basis"]["text"])] == [current["value"]]


def quantities(node, where=""):
    """Every {value, unit, basis} node of the document, with its path."""
    if isinstance(node, dict):
        if "value" in node:
            yield where, node
            return
        for key, child in node.items():
            yield from quantities(child, f"{where}.{key}" if where else key)
    elif isinstance(node, list):
        for index, child in enumerate(node):
            yield from quantities(child, f"{where}[{index}]")


def test_changing_any_number_of_the_file_is_found(repo, scratch_copy, document):
    """Each of the numbers is checked: none is decoration."""
    root = scratch_copy("spec")
    target = root / interfaces.PATH
    target.parent.mkdir(parents=True)
    paths = [where for where, _ in quantities(document)]
    assert len(paths) == interfaces.check(repo).numbers
    missed = []
    for position, where in enumerate(paths):
        changed = copy.deepcopy(document)
        node = [n for _, n in quantities(changed)][position]
        value = node["value"]
        # 7 % more: beyond any rounding, and never the number another key holds by chance
        node["value"] = [v * 1.07 for v in value] if isinstance(value, list) else value * 1.07
        target.write_text(
            yaml.safe_dump({"schema_version": 1, "interfaces": changed}, sort_keys=False),
            encoding="utf-8",
            newline="\n",
        )
        report = interfaces.check(root)
        if report.differ != 1:
            missed.append(where)
    assert missed == []


def test_the_file_states_no_number_that_only_the_interface_table_holds(document):
    """What has no key in the machine-readable basis is listed as open, without its value."""
    assert any("tolerance" in line for line in document["IF-02"]["open"])
    assert any("coupling cable" in line for line in document["IF-07"]["open"])
