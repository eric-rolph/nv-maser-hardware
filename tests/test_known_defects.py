"""The known-defect list is well formed and names only cases that exist.

Together with the strict xfail markers this keeps the list honest in both
directions: an entry whose case passes fails the gate (strict), and an entry
whose artefact was removed fails here.
"""

from hwcheck import known, runner

AUDIT_AREAS = {"hw-mech", "hw-electronics", "cross-repo"}


def test_every_entry_names_a_case_that_exists(repo, known_defects):
    stale = runner.stale_entries(runner.collect(repo), known_defects)
    assert not stale, (
        f"{known.REGISTRY_PATH} lists cases that no longer exist; delete these entries: {stale}"
    )


def test_every_entry_cites_an_audit_area(known_defects):
    wrong = {e.case_id: e.source for e in known_defects.values() if e.source not in AUDIT_AREAS}
    assert not wrong, f"'source' must be one of {sorted(AUDIT_AREAS)}: {wrong}"


def test_reasons_have_the_agreed_form(known_defects):
    for entry in known_defects.values():
        assert entry.reason == f"AUDIT: {entry.audit}; replaced by a later package"
        assert entry.audit == entry.audit.strip() and "\n" not in entry.audit
