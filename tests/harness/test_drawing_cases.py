"""The case ::drawing: a made part has a drawing that its generator writes.

The scratch part is drawn by a small generator with ``cadlib.drawing``. No
render is needed: the case reads the drawing, the expectation file and the
design basis.
"""

import pytest

from cadlib import drawing as sheets
from hwcheck import cad, drawing, runner
from hwcheck import expect as expectations

GENERATOR = '''
    """Writes a block and its drawing."""
    import argparse
    from pathlib import Path

    from cadlib import drawing
    from hwcheck import spec

    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    (out / "part.scad").write_text("cube([20, 20, 20], center = true);\\n", encoding="utf-8", newline="\\n")
    sheet = drawing.Sheet(part="part", title="Test block", material="PLA", process="PROCESS",
                          tolerance_mm=0.5, basis_id=spec.load()["basis_id"])
    view = sheet.view("front", at=(60.0, 120.0))
    view.rect(-10.0, -10.0, 20.0, 20.0)
    view.dimension("width", (-10.0, -10.0), (10.0, -10.0), nominal_mm=20.0, tolerance_mm=0.5,
                   datum="A", method="caliper", what="width over the faces", offset_mm=-10.0)
    view.diameter("bore", (0.0, 0.0), 3.0, nominal_mm=6.0, tolerance_mm=(0.0, 1.0), datum="A",
                  method="pin gauge", what="bore")
    view.size((10.0, -10.0), (10.0, 10.0), nominal_mm=20.0)
    sheet.write(out / "part.drawing.svg")
    if "PROCESS" in ("laser-cut", "wire-edm"):
        drawing.write_dxf(out / "part.dxf", polylines=[([(0, 0), (20, 0), (20, 20), (0, 20)], True)])
'''

EXPECT = """
    material: PLA
    density_g_cm3: 1.25
    process: PROCESS
    tolerance_mm: 0.5
    min_wall_mm: 2.0
    min_feature_mm: 2.0
    OUTPUTS
    critical:
      - {id: width, what: width over the faces, nominal_mm: 20.0, tolerance_mm: 0.5, datum: A, method: caliper}
      - {id: bore, what: bore, nominal_mm: 6.0, tolerance_mm: [0.0, 1.0], datum: A, method: pin gauge}
    expect:
      watertight: true
      bodies: 1
      enclosed_voids: 0
      bounding_box_mm: [20.0, 20.0, 20.0]
      mass_g: [9.5, 10.5]
    bom:
      waived: test part
"""


@pytest.fixture
def part(make_repo, with_basis, context):
    """``part()`` -> (root, run): a scratch part with its outputs committed; run() gives the outcome."""

    def make(process="fdm", expect=EXPECT, commit=True):
        outputs = "outputs: [dxf, drawing]" if process in ("laser-cut", "wire-edm") else ""
        root = make_repo(
            {
                "cad/part/generate_part.py": GENERATOR.replace("PROCESS", process),
                "cad/part/part.expect.yaml": expect.replace("PROCESS", process).replace(
                    "OUTPUTS", outputs
                ),
            }
        )
        with_basis(root)
        if commit:
            from hwcheck import gen

            ctx = context(root)
            for name, written in gen.run_generator(
                ctx, root / "cad/part/generate_part.py"
            ).files.items():
                (root / "cad/part" / name).write_bytes(written.data)

        def run():
            ctx = context(root)
            found = {c.id: c for c in cad.collect(root)}
            case = found.get("cad/part/part.scad::drawing")
            return None if case is None else runner.evaluate(case, ctx, {})

        return root, run

    return make


def test_a_made_part_with_its_generated_drawing_passes(part):
    _, run = part()
    outcome = run()
    assert outcome.status == runner.PASS, outcome.detail
    assert "2 critical dimensions drawn and in the inspection table" in outcome.detail
    assert (
        "inspection table, 1 plain dimensions; title block PLA, fdm, DB-FIXTURE" in outcome.detail
    )


def test_a_made_part_without_a_drawing_is_not_finished(part):
    root, run = part()
    (root / "cad/part/part.drawing.svg").unlink()
    outcome = run()
    assert outcome.status == runner.FAIL
    assert (
        "not finished: no dimensioned drawing part.drawing.svg beside the model" in outcome.detail
    )


