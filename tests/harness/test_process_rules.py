"""Process and tolerance of a drawn part: the rules and how the gate applies them."""

from textwrap import dedent

import pytest

from hwcheck import cad, rules, runner
from hwcheck import expect as expectations

BRIEF_PROCESSES = [
    "fdm",
    "sls",
    "cnc-plastic",
    "cnc-metal",
    "turned",
    "wire-edm",
    "laser-cut",
    "sheet-metal",
    "cast",
    "bought",
]

# Stand-in for OpenSCAD: a plate of 20 x 20 mm, 0.5 mm thick.
STUB_THIN_PLATE = """
    import sys
    from pathlib import Path

    import trimesh

    args = sys.argv[1:]
    trimesh.creation.box(extents=(20, 20, 0.5)).export(Path(args[args.index("-o") + 1]))
"""

EXPECT = """
    material: PA12
    density_g_cm3: 1.01
    process: sls
    tolerance_mm: 0.3
    min_wall_mm: 2.0
    min_feature_mm: 1.5
    expect:
      watertight: true
      bodies: 1
      enclosed_voids: 0
      bounding_box_mm: [20.0, 20.0, 20.0]
      mass_g: [0.0, 100.0]
      walls:
        - id: floor
          from: [0.0, 0.0, -30.0]
          to: [0.0, 0.0, 30.0]
          min_mm: 2.0
          why: the floor carries the part
    bom:
      waived: test part
"""


def parse(text: str = EXPECT, *changes: tuple[str, str]) -> expectations.Expectation:
    text = dedent(text)
    for old, new in changes:
        assert old in text, old
        text = text.replace(old, new)
    return expectations.parse(text)


def problems(*changes: tuple[str, str]) -> str:
    with pytest.raises(expectations.ExpectationError) as failure:
        parse(EXPECT, *changes)
    return str(failure.value)


# --------------------------------------------------------------------------- #
# the rule table
# --------------------------------------------------------------------------- #


def test_the_processes_are_the_closed_list_of_the_plan():
    assert list(rules.PROCESSES) == BRIEF_PROCESSES


def test_every_made_process_has_three_limits_each_with_its_source():
    for key, rule in rules.PROCESSES.items():
        if key == "bought":
            assert not rule.made
            assert (rule.min_wall, rule.min_feature, rule.tolerance) == (None, None, None)
            continue
        assert rule.made, key
        for limit in (rule.min_wall, rule.min_feature, rule.tolerance):
            assert limit.value_mm > 0, key
            # (L) a page that was opened, (E) an engineering estimate with its reasoning
            assert limit.evidence in ("L", "E"), key
            assert len(limit.source) > 20, f"{key}: say where {limit.value_mm} mm comes from"
            if limit.evidence == "L":
                assert "https://" in limit.source, f"{key}: name the page that was opened"


# Smallest wall, smallest feature and tightest tolerance of every process, in
# millimetres, as the rule table holds them. Written out a second time on
# purpose: a value of the table changes only together with this line, and with
# its source in rules.py.
RULE_VALUES = {
    "fdm": (0.8, 0.8, 0.5),
    "sls": (0.8, 0.8, 0.3),
    "cnc-plastic": (1.0, 1.0, 0.02),
    "cnc-metal": (0.5, 1.0, 0.02),
    "turned": (0.5, 0.5, 0.02),
    "wire-edm": (0.25, 0.3, 0.01),
    "laser-cut": (1.0, 0.6, 0.13),
    "sheet-metal": (0.6, 1.0, 0.25),
    "cast": (1.0, 0.5, 0.1),
}


def test_the_values_of_the_rule_table_are_the_ones_written_out_here():
    found = {
        key: (rule.min_wall.value_mm, rule.min_feature.value_mm, rule.tolerance.value_mm)
        for key, rule in rules.PROCESSES.items()
        if rule.made
    }
    assert found == RULE_VALUES
    assert len(found) * 3 == 27


def test_the_guide_shows_the_values_of_the_rule_table(repo):
    """docs/VERIFICATION.md repeats the table for the reader: it must not drift from it."""
    guide = (repo / "docs/VERIFICATION.md").read_text(encoding="utf-8")
    table = guide.split("#### Process rules")[1].split("#### Outputs")[0]
    for key, values in RULE_VALUES.items():
        row = next(line for line in table.splitlines() if line.startswith(f"| `{key}` |"))
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        assert [float(cell) for cell in cells[2:5]] == list(values), key


