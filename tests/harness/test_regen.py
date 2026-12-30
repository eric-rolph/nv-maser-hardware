"""``python -m hwcheck regen``: every generator again, and what changed."""

import json

import pytest

from conftest import REPO
from hwcheck import cli, regen
from hwcheck.core import Context
from hwcheck.pytest_plugin import require_tools
from hwcheck.tools import ToolLocator

GENERATOR = '''
    """Writes a model, a table, a mesh and a netlist into --out-dir."""
    import argparse
    from pathlib import Path

    # hwcheck: no-spec -- test generator

    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    (out / "part.scad").write_text("cube([1, 2, SIZE]);\\n", encoding="utf-8", newline="\\n")
    (out / "table.csv").write_text("a,b\\n1,2\\n", encoding="utf-8", newline="\\n")
    (out / "part.stl").write_bytes(b"solid part\\nendsolid part\\n")
    (out / "part.net").write_text("(export)\\n", encoding="utf-8", newline="\\n")
'''


@pytest.fixture
def repo(make_repo):
    return make_repo(
        {
            "cad/part/generate_part.py": GENERATOR.replace("SIZE", "3"),
            "cad/part/part.scad": "cube([1, 2, 3]);\n",
            "cad/part/table.csv": "a,b\n1,2\n",
            "cad/other/generate_other.py": GENERATOR.replace("SIZE", "9"),
            "cad/other/part.scad": "cube([1, 2, 9]);\n",
            "cad/other/table.csv": "a,b\n1,2\n",
        }
    )


def run(root, *args):
    return cli.main(["regen", "--root", str(root), *args])


def test_a_tree_that_is_up_to_date_changes_nothing(repo, capsys):
    assert run(repo, "--all") == 0
    assert capsys.readouterr().out.strip() == "2 generators, 0 fabrication sets: 0 changed files"
    # A mesh and a netlist are made for a check and not kept.
    assert not (repo / "cad/part/part.stl").exists() and not (repo / "cad/part/part.net").exists()


def test_a_generator_output_that_differs_from_the_committed_file_is_reported_and_written(
    repo, capsys
):
    (repo / "cad/part/part.scad").write_text("cube([1, 2, 4]);\n", encoding="utf-8", newline="\n")
    (repo / "cad/other/table.csv").unlink()
    assert run(repo, "--all", "--check") == 1
    out = capsys.readouterr().out
    assert "would change: cad/other/table.csv" in out and "would change: cad/part/part.scad" in out
    assert out.strip().endswith("2 generators, 0 fabrication sets: 2 changed files")
    assert (repo / "cad/part/part.scad").read_text(
        encoding="utf-8"
    ) == "cube([1, 2, 4]);\n"  # nothing written
    assert run(repo, "--all") == 0
    assert "changed: cad/part/part.scad" in capsys.readouterr().out
    assert (repo / "cad/part/part.scad").read_bytes() == b"cube([1, 2, 3]);\n"
    assert (repo / "cad/other/table.csv").is_file()
    assert run(repo, "--all", "--check") == 0


def test_a_mesh_that_is_committed_is_kept_up_to_date(repo, capsys):
    (repo / "cad/part/part.stl").write_bytes(b"old")
    assert run(repo, "--all", "--json") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["changed"] == ["cad/part/part.stl"] and report["exit_code"] == 0
    assert (repo / "cad/part/part.stl").read_bytes() == b"solid part\nendsolid part\n"


def test_a_folder_limits_what_is_run(repo, capsys):
    (repo / "cad/part/part.scad").write_text("stale\n", encoding="utf-8")
    (repo / "cad/other/part.scad").write_text("stale\n", encoding="utf-8")
    assert run(repo, "cad/other") == 0
    assert capsys.readouterr().out.strip().splitlines() == [
        "changed: cad/other/part.scad",
        "1 generators, 0 fabrication sets: 1 changed files",
    ]
    assert (repo / "cad/part/part.scad").read_text(encoding="utf-8") == "stale\n"


def test_a_folder_does_not_select_its_neighbour_of_a_longer_name(make_repo, capsys):
    """cad/head-magnet belongs to another package than cad/head."""
    root = make_repo(
        {
            f"cad/{name}/generate_part.py": GENERATOR.replace("SIZE", "3")
            for name in ("head", "head-magnet")
        }
    )
    for given in ("cad/head", "cad/head/", "./cad/head", "cad\\head", str(root / "cad/head")):
        assert run(root, given, "--check") == 1
        out = capsys.readouterr().out
        assert "would change: cad/head/part.scad" in out and "head-magnet" not in out, given
    assert run(root, "cad/head/generate_part.py") == 0
    assert not (root / "cad/head-magnet/part.scad").exists()


