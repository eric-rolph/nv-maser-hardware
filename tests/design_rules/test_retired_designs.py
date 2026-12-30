"""What the design basis retired or keeps out of a unit is not in any design file or parts list.

REQ-ELE-004: the signal-chain board, the PCB coil, the Hall array, the
varactor up-converter in the imaging path and the Hall control loop are
retired. REQ-SHM-007 and REQ-ELE-001: no Hall sensor in the homogeneity loop.
REQ-SYS-004: no laser, switching converter, fan, RG316 cable, or steel or
ferrite body above the volume limit in the head.
"""

import re

import pytest

from hwcheck import bom
from hwcheck.core import CheckFailed

HEADER = ",".join(bom.RULE_COLUMNS) + "\n"
TAIL = ",1,Example Shop,1.00,USD,2026-12-29,unverified,"

# Folders of design files, and what must not be named in them. Prose (*.md)
# may say that a thing is retired; a design file may not use it.
DESIGN_FOLDERS = ("cad/", "pcb/", "firmware/", "software/")
IMAGING_PATH = (
    "pcb/head-frontend/",
    "pcb/tank-card/",
    "pcb/gradient-board/",
    "pcb/e-screen/",
    "pcb/base-safety/",
    "pcb/base-gain/",
    "software/console/",
)
# 'hall' as a word of its own, also inside a name such as read_hall_array.
HALL = re.compile(r"(?i)(?<![a-z])hall(?![a-z])|MLX903\d\d|DRV50\d\d")
CONVERTER = re.compile(
    r"(?i)(up|down)[- ]?conver|frequency[- ]conver|varactor|\bmixers?\b|parametric"
)
RETIRED_NAMES = re.compile(
    r"(?i)signal[-_ ]chain|shimming[-_ ]controller|rf[-_]coil[-_ ]?(pcb|board)"
)


def design_files(texts, folders):
    return {
        name: text
        for name, text in texts.items()
        if name.startswith(folders) and not name.endswith(".md")
    }


def hits(files, pattern):
    return sorted(
        f"{name}:{number}: {match.group(0)}"
        for name, text in files.items()
        for number, line in enumerate(text.splitlines(), start=1)
        for match in pattern.finditer(line)
    )


# --------------------------------------------------------------------------- #
# design files
# --------------------------------------------------------------------------- #


def test_the_retired_boards_and_their_firmware_are_gone(repo, tracked):
    """REQ-ELE-004: no signal-chain board, no PCB coil, no Hall controller."""
    for folder in ("pcb/signal-chain", "pcb/rf-coil", "pcb/shimming-controller"):
        assert not (repo / folder).exists(), folder
        assert not [name for name in tracked if name.startswith(folder + "/")]
    assert not (repo / "firmware/shimming-controller").exists()
    assert hits(design_files_of(repo, tracked), RETIRED_NAMES) == []


def design_files_of(repo, tracked):
    found = {}
    for name in tracked:
        if name.startswith(DESIGN_FOLDERS) and not name.endswith(".md"):
            found[name] = (repo / name).read_text(encoding="utf-8", errors="replace")
    return found


def test_no_design_file_uses_a_hall_sensor(texts):
    """REQ-SHM-007, REQ-ELE-001: 0 Hall parts in boards, firmware, drawings and console."""
    assert hits(design_files(texts, DESIGN_FOLDERS), HALL) == []


def test_no_design_file_of_the_imaging_path_converts_frequency(texts):
    """REQ-ELE-004, REQ-SYS-001: no up-converter between coil and console."""
    assert hits(design_files(texts, IMAGING_PATH), CONVERTER) == []


