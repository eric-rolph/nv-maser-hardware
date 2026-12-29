"""How outcomes are classified, and the known-defect list."""

import pytest

from hwcheck import known, runner
from hwcheck.core import Case, CaseResult, CheckFailed, Context, ToolMissing
from hwcheck.tools import ToolLocator

REGISTRY = """
defects:
  - audit: "Housing renders as two bodies"
    source: hw-mech
    cases:
      - id: "cad/housing.scad::bodies"
        match: "expected 1 separate body, found 2"
      - id: "cad/housing.scad::bom"
        match: "no parts-list line"
"""


def passing(ctx):
    return CaseResult("fine", data={"n": 1})


def two_bodies(ctx):
    raise CheckFailed("expected 1 separate body, found 2", data=[1, 2])


def crashed_render(ctx):
    raise CheckFailed("OpenSCAD exited with code 1")


def no_tool(ctx):
    raise ToolMissing("openscad", "set OPENSCAD")


def broken_harness(ctx):
    raise TypeError("unsupported operand")


@pytest.fixture
def ctx(tmp_path):
    with Context(tmp_path, tools=ToolLocator()) as context:
        yield context


@pytest.fixture
def registry():
    return known.parse(REGISTRY)


def outcome(run, ctx, registry, case_id="cad/other.scad::bodies"):
    return runner.evaluate(Case("cad", case_id, run), ctx, registry)


def test_a_pass_and_a_failure_without_an_entry_are_reported_as_they_are(ctx, registry):
    passed = outcome(passing, ctx, registry)
    assert (passed.status, passed.detail, passed.data, passed.audit) == (
        runner.PASS,
        "fine",
        {"n": 1},
        None,
    )
    failed = outcome(two_bodies, ctx, registry)
    assert (failed.status, failed.detail, failed.data) == (
        runner.FAIL,
        "expected 1 separate body, found 2",
        [1, 2],
    )


def test_the_recorded_failure_of_a_known_defect_is_an_expected_failure(ctx, registry):
    result = outcome(two_bodies, ctx, registry, "cad/housing.scad::bodies")
    assert result.status == runner.XFAIL
    assert result.audit == "Housing renders as two bodies"


def test_a_known_defect_that_fails_for_another_reason_is_a_failure(ctx, registry):
    result = outcome(crashed_render, ctx, registry, "cad/housing.scad::bodies")
    assert result.status == runner.FAIL
    assert "fails for a different reason than its known defect" in result.detail
    assert "OpenSCAD exited with code 1" in result.detail


def test_a_known_defect_that_passes_must_be_deleted_from_the_list(ctx, registry):
    result = outcome(passing, ctx, registry, "cad/housing.scad::bodies")
    assert result.status == runner.XPASS
    assert "delete its entry from tests/known_defects.yaml" in result.detail


def test_a_missing_tool_is_a_skip_or_a_failure_never_an_expected_failure(tmp_path, registry):
    with Context(tmp_path) as relaxed, Context(tmp_path, require_tools=True) as strict:
        for case_id in ("cad/other.scad::bodies", "cad/housing.scad::bodies"):
            assert outcome(no_tool, relaxed, registry, case_id).status == runner.SKIP
            assert outcome(no_tool, strict, registry, case_id).status == runner.FAIL


def test_a_fault_in_the_harness_is_an_error_even_for_a_known_defect(ctx, registry):
    result = outcome(broken_harness, ctx, registry, "cad/housing.scad::bodies")
    assert (result.status, result.detail) == (runner.ERROR, "TypeError: unsupported operand")
    # The pytest gate asks for the exception itself, to show it with its traceback.
    case = Case("cad", "cad/housing.scad::bodies", broken_harness)
    with pytest.raises(TypeError, match="unsupported operand"):
        runner.evaluate(case, ctx, registry, catch_faults=False)


def test_a_missing_tool_that_is_required_says_so(tmp_path, registry):
    with Context(tmp_path, require_tools=True) as strict:
        result = outcome(no_tool, strict, registry)
    assert (result.status, result.detail) == (
        runner.FAIL,
        "a required tool is missing: openscad not found: set OPENSCAD",
    )


def test_only_pass_skip_and_expected_failure_let_a_run_succeed(ctx, registry):
    good = [
        outcome(passing, ctx, registry),
        outcome(two_bodies, ctx, registry, "cad/housing.scad::bodies"),
    ]
    assert runner.succeeded(good)
    for bad in (two_bodies, broken_harness):
        assert not runner.succeeded([*good, outcome(bad, ctx, registry)])
    assert not runner.succeeded([outcome(passing, ctx, registry, "cad/housing.scad::bodies")])
    assert runner.counts(good) == {
        "pass": 1,
        "xfail": 1,
        "skip": 0,
        "fail": 0,
        "xpass": 0,
        "error": 0,
    }


def test_entries_whose_case_is_gone_are_reported_as_stale(registry):
    cases = [Case("cad", "cad/housing.scad::bodies", passing)]
    assert runner.stale_entries(cases, registry) == ["cad/housing.scad::bom"]


