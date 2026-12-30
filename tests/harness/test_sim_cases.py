"""The case ::sim: a testbench runs in ngspice and its values meet their limits.

Most tests use stand-ins for kicad-cli and ngspice, so the handling of the
declaration, of the output and of a missing simulator is tested anywhere.
The tests at the end run the real kicad-cli and the real ngspice (the shared
library that KiCad installs) on the RC low-pass of the fixtures.
"""

import math

import pytest

from hwcheck import cli, pcb, runner, sim
from hwcheck.core import CheckFailed

CORNER_HZ = 1.0 / (2.0 * math.pi * 1e3 * 100e-9)  # R = 1 kOhm, C = 100 nF: 1591.549 Hz
BASIS = {
    "fixture_corner_min_Hz": 1576,
    "fixture_corner_max_Hz": 1607,
    "requirements": {
        "REQ-FIX-001": {"value": "corner of the fixture filter between 1576 Hz and 1607 Hz"}
    },
}
TB = "pcb/rc_lowpass/sim/lowpass_tb.kicad_sch"

# Stand-in for kicad-cli: writes the netlist that the real one writes for the testbench.
STUB_KICAD = """
    import sys
    from pathlib import Path

    args = sys.argv[1:]
    assert args[:3] == ["sch", "export", "netlist"] and "spice" in args, args
    Path(args[args.index("-o") + 1]).write_text(
        ".title KiCad schematic\\nV1 IN GND DC 0 AC 1\\nR1 IN OUT 1k\\nC1 OUT GND 100n\\n.end\\n"
    )
"""
# Stand-in for ngspice in batch mode: prints the value given in its name for every 'print'.
STUB_NGSPICE = """
    import sys
    from pathlib import Path

    assert sys.argv[1] == "-b", sys.argv
    deck = Path(sys.argv[2]).read_text()
    assert ".control" in deck and "ac dec 200 10 1Meg" in deck and "meas ac hw_m0 when vdb(out)=-3.0103" in deck
    VALUE
"""


@pytest.fixture
def repo(make_repo, with_basis, copy_fixture):
    def make(basis=BASIS):
        root = with_basis(make_repo(), basis)
        copy_fixture(root, "boards/rc_lowpass", "pcb/rc_lowpass")
        return root

    return make


def sim_case(root):
    return next(c for c in pcb.collect(root) if c.id == f"{TB}::sim")


def stubbed(root, context, stub_tool, value="print('hw_m0               =  1.591549e+03')", **more):
    tools = {
        "kicad_cli": stub_tool("kicad-cli", STUB_KICAD),
        "ngspice": stub_tool("ngspice", STUB_NGSPICE.replace("VALUE", value)),
    }
    return runner.evaluate(sim_case(root), context(root, **{**tools, **more}), {})


def test_a_value_within_its_limits_passes_and_is_reported(repo, context, stub_tool):
    outcome = stubbed(repo(), context, stub_tool)
    assert outcome.status == runner.PASS, outcome.detail
    assert "corner 1591.55 within 1576 to 1607 (REQ-FIX-001)" in outcome.detail
    assert outcome.data == {"corner": 1591.549}


@pytest.mark.parametrize("value", ["1.650000e+03", "1.500000e+03"])
def test_a_value_beyond_its_limit_fails(repo, context, stub_tool, value):
    outcome = stubbed(repo(), context, stub_tool, value=f"print('hw_m0 = {value}')")
    assert outcome.status == runner.FAIL
    assert (
        f"corner (REQ-FIX-001): measured {float(value):g}, limit 1576 to 1607 (SI units)"
        in outcome.detail
    )


def test_a_measurement_that_gives_no_value_fails(repo, context, stub_tool):
    outcome = stubbed(
        repo(), context, stub_tool, value="print('meas ac hw_m0 when vdb(out)=-3.0103 failed!')"
    )
    assert outcome.status == runner.FAIL
    assert "ngspice gave no value for 'ac corner when vdb(out)=-3.0103'" in outcome.detail


