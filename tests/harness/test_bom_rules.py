"""Parts-list rules: bom/RULES.yaml, orderable lines, per-unit summaries, forbidden parts."""

import datetime

import pytest

from hwcheck import bom, cli, spec
from hwcheck.core import CheckFailed

BASIS = """\
requirements:
  REQ-SYS-004:
    parameter: "Not in the head"
    value: "laser, switching converter, fan, steel or ferrite body above 10 mm3, RG316 cable"
  REQ-ELE-001:
    parameter: "Shim and lock controller"
    value: "one driver board; no Hall array"
"""

RULES = """\
schema_version: 1
columns: [Part, Manufacturer, MPN, Qty, Source, Unit Price, Currency, Price Date, Status, Notes]
currencies: [USD, EUR]
statuses:
  verified-page: the vendor page of this part number was opened on the price date
  quotation: the price is from a written quotation that the notes name
  unverified: neither the part number nor the price was checked
units:
  head: the head
  base-unit: the base unit
forbidden:
  - id: laser
    units: [head]
    what: a laser
    pattern: '\\blaser\\b(?![- ]cut)'
    states: {designation: laser, basis: {requirement: REQ-SYS-004}}
  - id: cable
    units: [head]
    what: a cable with a steel centre conductor
    pattern: 'RG[- ]?316'
    states: {designation: RG316 cable, basis: {requirement: REQ-SYS-004}}
  - id: magnetic-body
    units: [head]
    what: a steel or ferrite body above the volume limit
    pattern: '\\b(steel|ferrite)\\b'
    states: {designation: steel or ferrite body, basis: {requirement: REQ-SYS-004}}
    max_volume:
      value: 10
      unit: mm3
      basis: {requirement: REQ-SYS-004, text: "above 10 mm3"}
  - id: hall-sensor
    units: [head, base-unit]
    what: a Hall sensor
    pattern: '\\bhall\\b|MLX903\\d\\d'
    states: {designation: no Hall array, basis: {requirement: REQ-ELE-001}}
"""

HEADER = "Part,Manufacturer,MPN,Qty,Source,Unit Price,Currency,Price Date,Status,Notes\n"
# Made-up makers, part numbers and prices: no line here is a real offer.
CUBE = "Magnet cube 12.7 mm N52,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,2026-12-29,verified-page,price from 50 pieces at https://shop.example/ex-n52-127\n"
TRAY = "Tray (glass-filled laminate),Custom,TRAY-01,1,,180.00,USD,2026-12-29,quotation,quotation Q-17 of the machine shop\n"
WIRE = "Copper wire 1.0 mm,Example Wire,CU-100,1,Example Shop,12.50,EUR,2026-12-29,unverified,part number not checked\n"
GOOD = HEADER + CUBE + TRAY + WIRE


@pytest.fixture
def repo(make_repo, tmp_path):
    def make(files: dict[str, str] | None = None, rules: str = RULES):
        twin = tmp_path / "design_basis.yaml"
        twin.write_text(BASIS, encoding="utf-8", newline="\n")
        root = make_repo({"bom/RULES.yaml": rules, **(files or {})})
        spec.vendor(twin, commit="uncommitted", date="2026-12-29", root=root)
        return root

    return make


def case(root, ident):
    return next(c for c in bom.collect(root) if c.id == ident)


def findings(root, context, name="bom/head/mechanics.csv") -> list[str]:
    try:
        case(root, f"{name}::lint").execute(context(root))
    except CheckFailed as failure:
        return [f"{f['line']}:{f['column']}:{f['message']}" for f in failure.data]
    return []


# --------------------------------------------------------------------------- #
# the rules file
# --------------------------------------------------------------------------- #


