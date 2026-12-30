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
plate_field_on_skin_plane_max_T: 0.229
plate_cube_force_max_N: 106.4
mag_clear_bore_m: 0.0269
emi_operating_band_Hz: [2186000.0, 2936500.0]
sys_tether_mass_per_length_max_kg_per_m: 0.3
plate_gradient_tolerance_fraction: 0.05
requirements:
  REQ-PLT-004:
    parameter: "Skin to magnet face"
    value: "7.0 (cover 0.7, wire centre 1.2)"
    tolerance: "+-0.2"
    unit: "mm"
  REQ-PLT-011:
    parameter: "Retention of the cubes"
    value: "2 x 107 N on any cube; 2 x 86 N sideways on a chain of eight"
    tolerance: "min"
    unit: "N"
  REQ-RES-008:
    parameter: "Supports in the field"
    value: "loss tangent 1e-4 or less; pump phase noise -133 dBc/Hz or less"
    tolerance: "-"
    unit: "-"
  REQ-GRD-004:
    parameter: "Gradient current, hardware limit"
    value: "10"
    tolerance: "max"
    unit: "A"
  REQ-SHM-002:
    parameter: "Shim authority"
    value: "73 or more"
    tolerance: "min"
    unit: "mT/m/A"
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
            {interfaces.PATH: yaml.safe_dump(document() if doc is None else doc, sort_keys=False)}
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
        # an exponent belongs to its number, and a lone minus sign is read
        ("loss tangent 1e-4 or less", ["0.0001"]),
        ("2.5E3 Hz and 4e+2 Hz", ["2.5E+3", "4E+2"]),
        ("phase noise -133 dBc/Hz or less", ["-133"]),
        ("from -5 to 5 (-0.5 each)", ["-5", "5", "-0.5"]),
        # a hyphen in a name or a range is no sign
        ("REQ-SYS-005, 0.01-0.02 mm", ["5", "0.01", "0.02"]),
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
            "IF-04.conductors[1].length_m: 2.0 is a bare number: write it as {value, unit, basis}",
        ),
        (
            ["requirements"],
            ["REQ-SYS-123"],
            "IF-04: the design basis has no requirement REQ-SYS-123",
        ),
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


# --------------------------------------------------------------------------- #
# the unit of a number is checked, not only its value
# --------------------------------------------------------------------------- #


def basis() -> dict:
    return yaml.safe_load(BASIS)


def quantity(value, unit, **tie) -> dict:
    return {"value": value, "unit": unit, "basis": tie}


@pytest.mark.parametrize(
    ("key", "unit"),
    [
        ("sys_tether_length_m", "m"),
        ("sys_tether_mass_per_length_max_kg_per_m", "kg_per_m"),
        ("grad_x_efficiency_min_T_per_m_per_A", "T_per_m_per_A"),
        ("plate_temperature_coefficient_per_K", "per_K"),
        ("seq_gradient_times_echo_spacing_max_T_s_per_m", "T_s_per_m"),
        ("rx_adc_input_noise_max_dBm_per_Hz", "dBm_per_Hz"),
        ("shim_coil_channels_count", "count"),
        ("mag_layer_bars_per_half_stack_count", "count"),
        # pure numbers: no unit token, or one that names a pure number
        ("res_external_q_range", ""),
        ("plate_gradient_tolerance_fraction", ""),
        ("perf_snr_per_root_second_acceptance_min", ""),
        ("emi_noise_with_subject_max_ratio", ""),
    ],
)
def test_the_name_of_a_key_gives_its_unit(key, unit):
    assert spec.unit_of_key(key) == unit


