"""pcb/_lib: the writer, the symbols and the footprints, and the two fixture boards.

The fixture boards are written by ``pcblib.writer`` and committed under
``tests/fixtures/boards``. The tests with the real ``kicad-cli`` hold them
to KiCad's own rule checks; the others need no program.
"""

import math
import os
import re
import shutil
from pathlib import Path

import pytest

from conftest import FIXTURES
from hwcheck import netlist, pcb, runner
from pcblib import footprints, symbols, writer

BOARDS = ("rc_lowpass", "regulator")


def small() -> tuple[writer.Circuit, writer.Board]:
    c = writer.Circuit("t", title="test")
    c.part("R1", symbols.resistor(), "1k", footprints.chip("0603"), MPN="X-1")
    c.part("C1", symbols.capacitor(), "1n", footprints.chip("0603", "C"))
    c.net("A", ("R1", "1"), ("C1", "1"))
    c.net("B", ("R1", "2"), ("C1", "2"))
    b = writer.Board(c, width=10.0, height=10.0)
    b.place("R1", 3.0, 3.0)
    b.place("C1", 3.0, 7.0, rotation=90.0)
    return c, b


# --------------------------------------------------------------------------- #
# the fixture boards under KiCad's own checks
# --------------------------------------------------------------------------- #


@pytest.fixture
def board_repo(make_repo, with_basis, copy_fixture):
    def make(name: str) -> Path:
        root = with_basis(make_repo())
        copy_fixture(root, f"boards/{name}", f"pcb/{name}")
        return root

    return make


@pytest.mark.parametrize("name", BOARDS)
def test_a_fixture_board_passes_erc_and_drc_with_no_library_outside_the_repository(
    board_repo, context, real_tool, name
):
    root = board_repo(name)
    ctx = context(root, kicad_cli=real_tool("kicad-cli"))
    found = {
        c.id: runner.evaluate(c, ctx, {})
        for c in pcb.collect(root)
        if f"pcb/{name}/{name}." in c.id
    }
    assert {case: o.status for case, o in found.items() if o.status != runner.PASS} == {}, [
        o.detail for o in found.values() if o.status != runner.PASS
    ]
    assert set(found) == {
        f"pcb/{name}/{name}.kicad_sch::erc",
        f"pcb/{name}/{name}.kicad_sch::library",
        f"pcb/{name}/{name}.kicad_pcb::drc",
        f"pcb/{name}/{name}.kicad_pcb::library",
        f"pcb/{name}/{name}.kicad_pcb::fab",
    }
    # Not only no error: nothing at all, the comparison with the schematic included.
    assert "0 errors, 0 warnings" in found[f"pcb/{name}/{name}.kicad_sch::erc"].detail
    assert "0 errors, 0 warnings" in found[f"pcb/{name}/{name}.kicad_pcb::drc"].detail
    assert found[f"pcb/{name}/{name}.kicad_pcb::drc"].data == []
    for kind in ("sch", "pcb"):
        assert (
            f"({name}), 0 outside the repository"
            in found[f"pcb/{name}/{name}.kicad_{kind}::library"].detail
        )


@pytest.mark.parametrize("name", BOARDS)
def test_a_fixture_board_is_what_its_generator_writes(board_repo, context, name):
    root = board_repo(name)
    case = next(c for c in pcb.collect(root) if c.id == f"pcb/{name}/generate_board.py::content")
    outcome = runner.evaluate(case, context(root), {})
    assert outcome.status == runner.PASS, outcome.detail
    # Stale on purpose: the committed schematic no longer matches.
    path = root / f"pcb/{name}/{name}.kicad_sch"
    path.write_text(
        path.read_text(encoding="utf-8").replace('"1k"', '"2k"').replace('"REG"', '"REG2"'),
        encoding="utf-8",
        newline="\n",
    )
    outcome = runner.evaluate(case, context(root), {})
    assert outcome.status == runner.FAIL
    assert f"{name}.kicad_sch: content differs from the committed file" in outcome.detail