def test_a_valid_rules_file_passes_and_is_summarised(repo, context):
    root = repo()
    assert case(root, "bom::rules").execute(context(root)).detail == (
        "2 units, 3 statuses, 2 currencies, 4 rules for what must not be on a parts list; "
        "1 number and 4 designations tied to the design basis, 0 differ"
    )
    # No grand total while the units are written by different packages.
    assert "bom::totals" not in [c.id for c in bom.collect(root)]


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (("schema_version: 1", "schema_version: 2"), "'schema_version' must be 1"),
        (
            ("Currency, Price Date, Status, Notes]", "Currency, Status, Notes]"),
            "'columns' must be exactly: Part, Manufacturer, MPN, Qty, Source, Unit Price, "
            "Currency, Price Date, Status, Notes",
        ),
        (
            ("  unverified: neither the part number nor the price was checked\n", ""),
            "'statuses' must explain exactly: verified-page, quotation, unverified",
        ),
        (("currencies: [USD, EUR]", "currencies: [dollars]"), "'currencies' must list"),
        (("  head: the head\n  base-unit: the base unit\n", "  {}\n"), "'units' must map"),
        (
            ("units: [head]\n    what: a laser", "units: [wrist]\n    what: a laser"),
            "forbidden[0] (laser): unknown unit 'wrist'",
        ),
        (
            ("pattern: 'RG[- ]?316'", "pattern: 'RG[316'"),
            "forbidden[1] (cable): 'pattern' is not a regular expression",
        ),
        (
            ("{designation: RG316 cable, basis", "{designation: RG174 cable, basis"),
            "forbidden[1] (cable).states: 'RG174 cable' is not in the text of REQ-SYS-004",
        ),
        (
            ("      value: 10\n", "      value: 20\n"),
            "forbidden[2] (magnetic-body).max_volume: 20 is not the number in 'above 10 mm3' "
            "(REQ-SYS-004)",
        ),
        (
            ("    states: {designation: laser, basis: {requirement: REQ-SYS-004}}\n", ""),
            "forbidden[0] (laser): 'states' must give the words of the requirement that forbid it",
        ),
    ],
)
def test_a_faulty_rules_file_fails_its_case(repo, context, change, problem):
    assert change[0] in RULES
    root = repo(rules=RULES.replace(*change))
    with pytest.raises(CheckFailed) as failure:
        case(root, "bom::rules").execute(context(root))
    assert problem in str(failure.value)


def test_a_parts_list_cannot_be_checked_against_faulty_rules(repo, context):
    root = repo(
        {"bom/head/mechanics.csv": GOOD},
        rules=RULES.replace("schema_version: 1", "schema_version: 2"),
    )
    with pytest.raises(CheckFailed, match="bom/RULES.yaml is not valid"):
        case(root, "bom/head/mechanics.csv::lint").execute(context(root))


def test_a_grand_total_beside_the_rules_fails(repo, context):
    root = repo({"bom/SUMMARY.md": "# Parts list totals\n"})
    with pytest.raises(CheckFailed, match="bom/SUMMARY.md: delete it"):
        case(root, "bom::rules").execute(context(root))


# --------------------------------------------------------------------------- #
# lint under the rules
# --------------------------------------------------------------------------- #


def test_an_orderable_parts_list_passes(repo, context):
    root = repo({"bom/head/mechanics.csv": GOOD})
    assert findings(root, context) == []
    assert case(root, "bom/head/mechanics.csv::lint").execute(context(root)).detail == (
        "3 lines (2 bought, 1 made): 1 verified-page, 1 quotation, 1 unverified; "
        "extended total 530.08 USD, 12.50 EUR; prices read from 2026-12-29 to 2026-12-29"
    )