@pytest.mark.parametrize(
    ("given", "problem"),
    [
        ("cad/haed", "cad/haed: no such folder in the repository"),
        ("docs", "docs: holds no generator and no board"),
        ("..", "..: lies outside the repository"),
    ],
)
def test_a_folder_that_selects_nothing_is_an_error_and_not_an_up_to_date_tree(
    repo, capsys, given, problem
):
    (repo / "docs").mkdir()
    assert run(repo, "cad/part", given) == 2
    printed = capsys.readouterr()
    assert problem in printed.err and "0 changed files" not in printed.out


def test_a_blocked_generator_alone_makes_the_exit_code_two(repo, context):
    (repo / "cad/other/generate_other.py").write_text("import build123d\n", encoding="utf-8")
    for check in (False, True):
        report = regen.run(context(repo), check=check)
        assert report.failed == [] and len(report.blocked) == 1
        assert report.exit_code(check=check) == 2


def test_an_edited_file_of_a_fabrication_set_is_reported_and_exported_again(
    make_repo, with_basis, copy_fixture, context, real_tool
):
    root = with_basis(make_repo())
    copy_fixture(root, "boards/rc_lowpass", "pcb/rc_lowpass")
    ctx = context(root, kicad_cli=real_tool("kicad-cli"))
    gerber = root / "pcb/rc_lowpass/fab/rc_lowpass-F_Cu.gtl"
    exported = gerber.read_bytes()
    gerber.write_bytes(exported.replace(b"D02*", b"D03*", 1))
    assert gerber.read_bytes() != exported
    assert regen.run(ctx, check=True).changed == ["pcb/rc_lowpass/fab/rc_lowpass-F_Cu.gtl"]
    assert gerber.read_bytes() != exported  # --check writes nothing
    assert regen.run(ctx).changed == ["pcb/rc_lowpass/fab/rc_lowpass-F_Cu.gtl"]
    assert gerber.read_bytes() == exported


def test_all_or_a_folder_must_be_given(repo, capsys):
    assert run(repo) == 2
    assert run(repo, "--all", "cad/part") == 2
    assert "give --all, or one or more folders" in capsys.readouterr().err


def test_a_generator_that_fails_or_needs_a_missing_program_makes_the_exit_code_two(
    repo, capsys, context
):
    (repo / "cad/part/generate_part.py").write_text(
        "raise RuntimeError('bore radius is negative')\n", encoding="utf-8"
    )
    (repo / "cad/other/generate_other.py").write_text("import build123d\n", encoding="utf-8")
    report = regen.run(context(repo))  # the context of the self-tests has no kernel
    assert report.exit_code(check=False) == 2 and report.changed == []
    assert len(report.failed) == 1 and "bore radius is negative" in report.failed[0]
    assert (
        len(report.blocked) == 1
        and "cad/other/generate_other.py: build123d not found" in report.blocked[0]
    )
    text = regen.format_report(report, check=False)
    assert "BLOCKED  cad/other/generate_other.py" in text and text.endswith(
        "0 changed files, 1 blocked, 1 failed"
    )


def test_the_summaries_of_the_parts_lists_are_regenerated(make_repo, with_basis, capsys):
    import shutil

    root = with_basis(make_repo(), {"requirements": {}})
    (root / "bom").mkdir()
    rules = (REPO / "bom/RULES.yaml").read_text(encoding="utf-8")
    (root / "bom/RULES.yaml").write_text(
        rules[: rules.index("forbidden:")] + "forbidden: []\n", encoding="utf-8", newline="\n"
    )
    shutil.copyfile(REPO / "pyproject.toml", root / "pyproject.toml")
    (root / "bom/head").mkdir()
    (root / "bom/head/parts.csv").write_text(
        "Part,Manufacturer,MPN,Qty,Source,Unit Price,Currency,Price Date,Status,Notes\n"
        "Spacer,Custom,,2,,0.00,EUR,2026-12-29,unverified,made to the drawing\n",
        encoding="utf-8",
        newline="\n",
    )
    assert run(root, "--all") == 0
    assert "changed: bom/head/SUMMARY.md" in capsys.readouterr().out
    assert run(root, "--all", "--check") == 0


def test_this_repository_is_what_its_generators_and_exports_write(request):
    """``python -m hwcheck regen --all --check`` on the repository itself: 0 changed files.

    Needs the kernel and kicad-cli; where one is missing the test is skipped,
    or fails under ``--require-tools``, as the gate treats a missing program.
    """
    with Context(REPO, tools=ToolLocator()) as ctx:
        report = regen.run(ctx, check=True)
    if report.blocked and not report.failed:
        if require_tools(request.config):
            pytest.fail("a required tool is missing: " + "; ".join(report.blocked), pytrace=False)
        pytest.skip("; ".join(report.blocked))
    assert (report.failed, report.changed) == ([], [])
    assert report.generators >= 6 and report.boards >= 2
