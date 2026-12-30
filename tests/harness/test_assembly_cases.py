"""Assemblies and stacks: interference, clearance, and sums that close.

A stand-in for OpenSCAD writes boxes and spheres of known size, so the
volumes and distances can be held against closed forms. The last test runs
the real OpenSCAD and the real kernel on the fixture assembly.
"""

import math

import numpy as np
import pytest
import trimesh

from hwcheck import assembly, cad, runner
from hwcheck.core import CheckFailed

# Stand-in for OpenSCAD: '// box: sx sy sz cx cy cz' or '// sphere: r cx cy cz' in the model.
STUB_OPENSCAD = """
    import sys
    from pathlib import Path

    import trimesh

    args = sys.argv[1:]
    out, model = Path(args[args.index("-o") + 1]), Path(args[-1])
    for line in model.read_text().splitlines():
        kind, _, rest = line.lstrip("/ ").partition(":")
        numbers = [float(word) for word in rest.split()]
        if kind == "box":
            solid = trimesh.creation.box(extents=numbers[:3])
            solid.apply_translation(numbers[3:])
        elif kind == "sphere":
            solid = trimesh.creation.icosphere(subdivisions=5, radius=numbers[0])
            solid.apply_translation(numbers[1:])
    solid.export(out)
"""

EXPECT = """
    material: test
    density_g_cm3: 1.0
    process: bought
    tolerance_mm: 0.1
    expect:
      watertight: true
      bodies: 1
      enclosed_voids: 0
      bounding_box_mm: [1.0, 1.0, 1.0]
      mass_g: [0.0, 1000.0]
    bom: {waived: test part}
"""


def repo(make_repo, models: dict[str, str], assembly_text: str):
    files = {"cad/assemblies/pair/assembly.yaml": assembly_text}
    for name, shape in models.items():
        files[f"cad/parts/{name}.scad"] = f"// {shape}\n"
        files[f"cad/parts/{name}.expect.yaml"] = EXPECT
    return make_repo(files)


def run(root, ctx):
    return {
        case.id.split("::", 1)[1]: runner.evaluate(case, ctx, {})
        for case in cad.collect(root)
        if case.id.startswith("cad/assemblies/")
    }


def pair(second_at="[0.0, 0.0, 0.0]", turn="[0.0, 0.0, 0.0]", min_mm=0.4, pairs="all"):
    return f"""
        what: two test blocks
        parts:
          - {{id: lower, model: cad/parts/lower.scad}}
          - {{id: upper, model: cad/parts/upper.scad, at: {second_at}, turn: {turn}}}
        interference: {pairs}
        clearances:
          - {{id: gap, between: [lower, upper], min_mm: {min_mm}, why: the upper block must not rest on the lower}}
    """


BLOCKS = {"lower": "box: 10 10 10 0 0 0", "upper": "box: 10 10 10 0 0 10.5"}


@pytest.fixture
def openscad(stub_tool):
    return stub_tool("openscad", STUB_OPENSCAD)


def test_two_parts_that_stand_apart_pass_both_cases(make_repo, context, openscad):
    root = repo(make_repo, BLOCKS, pair())
    found = run(root, context(root, openscad=openscad))
    assert set(found) == {"interference", "clearance:gap"}
    assert found["interference"].status == runner.PASS, found["interference"].detail
    assert "2 parts, 1 pairs, 0 mm3 shared" in found["interference"].detail
    assert found["clearance:gap"].status == runner.PASS
    assert (
        "lower and upper: 0.500 mm apart, at least 0.4 mm required" in found["clearance:gap"].detail
    )


def test_interference_above_zero_fails_with_the_shared_volume(make_repo, context, openscad):
    """The upper block is lowered by 1.5 mm: it shares 10 x 10 x 1 mm with the lower one."""
    root = repo(make_repo, BLOCKS, pair(second_at="[0.0, 0.0, -1.5]"))
    found = run(root, context(root, openscad=openscad))
    assert found["interference"].status == runner.FAIL
    assert "1 of 1 pairs interfere" in found["interference"].detail
    assert "lower and upper share 100.0000 mm3" in found["interference"].detail
    assert found["clearance:gap"].status == runner.FAIL