def test_a_simulator_that_stops_with_an_error_fails(repo, context, stub_tool):
    outcome = stubbed(
        repo(), context, stub_tool, value="print('Error: no such vector vdb(out)'); sys.exit(1)"
    )
    assert outcome.status == runner.FAIL
    assert (
        "ngspice stopped with exit code 1" in outcome.detail and "no such vector" in outcome.detail
    )


@pytest.mark.parametrize("required", [False, True])
def test_without_a_simulator_the_case_is_blocked_and_never_passed(
    repo, context, stub_tool, required
):
    outcome = stubbed(repo(), context, stub_tool, ngspice=None, require_tools=required)
    assert outcome.status == (runner.FAIL if required else runner.SKIP)
    assert "ngspice not found" in outcome.detail


def test_under_require_tools_the_gate_exits_non_zero_when_the_simulator_is_hidden(
    repo, monkeypatch, tmp_path, capsys
):
    """The command line, with no simulator on the machine: the case is a failure and the exit code 1."""
    root = repo()
    for name in ("NGSPICE", "KICAD_CLI"):
        monkeypatch.setenv(name, str(tmp_path / "not-installed"))
    assert cli.main(["pcb", "--root", str(root), "-k", "::sim", "--require-tools"]) == 1
    out = capsys.readouterr().out
    assert f"FAIL   {TB}::sim" in out and "a required tool is missing: ngspice not found" in out
    assert cli.main(["pcb", "--root", str(root), "-k", "::sim"]) == 0
    assert f"SKIP   {TB}::sim" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "requirement: REQ-FIX-001",
            "requirement: REQ-FIX-999",
            "must be a requirement of the design basis, found 'REQ-FIX-999'",
        ),
        ("min: {value: 1576,", "min: {value: 1500,", "measures[0] (corner).min: "),
        (
            "unit: Hz, basis: {key: fixture_corner_max_Hz}",
            "unit: V, basis: {key: fixture_corner_max_Hz}",
            "measures[0] (corner).max: ",
        ),
        (
            'meas: "ac corner when vdb(out)=-3.0103"',
            'meas: "corner"',
            "meas must be a measurement of ngspice",
        ),
        (
            'analyses: ["ac dec 200 10 1Meg"]',
            "analyses: []",
            "'analyses' must list the analysis commands",
        ),
        ("id: corner", "id: Corner", "id must be lower-case letters"),
        ("board: ../rc_lowpass.kicad_sch", "", "'board' must name the schematic of the board"),
        (
            "board: ../rc_lowpass.kicad_sch",
            "board: {waived: ''}",
            "'board' must name the schematic of the board",
        ),
        (
            "board: ../rc_lowpass.kicad_sch",
            "board: ../gone.kicad_sch",
            "'board': there is no schematic ../gone.kicad_sch in the repository",
        ),
        (
            "board: ../rc_lowpass.kicad_sch",
            "board: lowpass_tb.kicad_sch",
            "'board' names the testbench itself",
        ),
    ],
)
def test_a_declaration_that_is_malformed_or_not_tied_to_the_basis_fails(
    repo, context, stub_tool, old, new, problem
):
    root = repo()
    path = root / "pcb/rc_lowpass/sim/hwcheck.yaml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    outcome = stubbed(root, context, stub_tool)
    assert outcome.status == runner.FAIL and problem in outcome.detail


def test_a_value_without_a_limit_is_refused(repo, context, stub_tool):
    root = repo()
    path = root / "pcb/rc_lowpass/sim/hwcheck.yaml"
    lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if "min:" not in line and "max:" not in line
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    outcome = stubbed(root, context, stub_tool)
    assert outcome.status == runner.FAIL and "needs 'min' or 'max'" in outcome.detail


def test_a_declared_testbench_that_does_not_exist_fails(repo, context, stub_tool):
    root = repo()
    (root / TB).unlink()
    outcome = stubbed(root, context, stub_tool)
    assert (
        outcome.status == runner.FAIL
        and "declares the testbench lowpass_tb.kicad_sch, which does not exist" in outcome.detail
    )