def test_a_drawing_without_one_critical_dimension_fails(part):
    extra = EXPECT.replace(
        "    expect:",
        "      - {id: height, what: height, nominal_mm: 20.0, tolerance_mm: 0.5, datum: B, method: caliper}\n"
        "    expect:",
    )
    _, run = part(expect=extra)
    outcome = run()
    assert outcome.status == runner.FAIL
    assert "critical dimension 'height' has no dimension in the drawing" in outcome.detail
    assert (
        "critical dimension 'height' has no row of the inspection table in the drawing"
        in outcome.detail
    )
    assert "'width'" not in outcome.detail and "'bore'" not in outcome.detail


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (
            "nominal_mm: 20.0, tolerance_mm: 0.5, datum: A",
            "nominal_mm: 21.0, tolerance_mm: 0.5, datum: A",
            "dimension 'width': nominal 20.00 mm, declared 21.00 mm",
        ),
        (
            "tolerance_mm: [0.0, 1.0]",
            "tolerance_mm: [0.0, 1.2]",
            "dimension 'bore': tolerance +1.00 / +0.00 mm, declared +1.20 / +0.00 mm",
        ),
        (
            "tolerance_mm: [0.0, 1.0]",
            "tolerance_mm: [-0.1, 1.0]",
            "dimension 'bore': tolerance +1.00 / +0.00 mm, declared +1.00 / -0.10 mm",
        ),
        (
            "datum: A, method: pin gauge",
            "datum: C, method: pin gauge",
            "dimension 'bore': datum 'A', declared 'C'",
        ),
        (
            "method: caliper",
            "method: micrometer",
            "dimension 'width': inspection method 'caliper', declared 'micrometer'",
        ),
        ("material: PLA", "material: PETG", "title block: material is 'PLA', expected 'PETG'"),
        (
            "tolerance_mm: 0.5\n    min_wall",
            "tolerance_mm: 0.6\n    min_wall",
            "title block: general-tolerance-mm is '0.50', expected '0.60'",
        ),
    ],
)
def test_a_drawing_that_disagrees_with_the_expectation_file_fails(part, old, new, message):
    assert old in EXPECT
    _, run = part(expect=EXPECT.replace(old, new))
    outcome = run()
    assert outcome.status == runner.FAIL
    assert message in outcome.detail


def test_a_drawing_that_no_generator_writes_fails(part, make_repo):
    root, run = part()
    drawn = (root / "cad/part/part.drawing.svg").read_bytes()
    generator = root / "cad/part/generate_part.py"
    generator.write_text(
        generator.read_text(encoding="utf-8").replace(
            'sheet.write(out / "part.drawing.svg")', "pass"
        ),
        encoding="utf-8",
        newline="\n",
    )
    (root / "cad/part/part.drawing.svg").write_bytes(drawn)
    outcome = run()
    assert outcome.status == runner.FAIL
    assert "part.drawing.svg: no generator of this folder writes it" in outcome.detail


def test_a_drawing_that_was_edited_or_not_regenerated_fails(part):
    root, run = part()
    path = root / "cad/part/part.drawing.svg"
    path.write_text(
        path.read_text(encoding="utf-8").replace(">20.00 ", ">20.50 "),
        encoding="utf-8",
        newline="\n",
    )
    outcome = run()
    assert outcome.status == runner.FAIL
    assert "differs from what generate_part.py writes now" in outcome.detail


def test_a_new_design_basis_makes_the_committed_drawing_stale(part, with_basis):
    root, run = part()
    with_basis(root, basis_id="DB-NEXT")
    outcome = run()
    assert outcome.status == runner.FAIL
    assert "differs from what generate_part.py writes now" in outcome.detail


def test_a_bought_part_needs_no_drawing(part):
    bought = "\n".join(
        line for line in EXPECT.splitlines() if "min_wall" not in line and "min_feature" not in line
    )
    _, run = part(process="bought", expect=bought, commit=False)
    assert run() is None


@pytest.mark.parametrize("process", ["laser-cut", "wire-edm"])
def test_a_part_cut_from_sheet_or_by_wire_needs_its_flat_outline_too(part, process):
    root, run = part(process=process)
    outcome = run()
    assert outcome.status == runner.PASS, outcome.detail
    assert "part.dxf with 1 entities" in outcome.detail
    (root / "cad/part/part.dxf").unlink()
    outcome = run()
    assert outcome.status == runner.FAIL
    assert "not finished: no flat outline (DXF) part.dxf beside the model" in outcome.detail


