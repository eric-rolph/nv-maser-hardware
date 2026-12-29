"""The case spec::change-requests: a request has the form that the orchestrator reads."""

import pytest

from hwcheck import runner, spec

GOOD = """
    id: CR-hw-head-mech-01
    package: hw-head-mech
    date: 2026-12-30
    kind: design
    target: cad/assemblies/head_stack/head.stack.yaml
    title: The stack does not close
    finding: The layers add up to more than the total.
    evidence:
      - where: "cad/assemblies/head_stack/head.stack.yaml::stack:skin-to-magnet"
        shows: "0.4 mm over the total"
    proposal: Move the magnet face back.
    touches: [REQ-PLT-004]
    status: open
"""
BASIS = {"requirements": {"REQ-PLT-004": {"value": "magnet face behind the skin"}}}


def outcome(make_repo, with_basis, context, files):
    root = with_basis(
        make_repo({f"spec/change-requests/{name}": text for name, text in files.items()}), BASIS
    )
    case = next(c for c in spec.collect(root) if c.id == "spec::change-requests")
    return runner.evaluate(case, context(root), {})


def test_a_request_in_the_format_passes_and_is_counted(make_repo, with_basis, context):
    found = outcome(
        make_repo, with_basis, context, {"CR-hw-head-mech-01.yaml": GOOD, "README.md": "# page\n"}
    )
    assert found.status == runner.PASS and found.detail == "1 change requests: 1 open"


def test_a_repository_without_the_folder_has_no_such_case(make_repo, with_basis):
    assert "spec::change-requests" not in [c.id for c in spec.collect(with_basis(make_repo()))]


@pytest.mark.parametrize(
    ("name", "old", "new", "problem"),
    [
        (
            "CR-head-1.yaml",
            "",
            "",
            "a change request is named CR-<package>-<nn>.yaml, with two digits",
        ),
        ("CR-hw-head-mech-02.yaml", "", "", "'id' must be the name of the file without its suffix"),
        (
            "CR-hw-procedures-01.yaml",
            "id: CR-hw-head-mech-01",
            "id: CR-hw-procedures-01",
            "'package' must be the package of the file name, one of the plan",
        ),
        (
            "CR-hw-head-mech-01.yaml",
            "kind: design",
            "kind: wish",
            "'kind' must be one of basis, design, plan",
        ),
        (
            "CR-hw-head-mech-01.yaml",
            "status: open",
            "status: done",
            "'status' must be one of open, accepted, declined, applied",
        ),
        (
            "CR-hw-head-mech-01.yaml",
            "date: 2026-12-30",
            "date: yesterday",
            "'date' must be YYYY-MM-DD",
        ),
        (
            "CR-hw-head-mech-01.yaml",
            "touches: [REQ-PLT-004]",
            "touches: [REQ-PLT-999]",
            "no requirement of the design basis: REQ-PLT-999",
        ),
        (
            "CR-hw-head-mech-01.yaml",
            '        shows: "0.4 mm over the total"\n',
            "",
            "'evidence' must list at least one {where, shows}",
        ),
        (
            "CR-hw-head-mech-01.yaml",
            "    proposal: Move the magnet face back.\n",
            "",
            "must hold exactly the keys of the format (missing ['proposal'], unknown [])",
        ),
        (
            "CR-hw-head-mech-01.yaml",
            "title: The stack does not close",
            "title: ''",
            "'title' must be text",
        ),
    ],
)
def test_a_request_that_is_not_in_the_format_fails(
    make_repo, with_basis, context, name, old, new, problem
):
    assert old in GOOD
    found = outcome(make_repo, with_basis, context, {name: GOOD.replace(old, new)})
    assert found.status == runner.FAIL and problem in found.detail


def test_the_example_of_the_page_is_a_request_in_the_format():
    from conftest import REPO

    page = (REPO / spec.CHANGE_REQUESTS_DIR / "README.md").read_text(encoding="utf-8")
    example = page[page.index("```yaml\n") + 8 : page.index("```\n\n| `kind`")]
    basis = {"requirements": {"REQ-PLT-004": {}, "REQ-RFC-002": {}}}
    assert spec.change_request_problems("CR-hw-head-mech-01.yaml", example, basis) == []
