"""pcb cases: netlists from generators, ERC and DRC through kicad-cli."""

import re
import shutil
from pathlib import Path

import pytest

from hwcheck import netlist, pcb, runner
from hwcheck.core import CheckFailed, ToolMissing

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "kicad"

NETLIST = """(export (version "E")
  (design (source "generate_schematic.py") (tool "SKiDL (3.1.0)"))
  (components
    (comp (ref "C1") (value "100n") (footprint "Capacitor_SMD:C_0603_1608Metric")
      (fields (field (name "MPN") "GRM188R71C104KA01D") (field (name "Note") "a \\"quoted\\" (word)")))
    (comp (ref "U1") (value "OPA548T") (footprint "Package_TO_SOT_THT:TO-220-7_Vertical")
      (property (name "MPN") (value "OPA548T")))
    (comp (ref "J1") (value "SMA") (footprint "")))
  (nets
    (net (code 1) (name "GND") (node (ref "C1") (pin "2")) (node (ref "U1") (pin "3")))
    (net (code 2) (name "OUT") (node (ref "U1") (pin "6")) (node (ref "J1") (pin "1")))
    (net (code 3) (name "NC") (node (ref "U1") (pin "1")))))
"""


def generator(netlist_text: str | None, crash: bool = False) -> str:
    """A schematic generator that writes the given netlist into its folder."""
    lines = ["from pathlib import Path", ""]
    if crash:
        lines.append('raise ValueError("Can\'t make a part without a library")')
    if netlist_text is not None:
        lines.append(
            f"Path('board.net').write_text({netlist_text!r}, encoding='utf-8', newline='\\n')"
        )
    lines.append("print('done')")
    return "\n".join(lines) + "\n"


def cases(root):
    return {
        c.id.split("::", 1)[1]: c
        for c in pcb.collect(root)
        if "::" in c.id and c.id.startswith("pcb/")
    }


# --------------------------------------------------------------------------- #
# netlists
# --------------------------------------------------------------------------- #


def test_the_netlist_reader_finds_components_fields_and_nets():
    content = netlist.parse(NETLIST)
    assert [c.ref for c in content.components] == ["C1", "U1", "J1"]
    assert content.components[0].fields == {
        "MPN": "GRM188R71C104KA01D",
        "Note": 'a "quoted" (word)',
    }
    assert content.components[1].fields == {"MPN": "OPA548T"}
    assert content.components[2].footprint == ""
    assert [n.name for n in content.nets] == ["GND", "OUT", "NC"]
    assert [n.name for n in content.connected_nets()] == ["GND", "OUT"]
    assert content.nets[0].nodes == (("C1", "2"), ("U1", "3"))


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("(export (components)", "unbalanced '('"),
        ("(export))", "unbalanced ')'"),
        ('(export "open', "unterminated string"),
        ("(kicad_sch (version 1))", "not a KiCad netlist"),
        ("", "expected exactly one top-level expression"),
    ],
)
def test_the_netlist_reader_refuses_what_is_not_a_netlist(text, problem):
    with pytest.raises(netlist.NetlistError, match=re.escape(problem)):
        netlist.parse(text)


def test_a_generator_that_writes_a_netlist_passes_and_missing_footprints_are_named(
    make_repo, context
):
    root = make_repo({"pcb/board/generate_schematic.py": generator(NETLIST)})
    ctx = context(root)
    found = cases(root)
    assert found["netlist"].execute(ctx).detail == "board.net: 3 components, 2 connected nets"
    with pytest.raises(CheckFailed, match="board.net: components without a footprint: J1"):
        found["footprints"].execute(ctx)
    # The netlist was written to the scratch copy, not into the repository.
    assert not (root / "pcb/board/board.net").exists()


def test_a_netlist_with_all_footprints_passes(make_repo, context):
    complete = NETLIST.replace(
        '(value "SMA") (footprint "")', '(value "SMA") (footprint "Connector:SMA")'
    )
    root = make_repo({"pcb/board/generate_schematic.py": generator(complete)})
    assert (
        cases(root)["footprints"].execute(context(root)).detail
        == "3 components, all with a footprint"
    )


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ('(export (version "E") (components) (nets))', "empty netlist \\(no components\\)"),
        (
            '(export (components (comp (ref "R1") (value "1k") (footprint "R"))) '
            '(nets (net (name "A") (node (ref "R1") (pin "1")))))',
            "empty netlist \\(no net joins two pins\\)",
        ),
        ("this is not a netlist", "expected exactly one top-level expression"),
    ],
)
def test_an_empty_or_unreadable_netlist_fails(make_repo, context, text, problem):
    root = make_repo({"pcb/board/generate_schematic.py": generator(text)})
    with pytest.raises(CheckFailed, match=problem):
        cases(root)["netlist"].execute(context(root))