def test_a_finer_process_holds_a_finer_tolerance_than_a_printed_one():
    """Order of the limits, as a check against a slipped decimal point."""
    tolerance = {key: rule.tolerance.value_mm for key, rule in rules.PROCESSES.items() if rule.made}
    assert tolerance["wire-edm"] <= tolerance["cnc-metal"] <= tolerance["sls"] <= tolerance["fdm"]
    assert tolerance["turned"] <= tolerance["sheet-metal"]
    wall = {key: rule.min_wall.value_mm for key, rule in rules.PROCESSES.items() if rule.made}
    assert wall["wire-edm"] <= wall["cnc-metal"] <= wall["cnc-plastic"]
    assert all(0.1 <= value <= 2.0 for value in wall.values())
    feature = {key: rule.min_feature.value_mm for key, rule in rules.PROCESSES.items() if rule.made}
    assert feature["wire-edm"] <= feature["turned"] <= feature["cnc-metal"]
    assert all(0.1 <= value <= 2.0 for value in feature.values())
    assert all(0.005 <= value <= 1.0 for value in tolerance.values())


def test_machined_and_cut_parts_need_a_drawing_or_an_exchange_file_to_be_finished():
    for key in ("cnc-plastic", "cnc-metal", "turned", "wire-edm"):
        assert rules.PROCESSES[key].finished_needs == ("drawing", "step")
    for key in ("laser-cut", "sheet-metal"):
        assert rules.PROCESSES[key].finished_needs == ("dxf", "drawing")
    for key in ("fdm", "sls", "cast", "bought"):
        assert rules.PROCESSES[key].finished_needs == ()
    assert set(rules.OUTPUTS) == {"drawing", "step", "dxf", "stl"}


# --------------------------------------------------------------------------- #
# expectation files
# --------------------------------------------------------------------------- #


def test_a_file_that_states_process_and_tolerance_parses():
    declared = parse()
    assert (declared.process, declared.tolerance_mm) == ("sls", 0.3)
    assert (declared.min_wall_mm, declared.min_feature_mm) == (2.0, 1.5)
    assert declared.outputs == ()
    # How closely the render must match the declared sizes is a key of its own.
    assert declared.render_tolerance_mm == expectations.DEFAULT_RENDER_TOLERANCE_MM == 0.01
    assert (
        parse(
            EXPECT, ("tolerance_mm: 0.3", "tolerance_mm: 0.3\nrender_tolerance_mm: 0.05")
        ).render_tolerance_mm
        == 0.05
    )


def test_a_file_without_process_fails():
    found = problems(("process: sls\n", ""))
    assert "'process' is required: one of " + ", ".join(BRIEF_PROCESSES) in found


def test_a_file_without_tolerance_fails():
    assert (
        "'tolerance_mm' is required: the general tolerance, in millimetres, that the drawing "
        "asks of its process" in problems(("tolerance_mm: 0.3\n", ""))
    )


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (("process: sls", "process: injection-moulded"), "'process' must be one of fdm, sls,"),
        (("process: sls", "process: 3"), "'process' must be one of fdm, sls,"),
        (("tolerance_mm: 0.3", "tolerance_mm: 0"), "'tolerance_mm' must be a positive number"),
        (("tolerance_mm: 0.3", "tolerance_mm: tight"), "'tolerance_mm' must be a positive number"),
        (
            ("tolerance_mm: 0.3", "tolerance_mm: 0.05"),
            "'tolerance_mm' 0.05 is tighter than sls holds (0.3 mm)",
        ),
        (
            ("min_wall_mm: 2.0", "min_wall_mm: 0.5"),
            "'min_wall_mm' 0.5 is below the smallest wall of sls (0.8 mm)",
        ),
        (
            ("min_feature_mm: 1.5", "min_feature_mm: 0.2"),
            "'min_feature_mm' 0.2 is below the smallest feature of sls (0.8 mm)",
        ),
        (("min_wall_mm: 2.0\n", ""), "'min_wall_mm' is required for a part made by sls"),
        (("min_feature_mm: 1.5\n", ""), "'min_feature_mm' is required for a part made by sls"),
        (("min_wall_mm: 2.0", "min_wall_mm: thin"), "'min_wall_mm' must be a positive number"),
        (
            ("min_mm: 2.0", "min_mm: 0.5"),
            "expect.walls[0] (floor): min_mm 0.5 is below the smallest wall of sls (0.8 mm)",
        ),
        (
            ("min_mm: 2.0", "min_mm: 1.0"),
            "expect.walls[0] (floor): min_mm 1 is below 'min_wall_mm' 2, the smallest wall "
            "the file declares",
        ),
        (
            ("tolerance_mm: 0.3", "tolerance_mm: 0.3\noutputs: [gerber]"),
            "'outputs' must be a list of drawing, dxf, step, stl",
        ),
        (
            ("tolerance_mm: 0.3", "tolerance_mm: 0.3\nrender_tolerance_mm: -1"),
            "'render_tolerance_mm' must be a number of millimetres",
        ),
    ],
)
def test_each_rule_is_applied_to_the_file(change, problem):
    assert problem in problems(change)


