"""The case ::fab: a board has a complete fabrication set, exported from it as it is.

The case reads files only. The committed set of the fixture board is the
starting point; each test breaks one thing. The last tests export with the
real ``kicad-cli``.
"""

import hashlib
import json

import pytest

from hwcheck import fab, netlist, pcb, runner

BOARD = "pcb/rc_lowpass/rc_lowpass.kicad_pcb"


@pytest.fixture
def repo(make_repo, with_basis, copy_fixture):
    root = with_basis(make_repo())
    copy_fixture(root, "boards/rc_lowpass", "pcb/rc_lowpass")
    return root


def outcome(root, context, **tools):
    case = next(c for c in pcb.collect(root) if c.id == f"{BOARD}::fab")
    return runner.evaluate(case, context(root, **tools), {})


def edit_manifest(root, change):
    path = root / "pcb/rc_lowpass/fab/MANIFEST.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    change(manifest)
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")


def test_the_committed_set_of_the_fixture_board_passes_without_any_program(repo, context):
    found = outcome(repo, context)
    assert found.status == runner.PASS, found.detail
    assert (
        "9 Gerber layers (F.Cu, B.Cu, F.Paste, B.Paste, F.SilkS, B.SilkS, F.Mask, B.Mask, Edge.Cuts)"
        in found.detail
    )
    assert "2 drill files, position file, parts list for 4 footprints" in found.detail


def test_a_board_without_a_set_fails(repo, context):
    import shutil

    shutil.rmtree(repo / "pcb/rc_lowpass/fab")
    found = outcome(repo, context)
    assert found.status == runner.FAIL
    assert "no fabrication set: fab/MANIFEST.json is missing" in found.detail


def test_a_set_without_its_drill_files_fails(repo, context):
    for name in ("rc_lowpass-PTH.drl", "rc_lowpass-NPTH.drl"):
        (repo / "pcb/rc_lowpass/fab" / name).unlink()
    found = outcome(repo, context)
    assert found.status == runner.FAIL
    assert (
        "fab/rc_lowpass-PTH.drl is missing" in found.detail
        and "fab/rc_lowpass-NPTH.drl is missing" in found.detail
    )
    # Taking them out of the manifest as well does not help.
    edit_manifest(repo, lambda m: m.update(drill=[]))
    found = outcome(repo, context)
    assert found.status == runner.FAIL and "no drill file in the set" in found.detail


@pytest.mark.parametrize("layer", ["F.Cu", "B.Mask", "Edge.Cuts"])
def test_a_set_without_a_required_layer_fails(repo, context, layer):
    def drop(manifest):
        (repo / "pcb/rc_lowpass/fab" / manifest["layers"].pop(layer)).unlink()

    edit_manifest(repo, drop)
    found = outcome(repo, context)
    assert found.status == runner.FAIL
    assert f"missing layer: {layer} of the board has no Gerber file in the set" in found.detail


def test_an_open_board_outline_fails(repo, context):
    """One of the four lines of the outline is taken away."""
    path = repo / BOARD
    text = path.read_text(encoding="utf-8")
    start = text.index("\t(gr_line")
    end = text.index("\t(gr_line", start + 1)
    path.write_text(text[:start] + text[end:], encoding="utf-8", newline="\n")
    found = outcome(repo, context)
    assert found.status == runner.FAIL
    assert (
        "the outline is open: 2 end(s) of a line on Edge.Cuts meet no other line, at (100, 100), (130, 100)"
        in found.detail
    )
    assert "the set is older than the board" in found.detail


def test_a_set_older_than_the_board_or_the_schematic_fails(repo, context):
    path = repo / BOARD
    path.write_text(
        path.read_text(encoding="utf-8").replace("(width 0.25)", "(width 0.3)", 1),
        encoding="utf-8",
        newline="\n",
    )
    found = outcome(repo, context)
    assert found.status == runner.FAIL
    assert found.data == [
        "the set is older than the board: rc_lowpass.kicad_pcb has changed since the export. "
        "Export it again (python -m hwcheck regen --all)"
    ]
    schematic = path.with_suffix(".kicad_sch")
    schematic.write_text(
        schematic.read_text(encoding="utf-8").replace('"1k"', '"2k"'),
        encoding="utf-8",
        newline="\n",
    )
    assert "the set is older than the schematic" in outcome(repo, context).detail