def test_a_generated_board_that_is_not_committed_fails_the_content_case(board_repo, context):
    root = board_repo("rc_lowpass")
    (root / "pcb/rc_lowpass/rc_lowpass.kicad_pcb").unlink()
    case = next(c for c in pcb.collect(root) if c.id.endswith("generate_board.py::content"))
    outcome = runner.evaluate(case, context(root), {})
    assert outcome.status == runner.FAIL
    assert "rc_lowpass.kicad_pcb: generated, but no such file is committed" in outcome.detail


def test_no_fixture_file_names_a_library_of_a_kicad_installation():
    """0 references to a library outside the repository, in every file the writer wrote."""
    outside = re.compile(r"\$\{(?!KIPRJMOD\})[A-Z0-9_]+\}|Device:|Connector:|Resistor_SMD:|power:")
    texts = [
        p
        for name in BOARDS
        for p in (FIXTURES / "boards" / name).rglob("*")
        if p.is_file() and "fab" not in p.parts
    ]
    assert len(texts) > 20
    hits = [
        (p.name, m.group(0))
        for p in texts
        for m in outside.finditer(p.read_text(encoding="utf-8"))
        if m.group(0) != "${INTERSHEET_REFS}"
    ]
    assert hits == []


# --------------------------------------------------------------------------- #
# the library case
# --------------------------------------------------------------------------- #


def library_outcome(root, context, suffix=".kicad_sch"):
    case = next(c for c in pcb.collect(root) if c.id.endswith(f"{suffix}::library"))
    return runner.evaluate(case, context(root), {})


def test_a_symbol_from_a_library_of_the_machine_fails_the_library_case(board_repo, context):
    root = board_repo("rc_lowpass")
    path = root / "pcb/rc_lowpass/rc_lowpass.kicad_sch"
    path.write_text(
        path.read_text(encoding="utf-8").replace('(lib_id "rc_lowpass:R")', '(lib_id "Device:R")'),
        encoding="utf-8",
        newline="\n",
    )
    outcome = library_outcome(root, context)
    assert outcome.status == runner.FAIL
    assert "symbol library 'Device' is not in sym-lib-table of the project" in outcome.detail


@pytest.mark.parametrize(
    ("uri", "problem"),
    [
        ("${KICAD10_FOOTPRINT_DIR}/Resistor_SMD.pretty", "points outside the project"),
        ("${KIPRJMOD}/../../../elsewhere.pretty", "points outside the repository"),
        ("${KIPRJMOD}/gone.pretty", "does not exist"),
    ],
)
def test_a_table_that_points_out_of_the_project_fails_the_library_case(
    board_repo, context, uri, problem
):
    root = board_repo("rc_lowpass")
    table = root / "pcb/rc_lowpass/fp-lib-table"
    table.write_text(
        table.read_text(encoding="utf-8").replace("${KIPRJMOD}/rc_lowpass.pretty", uri),
        encoding="utf-8",
        newline="\n",
    )
    outcome = library_outcome(root, context, ".kicad_pcb")
    assert outcome.status == runner.FAIL and problem in outcome.detail


def test_a_file_without_symbols_uses_no_library(make_repo, context):
    root = make_repo()
    (root / "pcb/board").mkdir(parents=True)
    shutil.copyfile(FIXTURES / "kicad/clean.kicad_sch", root / "pcb/board/clean.kicad_sch")
    outcome = library_outcome(root, context)
    assert (
        outcome.status == runner.PASS
        and outcome.detail == "0 symbol libraries used, 0 outside the repository"
    )


# --------------------------------------------------------------------------- #
# the writer
# --------------------------------------------------------------------------- #


