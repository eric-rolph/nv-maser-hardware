"""The command line: sub-commands, exit codes, JSON output and maintenance."""

import io
import json
import subprocess
import sys

import pytest

from hwcheck import cli, spec

HEADER = "Part,Manufacturer,MPN,Qty,Source,Unit Price,Notes\n"
BASIS = "imaging:\n  frequency_mhz: 3.1\n"


@pytest.fixture
def repo_root(make_repo, tmp_path, monkeypatch):
    for variable in ("OPENSCAD", "KICAD_CLI", "PIO", "HWCHECK_ROOT"):
        monkeypatch.delenv(variable, raising=False)
    twin = tmp_path / "design_basis.yaml"
    twin.write_text(BASIS, encoding="utf-8", newline="\n")
    root = make_repo(
        {"bom/optical/bom.csv": HEADER + "Lens,Thorlabs,AC254-030-A,1,Thorlabs,112.00,\n"}
    )
    spec.vendor(twin, commit="uncommitted", date="2026-12-29", root=root)
    return root


def test_a_passing_area_exits_zero_and_prints_a_table(repo_root, capsys):
    assert cli.main(["spec", "--root", str(repo_root)]) == 0
    out = capsys.readouterr().out
    assert "PASS   spec::vendored-copy" in out
    assert "3 pass, 0 xfail, 0 skip, 0 fail, 0 xpass, 0 error" in out
    assert "tools: openscad:" in out


def test_a_failing_case_exits_one_and_explains(repo_root, capsys):
    (repo_root / spec.BASIS_PATH).write_text(
        "imaging:\n  frequency_mhz: 9.9\n", encoding="utf-8", newline="\n"
    )
    assert cli.main(["spec", "--root", str(repo_root)]) == 1
    out = capsys.readouterr().out
    assert "FAIL   spec::vendored-copy" in out and "does not match the hash" in out


def test_json_output_carries_outcomes_counts_and_data(repo_root, capsys):
    assert cli.main(["bom", "--root", str(repo_root), "--json"]) == 1  # no SUMMARY.md yet
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["counts"]["fail"] == 1 and payload["counts"]["pass"] == 2
    by_id = {o["case_id"]: o for o in payload["outcomes"]}
    assert by_id["bom::totals"]["status"] == "fail"
    assert by_id["bom::inventory"]["data"] == {"files": ["bom/optical/bom.csv"]}
    assert set(payload["tools"]) == {"openscad", "kicad-cli", "pio", "ngspice", "build123d"}


def test_write_summary_then_the_bom_area_passes(repo_root, capsys):
    assert cli.main(["bom", "--root", str(repo_root), "--write-summary"]) == 0
    assert "wrote bom/SUMMARY.md" in capsys.readouterr().out
    assert cli.main(["bom", "--root", str(repo_root)]) == 0


def test_the_keyword_option_selects_cases(repo_root, capsys):
    assert cli.main(["all", "--root", str(repo_root), "-k", "spec::", "-v"]) == 0
    out = capsys.readouterr().out
    assert "spec::loads" in out and "bom::" not in out and "hygiene::" not in out
    assert "1 top-level keys: imaging" in out


def test_all_reports_stale_known_defects(repo_root, capsys):
    (repo_root / "tests").mkdir()
    (repo_root / "tests/known_defects.yaml").write_text(
        'defects:\n  - audit: "gone"\n    source: hw-mech\n    cases:\n      - id: "cad/removed.scad::bodies"\n        match: x\n',
        encoding="utf-8",
        newline="\n",
    )
    assert cli.main(["all", "--root", str(repo_root), "-k", "spec::"]) == 1
    assert (
        "STALE  tests/known_defects.yaml lists cad/removed.scad::bodies" in capsys.readouterr().out
    )


def test_spec_vendor_replaces_the_copy(repo_root, tmp_path, capsys):
    newer = tmp_path / "newer.yaml"
    newer.write_text("imaging:\n  frequency_mhz: 2.9\n", encoding="utf-8", newline="\n")
    code = cli.main(
        [
            "spec",
            "--root",
            str(repo_root),
            "vendor",
            "--from",
            str(newer),
            "--commit",
            "0123abcd",
            "--date",
            "2026-12-30",
        ]
    )
    assert code == 0 and "vendored spec/design_basis.yaml (sha256 " in capsys.readouterr().out
    assert spec.load(repo_root).value("imaging.frequency_mhz") == 2.9
    assert spec.load(repo_root).source["commit"] == "0123abcd"
    assert (
        cli.main(
            [
                "spec",
                "--root",
                str(repo_root),
                "vendor",
                "--from",
                str(newer),
                "--commit",
                "tip",
                "--date",
                "2026-12-30",
            ]
        )
        == 2
    )
    assert "--commit must be a git hash" in capsys.readouterr().err


def test_require_tools_makes_a_missing_tool_a_failure(make_repo, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("KICAD_CLI", str(tmp_path / "not-installed"))
    root = make_repo({"pcb/board/board.kicad_sch": "(kicad_sch)\n"})
    assert cli.main(["pcb", "--root", str(root)]) == 0
    assert "SKIP   pcb/board/board.kicad_sch::erc" in capsys.readouterr().out
    assert cli.main(["pcb", "--root", str(root), "--require-tools"]) == 1
    assert "FAIL   pcb/board/board.kicad_sch::erc" in capsys.readouterr().out


def test_the_text_report_reaches_a_stream_that_cannot_encode_all_of_it(make_repo, monkeypatch):
    """Tool output can hold any byte; a console in a legacy code page still gets the report."""
    crash = "import sys\nsys.stderr.buffer.write(b'bore caf\\xe9 is negative\\n')\nsys.exit(1)\n"
    root = make_repo({"cad/part/generate_part.py": crash})
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252", newline="\n"))
    assert cli.main(["cad", "--root", str(root), "-k", "::content"]) == 1
    sys.stdout.flush()
    out = raw.getvalue().decode("cp1252")
    assert "FAIL   cad/part/generate_part.py::content" in out
    # The byte that is not UTF-8 arrives as the replacement character, which
    # cp1252 cannot encode: it is written as an escape, not as a traceback.
    assert "bore caf\\ufffd is negative" in out
    assert "0 pass, 0 xfail, 0 skip, 1 fail, 0 xpass, 0 error" in out


def test_the_module_runs_as_a_program():
    proc = subprocess.run(
        [sys.executable, "-m", "hwcheck", "--help"], capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0
    for name in ("cad", "pcb", "firmware", "bom", "spec", "hygiene", "all"):
        assert name in proc.stdout
