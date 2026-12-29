"""exports: the twin's export bundle is vendored with one hash per file."""

import hashlib
import json

import pytest

from hwcheck import cli, exports, spec
from hwcheck.core import CheckFailed

BASIS = "plate_cube_edge_m: 0.0127\n"
PREDICTION = "item: S04\ndead_time_s: [0.0001915, 0.000199]\n"
BLOCKS = "index,x_mm,y_mm\n0,-44.625,-44.625\n1,-31.875,-44.625\n"
MAP = b"\x93NUMPY\x01\x00v\x00\r\n\x00binary"  # holds CR LF and NUL bytes: not text
COMMIT = "0123abcd"


@pytest.fixture
def bundle(tmp_path):
    """A made-up ``exports/hardware`` folder of the twin."""
    folder = tmp_path / "twin" / "exports" / "hardware"
    files = {
        "README.md": b"# Exports for the hardware repository\n",
        "predictions/S04.yaml": PREDICTION.encode(),
        # as a Windows checkout without .gitattributes would hold it
        "geometry/plate_blocks.csv": BLOCKS.replace("\n", "\r\n").encode(),
        "tables/field_map.npz": MAP,
    }
    for name, data in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return folder


@pytest.fixture
def root(make_repo, tmp_path):
    twin = tmp_path / "design_basis.yaml"
    twin.write_text(BASIS, encoding="utf-8", newline="\n")
    root = make_repo({".gitattributes": "* text=auto eol=lf\n*.npz binary\n"})
    spec.vendor(twin, commit="uncommitted", date="2026-12-29", root=root)
    return root


@pytest.fixture
def vendored(root, bundle):
    exports.vendor(bundle, commit=COMMIT, date="2026-12-29", root=root)
    return root


def exports_case(root):
    return next(c for c in spec.collect(root) if c.id == "spec::exports")


def test_vendoring_copies_every_file_and_records_one_hash_each(vendored):
    folder = vendored / exports.EXPORTS_DIR
    assert (folder / "predictions/S04.yaml").read_bytes() == PREDICTION.encode()
    # Text is stored with LF, a binary file byte for byte.
    assert (folder / "geometry/plate_blocks.csv").read_bytes() == BLOCKS.encode()
    assert (folder / "tables/field_map.npz").read_bytes() == MAP
    raw = (vendored / exports.RECORD_PATH).read_bytes()
    assert b"\r" not in raw and raw.endswith(b"}\n")
    record = json.loads(raw)
    assert record == {
        "commit": COMMIT,
        "date": "2026-12-29",
        "files": {
            "README.md": hashlib.sha256(b"# Exports for the hardware repository\n").hexdigest(),
            "geometry/plate_blocks.csv": hashlib.sha256(BLOCKS.encode()).hexdigest(),
            "predictions/S04.yaml": hashlib.sha256(PREDICTION.encode()).hexdigest(),
            "tables/field_map.npz": hashlib.sha256(MAP).hexdigest(),
        },
        "source": "nv-maser-twin: exports/hardware",
    }
    assert list(record["files"]) == sorted(record["files"])


def test_the_intact_bundle_passes_its_case(vendored, context):
    assert exports_case(vendored).execute(context(vendored)).detail == (
        f"4 files of the twin's export bundle match their hashes; twin commit {COMMIT}, "
        "vendored 2026-12-29"
    )


def test_a_changed_export_file_fails_its_hash(vendored, context):
    path = vendored / exports.EXPORTS_DIR / "predictions/S04.yaml"
    path.write_bytes(path.read_bytes().replace(b"0.0001915", b"0.0001815"))
    with pytest.raises(CheckFailed) as failure:
        exports_case(vendored).execute(context(vendored))
    message = str(failure.value)
    assert "1 of 4 files of spec/twin_exports do not match spec/EXPORTS.json" in message
    assert "predictions/S04.yaml: changed after it was vendored (recorded " in message
    assert failure.value.data == {"changed": ["predictions/S04.yaml"], "missing": [], "extra": []}
    # A generator that reads the file is stopped as well.
    with pytest.raises(spec.SpecError, match="predictions/S04.yaml: changed after it was vendored"):
        exports.load_yaml("predictions/S04.yaml", root=vendored)


def test_a_missing_an_extra_and_a_crlf_file_are_each_named(vendored, context):
    folder = vendored / exports.EXPORTS_DIR
    (folder / "README.md").unlink()
    (folder / "predictions/S99.yaml").write_text("item: S99\n", encoding="utf-8", newline="\n")
    csv = folder / "geometry/plate_blocks.csv"
    csv.write_bytes(csv.read_bytes().replace(b"\n", b"\r\n"))
    with pytest.raises(CheckFailed) as failure:
        exports_case(vendored).execute(context(vendored))
    message = str(failure.value)
    assert "README.md: recorded, but the file is missing" in message
    assert "predictions/S99.yaml: not recorded in spec/EXPORTS.json" in message
    assert "geometry/plate_blocks.csv: checked out with CRLF line endings" in message
    assert failure.value.data == {
        "changed": ["geometry/plate_blocks.csv"],
        "missing": ["README.md"],
        "extra": ["predictions/S99.yaml"],
    }