@pytest.mark.parametrize(
    ("line", "finding"),
    [
        # the four things a bought line needs: part number, vendor, dated price, status
        (
            "Cube,Example Magnets,,64,Example Shop,5.47,USD,2026-12-29,verified-page,https://shop.example/c\n",
            "2:MPN:bought line without a manufacturer part number",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,,5.47,USD,2026-12-29,verified-page,\n",
            "2:Source:bought line without a vendor",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,,USD,2026-12-29,verified-page,\n",
            "2:Unit Price:price '' is not a number",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,,verified-page,\n",
            "2:Price Date:the price has no date (YYYY-MM-DD, the day it was read)",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,29.12.2026,verified-page,\n",
            "2:Price Date:'29.12.2026' is not a date written YYYY-MM-DD",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,2026-12-29,,\n",
            "2:Status:no status (one of verified-page, quotation, unverified)",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,2026-12-29,in stock,\n",
            "2:Status:'in stock' is not a status (one of verified-page, quotation, unverified)",
        ),
        # further rules
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,,2026-12-29,verified-page,\n",
            "2:Currency:no currency (one of USD, EUR)",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,$,2026-12-29,verified-page,\n",
            "2:Currency:'$' is not a currency of bom/RULES.yaml (one of USD, EUR)",
        ),
        (
            "Tray,Custom,TRAY-01,1,,180.00,USD,2026-12-29,quotation,\n",
            "2:Notes:status quotation: the notes must name the quotation",
        ),
        (
            "Tray,Custom,TRAY-01,1,,180.00,USD,2026-12-29,verified-page,\n",
            "2:Status:a part made to a drawing has no vendor page: use quotation or unverified",
        ),
        # a page that was read has an address, so that it can be read again
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,2026-12-29,verified-page,\n",
            "2:Notes:status verified-page: the notes must give the address of the page that "
            "was read (https://...), so that the price can be read again",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,2026-12-29,verified-page,see the shop\n",
            "2:Notes:status verified-page: the notes must give the address of the page that "
            "was read (https://...), so that the price can be read again",
        ),
        # a bought line without a price is not orderable, unless it says so itself
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,0,USD,2026-12-29,verified-page,https://shop.example/c\n",
            "2:Unit Price:a bought line with the price 0 and the status verified-page is not "
            "orderable: give the price that was read, or the status unverified",
        ),
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,0.00,USD,2026-12-29,quotation,quotation Q-17\n",
            "2:Unit Price:a bought line with the price 0 and the status quotation is not "
            "orderable: give the price that was read, or the status unverified",
        ),
        # a price cannot have been read on a day that has not come
        (
            "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,2027-01-01,unverified,\n",
            "2:Price Date:2027-01-01 lies in the future: the date is the day the price was read",
        ),
    ],
)
def test_each_rule_reports_line_and_column(repo, context, line, finding, monkeypatch):
    monkeypatch.setattr(bom, "today", lambda: datetime.date(2026, 12, 31))
    root = repo({"bom/head/mechanics.csv": HEADER + line})
    assert finding in findings(root, context)


@pytest.mark.parametrize(
    "line",
    [
        # the price 0 is allowed where the line says that nobody checked it, and for a made part
        "Cube,Example Magnets,EX-N52-127,64,Example Shop,0,USD,2026-12-29,unverified,price not known\n",
        "Tray,Custom,TRAY-01,1,,0,USD,2026-12-29,quotation,made in the own workshop: note W-1\n",
        # a price read today, and one read long ago: old is not wrong, and the summary dates it
        "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,2026-12-31,unverified,\n",
        "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,1999-01-01,unverified,\n",
        "Cube,Example Magnets,EX-N52-127,64,Example Shop,5.47,USD,2026-12-29,verified-page,http://shop.example/c?id=7\n",
    ],
)
def test_what_the_price_rules_allow_passes(repo, context, line, monkeypatch):
    monkeypatch.setattr(bom, "today", lambda: datetime.date(2026, 12, 31))
    root = repo({"bom/head/mechanics.csv": HEADER + line})
    assert findings(root, context) == []


def test_today_is_the_day_of_the_run():
    assert bom.today() == datetime.date.today()


def test_the_header_must_be_the_one_of_the_rules(repo, context):
    old = "Part,Manufacturer,MPN,Qty,Source,Unit Price,Notes\nCube,Example Magnets,EX-N52-127,64,Example Shop,5.47,\n"
    root = repo({"bom/head/mechanics.csv": old})
    assert findings(root, context) == [
        "1::the header must be exactly: Part,Manufacturer,MPN,Qty,Source,Unit Price,Currency,"
        "Price Date,Status,Notes"
    ]


def test_a_parts_list_outside_a_unit_folder_fails(repo, context):
    root = repo({"bom/optical/bom.csv": GOOD, "bom/loose.csv": GOOD})
    for name in ("bom/optical/bom.csv", "bom/loose.csv"):
        assert findings(root, context, name) == [
            "1::not in the folder of a unit: a parts list lies in bom/<unit>/, the unit being "
            "one of head, base-unit"
        ]