@pytest.mark.parametrize(
    "change",
    [
        # exactly at the rule of the process is within it
        ("tolerance_mm: 0.3", "tolerance_mm: 0.3"),
        ("min_feature_mm: 1.5", "min_feature_mm: 0.8"),
        ("min_wall_mm: 2.0", "min_wall_mm: 0.8\n# a wall line at the declared value"),
    ],
)
def test_a_value_exactly_at_the_rule_passes(change):
    text = dedent(EXPECT).replace(*change)
    if "min_wall_mm: 0.8" in text:
        text = text.replace("min_mm: 2.0", "min_mm: 0.8")
    declared = expectations.parse(text)
    assert declared.process == "sls"


@pytest.mark.parametrize(
    ("process", "tolerance"),
    [(key, values) for key, values in RULE_VALUES.items()],
)
def test_every_process_refuses_what_is_just_below_its_rule(process, tolerance):
    wall, feature, general = RULE_VALUES[process]
    base = (
        dedent(EXPECT)
        .replace("process: sls", f"process: {process}")
        .replace("tolerance_mm: 0.3", f"tolerance_mm: {general}")
        .replace("min_wall_mm: 2.0", f"min_wall_mm: {wall}")
        .replace("min_feature_mm: 1.5", f"min_feature_mm: {feature}")
        .replace("min_mm: 2.0", f"min_mm: {wall}")
    )
    assert expectations.parse(base).process == process
    for key, value in (
        ("tolerance_mm", general),
        ("min_wall_mm", wall),
        ("min_feature_mm", feature),
    ):
        below = round(value * 0.99, 6)
        with pytest.raises(expectations.ExpectationError) as failure:
            expectations.parse(base.replace(f"{key}: {value}", f"{key}: {below}"))
        assert f"'{key}' {below:g} is" in str(failure.value), (process, key)


def test_the_message_of_a_rule_names_its_source():
    found = problems(("min_wall_mm: 2.0", "min_wall_mm: 0.5"))
    assert rules.PROCESSES["sls"].min_wall.source in found


def test_a_bought_part_needs_no_wall_and_no_feature_size():
    declared = parse(
        EXPECT,
        ("process: sls", "process: bought"),
        ("min_wall_mm: 2.0\n", ""),
        ("min_feature_mm: 1.5\n", ""),
        ("tolerance_mm: 0.3", "tolerance_mm: 0.1"),
    )
    assert declared.process == "bought" and declared.min_wall_mm is None
    assert declared.tolerance_mm == 0.1  # as sold; no process rule applies


# --------------------------------------------------------------------------- #
# cases
# --------------------------------------------------------------------------- #


def outcomes(root, ctx):
    return {
        o.case_id.split("::", 1)[1]: o
        for o in runner.run(cad.collect(root), ctx, {})
        if "part.scad" in o.case_id
    }


def thin_plate(*changes: tuple[str, str]) -> str:
    text = dedent(EXPECT).replace("[20.0, 20.0, 20.0]", "[20.0, 20.0, 0.5]")
    for old, new in changes:
        assert old in text, old
        text = text.replace(old, new)
    return text


def test_a_wall_below_the_rule_of_its_process_fails(make_repo, context, stub_tool):
    """The drawing has a 0.5 mm floor; SLS needs 0.8 mm."""
    declared_too_thin = thin_plate(
        ("min_wall_mm: 2.0", "min_wall_mm: 0.5"), ("min_mm: 2.0", "min_mm: 0.5")
    )
    root = make_repo(
        {"cad/part/part.scad": "// plate\n", "cad/part/part.expect.yaml": declared_too_thin}
    )
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_THIN_PLATE)))
    assert found["expectations"].status == runner.FAIL
    assert "is below the smallest wall of sls (0.8 mm)" in found["expectations"].detail

    # Declared at the rule, drawn thinner: the wall case measures the render.
    at_the_rule = thin_plate(
        ("min_wall_mm: 2.0", "min_wall_mm: 0.8"), ("min_mm: 2.0", "min_mm: 0.8")
    )
    root = make_repo({"cad/part/part.expect.yaml": at_the_rule})
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_THIN_PLATE)))
    assert found["expectations"].status == runner.PASS
    assert found["wall:floor"].status == runner.FAIL
    assert found["wall:floor"].detail == (
        "wall too thin (the floor carries the part): 0.50 mm of material along the line, "
        "at least 0.8 mm required"
    )