def test_vendoring_again_removes_what_the_twin_no_longer_exports(vendored, bundle):
    (bundle / "predictions/S04.yaml").unlink()
    (bundle / "predictions/S01.yaml").write_text("item: S01\n", encoding="utf-8", newline="\n")
    record = exports.vendor(bundle, commit="89abcdef", date="2026-12-30", root=vendored)
    assert (
        "predictions/S04.yaml" not in record["files"] and "predictions/S01.yaml" in record["files"]
    )
    assert not (vendored / exports.EXPORTS_DIR / "predictions/S04.yaml").exists()
    assert exports.verify(vendored)["commit"] == "89abcdef"


def test_generators_read_verified_files(vendored):
    assert exports.load_yaml("predictions/S04.yaml", root=vendored) == {
        "item": "S04",
        "dead_time_s": [0.0001915, 0.000199],
    }
    assert exports.read_csv("geometry/plate_blocks.csv", root=vendored) == [
        {"index": "0", "x_mm": "-44.625", "y_mm": "-44.625"},
        {"index": "1", "x_mm": "-31.875", "y_mm": "-44.625"},
    ]
    assert exports.read_bytes("tables/field_map.npz", root=vendored) == MAP
    assert exports.path("README.md", root=vendored).is_file()
    with pytest.raises(spec.SpecError, match="predictions/S05.yaml is not in the export bundle"):
        exports.path("predictions/S05.yaml", root=vendored)
    with pytest.raises(spec.SpecError, match="is not in the export bundle"):
        exports.path("../design_basis.yaml", root=vendored)


def test_a_repository_without_a_bundle_has_no_case(root):
    assert not exports.present(root)
    assert "spec::exports" not in [c.id for c in spec.collect(root)]
    with pytest.raises(spec.SpecError, match="spec/EXPORTS.json is missing"):
        exports.verify(root)


def test_files_without_a_record_fail(root, context):
    stray = root / exports.EXPORTS_DIR / "predictions/S04.yaml"
    stray.parent.mkdir(parents=True)
    stray.write_text(PREDICTION, encoding="utf-8", newline="\n")
    with pytest.raises(CheckFailed, match="spec/EXPORTS.json is missing"):
        exports_case(root).execute(context(root))


@pytest.mark.parametrize(
    ("record", "problem"),
    [
        ("not json", "is not valid JSON"),
        ('{"commit": "0123abcd"}', "must hold exactly the keys commit, date, files, source"),
        (
            '{"commit": "main", "date": "2026-12-29", "files": {}, "source": "x"}',
            "'commit' must be a git hash or 'uncommitted'",
        ),
        (
            '{"commit": "0123abcd", "date": "today", "files": {}, "source": "x"}',
            "'date' must be YYYY-MM-DD",
        ),
        (
            '{"commit": "0123abcd", "date": "2026-12-29", "files": {"a.csv": "abc"}, "source": "x"}',
            "'files' must map a path inside the bundle to 64 hexadecimal digits",
        ),
        (
            '{"commit": "0123abcd", "date": "2026-12-29", "files": {"../a.csv": "'
            + "0" * 64
            + '"}, "source": "x"}',
            "'files' must map a path inside the bundle to 64 hexadecimal digits",
        ),
    ],
)
def test_a_malformed_record_is_refused(vendored, record, problem):
    (vendored / exports.RECORD_PATH).write_text(record, encoding="utf-8")
    with pytest.raises(spec.SpecError, match=problem):
        exports.verify(vendored)


def test_vendoring_refuses_a_vague_origin_or_an_empty_bundle(root, bundle, tmp_path):
    with pytest.raises(spec.SpecError, match="--commit must be a git hash"):
        exports.vendor(bundle, commit="HEAD", date="2026-12-29", root=root)
    with pytest.raises(spec.SpecError, match="--date must be YYYY-MM-DD"):
        exports.vendor(bundle, commit=COMMIT, date="29.12.2026", root=root)
    with pytest.raises(spec.SpecError, match="no such folder"):
        exports.vendor(tmp_path / "nowhere", commit=COMMIT, date="2026-12-29", root=root)
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(spec.SpecError, match="holds no file to vendor"):
        exports.vendor(empty, commit=COMMIT, date="2026-12-29", root=root)
    # A refused bundle leaves nothing behind.
    assert not exports.present(root)


