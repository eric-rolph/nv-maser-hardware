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


def test_a_finer_process_holds_a_finer_tolerance_than_a_printed_one():
    """Order of the limits, as a check against a slipped decimal point."""
    tolerance = {key: rule.tolerance.value_mm for key, rule in rules.PROCESSES.items() if rule.made}
    assert tolerance["wire-edm"] <= tolerance["cnc-metal"] <= tolerance["sls"] <= tolerance["fdm"]
    assert tolerance["turned"] <= tolerance["sheet-metal"]
    wall = {key: rule.min_wall.value_mm for key, rule in rules.PROCESSES.items() if rule.made}
    assert wall["wire-edm"] <= wall["cnc-metal"] <= wall["cnc-plastic"]
    assert all(0.1 <= value <= 2.0 for value in wall.values())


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
