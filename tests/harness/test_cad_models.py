"""Model cases: expectation files, rendering and the mesh checks.

Most tests use a stand-in for OpenSCAD that writes a known solid, so the
handling of expectations, warnings, exit codes and time limits is tested
without the program. The tests at the end render with the real OpenSCAD.
"""

import pytest

from hwcheck import cad, runner
from hwcheck import expect as expectations
from hwcheck.core import CheckFailed, ToolMissing

# Stand-in for OpenSCAD: reads '// stub: <word>' in the model and acts on it.
STUB_OPENSCAD = """
    import sys
    import time
    from pathlib import Path

    import trimesh

    args = sys.argv[1:]
    out = Path(args[args.index("-o") + 1])
    model = Path(args[-1])
    words = [ln.split("stub:", 1)[1].split() for ln in model.read_text().splitlines() if "stub:" in ln]
    words = [w for group in words for w in group]
    counter = model.with_suffix(".renders")
    counter.write_text(str(int(counter.read_text()) + 1) if counter.exists() else "1")

    def box(size, at=(0, 0, 0), inside_out=False):
        solid = trimesh.creation.box(extents=size)
        solid.apply_translation(at)
        if inside_out:
            solid.invert()
        return solid

    if "sleep" in words:
        time.sleep(30)
    if "warn" in words:
        print("WARNING: Object may not be a valid 2-manifold and may need repair!", file=sys.stderr)
    if "fail" in words:
        print("ERROR: Parser error in file model.scad, line 3: syntax error", file=sys.stderr)
        sys.exit(1)
    parts = [box((20, 20, 20))]
    if "void" in words:
        parts.append(box((10, 10, 10), inside_out=True))
    if "second-body" in words:
        parts.append(box((5, 5, 5), at=(40, 0, 0)))
    if "open" in words:  # a surface with a hole: one triangle is left out
        parts[0].update_faces([index != 0 for index in range(len(parts[0].faces))])
    if "empty" not in words:
        trimesh.util.concatenate(parts).export(out)
"""

EXPECT_CUBE = """
    material: PLA
    density_g_cm3: 1.25
    process: fdm
    tolerance_mm: 0.5
    min_wall_mm: 1.0
    min_feature_mm: 1.0
    expect:
      watertight: true
      bodies: 1
      enclosed_voids: 0
      bounding_box_mm: [20.0, 20.0, 20.0]
      mass_g: [9.5, 10.5]
      volume_cm3: [7.9, 8.1]
      fits_within_mm:
        size: [25.0, 25.0, 25.0]
        of: the test bay
      clear_paths:
        - id: past-the-part
          from: [0.0, 30.0, 0.0]
          to: [30.0, 30.0, 0.0]
          why: nothing may stand beside the part
      walls:
        - id: through-the-middle
          from: [-30.0, 0.0, 0.0]
          to: [30.0, 0.0, 0.0]
          min_mm: 19.0
          why: the block must be solid across
    bom:
      waived: test part
"""


def repo_with(make_repo, model_text, expect_text=EXPECT_CUBE):
    files = {"cad/part/part.scad": model_text}
    if expect_text is not None:
        files["cad/part/part.expect.yaml"] = expect_text
    return make_repo(files)


def outcomes(root, ctx):
    return {
        o.case_id.split("::", 1)[1]: o
        for o in runner.run(cad.collect(root), ctx, {})
        if "part.scad" in o.case_id
    }


# --------------------------------------------------------------------------- #
# expectation files
# --------------------------------------------------------------------------- #


