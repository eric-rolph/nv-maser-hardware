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


# What every interface holds: its conductors, then its limits (those of its
# conductors included). A limit that is deleted, or a block that a merge
# replaced, shows here; who adds an entry adds its name.
CONTENT = {
    "IF-01": (
        ["ground-contact"],
        [
            "body-rf-current",
            "contact-impedance",
            "cover",
            "face-temperature",
            "face-temperature-never",
            "face-trip",
            "insulation-means",
            "insulation-test",
            "insulation-test-duration",
            "leakage-normal",
            "leakage-single-fault",
            "screen-ground-points",
            "static-field",
        ],
    ),
    "IF-02": (
        [],
        [
            "cassette-outline",
            "chain-retention",
            "chain-side-force",
            "cube-force",
            "cube-retention",
            "cubes-along-field",
            "face-to-skin",
            "face-to-skin-tolerance",
            "shorter-cassettes",
        ],
    ),
    "IF-03": (["tank-terminals"], ["coil-current", "front-end-loss", "tank-rating"]),
    "IF-04": (
        ["analogue-supply", "coax", "cores", "gradient-pairs"],
        [
            "band",
            "driver-voltage",
            "ferrite-keep-out",
            "hardware-limit",
            "length",
            "mass-per-length",
            "operating-current",
            "transmit-peak-power",
            "transmit-source-impedance",
        ],
    ),
    "IF-05": (["console-link"], ["means-of-protection"]),
    "IF-06": (
        ["bench-port", "clock-and-timing"],
        ["bench-port-impedance", "keep-out", "relay-isolation", "relay-loss", "tether-reach"],
    ),
    "IF-07": (
        [],
        [
            "air-to-shim-cubes",
            "air-to-shim-cubes-at-tilt",
            "beam",
            "clear-bore",
            "free-cylinder",
            "heat-stem",
            "resonator-envelope",
        ],
    ),
    "IF-08": ([], ["bond-area", "bond-thickness", "plates", "rod-end-angle"]),
    "IF-09": ([], ["beam-diameter", "beams", "hole-diameter", "polarisation-angle"]),
    "IF-10": (
        ["interlock-report", "lock-channel", "shim-channels"],
        ["lock-coil-resistance", "lock-current", "shim-current", "switches-per-cover"],
    ),
    "IF-11": (
        ["microwave-port"],
        ["circulator-band", "external-q", "frequency", "microwave-port-impedance"],
    ),
    "IF-12": ([], []),
}
# Numbers and designations per interface: the limits above, and the counts,
# gauges, voltages and names that the conductors carry.
COUNTS = {
    "IF-01": (13, 0),
    "IF-02": (9, 0),
    "IF-03": (3, 0),
    "IF-04": (15, 1),
    "IF-05": (1, 1),
    "IF-06": (5, 0),
    "IF-07": (7, 0),
    "IF-08": (4, 0),
    "IF-09": (4, 0),
    "IF-10": (6, 1),
    "IF-11": (4, 0),
    "IF-12": (0, 0),
}


def test_twelve_of_twelve_interfaces_are_present_and_no_number_differs(repo):
    report = interfaces.check(repo)
    assert report.problems == []
    assert (report.present, report.expected, report.differ) == (12, 12, 0)
    counts = {ident: (numbers, names) for ident, (_, numbers, names) in report.interfaces.items()}
    assert counts == COUNTS
    assert (report.numbers, report.designations) == (71, 3)


def test_every_interface_holds_its_conductors_and_limits(document):
    """Nothing is checked in a limit that is no longer there: the content is pinned."""
    found = {}
    for ident, entry in document.items():
        limits = [item["id"] for item in entry["limits"]]
        for conductor in entry["conductors"]:
            limits += [item["id"] for item in conductor.get("limits", [])]
        found[ident] = (sorted(c["id"] for c in entry["conductors"]), sorted(limits))
    assert found == CONTENT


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