def test_the_writer_gives_the_same_files_in_every_run_with_lf_endings(tmp_path):
    first, second = writer.files(*small()), writer.files(*small())
    assert first == second
    assert sorted(first) == [
        "fp-lib-table",
        "sym-lib-table",
        "t.kicad_pcb",
        "t.kicad_pro",
        "t.kicad_sch",
        "t.kicad_sym",
        "t.pretty/C_0603.kicad_mod",
        "t.pretty/R_0603.kicad_mod",
    ]
    written = writer.write(*small(), tmp_path)
    assert all(b"\r" not in path.read_bytes() for path in written)
    for name in ("t.kicad_sch", "t.kicad_pcb", "t.kicad_sym", "t.pretty/R_0603.kicad_mod"):
        netlist.parse_sexpr(first[name])  # balanced, quoted where needed


def test_the_board_carries_the_nets_and_fields_of_the_circuit():
    text = writer.files(*small())["t.kicad_pcb"]
    assert '(net 1 "A")' in text and '(net 2 "B")' in text
    assert text.count('(net 1 "A")') == 3  # the net and one pad of each part
    assert '"MPN"' in text and '"X-1"' in text
    assert (
        '(footprint "t:R_0603"' in text
        and "${KIPRJMOD}/t.pretty" in writer.files(*small())["fp-lib-table"]
    )


def test_a_pad_of_a_turned_part_lies_where_kicad_puts_it():
    """A quarter turn counter-clockwise on a sheet whose y runs down: pad 1 (left) goes down."""
    _, board = small()
    assert board.pad("R1", "1") == (3.0 - 0.825, 3.0)
    assert board.pad("C1", "1") == pytest.approx((3.0, 7.0 + 0.775), abs=1e-9)
    assert board.pad("C1", "2") == pytest.approx((3.0, 7.0 - 0.775), abs=1e-9)


@pytest.mark.parametrize(
    ("build", "problem"),
    [
        (lambda c, b: c.net("A", ("R1", "2")), "pin 2 of R1 is already on B"),
        (lambda c, b: c.net("C", ("R9", "1")), "there is no part R9"),
        (lambda c, b: c.part("R1", symbols.resistor(), "1"), "the part R1 is added twice"),
        (
            lambda c, b: c.not_connected("R1", "1"),
            "pin 1 of R1 is on a net and cannot be declared open",
        ),
        (lambda c, b: b.place("R7", 0, 0), "R7 is no part with a footprint"),
        (lambda c, b: b.track("Z", [(0, 0), (1, 1)]), "the circuit has no net Z"),
        (
            lambda c, b: b.track("A", [(0, 0), (1, 1)], layer="In1.Cu"),
            "one of the layers F.Cu, B.Cu",
        ),
    ],
)
def test_a_circuit_that_contradicts_itself_is_refused(build, problem):
    with pytest.raises(writer.CircuitError) as failure:
        build(*small())
    assert problem in str(failure.value)


def test_a_pin_on_no_net_a_net_of_one_pin_and_an_unplaced_part_are_refused():
    c = writer.Circuit("t")
    c.part("R1", symbols.resistor(), "1k", footprints.chip("0603"))
    c.part("R2", symbols.resistor(), "1k", footprints.chip("0603"))
    c.net("A", ("R1", "1"), ("R2", "1"))
    c.net("LONELY", ("R1", "2"))
    with pytest.raises(writer.CircuitError) as failure:
        writer.schematic(c)
    assert "pin 2 (~) of R2 is on no net and not declared open" in str(failure.value)
    assert "net LONELY has one pin only (R1 pin 2)" in str(failure.value)
    c.net("LONELY", ("R2", "2"))
    board = writer.Board(c, width=5, height=5)
    board.place("R1", 1, 1)
    with pytest.raises(writer.CircuitError, match="not placed on the board: R2"):
        board.text()


def test_a_symbol_and_a_footprint_must_have_the_same_pins():
    c = writer.Circuit("t")
    c.part(
        "Q1",
        symbols.transistor("JFET_N", {"G": "1", "D": "2", "S": "3"}, description="n-channel JFET"),
        "J",
        footprints.sot23(5),
    )
    c.part("J1", symbols.connector(3), "J", footprints.pin_header(1, 3))
    for number in "123":
        c.net(f"N{number}", ("Q1", number), ("J1", number))
    board = writer.Board(c, width=10, height=10)
    board.place("Q1", 2, 2)
    board.place("J1", 6, 2)
    with pytest.raises(
        writer.CircuitError, match=r"do not have the same pins \(differing: \['4', '5'\]\)"
    ):
        board.text()