# --------------------------------------------------------------------------- #
# what must not be on a parts list
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("line", "finding"),
    [
        (
            "Laser diode 520 nm,Example,LD-520,1,Example Shop,90.00,USD,2026-12-29,unverified,\n",
            "2:Part:REQ-SYS-004: a laser must not be on a parts list of head ('Laser')",
        ),
        (
            "Coax jumper,Example,J-316,1,Example Shop,9.00,USD,2026-12-29,unverified,RG-316 0.3 m\n",
            "2:Notes:REQ-SYS-004: a cable with a steel centre conductor must not be on a parts "
            "list of head ('RG-316')",
        ),
        (
            "Screw M3 x 8 stainless steel,Example,M3X8-A2,4,Example Shop,0.10,USD,2026-12-29,unverified,\n",
            "2:Part:REQ-SYS-004: a steel or ferrite body above the volume limit must not be on a "
            "parts list of head ('steel'); a smaller body states 'magnetic volume <x> mm3' in "
            "its notes, at most 10 mm3",
        ),
        (
            "Spring pin steel,Example,SP-1,2,Example Shop,0.10,USD,2026-12-29,unverified,magnetic volume 14 mm3\n",
            "2:Notes:REQ-SYS-004: a steel or ferrite body above the volume limit must not be on a "
            "parts list of head: magnetic volume 14 mm3 is above 10 mm3",
        ),
        (
            "Hall sensor,Melexis,MLX90393SLW,16,Example Shop,2.90,USD,2026-12-29,unverified,\n",
            "2:Part:REQ-ELE-001: a Hall sensor must not be on a parts list of head ('Hall')",
        ),
    ],
)
def test_a_forbidden_part_in_the_head_is_found(repo, context, line, finding):
    root = repo({"bom/head/electronics.csv": HEADER + line})
    assert finding in findings(root, context, "bom/head/electronics.csv")


def test_what_is_allowed_is_not_found(repo, context):
    allowed = (
        # a steel body below the limit, declared
        "Spring pin steel,Example,SP-1,2,Example Shop,0.10,USD,2026-12-29,unverified,magnetic volume 4.2 mm3\n"
        # ... and one exactly at the limit: the requirement forbids a body above it
        "Spring pin steel,Example,SP-2,2,Example Shop,0.10,USD,2026-12-29,unverified,magnetic volume 10 mm3\n"
        "Spring pin steel,Example,SP-3,2,Example Shop,0.10,USD,2026-12-29,unverified,magnetic volume 10.0 mm3\n"
        # 'laser-cut' is a process, not a laser
        "Window sheet (laser-cut laminate),Custom,WIN-01,1,,9.00,USD,2026-12-29,unverified,\n"
    )
    root = repo({"bom/head/mechanics.csv": HEADER + allowed})
    assert findings(root, context) == []
    over = "Spring pin steel,Example,SP-4,2,Example Shop,0.10,USD,2026-12-29,unverified,magnetic volume 10.1 mm3\n"
    root = repo({"bom/head/mechanics.csv": HEADER + over})
    assert findings(root, context) == [
        "2:Notes:REQ-SYS-004: a steel or ferrite body above the volume limit must not be on a "
        "parts list of head: magnetic volume 10.1 mm3 is above 10 mm3"
    ]
    # The laser belongs to another unit, where the rule does not apply; a Hall sensor does not.
    base = (
        "Laser diode 520 nm,Example,LD-520,1,Example Shop,90.00,USD,2026-12-29,unverified,\n"
        "Hall sensor,Melexis,MLX90393SLW,1,Example Shop,2.90,USD,2026-12-29,unverified,\n"
    )
    root = repo({"bom/base-unit/modules.csv": HEADER + base})
    assert findings(root, context, "bom/base-unit/modules.csv") == [
        "3:Part:REQ-ELE-001: a Hall sensor must not be on a parts list of base-unit ('Hall')"
    ]


# --------------------------------------------------------------------------- #
# summaries per unit
# --------------------------------------------------------------------------- #