def test_the_scan_of_design_files_finds_what_it_looks_for():
    files = {
        "firmware/maser-controller/src/main.cpp": "#include <MLX90393.h>\nread_hall_array();\n",
        "pcb/base-gain/generate_schematic.py": "mixer = Part('RF', 'ADE-1')  # up-converter\n",
        "pcb/base-gain/README.md": "No mixer is on this board.\n",
        "pcb/head-frontend/notes.txt": "Down-converter to base band; frequency converter module\n",
        "firmware/maser-controller/src/field.cpp": "// DRV5055 on the tray\n",
    }
    assert hits(design_files(files, DESIGN_FOLDERS), HALL) == [
        "firmware/maser-controller/src/field.cpp:1: DRV5055",
        "firmware/maser-controller/src/main.cpp:1: MLX90393",
        "firmware/maser-controller/src/main.cpp:2: hall",
    ]
    assert hits(design_files(files, IMAGING_PATH), CONVERTER) == [
        "pcb/base-gain/generate_schematic.py:1: mixer",
        "pcb/base-gain/generate_schematic.py:1: up-conver",
        "pcb/head-frontend/notes.txt:1: Down-conver",
        "pcb/head-frontend/notes.txt:1: frequency conver",
    ]


# --------------------------------------------------------------------------- #
# parts lists
# --------------------------------------------------------------------------- #


def rules_of(repo):
    rules = bom.load_rules(repo)
    assert rules is not None, "bom/RULES.yaml is missing"
    return rules


def test_every_item_that_the_basis_keeps_out_of_the_head_has_a_rule(repo, basis):
    """REQ-SYS-004 as the design basis words it today, item by item."""
    items = [item.strip() for item in basis["requirements"]["REQ-SYS-004"]["value"].split(",")]
    assert len(items) >= 5
    import yaml

    doc = yaml.safe_load((repo / bom.RULES_PATH).read_text(encoding="utf-8"))
    head_rules = [
        rule
        for rule in doc["forbidden"]
        if "head" in rule["units"] and rule["states"]["basis"]["requirement"] == "REQ-SYS-004"
    ]
    for item in items:
        covering = [rule["id"] for rule in head_rules if rule["states"]["designation"] in item]
        assert len(covering) == 1, f"'{item}' of REQ-SYS-004 needs exactly one rule, has {covering}"


def test_the_volume_limit_of_a_magnetic_body_is_the_one_of_the_basis(repo, basis):
    rules = rules_of(repo)
    limit = next(rule.max_volume_mm3 for rule in rules.forbidden if rule.id == "magnetic-body")
    written = re.search(r"above (\d+) mm3", basis["requirements"]["REQ-SYS-004"]["value"])
    assert limit == int(written.group(1))


def test_a_hall_sensor_is_kept_out_of_every_unit_and_a_converter_out_of_the_imaging_path(repo):
    rules = {rule.id: rule for rule in rules_of(repo).forbidden}
    assert set(rules["hall-sensor"].units) == {"head", "base-unit", "maser-module"}
    assert set(rules["frequency-converter"].units) == {"head", "base-unit"}
    assert set(rules["printed-rf-coil"].units) == {"head"}
    assert rules["hall-sensor"].requirement == "REQ-ELE-001"
    assert rules["frequency-converter"].requirement == "REQ-ELE-004"


def test_no_parts_list_of_this_repository_holds_a_forbidden_part(repo):
    """0 forbidden parts in bom/head (REQ-SYS-004), 0 Hall parts, 0 retired electronics."""
    rules = rules_of(repo)
    found = []
    for path in bom.files(repo):
        unit = bom.unit_of(repo, path, rules)
        found += [
            f"{path.relative_to(repo).as_posix()}:{finding['line']}: {finding['message']}"
            for finding in bom.lint(path, rules, unit)
            if finding["message"].startswith("REQ-")
        ]
    assert found == []


def lint_line(root, unit, line):
    path = root / "bom" / unit / "list.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER + line + "\n", encoding="utf-8", newline="\n")
    rules = bom.load_rules(root)
    return [f["message"] for f in bom.lint(path, rules, bom.unit_of(root, path, rules))]


