"""exports: results of the digital twin, vendored with one hash per file.

The twin writes what the hardware needs from its simulations into its folder
``exports/hardware``: predictions per validation item, geometry tables,
reference circuits, sequences and firmware vectors. This module copies that
folder into ``spec/twin_exports/`` and writes ``spec/EXPORTS.json``, which
records the twin commit, the date and the SHA-256 of every file::

    python -m hwcheck spec vendor-exports --from <twin>/exports/hardware \\
        --commit <hash or "uncommitted"> [--date <YYYY-MM-DD>]

The copy is never edited here. The case ``spec::exports`` fails when a file
differs from its hash, is missing, or lies in the folder without a record.
Generators read the bundle through this module, which refuses a file that
does not match::

    from hwcheck import exports

    blocks = exports.read_csv("geometry/plate_blocks.csv")
    predicted = exports.load_yaml("predictions/S04.yaml")

Text is stored with LF line endings, whatever the checkout of the twin
holds; a file that ``.gitattributes`` marks as binary, or that holds NUL
bytes, is stored byte for byte.
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import os
import re
import shutil
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from . import hygiene, spec
from .core import CaseResult, CheckFailed, Context, find_root

EXPORTS_DIR = "spec/twin_exports"
RECORD_PATH = "spec/EXPORTS.json"
CASE_ID = "spec::exports"
DEFAULT_SOURCE = "nv-maser-twin: exports/hardware"
_RECORD_KEYS = ("commit", "date", "files", "source")
_SKIP_DIRS = {"__pycache__", ".git", ".pytest_cache"}
_HEAD = 8000  # how much of a file tells text from binary, as for hygiene


def _files_below(folder: Path) -> dict[str, Path]:
    """``{path with forward slashes: file}`` of every regular file below ``folder``.

    Hidden files, tool folders and links are left out.
    """
    found: dict[str, Path] = {}
    for here, dirs, names in os.walk(folder, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS and not d.startswith("."))
        for name in sorted(names):
            path = Path(here) / name
            if name.startswith(".") or path.is_symlink() or not path.is_file():
                continue
            found[path.relative_to(folder).as_posix()] = path
    return dict(sorted(found.items()))


def case_collision(names) -> tuple[str, str] | None:
    """Two of the names that differ only in case, or ``None``.

    A file system that ignores case (Windows, macOS) keeps one file for both.
    """
    lowered: dict[str, str] = {}
    for name in names:
        if lowered.setdefault(name.lower(), name) != name:
            return lowered[name.lower()], name
    return None


def _inside(name: object) -> bool:
    """True for a relative path that stays inside the bundle."""
    if not isinstance(name, str) or not name or "\\" in name:
        return False
    path = PurePosixPath(name)
    return not path.is_absolute() and all(part not in ("", ".", "..") for part in path.parts)


def _stored(name: str, data: bytes, binary_patterns: list[str]) -> bytes:
    """The bytes a file is stored with: LF for text, unchanged for binary."""
    if hygiene.marked_binary(name, binary_patterns) or b"\0" in data[:_HEAD]:
        return data
    return data.replace(b"\r\n", b"\n")


def present(root: Path) -> bool:
    """True when the repository holds an export bundle or a record of one."""
    folder = root / EXPORTS_DIR
    return (root / RECORD_PATH).is_file() or (folder.is_dir() and bool(_files_below(folder)))


def read_record(root: Path) -> dict:
    """The record of the bundle; raises :class:`hwcheck.spec.SpecError` if it is unusable."""
    path = root / RECORD_PATH
    if not path.is_file():
        raise spec.SpecError(f"{RECORD_PATH} is missing")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise spec.SpecError(f"{RECORD_PATH} is not valid JSON: {exc}") from exc
    if not isinstance(record, dict) or sorted(record) != sorted(_RECORD_KEYS):
        raise spec.SpecError(f"{RECORD_PATH} must hold exactly the keys {', '.join(_RECORD_KEYS)}")
    commit = record["commit"]
    if commit != spec.UNCOMMITTED and not (isinstance(commit, str) and spec.COMMIT.match(commit)):
        raise spec.SpecError(f"{RECORD_PATH}: 'commit' must be a git hash or {spec.UNCOMMITTED!r}")
    if not spec.is_date(record["date"]):
        raise spec.SpecError(f"{RECORD_PATH}: 'date' must be YYYY-MM-DD")
    files = record["files"]
    if not isinstance(files, dict) or not all(
        _inside(name) and isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)
        for name, digest in files.items()
    ):
        raise spec.SpecError(
            f"{RECORD_PATH}: 'files' must map a path inside the bundle to 64 hexadecimal digits"
        )
    if not isinstance(record["source"], str) or not record["source"].strip():
        raise spec.SpecError(f"{RECORD_PATH}: 'source' must say where the bundle came from")
    return record


def _difference(name: str, path: Path, recorded: str) -> str | None:
    """Why one file does not match its recorded hash, or ``None``."""
    data = path.read_bytes()
    found = spec.sha256_of(data)
    if found == recorded:
        return None
    if spec.sha256_of(data.replace(b"\r\n", b"\n")) == recorded:
        return f"{name}: checked out with CRLF line endings; check it out with LF"
    return (
        f"{name}: changed after it was vendored (recorded {recorded[:12]}..., "
        f"found {found[:12]}...); vendor the bundle again from the twin"
    )


def differences(root: Path) -> tuple[dict, dict[str, list[str]], list[str]]:
    """``(record, {changed, missing, extra}, messages)`` for the bundle of ``root``."""
    record = read_record(root)
    on_disk = _files_below(root / EXPORTS_DIR) if (root / EXPORTS_DIR).is_dir() else {}
    found: dict[str, list[str]] = {"changed": [], "missing": [], "extra": []}
    messages = []
    for name, recorded in sorted(record["files"].items()):
        if name not in on_disk:
            found["missing"].append(name)
            messages.append(f"{name}: recorded, but the file is missing")
            continue
        problem = _difference(name, on_disk[name], recorded)
        if problem:
            found["changed"].append(name)
            messages.append(problem)
    for name in on_disk:
        if name not in record["files"]:
            found["extra"].append(name)
            messages.append(
                f"{name}: not recorded in {RECORD_PATH}; files reach {EXPORTS_DIR} only "
                "through 'hwcheck spec vendor-exports'"
            )
    return record, found, messages


def verify(root: Path) -> dict:
    """Check every file of the bundle against the record; returns the record."""
    record, _, messages = differences(root)
    if messages:
        raise spec.SpecError("; ".join(messages))
    return record


def vendor(
    source_dir: str | Path,
    *,
    commit: str,
    date: str | None = None,
    root: str | Path | None = None,
    source: str = DEFAULT_SOURCE,
) -> dict:
    """Replace ``spec/twin_exports`` by the twin's export folder and record its hashes.

    ``date`` defaults to today. Files that the twin no longer exports are
    removed. Nothing is written when the bundle is refused.
    """
    base = Path(root).resolve() if root is not None else find_root()
    if commit != spec.UNCOMMITTED and not spec.COMMIT.match(commit):
        raise spec.SpecError(
            f"--commit must be a git hash (7 to 40 hex digits) or {spec.UNCOMMITTED!r}"
        )
    if date is None:
        date = datetime.date.today().isoformat()
    if not spec.is_date(date):
        raise spec.SpecError("--date must be YYYY-MM-DD")
    folder = Path(source_dir)
    if not folder.is_dir():
        raise spec.SpecError(f"no such folder: {folder.name}")
    found = _files_below(folder)
    if not found:
        raise spec.SpecError(f"{folder.name} holds no file to vendor")
    clash = case_collision(found)
    if clash:
        raise spec.SpecError(
            f"{clash[1]} and {clash[0]} differ only in case: one of them would be lost on "
            "Windows and macOS"
        )
    patterns = hygiene.binary_patterns(base)
    stored = {name: _stored(name, path.read_bytes(), patterns) for name, path in found.items()}
    record = {
        "commit": commit,
        "date": date,
        "files": {name: spec.sha256_of(data) for name, data in stored.items()},
        "source": source,
    }
    # The new bundle and its record are written beside the old ones and take
    # their place only when every file is there: a write that fails part-way
    # (a full disk) leaves the vendored bundle as it was, under its own record.
    target = base / EXPORTS_DIR
    staging = target.with_name(target.name + ".incoming")
    record_path = base / RECORD_PATH
    new_record = record_path.with_name(record_path.name + ".incoming")
    try:
        if staging.exists():
            shutil.rmtree(staging)
        for name, data in stored.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        new_record.write_text(
            json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
    except OSError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        new_record.unlink(missing_ok=True)
        raise spec.SpecError(
            f"the bundle could not be written ({exc}); {EXPORTS_DIR} and {RECORD_PATH} are "
            "as they were"
        ) from exc
    if target.exists():
        shutil.rmtree(target)
    staging.rename(target)
    os.replace(new_record, record_path)
    return record


# --------------------------------------------------------------------------- #
# reading the bundle
# --------------------------------------------------------------------------- #


def path(relative: str, *, root: str | Path | None = None) -> Path:
    """The verified file ``relative`` of the bundle (forward slashes).

    Raises :class:`hwcheck.spec.SpecError` when the file is not in the record
    or does not match its hash, so a changed table cannot reach a drawing.
    """
    base = Path(root).resolve() if root is not None else find_root()
    record = read_record(base)
    if relative not in record["files"]:
        there = ", ".join(sorted(record["files"])) or "nothing"
        raise spec.SpecError(f"{relative} is not in the export bundle (there: {there})")
    found = base / EXPORTS_DIR / relative
    if not found.is_file():
        raise spec.SpecError(f"{relative}: recorded, but the file is missing")
    problem = _difference(relative, found, record["files"][relative])
    if problem:
        raise spec.SpecError(problem)
    return found


def read_bytes(relative: str, *, root: str | Path | None = None) -> bytes:
    return path(relative, root=root).read_bytes()


def load_yaml(relative: str, *, root: str | Path | None = None) -> Any:
    """A YAML or JSON file of the bundle, parsed."""
    return yaml.safe_load(read_bytes(relative, root=root).decode("utf-8"))


def read_csv(relative: str, *, root: str | Path | None = None) -> list[dict[str, str]]:
    """A table of the bundle: one mapping per row, keyed by the header, cells as text."""
    text = read_bytes(relative, root=root).decode("utf-8")
    return list(csv.DictReader(io.StringIO(text, newline="")))


# --------------------------------------------------------------------------- #
# case
# --------------------------------------------------------------------------- #


def check_case(ctx: Context) -> CaseResult:
    try:
        record, found, messages = differences(ctx.root)
    except spec.SpecError as exc:
        raise CheckFailed(str(exc)) from exc
    total = len(record["files"])
    if messages:
        wrong = len(found["changed"]) + len(found["missing"])
        headline = f"{wrong} of {total} files of {EXPORTS_DIR} do not match {RECORD_PATH}" + (
            f", and {len(found['extra'])} are not recorded" if found["extra"] else ""
        )
        shown = [f"    {line}" for line in messages[:30]]
        if len(messages) > 30:
            shown.append(f"    ... and {len(messages) - 30} more")
        raise CheckFailed("\n".join([headline, *shown]), data=found)
    return CaseResult(
        f"{total} files of the twin's export bundle match their hashes; twin commit "
        f"{record['commit']}, vendored {record['date']}",
        data=record,
    )
