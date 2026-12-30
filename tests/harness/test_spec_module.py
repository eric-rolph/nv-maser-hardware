"""spec: vendoring a design basis, verifying its hash and loading it."""

import hashlib
import json

import pytest

from hwcheck import spec
from hwcheck.core import CheckFailed

BASIS = "imaging:\n  frequency_mhz: 3.1\n  coil:\n    turns: 6\nresearch_module:\n  b0_mt: 452.1\n"


@pytest.fixture
def twin_file(tmp_path):
    path = tmp_path / "twin" / "design_basis.yaml"
    path.parent.mkdir()
    path.write_bytes(BASIS.encode("utf-8"))
    return path


@pytest.fixture
def vendored(make_repo, twin_file):
    root = make_repo()
    spec.vendor(twin_file, commit="uncommitted", date="2026-12-29", root=root)
    return root


def test_vendoring_copies_the_file_and_records_where_it_came_from(vendored):
    assert (vendored / spec.BASIS_PATH).read_bytes() == BASIS.encode("utf-8")
    record = json.loads((vendored / spec.SOURCE_PATH).read_text(encoding="utf-8"))
    assert record == {
        "commit": "uncommitted",
        "date": "2026-12-29",
        "sha256": hashlib.sha256(BASIS.encode("utf-8")).hexdigest(),
        "source": "nv-maser-twin: docs/design-basis/design_basis.yaml",
    }
    assert b"\r" not in (vendored / spec.SOURCE_PATH).read_bytes()


def test_vendoring_stores_lf_whatever_the_source_checkout_holds(make_repo, tmp_path):
    source = tmp_path / "crlf.yaml"
    source.write_bytes(BASIS.replace("\n", "\r\n").encode("utf-8"))
    root = make_repo()
    record = spec.vendor(source, commit="0123abc", date="2026-12-29", root=root)
    assert (root / spec.BASIS_PATH).read_bytes() == BASIS.encode("utf-8")
    assert record["sha256"] == hashlib.sha256(BASIS.encode("utf-8")).hexdigest()
    assert spec.verify(root)["commit"] == "0123abc"


def test_load_gives_the_numbers_by_key_and_by_dotted_path(vendored):
    basis = spec.load(vendored)
    assert basis["imaging"]["frequency_mhz"] == 3.1
    assert basis.value("imaging.coil.turns") == 6
    assert basis.value("research_module.b0_mt") == 452.1
    assert sorted(basis) == ["imaging", "research_module"] and len(basis) == 2
    assert basis.source["commit"] == "uncommitted"


def test_a_mistyped_path_names_the_keys_that_exist(vendored):
    with pytest.raises(KeyError, match="no key 'turn' at imaging.coil \\(there: turns\\)"):
        spec.load(vendored).value("imaging.coil.turn")
    with pytest.raises(
        KeyError, match="no key 'x' at the top level \\(there: imaging, research_module\\)"
    ):
        spec.load(vendored).value("x.y")


def test_a_hand_edited_copy_is_refused_by_the_check_and_by_load(vendored, context):
    path = vendored / spec.BASIS_PATH
    path.write_bytes(path.read_bytes().replace(b"3.1", b"3.2"))
    with pytest.raises(
        spec.SpecError,
        match="does not match the hash in spec/SOURCE.json.*changed after it was vendored",
    ):
        spec.load(vendored)
    cases = {c.id: c for c in spec.collect(vendored)}
    for name in ("spec::vendored-copy", "spec::loads"):
        with pytest.raises(CheckFailed, match="does not match the hash"):
            cases[name].execute(context(vendored))
    # The numbers are still readable on request, e.g. to show a diff.
    assert spec.load(vendored, check_hash=False).value("imaging.frequency_mhz") == 3.2


def test_a_crlf_checkout_of_the_copy_is_named_as_such(vendored):
    path = vendored / spec.BASIS_PATH
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    with pytest.raises(spec.SpecError, match="CRLF line endings"):
        spec.verify(vendored)


def test_a_placeholder_is_not_a_design_basis(make_repo, context, tmp_path):
    stand_in = tmp_path / "placeholder.yaml"
    stand_in.write_text("placeholder: true\nstatus: no numbers yet\n", encoding="utf-8")
    root = make_repo()
    spec.vendor(stand_in, commit="uncommitted", date="2026-12-29", root=root, source="placeholder")
    cases = {c.id: c for c in spec.collect(root)}
    # The mechanism works on it ...
    cases["spec::vendored-copy"].execute(context(root))
    cases["spec::loads"].execute(context(root))
    # ... but it is reported for what it is, and it gives no number.
    with pytest.raises(CheckFailed, match="is a placeholder without design numbers"):
        cases["spec::design-basis"].execute(context(root))
    with pytest.raises(KeyError, match="no key 'imaging' at the top level"):
        spec.load(root).value("imaging.frequency_mhz")


