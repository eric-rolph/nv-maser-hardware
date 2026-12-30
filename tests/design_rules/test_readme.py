"""The front page says what the repository is, and its numbers are those of the design basis."""

import pytest
import yaml

# What a visitor must learn from the front page before anything else.
STATEMENTS = (
    "Nothing has been built or measured",
    "not a medical device",
    "The probe cannot be built from this repository yet",
    "does not help the images",
    "It does not mean that the design works",
)


@pytest.fixture(scope="module")
def page(repo):
    return (repo / "README.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def numbers(repo):
    text = (repo / "spec" / "design_basis.yaml").read_text(encoding="utf-8")
    document = yaml.safe_load(text)
    return document.get("parameters", document)


@pytest.mark.parametrize("statement", STATEMENTS)
def test_the_front_page_says_what_the_repository_is_not(page, statement):
    assert statement in page


def test_the_front_page_claims_nothing_built(page):
    text = page.replace("Nothing has been built or measured", "").lower()
    for claim in ("has been built", "was built", "has been measured", "was measured", "we built"):
        assert claim not in text, claim


def test_the_numbers_of_the_front_page_are_those_of_the_design_basis(page, numbers):
    cubes = numbers["plate_cube_count"]
    distance = numbers["sys_maser_module_distance_no_can_min_m"]
    push = numbers["mag_half_stack_repulsion_N"]
    face = numbers["safe_face_temperature_max_K"] - 273.15
    table = numbers["safe_pull_to_steel_table_N"]
    for words in (
        f"a plate of {cubes} stock magnet cubes",
        f"comes back down to {numbers['plate_depth_m'][-1] * 1e3:.0f} mm",
        f"twist it with {numbers['safe_torque_in_1p5T_scanner_N_m']:.0f} N m",
        f"more than {numbers['safe_implant_keepout_m']:g} m away from the magnet",
        f"at least {numbers['safe_loose_object_keepout_m']:g} m away from the head",
        f"steel surfaces at least {numbers['safe_use_steel_distance_min_m'] * 1e3:.0f} mm",
        f"at least {distance:g} m from the head",
        f"On a {numbers['sys_tether_length_m']:g} m cable",
        f"push each other apart with {push:g} N",
        f"pass the {face:.0f} \u00b0C limit for skin",
    ):
        assert words in page, words
    assert table > 250 and "a thick steel table with more than 250 N (25 kg)" in page