def test_a_generator_that_writes_no_netlist_fails(make_repo, context):
    root = make_repo({"pcb/board/generate_schematic.py": generator(None)})
    with pytest.raises(CheckFailed, match="finished without writing a .net netlist"):
        cases(root)["netlist"].execute(context(root))


def test_a_generator_that_raises_fails_every_netlist_case_with_the_exception(make_repo, context):
    root = make_repo({"pcb/board/generate_schematic.py": generator(NETLIST, crash=True)})
    ctx = context(root)
    for name in ("netlist", "footprints"):
        with pytest.raises(
            CheckFailed,
            match="(?s)exited with code 1.*ValueError: Can't make a part without a library",
        ):
            cases(root)[name].execute(ctx)


# --------------------------------------------------------------------------- #
# ERC and DRC with a stand-in for kicad-cli
# --------------------------------------------------------------------------- #

STUB_KICAD = """
    import json
    import sys
    from pathlib import Path

    args = sys.argv[1:]
    report = Path(args[args.index("--output") + 1])
    design = Path(args[-1])
    text = design.read_text()
    design.with_suffix(".kicad_prl").write_text("{}")  # as the real program does
    if "stub-crash" in text:
        print("Failed to load schematic", file=sys.stderr)
        sys.exit(3)
    violations = []
    if "stub-error" in text:
        violations.append({"type": "pin_not_connected", "severity": "error", "description": "Pin not connected",
                           "items": [{"description": "Symbol U1 Pin 4", "pos": {"x": 1.0, "y": 2.0}}]})
    if "stub-warning" in text:
        violations.append({"type": "lib_symbol_issues", "severity": "warning",
                           "description": "Library symbol issue", "items": []})
    # As the real program: an excluded violation keeps its severity, is marked,
    # and is reported only when exclusions are asked for.
    if "--severity-all" in args:
        if "stub-excluded" in text:
            violations.append({"type": "label_dangling", "severity": "error", "description": "Label not connected",
                               "excluded": True, "comment": "test point, left open on purpose",
                               "items": [{"description": "Label 'TP1'", "pos": {"x": 3.0, "y": 4.0}}]})
        if "stub-unexplained" in text:
            violations.append({"type": "label_dangling", "severity": "error", "description": "Label not connected",
                               "excluded": True, "comment": "", "items": []})
    if args[:2] == ["sch", "erc"]:
        doc = {"kicad_version": "0.0-stub", "sheets": [{"path": "/", "violations": violations}]}
    else:
        assert "--all-track-errors" in args
        parity = []
        if "--schematic-parity" in args:
            assert design.with_suffix(".kicad_sch").exists(), "parity needs the schematic beside the board"
            if "stub-parity" in text:
                parity.append({"type": "missing_footprint", "severity": "error",
                               "description": "Missing footprint R1 (10k)", "items": []})
        doc = {"kicad_version": "0.0-stub", "violations": violations, "unconnected_items": [],
               "schematic_parity": parity}
    report.write_text(json.dumps(doc))
"""


def kicad_case(root, name):
    return {c.id: c for c in pcb.collect(root)}[name]


def test_erc_violations_come_back_as_data_and_errors_fail(make_repo, context, stub_tool):
    root = make_repo({"pcb/board/board.kicad_sch": "(kicad_sch stub-error stub-warning)\n"})
    ctx = context(root, kicad_cli=stub_tool("kicad-cli", STUB_KICAD))
    with pytest.raises(CheckFailed) as failure:
        kicad_case(root, "pcb/board/board.kicad_sch::erc").execute(ctx)
    assert "ERC by KiCad 0.0-stub: 1 errors, 1 warnings" in str(failure.value)
    assert "error pin_not_connected: Pin not connected [Symbol U1 Pin 4]" in str(failure.value)
    assert [v["type"] for v in failure.value.data] == ["pin_not_connected", "lib_symbol_issues"]
    assert failure.value.data[0]["items"][0]["pos"] == {"x": 1.0, "y": 2.0}
    # kicad-cli wrote its project-local file beside the scratch copy only.
    assert sorted(p.name for p in (root / "pcb/board").iterdir()) == ["board.kicad_sch"]


def test_warnings_are_reported_and_pass_unless_the_board_says_otherwise(
    make_repo, context, stub_tool
):
    root = make_repo({"pcb/board/board.kicad_pcb": "(kicad_pcb stub-warning)\n"})
    stub = stub_tool("kicad-cli", STUB_KICAD)
    result = kicad_case(root, "pcb/board/board.kicad_pcb::drc").execute(
        context(root, kicad_cli=stub)
    )
    assert result.detail == "DRC by KiCad 0.0-stub: 0 errors, 1 warnings"
    assert [v["severity"] for v in result.data] == ["warning"]
    (root / "pcb/board/hwcheck.yaml").write_text(
        "drc:\n  fail_on: [error, warning]\n", encoding="utf-8"
    )
    with pytest.raises(CheckFailed, match="warning lib_symbol_issues"):
        kicad_case(root, "pcb/board/board.kicad_pcb::drc").execute(context(root, kicad_cli=stub))