def test_a_complete_expectation_file_parses(tmp_path):
    from textwrap import dedent

    declared = expectations.parse(dedent(EXPECT_CUBE))
    assert declared.material == "PLA" and declared.density_g_cm3 == 1.25
    assert declared.declared_checks() == [
        "watertight",
        "bodies",
        "enclosed_voids",
        "bounding_box_mm",
        "mass_g",
        "volume_cm3",
        "fits_within_mm",
        "clear_path:past-the-part",
        "wall:through-the-middle",
    ]
    assert declared.bom == "test part"
    assert (declared.process, declared.tolerance_mm) == ("fdm", 0.5)
    assert declared.render_tolerance_mm == expectations.DEFAULT_RENDER_TOLERANCE_MM


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("- a list\n", "the file must be a mapping"),
        ("material: PLA\n", "'density_g_cm3' must be a positive number"),
        ("material: PLA\ndensity_g_cm3: 1.2\nexpect: {}\n", "expect.bodies is required"),
        ("material: PLA\ndensity_g_cm3: 1.2\nexpect: {}\n", "expect.enclosed_voids is required"),
        ("material: PLA\ndensity_g_cm3: 1.2\nexpect: {}\n", "expect.watertight is required"),
        ("material: PLA\ndensity_g_cm3: 1.2\nexpect: {}\n", "expect.mass_g is required"),
        ("material: PLA\ndensity_g_cm3: 1.2\nexpect: {}\ncolour: red\n", "unknown keys ['colour']"),
        ("material: [x\n", "not valid YAML"),
    ],
)
def test_a_faulty_expectation_file_is_refused_with_the_reason(text, problem):
    with pytest.raises(expectations.ExpectationError) as failure:
        expectations.parse(text)
    assert problem in str(failure.value)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (("bodies: 1", "bodies: one"), "expect.bodies must be a whole number"),
        (("mass_g: [9.5, 10.5]", "mass_g: [10.5, 9.5]"), "expect.mass_g must be [min, max]"),
        (
            ("bounding_box_mm: [20.0, 20.0, 20.0]", "bounding_box_mm: [20.0, 20.0]"),
            "expect.bounding_box_mm must be [x, y, z]",
        ),
        (
            ("id: past-the-part", "id: Past The Part"),
            "must be lower-case letters, digits and hyphens",
        ),
        (
            ("why: nothing may stand beside the part", "why: ''"),
            "why must say what the line stands for",
        ),
        (("min_mm: 19.0", "thickness: 19.0"), "min_mm must be a number of millimetres"),
        (
            ("waived: test part", "waived: ''"),
            "'bom' must be a list of BOM lines or '{waived: <reason>}'",
        ),
    ],
)
def test_each_field_of_an_expectation_file_is_validated(change, problem):
    from textwrap import dedent

    text = dedent(EXPECT_CUBE).replace(*change)
    with pytest.raises(expectations.ExpectationError) as failure:
        expectations.parse(text)
    assert problem in str(failure.value)


def test_a_model_without_expectations_gets_a_failing_case_and_no_mesh_cases(make_repo, context):
    root = repo_with(make_repo, "// stub: cube\n", expect_text=None)
    found = outcomes(root, context(root))
    assert sorted(found) == ["expectations", "render"]
    assert found["expectations"].status == runner.FAIL
    assert "no expectation file part.expect.yaml beside the model" in found["expectations"].detail


def test_an_expectation_file_that_is_not_utf8_fails_its_case_and_stops_nothing(make_repo, context):
    root = make_repo(
        {
            "cad/part/part.scad": "// stub: cube\n",
            "cad/part/part.expect.yaml": "material: caf\xe9\n".encode("latin-1"),
            "cad/other/other.scad": "// stub: cube\n",
            "cad/other/other.expect.yaml": EXPECT_CUBE,
        }
    )
    # The cases are still collected, for this model and for the others.
    found = {o.case_id: o for o in runner.run(cad.collect(root), context(root), {})}
    assert found["cad/part/part.scad::expectations"].status == runner.FAIL
    assert found["cad/part/part.scad::expectations"].detail == (
        "part.expect.yaml is not UTF-8 text (byte 13)"
    )
    assert found["cad/other/other.scad::expectations"].status == runner.PASS


# --------------------------------------------------------------------------- #
# rendering and mesh checks, with the stand-in renderer
# --------------------------------------------------------------------------- #