def test_a_set_older_than_the_net_classes_of_the_project_fails(repo, context):
    """The project file holds the clearances that the filled zones keep to."""
    path = (repo / BOARD).with_suffix(".kicad_pro")
    text = path.read_text(encoding="utf-8")
    assert '"clearance": 0.2' in text
    path.write_text(
        text.replace('"clearance": 0.2', '"clearance": 0.5'), encoding="utf-8", newline="\n"
    )
    found = outcome(repo, context)
    assert found.status == runner.FAIL and len(found.data) == 1
    assert (
        "the set is older than the project file: rc_lowpass.kicad_pro has changed" in found.detail
    )


@pytest.mark.parametrize(
    ("key", "file", "role"),
    [
        ("position", "rc_lowpass-pos.csv", "position file"),
        ("parts_list", "rc_lowpass-bom.csv", "parts list"),
    ],
)
def test_a_set_without_position_file_or_parts_list_fails(repo, context, key, file, role):
    (repo / "pcb/rc_lowpass/fab" / file).unlink()
    assert f"fab/{file} is missing" in outcome(repo, context).detail
    # Taking it out of the manifest as well does not help.
    edit_manifest(repo, lambda m: (m.update({key: ""}), m["files"].pop(file)))
    found = outcome(repo, context)
    assert found.status == runner.FAIL and found.data == [f"no {role} in the set"]


def test_a_footprint_without_a_line_in_the_parts_list_fails(repo, context):
    """The line of R1 is taken out of the exported parts list, and the manifest is made to agree."""
    path = repo / "pcb/rc_lowpass/fab/rc_lowpass-bom.csv"
    kept = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.startswith('"R1"')
    ]
    path.write_text("\n".join(kept) + "\n", encoding="utf-8", newline="\n")
    edit_manifest(
        repo,
        lambda m: m["files"].update({path.name: hashlib.sha256(path.read_bytes()).hexdigest()}),
    )
    found = outcome(repo, context)
    assert found.status == runner.FAIL
    assert found.data == ["footprints without a line in the parts list rc_lowpass-bom.csv: R1"]


def test_a_file_of_the_set_that_was_edited_or_added_by_hand_fails(repo, context):
    gerber = repo / "pcb/rc_lowpass/fab/rc_lowpass-F_Cu.gtl"
    gerber.write_text(
        gerber.read_text(encoding="utf-8") + "G04 touched*\n", encoding="utf-8", newline="\n"
    )
    (repo / "pcb/rc_lowpass/fab/notes.txt").write_text("by hand\n", encoding="utf-8")
    found = outcome(repo, context)
    assert found.status == runner.FAIL
    assert "fab/rc_lowpass-F_Cu.gtl was changed after the export" in found.detail
    assert "not part of the exported set: notes.txt" in found.detail


def test_a_checkout_with_crlf_line_endings_is_the_same_set(repo, context):
    for path in (repo / "pcb/rc_lowpass").rglob("*"):
        if path.is_file():
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert outcome(repo, context).status == runner.PASS


UNIT_LIST = (
    "Part,Manufacturer,MPN,Qty,Source,Unit Price,Currency,Price Date,Status,Notes\n"
    "Header,Example,FIXTURE-HEADER-2,QTY,Shop,0.10,EUR,2026-12-29,unverified,\n"
    "Resistor,Example,FIXTURE-R-1K,1,Shop,0.01,EUR,2026-12-29,unverified,\n"
)


