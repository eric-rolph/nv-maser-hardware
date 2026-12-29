"""Regenerate-and-compare: what the cad generator cases accept and refuse.

The point of these tests is that the verdict is the same on Windows and on
Linux, although a careless generator writes different bytes on the two.
"""

import pytest

from hwcheck import cad, gen, runner, spec
from hwcheck.core import CheckFailed

GOOD = '''
    """Writes with explicit LF and UTF-8, into --out-dir."""
    import argparse
    from pathlib import Path

    from hwcheck import spec  # noqa: F401  (a real generator reads its numbers here)

    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().out_dir
    (out / "part.scad").write_text("cube([1, 2, 3]);\\n// second line\\n", encoding="utf-8", newline="\\n")
    with (out / "table.csv").open("w", encoding="utf-8", newline="") as handle:
        import csv
        writer = csv.writer(handle, lineterminator="\\n")
        writer.writerow(["a", "b"])
        writer.writerow([1, 2])
'''
GOOD_SCAD = "cube([1, 2, 3]);\n// second line\n"
GOOD_CSV = "a,b\n1,2\n"

PLATFORM_NEWLINES = """
    from pathlib import Path

    here = Path(__file__).resolve().parent
    (here / "part.scad").write_text("cube([1, 2, 3]);\\n// second line\\n", encoding="utf-8")
"""

CSV_DEFAULT = """
    import csv
    from pathlib import Path

    here = Path(__file__).resolve().parent
    with (here / "table.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["a", "b"])
        writer.writerow([1, 2])
"""

NO_ENCODING = """
    from pathlib import Path

    here = Path(__file__).resolve().parent
    with open(here / "part.scad", "w", newline="\\n") as handle:
        handle.write("cube([1, 2, 3]);\\n// second line\\n")
"""

CRASHES = """
    raise RuntimeError("bore radius is negative")
"""


def case(root, name):
    found = {c.id: c for c in cad.collect(root)}
    return found[f"cad/part/generate_part.py::{name}"]


def test_a_well_behaved_generator_passes_all_three_cases(make_repo, context):
    root = make_repo(
        {
            "cad/part/generate_part.py": GOOD,
            "cad/part/part.scad": GOOD_SCAD,
            "cad/part/table.csv": GOOD_CSV,
        }
    )
    ctx = context(root)
    assert "2 file(s) reproduced (--out-dir run)" in case(root, "content").execute(ctx).detail
    assert "byte-identical" in case(root, "byte-identical").execute(ctx).detail
    assert case(root, "spec-source").execute(ctx).detail == "imports hwcheck.spec"
    # The repository itself was not written to.
    assert sorted(p.name for p in (root / "cad/part").iterdir()) == [
        "generate_part.py",
        "part.scad",
        "table.csv",
    ]


def test_platform_newlines_fail_on_every_platform_while_the_content_passes(make_repo, context):
    root = make_repo(
        {"cad/part/generate_part.py": PLATFORM_NEWLINES, "cad/part/part.scad": GOOD_SCAD}
    )
    ctx = context(root)
    assert "1 file(s) reproduced (copy run)" in case(root, "content").execute(ctx).detail
    with pytest.raises(CheckFailed, match=r"part\.scad: platform-dependent line endings"):
        case(root, "byte-identical").execute(ctx)


def test_csv_writer_default_line_terminator_fails(make_repo, context):
    root = make_repo({"cad/part/generate_part.py": CSV_DEFAULT, "cad/part/table.csv": GOOD_CSV})
    ctx = context(root)
    case(root, "content").execute(ctx)
    with pytest.raises(
        CheckFailed,
        match=r"table\.csv: regenerated with CRLF line endings on every platform \(2 lines\)",
    ):
        case(root, "byte-identical").execute(ctx)


def test_a_missing_encoding_fails(make_repo, context):
    root = make_repo({"cad/part/generate_part.py": NO_ENCODING, "cad/part/part.scad": GOOD_SCAD})
    with pytest.raises(CheckFailed, match=r"part\.scad: opened in text mode without encoding="):
        case(root, "byte-identical").execute(context(root))