def test_two_parts_that_touch_do_not_interfere_and_have_no_clearance(make_repo, context, openscad):
    root = repo(make_repo, BLOCKS, pair(second_at="[0.0, 0.0, -0.5]"))
    found = run(root, context(root, openscad=openscad))
    assert found["interference"].status == runner.PASS, found["interference"].detail
    assert found["clearance:gap"].status == runner.FAIL
    assert (
        "0.000 mm apart at their nearest, at least 0.4 mm required" in found["clearance:gap"].detail
    )


def test_a_clearance_below_its_value_fails(make_repo, context, openscad):
    root = repo(make_repo, BLOCKS, pair(min_mm=0.6))
    found = run(root, context(root, openscad=openscad))
    assert found["interference"].status == runner.PASS
    assert found["clearance:gap"].status == runner.FAIL
    assert (
        "lower and upper are 0.500 mm apart at their nearest, at least 0.6 mm required"
        in found["clearance:gap"].detail
    )


def test_a_part_is_turned_before_it_is_moved(make_repo, context, openscad):
    """A bar of 30 mm along x, turned a quarter about z, reaches 15 mm along y."""
    models = {"lower": "box: 10 10 10 0 16 0", "upper": "box: 30 2 2 0 0 0"}
    flat = repo(make_repo, models, pair())
    assert run(flat, context(flat, openscad=openscad))["interference"].status == runner.PASS
    turned = repo(make_repo, models, pair(turn="[0.0, 0.0, 90.0]"))
    outcome = run(turned, context(turned, openscad=openscad))["interference"]
    assert outcome.status == runner.FAIL and "share 16.0000 mm3" in outcome.detail  # 2 x 4 x 2


@pytest.mark.parametrize(
    ("turn", "reaches", "misses"),
    [
        # The bar lies along x from 0 to 20; the block stands 10 mm from the origin.
        ("[0.0, 90.0, 0.0]", "0 0 -14", "0 0 14"),  # x turns to -z about y
        ("[0.0, -90.0, 0.0]", "0 0 14", "0 0 -14"),
        ("[0.0, 0.0, 90.0]", "0 14 0", "0 -14 0"),  # x turns to y about z
    ],
)
def test_a_part_turns_the_right_way_round(make_repo, context, openscad, turn, reaches, misses):
    for place, status in ((reaches, runner.FAIL), (misses, runner.PASS)):
        models = {"lower": f"box: 8 8 8 {place}", "upper": "box: 20 2 2 10 0 0"}
        root = repo(make_repo, models, pair(turn=turn))
        outcome = run(root, context(root, openscad=openscad))["interference"]
        assert outcome.status == status, (place, outcome.detail)


def test_a_turn_about_x_goes_from_y_to_z(make_repo, context, openscad):
    for place, status in (("0 0 14", runner.FAIL), ("0 0 -14", runner.PASS)):
        models = {"lower": f"box: 8 8 8 {place}", "upper": "box: 2 20 2 0 10 0"}
        root = repo(make_repo, models, pair(turn="[90.0, 0.0, 0.0]"))
        outcome = run(root, context(root, openscad=openscad))["interference"]
        assert outcome.status == status, (place, outcome.detail)