def test_a_flat_outline_with_nothing_drawn_in_it_fails(part):
    """The generator writes the empty file itself, so it is not stale: it is empty."""
    root, run = part(process="laser-cut", commit=False)
    generator = root / "cad/part/generate_part.py"
    text = generator.read_text(encoding="utf-8")
    start = text.index("polylines=[")
    generator.write_text(text[:start] + "polylines=[])\n", encoding="utf-8", newline="\n")
    from hwcheck import cli

    assert cli.main(["regen", "--root", str(root), "--all"]) == 0
    outcome = run()
    assert outcome.status == runner.FAIL
    assert "part.dxf: its ENTITIES section holds no outline" in outcome.detail


def test_a_made_part_must_list_a_critical_dimension(part):
    none = EXPECT[: EXPECT.index("    critical:")] + EXPECT[EXPECT.index("    expect:") :]
    _, run = part(expect=none)
    outcome = run()
    assert outcome.status == runner.FAIL
    assert "the expectation file lists no critical dimension" in outcome.detail
    assert (
        "the drawing dimensions bore, width with a tolerance that the expectation file does not list"
        in outcome.detail
    )


# --------------------------------------------------------------------------- #
# the form of a drawing, and of the key 'critical'
# --------------------------------------------------------------------------- #


def sheet():
    page = sheets.Sheet(
        part="p", title="T", material="PLA", process="fdm", tolerance_mm=0.5, basis_id="DB-X"
    )
    view = page.view("front", at=(50.0, 100.0))
    view.dimension(
        "w",
        (0.0, 0.0),
        (10.0, 0.0),
        nominal_mm=10.0,
        tolerance_mm=0.5,
        datum="A",
        method="caliper",
        what="width",
    )
    return page


def test_what_the_library_writes_is_what_the_gate_reads():
    read = drawing.parse(sheet().svg())
    assert read.title == {
        "part": "p",
        "material": "PLA",
        "process": "fdm",
        "general-tolerance-mm": "0.50",
        "basis-id": "DB-X",
    }
    assert [
        (d.id, d.nominal_mm, d.lower_mm, d.upper_mm, d.datum, d.method) for d in read.dimensions
    ] == [("w", 10.0, -0.5, 0.5, "A", "caliper")]
    assert [row.id for row in read.rows] == ["w"]
    assert read.dimensions[0].cells == ("10.00 \u00b10.50",)
    assert read.rows[0].cells == ("w", "width", "10.00", "9.50", "10.50", "A", "caliper")


def test_a_drawing_is_the_same_text_on_every_run_and_ends_lines_with_lf():
    assert sheet().svg() == sheet().svg()
    assert "\r" not in sheet().svg()


def test_an_attribute_that_the_drawing_does_not_show_does_not_count():
    """The reader of a drawing sees the text, not the attributes."""
    declared = expectations.parse(
        EXPECT.replace("PROCESS", "fdm")
        .replace("OUTPUTS", "")
        .replace("    ", "", 1)
        .replace("\n    ", "\n")
    )
    text = (
        sheet()
        .svg()
        .replace('data-nominal-mm="10.0"', 'data-nominal-mm="20.0"')
        .replace('data-id="w"', 'data-id="width"')
    )
    text = text.replace('data-part="p"', 'data-part="part"').replace(
        'data-basis-id="DB-X"', 'data-basis-id="DB-FIXTURE"'
    )
    found = drawing.problems(drawing.parse(text), declared, "part", "DB-FIXTURE")
    assert "dimension 'width': its text is '10.00 \u00b10.50', expected '20.00 \u00b10.50'" in found
    assert "title block: part 'part' is not shown as text" in found
    assert "title block: basis-id 'DB-FIXTURE' is not shown as text" in found


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("<svg><g class='hw-title-block'/>", "not well-formed XML"),
        ("<html/>", "the root element is not <svg>"),
        ("<svg/>", "expected exactly one title block (class hw-title-block), found 0"),
        (
            "<svg><g class='hw-title-block'/><g class='hw-dimension'/></svg>",
            "a dimension has no data-id",
        ),
        (
            "<svg><g class='hw-title-block'/><g class='hw-dimension' data-id='a' data-datum='A' "
            "data-method='m' data-nominal-mm='x' data-lower-mm='0' data-upper-mm='1'/></svg>",
            "dimension 'a': the attribute data-nominal-mm must be a number, found 'x'",
        ),
    ],
)
def test_what_is_not_a_drawing_is_refused(text, problem):
    with pytest.raises(drawing.DrawingError) as failure:
        drawing.parse(text)
    assert problem in str(failure.value)


