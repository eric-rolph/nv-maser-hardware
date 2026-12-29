"""The route of machined parts: a solid of the kernel, its STEP file and ::step.

These tests run the real kernel (build123d) on the fixture plate. Where the
kernel is not installed they are skipped, or fail under ``--require-tools``,
as the gate treats a missing tool.
"""

import math

import pytest

from hwcheck import brep, cad, runner
from hwcheck.core import ToolMissing
from hwcheck.pytest_plugin import require_tools
from hwcheck.tools import ToolLocator

VOLUME_MM3 = 40.0 * 24.0 * 6.0 - math.pi * 4.0**2 * 6.0


@pytest.fixture(scope="module")
def kernel(request):
    try:
        ToolLocator().command(brep.KERNEL)
    except ToolMissing as exc:
        if require_tools(request.config):
            pytest.fail(f"a required tool is missing: {exc}", pytrace=False)
        pytest.skip(str(exc))
    import build123d

    return build123d


@pytest.fixture
def plate(kernel, make_repo, real_basis, copy_fixture):
    root = real_basis(make_repo())
    copy_fixture(root, "cad/plate", "cad/plate")
    return root


def outcomes(root, ctx, only=None):
    return {
        case.id.split("::", 1)[1]: runner.evaluate(case, ctx, {})
        for case in cad.collect(root)
        if "plate" in case.id and (only is None or case.id.split("::", 1)[1] in only)
    }


def write_step(kernel, path, *, bore_radius=4.0, bore_at=(20.0, 12.0), second=False):
    """A plate like the fixture's, with a changed bore, written as STEP."""
    centre = kernel.Pos(20.0, 12.0, 3.0)
    solid = centre * kernel.Box(40.0, 24.0, 6.0) - kernel.Pos(*bore_at, 3.0) * kernel.Cylinder(
        bore_radius, 6.0
    )
    if second:
        solid = kernel.Compound(
            children=[solid, kernel.Pos(100.0, 0.0, 0.0) * kernel.Box(1.0, 1.0, 1.0)]
        )
    kernel.export_step(solid, str(path))


def test_the_fixture_plate_passes_every_case(plate, context):
    found = outcomes(plate, context(plate, build123d=["python"]))
    assert {name: o.status for name, o in found.items() if o.status != runner.PASS} == {}, [
        o.detail for o in found.values() if o.status != runner.PASS
    ]
    assert {
        "expectations",
        "render",
        "bodies",
        "volume_cm3",
        "clear_path:bore",
        "outputs",
        "drawing",
        "step",
    } <= set(found)
    assert "1 solid, 7 faces" in found["step"].detail
    # The mesh that the generator writes is fine enough for the comparison of volumes.
    assert found["step"].data["volume_cm3"] == pytest.approx(VOLUME_MM3 / 1000.0, rel=1e-6)
    assert "written by its generator" in found["render"].detail
    # The STEP file and the mesh are compared as solids, not byte for byte.
    assert (
        "plate.drawing.svg" in found["content"].detail
        and "plate.step" not in found["content"].detail
    )


def test_a_step_file_whose_volume_is_one_per_cent_off_is_not_the_current_model(
    plate, context, kernel
):
    """The bore is 0.35 mm wider in radius: size and centre of mass stay, the volume drops by 1 %."""
    radius = math.sqrt(16.0 + 0.01 * VOLUME_MM3 / (math.pi * 6.0))
    write_step(kernel, plate / "cad/plate/plate.step", bore_radius=radius)
    outcome = outcomes(plate, context(plate, build123d=["python"]), only={"step"})["step"]
    assert outcome.status == runner.FAIL
    assert "(-1.00 %, allowed 0.1 %): the STEP file is not the current model" in outcome.detail


def test_a_step_file_within_a_twentieth_of_a_per_cent_is_the_current_model(plate, context, kernel):
    radius = math.sqrt(16.0 + 0.0005 * VOLUME_MM3 / (math.pi * 6.0))
    write_step(kernel, plate / "cad/plate/plate.step", bore_radius=radius)
    outcome = outcomes(plate, context(plate, build123d=["python"]), only={"step"})["step"]
    assert outcome.status == runner.PASS, outcome.detail


def test_a_step_file_with_a_moved_feature_is_found_by_its_centre_of_mass(plate, context, kernel):
    write_step(kernel, plate / "cad/plate/plate.step", bore_at=(26.0, 12.0))
    outcome = outcomes(plate, context(plate, build123d=["python"]), only={"step"})["step"]
    assert outcome.status == runner.FAIL
    assert "a feature has moved since the STEP file was written" in outcome.detail


def test_a_step_file_with_two_solids_is_refused(plate, context, kernel):
    write_step(kernel, plate / "cad/plate/plate.step", second=True)
    outcome = outcomes(plate, context(plate, build123d=["python"]), only={"step"})["step"]
    assert outcome.status == runner.FAIL
    assert "holds 2 solids, expected exactly 1" in outcome.detail


def test_a_machined_part_without_a_step_file_is_not_finished(plate, context):
    (plate / "cad/plate/plate.step").unlink()
    outcome = outcomes(plate, context(plate, build123d=["python"]), only={"step"})["step"]
    assert outcome.status == runner.FAIL
    assert "not finished: no STEP file plate.step beside the model" in outcome.detail
    assert "a part made by cnc-plastic goes to the shop as a solid" in outcome.detail