def test_a_pair_that_is_not_declared_is_not_judged(make_repo, context, openscad):
    models = {**BLOCKS, "third": "box: 10 10 10 0 0 0"}
    text = pair(pairs="[[lower, upper]]").replace(
        "interference:", "  - {id: third, model: cad/parts/third.scad}\n        interference:"
    )
    root = repo(make_repo, models, text)
    outcome = run(root, context(root, openscad=openscad))["interference"]
    assert outcome.status == runner.PASS and "3 parts, 1 pairs" in outcome.detail


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("what: two test blocks", "", "'what' must say what the assembly is"),
        ("id: upper,", "id: lower,", "the id 'lower' is used twice"),
        (
            "model: cad/parts/upper.scad",
            "model: ../upper.scad",
            "'model' must be the path of a model under cad/",
        ),
        (
            "between: [lower, upper]",
            "between: [lower, lid]",
            "'between' must name two different placed parts",
        ),
        ("min_mm: 0.4", "min_mm: 0", "'min_mm' must be a positive number"),
        (
            "interference: all",
            "interference: none",
            "'interference' must be 'all' or a list of pairs",
        ),
        ("at: [0.0, 0.0, 0.0]", "at: [0.0, 0.0]", "'at' is [x, y, z] in mm"),
    ],
)
def test_a_malformed_assembly_file_fails_its_interference_case(
    make_repo, context, openscad, old, new, problem
):
    text = pair()
    assert old in text
    root = repo(make_repo, BLOCKS, text.replace(old, new))
    found = run(root, context(root, openscad=openscad))
    assert set(found) == {"interference"}
    assert found["interference"].status == runner.FAIL and problem in found["interference"].detail


def test_a_part_that_names_no_model_of_the_repository_fails(make_repo, context, openscad):
    root = repo(make_repo, {"lower": BLOCKS["lower"]}, pair())
    outcome = run(root, context(root, openscad=openscad))["interference"]
    assert (
        outcome.status == runner.FAIL and "upper: no model cad/parts/upper.scad" in outcome.detail
    )


def test_without_the_renderer_an_assembly_is_blocked(make_repo, context):
    root = repo(make_repo, BLOCKS, pair())
    found = run(root, context(root))
    assert {o.status for o in found.values()} == {runner.SKIP}
    found = run(root, context(root, require_tools=True))
    assert {o.status for o in found.values()} == {runner.FAIL}


# --------------------------------------------------------------------------- #
# the arithmetic, against closed forms
# --------------------------------------------------------------------------- #


def solid(mesh):
    return assembly.manifold_of(np.asarray(mesh.vertices), np.asarray(mesh.faces), "test")


def box(size, at=(0.0, 0.0, 0.0)):
    mesh = trimesh.creation.box(extents=size)
    mesh.apply_translation(at)
    return solid(mesh)


def sphere(radius, at=(0.0, 0.0, 0.0)):
    mesh = trimesh.creation.icosphere(subdivisions=5, radius=radius)
    mesh.apply_translation(at)
    return solid(mesh)


def test_the_shared_volume_of_two_boxes_is_exact():
    assert assembly.shared_volume(box((10, 10, 10)), box((10, 10, 10), (9, 8, 7))) == pytest.approx(
        1 * 2 * 3, rel=1e-12
    )
    assert assembly.shared_volume(box((10, 10, 10)), box((10, 10, 10), (10, 0, 0))) == 0.0
    assert assembly.shared_volume(box((10, 10, 10)), box((10, 10, 10), (20, 0, 0))) == 0.0


def test_the_shared_volume_of_two_spheres_is_the_lens_of_the_closed_form():
    """Two spheres of radius 5 whose centres are 6 apart share a lens of two caps of height 2."""
    cap = math.pi * 2.0**2 * (3 * 5.0 - 2.0) / 3.0
    found = assembly.shared_volume(sphere(5.0), sphere(5.0, (6.0, 0.0, 0.0)))
    # The spheres are faceted (20,480 triangles each): 0.11 % below the closed form.
    assert found == pytest.approx(2 * cap, rel=2e-3)


def test_the_smallest_distance_is_that_of_the_closed_forms():
    assert assembly.smallest_distance(
        box((10, 10, 10)), box((10, 10, 10), (12.5, 0, 0)), 10.0
    ) == pytest.approx(2.5, abs=1e-12)
    # Corner to corner: the distance is the diagonal of the gap.
    diagonal = assembly.smallest_distance(box((10, 10, 10)), box((10, 10, 10), (11, 12, 13)), 10.0)
    assert diagonal == pytest.approx(math.sqrt(1 + 4 + 9), abs=1e-12)
    assert assembly.smallest_distance(
        sphere(5.0), sphere(5.0, (13.0, 0.0, 0.0)), 10.0
    ) == pytest.approx(3.0, abs=2e-3)
    # Beyond the reach the answer is the reach: "at least that far".
    assert assembly.smallest_distance(box((1, 1, 1)), box((1, 1, 1), (50, 0, 0)), 4.0) == 4.0