@pytest.mark.parametrize(
    ("value", "text"),
    [(20.0, "20.00"), (0.012, "0.012"), (-0.05, "-0.05"), (6.35, "6.35"), (-0.0001, "0.00")],
)
def test_a_length_is_written_one_way(value, text):
    assert drawing.number(value) == text


@pytest.mark.parametrize(
    ("entry", "problem"),
    [
        (
            "{id: Width, what: w, nominal_mm: 1, tolerance_mm: 0.5, datum: A, method: m}",
            "critical[0].id must be",
        ),
        ("{id: w, nominal_mm: 1, tolerance_mm: 0.5, datum: A, method: m}", "needs 'what'"),
        (
            "{id: w, what: w, nominal_mm: 0, tolerance_mm: 0.5, datum: A, method: m}",
            "nominal_mm must be a positive",
        ),
        (
            "{id: w, what: w, nominal_mm: 1, tolerance_mm: [0.5, 0.1], datum: A, method: m}",
            "lower < upper",
        ),
        (
            "{id: w, what: w, nominal_mm: 1, tolerance_mm: 0.5, datum: A, method: m, fit: H7}",
            "unknown keys ['fit']",
        ),
        (
            "{id: w, what: w, nominal_mm: 1, tolerance_mm: 0.2, datum: A, method: m}",
            "a tolerance band of 0.4 mm is narrower than fdm holds (+-0.5 mm)",
        ),
    ],
)
def test_a_malformed_critical_dimension_is_refused(entry, problem):
    text = "\n".join(
        line[4:] for line in EXPECT.replace("PROCESS", "fdm").replace("OUTPUTS", "").splitlines()
    )
    start, end = text.index("critical:"), text.index("expect:")
    with pytest.raises(expectations.ExpectationError) as failure:
        expectations.parse(text[:start] + f"critical:\n  - {entry}\n" + text[end:])
    assert any(problem in found for found in failure.value.problems), failure.value.problems


def test_a_dxf_outline_is_plain_text_with_its_entities(tmp_path):
    path = sheets.write_dxf(
        tmp_path / "o.dxf", polylines=[([(0, 0), (5, 0), (5, 5)], True)], circles=[((1, 1), 0.5)]
    )
    data = path.read_bytes()
    assert cad.not_of_its_kind("o.dxf", data) is None and b"\r" not in data
    assert drawing.dxf_entities(data) == 2


def block_problems(old: str, new: str) -> list[str]:
    """What the gate says of the drawing of the fixture block after a change of its text."""
    from conftest import FIXTURES

    folder = FIXTURES / "cad/block"
    text = (folder / "block.drawing.svg").read_text(encoding="utf-8")
    assert old in text, old
    declared = expectations.parse((folder / "block.expect.yaml").read_text(encoding="utf-8"))
    read = drawing.parse(text.replace(old, new, 1))
    return drawing.problems(read, declared, "block", read.title["basis-id"])


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (">30.00 \u00b10.50<", ">130.00 \u00b10.50<", "dimension 'length': its text is '130.00"),
        (">30.00 \u00b10.50<", ">30.00<", "dimension 'length': its text is '30.00', expected"),
        (">6.00 +1.00 / +0.00<", ">6.00 +0.00 / +1.00<", "dimension 'slot-width': its text is"),
        (">29.50<", ">30.50<", "row of the inspection table 'length': its text is"),
        (">30.50<", ">29.50<", "row of the inspection table 'length': its text is"),
        (">A</text><text", "></text><text", "row of the inspection table 'length': its text is"),
        (">depth gauge<", ">ruler<", "row of the inspection table 'floor': its text is"),
        (
            ">length over the two end faces<",
            "><",
            "row of the inspection table 'length': its text is",
        ),
        (">12.00<", ">21.00<", "a plain dimension: its text is '21.00', expected '12.00'"),
    ],
)
def test_a_text_that_is_not_what_the_attributes_say_is_found_cell_by_cell(old, new, problem):
    assert block_problems("</svg>", "</svg>") == []
    assert any(found.startswith(problem) for found in block_problems(old, new)), block_problems(
        old, new
    )