def test_changing_the_unit_of_any_number_is_found(repo, document, basis):
    """Each number is held to its unit: 600 V is not 600 A, and 0.6 A is not 0.6 mA.

    Every number is tried in every other unit that the check knows. One change
    is not a change: a count that is tied to words may be written as 'count'
    or as '1', because the words give no unit to tell the two apart.
    """
    assert interfaces.check(repo).differ == 0
    tried, missed = 0, []
    for where, node in quantities(document):
        for unit in spec.UNITS:
            pure = {unit, node["unit"]} == {"1", "count"} and "requirement" in node["basis"]
            if unit == node["unit"] or pure:
                continue
            tried += 1
            if spec.quantity_problem(basis, {**node, "unit": unit}) is None:
                missed.append(f"{where}: {node['value']} {node['unit']} -> {unit}")
    assert missed == []
    assert tried > 40 * interfaces.check(repo).numbers


def test_what_only_the_interface_table_holds_is_open_and_the_rest_is_tied(document, basis):
    """A number with no key and no requirement in the machine-readable basis is not repeated."""
    assert any("coupling cable" in line for line in document["IF-07"]["open"])
    assert any(
        "ground points" in line and "receive line" in line for line in document["IF-04"]["open"]
    )
    # The tolerance of the face distance is in the basis, as the tolerance of its requirement.
    tolerance = by_id(document["IF-02"]["limits"])["face-to-skin-tolerance"]
    assert tolerance["basis"] == {
        "requirement": "REQ-PLT-004",
        "field": "tolerance",
        "text": basis["requirements"]["REQ-PLT-004"]["tolerance"],
    }
    assert (tolerance["value"], tolerance["unit"]) == (
        0.2,
        basis["requirements"]["REQ-PLT-004"]["unit"],
    )
    # Numbers that the basis states in words are tied to those words.
    source = by_id(by_id(document["IF-04"]["conductors"])["coax"]["limits"])
    assert source["transmit-source-impedance"]["basis"] == {"key": "rf_source_resistance_range_ohm"}
    assert source["transmit-source-impedance"]["value"] == basis["rf_source_resistance_range_ohm"]
    assert by_id(document["IF-05"]["limits"])["means-of-protection"]["value"] == 2
    skin = by_id(document["IF-01"]["limits"])
    assert (
        skin["insulation-test-duration"]["value"],
        skin["insulation-test-duration"]["unit"],
    ) == (
        1,
        "min",
    )
    assert skin["insulation-means"]["value"] == 2 and skin["screen-ground-points"]["value"] == 1


def limit(document, interface, ident):
    entry = document[interface]
    pool = list(entry["limits"])
    for conductor in entry["conductors"]:
        pool += conductor.get("limits", [])
    return by_id(pool)[ident]["value"]


