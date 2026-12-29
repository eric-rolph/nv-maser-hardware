"""Interfaces as data: every number of docs/wiring/interfaces.yaml is tied to the design basis."""

import copy

import pytest
import yaml

from hwcheck import cli, interfaces, spec
from hwcheck.core import CheckFailed

BASIS = """\
sys_tether_length_m: 2.0
rf_tank_voltage_rating_min_V: 600.0
safe_face_temperature_max_K: 314.15
diamond_tilt_rad: 0.615472907
res_external_q_range: [850, 23000]
shim_coil_channels_count: 8
therm_stem_m: [0.02, 0.014, 0.034]
rx_console: "Red Pitaya SDRlab 122-16 with MaRCoS"
requirements:
  REQ-SYS-005:
    parameter: "Tether"
    value: "2.0 m; 3 x RG400; 2 x AWG 18 twisted pair; 10 x AWG 26; +-5 V; 0.30 kg/m max"
  REQ-ELE-001:
    parameter: "Shim and lock controller"
    value: "eight linear channels of +-0.25 A and one of +-0.6 A; external Q 850 to 23,000"
"""

TETHER = {
    "title": "head and base unit (tether)",
    "between": ["head", "base-unit"],
    "packages": ["hw-base-safety"],
    "requirements": ["REQ-SYS-005"],
    "carries": ["transmit pulse", "echo after the preamplifier"],
    "connector": "not chosen yet",
    "conductors": [
        {
            "id": "coax",
            "kind": "coaxial line",
            "count": {
                "value": 3,
                "unit": "count",
                "basis": {"requirement": "REQ-SYS-005", "text": "3 x RG400"},
            },
            "cable": {"designation": "RG400", "basis": {"requirement": "REQ-SYS-005"}},
            "signals": ["transmit", "receive", "reference"],
        },
        {
            "id": "supply",
            "kind": "analogue supply",
            "voltage": {
                "value": 5,
                "unit": "V",
                "basis": {"requirement": "REQ-SYS-005", "text": "+-5 V"},
            },
            "signals": ["positive and negative rail"],
        },
    ],
    "limits": [
        {
            "id": "length",
            "what": "length of the tether",
            "value": 2.0,
            "unit": "m",
            "basis": {"key": "sys_tether_length_m"},
        },
        {
            "id": "tank-rating",
            "what": "voltage rating of the tank",
            "value": 600,
            "unit": "V",
            "basis": {"key": "rf_tank_voltage_rating_min_V"},
        },
        {
            "id": "face",
            "what": "face temperature",
            "value": 41,
            "unit": "degC",
            "basis": {"key": "safe_face_temperature_max_K"},
        },
        {
            "id": "tilt",
            "what": "tilt of the plates",
            "value": 35.26,
            "unit": "deg",
            "basis": {"key": "diamond_tilt_rad"},
        },
        {
            "id": "external-q",
            "what": "range of the external Q",
            "value": [850, 23000],
            "unit": "1",
            "basis": {"key": "res_external_q_range"},
        },
        {
            "id": "stem",
            "what": "outside diameter of a heat stem",
            "value": 20,
            "unit": "mm",
            "basis": {"key": "therm_stem_m", "index": 0},
        },
        {
            "id": "lock-channels",
            "what": "lock channels",
            "value": 1,
            "unit": "count",
            "basis": {"requirement": "REQ-ELE-001", "text": "and one of"},
        },
        {
            "id": "q-from-text",
            "what": "external Q as the requirement writes it",
            "value": [850, 23000],
            "unit": "1",
            "basis": {"requirement": "REQ-ELE-001", "text": "external Q 850 to 23,000"},
        },
    ],
}


def document(**changed) -> dict:
    """Twelve interfaces: the tether in full, eleven small ones."""
    doc = {"schema_version": 1, "interfaces": {}}
    for number in range(1, 13):
        ident = f"IF-{number:02d}"
        if number == 4:
            doc["interfaces"][ident] = copy.deepcopy(TETHER)
        else:
            doc["interfaces"][ident] = {
                "title": f"interface {ident}",
                "between": ["head", "base-unit"],
                "packages": ["hw-base-safety"],
                "requirements": ["REQ-SYS-005"],
                "carries": ["a signal"],
                "connector": "none",
                "conductors": [],
                "limits": [],
            }
    doc.update(changed)
    return doc


@pytest.fixture
def repo(make_repo, tmp_path):
    def make(doc: dict | None = None):
        twin = tmp_path / "design_basis.yaml"
        twin.write_text(BASIS, encoding="utf-8", newline="\n")
        root = make_repo(
            {
                interfaces.PATH: yaml.safe_dump(
                    document() if doc is None else doc, sort_keys=False
                )
            }
        )
        spec.vendor(twin, commit="uncommitted", date="2026-12-29", root=root)
        return root

    return make