# One written-out example per unit: written value, and the value of a key in SI.
UNIT_EXAMPLES = {
    "1": (850, 850.0),
    "%": (5, 0.05),
    "count": (8, 8),
    "dB": (0.15, 0.15),
    "m": (2.0, 2.0),
    "mm": (12.7, 0.0127),
    "um": (35, 0.000035),
    "mm2": (6.0, 0.000006),
    "mm3": (10, 0.00000001),
    "kg": (1.6, 1.6),
    "g": (5, 0.005),
    "kg/m": (0.3, 0.3),
    "s": (2, 2.0),
    "ms": (8, 0.008),
    "us": (300, 0.0003),
    "min": (1, 60.0),
    "A": (10, 10.0),
    "mA": (10, 0.01),
    "uA": (100, 0.0001),
    "V": (600, 600.0),
    "kV": (4.7, 4700.0),
    "W": (100, 100.0),
    "mW": (5, 0.005),
    "Hz": (50, 50.0),
    "kHz": (1, 1000.0),
    "MHz": (2.94, 2940000.0),
    "GHz": (9.8, 9800000000.0),
    "T": (0.452, 0.452),
    "mT": (229, 0.229),
    "uT": (2.3, 0.0000023),
    "T/m": (1.2, 1.2),
    "K": (5, 5.0),
    "degC": (41, 314.15),
    "K/W": (13, 13.0),
    "ohm": (50, 50.0),
    "F": (1, 1.0),
    "nF": (1, 0.000000001),
    "pF": (286, 0.000000000286),
    "H": (1, 1.0),
    "uH": (0.5, 0.0000005),
    "N": (106.4, 106.4),
    "rad": (0.5, 0.5),
    "deg": (15, 0.2617993878),
    "m3/h": (45, 0.0125),
}


def test_every_unit_has_a_written_out_example():
    assert set(UNIT_EXAMPLES) == set(spec.UNITS)


@pytest.mark.parametrize("unit", sorted(UNIT_EXAMPLES))
def test_a_unit_converts_to_the_si_value_of_its_key(unit):
    written, si_value = UNIT_EXAMPLES[unit]
    si = spec.UNITS[unit].si
    key = f"probe_{si}" if si else "probe_factor"
    assert spec.unit_of_key(key) == si
    assert spec.quantity_problem({key: si_value}, quantity(written, unit, key=key)) is None
    # ten times the value in the same unit is another number
    found = spec.quantity_problem({key: si_value * 10}, quantity(written, unit, key=key))
    assert found is not None and "differs from" in found


@pytest.mark.parametrize(
    ("node", "problem"),
    [
        # the unit of another quantity with the same scale: the value alone cannot tell
        (
            quantity(600, "A", key="rf_tank_voltage_rating_min_V"),
            "600 A: the unit does not fit rf_tank_voltage_rating_min_V, which holds a quantity "
            "in V (write it in V, kV)",
        ),
        (
            quantity(2.0, "kg", key="sys_tether_length_m"),
            "2 kg: the unit does not fit sys_tether_length_m, which holds a quantity in m",
        ),
        (
            quantity(314.15, "V", key="safe_face_temperature_max_K"),
            "the unit does not fit safe_face_temperature_max_K",
        ),
        (
            quantity(8, "1", key="shim_coil_channels_count"),
            "the unit does not fit shim_coil_channels_count, which holds a quantity in count",
        ),
        (
            quantity([850, 23000], "Hz", key="res_external_q_range"),
            "the unit does not fit res_external_q_range, which holds a pure number "
            "(write it in 1, %)",
        ),
        (
            quantity(0.3, "kg", key="sys_tether_mass_per_length_max_kg_per_m"),
            "which holds a quantity in kg_per_m (write it in kg/m)",
        ),
        # words of a requirement: the unit must be the one that follows the number there
        (
            quantity(5, "kV", requirement="REQ-SYS-005", text="+-5 V"),
            "REQ-SYS-005 states this number in V, not in kV",
        ),
        (
            quantity(0.6, "mA", requirement="REQ-ELE-001", text="+-0.6 A"),
            "REQ-ELE-001 states this number in A, not in mA",
        ),
        (
            quantity(0.30, "g", requirement="REQ-SYS-005", text="0.30 kg/m"),
            "REQ-SYS-005 states this number in kg/m, not in g",
        ),
        (
            quantity(3, "V", requirement="REQ-SYS-005", text="3 x RG400"),
            "REQ-SYS-005 states no unit after this number: it is a pure number (1 or count), "
            "not a quantity in V",
        ),
        (
            quantity(5, "count", requirement="REQ-SYS-005", text="+-5 V"),
            "REQ-SYS-005 states this number in V, not in count",
        ),
        # ... also where the words end with the number and the unit follows them
        (
            quantity(0.6, "1", requirement="REQ-ELE-001", text="one of +-0.6"),
            "is not the number in",
        ),
        (
            quantity(0.25, "1", requirement="REQ-ELE-001", text="channels of +-0.25"),
            "REQ-ELE-001 states this number in A, not in 1",
        ),
        # where no unit follows, the unit is the one of the requirement
        (
            quantity(10, "V", requirement="REQ-GRD-004", text="10"),
            "REQ-GRD-004 states this number in A, not in V",
        ),
        (
            quantity(7.0, "count", requirement="REQ-PLT-004", text="7.0"),
            "REQ-PLT-004 states this number in mm, not in count",
        ),
        (
            quantity(73, "1", requirement="REQ-SHM-002", text="73 or more"),
            "REQ-SHM-002 gives its numbers in 'mT/m/A', a unit this check does not know: tie "
            "the number to a key",
        ),
    ],
)
def test_a_number_in_the_unit_of_another_quantity_is_refused(node, problem):
    found = spec.quantity_problem(basis(), node)
    assert found is not None and problem in found, found