def test_the_interface_numbers_fit_the_geometry_of_the_basis(document, basis):
    """Numbers that the basis states twice, once as a key and once as a consequence, agree.

    These are sums and differences of keys of the design basis, compared with
    what an interface states in words of a requirement. A re-issued basis in
    which they no longer agree is inconsistent in itself.
    """
    mm = 1000.0
    # IF-02: the cassette is the cubes on their pitch, less the one joint that is not there.
    along = (
        basis["plate_cubes_along_b0_count"] * basis["plate_pitch_m"]
        - basis["plate_joint_nominal_m"]
    )
    assert limit(document, "IF-02", "cassette-outline")[0] == pytest.approx(along * mm, abs=0.005)
    assert basis["plate_pitch_m"] == pytest.approx(
        basis["plate_cube_edge_m"] + basis["plate_joint_nominal_m"], abs=1e-9
    )
    # IF-07: air between the resonator module and the inner face of the shim cubes.
    air = (
        basis["shim_tray_radius_m"]
        - basis["shim_cube_edge_m"] / 2
        - basis["res_module_envelope_m"][0] / 2
    )
    assert limit(document, "IF-07", "air-to-shim-cubes") == pytest.approx(air * mm, abs=0.05)
    # ... and the module, its free cylinder and the bore nest in that order. The
    # free cylinder that the basis asks for is the whole space between the
    # cubes: equal is allowed, and nothing is left for a tolerance.
    between_the_cubes = 2 * basis["shim_tray_radius_m"] - basis["shim_cube_edge_m"]
    assert basis["res_module_envelope_m"][0] < basis["res_free_cylinder_in_magnet_min_m"]
    assert basis["res_free_cylinder_in_magnet_min_m"] <= between_the_cubes + 1e-9
    assert between_the_cubes < basis["mag_clear_bore_m"]
    # IF-09: the beam passes the hole of the end plate.
    assert limit(document, "IF-09", "beam-diameter") < limit(document, "IF-09", "hole-diameter")
    # IF-10: the lock channel can drive the coil over its range, within its power.
    needed = basis["lock_coil_range_T"] / basis["lock_coil_T_per_A"]
    assert needed <= limit(document, "IF-10", "lock-current")
    assert needed**2 * basis["lock_coil_resistance_ohm"] <= 1.0  # REQ-LCK-001: 1 W or less
    # IF-04: the hardware limit lies above the operating current, the tank rating above the model.
    assert limit(document, "IF-04", "operating-current") < limit(
        document, "IF-04", "hardware-limit"
    )
    assert max(basis["rf_tank_voltage_model_V"]) < limit(document, "IF-03", "tank-rating")
    assert max(basis["rf_coil_peak_current_model_A"]) <= limit(document, "IF-03", "coil-current")
    assert max(basis["rf_peak_power_model_W"]) <= limit(document, "IF-04", "transmit-peak-power")
    # IF-01: the stack behind the skin is in order: cover, wire, shield, gradient board, magnet.
    wire_front = basis["coil_wire_centre_to_skin_m"] - basis["coil_wire_diameter_m"] / 2
    shield = basis["coil_wire_centre_to_skin_m"] + basis["rf_shield_behind_coil_m"]
    clearance = wire_front - limit(document, "IF-01", "cover") / mm
    assert clearance >= -1e-9, (
        f"the cover reaches {-clearance * mm:.3f} mm into the coil wire: the stack of the "
        "design basis no longer fits"
    )
    # As issued, the basis leaves exactly no room between wire and cover, where
    # it places the electrostatic screen (REQ-RFC-016): reported as a basis
    # change request. This holds the stack in order; it does not say that the
    # screen fits. A re-issued basis that gives the screen a thickness is to be
    # checked here for a clearance of at least that thickness.
    assert shield < basis["grad_board_behind_skin_m"] < basis["plate_face_to_skin_m"]
    assert limit(document, "IF-02", "face-to-skin") == pytest.approx(
        basis["plate_face_to_skin_m"] * mm, abs=0.05
    )


def test_the_retention_of_the_cubes_carries_the_factor_of_the_requirement(document, basis):
    """REQ-PLT-011: a bond holds twice the largest force, on a cube and on a chain."""
    limits = by_id(document["IF-02"]["limits"])
    factor = basis["plate_retention_safety_factor"]
    assert factor == 2
    for load, retention, key, held in (
        ("cube-force", "cube-retention", "plate_cube_force_max_N", "plate_cube_retention_min_N"),
        (
            "chain-side-force",
            "chain-retention",
            "plate_chain_side_force_max_N",
            "plate_chain_retention_min_N",
        ),
    ):
        assert limits[load]["basis"] == {"key": key}
        assert limits[load]["value"] == basis[key]
        assert limits[retention]["basis"] == {"key": held}
        assert held in basis["requirements"]["REQ-PLT-011"]["keys"]
        assert limits[retention]["unit"] == limits[load]["unit"] == "N"
        # what must be held is not below the factor times the load of the model
        assert limits[retention]["value"] >= factor * basis[key]
        assert limits[retention]["value"] <= factor * basis[key] * 1.02
        # the load is not worded as what must be held
        assert "must hold" not in limits[load]["what"]
    assert "by bonding, not by the tray wall" in document["IF-02"]["connector"]
    assert "by bonding, not by the tray wall" in basis["requirements"]["REQ-PLT-011"]["value"]