PATHLIB_NO_ENCODING = """
    from pathlib import Path

    here = Path(__file__).resolve().parent
    (here / "part.scad").write_text("cube([1, 2, 3]);\\n// 50 \\u00b5m, 2 \\u03a9\\n", newline="\\n")
"""
PATHLIB_SCAD = "cube([1, 2, 3]);\n// 50 \u00b5m, 2 \u03a9\n"

EXPLICIT_LOCALE = """
    from pathlib import Path

    here = Path(__file__).resolve().parent
    with open(here / "part.scad", "w", encoding="locale", newline="\\n") as handle:
        handle.write("cube([1, 2, 3]);\\n// second line\\n")
"""


@pytest.mark.parametrize("caller_mode", [None, "0", "1"])
def test_a_missing_encoding_fails_through_pathlib_whatever_the_callers_utf8_mode(
    make_repo, context, monkeypatch, caller_mode
):
    """pathlib settles a missing encoding itself, and differently in UTF-8 mode."""
    if caller_mode is None:
        monkeypatch.delenv("PYTHONUTF8", raising=False)
    else:
        monkeypatch.setenv("PYTHONUTF8", caller_mode)
    root = make_repo(
        {"cad/part/generate_part.py": PATHLIB_NO_ENCODING, "cad/part/part.scad": PATHLIB_SCAD}
    )
    ctx = context(root)
    # The text is the committed text on every system: the generator runs in
    # UTF-8 mode, so characters outside the machine's code page are no obstacle.
    assert "1 file(s) reproduced (copy run)" in case(root, "content").execute(ctx).detail
    # That its bytes would follow the locale of whoever runs it by hand is the
    # finding of the other case, under any setting of the caller.
    with pytest.raises(CheckFailed, match=r"part\.scad: opened in text mode without encoding="):
        case(root, "byte-identical").execute(ctx)


def test_an_encoding_left_to_the_locale_on_purpose_fails_too(make_repo, context):
    root = make_repo(
        {"cad/part/generate_part.py": EXPLICIT_LOCALE, "cad/part/part.scad": GOOD_SCAD}
    )
    with pytest.raises(CheckFailed, match=r"part\.scad: opened in text mode without encoding="):
        case(root, "byte-identical").execute(context(root))
    written = gen.WrittenFile("f.scad", b"", text_mode=True, newline="\n", encoding="locale")
    assert written.platform_encoding
    named = gen.WrittenFile("f.scad", b"", text_mode=True, newline="\n", encoding="utf-8")
    assert not named.platform_encoding


def test_a_stale_committed_file_fails_both_cases_with_a_diff(make_repo, context):
    root = make_repo(
        {
            "cad/part/generate_part.py": GOOD,
            "cad/part/part.scad": "cube([1, 2, 4]);\n// second line\n",
            "cad/part/table.csv": GOOD_CSV,
        }
    )
    ctx = context(root)
    with pytest.raises(CheckFailed) as failure:
        case(root, "content").execute(ctx)
    message = str(failure.value)
    assert "part.scad: content differs from the committed file" in message
    assert "-cube([1, 2, 4]);" in message and "+cube([1, 2, 3]);" in message
    assert "table.csv" not in message
    with pytest.raises(CheckFailed, match=r"part\.scad: content differs"):
        case(root, "byte-identical").execute(ctx)


def test_an_output_that_is_not_committed_fails(make_repo, context):
    root = make_repo({"cad/part/generate_part.py": GOOD, "cad/part/part.scad": GOOD_SCAD})
    with pytest.raises(CheckFailed, match=r"table\.csv: generated, but no such file is committed"):
        case(root, "content").execute(context(root))


def test_a_crashing_generator_fails_with_its_last_output(make_repo, context):
    root = make_repo({"cad/part/generate_part.py": CRASHES, "cad/part/part.scad": GOOD_SCAD})
    ctx = context(root)
    for name in ("content", "byte-identical"):
        with pytest.raises(
            CheckFailed, match="(?s)exited with code 1.*RuntimeError: bore radius is negative"
        ):
            case(root, name).execute(ctx)


