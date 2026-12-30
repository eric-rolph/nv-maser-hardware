"""Mesh analysis on solids whose answer is known by construction."""

import numpy as np
import pytest
import trimesh

from hwcheck import mesh


def box(size, at=(0.0, 0.0, 0.0)):
    solid = trimesh.creation.box(extents=size)
    solid.apply_translation(at)
    return solid


def cavity(size, at=(0.0, 0.0, 0.0)):
    """The inside-out surface of a box: what a sealed void looks like."""
    surface = box(size, at)
    surface.invert()
    return surface


def join(*parts):
    return trimesh.util.concatenate(parts)


def test_a_cube_is_one_watertight_body():
    report = mesh.analyse(box((10, 20, 30)))
    assert (report.bodies, report.enclosed_voids, report.degenerate_shells) == (1, 0, 0)
    assert report.watertight and report.winding_consistent
    assert report.volume_cm3 == pytest.approx(6.0)
    assert report.size_mm == pytest.approx((10, 20, 30))
    assert report.mass_g(1.2) == pytest.approx(7.2)


def test_two_separate_cubes_are_two_bodies():
    report = mesh.analyse(join(box((10, 10, 10)), box((5, 5, 5), at=(30, 0, 0))))
    assert (report.bodies, report.enclosed_voids) == (2, 0)
    assert report.body_volumes_cm3() == pytest.approx([0.125, 1.0])


def test_a_sealed_cavity_is_an_enclosed_void():
    report = mesh.analyse(join(box((20, 20, 20)), cavity((10, 10, 10))))
    assert (report.bodies, report.enclosed_voids) == (1, 1)
    assert report.watertight
    assert report.void_volumes_cm3() == pytest.approx([1.0])
    assert report.volume_cm3 == pytest.approx(8.0 - 1.0)


def test_a_loose_piece_inside_a_cavity_is_a_second_body():
    report = mesh.analyse(join(box((20, 20, 20)), cavity((10, 10, 10)), box((2, 2, 2))))
    assert (report.bodies, report.enclosed_voids) == (2, 1)


def test_a_surface_with_a_missing_face_is_not_watertight():
    solid = box((10, 10, 10))
    solid.update_faces(np.arange(len(solid.faces)) != 0)
    assert not mesh.analyse(solid).watertight


def test_cubes_that_touch_along_an_edge_stay_two_shells_and_are_not_watertight():
    # Four faces meet in the shared edge: no printer can make that edge.
    touching = join(box((10, 10, 10)), box((10, 10, 10), at=(10, 10, 0)))
    touching.merge_vertices()
    report = mesh.analyse(touching)
    assert report.bodies == 2
    assert not report.watertight


def test_results_do_not_depend_on_face_order_or_triangulation():
    solid = join(box((20, 20, 20)), cavity((10, 10, 10)))
    shuffled = solid.copy()
    order = np.random.default_rng(1).permutation(len(shuffled.faces))
    shuffled.update_faces(order)
    finer = solid.subdivide()
    for other in (shuffled, finer):
        a, b = mesh.analyse(solid), mesh.analyse(other)
        assert (a.bodies, a.enclosed_voids, a.watertight) == (
            b.bodies,
            b.enclosed_voids,
            b.watertight,
        )
        assert a.volume_mm3 == pytest.approx(b.volume_mm3)
        assert a.size_mm == pytest.approx(b.size_mm)


def test_point_inside_tells_material_from_air_and_from_a_cavity():
    solid = join(box((20, 20, 20)), cavity((10, 10, 10)))
    assert mesh.point_inside(solid, (8, 0, 0))
    assert not mesh.point_inside(solid, (0, 0, 0))  # in the cavity
    assert not mesh.point_inside(solid, (30, 0, 0))  # outside


def test_a_path_through_a_bore_is_clear_and_a_path_through_the_wall_is_not():
    tube = trimesh.creation.annulus(r_min=5.0, r_max=10.0, height=40.0)
    assert mesh.path_obstructions(tube, (0, 0, -30), (0, 0, 30)) == []
    assert mesh.path_obstructions(tube, (0, 0, -30), (0, 0, 30), radius_mm=4.0) == []
    blocked = mesh.path_obstructions(tube, (20, 0, 0), (0, 0, 0))
    assert blocked == ["centre line: blocked by material 10.00 mm from the start"]


def test_a_path_too_wide_for_the_bore_is_blocked_on_its_outer_lines_only():
    tube = trimesh.creation.annulus(r_min=5.0, r_max=10.0, height=40.0)
    problems = mesh.path_obstructions(tube, (0, 0, -30), (0, 0, 30), radius_mm=7.0)
    assert problems == ["8 of 8 lines at radius 7 mm: blocked by material 10.00 mm from the start"]


def test_a_path_that_starts_in_material_is_reported_as_such():
    problems = mesh.path_obstructions(box((10, 10, 10)), (0, 0, 0), (0, 0, 20))
    assert problems == ["centre line: the start point lies inside material"]


def test_material_along_a_line_measures_wall_thickness():
    tube = trimesh.creation.annulus(r_min=5.0, r_max=10.0, height=40.0)
    assert mesh.material_along(tube, (20, 0, 0), (0, 0, 0)) == pytest.approx(5.0, abs=0.05)
    assert mesh.material_along(tube, (0, 0, -30), (0, 0, 30)) == 0.0
    assert mesh.material_along(box((10, 10, 10)), (0, 0, 0), (0, 0, 20)) == pytest.approx(5.0)


def test_a_binary_stl_round_trip_gives_the_same_report(tmp_path):
    solid = join(box((20, 20, 20)), cavity((10, 10, 10)))
    path = tmp_path / "part.stl"
    solid.export(path)
    loaded, report = mesh.load_and_analyse(path)
    assert (report.bodies, report.enclosed_voids, report.watertight) == (1, 1, True)
    assert report.volume_cm3 == pytest.approx(7.0)
    assert len(loaded.faces) == len(solid.faces)


def test_a_file_without_triangles_is_refused(tmp_path):
    path = tmp_path / "empty.stl"
    path.write_text("solid empty\nendsolid empty\n", encoding="utf-8")
    with pytest.raises(mesh.MeshError):
        mesh.load(path)