# Stand-in for OpenSCAD: a box of 20 mm with walls of 2 mm, open at the top.
STUB_OPEN_BOX = """
    import sys
    from pathlib import Path

    import trimesh

    args = sys.argv[1:]
    outer = trimesh.creation.box(extents=(20, 20, 20))
    inner = trimesh.creation.box(extents=(16, 16, 20))
    inner.apply_translation((0, 0, 2))
    inner.invert()
    # Two shells: the outside, and the cavity with its normals turned inwards.
    # Enough for a line through the side walls, which is all this test looks at.
    trimesh.util.concatenate([outer, inner]).export(Path(args[args.index("-o") + 1]))
"""


def test_two_walls_on_one_line_are_each_judged(make_repo, context, stub_tool):
    """A line through two walls of 2 mm holds 4 mm of material, and no wall of 3.5 mm."""
    through_both = (
        dedent(EXPECT)
        .replace("[0.0, 0.0, -30.0]", "[-30.0, 0.0, 0.0]")
        .replace("[0.0, 0.0, 30.0]", "[30.0, 0.0, 0.0]")
        .replace("why: the floor carries the part", "why: the side walls hold the lid")
    )
    asked = through_both.replace("min_mm: 2.0", "min_mm: 3.5")
    root = make_repo({"cad/part/part.scad": "// box\n", "cad/part/part.expect.yaml": asked})
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPEN_BOX)))
    assert found["wall:floor"].status == runner.FAIL
    assert found["wall:floor"].detail == (
        "wall too thin (the side walls hold the lid): 4.00 mm of material along the line in "
        "2 walls, the thinnest 2.00 mm; at least 3.5 mm required in each"
    )
    root = make_repo({"cad/part/part.expect.yaml": through_both})
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPEN_BOX)))
    assert found["wall:floor"].status == runner.PASS
    assert found["wall:floor"].detail == (
        "2 walls on the line, the thinnest 2.00 mm (the side walls hold the lid)"
    )


def test_the_stretches_of_material_along_a_line_are_told_apart():
    import trimesh

    tube = trimesh.creation.annulus(r_min=5.0, r_max=10.0, height=40.0)
    runs = cad.material_runs(tube, (-20, 0, 0), (20, 0, 0))
    assert runs == pytest.approx([5.0, 5.0], abs=0.05)
    assert cad.material_runs(tube, (0, 0, -30), (0, 0, 30)) == []
    box = trimesh.creation.box(extents=(10, 10, 10))
    assert cad.material_runs(box, (0, 0, 0), (0, 0, 20)) == pytest.approx([5.0])


def test_the_expectations_case_reports_process_and_tolerance(make_repo, context):
    root = make_repo({"cad/part/part.scad": "// part\n", "cad/part/part.expect.yaml": EXPECT})
    found = outcomes(root, context(root))
    assert found["expectations"].detail == (
        "6 checks declared, material PA12, process sls, general tolerance 0.3 mm"
    )
    assert "outputs" not in found  # a printed part needs no drawing to be finished


def test_a_machined_part_without_drawing_or_exchange_file_is_not_finished(make_repo, context):
    machined = (
        dedent(EXPECT)
        .replace("process: sls", "process: cnc-metal")
        .replace("tolerance_mm: 0.3", "tolerance_mm: 0.05")
    )
    root = make_repo({"cad/part/part.scad": "// part\n", "cad/part/part.expect.yaml": machined})
    found = outcomes(root, context(root))
    assert found["expectations"].status == runner.PASS
    assert found["outputs"].status == runner.FAIL
    assert found["outputs"].detail == (
        "not finished: a part made by cnc-metal needs one of drawing, step beside its model; "
        "declare it under 'outputs' and commit the file"
    )

    declared = machined.replace(
        "tolerance_mm: 0.05", "tolerance_mm: 0.05\noutputs: [step, drawing]"
    )
    root = make_repo({"cad/part/part.expect.yaml": declared})
    found = outcomes(root, context(root))
    assert found["outputs"].status == runner.FAIL
    assert found["outputs"].detail == (
        "step: none of part.step, part.stp lies beside the model\n"
        "drawing: none of part.drawing.pdf, part.drawing.svg lies beside the model"
    )

    root = make_repo(
        {"cad/part/part.step": "ISO-10303-21;\n", "cad/part/part.drawing.svg": "<svg/>\n"}
    )
    found = outcomes(root, context(root))
    assert found["outputs"].status == runner.PASS
    assert found["outputs"].detail == "step: part.step; drawing: part.drawing.svg"

    (root / "cad/part/part.step").write_bytes(b"")
    found = outcomes(root, context(root))
    assert found["outputs"].detail.startswith("step: part.step is empty")

    # A file of the right name that is no drawing does not finish the part.
    (root / "cad/part/part.step").write_bytes(b"x")
    (root / "cad/part/part.drawing.svg").write_text("to be drawn\n", encoding="utf-8")
    found = outcomes(root, context(root))
    assert found["outputs"].status == runner.FAIL
    assert found["outputs"].detail == (
        "step: part.step is not a STEP file (it does not begin with ISO-10303-21;)\n"
        "drawing: part.drawing.svg is not an SVG drawing (it has no <svg element at its start)"
    )