def test_an_open_pin_gets_a_mark_and_a_part_without_footprint_is_not_on_the_board():
    c = writer.Circuit("t")
    c.part("V1", symbols.source(), "DC 1", sim={"Device": "V", "Params": "dc=1"})
    c.part("J1", symbols.connector(3), "J")
    c.net("A", ("V1", "1"), ("J1", "1"))
    c.net("B", ("V1", "2"), ("J1", "2"))
    c.not_connected("J1", "3")
    c.text(".tran 1u 1m")
    text = writer.schematic(c)
    assert text.count("(no_connect") == 1 and '"Sim.Params"' in text and '".tran 1u 1m"' in text
    assert (
        "(on_board no)" in text
        and writer.files(c).keys() >= {"t.kicad_sch"}
        and "t.kicad_pcb" not in writer.files(c)
    )


def test_a_four_layer_board_declares_its_inner_layers():
    c, _ = small()
    board = writer.Board(c, width=10, height=10, copper_layers=4)
    board.place("R1", 3, 3)
    board.place("C1", 3, 7)
    board.zone("B", "In1.Cu")
    text = board.text()
    assert '(1 "In1.Cu" signal)' in text and '(2 "In2.Cu" signal)' in text and "(zone" in text


# --------------------------------------------------------------------------- #
# the land patterns
# --------------------------------------------------------------------------- #


def pads(footprint):
    return {p.number: (p.x, p.y, p.width, p.height, p.drill) for p in footprint.pads}


def test_the_default_patterns_are_the_ones_recorded_from_the_kicad_library():
    assert pads(footprints.chip("0603")) == {
        "1": (-0.825, 0.0, 0.8, 0.95, 0.0),
        "2": (0.825, 0.0, 0.8, 0.95, 0.0),
    }
    assert pads(footprints.chip("2512"))["2"] == (2.9625, 0.0, 1.225, 3.35, 0.0)
    assert pads(footprints.chip("1210", "C"))["1"] == (-1.475, 0.0, 1.15, 2.7, 0.0)
    five = pads(footprints.sot23(5))
    assert five["4"][:2] == (1.1375, 0.95) and five["5"][:2] == (1.1375, -0.95) and len(five) == 5
    assert pads(footprints.sot23(3))["3"][:2] == (0.9375, 0.0)
    assert pads(footprints.sc70(6))["6"][:2] == (0.8375, -0.65)
    assert pads(footprints.to220(3))["3"] == (5.08, 0.0, 1.905, 2.0, 1.1)
    assert pads(footprints.pin_header(2, 3))["4"] == (2.54, 2.54, 1.7, 1.7, 1.0)
    assert pads(footprints.dip(8))["5"][:2] == (7.62, 7.62) and pads(footprints.dip(4))["3"][
        :2
    ] == (7.62, 2.54)
    assert pads(footprints.soic(8))["8"][:2] == (2.475, -1.905)
    assert pads(footprints.dpak2())["2"] == (1.5, 0.0, 9.4, 10.8, 0.0)
    coax = footprints.coax_vertical()
    assert [p.number for p in coax.pads] == ["1", "2", "2", "2", "2"] and coax.pads[1].drill == 1.7


def test_a_size_passed_in_changes_the_pattern_and_its_name():
    wide = footprints.chip("0603", pad_width=1.0)
    assert wide.pad("1").width == 1.0 and wide.name != footprints.chip("0603").name
    header = footprints.pin_header(1, 4, pitch=2.0, drill=0.8, pad=1.35)
    assert pads(header)["4"] == (0.0, 6.0, 1.35, 1.35, 0.8) and "P2" in header.name
    part = footprints.module(
        "DCDC_X",
        {"1": (0.0, 0.0), "2": (0.0, 2.54), "4": (10.16, 0.0)},
        drill=1.0,
        pad=1.8,
        body=(-1.5, -2.0, 11.7, 9.0),
        source="data sheet of the part, read on a day",
    )
    assert [p.number for p in part.pads] == ["1", "2", "4"] and part.through
    with pytest.raises(KeyError, match="no chip pattern C 2512"):
        footprints.chip("2512", "C")
    with pytest.raises(KeyError, match="has no pad '9'"):
        header.pad("9")