@pytest.mark.parametrize(
    "node",
    [
        quantity(600, "V", key="rf_tank_voltage_rating_min_V"),
        quantity(0.6, "kV", key="rf_tank_voltage_rating_min_V"),
        quantity(5, "%", key="plate_gradient_tolerance_fraction"),
        quantity(0.05, "1", key="plate_gradient_tolerance_fraction"),
        quantity(5, "V", requirement="REQ-SYS-005", text="+-5 V"),
        quantity(0.6, "A", requirement="REQ-ELE-001", text="+-0.6 A"),
        quantity(3, "count", requirement="REQ-SYS-005", text="3 x RG400"),
        quantity(18, "1", requirement="REQ-SYS-005", text="AWG 18 twisted pair"),
        quantity(26, "1", requirement="REQ-SYS-005", text="AWG 26"),
        quantity(10, "A", requirement="REQ-GRD-004", text="10"),
        quantity(0.7, "mm", requirement="REQ-PLT-004", text="cover 0.7"),
        quantity(0.0001, "1", requirement="REQ-RES-008", text="loss tangent 1e-4 or less"),
        quantity(-133, "1", requirement="REQ-RES-008", text="-133 dBc/Hz or less"),
    ],
)
def test_a_number_in_a_unit_of_its_quantity_passes(node):
    assert spec.quantity_problem(basis(), node) is None


# --------------------------------------------------------------------------- #
# words are matched as a whole, with sign and exponent
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("node", "problem"),
    [
        (
            quantity(6, "A", requirement="REQ-ELE-001", text="6 A"),
            "'6 A' stands in the text of REQ-ELE-001 only inside a longer number or name",
        ),
        (
            quantity(0.6, "A", requirement="REQ-ELE-001", text="0.6 A"),
            "only inside a longer number or name: give the whole number with its sign",
        ),
        (
            quantity(0, "count", requirement="REQ-SYS-005", text="0 x AWG"),
            "'0 x AWG' stands in the text of REQ-SYS-005 only inside a longer number or name",
        ),
        (
            quantity(30, "kg/m", requirement="REQ-SYS-005", text="30 kg/m"),
            "only inside a longer number or name",
        ),
        (
            quantity(2, "1", requirement="REQ-SYS-005", text="AWG 2"),
            "only inside a longer number or name",
        ),
        (
            quantity(4, "1", requirement="REQ-RES-008", text="loss tangent 1e-4 or less"),
            "4 is not the number in 'loss tangent 1e-4 or less' (REQ-RES-008)",
        ),
        (
            quantity(133, "1", requirement="REQ-RES-008", text="-133 dBc/Hz or less"),
            "133 is not the number in '-133 dBc/Hz or less' (REQ-RES-008)",
        ),
        (
            quantity(133, "1", requirement="REQ-RES-008", text="133 dBc/Hz or less"),
            "only inside a longer number or name",
        ),
    ],
)
def test_words_inside_a_longer_number_or_name_are_no_tie(node, problem):
    found = spec.quantity_problem(basis(), node)
    assert found is not None and problem in found, found