def test_the_intact_copy_passes_every_case(vendored, context):
    cases = {c.id: c for c in spec.collect(vendored)}
    assert (
        "twin commit uncommitted, vendored 2026-12-29"
        in cases["spec::vendored-copy"].execute(context(vendored)).detail
    )
    assert (
        cases["spec::loads"].execute(context(vendored)).detail
        == "2 top-level keys: imaging, research_module"
    )
    assert cases["spec::design-basis"].execute(context(vendored)).detail == (
        "design basis from nv-maser-twin: docs/design-basis/design_basis.yaml"
    )


def test_the_report_of_a_large_basis_names_its_first_keys_only(make_repo, context, tmp_path):
    large = tmp_path / "large.yaml"
    large.write_text(
        "".join(f"key_{n:02d}_m: {n}\n" for n in range(1, 13)), encoding="utf-8", newline="\n"
    )
    root = make_repo()
    spec.vendor(large, commit="uncommitted", date="2026-12-29", root=root)
    loads = next(c for c in spec.collect(root) if c.id == "spec::loads")
    assert loads.execute(context(root)).detail == (
        "12 top-level keys: key_01_m, key_02_m, key_03_m, key_04_m, key_05_m, key_06_m, "
        "key_07_m, key_08_m and 4 more"
    )


@pytest.mark.parametrize(
    ("commit", "date", "problem"),
    [
        ("HEAD", "2026-12-29", "--commit must be a git hash"),
        ("abc", "2026-12-29", "--commit must be a git hash"),
        ("0123abc", "29.12.2026", "--date must be YYYY-MM-DD"),
        # Other ISO 8601 spellings of a date are dates, but not this format.
        ("0123abc", "20261229", "--date must be YYYY-MM-DD"),
        ("0123abc", "2026-W53-2", "--date must be YYYY-MM-DD"),
        ("0123abc", "2026-12-29T08:00:00", "--date must be YYYY-MM-DD"),
        ("0123abc", "2026-02-30", "--date must be YYYY-MM-DD"),
    ],
)
def test_vendoring_refuses_a_vague_commit_or_date(make_repo, twin_file, commit, date, problem):
    with pytest.raises(spec.SpecError, match=problem):
        spec.vendor(twin_file, commit=commit, date=date, root=make_repo())


def test_vendoring_refuses_what_is_not_a_yaml_mapping(make_repo, tmp_path):
    for content in (b"- just\n- a list\n", b"", b"key: [unclosed\n", b"\xff\xfe"):
        source = tmp_path / "bad.yaml"
        source.write_bytes(content)
        with pytest.raises(spec.SpecError):
            spec.vendor(source, commit="uncommitted", date="2026-12-29", root=make_repo())


@pytest.mark.parametrize(
    ("record", "problem"),
    [
        (None, "spec/SOURCE.json is missing"),
        ("not json", "is not valid JSON"),
        ('{"commit": "uncommitted"}', "must hold exactly the keys commit, date, sha256, source"),
        (
            '{"commit": "main", "date": "2026-12-29", "sha256": "' + "0" * 64 + '", "source": "x"}',
            "'commit' must be a git hash or 'uncommitted'",
        ),
        (
            '{"commit": "uncommitted", "date": "yesterday", "sha256": "'
            + "0" * 64
            + '", "source": "x"}',
            "'date' must be YYYY-MM-DD",
        ),
        (
            '{"commit": "uncommitted", "date": "20261229", "sha256": "'
            + "0" * 64
            + '", "source": "x"}',
            "'date' must be YYYY-MM-DD",
        ),
        (
            '{"commit": "uncommitted", "date": "2026-12-29", "sha256": "abc", "source": "x"}',
            "'sha256' must be 64 hexadecimal digits",
        ),
    ],
)
def test_a_missing_or_malformed_record_is_refused(vendored, record, problem):
    path = vendored / spec.SOURCE_PATH
    if record is None:
        path.unlink()
    else:
        path.write_text(record, encoding="utf-8")
    with pytest.raises(spec.SpecError, match=problem):
        spec.verify(vendored)


def test_a_missing_copy_is_refused(vendored):
    (vendored / spec.BASIS_PATH).unlink()
    with pytest.raises(spec.SpecError, match="spec/design_basis.yaml is missing"):
        spec.verify(vendored)


def test_load_finds_the_repository_through_the_environment(vendored, monkeypatch):
    monkeypatch.setenv("HWCHECK_ROOT", str(vendored))
    assert spec.load().value("imaging.coil.turns") == 6