def test_the_deck_runs_the_analyses_and_prints_every_measured_value():
    text = sim.deck(
        "* t\nR1 a 0 1k\n.end\n",
        ["op"],
        [{"meas": "dc x find v(a) at=0"}, {"meas": "dc c max v(a)"}],
    )
    assert text.splitlines() == [
        "* t",
        "R1 a 0 1k",
        ".control",
        "set noaskquit",
        "op",
        "meas dc hw_m0 find v(a) at=0",
        "print hw_m0",
        "meas dc hw_m1 max v(a)",
        "print hw_m1",
        ".endc",
        ".end",
    ]


def test_the_last_printed_value_of_a_name_is_read():
    output = (
        "corner              =  1.59155e+03\ncorner = 1.591549e+03\nother = 2\nstdout corner2 = 7\n"
    )
    assert sim.measured(output, "corner") == 1591.549
    assert sim.measured(output, "CORNER2") == 7.0
    assert sim.measured(output, "missing") is None
    # A value beside the word of ngspice that the measurement failed is no value.
    failed = "corner = 2.99792e+08\n meas ac corner when vdb(out)=99 failed!\n"
    assert sim.measured(failed, "corner") is None and sim.measured(failed, "corner2") is None
    assert sim.measured("hw_m1 = 5\nmeas ac hw_m10 max v(a) failed!\n", "hw_m1") == 5.0


def test_a_limit_is_converted_from_its_unit(repo, context, stub_tool):
    """1.576 to 1.607 kHz is 1576 to 1607 Hz: the same limits, and the same verdicts."""
    root = repo()
    path = root / "pcb/rc_lowpass/sim/hwcheck.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace("value: 1576, unit: Hz", "value: 1.576, unit: kHz").replace(
            "value: 1607, unit: Hz", "value: 1.607, unit: kHz"
        ),
        encoding="utf-8",
        newline="\n",
    )
    outcome = stubbed(root, context, stub_tool)
    assert outcome.status == runner.PASS, outcome.detail
    assert "corner 1591.55 within 1576 to 1607" in outcome.detail
    outcome = stubbed(root, context, stub_tool, value="print('hw_m0 = 1.6')")
    assert outcome.status == runner.FAIL and "measured 1.6, limit 1576 to 1607" in outcome.detail


def add_measure(root, ident: str, meas: str, limit: str) -> None:
    path = root / "pcb/rc_lowpass/sim/hwcheck.yaml"
    text = path.read_text(encoding="utf-8").rstrip("\n")
    text += f'\n      - {{id: {ident}, meas: "{meas}", requirement: REQ-FIX-001, {limit}}}\n'
    path.write_text(text, encoding="utf-8", newline="\n")


LOW = "min: {value: 1576, unit: Hz, basis: {key: fixture_corner_min_Hz}}"


def test_a_result_name_that_is_used_twice_is_refused(repo, context, stub_tool):
    root = repo()
    add_measure(root, "second", "ac CORNER when vdb(out)=-20", LOW)
    outcome = stubbed(root, context, stub_tool)
    assert outcome.status == runner.FAIL
    assert "measures[1] (second).meas: the result name 'CORNER' is used twice" in outcome.detail


# --------------------------------------------------------------------------- #
# the testbench and its board
# --------------------------------------------------------------------------- #


def test_the_report_says_what_was_compared_with_the_board(repo, context, stub_tool):
    outcome = stubbed(repo(), context, stub_tool)
    assert (
        "same value and part number as on the board: C1, R1; only in the testbench: V1; "
        "only on the board: J1, J2" in outcome.detail
    )


def test_a_board_whose_value_changed_fails_the_old_testbench(repo, context, stub_tool):
    root = repo()
    board = root / "pcb/rc_lowpass/rc_lowpass.kicad_sch"
    text = board.read_text(encoding="utf-8")
    assert text.count('"1k"') == 1
    board.write_text(text.replace('"1k"', '"47k"'), encoding="utf-8", newline="\n")
    outcome = stubbed(root, context, stub_tool)
    assert outcome.status == runner.FAIL
    assert "the testbench is not the circuit of rc_lowpass.kicad_sch" in outcome.detail
    assert "R1: value '1k' in the testbench, '47k' on the board" in outcome.detail