@pytest.mark.parametrize(
    ("name", "tie", "problem"),
    [
        ("RG4", {"requirement": "REQ-SYS-005"}, "'RG4' stands in the text of REQ-SYS-005 only"),
        ("RG40", {"requirement": "REQ-SYS-005"}, "only as part of a longer name"),
        ("AWG 1", {"requirement": "REQ-SYS-005"}, "only as part of a longer name"),
        ("Red Pitaya SDRlab 122", {"key": "rx_console"}, "only as part of a longer name"),
        ("SDRlab 122-1", {"key": "rx_console"}, "only as part of a longer name"),
        ("RG316", {"requirement": "REQ-SYS-005"}, "'RG316' is not in the text of REQ-SYS-005"),
    ],
)
def test_a_designation_is_a_whole_name(name, tie, problem):
    found = spec.designation_problem(basis(), {"designation": name, "basis": tie})
    assert found is not None and problem in found, found
    whole = {"designation": "RG400", "basis": {"requirement": "REQ-SYS-005"}}
    assert spec.designation_problem(basis(), whole) is None
    console = {"designation": "Red Pitaya SDRlab 122-16", "basis": {"key": "rx_console"}}
    assert spec.designation_problem(basis(), console) is None


# --------------------------------------------------------------------------- #
# rounding
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("node", "problem"),
    [
        # two significant digits are not enough for a rounded number
        (quantity(27, "mm", key="mag_clear_bore_m"), "27 mm differs from mag_clear_bore_m"),
        (
            quantity([2.2, 2.9], "MHz", key="emi_operating_band_Hz"),
            "differs from emi_operating_band_Hz",
        ),
        # the value of a limit is not rounded at all
        (
            quantity(0.23, "T", key="plate_field_on_skin_plane_max_T"),
            "0.23 T differs from plate_field_on_skin_plane_max_T = 0.229 T; a limit is written "
            "in full, not rounded",
        ),
        (
            quantity(106, "N", key="plate_cube_force_max_N"),
            "106 N differs from plate_cube_force_max_N = 106.4 N; a limit is written in full",
        ),
        (
            quantity(107, "N", key="plate_cube_force_max_N"),
            "a limit is written in full, not rounded",
        ),
    ],
)
def test_rounding_needs_three_digits_and_a_limit_is_not_rounded(node, problem):
    found = spec.quantity_problem(basis(), node)
    assert found is not None and problem in found, found


@pytest.mark.parametrize(
    "node",
    [
        quantity(26.9, "mm", key="mag_clear_bore_m"),
        quantity([2.19, 2.94], "MHz", key="emi_operating_band_Hz"),
        quantity(229, "mT", key="plate_field_on_skin_plane_max_T"),
        quantity(41, "degC", key="safe_face_temperature_max_K"),
        quantity(106.4, "N", key="plate_cube_force_max_N"),
    ],
)
def test_a_number_as_it_is_or_rounded_to_three_digits_agrees(node):
    assert spec.quantity_problem(basis(), node) is None


# --------------------------------------------------------------------------- #
# the tolerance of a requirement, and a load with its factor
# --------------------------------------------------------------------------- #


def test_a_number_can_be_tied_to_the_tolerance_of_a_requirement():
    tie = {"requirement": "REQ-PLT-004", "field": "tolerance", "text": "+-0.2"}
    assert spec.quantity_problem(basis(), quantity(0.2, "mm", **tie)) is None
    assert "states this number in mm, not in um" in spec.quantity_problem(
        basis(), quantity(0.2, "um", **tie)
    )
    assert "0.3 is not the number in '+-0.2'" in spec.quantity_problem(
        basis(), quantity(0.3, "mm", **tie)
    )
    # without 'field' the words are looked for in the value, where they are not
    assert "'+-0.2' is not in the text of REQ-PLT-004" in spec.quantity_problem(
        basis(), quantity(0.2, "mm", requirement="REQ-PLT-004", text="+-0.2")
    )
    assert "'+-0.5' is not in the text of the tolerance of REQ-PLT-004" in spec.quantity_problem(
        basis(), quantity(0.5, "mm", **{**tie, "text": "+-0.5"})
    )
    assert "'field' must be one of value, tolerance" in spec.quantity_problem(
        basis(), quantity(0.2, "mm", **{**tie, "field": "basis"})
    )