def test_the_report_shows_the_audit_finding_of_an_expected_failure(ctx, registry):
    text = runner.format_report(
        [
            outcome(passing, ctx, registry),
            outcome(two_bodies, ctx, registry, "cad/housing.scad::bodies"),
        ]
    )
    assert "PASS   cad/other.scad::bodies" in text
    assert "XFAIL  cad/housing.scad::bodies" in text
    assert "known defect - AUDIT: Housing renders as two bodies" in text
    assert text.endswith("1 pass, 1 xfail, 0 skip, 0 fail, 0 xpass, 0 error")


def test_a_failed_build_is_remembered_and_not_repeated(ctx):
    calls = []

    def build():
        calls.append(1)
        raise CheckFailed("pio run failed")

    for _ in range(3):
        with pytest.raises(CheckFailed, match="pio run failed"):
            ctx.memo("build", build)
    assert len(calls) == 1


def test_two_cases_may_not_share_an_id(tmp_path, monkeypatch):
    class Area:
        @staticmethod
        def collect(root):
            return [Case("spec", "same", passing), Case("spec", "same", passing)]

    monkeypatch.setattr(runner.importlib, "import_module", lambda name: Area)
    with pytest.raises(ValueError, match="two cases share the id 'same'"):
        runner.collect(tmp_path, ["spec"])
    with pytest.raises(ValueError, match="unknown area 'optics'"):
        runner.collect(tmp_path, ["optics"])


def test_artefacts_are_found_by_name_with_regard_to_case_on_every_system(make_repo):
    """Path.glob ignores case on Windows: PART.SCAD would be a model there and not on Linux."""
    from hwcheck import bom, cad, firmware, pcb

    root = make_repo(
        {
            "cad/part/lower.scad": "cube(1);\n",
            "cad/part/UPPER.SCAD": "cube(1);\n",
            "cad/part/generate_part.py": "print(1)\n",
            "cad/part/Generate_Other.PY": "print(1)\n",
            "bom/optical/bom.csv": "Part\n",
            "bom/optical/LIST.CSV": "Part\n",
            "pcb/board/board.kicad_sch": "(kicad_sch)\n",
            "pcb/other/OTHER.KICAD_SCH": "(kicad_sch)\n",
            "firmware/ctrl/platformio.ini": "[env:native]\nplatform = native\n",
            "firmware/other/PlatformIO.ini": "[env:native]\nplatform = native\n",
        }
    )
    assert [p.name for p in cad.models(root)] == ["lower.scad"]
    assert [p.name for p in cad.generators(root)] == ["generate_part.py"]
    assert [p.name for p in bom.files(root)] == ["bom.csv"]
    assert [p.name for p in pcb.schematics(root)] == ["board.kicad_sch"]
    assert [p.name for p in firmware.projects(root)] == ["ctrl"]


# --------------------------------------------------------------------------- #
# the list itself
# --------------------------------------------------------------------------- #


def test_the_reason_is_the_audit_title_in_the_agreed_wording(registry):
    entry = registry["cad/housing.scad::bodies"]
    assert entry.reason == "AUDIT: Housing renders as two bodies; replaced by a later package"
    assert entry.source == "hw-mech"
    assert entry.explains("... expected 1 separate body, found 2 (volumes ...)")
    assert not entry.explains("OpenSCAD exited with code 1")


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("defects: 3\n", "expected a mapping with a 'defects' list"),
        ("defects: false\n", "expected a mapping with a 'defects' list"),
        ("- audit: t\n", "expected a mapping with a 'defects' list"),
        (
            "defects:\n  - source: x\n    cases: [{id: a, match: b}]\n",
            "'audit' must be the finding title",
        ),
        (
            "defects:\n  - audit: t\n    cases: [{id: a, match: b}]\n",
            "'source' must name the audit area",
        ),
        (
            "defects:\n  - audit: t\n    source: x\n    cases: []\n",
            "'cases' must be a non-empty list",
        ),
        (
            "defects:\n  - audit: t\n    source: x\n    cases: [{id: a}]\n",
            "case 'a' has no 'match' pattern",
        ),
        (
            "defects:\n  - audit: t\n    source: x\n    cases: [{id: a, match: '('}]\n",
            "bad pattern",
        ),
        (
            "defects:\n  - audit: t\n    source: x\n    cases: [{id: a, match: b}, {id: a, match: c}]\n",
            "case 'a' is listed twice",
        ),
        ("defects: [unclosed\n", "not valid YAML"),
    ],
)
def test_a_malformed_list_is_refused(text, problem):
    with pytest.raises(known.RegistryError, match=problem):
        known.parse(text)


def test_a_repository_without_a_list_has_no_known_defects(tmp_path):
    assert known.load(tmp_path) == {}


@pytest.mark.parametrize(
    "text",
    ["defects:\n", "# every defect is fixed\ndefects:\n", "defects: []\n", "", "# nothing\n"],
)
def test_a_list_whose_last_entry_was_deleted_is_an_empty_list(text):
    """What is left when the last entry is deleted by hand is 'defects:' and nothing below it."""
    assert known.parse(text) == {}


def test_a_list_that_is_not_utf8_is_refused_as_malformed(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/known_defects.yaml").write_bytes(
        "# caf\xe9\ndefects: []\n".encode("latin-1")
    )
    with pytest.raises(known.RegistryError, match="tests/known_defects.yaml: not UTF-8 text"):
        known.load(tmp_path)
