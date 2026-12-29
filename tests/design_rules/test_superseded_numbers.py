"""No text names a number of the retired concept outside a paragraph marked as history.

The four numbers stand for the four claims that the design basis withdrew: a
maser at 50 mT and 1.47 GHz, a shield of 61.2 dB around it, and laser eyewear
of optical density 7 without a derivation.

A design file states such a number in SI units, with an exponent or as the
value of a name, so those spellings are looked for as well as the ones of
prose: 0.05 T, 5e-2 T, ``b0_T = 0.05``, 1.47e9, 1470e6, 1470000000.
"""

import re

import pytest
from rules_support import HISTORY, HISTORY_ENDS, HISTORY_FROM, unmarked_hits

# 0.05 written as a value: 0.05, 0.050, 5e-2, 50e-3.
_FIFTIETH = r"(?:0\.050*|5(?:\.0+)?[eE]-0?2|50(?:\.0+)?[eE]-0?3)"
SUPERSEDED = {
    "50 mT": re.compile(
        # prose: 50 mT, 50.0 mT, 50 millitesla
        r"(?<![\d.,])50(?:\.0+)?\s?(?:mT|(?i:millitesla))\b"
        # SI: 0.05 T, 0.050 tesla, 5e-2 T (not 0.05 T/m, a gradient)
        rf"|(?<![\w.,]){_FIFTIETH}\s?(?:T|(?i:tesla))\b(?!/)"
        # the value of a name that says it is a field in tesla: b0_T = 0.05
        rf"|(?i:\b(?:b_?0\w*|\w+_T|\w*tesla\w*)(?:\s*[:=]\s*|\s+)){_FIFTIETH}(?![\w.]*\d)"
    ),
    "1.47 GHz": re.compile(
        r"(?<![\d.,])1[.,]47\d?\s?(?:GHz|(?i:gigahertz))\b"
        r"|(?<![\d.,])1[ ,]?470\s?(?:MHz|(?i:megahertz))\b"
        # in hertz: 1.47e9, 1470e6, 1470000000, 1_470_000_000
        r"|(?<![\w.,])1\.470*[eE]\+?0?9\b"
        r"|(?<![\w.,])1470(?:\.0+)?[eE]\+?0?6\b"
        r"|(?<![\w.,])1[_,]?470[_,]?000[_,]?000(?![\w.]*\d)"
    ),
    "61.2 dB": re.compile(r"(?<![\d.,])61\.2\s?dB\b"),
    "OD7": re.compile(r"\bOD\s?-?7\b\+?|(?i:optical density (?:of )?7\b)"),
}
# Not looked at: the vendored design basis and exports, which are never edited
# here and tell the history themselves, and these tests, which name the numbers.
EXEMPT = ("spec/", "tests/design_rules/")


def test_no_text_file_names_a_superseded_number_outside_history(texts):
    found = []
    for name, text in sorted(texts.items()):
        if name.startswith(EXEMPT):
            continue
        for label, pattern in SUPERSEDED.items():
            found += [
                f"{name}:{line}: {match!r} ({label})"
                for line, match in unmarked_hits(text, pattern)
            ]
    assert found == [], (
        "numbers of the retired concept outside a paragraph marked as history "
        f"({HISTORY!r} in the paragraph, or after a line with {HISTORY_FROM!r}): {found}"
    )


@pytest.mark.parametrize(
    ("text", "label", "count"),
    [
        ("The magnet gives 50 mT at the diamond.", "50 mT", 1),
        ("B0 = 50.0 mT, cavity at 1.470 GHz (1470 MHz).", "50 mT", 1),
        ("B0 = 50.0 mT, cavity at 1.470 GHz (1470 MHz).", "1.47 GHz", 2),
        ("Shielding of 61.2 dB.", "61.2 dB", 1),
        ("Wear OD7+ goggles; OD 7 or more; an optical density of 7.", "OD7", 3),
        # the spellings of a design file: SI units, exponents, the value of a name
        ("B0 = 0.05 T, cavity at 1.47e9 Hz, 50 millitesla.", "50 mT", 2),
        ("B0 = 0.05 T, cavity at 1.47e9 Hz, 50 millitesla.", "1.47 GHz", 1),
        ("0.050 T; 5e-2 T; 50.0e-3 tesla; 0.05 Tesla", "50 mT", 4),
        ("b0_T = 0.05\nB0_TESLA: 5e-2\n#define B0_T 0.050f\nfield_T=0.05;", "50 mT", 4),
        ("f = 1.470e9; F0_HZ 1470e6; 1470000000; 1_470_000_000; 1.47 gigahertz", "1.47 GHz", 5),
        ("1470 megahertz", "1.47 GHz", 1),
        # numbers of the design basis that only look alike
        ("69 to 51 mT at 5 to 20 mm; 452.10 mT; 150 mT; 0.50 mT; 10 to 50 uT.", "50 mT", 0),
        ("0.05 mm joint; 0.05 T/m; 0.0513 T; 0.452 T; 0.5 T; 0.050 mm; 5e-2 mm", "50 mT", 0),
        ("joint_m: 0.05\nb0_T: 0.0513\nb0_T = 0.452096\ngap_T_per_m = 0.05", "50 mT", 0),
        ("9.800 GHz; 11.47 GHz; 21.470 MHz.", "1.47 GHz", 0),
        ("9.8e9; 2.94e6; 1.47e6; 11.47e9; 14700000000; 1470000", "1.47 GHz", 0),
        ("161.2 dB; 61.25 dBm is not written here.", "61.2 dB", 0),
        ("optical density 4; OD 4; ODMR line; OD70.", "OD7", 0),
    ],
)
def test_the_patterns_find_the_numbers_and_only_them(text, label, count):
    assert len(SUPERSEDED[label].findall(text)) == count


def test_a_marker_exempts_its_paragraph_and_nothing_else():
    pattern = SUPERSEDED["50 mT"]
    text = (
        "The old concept ran at 50 mT.\n"  # line 1: not marked
        "\n"
        "<!-- hwcheck: history -->\n"
        "The old concept ran at 50 mT,\n"  # marked paragraph
        "which is below the crossing.\n"
        "\n"
        "Again 50 mT.\n"  # line 7: not marked
    )
    assert unmarked_hits(text, pattern) == [(1, "50 mT"), (7, "50 mT")]


def test_a_section_marker_exempts_what_follows_until_it_ends():
    pattern = SUPERSEDED["50 mT"]
    text = (
        "Now: 50 mT.\n"
        "\n"
        f"# {HISTORY_FROM}\n"
        "\n"
        "Then: 50 mT.\n"
        "\n"
        "And 50 mT again.\n"
        "\n"
        f"# {HISTORY_ENDS}\n"
        "\n"
        "Now again: 50 mT.\n"
    )
    assert unmarked_hits(text, pattern) == [(1, "50 mT"), (11, "50 mT")]
    assert unmarked_hits(text.replace(f"# {HISTORY_ENDS}\n", ""), pattern) == [(1, "50 mT")]


def test_the_pages_of_the_retired_concept_are_marked_and_still_checked_above_the_mark(repo):
    """The banner itself is not history: it must not repeat the old numbers."""
    for name in (
        "README.md",
        "AGENTS.md",
        "docs/SUBSYSTEMS.md",
        "docs/plans/phase0-1-build-plan.md",
    ):
        text = (repo / name).read_text(encoding="utf-8")
        assert text.count(HISTORY_FROM) == 1, name
        above = text.split(HISTORY_FROM)[0]
        for label, pattern in SUPERSEDED.items():
            assert not pattern.search(above), f"{name}: {label} above the history mark"
