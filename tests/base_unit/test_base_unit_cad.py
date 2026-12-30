"""The assembly follows the parameter library, and the made parts fit what they hold."""

from __future__ import annotations

import pytest
import yaml


@pytest.fixture(scope="module")
def placed(repo):
    doc = yaml.safe_load((repo / "cad/assemblies/base_unit/assembly.yaml").read_text(encoding="utf-8"))
    assert doc["interference"] == "all"
    return {part["id"]: part for part in doc["parts"]}


def test_places_are_those_of_the_parameter_library(placed, params):
    p = params
    expected = {
        "mounting-plate": (p.PLATE_X, p.PLATE_Y, p.PLATE_Z),
        "deck": (p.DECK_X, p.DECK_Y, p.DECK_Z),
        "front-panel": (-p.SIDE_T, 0.0, -p.COVER_T),
        "rear-panel": (-p.SIDE_T, p.INNER_D + p.PANEL_T, -p.COVER_T),
        "mains-inlet": (p.INLET_XZ[0] - 13.9, p.INNER_D + p.PANEL_T - 36.0, p.INLET_XZ[1] - 23.4),
        "stop-button": (p.STOP_XZ[0], -p.PANEL_T, p.STOP_XZ[1]),
    }
    for name, place in p.PLACES.items():
        if name in p.TERMINALS_TO_THE_BACK:  # turned by 180 degrees about its corner
            place = (place[0] + p.G5[0], place[1] + p.G5[1], place[2])
        expected[name.replace("_", "-")] = place
    for n, (x, y) in enumerate(p.POST_XY):
        expected[f"post-{n + 1}"] = (x, y, p.PLATE_Z + p.PLATE_T)
    left = p.TETHER_XZ[0] - p.CLAMP[0] / 2
    expected["clamp-base"] = (left, 0.0, p.TETHER_XZ[1] - p.CLAMP_GAP / 2 - p.CLAMP_BASE_H)
    expected["clamp-cap"] = (left, 0.0, p.TETHER_XZ[1] + p.CLAMP_GAP / 2)
    assert set(expected) | {"enclosure"} == set(placed)
    for name, place in expected.items():
        assert placed[name]["at"] == pytest.approx(place, abs=0.03), name


def test_the_deck_is_clear_of_the_earthed_plate(params):
    assert params.DECK_STANDOFF >= 8.0
    assert params.TETHER_HOLE_D - params.TETHER_OD >= 10.0  # 5 mm of air round the jacket


def test_the_clamp_closes_on_the_jacket(params):
    # The two halves touch the jacket before they touch each other.
    assert params.CLAMP_BORE_D < params.TETHER_OD < params.CLAMP_BORE_D + params.CLAMP_GAP


def test_screw_holes_match_the_makers_drawings(params):
    for name in ("supply_gradient", "supply_rf", "supply_console"):
        holes = params.supply_holes(name)
        x, y, _z = params.PLACES[name]
        assert max(h[0] for h in holes) - min(h[0] for h in holes) == pytest.approx(4.5 * 25.4)
        assert max(h[1] for h in holes) - min(h[1] for h in holes) == pytest.approx(3.0 * 25.4)
        assert all(x < h[0] < x + params.G5[0] and y < h[1] < y + params.G5[1] for h in holes)
        # The first pair stands 1.0 in behind the terminal face, whichever way it looks.
        face = y + params.G5[1] if name in params.TERMINALS_TO_THE_BACK else y
        assert min(abs(h[1] - face) for h in holes) == pytest.approx(25.4)


def test_the_bucking_transformer_stands_on_its_makers_holes(params):
    holes = params.bucking_transformer_holes()
    assert len(holes) == 2 and holes[1][0] - holes[0][0] == pytest.approx(2.812 * 25.4)
    x, y, _z = params.PLACES["transformer_buck"]
    assert all(x < h[0] < x + params.BUCK[0] and y < h[1] < y + params.BUCK[1] for h in holes)


def test_the_boards_of_the_other_package_have_their_room_and_holes(params):
    for name in ("safety_board", "gain_board"):
        assert len(params.reserved_board_holes(name)) == 4