@pytest.mark.parametrize(
    ("unit", "line", "requirement"),
    [
        ("head", "Laser diode module 520 nm,Example,LD-1" + TAIL, "REQ-SYS-004"),
        ("head", "DC-DC converter 5 V,Example,DC-1" + TAIL, "REQ-SYS-004"),
        ("head", "Buck regulator,Example,BK-1" + TAIL, "REQ-SYS-004"),
        ("head", "Axial fan 30 mm,Example,FAN-1" + TAIL, "REQ-SYS-004"),
        ("head", "Coax jumper RG316,Example,J-1" + TAIL, "REQ-SYS-004"),
        ("head", "Screw M3 x 8 steel,Example,S-1" + TAIL, "REQ-SYS-004"),
        ("head", "Ferrite bead,Example,FB-1" + TAIL, "REQ-SYS-004"),
        (
            "head",
            "Dowel pin,Example,D-1" + TAIL + "stainless; magnetic volume 25 mm3",
            "REQ-SYS-004",
        ),
        ("head", "Field sensor,Melexis,MLX90393SLW" + TAIL, "REQ-ELE-001"),
        ("maser-module", "Hall sensor array board,Example,H-16" + TAIL, "REQ-ELE-001"),
        ("base-unit", "Hall probe,Example,HP-1" + TAIL, "REQ-ELE-001"),
        ("head", "Varactor diode,Example,V-1" + TAIL, "REQ-ELE-004"),
        # names of the same things that the first rules let pass
        ("head", "Frequency converter module,Example,FC-1" + TAIL, "REQ-ELE-004"),
        ("base-unit", "Down-converter to base band,Example,DC-9" + TAIL, "REQ-ELE-004"),
        ("head", "DCDC converter 5 V,Example,DC-2" + TAIL, "REQ-SYS-004"),
        ("head", "Step-down regulator 3.3 V,Example,SD-1" + TAIL, "REQ-SYS-004"),
        ("head", "Coax jumper RG174,Example,J-2" + TAIL, "REQ-SYS-004"),
        ("head", "Coax jumper RG-178,Example,J-3" + TAIL, "REQ-SYS-004"),
        ("head", "Field sensor,Example,DRV5055A1" + TAIL, "REQ-ELE-001"),
        ("base-unit", "Double-balanced mixer,Example,M-1" + TAIL, "REQ-ELE-004"),
        ("head", "PCB coil 6 turns,Custom,COIL-1" + TAIL, "REQ-ELE-004"),
    ],
)
def test_the_rules_of_this_repository_find_each_forbidden_part(
    scratch_copy, unit, line, requirement
):
    root = scratch_copy("spec", "bom/RULES.yaml")
    found = [message for message in lint_line(root, unit, line) if message.startswith("REQ-")]
    assert len(found) == 1 and found[0].startswith(requirement + ":"), found


@pytest.mark.parametrize(
    ("unit", "line"),
    [
        (
            "head",
            "Switching diode pair,Example,BAV-1" + TAIL + "crossed diodes of the passive switch",
        ),
        ("head", "Window sheet (laser-cut laminate),Custom,WIN-1" + TAIL),
        ("head", "Screw M3 x 8 brass,Example,S-2" + TAIL),
        ("head", "Coax RG400,Example,C-400" + TAIL),
        ("head", "Gradient board (two-layer board),Custom,GB-1" + TAIL),
        ("head", "Spring contact,Example,SC-1" + TAIL + "steel; magnetic volume 3.5 mm3"),
        # the research path of the maser module is built from these
        ("maser-module", "Mixer,Example,MX-1" + TAIL),
        ("maser-module", "Laser head 520 nm,Example,LH-1" + TAIL),
        ("maser-module", "Fan 60 mm,Example,FAN-2" + TAIL),
        # a field probe for the assembly of the magnets is test equipment, and
        # so is the monitor outside the module that REQ-SHM-007 allows
        ("test-equipment", "Hall probe with meter,Example,HP-2" + TAIL),
        ("test-equipment", "Hall monitor outside the maser module,Example,HM-1" + TAIL),
        # a heat sink that needs no fan
        ("head", "Fan-less heat sink,Example,HS-1" + TAIL),
        ("head", "Heat sink (fan-less),Example,HS-2" + TAIL),
    ],
)
def test_the_rules_of_this_repository_leave_what_is_allowed(scratch_copy, unit, line):
    root = scratch_copy("spec", "bom/RULES.yaml")
    assert lint_line(root, unit, line) == []


