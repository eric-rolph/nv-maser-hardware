"""The pages that still describe the retired concept say so, with a dated note at their head."""

import pytest
from rules_support import HISTORY_FROM

# What the note must say (the rebuild plan, and section 4.13 of the system memo
# of the design basis: 'what both repositories must say').
STATEMENTS = (
    "Note of 2026-12-29",
    "research design, not a medical device",
    "Nothing has been built or measured",
    "The maser is not in the head and gives no imaging benefit",
    "superseded by the vendored design basis",
    "spec/design_basis.yaml",
    "return in later packages",
)
PAGES = ("README.md", "AGENTS.md", "docs/SUBSYSTEMS.md", "docs/plans/phase0-1-build-plan.md")
# Pages of other packages that carry numbers of the retired concept: a short note and the mark.
OTHER_PAGES = (
    "calibration/README.md",
    "calibration/FORMAT.md",
    "docs/research/diamond-and-cavity-sourcing.md",
)


@pytest.mark.parametrize("name", PAGES)
def test_the_note_stands_at_the_head_and_says_what_changed(repo, name):
    text = (repo / name).read_text(encoding="utf-8")
    note, _, rest = text.partition(HISTORY_FROM)
    assert rest, f"{name}: no history mark"
    assert len(note.splitlines()) <= 20, "the note comes directly under the title"
    for statement in STATEMENTS:
        assert statement in note, f"{name}: the note does not say '{statement}'"


@pytest.mark.parametrize("name", OTHER_PAGES)
def test_other_pages_of_the_retired_concept_are_marked(repo, name):
    note, _, rest = (repo / name).read_text(encoding="utf-8").partition(HISTORY_FROM)
    assert (
        rest and "Note of 2026-12-29" in note and "superseded by the vendored design basis" in note
    )


@pytest.mark.parametrize("name", [*PAGES, *OTHER_PAGES])
def test_a_note_claims_nothing_built(repo, name):
    note = (repo / name).read_text(encoding="utf-8").partition(HISTORY_FROM)[0].lower()
    for claim in ("has been built", "was built", "has been measured", "was measured", "validated"):
        assert claim not in note.replace("nothing has been built or measured", ""), name