ALSO_OTHER_FILES = """
    from pathlib import Path

    here = Path(__file__).resolve().parent
    (here / "part.scad").write_text("cube(1);\\n", encoding="utf-8", newline="\\n")
    (here / "limits.json").write_text('{"max_mm": 3}\\n', encoding="utf-8", newline="\\n")
    (here / "table.bin").write_bytes(bytes([1, 13, 10, 2]))
    (here / "run.log").write_text("rendered 1 part\\n", encoding="utf-8", newline="\\n")
"""


def test_every_committed_file_a_generator_writes_is_compared(make_repo, context):
    files = {
        "cad/part/generate_part.py": ALSO_OTHER_FILES,
        "cad/part/part.scad": "cube(1);\n",
        "cad/part/limits.json": '{"max_mm": 3}\n',
        "cad/part/table.bin": bytes([1, 13, 10, 2]),
    }
    root = make_repo(files)
    ctx = context(root)
    # The log is not committed and is no drawing: it is left alone.
    assert "3 file(s) reproduced (copy run): limits.json, part.scad, table.bin" in (
        case(root, "content").execute(ctx).detail
    )
    case(root, "byte-identical").execute(ctx)

    stale = make_repo(
        {
            **files,
            "cad/part/limits.json": '{"max_mm": 4}\n',
            "cad/part/table.bin": bytes([1, 10, 2]),
        }
    )
    ctx = context(stale)
    with pytest.raises(CheckFailed) as failure:
        case(stale, "content").execute(ctx)
    assert "limits.json: content differs from the committed file" in str(failure.value)
    assert "table.bin: content differs from the committed file" in str(failure.value)


READS_THE_BASIS = """
    import argparse
    from pathlib import Path

    from hwcheck import spec

    parser = argparse.ArgumentParser()
    parser.add_argument("{option}", type=Path, default=Path(__file__).resolve().parent)
    out = parser.parse_args().{attribute}
    edge = spec.load().value("part.edge_mm")
    (out / "part.scad").write_text(f"cube({{edge}});\\n", encoding="utf-8", newline="\\n")
"""


@pytest.mark.parametrize(
    ("option", "attribute", "mode"),
    [("--out-dir", "out_dir", "--out-dir run"), ("--folder", "folder", "copy run")],
)
def test_a_generator_reads_the_design_basis_of_the_repository_under_test(
    make_repo, context, tmp_path, monkeypatch, option, attribute, mode
):
    """Under the harness spec.load() finds the checked repository, not hwcheck's own."""
    monkeypatch.delenv("HWCHECK_ROOT", raising=False)
    basis = tmp_path / "design_basis.yaml"
    basis.write_text("part:\n  edge_mm: 7.25\n", encoding="utf-8", newline="\n")
    root = make_repo(
        {
            "cad/part/generate_part.py": READS_THE_BASIS.format(option=option, attribute=attribute),
            "cad/part/part.scad": "cube(7.25);\n",
        }
    )
    spec.vendor(basis, commit="uncommitted", date="2026-12-29", root=root)
    ctx = context(root)
    assert f"1 file(s) reproduced ({mode})" in case(root, "content").execute(ctx).detail
    case(root, "byte-identical").execute(ctx)
    assert case(root, "spec-source").execute(ctx).detail == "imports hwcheck.spec"


def test_a_generator_that_writes_nothing_fails(make_repo, context):
    root = make_repo({"cad/part/generate_part.py": "print('nothing to do')\n"})
    with pytest.raises(
        CheckFailed, match="wrote no .scad or .csv file and no file that is committed"
    ):
        case(root, "content").execute(context(root))


def test_failure_messages_carry_no_machine_specific_path(make_repo, context):
    root = make_repo({"cad/part/generate_part.py": CRASHES})
    ctx = context(root)
    with pytest.raises(CheckFailed) as failure:
        case(root, "content").execute(ctx)
    message = str(failure.value)
    assert "<scratch>" in message
    assert str(root) not in message and str(ctx.workdir) not in message