@pytest.mark.parametrize(
    ("name", "data", "fits"),
    [
        ("part.step", b"ISO-10303-21;\nHEADER;\n", True),
        ("part.stp", b"\xef\xbb\xbf\n ISO-10303-21;\n", True),
        ("part.STEP", b"solid part\n", False),
        ("part.drawing.pdf", b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n", True),
        ("part.drawing.pdf", b"<svg xmlns='http://www.w3.org/2000/svg'/>", False),
        ("part.drawing.svg", b"<?xml version='1.0'?>\n<svg width='10'/>\n", True),
        ("part.drawing.svg", b"%PDF-1.7\n", False),
        ("part.dxf", b"  0\r\nSECTION\r\n  2\r\nHEADER\r\n", True),
        ("part.dxf", b"999\nmade by a script\n0\nSECTION\n", True),
        ("part.dxf", b"AutoCAD Binary DXF\r\n\x1a\x00", True),
        ("part.dxf", b"0\nLINE\n", False),
        ("part.stl", b"solid part\nendsolid part\n", True),
        ("part.stl", bytes(80) + (1).to_bytes(4, "little") + bytes(50), True),
        ("part.stl", bytes(80) + (2).to_bytes(4, "little") + bytes(50), False),
        ("part.stl", b"x", False),
    ],
)
def test_an_output_is_told_by_its_beginning(name, data, fits):
    assert (cad.not_of_its_kind(name, data) is None) == fits


def test_a_printed_part_may_declare_outputs_and_then_must_hold_them(make_repo, context):
    declared = dedent(EXPECT).replace("tolerance_mm: 0.3", "tolerance_mm: 0.3\noutputs: [stl]")
    root = make_repo({"cad/part/part.scad": "// part\n", "cad/part/part.expect.yaml": declared})
    found = outcomes(root, context(root))
    assert found["outputs"].status == runner.FAIL
    assert "stl: none of part.stl lies beside the model" == found["outputs"].detail


def test_the_example_of_the_guide_is_a_valid_expectation_file(repo):
    """docs/VERIFICATION.md shows a complete file: it must be one the gate accepts."""
    guide = (repo / "docs/VERIFICATION.md").read_text(encoding="utf-8")
    example = guide.split("### A model")[1].split("```yaml\n")[1].split("```")[0]
    declared = expectations.parse(example)
    assert (declared.process, declared.outputs) == ("sls", ("drawing",))
    assert declared.render_tolerance_mm == 0.01 and len(declared.declared_checks()) == 9
    # The guide names every process of the rule table and every output.
    table = guide.split("#### Process rules")[1].split("#### Outputs")[0]
    for process in rules.PROCESSES:
        assert f"| `{process}` |" in table, process
    for output, suffixes in rules.OUTPUTS.items():
        assert f"| `{output}` |" in guide
        assert all(f"<model>{suffix}" in guide for suffix in suffixes), output


@pytest.mark.parametrize(
    ("tolerance", "fine"),
    [("0.3", True), ("0.299", False), ("[0.0, 0.6]", True), ("[0.0, 0.59]", False)],
)
def test_the_band_of_a_critical_dimension_is_held_to_the_rule_of_the_process(tolerance, fine):
    """sls holds +-0.3 mm, a band of 0.6 mm: just inside passes, just outside does not."""
    text = dedent(EXPECT).replace(
        "expect:",
        "critical:\n  - {id: w, what: width, nominal_mm: 20.0, "
        f"tolerance_mm: {tolerance}, datum: A, method: caliper}}\nexpect:",
    )
    if fine:
        assert expectations.parse(text).critical[0].id == "w"
    else:
        with pytest.raises(expectations.ExpectationError, match="is narrower than sls holds"):
            expectations.parse(text)