def test_a_part_number_that_differs_fails_and_one_that_is_missing_does_not():
    board = {"R1": ("1k", "A"), "J1": ("IN", "X")}
    found, _ = sim.board_differences({"R1": ("1k", "B")}, board)
    assert found == ["R1: part number 'B' in the testbench, 'A' on the board"]
    found, compared = sim.board_differences({"R1": ("1k", "")}, board)
    assert found == [] and "only in the testbench: none; only on the board: J1" in compared
    found, _ = sim.board_differences({"V1": ("AC 1", "")}, board)
    assert len(found) == 1 and "it is a testbench of another circuit" in found[0]


def test_the_parts_of_a_sub_sheet_are_parts_of_the_board(make_repo):
    symbol = '(symbol (property "Reference" "{}") (property "Value" "{}"))'
    root = make_repo(
        {
            "a.kicad_sch": f"(kicad_sch {symbol.format('R1', '1k')} {symbol.format('#PWR1', 'GND')}"
            ' (sheet (property "Sheetfile" "b.kicad_sch")))',
            "b.kicad_sch": f"(kicad_sch {symbol.format('R2', '2k')})",
        }
    )
    assert sim.parts(root / "a.kicad_sch") == {"R1": ("1k", ""), "R2": ("2k", "")}


def test_a_testbench_of_no_board_says_why(repo, context, stub_tool):
    root = repo()
    path = root / "pcb/rc_lowpass/sim/hwcheck.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace("board: ../rc_lowpass.kicad_sch", "board: {waived: a study of the filter}"),
        encoding="utf-8",
        newline="\n",
    )
    outcome = stubbed(root, context, stub_tool)
    assert outcome.status == runner.PASS and "no board: a study of the filter" in outcome.detail


# --------------------------------------------------------------------------- #
# device cards
# --------------------------------------------------------------------------- #

CARD = """* Test diode
* source: data sheet of the part, table of typical values
* evidence: data sheet
* read: 2026-12-29
.model DTEST D(Is=1e-14 N=1)
"""


def models_outcome(root, context):
    case = next(c for c in pcb.collect(root) if c.id == "pcb::models")
    return runner.evaluate(case, context(root), {})


def test_a_device_card_states_where_it_comes_from(make_repo, context):
    root = make_repo({"pcb/_lib/models/dtest.lib": CARD, "pcb/_lib/models/README.md": "# models\n"})
    outcome = models_outcome(root, context)
    assert outcome.status == runner.PASS and "1 device cards" in outcome.detail


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "* source: data sheet of the part, table of typical values\n",
            "",
            "dtest.lib: its head does not state '* source: ...'",
        ),
        (
            "* evidence: data sheet",
            "* evidence: measured",
            "evidence must be one of maker's model, data sheet, estimate; found 'measured'",
        ),
        (
            "* read: 2026-12-29",
            "* read: last week",
            "'read' must be the day the source was read, YYYY-MM-DD",
        ),
    ],
)
def test_a_device_card_without_its_provenance_fails(make_repo, context, old, new, problem):
    root = make_repo({"pcb/_lib/models/dtest.lib": CARD.replace(old, new)})
    outcome = models_outcome(root, context)
    assert outcome.status == runner.FAIL and problem in outcome.detail


def test_a_repository_without_cards_or_testbenches_passes_the_two_standing_cases(
    make_repo, context
):
    root = make_repo()
    found = {c.id: runner.evaluate(c, context(root), {}) for c in pcb.collect(root)}
    assert (
        found["pcb::models"].status == runner.PASS
        and found["pcb::sim-declarations"].status == runner.PASS
    )
    assert found["pcb::sim-declarations"].detail == "0 testbenches declared"


def test_a_sim_section_that_cannot_be_read_fails_its_standing_case(make_repo, context):
    root = make_repo({"pcb/board/hwcheck.yaml": "sim: [a, b]\n"})
    outcome = next(
        runner.evaluate(c, context(root), {})
        for c in pcb.collect(root)
        if c.id == "pcb::sim-declarations"
    )
    assert (
        outcome.status == runner.FAIL
        and "'sim' must map a testbench schematic to its declaration" in outcome.detail
    )