# --------------------------------------------------------------------------- #
# the marks of polarity and of pin 1
# --------------------------------------------------------------------------- #

TWO_LEADS = {"pitch": 5.0, "drill": 0.8, "pad": 1.6, "body": (8.0, 8.0), "source": "data sheet"}
MODULE = {"1": (0.0, 0.0), "2": (0.0, 2.54), "4": (10.16, 0.0)}
MARKED = {
    "chip-cathode": (lambda: footprints.chip("0805", mark=footprints.CATHODE), "cathode"),
    "chip-plus": (lambda: footprints.chip("1206", "C", mark=footprints.PLUS), "plus"),
    "sod123": (lambda: footprints.sod("123"), "cathode"),
    "sod323": (lambda: footprints.sod("323"), "cathode"),
    "tht-plus": (lambda: footprints.two_pin_tht("CP", mark="plus", **TWO_LEADS), "plus"),
    "tht-cathode": (lambda: footprints.two_pin_tht("D", mark="cathode", **TWO_LEADS), "cathode"),
    "sot23-3": (lambda: footprints.sot23(3), "pin 1"),
    "sot23-5": (lambda: footprints.sot23(5), "pin 1"),
    "sot23-6": (lambda: footprints.sot23(6), "pin 1"),
    "sc70-5": (lambda: footprints.sc70(5), "pin 1"),
    "sc70-6": (lambda: footprints.sc70(6), "pin 1"),
    "soic8": (lambda: footprints.soic(8), "pin 1"),
    "soic14": (lambda: footprints.soic(14), "pin 1"),
    "d2pak": (lambda: footprints.dpak2(), "pin 1"),
    "to220": (lambda: footprints.to220(3), "pin 1"),
    "header": (lambda: footprints.pin_header(2, 3), "pin 1"),
    "dip8": (lambda: footprints.dip(8), "pin 1"),
    "module": (
        lambda: footprints.module(
            "M", MODULE, drill=1.0, pad=1.8, body=(-1.5, -2.0, 11.7, 9.0), source="data sheet"
        ),
        "pin 1",
    ),
}


def extent(shape):
    kind, *n = shape
    reach = n[2] if kind == "dot" else footprints.MARK_LINE / 2
    xs, ys = (n[:1], n[1:2]) if kind == "dot" else ((n[0], n[2]), (n[1], n[3]))
    return min(xs) - reach, min(ys) - reach, max(xs) + reach, max(ys) + reach


@pytest.mark.parametrize("name", sorted(MARKED))
def test_a_pattern_with_a_wrong_way_round_is_marked_at_pad_1(name):
    """On the silkscreen clear of every pad and of the body, nearest to pad 1; and on F.Fab."""
    build, mark = MARKED[name]
    footprint = build()
    assert footprint.mark == mark and footprint.silk and footprint.fab
    boxes = [extent(shape) for shape in footprint.silk]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)

    def gap(a0, b0, a1, b1) -> float:
        return math.hypot(max(a0 - x1, x0 - a1, 0.0), max(b0 - y1, y0 - b1, 0.0))

    pads = [
        (
            gap(p.x - p.width / 2, p.y - p.height / 2, p.x + p.width / 2, p.y + p.height / 2),
            p.number,
        )
        for p in footprint.pads
    ]
    # 0.15 mm is what the board house asks between a pad and the silkscreen.
    assert min(pads)[0] >= 0.15 and min(pads)[1] == "1"
    assert gap(*footprint.body) > 0.0, "a mark under the part cannot be seen when it is fitted"
    yard = footprint.courtyard
    assert yard[0] <= x0 and yard[1] <= y0 and yard[2] >= x1 and yard[3] >= y1
    for shape in footprint.fab:
        a0, b0, a1, b1 = extent(shape)
        body, room = footprint.body, 0.08
        assert a0 >= body[0] - room and a1 <= body[2] + room
        assert b0 >= body[1] - room and b1 <= body[3] + room
    text = writer.footprint_file(footprint)
    drawn = [n for n in netlist.parse_sexpr(text) if n[0] in ("fp_line", "fp_circle")]
    layers = [next(c[1] for c in n if isinstance(c, list) and c[0] == "layer") for n in drawn]
    assert layers.count("F.SilkS") == len(footprint.silk)
    assert layers.count("F.Fab") == len(footprint.fab)


