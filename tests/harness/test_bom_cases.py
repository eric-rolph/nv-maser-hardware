"""bom cases: lint, totals, links to drawings and to netlists."""

from decimal import Decimal

import pytest

from hwcheck import bom
from hwcheck.core import CheckFailed

HEADER = "Part,Manufacturer,MPN,Qty,Source,Unit Price,Notes\n"
GOOD = HEADER + (
    "Capacitor 100 nF,Murata,GRM188R71C104KA01D,10,DigiKey,0.10,decoupling\n"
    '"Jig, printed (PEEK)",Custom,JIG-01,1,Print shop,75.00,"made to cad/jig/jig.scad, in PEEK"\n'
    "Power op-amp,Texas Instruments,OPA548T,2,Mouser,11.90,coil driver\n"
)

NETLIST = """(export (version "E")
  (components
    (comp (ref "C1") (value "100n") (footprint "C_0603") (fields (field (name "MPN") "GRM188R71C104KA01D")))
    (comp (ref "C2") (value "100n") (footprint "C_0603") (fields (field (name "MPN") "GRM188R71C104KA01D")))
    (comp (ref "U1") (value "OPA548_CH0") (footprint "TO-220-7"))
    (comp (ref "U2") (value "OPA548_CH1") (footprint "TO-220-7"))
    (comp (ref "L1") (value "SPIRAL") (footprint "Coil")))
  (nets (net (name "A") (node (ref "C1") (pin "1")) (node (ref "U1") (pin "1")))))
"""
GENERATOR = f"from pathlib import Path\nPath('board.net').write_text({NETLIST!r}, encoding='utf-8', newline='\\n')\n"
MAPPING = """
    bom:
      file: bom/electronics/board_bom.csv
      parts:
        OPA548_CH0: OPA548T
        OPA548_CH1: OPA548T
        SPIRAL: null
      off_board: [JIG-01]
"""

EXPECT = """
    material: PEEK
    density_g_cm3: 1.3
    process: fdm
    tolerance_mm: 0.5
    min_wall_mm: 1.0
    min_feature_mm: 1.0
    expect:
      watertight: true
      bodies: 1
      enclosed_voids: 0
      bounding_box_mm: [1.0, 1.0, 1.0]
      mass_g: [0.0, 1.0]
"""


def lint(tmp_path, text: str) -> list[str]:
    path = tmp_path / "bom.csv"
    path.write_text(text, encoding="utf-8", newline="\n")
    return [f"{f['line']}:{f['column']}:{f['message']}" for f in bom.lint(path)]


# --------------------------------------------------------------------------- #
# lint
# --------------------------------------------------------------------------- #


def test_a_clean_parts_list_has_no_findings_and_a_total(tmp_path):
    assert lint(tmp_path, GOOD) == []
    assert bom.total(tmp_path / "bom.csv") == Decimal(
        "99.80"
    )  # 10 x 0.10 + 75.00 + 2 x 11.90, exactly


@pytest.mark.parametrize(
    ("text", "finding"),
    [
        (
            "Part,Manufacturer,Qty,Source,Unit Price,Notes\nR,Yageo,1,DigiKey,0.01,\n",
            "1:MPN:required column 'MPN' is missing",
        ),
        (
            HEADER + "R,Yageo,,1,DigiKey,0.01,\n",
            "2:MPN:bought line without a manufacturer part number",
        ),
        (HEADER + "R,Yageo,RC0603,1,,0.01,\n", "2:Source:bought line without a vendor"),
        (
            HEADER + "R,Yageo,RC0603,ten,DigiKey,0.01,\n",
            "2:Qty:quantity 'ten' is not a positive number",
        ),
        (
            HEADER + "R,Yageo,RC0603,0,DigiKey,0.01,\n",
            "2:Qty:quantity '0' is not a positive number",
        ),
        (
            HEADER + "R,Yageo,RC0603,1,DigiKey,$0.01,\n",
            "2:Unit Price:price '$0.01' is not a number",
        ),
        (HEADER + "R,Yageo,RC0603,1,DigiKey,RFQ,\n", "2:Unit Price:price 'RFQ' is not a number"),
        (HEADER + "R,Yageo,RC0603,1,DigiKey,nan,\n", "2:Unit Price:price 'nan' is not a number"),
        (HEADER + "R,Yageo,RC0603,1,DigiKey,-0.01,\n", "2:Unit Price:price '-0.01' is negative"),
        (HEADER + ",Yageo,RC0603,1,DigiKey,0.01,\n", "2:Part:the part has no name"),
        (
            HEADER + "R,,RC0603,1,DigiKey,0.01,\n",
            "2:Manufacturer:no manufacturer (write 'Custom' for a made part)",
        ),
        (HEADER + "R,Yageo,RC0603,1,DigiKey,0.01\n", "2::expected 7 fields as in the header"),
        (
            HEADER + "R,Yageo,RC0603,1,DigiKey,0.01,note,extra\n",
            "2::expected 7 fields as in the header",
        ),
        (HEADER, "1::the parts list has no lines"),
        (HEADER.replace("Notes", "Qty"), "1:Qty:column 'Qty' appears more than once"),
    ],
)
def test_each_lint_rule_reports_line_and_column(tmp_path, text, finding):
    assert finding in lint(tmp_path, text)