def test_tool_folders_and_hidden_files_of_the_twin_are_not_vendored(root, bundle):
    (bundle / "__pycache__").mkdir()
    (bundle / "__pycache__" / "x.pyc").write_bytes(b"\0")
    (bundle / ".gitkeep").write_bytes(b"")
    record = exports.vendor(bundle, commit=COMMIT, date="2026-12-29", root=root)
    assert len(record["files"]) == 4


def test_the_command_vendors_and_then_the_spec_area_passes(root, bundle, capsys, monkeypatch):
    for variable in ("OPENSCAD", "KICAD_CLI", "PIO", "HWCHECK_ROOT"):
        monkeypatch.delenv(variable, raising=False)
    arguments = ["spec", "--root", str(root), "vendor-exports", "--from", str(bundle)]
    assert cli.main([*arguments, "--commit", COMMIT, "--date", "2026-12-29"]) == 0
    assert "vendored 4 files into spec/twin_exports (spec/EXPORTS.json)" in capsys.readouterr().out
    assert cli.main(["spec", "--root", str(root)]) == 0
    assert "PASS   spec::exports" in capsys.readouterr().out
    assert cli.main([*arguments, "--commit", "tip", "--date", "2026-12-29"]) == 2
    assert "--commit must be a git hash" in capsys.readouterr().err
    # Without --date the record carries the day of the copy.
    assert cli.main([*arguments, "--commit", COMMIT]) == 0
    assert spec.is_date(exports.verify(root)["date"])


def test_names_that_differ_only_in_case_are_found_on_every_system():
    """Tested on the names, because Windows cannot hold the two files to try it with."""
    assert exports.case_collision(["a/Map.csv", "a/other.csv", "a/map.csv"]) == (
        "a/Map.csv",
        "a/map.csv",
    )
    assert exports.case_collision(["Tables/a.csv", "tables/a.csv"]) == (
        "Tables/a.csv",
        "tables/a.csv",
    )
    assert exports.case_collision(["a/map.csv", "b/map.csv", "a/map.yaml"]) is None
    assert exports.case_collision([]) is None


def test_vendoring_refuses_a_bundle_with_names_that_differ_only_in_case(root, bundle, monkeypatch):
    found = exports._files_below(bundle)
    first = next(iter(found))
    monkeypatch.setattr(
        exports, "_files_below", lambda folder: {**found, first.upper(): found[first]}
    )
    with pytest.raises(spec.SpecError, match="differ only in case"):
        exports.vendor(bundle, commit=COMMIT, date="2026-12-29", root=root)
    assert not (root / exports.EXPORTS_DIR).exists() and not (root / exports.RECORD_PATH).exists()


def test_a_write_that_fails_part_way_leaves_the_old_bundle_and_its_record(
    vendored, bundle, context, monkeypatch
):
    """A full disk in the middle of vendoring must not leave half a bundle under the old record."""
    before = {
        name: path.read_bytes()
        for name, path in exports._files_below(vendored / exports.EXPORTS_DIR).items()
    }
    record = (vendored / exports.RECORD_PATH).read_bytes()
    (bundle / "predictions/S05.yaml").write_text("item: S05\n", encoding="utf-8", newline="\n")
    (bundle / "predictions/S04.yaml").write_text("item: S04\nchanged: true\n", encoding="utf-8")
    written = []
    write_bytes = type(bundle).write_bytes

    def failing(path, data):
        if ".incoming" in path.as_posix():
            written.append(path)
            if len(written) == 3:
                raise OSError(28, "No space left on device")
        return write_bytes(path, data)

    monkeypatch.setattr(type(bundle), "write_bytes", failing)
    with pytest.raises(spec.SpecError, match="could not be written .*are as they were"):
        exports.vendor(bundle, commit="89abcdef", date="2026-12-30", root=vendored)
    monkeypatch.undo()
    after = {
        name: path.read_bytes()
        for name, path in exports._files_below(vendored / exports.EXPORTS_DIR).items()
    }
    assert after == before and (vendored / exports.RECORD_PATH).read_bytes() == record
    assert sorted(p.name for p in (vendored / "spec").iterdir()) == [
        "EXPORTS.json",
        "SOURCE.json",
        "design_basis.yaml",
        "twin_exports",
    ]
    assert exports_case(vendored).execute(context(vendored)).detail.startswith("4 files")
    # and the same call, with room, replaces bundle and record together
    exports.vendor(bundle, commit="89abcdef", date="2026-12-30", root=vendored)
    assert exports.verify(vendored)["commit"] == "89abcdef"
    assert exports.load_yaml("predictions/S05.yaml", root=vendored) == {"item": "S05"}
    assert not list((vendored / "spec").glob("*.incoming"))