def test_a_part_with_no_wrong_way_round_has_no_mark():
    for footprint in (
        footprints.chip("0603"),
        footprints.coax_vertical(),
        footprints.two_pin_tht("R", **TWO_LEADS),
    ):
        assert (footprint.mark, footprint.silk, footprint.fab) == ("", (), ())
    with pytest.raises(ValueError, match="no such mark: 'anode'"):
        footprints.chip("0603", mark="anode")


@pytest.mark.parametrize(
    ("symbol", "bare", "marked"),
    [
        (symbols.diode(), footprints.chip("0805"), footprints.chip("0805", mark="cathode")),
        (
            symbols.capacitor_polarised(),
            footprints.chip("1206", "C"),
            footprints.chip("1206", "C", mark="plus"),
        ),
    ],
)
def test_a_polarised_part_on_a_pattern_without_a_mark_is_refused(symbol, bare, marked):
    def board(footprint):
        c = writer.Circuit("t")
        c.part("X1", symbol, "X", footprint)
        c.part("R1", symbols.resistor(), "1k", footprints.chip("0603"))
        c.net("A", ("X1", "1"), ("R1", "1"))
        c.net("B", ("X1", "2"), ("R1", "2"))
        b = writer.Board(c, width=20.0, height=10.0)
        b.place("X1", 5.0, 5.0)
        b.place("R1", 14.0, 5.0)
        return b.text()

    with pytest.raises(writer.CircuitError, match="X1: the footprint .* has no mark for pad 1"):
        board(bare)
    assert '(layer "F.SilkS")' in board(marked)


def test_a_part_with_three_pins_on_a_pattern_without_a_mark_is_refused():
    import dataclasses

    c = writer.Circuit("t")
    bare = dataclasses.replace(footprints.sot23(3), mark="", silk=(), fab=())
    c.part("Q1", symbols.device("Q", [("1", "G")], [("2", "S"), ("3", "D")]), "Q", bare)
    c.part("J1", symbols.connector(3), "J", footprints.pin_header(1, 3))
    for number in "123":
        c.net(f"N{number}", ("Q1", number), ("J1", number))
    board = writer.Board(c, width=20.0, height=20.0)
    board.place("Q1", 5.0, 5.0)
    board.place("J1", 12.0, 5.0)
    with pytest.raises(writer.CircuitError, match="Q1: the footprint SOT-23 has no mark"):
        board.text()


# --------------------------------------------------------------------------- #
# what the board house can make, and the net classes
# --------------------------------------------------------------------------- #


def drc_types(make_repo, context, command, c, b) -> list[tuple[str, str]]:
    root = make_repo()
    writer.write(c, b, root / "pcb/t")
    ctx = context(root, kicad_cli=command)
    report = pcb.run_kicad(ctx, root / "pcb/t/t.kicad_pcb", "drc")
    return [(v["type"], v["description"]) for v in report.violations if v["severity"] == "error"]