def test_the_turn_is_about_x_then_y_then_z():
    quarter_z = assembly.rotation((0.0, 0.0, 90.0))
    assert quarter_z @ np.array([1.0, 0.0, 0.0]) == pytest.approx([0.0, 1.0, 0.0], abs=1e-12)
    both = assembly.rotation(
        (90.0, 0.0, 90.0)
    )  # y -> z about x, and z stays under the turn about z
    assert both @ np.array([0.0, 1.0, 0.0]) == pytest.approx([0.0, 0.0, 1.0], abs=1e-12)


def test_a_mesh_that_is_not_a_closed_solid_cannot_be_placed():
    mesh = trimesh.creation.box(extents=(1, 1, 1))
    mesh.update_faces([index != 0 for index in range(len(mesh.faces))])
    with pytest.raises(CheckFailed, match="its mesh is not one closed solid"):
        solid(mesh)


# --------------------------------------------------------------------------- #
# stacks
# --------------------------------------------------------------------------- #

BASIS = {
    "head_cover_thickness_m": 0.0007,
    "coil_wire_diameter_m": 0.001,
    "coil_wire_centre_to_skin_m": 0.0012,
    "coil_turns_count": 5,
}
STACK = """
    stacks:
      - id: skin-to-wire-centre
        what: from the skin side of the cover to the centre of the coil wire
        total: {basis: coil_wire_centre_to_skin_m}
        tolerance_mm: 0.05
        layers:
          - {id: cover, basis: head_cover_thickness_m}
          - {id: wire-to-its-centre, basis: coil_wire_diameter_m, factor: 0.5}
"""


def stack_outcomes(make_repo, with_basis, context, text=STACK, basis=None):
    root = with_basis(
        make_repo({"cad/head/head.stack.yaml": text}), BASIS if basis is None else basis
    )
    return {
        case.id.split("::", 1)[1]: runner.evaluate(case, context(root), {})
        for case in cad.collect(root)
        if "stack" in case.id
    }


def test_a_stack_read_from_the_design_basis_by_key_closes(make_repo, with_basis, context):
    found = stack_outcomes(make_repo, with_basis, context)
    assert set(found) == {"stack:skin-to-wire-centre"}
    outcome = found["stack:skin-to-wire-centre"]
    assert outcome.status == runner.PASS, outcome.detail
    assert (
        "2 layers add up to 1.200 mm, total 1.200 mm (basis coil_wire_centre_to_skin_m)"
        in outcome.detail
    )


def test_the_fixture_stack_is_the_one_tested_here():
    from conftest import FIXTURES

    committed = (FIXTURES / "cad/stack/head.stack.yaml").read_text(encoding="utf-8")
    assert [line.strip() for line in STACK.strip().splitlines()] == [
        line.strip() for line in committed.splitlines() if not line.startswith("#")
    ]


def test_a_stack_whose_sum_is_off_by_more_than_its_tolerance_fails(make_repo, with_basis, context):
    """The same file against a basis whose cover is 0.1 mm thicker."""
    outcome = stack_outcomes(
        make_repo, with_basis, context, basis={**BASIS, "head_cover_thickness_m": 0.0008}
    )["stack:skin-to-wire-centre"]
    assert outcome.status == runner.FAIL
    assert "the 2 layers add up to 1.300 mm, the total is 1.200 mm" in outcome.detail
    assert "+0.100 mm, allowed +-0.05 mm" in outcome.detail
    assert "cover: 0.800 mm (basis head_cover_thickness_m)" in outcome.detail