def test_a_made_part_needs_neither_part_number_nor_vendor(tmp_path):
    assert lint(tmp_path, HEADER + "Bracket,Custom CNC,,1,,40.00,made to drawing\n") == []


def test_an_empty_or_non_utf8_file_is_refused(tmp_path):
    path = tmp_path / "bom.csv"
    path.write_bytes(b"")
    with pytest.raises(CheckFailed, match="the file is empty"):
        bom.lint(path)
    path.write_bytes(HEADER.encode() + "Caf\xe9,Yageo,RC,1,DigiKey,1,\n".encode("latin-1"))
    with pytest.raises(CheckFailed, match="not UTF-8 text"):
        bom.lint(path)


def test_the_lint_case_lists_its_findings_as_data(make_repo, context):
    root = make_repo({"bom/x.csv": HEADER + "R,Yageo,,1,,0.01,\n"})
    case = next(c for c in bom.collect(root) if c.id == "bom/x.csv::lint")
    with pytest.raises(CheckFailed) as failure:
        case.execute(context(root))
    assert "2 lint finding(s)" in str(failure.value)
    assert [f["column"] for f in failure.value.data] == ["MPN", "Source"]


# --------------------------------------------------------------------------- #
# totals
# --------------------------------------------------------------------------- #


def totals_case(root):
    return next(c for c in bom.collect(root) if c.id == "bom::totals")


def test_totals_must_be_recorded_and_must_follow_the_files(make_repo, context):
    root = make_repo(
        {
            "bom/electronics/board_bom.csv": GOOD,
            "bom/optical/bom.csv": HEADER + "Lens,Thorlabs,AC254-030-A,1,Thorlabs,112.00,\n",
        }
    )
    ctx = context(root)
    with pytest.raises(CheckFailed, match="bom/SUMMARY.md does not exist"):
        totals_case(root).execute(ctx)

    written = bom.write_summary(root)
    text = written.read_bytes()
    assert b"\r" not in text
    assert b"| `electronics/board_bom.csv` | 3 | 99.80 |" in text
    assert b"| `optical/bom.csv` | 1 | 112.00 |" in text
    assert b"| **All files** | 4 | **211.80** |" in text
    assert "All files | 4 | 211.80" in totals_case(root).execute(ctx).detail

    (root / "bom/optical/bom.csv").write_text(
        HEADER + "Lens,Thorlabs,AC254-030-A,2,Thorlabs,112.00,\n", encoding="utf-8", newline="\n"
    )
    with pytest.raises(CheckFailed, match="does not match the parts lists as they are now"):
        totals_case(root).execute(ctx)


def test_totals_refuse_a_parts_list_that_fails_lint(make_repo, context):
    root = make_repo({"bom/x.csv": HEADER + "R,Yageo,RC0603,many,DigiKey,0.01,\n"})
    with pytest.raises(CheckFailed, match="bom/x.csv does not pass lint"):
        totals_case(root).execute(context(root))


# --------------------------------------------------------------------------- #
# links from drawings
# --------------------------------------------------------------------------- #


def model_case(make_repo, context, bom_block: str):
    root = make_repo(
        {
            "bom/mechanical/parts.csv": GOOD,
            "cad/jig/jig.scad": "cube(1);\n",
            "cad/jig/jig.expect.yaml": EXPECT + bom_block,
        }
    )
    case = next(c for c in bom.collect(root) if c.id == "cad/jig/jig.scad::bom")
    return case, context(root)


def test_a_drawing_whose_parts_list_line_exists_and_names_its_material_passes(make_repo, context):
    case, ctx = model_case(
        make_repo,
        context,
        "    bom:\n      - file: bom/mechanical/parts.csv\n        mpn: JIG-01\n        names: [PEEK]\n",
    )
    assert case.execute(ctx).detail == "JIG-01 in bom/mechanical/parts.csv"