def test_a_violation_excluded_in_kicad_is_reported_apart_and_does_not_fail(
    make_repo, context, stub_tool
):
    root = make_repo(
        {"pcb/board/board.kicad_sch": "(kicad_sch stub-warning stub-excluded stub-unexplained)\n"}
    )
    stub = stub_tool("kicad-cli", STUB_KICAD)
    case = kicad_case(root, "pcb/board/board.kicad_sch::erc")
    result = case.execute(context(root, kicad_cli=stub))
    # The designer's exclusions are KiCad's verdict too: they do not fail, and
    # they are not counted as errors, but every one is shown with its reason.
    assert result.detail.splitlines() == [
        "ERC by KiCad 0.0-stub: 0 errors, 1 warnings, 2 excluded in KiCad",
        "    excluded error label_dangling: Label not connected [Label 'TP1']"
        " (reason given in KiCad: test point, left open on purpose)",
        "    excluded error label_dangling: Label not connected (no reason given in KiCad)",
    ]
    assert [(v["type"], v["severity"], v["excluded"], v["comment"]) for v in result.data] == [
        ("lib_symbol_issues", "warning", False, ""),
        ("label_dangling", "error", True, "test point, left open on purpose"),
        ("label_dangling", "error", True, ""),
    ]

    # A board may refuse exclusions altogether.
    (root / "pcb/board/hwcheck.yaml").write_text(
        "erc:\n  fail_on: [error, exclusion]\n", encoding="utf-8"
    )
    with pytest.raises(CheckFailed) as failure:
        case.execute(context(root, kicad_cli=stub))
    assert "0 errors, 1 warnings, 2 excluded in KiCad" in str(failure.value)
    assert "excluded error label_dangling: Label not connected [Label 'TP1']" in str(failure.value)
    assert "warning lib_symbol_issues" not in str(failure.value)


def test_fail_on_accepts_only_the_three_kinds(make_repo, context, stub_tool):
    root = make_repo(
        {
            "pcb/board/board.kicad_sch": "(kicad_sch)\n",
            "pcb/board/hwcheck.yaml": "erc:\n  fail_on: [error, exclusions]\n",
        }
    )
    ctx = context(root, kicad_cli=stub_tool("kicad-cli", STUB_KICAD))
    with pytest.raises(
        CheckFailed, match="erc.fail_on must list 'error', 'warning' and/or 'exclusion'"
    ):
        kicad_case(root, "pcb/board/board.kicad_sch::erc").execute(ctx)


def test_a_board_is_compared_with_the_schematic_that_lies_beside_it(make_repo, context, stub_tool):
    stub = stub_tool("kicad-cli", STUB_KICAD)
    alone = make_repo({"pcb/board/board.kicad_pcb": "(kicad_pcb stub-parity)\n"})
    # No schematic: nothing to compare with, so no parity finding.
    assert kicad_case(alone, "pcb/board/board.kicad_pcb::drc").execute(
        context(alone, kicad_cli=stub)
    ).detail == ("DRC by KiCad 0.0-stub: 0 errors, 0 warnings")
    both = make_repo({"pcb/board/board.kicad_sch": "(kicad_sch)\n"})
    with pytest.raises(CheckFailed) as failure:
        kicad_case(both, "pcb/board/board.kicad_pcb::drc").execute(context(both, kicad_cli=stub))
    assert "error missing_footprint: Missing footprint R1 (10k)" in str(failure.value)
    assert [(v["where"], v["type"]) for v in failure.value.data] == [
        ("schematic_parity", "missing_footprint")
    ]


def test_a_kicad_cli_that_cannot_load_the_file_fails_the_case(make_repo, context, stub_tool):
    root = make_repo({"pcb/board/board.kicad_sch": "(kicad_sch stub-crash)\n"})
    ctx = context(root, kicad_cli=stub_tool("kicad-cli", STUB_KICAD))
    with pytest.raises(
        CheckFailed,
        match="(?s)kicad-cli could not run ERC \\(exit code 3\\).*Failed to load schematic",
    ):
        kicad_case(root, "pcb/board/board.kicad_sch::erc").execute(ctx)


def test_without_kicad_cli_the_case_reports_the_missing_tool(make_repo, context):
    root = make_repo({"pcb/board/board.kicad_sch": "(kicad_sch)\n"})
    with pytest.raises(ToolMissing):
        kicad_case(root, "pcb/board/board.kicad_sch::erc").execute(context(root))
    outcome = runner.evaluate(
        kicad_case(root, "pcb/board/board.kicad_sch::erc"), context(root, require_tools=True), {}
    )
    assert outcome.status == runner.FAIL