def pads_joined(**board):
    """Two resistors in parallel with straight tracks: A along the top, B along the bottom."""
    c = writer.Circuit("t")
    for ref in ("R1", "R2"):
        c.part(ref, symbols.resistor(), "1k", footprints.chip("0603"))
    c.net("A", ("R1", "1"), ("R2", "1"))
    c.net("B", ("R1", "2"), ("R2", "2"))
    b = writer.Board(c, width=30.0, height=12.0, **board)
    b.place("R1", 8.0, 6.0, rotation=270.0)
    b.place("R2", 20.0, 6.0, rotation=270.0)
    return c, b


def join(b, width=None):
    b.track("A", [b.pad("R1", "1"), b.pad("R2", "1")], width=width)
    b.track("B", [b.pad("R1", "2"), b.pad("R2", "2")], width=width)


def test_the_rule_check_fails_a_track_that_the_board_house_cannot_make(
    make_repo, context, real_tool
):
    command = real_tool("kicad-cli")
    c, b = pads_joined()
    join(b, width=0.12)
    assert drc_types(make_repo, context, command, c, b) == []
    c, b = pads_joined()
    join(b, width=0.08)
    found = drc_types(make_repo, context, command, c, b)
    assert [kind for kind, _ in found] == ["track_width"] * 2
    assert "min width 0.1000 mm" in found[0][1]
    # The same track that one ounce of copper allows is too narrow for two.
    c, b = pads_joined(copper_oz=2)
    join(b, width=0.12)
    assert [k for k, _ in drc_types(make_repo, context, command, c, b)] == ["track_width"] * 2


def test_the_rule_check_holds_the_ring_the_hole_and_the_edge(make_repo, context, real_tool):
    c, b = pads_joined()
    join(b)
    b.via("A", (14.0, b.pad("R1", "1")[1]), size=0.7, drill=0.4)  # a ring of 0.15 mm
    b.track("B", [b.pad("R1", "2"), (0.3, b.pad("R1", "2")[1])])  # to 0.175 mm from the edge
    kinds = {k for k, _ in drc_types(make_repo, context, real_tool("kicad-cli"), c, b)}
    assert kinds == {"annular_width", "copper_edge_clearance"}


def test_a_net_class_holds_its_own_clearance_and_track_width(make_repo, context, real_tool):
    """The tracks run 1.65 mm apart (1.4 mm between them, 0.85 mm between the pads)."""
    command = real_tool("kicad-cli")
    c, b = pads_joined()
    b.net_class("HV", ["A"], clearance=0.5, track_width=0.4)
    join(b)
    assert [width for net, _, width, _ in b.tracks] == [0.4, 0.25]
    assert drc_types(make_repo, context, command, c, b) == []
    c, b = pads_joined()
    b.net_class("HV", ["A"], clearance=1.5)
    join(b)
    found = drc_types(make_repo, context, command, c, b)
    assert found and {kind for kind, _ in found} == {"clearance"}
    assert all("netclass 'HV' clearance 1.5000 mm" in text for _, text in found)


def test_limits_and_classes_that_make_no_sense_are_refused():
    with pytest.raises(writer.CircuitError, match="a track width of 0.05 mm is below the 0.1 mm"):
        pads_joined(track_width=0.05)
    with pytest.raises(writer.CircuitError, match="a clearance of 0.12 mm is below the 0.16 mm"):
        pads_joined(clearance=0.12, copper_oz=2)
    with pytest.raises(writer.CircuitError, match="no limits are recorded for 2 layers of 3 oz"):
        pads_joined(copper_oz=3)
    own = writer.HouseLimits(track=0.3, clearance=0.3, ring=0.3)
    _, b = pads_joined(copper_oz=3, limits=own, clearance=0.3, track_width=0.3)
    b.net_class("HV", ["A"], clearance=1.0)
    for args, problem in (
        (("HV", ["B"]), "the net class HV exists already"),
        (("Default", ["B"]), "the net class Default exists already"),
        (("X", ["A"]), "the net A is already in the class HV"),
        (("X", ["Z"]), "the circuit has no net Z"),
    ):
        with pytest.raises(writer.CircuitError, match=problem):
            b.net_class(*args)
    with pytest.raises(writer.CircuitError, match="net class X: a clearance of 0.2 mm is below"):
        b.net_class("X", ["B"], clearance=0.2)