@pytest.mark.parametrize(
    ("bom_block", "problem"),
    [
        ("", "no parts-list line is declared for this model"),
        (
            "    bom:\n      - file: bom/mechanical/none.csv\n        mpn: JIG-01\n",
            "bom/mechanical/none.csv: no such parts list",
        ),
        (
            "    bom:\n      - file: bom/mechanical/parts.csv\n        mpn: JIG-02\n",
            "no line with the part number JIG-02",
        ),
        (
            "    bom:\n      - file: bom/mechanical/parts.csv\n        mpn: JIG-01\n        min_qty: 2\n",
            "JIG-01 is bought 1 time\\(s\\), at least 2 needed",
        ),
        (
            "    bom:\n      - file: bom/mechanical/parts.csv\n        mpn: JIG-01\n        names: [aluminium]\n",
            "the line for JIG-01 does not name aluminium, which the drawing shows",
        ),
    ],
)
def test_a_drawing_that_its_parts_list_contradicts_or_omits_fails(
    make_repo, context, bom_block, problem
):
    case, ctx = model_case(make_repo, context, bom_block)
    with pytest.raises(CheckFailed, match=problem):
        case.execute(ctx)


def test_a_drawing_can_be_waived_with_a_reason(make_repo, context):
    case, ctx = model_case(
        make_repo, context, "    bom:\n      waived: reference drawing, not built\n"
    )
    assert case.execute(ctx).detail == "waived: reference drawing, not built"


# --------------------------------------------------------------------------- #
# cross-check with a generated netlist
# --------------------------------------------------------------------------- #


def netlist_case(make_repo, context, parts_list: str = GOOD, mapping: str = MAPPING):
    root = make_repo(
        {
            "bom/electronics/board_bom.csv": parts_list,
            "pcb/board/generate_schematic.py": GENERATOR,
            "pcb/board/hwcheck.yaml": mapping,
        }
    )
    case = next(c for c in bom.collect(root) if c.id == "pcb/board/generate_schematic.py::bom")
    return case, context(root)


def test_a_netlist_whose_every_component_is_bought_passes(make_repo, context):
    case, ctx = netlist_case(make_repo, context)
    assert case.execute(ctx).detail == "5 components match bom/electronics/board_bom.csv"


def test_a_component_with_no_parts_list_line_fails(make_repo, context):
    mapping = MAPPING.replace("        SPIRAL: null\n", "")
    case, ctx = netlist_case(make_repo, context, mapping=mapping)
    with pytest.raises(
        CheckFailed, match="netlist components with no parts-list line: L1 \\(SPIRAL\\)"
    ):
        case.execute(ctx)


def test_too_few_bought_and_parts_not_on_the_list_fail(make_repo, context):
    short = GOOD.replace("OPA548T,2,", "OPA548T,1,").replace("GRM188R71C104KA01D", "GRM-OTHER")
    case, ctx = netlist_case(make_repo, context, parts_list=short)
    with pytest.raises(CheckFailed) as failure:
        case.execute(ctx)
    message = str(failure.value)
    assert "the netlist places 2 x OPA548T, the parts list buys 1" in message
    assert "the netlist places 2 x GRM188R71C104KA01D, which is not on the parts list" in message
    assert "parts-list line 2 (GRM-OTHER, Capacitor 100 nF) is not placed by the netlist" in message


def test_a_parts_list_line_that_is_neither_placed_nor_off_board_fails(make_repo, context):
    case, ctx = netlist_case(
        make_repo, context, mapping=MAPPING.replace("off_board: [JIG-01]", "off_board: []")
    )
    with pytest.raises(
        CheckFailed, match="parts-list line 3 \\(JIG-01, Jig, printed \\(PEEK\\)\\) is not placed"
    ):
        case.execute(ctx)


def test_declarations_that_are_not_utf8_fail_the_case_and_stop_nothing(make_repo, context):
    root = make_repo(
        {
            "bom/electronics/board_bom.csv": GOOD,
            "pcb/board/generate_schematic.py": GENERATOR,
            "pcb/board/hwcheck.yaml": "bom:\n  file: caf\xe9.csv\n".encode("latin-1"),
        }
    )
    case = next(c for c in bom.collect(root) if c.id == "pcb/board/generate_schematic.py::bom")
    with pytest.raises(CheckFailed, match="hwcheck.yaml: not UTF-8 text \\(byte 16\\)"):
        case.execute(context(root))


def test_a_board_without_a_mapping_has_no_cross_check_and_a_bad_mapping_is_reported(
    make_repo, context
):
    root = make_repo(
        {"pcb/board/generate_schematic.py": GENERATOR, "bom/electronics/board_bom.csv": GOOD}
    )
    assert not any(c.id.endswith("generate_schematic.py::bom") for c in bom.collect(root))
    case, ctx = netlist_case(make_repo, context, mapping="bom:\n  parts: {}\n")
    with pytest.raises(CheckFailed, match="bom needs 'file'"):
        case.execute(ctx)
