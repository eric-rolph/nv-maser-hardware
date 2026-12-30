"""The collector lets the light reach the detector and lets none out."""

import detect_support  # noqa: F401  # isort: skip - it sets the path of the scripts
import detect_params as params
import numpy as np
import pytest

from hwcheck import mesh, spec

bd = pytest.importorskip("build123d")

import generate_collector  # noqa: E402
import generate_probe  # noqa: E402

C = params.COLLECTOR


def escapes(part, tmp_path, count: int = 4000) -> int:
    """Rays from the axis inside the body that leave it other than by its two ports.

    The front port ends in the beam tube; the back port is closed by the housing of the
    detector, which is wider than the bore.
    """
    from cadlib import brep

    brep.export(part, tmp_path, "body")
    triangles = np.asarray(mesh.load(tmp_path / "body.stl").triangles)
    rng = np.random.default_rng(1)
    z = rng.uniform(-C["spigot_length"], C["length"], count)
    direction = rng.normal(size=(count, 3))
    direction /= np.linalg.norm(direction, axis=1)[:, None]
    out = 0
    for z0, d in zip(z, direction, strict=True):
        start = np.array([0.0, 0.0, z0])
        if len(mesh.segment_hits(triangles, start, start + 200 * d)):
            continue
        plane = C["length"] if d[2] > 0 else -C["spigot_length"]
        at = start + d * (plane - z0) / d[2] if d[2] else start + 1e9 * d
        radius = C["thread_bore"] / 2 if d[2] > 0 else C["spigot_id"] / 2
        out += np.hypot(at[0], at[1]) > radius + 0.05
    return out


def test_no_straight_path_leads_from_the_axis_to_the_outside(tmp_path):
    assert escapes(generate_collector.solid(), tmp_path) == 0


def test_the_ray_test_finds_a_hole_in_the_wall(tmp_path):
    drilled = generate_collector.solid() - bd.Pos(12, 0, 20) * bd.Rot(0, 90, 0) * bd.Cylinder(3, 20)
    assert escapes(drilled, tmp_path) > 0


def test_the_detector_closes_the_back_and_the_joint_overlaps():
    assert min(params.PARTS["detector"]["body_mm"][:2]) > C["thread_bore"] + 2 * 5
    assert C["spigot_length"] >= spec.load().value("laser_joint_overlap_min_m") * 1000
    assert C["spigot_od"] < params.PORT_BORE_MM


def test_the_probe_reaches_every_point_of_the_map(tmp_path):
    air = generate_probe.check_travel()
    assert air == pytest.approx(23.4 / 2 - 6.5 - 1.55 * 2**0.5, abs=1e-6)
    # the clamp stays outside the magnet, whose length is mag_length_m
    assert params.ADAPTER["z"] > spec.load().value("mag_length_m") * 500 + 50


def test_the_board_fits_the_stem_and_reaches_the_former():
    board, stem, former = params.BOARD, params.STEM, params.FORMER
    assert np.hypot(board["width"] / 2, board["thickness"] / 2) < stem["id"] / 2 - 0.2
    assert board["thickness"] * 1.1 < former["slot_width"]
    front = former["nose_length"] / 2 + former["spigot_length"] - former["slot_depth"]
    back = former["nose_length"] / 2 + stem["length"]
    # both jacks stand behind the end of the stem (J1 at 154 mm along the board, body 6.5 mm)
    assert front + 154.0 - 3.25 > back