def test_a_part_that_meets_its_expectations_passes_every_case(make_repo, context, stub_tool):
    root = repo_with(make_repo, "// stub: cube\n")
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert {name: o.status for name, o in found.items()} == {
        name: runner.PASS
        for name in [
            "expectations",
            "render",
            "watertight",
            "bodies",
            "enclosed_voids",
            "bounding_box_mm",
            "mass_g",
            "volume_cm3",
            "fits_within_mm",
            "clear_path:past-the-part",
            "wall:through-the-middle",
        ]
    } | {"drawing": runner.FAIL}
    # A printed part is a made part: without a drawing it is not finished (test_drawing_cases.py).
    assert found["drawing"].detail.startswith(
        "not finished: no dimensioned drawing part.drawing.svg"
    )
    assert found["mass_g"].detail == "10.0 g (8.000 cm3 of PLA at 1.25 g/cm3)"
    # Eleven cases, one render.
    assert (root / "cad/part/part.renders").read_text() == "1"


def test_a_sealed_void_and_a_second_body_fail_their_own_cases_only(make_repo, context, stub_tool):
    root = repo_with(make_repo, "// stub: void second-body\n")
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert found["bodies"].status == runner.FAIL
    assert (
        found["bodies"].detail == "expected 1 separate body, found 2 (volumes in cm3: 0.125, 8.000)"
    )
    assert found["enclosed_voids"].status == runner.FAIL
    assert found["enclosed_voids"].detail.startswith(
        "expected 0 enclosed voids, found 1 (volumes in cm3: 1.000)"
    )
    assert found["bounding_box_mm"].detail == (
        "expected a bounding box of 20.00 x 20.00 x 20.00 mm (tolerance 0.01 mm), "
        "found 52.50 x 20.00 x 20.00 mm"
    )
    assert found["fits_within_mm"].detail == (
        "52.50 x 20.00 x 20.00 mm does not fit within 25.00 x 25.00 x 25.00 mm (the test bay)"
    )
    assert "volume 7.125 cm3 is outside 7.9..8.1 cm3" == found["volume_cm3"].detail
    assert (
        found["mass_g"].status == runner.FAIL and "is outside 9.5..10.5 g" in found["mass_g"].detail
    )
    assert found["watertight"].status == runner.PASS
    assert found["wall:through-the-middle"].detail.startswith(
        "wall too thin (the block must be solid across): 10.00 mm"
    )