# One name per way a rule can find its part: every alternative of every
# pattern has an example here, so that none can be dropped unseen.
EXAMPLES = {
    "laser": ["Laser diode", "two lasers"],
    "switching-converter": [
        "switching regulator",
        "switching converter",
        "switching supply",
        "switch-mode supply",
        "switched-mode supply",
        "switcher",
        "SMPS",
        "buck regulator",
        "boost stage",
        "DC-DC module",
        "DCDC module",
        "DC/DC module",
        "step-down regulator",
        "step-up regulator",
        "charge pump",
    ],
    "fan": ["axial fan", "radial blower"],
    "steel-centre-cable": ["RG316", "RG-316", "RG 188", "RG174", "RG178", "RG142"],
    "magnetic-body": [
        "steel screw",
        "stainless pin",
        "ferrite bead",
        "iron core",
        "mu-metal can",
        "mumetal can",
    ],
    "hall-sensor": ["Hall sensor", "HALL_ARRAY_16", "MLX90393", "DRV5055"],
    "frequency-converter": [
        "up-converter",
        "upconverter",
        "down-converter",
        "frequency converter",
        "frequency-conversion stage",
        "varactor",
        "mixer",
        "parametric amplifier",
    ],
    "printed-rf-coil": ["PCB coil", "printed coil", "printed RF coil"],
}
# Names that look like a forbidden part and are none.
NOT_MEANT = {
    "laser": ["laser-cut sheet", "laser cut sheet"],
    "fan": ["fan-less heat sink", "fanless heat sink", "fanout buffer"],
    "steel-centre-cable": ["RG400", "RG3160", "RG58"],
    "hall-sensor": ["shallow tray", "hallway"],
    "frequency-converter": ["DC-DC converter", "analogue-to-digital converter"],
}


def alternatives(pattern: str) -> list[str]:
    """The alternatives of a pattern, with every group of choices written out."""
    parts, depth, in_class, current, index = [], 0, False, "", 0
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            current += pattern[index : index + 2]
            index += 2
            continue
        if in_class:
            in_class = char != "]"
        elif char == "[":
            in_class = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "|" and depth == 0:
            parts.append(current)
            current, index = "", index + 1
            continue
        current += char
        index += 1
    parts.append(current)
    found = []
    for part in parts:
        group = re.search(r"\((?!\?)([^()]*\|[^()]*)\)", part)
        if group is None:
            found.append(part)
            continue
        found += [
            part[: group.start()] + "(" + choice + ")" + part[group.end() :]
            for choice in group.group(1).split("|")
        ]
    return found


def test_the_alternatives_of_a_pattern_are_written_out():
    assert alternatives(r"a[|]b|c(d|e)f|\bg\|h\b|(?!x|y)z") == [
        "a[|]b",
        "c(d)f",
        "c(e)f",
        r"\bg\|h\b",
        "(?!x|y)z",
    ]


def test_every_alternative_of_every_rule_has_an_example_that_it_finds(repo):
    rules = {rule.id: rule for rule in rules_of(repo).forbidden}
    assert set(EXAMPLES) == set(rules), "every rule has its examples"
    unused = []
    for ident, rule in rules.items():
        for name in EXAMPLES[ident]:
            assert rule.pattern.search(name), f"{ident} does not find {name!r}"
        for alternative in alternatives(rule.pattern.pattern):
            single = re.compile(alternative, re.IGNORECASE)
            if not any(single.search(name) for name in EXAMPLES[ident]):
                unused.append(f"{ident}: no example for {alternative!r}")
        for name in NOT_MEANT.get(ident, []):
            assert not rule.pattern.search(name), f"{ident} finds {name!r}"
    assert unused == []


def test_without_the_words_of_the_requirement_the_rule_file_fails(scratch_copy):
    """If the basis drops a prohibition, the rule is not kept by habit."""
    root = scratch_copy("spec", "bom/RULES.yaml")
    path = root / bom.RULES_PATH
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            'designation: "RG316 cable"', 'designation: "RG174 cable"'
        ),
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(CheckFailed, match="'RG174 cable' is not in the text of REQ-SYS-004"):
        bom.load_rules(root)