def test_a_load_with_its_factor_is_tied_as_a_product():
    """REQ-PLT-011 asks for twice the load: the file states what must be held."""
    tie = {"requirement": "REQ-PLT-011", "text": "2 x 107 N on any cube", "product": True}
    assert spec.quantity_problem(basis(), quantity(214, "N", **tie)) is None
    assert "107 is not the product of the numbers in '2 x 107 N on any cube'" in (
        spec.quantity_problem(basis(), quantity(107, "N", **tie))
    )
    assert "states this number in N, not in kg" in spec.quantity_problem(
        basis(), quantity(214, "kg", **tie)
    )
    side = {"requirement": "REQ-PLT-011", "text": "2 x 86 N sideways", "product": True}
    assert spec.quantity_problem(basis(), quantity(172, "N", **side)) is None
    # the words of a product are numbers joined by ' x ', and one value
    for words in ("107 N on any cube", "2 x 86 N sideways on a chain of eight"):
        assert "'product' needs one value and words of the form" in spec.quantity_problem(
            basis(), quantity(214, "N", **{**tie, "text": words})
        )
    assert "'product' must be true or false" in spec.quantity_problem(
        basis(), quantity(214, "N", **{**tie, "product": "yes"})
    )


# --------------------------------------------------------------------------- #
# the form of the file
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("path", "value", "problem"),
    [
        (
            ["carries", 0],
            "two transmit pulses",
            "IF-04.carries[0]: 'two transmit pulses' holds the number word 'two', which is "
            "not tied to the design basis",
        ),
        (
            ["connector"],
            "One ground point in the head",
            "IF-04.connector: 'One ground point in the head' holds the number word 'One'",
        ),
        (
            ["limits", 0, "what"],
            "length of the tether in 2 parts",
            "IF-04.limits[0] (length).what: 'length of the tether in 2 parts' holds a number",
        ),
        (
            ["limits", 0, "what"],
            "length of each of the three tethers",
            "IF-04.limits[0] (length).what: 'length of each of the three tethers' holds the "
            "number word 'three'",
        ),
        (["between"], ["head", "head"], "IF-04: 'between' must name the two sides"),
        # conductors
        (
            ["conductors", 1, "id"],
            "coax",
            "IF-04.conductors[1]: the id 'coax' is used twice in this interface",
        ),
        (
            ["conductors", 0, "id"],
            ...,
            "IF-04.conductors[0]: 'id' must be lower-case letters and hyphens",
        ),
        (
            ["conductors", 0, "kind"],
            ...,
            "IF-04.conductors[0]: 'kind' must say what kind of conductor it is",
        ),
        (
            ["conductors", 0, "signals"],
            ...,
            "IF-04.conductors[0]: 'signals' must list what the conductor carries",
        ),
        (
            ["conductors", 0, "signals"],
            [],
            "IF-04.conductors[0]: 'signals' must list what the conductor carries",
        ),
        (
            ["conductors", 0],
            "a coaxial line",
            "IF-04.conductors[0]: a conductor is a mapping with 'id', 'kind' and 'signals'",
        ),
        (
            ["conductors", 0, "shield"],
            "double braid",
            "IF-04.conductors[0].shield: must be a number {value, unit, basis} or a name "
            "{designation, basis}",
        ),
        (
            ["conductors", 0, "limits"],
            "none",
            "IF-04.conductors[0]: 'limits' must be a list",
        ),
        # limits
        (
            ["limits", 1, "id"],
            "length",
            "IF-04.limits[1]: the id 'length' is used twice in this interface",
        ),
        (["limits", 0, "id"], ..., "IF-04.limits[0]: 'id' must be lower-case letters"),
        (["limits", 0, "id"], "length-2", "IF-04.limits[0]: 'id' must be lower-case letters"),
        (["limits", 0, "what"], ..., "IF-04.limits[0]: 'what' must say what the number limits"),
        (
            ["limits", 0],
            "the tether is short",
            "IF-04.limits[0]: a limit is a number, written as {id, what, value, unit, basis}",
        ),
        (
            ["limits", 0],
            {"id": "length", "what": "length of the tether"},
            "IF-04.limits[0]: a limit is a number, written as {id, what, value, unit, basis}",
        ),
    ],
)
def test_the_form_of_the_file_is_held(repo, path, value, problem):
    found = problems(repo(changed(path, value)))
    assert any(problem in line for line in found), found


def test_a_limit_id_is_unique_across_the_conductors_of_an_interface(repo):
    doc = document()
    tether = doc["interfaces"]["IF-04"]
    tether["conductors"][0]["limits"] = [copy.deepcopy(tether["limits"][0])]
    found = problems(repo(doc))
    assert "IF-04.limits[0]: the id 'length' is used twice in this interface" in found