def test_a_surface_that_is_not_closed_fails_the_watertight_case(make_repo, context, stub_tool):
    root = repo_with(make_repo, "// stub: open\n")
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert found["watertight"].status == runner.FAIL
    assert found["watertight"].detail.startswith("expected watertight=True, found watertight=False")
    # A drawing may not declare an open surface closed, nor a closed one open.
    closed = repo_with(
        make_repo, "// stub: cube\n", EXPECT_CUBE.replace("watertight: true", "watertight: false")
    )
    found = outcomes(closed, context(closed, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert found["watertight"].status == runner.FAIL
    assert found["watertight"].detail.startswith("expected watertight=False, found watertight=True")


def test_a_blocked_path_fails(make_repo, context, stub_tool):
    text = EXPECT_CUBE.replace("from: [0.0, 30.0, 0.0]", "from: [-30.0, 0.0, 0.0]").replace(
        "to: [30.0, 30.0, 0.0]", "to: [30.0, 0.0, 0.0]"
    )
    root = repo_with(make_repo, "// stub: cube\n", text)
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert found["clear_path:past-the-part"].status == runner.FAIL
    assert (
        "centre line: blocked by material 20.00 mm from the start"
        in found["clear_path:past-the-part"].detail
    )


def test_renderer_warnings_fail_the_render_case_but_the_mesh_is_still_checked(
    make_repo, context, stub_tool
):
    root = repo_with(make_repo, "// stub: cube warn\n")
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert found["render"].status == runner.FAIL
    assert "WARNING: Object may not be a valid 2-manifold" in found["render"].detail
    assert found["bodies"].status == runner.PASS


def test_a_failed_render_fails_every_case_that_needs_the_mesh(make_repo, context, stub_tool):
    root = repo_with(make_repo, "// stub: fail\n")
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert found["expectations"].status == runner.PASS
    for name in ("render", "bodies", "mass_g", "wall:through-the-middle"):
        assert found[name].status == runner.FAIL
        assert "OpenSCAD exited with code 1" in found[name].detail
        assert "ERROR: Parser error" in found[name].detail
    assert (root / "cad/part/part.renders").read_text() == "1"


def test_a_render_that_writes_no_mesh_fails(make_repo, context, stub_tool):
    root = repo_with(make_repo, "// stub: empty\n")
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert "OpenSCAD wrote no STL file" in found["render"].detail


def test_a_render_over_the_time_limit_is_stopped_and_fails(make_repo, context, stub_tool):
    root = repo_with(make_repo, "// stub: sleep\n", EXPECT_CUBE + "    render_timeout_s: 1\n")
    found = outcomes(root, context(root, openscad=stub_tool("openscad", STUB_OPENSCAD)))
    assert found["render"].status == runner.FAIL
    assert found["render"].detail == "OpenSCAD did not finish within the time limit of 1 s"
    assert found["render"].seconds < 15


def test_without_openscad_the_cases_skip_or_fail_when_tools_are_required(make_repo, context):
    root = repo_with(make_repo, "// stub: cube\n")
    relaxed = outcomes(root, context(root))
    assert relaxed["expectations"].status == runner.PASS
    assert relaxed["render"].status == relaxed["bodies"].status == runner.SKIP
    assert relaxed["bodies"].detail.startswith("openscad not found")
    strict = outcomes(root, context(root, require_tools=True))
    assert strict["render"].status == strict["bodies"].status == runner.FAIL
    with pytest.raises(ToolMissing):
        cad.render(context(root), root / "cad/part/part.scad")


# --------------------------------------------------------------------------- #
# with the real OpenSCAD
# --------------------------------------------------------------------------- #

REAL_EXPECT = """
    material: PLA
    density_g_cm3: 1.25
    process: fdm
    tolerance_mm: 0.5
    min_wall_mm: 1.0
    min_feature_mm: 1.0
    expect:
      watertight: true
      bodies: 1
      enclosed_voids: 0
      bounding_box_mm: [20.0, 20.0, 20.0]
      mass_g: [0.0, 1000.0]
    bom:
      waived: test part
"""


@pytest.mark.parametrize(
    ("scad", "bodies", "voids", "volume_cm3"),
    [
        ("cube(20, center = true);\n", 1, 0, 8.0),
        ("difference() { cube(20, center = true); cube(10, center = true); }\n", 1, 1, 7.0),
        ("cube(20, center = true);\ntranslate([40, 0, 0]) cube(5, center = true);\n", 2, 0, 8.125),
        # A blind pocket reaches the outside: it is not a sealed void.
        (
            "difference() { cube(20, center = true); translate([0, 0, 5]) cube(10, center = true); }\n",
            1,
            0,
            7.0,
        ),
    ],
    ids=["solid", "sealed-void", "two-bodies", "open-pocket"],
)
def test_openscad_renders_are_analysed_correctly(
    make_repo, context, real_tool, scad, bodies, voids, volume_cm3
):
    root = repo_with(make_repo, scad, REAL_EXPECT)
    ctx = context(root, openscad=real_tool("openscad"))
    _, report = cad.analysis(ctx, root / "cad/part/part.scad")
    assert (report.bodies, report.enclosed_voids, report.watertight) == (bodies, voids, True)
    assert report.volume_cm3 == pytest.approx(volume_cm3)


def test_openscad_syntax_error_fails_the_render(make_repo, context, real_tool):
    root = repo_with(make_repo, "cube(20, center = true\n", REAL_EXPECT)
    ctx = context(root, openscad=real_tool("openscad"))
    with pytest.raises(CheckFailed, match="OpenSCAD exited with code 1"):
        cad.render(ctx, root / "cad/part/part.scad")