KICAD_FILES = {
    "Resistor_SMD.pretty/R_0603_1608Metric": lambda: footprints.chip("0603"),
    "Resistor_SMD.pretty/R_2010_5025Metric": lambda: footprints.chip("2010"),
    "Capacitor_SMD.pretty/C_0805_2012Metric": lambda: footprints.chip("0805", "C"),
    "Package_TO_SOT_SMD.pretty/SOT-23": lambda: footprints.sot23(3),
    "Package_TO_SOT_SMD.pretty/SOT-23-6": lambda: footprints.sot23(6),
    "Package_TO_SOT_SMD.pretty/SOT-353_SC-70-5": lambda: footprints.sc70(5),
    "Diode_SMD.pretty/D_SOD-323": lambda: footprints.sod("323"),
    "Package_TO_SOT_THT.pretty/TO-220-3_Vertical": lambda: footprints.to220(3),
    "Connector_PinHeader_2.54mm.pretty/PinHeader_2x03_P2.54mm_Vertical": lambda: (
        footprints.pin_header(2, 3)
    ),
    "Package_SO.pretty/SOIC-8_3.9x4.9mm_P1.27mm": lambda: footprints.soic(8),
    "Package_DIP.pretty/DIP-8_W7.62mm": lambda: footprints.dip(8),
    "Connector_Coaxial.pretty/SMA_Amphenol_132134_Vertical": lambda: footprints.coax_vertical(),
}


@pytest.mark.parametrize("name", sorted(KICAD_FILES))
def test_a_default_pattern_has_the_pads_of_the_kicad_library_file_it_names(name):
    """Runs where KiCad is installed with its footprint library: the source of the defaults."""
    cli = os.environ.get("KICAD_CLI") or shutil.which("kicad-cli")
    library = Path(cli).resolve().parents[1] / "share/kicad/footprints" if cli else None
    if library is None or not (library / f"{name}.kicad_mod").is_file():
        pytest.skip("the KiCad footprint library is not installed beside kicad-cli")
    tree = netlist.parse_sexpr((library / f"{name}.kicad_mod").read_text(encoding="utf-8"))
    theirs = set()
    for pad in (n for n in tree if isinstance(n, list) and n[0] == "pad" and n[1]):
        at = next(c for c in pad if isinstance(c, list) and c[0] == "at")
        size = next(c for c in pad if isinstance(c, list) and c[0] == "size")
        drill = [c for c in pad if isinstance(c, list) and c[0] == "drill"]
        theirs.add(
            (
                pad[1],
                float(at[1]),
                float(at[2]),
                float(size[1]),
                float(size[2]),
                float(drill[0][1]) if drill else 0.0,
            )
        )
    ours = {(p.number, p.x, p.y, p.width, p.height, p.drill) for p in KICAD_FILES[name]().pads}
    assert {
        tuple(round(v, 4) if isinstance(v, float) else v for v in pad) for pad in ours
    } == theirs


def test_a_symbol_of_a_device_is_a_box_with_its_pins_on_the_grid():
    box = symbols.device(
        "OPTO", [("1", "A"), ("2", "K")], [("4", "C"), ("3", "E")], description="opto-isolator"
    )
    assert [(p.number, p.name, p.angle) for p in box.pins] == [
        ("1", "A", 0),
        ("2", "K", 0),
        ("4", "C", 180),
        ("3", "E", 180),
    ]
    assert all(math.isclose(p.y / 1.27, round(p.y / 1.27), abs_tol=1e-9) for p in box.pins)
    assert box.pin("1").x == -box.pin("4").x
    jfet = symbols.transistor(
        "JFET_N", {"G": "3", "D": "1", "S": "2"}, description="n-channel JFET"
    )
    assert {p.name: p.number for p in jfet.pins} == {"G": "3", "D": "1", "S": "2"}
    with pytest.raises(KeyError, match="has no pin '9'"):
        box.pin("9")