def problems(root) -> list[str]:
    return interfaces.check(root).problems


def changed(path: list, value) -> dict:
    """The good document with one node replaced."""
    doc = document()
    node = doc["interfaces"]["IF-04"]
    for step in path[:-1]:
        node = node[step]
    if value is ...:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return doc


# --------------------------------------------------------------------------- #
# numbers in a text of the basis
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("3 x RG400", ["3"]),
        ("2 x AWG 18 twisted pair", ["2", "18"]),
        ("+-5 V", ["5"]),
        ("+-0.25 A and one of +-0.6 A", ["0.25", "1", "0.6"]),
        ("external Q 850 to 23,000", ["850", "23000"]),
        ("Sm2Co17 bars on NUCLEO-H753ZI", []),
        ("above 10 mm3", ["10"]),
        ("eight channels, twelve sites", ["8", "12"]),
        ("2.0 m; 0.30 kg/m max", ["2.0", "0.30"]),
    ],
)
def test_the_numbers_of_a_fragment_are_read_as_written(text, numbers):
    assert [str(n) for n in spec.numbers_in(text)] == numbers


# --------------------------------------------------------------------------- #
# the check
# --------------------------------------------------------------------------- #


def test_a_file_whose_numbers_are_those_of_the_basis_passes(repo, context):
    root = repo()
    report = interfaces.check(root)
    assert report.problems == []
    assert (report.present, report.expected) == (12, 12)
    assert (report.numbers, report.designations) == (10, 1)
    case = next(c for c in spec.collect(root) if c.id == "spec::interfaces")
    assert case.execute(context(root)).detail == (
        "12 of 12 interfaces present; 10 numbers and 1 designation checked against the "
        "design basis, 0 differ"
    )


@pytest.mark.parametrize(
    ("path", "value", "problem"),
    [
        # a number that differs from its key
        (
            ["limits", 0, "value"],
            2.5,
            "IF-04.limits[0] (length): 2.5 m differs from sys_tether_length_m = 2 m",
        ),
        (
            ["limits", 1, "value"],
            500,
            "IF-04.limits[1] (tank-rating): 500 V differs from rf_tank_voltage_rating_min_V = 600 V",
        ),
        (
            ["limits", 3, "value"],
            35.4,
            "IF-04.limits[3] (tilt): 35.4 deg differs from diamond_tilt_rad = 35.264 deg",
        ),
        # rounding that loses more than 0.5 % is not agreement
        (
            ["limits", 3, "value"],
            35,
            "IF-04.limits[3] (tilt): 35 deg differs from diamond_tilt_rad = 35.264 deg",
        ),
        (
            ["limits", 2, "value"],
            40,
            "IF-04.limits[2] (face): 40 degC differs from safe_face_temperature_max_K = 41 degC",
        ),
        (
            ["limits", 4, "value"],
            [850, 2300],
            "IF-04.limits[4] (external-q): [850, 2300] 1 differs from res_external_q_range",
        ),
        (
            ["limits", 5, "basis", "index"],
            1,
            "IF-04.limits[5] (stem): 20 mm differs from therm_stem_m[1] = 14 mm",
        ),
        # a number that differs from the text of its requirement
        (
            ["conductors", 0, "count", "value"],
            4,
            "IF-04.conductors[0].count: 4 is not the number in '3 x RG400' (REQ-SYS-005)",
        ),
        (
            ["conductors", 0, "count", "basis", "text"],
            "4 x RG400",
            "IF-04.conductors[0].count: '4 x RG400' is not in the text of REQ-SYS-005",
        ),
        (
            ["conductors", 0, "cable", "designation"],
            "RG316",
            "IF-04.conductors[0].cable: 'RG316' is not in the text of REQ-SYS-005",
        ),
        # a number with no tie to the basis
        (
            ["limits", 0, "basis"],
            ...,
            "IF-04.limits[0] (length): a number needs 'basis': the key of the design basis, "
            "or the requirement and the words that state it",
        ),
        (
            ["limits", 0, "basis"],
            {"key": "sys_tether_length_mm"},
            "IF-04.limits[0] (length): the design basis has no key 'sys_tether_length_mm'",
        ),
        (
            ["limits", 0, "basis"],
            {"requirement": "REQ-SYS-999", "text": "2.0 m"},
            "IF-04.limits[0] (length): the design basis has no requirement REQ-SYS-999",
        ),
        (["limits", 0, "unit"], "furlong", "IF-04.limits[0] (length): unknown unit 'furlong'"),
        (
            ["carries", 0],
            "100 W transmit pulse",
            "IF-04.carries[0]: '100 W transmit pulse' holds a number that is not tied to the "
            "design basis",
        ),
        (
            ["conductors", 0, "signals", 0],
            "transmit at 2.94 MHz",
            "IF-04.conductors[0].signals[0]: 'transmit at 2.94 MHz' holds a number",
        ),
        (
            ["conductors", 1, "length_m"],
            2.0,
            "IF-04.conductors[1].length_m: 2.0 is a bare number: write it as "
            "{value, unit, basis}",
        ),
        (["requirements"], ["REQ-SYS-123"], "IF-04: the design basis has no requirement REQ-SYS-123"),
        (["packages"], [], "IF-04: 'packages' must name at least one package"),
        (["between"], ["head"], "IF-04: 'between' must name the two sides"),
        (["title"], ..., "IF-04: 'title' is missing"),
        (["colour"], "red", "IF-04: unknown keys ['colour']"),
    ],
)
def test_a_number_that_differs_from_the_basis_or_is_not_tied_to_it_fails(
    repo, path, value, problem
):
    found = problems(repo(changed(path, value)))
    assert any(problem in line for line in found), found