def test_a_prefix_is_a_count_and_the_sign_of_a_diameter_and_nothing_else():
    text = sheet().svg()
    assert 'data-prefix=""' in text
    with pytest.raises(drawing.DrawingError, match="data-prefix may be a count and the sign"):
        drawing.parse(text.replace('data-prefix=""', 'data-prefix="1"', 1))


def test_a_plain_size_needs_no_tolerance_and_no_critical_entry():
    """The general tolerance holds for it: it is drawn, and it is not in the inspection table."""
    page = sheet()
    view = page.views[0]
    view.size((0.0, 0.0), (0.0, 7.5), nominal_mm=7.5)
    view.size_diameter((5.0, 5.0), 1.5, nominal_mm=3.0, count=4)
    read = drawing.parse(page.svg())
    assert [(s.prefix, s.nominal_mm, s.cells) for s in read.sizes] == [
        ("", 7.5, ("7.50",)),
        ("4x \u2300", 3.0, ("4x \u23003.00",)),
    ]
    assert [row.id for row in read.rows] == ["w"]


def test_a_size_that_is_not_the_length_it_is_drawn_at_is_refused():
    page = sheet()
    view = page.views[0]
    more = {"tolerance_mm": 0.5, "datum": "A", "method": "caliper", "what": "x"}
    with pytest.raises(
        ValueError, match=r"dimension a: the line is drawn 20.00 mm long and says 35"
    ):
        view.dimension("a", (0.0, 0.0), (20.0, 0.0), nominal_mm=35.0, **more)
    with pytest.raises(
        ValueError, match=r"dimension b: the line is drawn 6.00 mm long and says 3.00"
    ):
        view.diameter("b", (0.0, 0.0), 3.0, nominal_mm=3.0, **more)
    with pytest.raises(ValueError, match="size: the line is drawn 5.00 mm long"):
        view.size((0.0, 0.0), (3.0, 4.0), nominal_mm=4.0)
    with pytest.raises(ValueError, match="size: the line is drawn 2.00 mm long"):
        view.size_diameter((0.0, 0.0), 1.0, nominal_mm=1.0)
    assert "underline" not in page.svg()
    view.size((0.0, 0.0), (3.0, 4.0), nominal_mm=500.0, to_scale=False)  # a broken view, say
    assert page.svg().count('text-decoration="underline"') == 1
    view.size((0.0, 0.0), (10.0004, 0.0), nominal_mm=10.0)  # a rounded point of a projection


def test_the_fixture_drawings_give_a_size_and_a_place_for_every_feature():
    """The examples that design packages copy can be made from their drawing alone."""
    from conftest import FIXTURES

    shown = {}
    for name in ("block", "plate", "shim"):
        text = (FIXTURES / f"cad/{name}/{name}.drawing.svg").read_text(encoding="utf-8")
        read = drawing.parse(text)
        shown[name] = sorted(
            item.prefix + drawing.number(item.nominal_mm)
            for item in (*read.dimensions, *read.sizes)
        )
    assert shown == {
        # length, width, height; slot: width, place, material below it
        "block": sorted(["30.00", "20.00", "10.00", "6.00", "12.00", "6.00"]),
        # length, width, thickness; bore: diameter and place
        "plate": sorted(["40.00", "24.00", "6.00", "\u23008.00", "20.00", "12.00"]),
        "shim": sorted(["30.00", "20.00", "1.00", "\u23006.00", "15.00", "10.00"]),
    }


def test_the_text_of_an_upright_dimension_reads_from_the_right_and_stands_beside_its_line():
    page = sheet()
    page.views[0].size((10.0, 0.0), (10.0, 20.0), nominal_mm=20.0, offset_mm=-10.0)
    page.views[0].size((10.0, 0.0), (10.0, 1.0), nominal_mm=1.0, offset_mm=-20.0)
    text = page.svg()
    # The line lies at x = 70 of the sheet, from y = 100 to 80: the text is left of it, turned by -90.
    assert '<text x="69" y="90"' in text and "rotate(-90 69 90)" in text
    # One millimetre has no room for arrows: its text stands behind the end of the line.
    assert (
        '<text x="81" y="93"' in text
        and 'text-anchor="start" transform="rotate(-90 81 93)"' in text
    )