def test_a_file_that_only_has_the_name_of_a_step_file_is_refused(plate, context):
    (plate / "cad/plate/plate.step").write_text("solid plate\n", encoding="utf-8")
    outcome = outcomes(plate, context(plate, build123d=["python"]), only={"step"})["step"]
    assert outcome.status == runner.FAIL and "is not a STEP file" in outcome.detail


@pytest.mark.parametrize("required", [False, True])
def test_without_the_kernel_the_cases_are_blocked_and_never_passed(plate, context, required):
    """The generator, the mesh and the STEP file all need the kernel."""
    found = outcomes(plate, context(plate, require_tools=required))
    blocked = {"content", "byte-identical", "render", "bodies", "drawing", "step"}
    wanted = runner.FAIL if required else runner.SKIP
    assert {name: found[name].status for name in blocked} == dict.fromkeys(blocked, wanted)
    assert all("build123d" in found[name].detail for name in blocked)
    assert found["expectations"].status == runner.PASS
    generated = runner.evaluate(
        next(c for c in cad.collect(plate) if c.id == "cad::generated-files"),
        context(plate, require_tools=required),
        {},
    )
    assert generated.status == wanted


def test_a_machined_process_needs_a_step_file_whatever_draws_the_model(
    make_repo, with_basis, context
):
    """A .scad model that declares a machined process has a ::step case, and no STEP file."""
    root = with_basis(
        make_repo(
            {
                "cad/part/part.scad": "cube(1);\n",
                "cad/part/part.expect.yaml": """
                    material: aluminium
                    density_g_cm3: 2.7
                    process: cnc-metal
                    tolerance_mm: 0.1
                    min_wall_mm: 1.0
                    min_feature_mm: 1.0
                    outputs: [drawing]
                    expect:
                      watertight: true
                      bodies: 1
                      enclosed_voids: 0
                      bounding_box_mm: [1.0, 1.0, 1.0]
                      mass_g: [0.0, 1.0]
                    bom: {waived: test part}
                """,
            }
        )
    )
    case = next(c for c in cad.collect(root) if c.id == "cad/part/part.scad::step")
    outcome = runner.evaluate(case, context(root), {})
    assert (
        outcome.status == runner.FAIL and "not finished: no STEP file part.step" in outcome.detail
    )


def test_a_model_of_the_kernel_route_is_found_by_its_expectation_file(make_repo):
    root = make_repo(
        {
            "cad/part/bracket.expect.yaml": "x: 1\n",
            "cad/part/old.scad": "cube(1);\n",
            "cad/part/old.expect.yaml": "x: 1\n",
        }
    )
    assert [p.name for p in cad.models(root)] == ["bracket.step", "old.scad"]
    assert [p.name for p in cad.scad_models(root)] == ["old.scad"]


def test_two_step_files_of_one_solid_are_the_same_whatever_their_time_stamp(kernel, tmp_path):
    one, other, third = tmp_path / "a.step", tmp_path / "b.step", tmp_path / "c.step"
    box = kernel.Box(10.0, 20.0, 30.0)
    kernel.export_step(box, str(one), timestamp="2001-01-01T00:00:00")
    kernel.export_step(box, str(other), timestamp="2002-02-02T00:00:00")
    kernel.export_step(kernel.Box(10.0, 20.0, 30.001), str(third))
    assert one.read_bytes() != other.read_bytes()
    assert brep.same_solid(one, other)
    assert not brep.same_solid(one, third)


def test_the_library_writes_the_same_step_file_twice_and_a_fine_mesh(kernel, tmp_path):
    from cadlib import brep as route

    solid = kernel.Cylinder(5.0, 20.0)
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    written = route.export(solid, first, "rod")
    route.export(solid, second, "rod")
    assert (first / "rod.step").read_bytes() == (second / "rod.step").read_bytes()
    assert written["volume_mm3"] == pytest.approx(math.pi * 25.0 * 20.0, rel=1e-9)
    import trimesh

    mesh = trimesh.load_mesh(str(first / "rod.stl"))
    # Validation of the mesh density: a cylinder, the worst case, against its closed form.
    assert mesh.volume == pytest.approx(math.pi * 25.0 * 20.0, rel=5e-4)
    with pytest.raises(ValueError, match="a part is one solid, this shape holds 2"):
        route.export(kernel.Compound(children=[solid, kernel.Pos(50, 0, 0) * solid]), first, "two")


def test_a_view_is_a_projection_in_the_coordinates_of_the_part(kernel):
    """An L-shaped part: the tower stands at low x, so a mirrored view would show."""
    from cadlib import brep as route

    part = kernel.Pos(20, 10, 2.5) * kernel.Box(40, 20, 5) + kernel.Pos(5, 10, 12.5) * kernel.Box(
        10, 20, 15
    )
    visible, hidden = route.view_edges(part, "front")
    assert hidden == []
    assert [(0.0, 20.0), (10.0, 20.0)] in visible and [(10.0, 5.0), (40.0, 5.0)] in visible
    points = [p for line in visible for p in line]
    assert (min(x for x, _ in points), max(x for x, _ in points)) == (0.0, 40.0)
    top, _ = route.view_edges(part, "top")
    assert [(10.0, 0.0), (10.0, 20.0)] in top
    right, _ = route.view_edges(part, "right")
    assert {y for line in right for _, y in line} == {0.0, 5.0, 20.0}
    loops = route.section_loops(part, "XZ", offset_mm=-10.0)
    assert len(loops) == 1 and sorted(loops[0]) == sorted(
        [(0.0, 0.0), (40.0, 0.0), (40.0, 5.0), (10.0, 5.0), (10.0, 20.0), (0.0, 20.0)]
    )