def test_summaries_are_written_per_unit_and_must_follow_the_files(repo, context):
    root = repo(
        {
            "bom/head/mechanics.csv": GOOD,
            "bom/head/electronics.csv": HEADER + WIRE.replace("CU-100", "CU-050"),
            "bom/base-unit/modules.csv": HEADER + CUBE,
        }
    )
    ctx = context(root)
    assert [c.id for c in bom.collect(root) if c.id.endswith("::summary")] == [
        "bom/base-unit::summary",
        "bom/head::summary",
    ]
    with pytest.raises(CheckFailed, match="bom/head/SUMMARY.md does not exist"):
        case(root, "bom/head::summary").execute(ctx)

    written = bom.write_summaries(root)
    assert [p.relative_to(root).as_posix() for p in written] == [
        "bom/base-unit/SUMMARY.md",
        "bom/head/SUMMARY.md",
    ]
    text = (root / "bom/head/SUMMARY.md").read_bytes()
    assert b"\r" not in text
    text = text.decode("utf-8")
    assert "# Parts lists of the head: summary" in text
    assert "| File | Lines | Bought | Made | Unverified | Total USD | Total EUR |" in text
    assert "| `electronics.csv` | 1 | 1 | 0 | 1 | 0.00 | 12.50 |" in text
    assert "| `mechanics.csv` | 3 | 2 | 1 | 1 | 530.08 | 12.50 |" in text
    assert "| **All files of this unit** | 4 | 3 | 1 | 2 | **530.08** | **25.00** |" in text
    assert "| verified-page | 1 |" in text and "| quotation | 1 |" in text
    # The dates of the prices are stated, not their age: the text is the same on every day.
    assert (
        "## Dates of the prices\n\n"
        "The oldest price was read on 2026-12-29 (`electronics.csv`, line 2), the\n"
        "newest on 2026-12-29. A price is as old as its date: read it again before\n"
        "ordering.\n"
    ) in text
    # An unverified line is counted and listed, never hidden.
    assert "## Unverified lines (2)" in text
    assert (
        "| `electronics.csv` | 2 | Copper wire 1.0 mm | Example Wire | CU-050 | 1 | 12.50 EUR | 2026-12-29 |"
        in text
    )
    assert (
        "| `mechanics.csv` | 4 | Copper wire 1.0 mm | Example Wire | CU-100 | 1 | 12.50 EUR | 2026-12-29 |"
        in text
    )
    assert case(root, "bom/head::summary").execute(ctx).detail == (
        "bom/head/SUMMARY.md matches: 4 lines, 2 unverified, 530.08 USD, 25.00 EUR"
    )
    base = (root / "bom/base-unit/SUMMARY.md").read_text(encoding="utf-8")
    assert "## Unverified lines (0)" in base and "No line of this unit is unverified." in base

    (root / "bom/head/mechanics.csv").write_text(HEADER + CUBE, encoding="utf-8", newline="\n")
    with pytest.raises(CheckFailed, match="bom/head/SUMMARY.md does not match"):
        case(root, "bom/head::summary").execute(ctx)


def test_the_summary_names_the_oldest_price(repo):
    old = WIRE.replace("2026-12-29", "2025-03-01").replace("CU-100", "CU-099")
    root = repo({"bom/head/mechanics.csv": GOOD + old})
    rules = bom.load_rules(root)
    text = bom.unit_summary(root, "head", rules).text
    assert "The oldest price was read on 2025-03-01 (`mechanics.csv`, line 5), the" in text
    assert "newest on 2026-12-29." in text


def test_a_summary_without_parts_lists_is_stale(repo, context):
    root = repo({"bom/head/SUMMARY.md": "# Parts lists of the head: summary\n"})
    with pytest.raises(CheckFailed, match="bom/head/SUMMARY.md: the unit has no parts list"):
        case(root, "bom/head::summary").execute(context(root))
    assert bom.write_summaries(root) == []