def test_a_stack_that_is_too_short_fails_as_well(make_repo, with_basis, context):
    outcome = stack_outcomes(
        make_repo, with_basis, context, basis={**BASIS, "head_cover_thickness_m": 0.0006}
    )["stack:skin-to-wire-centre"]
    assert outcome.status == runner.FAIL
    assert "-0.100 mm, allowed +-0.05 mm" in outcome.detail


def test_a_sum_that_is_off_by_less_than_its_tolerance_passes(make_repo, with_basis, context):
    outcome = stack_outcomes(
        make_repo, with_basis, context, basis={**BASIS, "head_cover_thickness_m": 0.00074}
    )["stack:skin-to-wire-centre"]
    assert outcome.status == runner.PASS, outcome.detail


def test_a_layer_of_zero_thickness_fails_even_if_the_sum_closes(make_repo, with_basis, context):
    text = (
        STACK + "          - {id: glue, mm: 0.0, source: the bond line of the parameter library}\n"
    )
    outcome = stack_outcomes(make_repo, with_basis, context, text=text)["stack:skin-to-wire-centre"]
    assert outcome.status == runner.FAIL
    assert (
        "layer glue is 0 mm thick (the bond line of the parameter library): every layer must be thicker than 0"
        in outcome.detail
    )
    assert "add up to" not in outcome.detail


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "{id: cover, basis: head_cover_thickness_m}",
            "{id: cover, mm: 0.7}",
            "a typed thickness needs 'source'",
        ),
        (
            "{id: cover, basis: head_cover_thickness_m}",
            "{id: cover, basis: head_cover_m}",
            "no number under the key 'head_cover_m'",
        ),
        (
            "{id: cover, basis: head_cover_thickness_m}",
            "{id: cover, basis: coil_turns_count}",
            "is not a length",
        ),
        (
            "{id: cover, basis: head_cover_thickness_m}",
            "{id: cover, basis: head_cover_thickness_m, mm: 0.8}",
            "0.8 mm is written, the design basis has 0.7 mm under head_cover_thickness_m",
        ),
        (
            "tolerance_mm: 0.05",
            "tolerance_mm: -1",
            "'tolerance_mm' must be a number of millimetres, zero or more",
        ),
        ("factor: 0.5", "factor: 0", "'factor' must be a positive number"),
        ("id: wire-to-its-centre", "id: cover", "the id 'cover' is used twice"),
    ],
)
def test_a_malformed_stack_file_has_one_case_that_says_why(
    make_repo, with_basis, context, old, new, problem
):
    assert old in STACK
    found = stack_outcomes(make_repo, with_basis, context, text=STACK.replace(old, new))
    assert set(found) == {"stack"}
    assert found["stack"].status == runner.FAIL and problem in found["stack"].detail


def test_a_typed_layer_with_its_source_and_a_typed_total_are_read(make_repo, with_basis, context):
    text = """
        stacks:
          - id: board
            what: through the board
            total: {mm: 1.6, source: board thickness of the fabrication notes}
            tolerance_mm: 0.01
            layers:
              - {id: copper, mm: 0.07, source: two layers of 35 um}
              - {id: core, mm: 1.53, source: laminate}
    """
    outcome = stack_outcomes(make_repo, with_basis, context, text=text)["stack:board"]
    assert outcome.status == runner.PASS, outcome.detail


# --------------------------------------------------------------------------- #
# the fixture assembly, with the real programs
# --------------------------------------------------------------------------- #


def test_the_fixture_assembly_passes_with_the_real_renderer_and_kernel(
    make_repo, real_basis, copy_fixture, context, real_tool
):
    openscad = real_tool("openscad")
    pytest.importorskip("build123d")
    root = real_basis(make_repo())
    for name in ("block", "plate", "assemblies"):
        copy_fixture(root, f"cad/{name}", f"cad/{name}")
    found = run(root, context(root, openscad=openscad, build123d=["python"]))
    assert {name: o.status for name, o in found.items()} == {
        "interference": runner.PASS,
        "clearance:plate-over-block": runner.PASS,
    }, [o.detail for o in found.values()]
    assert "block and plate: 0.500 mm apart" in found["clearance:plate-over-block"].detail