def test_a_key_that_stands_twice_is_refused(make_repo, tmp_path):
    """PyYAML would keep the second block and drop the first without a word."""
    twin = tmp_path / "design_basis.yaml"
    twin.write_text(BASIS, encoding="utf-8", newline="\n")
    text = yaml.safe_dump(document(), sort_keys=False)
    again = yaml.safe_dump({"IF-04": document()["interfaces"]["IF-01"]}, sort_keys=False)
    text += "".join(f"  {line}\n" for line in again.splitlines())
    assert len(yaml.safe_load(text)["interfaces"]) == 12  # the plain loader says nothing
    root = make_repo({interfaces.PATH: text})
    spec.vendor(twin, commit="uncommitted", date="2026-12-29", root=root)
    found = problems(root)
    assert len(found) == 1 and "the key 'IF-04' stands twice in one mapping" in found[0]
    assert spec.load_yaml_unique("a: 1\nb: {c: 1, d: 2}\n") == {"a": 1, "b": {"c": 1, "d": 2}}
    with pytest.raises(yaml.YAMLError, match="the key 'c' stands twice"):
        spec.load_yaml_unique("b: {c: 1, c: 2}\n")


# --------------------------------------------------------------------------- #
# a repository that declares the file required
# --------------------------------------------------------------------------- #

REQUIRED = """\
[project]
name = "scratch"

[tool.hwcheck]
required_files = ["docs/wiring/interfaces.yaml"]
"""


def test_a_required_interface_file_that_is_missing_fails_its_case(
    make_repo, tmp_path, context, capsys, monkeypatch
):
    for variable in ("OPENSCAD", "KICAD_CLI", "PIO", "HWCHECK_ROOT"):
        monkeypatch.delenv(variable, raising=False)
    twin = tmp_path / "design_basis.yaml"
    twin.write_text(BASIS, encoding="utf-8", newline="\n")
    root = make_repo({"pyproject.toml": REQUIRED})
    spec.vendor(twin, commit="uncommitted", date="2026-12-29", root=root)
    case = next(c for c in spec.collect(root) if c.id == "spec::interfaces")
    with pytest.raises(CheckFailed, match="docs/wiring/interfaces.yaml is missing"):
        case.execute(context(root))
    assert cli.main(["spec", "--root", str(root)]) == 1
    assert "FAIL   spec::interfaces" in capsys.readouterr().out


def test_the_declaration_of_required_files_is_read_from_pyproject(make_repo):
    from hwcheck import core

    assert core.required_files(make_repo()) == ()
    root = make_repo({"pyproject.toml": "[project]\nname = 'scratch'\n"})
    assert core.required_files(root) == ()
    root = make_repo({"pyproject.toml": REQUIRED})
    assert core.required_files(root) == ("docs/wiring/interfaces.yaml",)
    root = make_repo({"pyproject.toml": "[tool.hwcheck]\nrequired_files = 'all'\n"})
    with pytest.raises(CheckFailed, match="required_files must be a list of paths"):
        core.required_files(root)
    root = make_repo({"pyproject.toml": "[tool.hwcheck\n"})
    with pytest.raises(CheckFailed, match="pyproject.toml cannot be read"):
        core.required_files(root)


def test_the_action_takes_the_common_arguments_before_or_after_it(repo, capsys, monkeypatch):
    monkeypatch.delenv("HWCHECK_ROOT", raising=False)
    root = repo()
    import json

    for arguments in (
        ["spec", "--root", str(root), "--json", "interfaces"],
        ["spec", "interfaces", "--root", str(root), "--json"],
        ["spec", "--root", str(root), "interfaces", "--json"],
    ):
        assert cli.main(arguments) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is True and payload["counts"]["pass"] == 1
        assert payload["outcomes"][0]["data"]["interfaces"]["IF-04"] == {
            "title": "head and base unit (tether)",
            "numbers": 10,
            "designations": 1,
        }


def test_the_command_checks_the_file_once(repo, capsys, monkeypatch):
    monkeypatch.delenv("HWCHECK_ROOT", raising=False)
    root = repo()
    calls = []
    check = interfaces.check
    monkeypatch.setattr(interfaces, "check", lambda where: calls.append(where) or check(where))
    assert cli.main(["spec", "--root", str(root), "interfaces"]) == 0
    assert len(calls) == 1
    assert (
        "IF-04  head and base unit (tether): 10 numbers, 1 designation" in capsys.readouterr().out
    )
