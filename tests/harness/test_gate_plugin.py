"""The gate itself: how pytest reports cases, known defects and missing tools.

Each test builds a small repository, runs pytest inside it with the hwcheck
plugin and looks at the outcome that pytest reports.
"""

import json
from hashlib import sha256

import pytest

BASIS = "imaging:\n  frequency_mhz: 3.1\n"

EXPECT = """\
material: PLA
density_g_cm3: 1.25
expect:
  watertight: true
  bodies: 1
  enclosed_voids: 0
  bounding_box_mm: [20.0, 20.0, 20.0]
  mass_g: [9.5, 10.5]
bom:
  waived: test part
"""


def registry(case_id: str, match: str) -> str:
    return (
        "defects:\n"
        '  - audit: "The design basis was never exported"\n'
        "    source: cross-repo\n"
        "    cases:\n"
        f'      - id: "{case_id}"\n'
        f'        match: "{match}"\n'
    )


@pytest.fixture
def gate_repo(pytester, monkeypatch):
    """``gate_repo(area, files)`` -> run pytest on a small repository."""
    monkeypatch.delenv("HWCHECK_REQUIRE_TOOLS", raising=False)
    monkeypatch.delenv("HWCHECK_ROOT", raising=False)

    def run(area: str, files: dict[str, str], *args: str):
        pytester.makeini("[pytest]\naddopts = -ra\n")
        pytester.makeconftest('pytest_plugins = ["hwcheck.pytest_plugin"]\n')
        pytester.makepyfile(
            test_gate=f'AREA = "{area}"\n\n\ndef test_gate(case, gate):\n    gate(case)\n'
        )
        for name, content in files.items():
            path = pytester.path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
        return pytester.runpytest_inprocess("-q", *args)

    return run


def vendored_spec() -> dict[str, str]:
    record = {
        "commit": "uncommitted",
        "date": "2026-12-29",
        "sha256": sha256(BASIS.encode()).hexdigest(),
        "source": "nv-maser-twin: docs/design-basis/design_basis.yaml",
    }
    return {"spec/design_basis.yaml": BASIS, "spec/SOURCE.json": json.dumps(record)}


def test_every_case_is_one_test_and_a_failing_case_fails_the_gate(gate_repo):
    result = gate_repo("spec", {})
    result.assert_outcomes(failed=2)
    result.stdout.fnmatch_lines(
        ["*test_gate[[]spec::vendored-copy[]]*", "spec/SOURCE.json is missing"]
    )
    assert result.ret == 1


def test_cases_that_pass_make_the_gate_green(gate_repo):
    result = gate_repo("spec", vendored_spec())
    result.assert_outcomes(passed=2)
    assert result.ret == 0


def test_a_known_defect_is_a_strict_xfail_with_the_audit_finding_as_reason(gate_repo):
    files = {"tests/known_defects.yaml": registry("spec::vendored-copy", "SOURCE.json is missing")}
    result = gate_repo("spec", files)
    result.assert_outcomes(xfailed=1, failed=1)  # spec::loads is not listed and still fails
    result.stdout.fnmatch_lines(
        [
            "XFAIL test_gate.py::test_gate[[]spec::vendored-copy[]] - AUDIT: The design basis was never exported; replaced by a later package"
        ]
    )


def test_a_known_defect_that_now_passes_fails_the_gate_until_its_entry_is_deleted(gate_repo):
    files = {
        **vendored_spec(),
        "tests/known_defects.yaml": registry("spec::vendored-copy", "SOURCE.json is missing"),
    }
    result = gate_repo("spec", files)
    result.assert_outcomes(passed=1, failed=1)
    result.stdout.fnmatch_lines(["*XPASS(strict)*AUDIT: The design basis was never exported*"])


def test_a_known_defect_that_fails_for_another_reason_fails_the_gate(gate_repo):
    files = {"tests/known_defects.yaml": registry("spec::vendored-copy", "does not match the hash")}
    result = gate_repo("spec", files)
    result.assert_outcomes(failed=2)
    result.stdout.fnmatch_lines(
        ["*this case has a known defect, but it fails for a different reason*"]
    )


def test_a_missing_tool_is_a_skip_with_the_reason(gate_repo, monkeypatch, tmp_path):
    monkeypatch.setenv("OPENSCAD", str(tmp_path / "not-installed"))
    result = gate_repo(
        "cad",
        {"cad/part/part.scad": "cube(20, center = true);\n", "cad/part/part.expect.yaml": EXPECT},
    )
    # inventory and expectations pass; render and the five mesh checks need OpenSCAD
    result.assert_outcomes(passed=2, skipped=6)
    result.stdout.fnmatch_lines(
        ["SKIPPED [[]6[]] *openscad not found: the environment variable OPENSCAD is set*"]
    )
    assert result.ret == 0


@pytest.mark.parametrize("switch", ["option", "environment"])
def test_require_tools_turns_the_skip_into_a_failure(gate_repo, monkeypatch, tmp_path, switch):
    monkeypatch.setenv("OPENSCAD", str(tmp_path / "not-installed"))
    args = ["--require-tools"] if switch == "option" else []
    if switch == "environment":
        monkeypatch.setenv("HWCHECK_REQUIRE_TOOLS", "1")
    result = gate_repo(
        "cad",
        {"cad/part/part.scad": "cube(20, center = true);\n", "cad/part/part.expect.yaml": EXPECT},
        *args,
    )
    result.assert_outcomes(passed=2, failed=6)
    result.stdout.fnmatch_lines(["*a required tool is missing: openscad not found*"])


def test_a_known_defect_cannot_hide_a_missing_required_tool(gate_repo, monkeypatch, tmp_path):
    monkeypatch.setenv("OPENSCAD", str(tmp_path / "not-installed"))
    files = {
        "cad/part/part.scad": "cube(20, center = true);\n",
        "cad/part/part.expect.yaml": EXPECT,
        "tests/known_defects.yaml": registry(
            "cad/part/part.scad::bodies", "expected 1 separate body, found 2"
        ),
    }
    relaxed = gate_repo("cad", files)
    relaxed.assert_outcomes(passed=2, skipped=6)
    strict = gate_repo("cad", files, "--require-tools")
    strict.assert_outcomes(passed=2, failed=6)