@pytest.mark.parametrize(
    "source",
    [
        "import hwcheck.spec\n",
        "from hwcheck import spec\n",
        "from hwcheck.spec import load\n",
        "# hwcheck: no-spec -- draws a fixed test pattern, no design numbers\nprint(1)\n",
    ],
)
def test_spec_source_accepts_the_import_and_a_reasoned_waiver(tmp_path, source):
    script = tmp_path / "generate_x.py"
    script.write_text(source, encoding="utf-8")
    assert gen.spec_source(script)


@pytest.mark.parametrize(
    "source", ["x = 20.51\n", "import hwcheck\n", "# hwcheck: no-spec\nx = 1\n"]
)
def test_spec_source_refuses_typed_in_numbers_and_an_unreasoned_waiver(tmp_path, source):
    script = tmp_path / "generate_x.py"
    script.write_text(source, encoding="utf-8")
    with pytest.raises(CheckFailed, match="does not import hwcheck.spec"):
        gen.spec_source(script)


@pytest.mark.parametrize("linesep", ["\n", "\r\n"])
def test_both_platform_variants_are_derived_whatever_the_host(monkeypatch, linesep):
    """The same two byte strings come out on a Windows host and a POSIX host."""
    monkeypatch.setattr(gen.os, "linesep", linesep)
    native = b"a\nb\n".replace(b"\n", linesep.encode())
    careless = gen.WrittenFile("f.scad", native, text_mode=True, newline=None, encoding="utf-8")
    assert careless.posix_bytes() == b"a\nb\n"
    assert careless.windows_bytes() == b"a\r\nb\r\n"
    explicit = gen.WrittenFile("f.scad", b"a\nb\n", text_mode=True, newline="\n", encoding="utf-8")
    assert explicit.posix_bytes() == explicit.windows_bytes() == b"a\nb\n"
    binary = gen.WrittenFile("f.bin", b"a\r\nb\n", text_mode=False, newline=None, encoding=None)
    assert binary.posix_bytes() == binary.windows_bytes() == b"a\r\nb\n"


# --------------------------------------------------------------------------- #
# every drawing is accounted for
# --------------------------------------------------------------------------- #

WRITES_BELOW = """
    from pathlib import Path

    out = Path(__file__).resolve().parent / "out"
    out.mkdir(exist_ok=True)
    (out / "part.scad").write_text("cube(1);\\n", encoding="utf-8", newline="\\n")
"""


EXPECT_PART = """
    material: PLA
    density_g_cm3: 1.25
    process: fdm
    tolerance_mm: 0.5
    min_wall_mm: 1.0
    min_feature_mm: 1.0
    expect:
      watertight: true
      bodies: 1
      enclosed_voids: 0
      bounding_box_mm: [1.0, 2.0, 3.0]
      mass_g: [0.0, 1.0]
    bom:
      waived: test part
"""


def generated_files(root):
    return next(c for c in cad.collect(root) if c.id == "cad::generated-files")


def test_a_committed_drawing_that_no_generator_writes_any_more_is_noticed(make_repo, context):
    """The leftover of a changed generator fails a case: no cad case may pass it by."""
    root = make_repo(
        {
            "cad/part/generate_part.py": GOOD,
            "cad/part/part.scad": GOOD_SCAD,
            "cad/part/part.expect.yaml": EXPECT_PART,
            "cad/part/table.csv": GOOD_CSV,
            "cad/part/old_table.csv": "a,b\n9,9\n",
        }
    )
    failed = [
        outcome
        for outcome in runner.run(cad.collect(root), context(root), {})
        if outcome.status == runner.FAIL
    ]
    # The part of this test is a made one with no drawing, which is a failure of its own.
    assert [outcome.case_id for outcome in failed] == [
        "cad::generated-files",
        "cad/part/part.scad::drawing",
    ]
    assert failed[0].data == ["cad/part/old_table.csv"]
    assert (
        "cad/part/old_table.csv: committed, but no generator writes it: delete it, or "
        "declare it under 'hand_written' in cad/part/hwcheck.yaml with the reason"
    ) in failed[0].detail