def test_a_summary_refuses_a_parts_list_that_fails_lint(repo, context):
    root = repo({"bom/head/mechanics.csv": HEADER + CUBE.replace(",64,", ",many,")})
    with pytest.raises(CheckFailed, match="bom/head/mechanics.csv does not pass lint"):
        case(root, "bom/head::summary").execute(context(root))
    with pytest.raises(CheckFailed, match="does not pass lint"):
        bom.write_summaries(root)


def test_the_command_writes_the_unit_summaries(repo, capsys, monkeypatch):
    for variable in ("OPENSCAD", "KICAD_CLI", "PIO", "HWCHECK_ROOT"):
        monkeypatch.delenv(variable, raising=False)
    root = repo({"bom/head/mechanics.csv": GOOD})
    assert cli.main(["bom", "--root", str(root)]) == 1  # no summary yet
    capsys.readouterr()
    assert cli.main(["bom", "--root", str(root), "--write-summary"]) == 0
    assert "wrote bom/head/SUMMARY.md" in capsys.readouterr().out
    assert cli.main(["bom", "--root", str(root)]) == 0
    assert "PASS   bom/head::summary" in capsys.readouterr().out


def test_the_command_says_when_there_is_nothing_to_total(repo, capsys, monkeypatch):
    monkeypatch.delenv("HWCHECK_ROOT", raising=False)
    root = repo()
    assert cli.main(["bom", "--root", str(root), "--write-summary"]) == 0
    assert "no parts list in any unit folder: nothing to write" in capsys.readouterr().out
    assert cli.main(["bom", "--root", str(root)]) == 0


def test_without_a_rules_file_the_base_lint_and_the_single_total_apply(make_repo, context):
    """A repository that has no bom/RULES.yaml is checked as before the rules existed."""
    old = "Part,Manufacturer,MPN,Qty,Source,Unit Price,Notes\nLens,Thorlabs,AC254-030-A,1,Thorlabs,112.00,\n"
    root = make_repo({"bom/optical/bom.csv": old})
    assert [c.id for c in bom.collect(root)] == [
        "bom::inventory",
        "bom/optical/bom.csv::lint",
        "bom::totals",
    ]
    assert case(root, "bom/optical/bom.csv::lint").execute(context(root)).detail == (
        "1 lines, extended total 112.00"
    )


# --------------------------------------------------------------------------- #
# a repository that declares the rules required, and the form of the file
# --------------------------------------------------------------------------- #

REQUIRED = """\
[project]
name = "scratch"

[tool.hwcheck]
required_files = ["bom/RULES.yaml"]
"""


def test_required_rules_that_are_missing_fail_and_no_list_passes_without_them(
    make_repo, context, capsys, monkeypatch
):
    """Without the declaration, a repository that lost its rules would be checked as before them."""
    for variable in ("OPENSCAD", "KICAD_CLI", "PIO", "HWCHECK_ROOT"):
        monkeypatch.delenv(variable, raising=False)
    old = (
        "Part,Manufacturer,MPN,Qty,Source,Unit Price,Notes\nLens,Example,L-1,1,Example Shop,1.00,\n"
    )
    root = make_repo({"pyproject.toml": REQUIRED, "bom/head/optics.csv": old})
    assert bom.under_rules(root) and not bom.has_rules(root)
    assert [c.id for c in bom.collect(root)] == [
        "bom::inventory",
        "bom::rules",
        "bom/head/optics.csv::lint",
        "bom/head::summary",
    ]
    with pytest.raises(CheckFailed, match=r"(?s)bom/RULES.yaml: 1 problem.*the file is missing"):
        case(root, "bom::rules").execute(context(root))
    with pytest.raises(CheckFailed, match="bom/RULES.yaml is not valid"):
        case(root, "bom/head/optics.csv::lint").execute(context(root))
    assert cli.main(["bom", "--root", str(root)]) == 1
    assert "FAIL   bom::rules" in capsys.readouterr().out
    assert cli.main(["bom", "--root", str(root), "--write-summary"]) == 2


def test_a_key_that_stands_twice_in_the_rules_is_refused(repo, context):
    root = repo(rules=RULES + "units:\n  head: the head\n")
    with pytest.raises(CheckFailed, match="the key 'units' stands twice in one mapping"):
        case(root, "bom::rules").execute(context(root))