def test_the_parts_of_the_board_are_on_the_parts_list_of_its_unit(repo, context):
    """With 'bom: file:' in hwcheck.yaml the exported parts list is held against the list of the unit."""
    (repo / "pcb/rc_lowpass/hwcheck.yaml").write_text(
        "bom:\n  file: bom/head/electronics.csv\n", encoding="utf-8"
    )
    (repo / "bom/head").mkdir(parents=True)
    unit = repo / "bom/head/electronics.csv"
    unit.write_text(UNIT_LIST.replace("QTY", "1"), encoding="utf-8", newline="\n")
    found = outcome(repo, context)
    assert found.status == runner.FAIL
    assert found.data == [
        "the board places 1 x FIXTURE-C-100N, which is not on bom/head/electronics.csv",
        "the board places 2 x FIXTURE-HEADER-2, bom/head/electronics.csv buys 1",
    ]
    unit.write_text(
        UNIT_LIST.replace("QTY", "2")
        + "Capacitor,Example,FIXTURE-C-100N,5,Shop,0.02,EUR,2026-12-29,unverified,\n",
        encoding="utf-8",
        newline="\n",
    )
    assert outcome(repo, context).status == runner.PASS
    unit.unlink()
    assert "bom/head/electronics.csv: no such parts list" in outcome(repo, context).detail


@pytest.mark.parametrize(
    ("items", "problems"),
    [
        ('(gr_rect (start 0 0) (end 5 5) (layer "Edge.Cuts"))', []),
        ('(gr_circle (center 0 0) (end 5 0) (layer "Edge.Cuts"))', []),
        (
            '(gr_line (start 0 0) (end 5 0) (layer "F.SilkS"))',
            ["the board has no outline on Edge.Cuts"],
        ),
        (
            '(gr_line (start 0 0) (end 5 0) (layer "Edge.Cuts")) (gr_arc (start 5 0) (mid 6 1) (end 5 2) (layer "Edge.Cuts"))'
            ' (gr_line (start 5 2) (end 0 2) (layer "Edge.Cuts")) (gr_line (start 0 2) (end 0 0) (layer "Edge.Cuts"))',
            [],
        ),
        (
            '(footprint "x" (fp_line (start 0 0) (end 1 0) (layer "Edge.Cuts")))',
            [
                "a footprint draws on Edge.Cuts: the outline is read from the board alone, draw it there"
            ],
        ),
    ],
)
def test_the_outline_is_closed_when_every_end_meets_another(items, problems):
    assert fab.outline_problems(netlist.parse_sexpr(f"(kicad_pcb {items})")) == problems


def test_an_export_holds_no_date_and_no_program_version():
    raw = (
        b"%TF.GenerationSoftware,KiCad,Pcbnew,10.0.9*%\r\n%TF.CreationDate,2026-12-29T15:14:51-07:00*%\r\n"
        b"%TF.FileFunction,Copper,L1,Top*%\r\nG04 Created by KiCad (PCBNEW 10.0.9) date 2026-12-29 15:14:51*\r\n"
        b"; DRILL file KiCad 10.0.9 date 2026-12-29T15:14:52\r\n; #@! TF.CreationDate,2026\r\nX1Y1D02*\r\n"
    )
    assert fab.normalised(raw) == b"%TF.FileFunction,Copper,L1,Top*%\nX1Y1D02*\n"


def test_the_real_export_reproduces_the_committed_set(repo, context, real_tool):
    """What kicad-cli exports from the fixture board today is the committed set, file by file."""
    ctx = context(repo, kicad_cli=real_tool("kicad-cli"))
    exported = fab.export(ctx, repo / BOARD)
    folder = repo / "pcb/rc_lowpass/fab"
    assert sorted(exported) == sorted(p.name for p in folder.iterdir())
    assert {
        name for name, data in exported.items() if (folder / name).read_bytes() != data
    } == set()
    assert fab.write(ctx, repo / BOARD) == []


def test_without_a_schematic_there_is_no_parts_list_to_export(repo, context, real_tool):
    (repo / "pcb/rc_lowpass/rc_lowpass.kicad_sch").unlink()
    from hwcheck.core import CheckFailed

    with pytest.raises(CheckFailed, match="no schematic rc_lowpass.kicad_sch beside the board"):
        fab.export(context(repo, kicad_cli=real_tool("kicad-cli")), repo / BOARD)
    assert "no schematic rc_lowpass.kicad_sch beside the board" in outcome(repo, context).detail