def test_text_may_name_interfaces_requirements_tests_ports_and_fields(repo):
    doc = changed(
        ["carries", 0], "port P1 of REQ-SYS-005, see IF-06, T-V7, T-M12 and S24; RX1; B0 and B1"
    )
    assert problems(repo(doc)) == []


@pytest.mark.parametrize("written", [35.26, 35.3, 35.264])
def test_a_number_rounded_to_the_digits_written_agrees(repo, written):
    assert problems(repo(changed(["limits", 3, "value"], written))) == []


def test_a_missing_or_extra_interface_is_counted(repo, context):
    doc = document()
    del doc["interfaces"]["IF-07"]
    doc["interfaces"]["IF-13"] = copy.deepcopy(doc["interfaces"]["IF-01"])
    root = repo(doc)
    report = interfaces.check(root)
    assert (report.present, report.expected) == (11, 12)
    assert "IF-07 is missing" in report.problems
    assert "IF-13 is not an interface of the design basis (IF-01 to IF-12)" in report.problems
    case = next(c for c in spec.collect(root) if c.id == "spec::interfaces")
    with pytest.raises(CheckFailed, match="11 of 12 interfaces present"):
        case.execute(context(root))


def test_the_case_counts_the_numbers_that_differ(repo, context):
    doc = changed(["limits", 0, "value"], 2.5)
    doc["interfaces"]["IF-04"]["limits"][1]["value"] = 500
    root = repo(doc)
    case = next(c for c in spec.collect(root) if c.id == "spec::interfaces")
    with pytest.raises(CheckFailed) as failure:
        case.execute(context(root))
    assert str(failure.value).startswith(
        "12 of 12 interfaces present; 10 numbers and 1 designation checked against the "
        "design basis, 2 differ"
    )


def test_a_repository_without_the_file_has_no_case_and_the_command_says_so(
    make_repo, tmp_path, capsys, monkeypatch
):
    monkeypatch.delenv("HWCHECK_ROOT", raising=False)
    twin = tmp_path / "design_basis.yaml"
    twin.write_text(BASIS, encoding="utf-8", newline="\n")
    root = make_repo()
    spec.vendor(twin, commit="uncommitted", date="2026-12-29", root=root)
    assert [c.id for c in spec.collect(root)] == [
        "spec::vendored-copy",
        "spec::loads",
        "spec::design-basis",
    ]
    assert cli.main(["spec", "--root", str(root), "interfaces"]) == 1
    assert "docs/wiring/interfaces.yaml is missing" in capsys.readouterr().out


def test_the_command_reports_the_interfaces_and_exits_zero(repo, capsys, monkeypatch):
    monkeypatch.delenv("HWCHECK_ROOT", raising=False)
    root = repo()
    assert cli.main(["spec", "--root", str(root), "interfaces"]) == 0
    out = capsys.readouterr().out
    assert "PASS   spec::interfaces" in out
    assert "12 of 12 interfaces present" in out and "0 differ" in out
    assert "IF-04  head and base unit (tether): 10 numbers, 1 designation" in out

    root = repo(changed(["limits", 0, "value"], 2.5))
    assert cli.main(["spec", "--root", str(root), "interfaces"]) == 1
    assert "differs from sys_tether_length_m = 2 m" in capsys.readouterr().out


def test_a_file_that_is_not_yaml_or_not_a_mapping_fails(make_repo, tmp_path):
    twin = tmp_path / "design_basis.yaml"
    twin.write_text(BASIS, encoding="utf-8", newline="\n")
    for content, problem in (
        ("- a list\n", "must be a mapping with 'schema_version: 1' and 'interfaces'"),
        ("interfaces: [unclosed\n", "not valid YAML"),
        ("schema_version: 2\ninterfaces: {}\n", "must be a mapping with 'schema_version: 1'"),
    ):
        root = make_repo({interfaces.PATH: content})
        spec.vendor(twin, commit="uncommitted", date="2026-12-29", root=root)
        assert any(problem in line for line in problems(root)), problem