def test_only_the_root_sheet_of_a_project_is_checked(make_repo):
    root = make_repo(
        {
            "pcb/board/board.kicad_pro": "{}\n",
            "pcb/board/board.kicad_sch": "(kicad_sch)\n",
            "pcb/board/power.kicad_sch": "(kicad_sch)\n",
            "pcb/board/board.kicad_pcb": "(kicad_pcb)\n",
            "pcb/loose/sketch.kicad_sch": "(kicad_sch)\n",
        }
    )
    ids = sorted(c.id for c in pcb.collect(root))
    # The sub-sheet power.kicad_sch has no case of its own, of any kind.
    assert ids == [
        "pcb/board/board.kicad_pcb::drc",
        "pcb/board/board.kicad_pcb::fab",
        "pcb/board/board.kicad_pcb::library",
        "pcb/board/board.kicad_sch::erc",
        "pcb/board/board.kicad_sch::library",
        "pcb/loose/sketch.kicad_sch::erc",
        "pcb/loose/sketch.kicad_sch::library",
        "pcb::inventory",
        "pcb::models",
        "pcb::sim-declarations",
    ]


# --------------------------------------------------------------------------- #
# with the real kicad-cli
# --------------------------------------------------------------------------- #


def real_design(make_repo, fixture: str) -> tuple[Path, Path]:
    root = make_repo()
    target = root / "pcb" / "board" / fixture
    target.parent.mkdir(parents=True)
    shutil.copyfile(FIXTURES / fixture, target)
    return root, target


def test_kicad_erc_passes_a_clean_schematic(make_repo, context, real_tool):
    root, design = real_design(make_repo, "clean.kicad_sch")
    report = pcb.run_kicad(context(root, kicad_cli=real_tool("kicad-cli")), design, "erc")
    assert report.violations == []


def test_kicad_erc_finds_the_dangling_label(make_repo, context, real_tool):
    root, design = real_design(make_repo, "dangling_label.kicad_sch")
    ctx = context(root, kicad_cli=real_tool("kicad-cli"))
    with pytest.raises(CheckFailed) as failure:
        kicad_case(root, "pcb/board/dangling_label.kicad_sch::erc").execute(ctx)
    errors = [v for v in failure.value.data if v["severity"] == "error"]
    assert [v["type"] for v in errors] == ["label_dangling"]
    assert errors[0]["items"][0]["pos"] == {"x": 100.33, "y": 100.33}
    assert sorted(p.name for p in design.parent.iterdir()) == ["dangling_label.kicad_sch"]


def test_kicad_erc_exclusion_is_reported_and_does_not_fail(make_repo, context, real_tool):
    """What KiCad itself passes, hwcheck passes: `Found 0 violations` without exclusions."""
    root = make_repo()
    board = root / "pcb" / "board"
    board.mkdir(parents=True)
    for suffix in (".kicad_sch", ".kicad_pro"):
        shutil.copyfile(FIXTURES / f"excluded_label{suffix}", board / f"excluded_label{suffix}")
    ctx = context(root, kicad_cli=real_tool("kicad-cli"))
    result = kicad_case(root, "pcb/board/excluded_label.kicad_sch::erc").execute(ctx)
    assert "0 errors, 0 warnings, 1 excluded in KiCad" in result.detail
    assert "(reason given in KiCad: test point, left open on purpose)" in result.detail
    assert [(v["type"], v["severity"], v["excluded"], v["comment"]) for v in result.data] == [
        ("label_dangling", "error", True, "test point, left open on purpose")
    ]


def test_kicad_drc_reports_warnings_as_data_and_passes(make_repo, context, real_tool):
    root, _ = real_design(make_repo, "two_tracks.kicad_pcb")
    ctx = context(root, kicad_cli=real_tool("kicad-cli"))
    result = kicad_case(root, "pcb/board/two_tracks.kicad_pcb::drc").execute(ctx)
    assert sorted(v["type"] for v in result.data) == ["track_dangling", "track_dangling"]
    assert all(v["severity"] == "warning" for v in result.data)


def test_kicad_drc_finds_the_clearance_violation(make_repo, context, real_tool):
    root, _ = real_design(make_repo, "clearance.kicad_pcb")
    ctx = context(root, kicad_cli=real_tool("kicad-cli"))
    with pytest.raises(CheckFailed) as failure:
        kicad_case(root, "pcb/board/clearance.kicad_pcb::drc").execute(ctx)
    assert [v["type"] for v in failure.value.data if v["severity"] == "error"] == ["clearance"]