def test_every_drawing_is_generated_or_declared_hand_written_with_a_reason(make_repo, context):
    files = {
        "cad/part/generate_part.py": GOOD,
        "cad/part/part.scad": GOOD_SCAD,
        "cad/part/table.csv": GOOD_CSV,
        "cad/sub/generate_sub.py": WRITES_BELOW,
        "cad/sub/out/part.scad": "cube(1);\n",
        "cad/loose/bracket.scad": "cube(2);\n",
        "cad/loose/MEASURED.CSV": "x,y\n1,2\n",
        "cad/loose/notes.md": "not a drawing\n",
    }
    root = make_repo(files)
    with pytest.raises(CheckFailed) as failure:
        generated_files(root).execute(context(root))
    # The same two files on Windows and on Linux, whatever the case of the suffix.
    assert failure.value.data == ["cad/loose/MEASURED.CSV", "cad/loose/bracket.scad"]

    declared = make_repo(
        {
            "cad/loose/hwcheck.yaml": """
                hand_written:
                  bracket.scad: drawn by hand, it has no parameters
                  MEASURED.CSV: bench measurements of the first article
            """
        }
    )
    assert generated_files(declared).execute(context(declared)).detail == (
        "5 drawings under cad/: 3 written by a generator, 2 declared hand-written"
    )


@pytest.mark.parametrize(
    ("declaration", "problem"),
    [
        (
            "hand_written:\n  part.scad: I edited it\n",
            "cad/part/part.scad: declared hand-written, but cad/part/generate_part.py writes it",
        ),
        (
            "hand_written:\n  gone.scad: removed last week\n",
            "cad/part/hwcheck.yaml: declares gone.scad hand-written, but there is no such drawing",
        ),
        (
            "hand_written:\n  old_table.csv: ''\n",
            "cad/part/hwcheck.yaml: 'hand_written' must map a file name to the reason",
        ),
        (
            "hand_written: [old_table.csv]\n",
            "cad/part/hwcheck.yaml: 'hand_written' must map a file name to the reason",
        ),
    ],
)
def test_a_hand_written_declaration_must_be_true_and_reasoned(
    make_repo, context, declaration, problem
):
    root = make_repo(
        {
            "cad/part/generate_part.py": GOOD,
            "cad/part/part.scad": GOOD_SCAD,
            "cad/part/table.csv": GOOD_CSV,
            "cad/part/old_table.csv": "a,b\n9,9\n",
            "cad/part/hwcheck.yaml": declaration,
        }
    )
    with pytest.raises(CheckFailed) as failure:
        generated_files(root).execute(context(root))
    assert problem in str(failure.value)


def test_a_model_whose_suffix_is_not_lower_case_is_refused(make_repo, context):
    """Models are found by the suffix .scad: PART.SCAD would be drawn and never rendered."""
    root = make_repo(
        {
            "cad/part/PART.SCAD": "cube(1);\n",
            "cad/part/hwcheck.yaml": "hand_written:\n  PART.SCAD: drawn by hand\n",
        }
    )
    with pytest.raises(
        CheckFailed,
        match=r"cad/part/PART\.SCAD: rename it to end in \.scad: a model is found by that "
        "suffix, in lower case, on every system",
    ):
        generated_files(root).execute(context(root))


def test_a_generator_that_fails_leaves_its_drawings_unaccounted_for(make_repo, context):
    root = make_repo({"cad/part/generate_part.py": CRASHES, "cad/part/part.scad": GOOD_SCAD})
    with pytest.raises(
        CheckFailed,
        match="cad/part/generate_part.py did not run to its end, so the files it writes are not known",
    ):
        generated_files(root).execute(context(root))


def test_a_repository_without_drawings_passes(make_repo, context):
    root = make_repo({"README.md": "nothing drawn yet\n"})
    assert generated_files(root).execute(context(root)).detail == "0 drawings under cad/"