# --------------------------------------------------------------------------- #
# the real simulator
# --------------------------------------------------------------------------- #


@pytest.fixture
def real(real_tool):
    return {"kicad_cli": real_tool("kicad-cli"), "ngspice": real_tool("ngspice")}


def test_the_rc_low_pass_has_its_corner_within_one_per_cent_of_the_closed_form(repo, context, real):
    """Validation of the route: schematic, exported netlist, ngspice, measured value."""
    root = repo()
    outcome = runner.evaluate(sim_case(root), context(root, **real), {})
    assert outcome.status == runner.PASS, outcome.detail
    assert outcome.data["corner"] == pytest.approx(CORNER_HZ, rel=0.01)
    # In fact far closer: the interpolation between 200 points per decade.
    assert outcome.data["corner"] == pytest.approx(CORNER_HZ, rel=1e-4)
    assert "within 1576 to 1607 (REQ-FIX-001)" in outcome.detail


def test_the_real_simulator_fails_a_limit_that_the_circuit_does_not_meet(repo, context, real):
    """The same circuit against a basis that asks for a corner below 1.5 kHz."""
    root = repo({**BASIS, "fixture_corner_max_Hz": 1500})
    path = root / "pcb/rc_lowpass/sim/hwcheck.yaml"
    path.write_text(
        path.read_text(encoding="utf-8")
        .replace("value: 1607", "value: 1500")
        .replace("min: {value: 1576", "min: {value: 1576"),
        encoding="utf-8",
        newline="\n",
    )
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if "min:" not in line]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    outcome = runner.evaluate(sim_case(root), context(root, **real), {})
    assert outcome.status == runner.FAIL
    assert "corner (REQ-FIX-001): measured 1591.55, limit at most 1500 (SI units)" in outcome.detail


def test_every_measure_gets_its_own_value_from_the_real_simulator(repo, context, real):
    """A second measure at -20 dB: sqrt(99) times the corner, not the corner again."""
    root = repo()
    add_measure(root, "twenty", "ac f20 when vdb(out)=-20", LOW)
    outcome = runner.evaluate(sim_case(root), context(root, **real), {})
    assert outcome.status == runner.PASS, outcome.detail
    assert outcome.data["corner"] == pytest.approx(CORNER_HZ, rel=1e-4)
    assert outcome.data["twenty"] == pytest.approx(math.sqrt(99.0) * CORNER_HZ, rel=1e-3)


@pytest.mark.parametrize("name", ["c", "e", "pi", "out", "frequency"])
def test_a_measure_that_fails_gives_no_value_whatever_its_name_means_to_ngspice(
    repo, context, real, name
):
    """c is the speed of light to ngspice, and out a net: neither may stand in for a result."""
    root = repo()
    add_measure(root, "never", f"ac {name} when vdb(out)=+99", LOW)
    outcome = runner.evaluate(sim_case(root), context(root, **real), {})
    assert outcome.status == runner.FAIL
    assert f"never (REQ-FIX-001): ngspice gave no value for 'ac {name} when" in outcome.detail


def test_the_testbench_schematic_passes_erc(repo, context, real_tool):
    root = repo()
    ctx = context(root, kicad_cli=real_tool("kicad-cli"))
    case = next(c for c in pcb.collect(root) if c.id == f"{TB}::erc")
    outcome = runner.evaluate(case, ctx, {})
    assert outcome.status == runner.PASS and "0 errors, 0 warnings" in outcome.detail


def test_a_deck_with_an_error_stops_the_real_simulator_with_a_failure(
    repo, context, real, tmp_path
):
    root = repo()
    ctx = context(root, **real)
    bad = tmp_path / "bad.cir"
    bad.write_text(
        "* bad\nR1 a 0 1k\n.control\nset noaskquit\nmeas ac x when vdb(nowhere)=-3\nprint x\n.endc\n.end\n",
        encoding="utf-8",
    )
    try:
        output = sim.simulate(ctx, bad)
    except CheckFailed:
        return  # ngspice stopped with an exit code: a failure, as it must be
    assert sim.measured(output, "x") is None
