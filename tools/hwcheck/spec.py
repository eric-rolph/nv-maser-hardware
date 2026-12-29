"""spec: one machine-readable source of numbers, vendored from the twin.

``spec/design_basis.yaml`` is a copy of the design basis that the digital
twin exports. ``spec/SOURCE.json`` records where the copy came from: the twin
commit (or ``uncommitted``), the date and the SHA-256 of the file. The copy is
never edited here; it is replaced as a whole with::

    python -m hwcheck spec vendor --from <twin>/docs/design-basis/design_basis.yaml \\
        --commit <hash or "uncommitted"> --date <YYYY-MM-DD>

Generators read their numbers through :func:`load` instead of typing them in::

    from hwcheck import spec

    basis = spec.load()
    cube_edge_mm = basis.value("plate_cube_edge_m") * 1000.0

The twin's file has flat keys whose last part names the SI unit (``_m`` is
metres); the drawings here are in millimetres. :meth:`DesignBasis.value` also
walks nested entries by a dotted path, such as ``"requirements.REQ-SYS-001"``.

:func:`load` refuses a copy whose hash does not match the record, so a
hand-edited number cannot reach a drawing.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

from .core import Case, CaseResult, CheckFailed, Context, find_root

AREA = "spec"
BASIS_PATH = "spec/design_basis.yaml"
SOURCE_PATH = "spec/SOURCE.json"
DEFAULT_SOURCE = "nv-maser-twin: docs/design-basis/design_basis.yaml"
UNCOMMITTED = "uncommitted"
# A stand-in file marks itself with this top-level key set to true.
PLACEHOLDER_KEY = "placeholder"
_COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
# How many key names the report of spec::loads spells out.
_KEYS_SHOWN = 8
_SOURCE_KEYS = ("commit", "date", "sha256", "source")


def _is_date(value: object) -> bool:
    """True for a calendar date written YYYY-MM-DD, and for no other spelling.

    ``date.fromisoformat`` alone also takes 20261229 and 2026-W53-2.
    """
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


class SpecError(RuntimeError):
    """The vendored design basis is missing, altered or malformed."""


class DesignBasis(Mapping):
    """The design basis as a read-only mapping with dotted look-up."""

    def __init__(self, data: Mapping, source: Mapping) -> None:
        self._data = data
        self.source = dict(source)

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def value(self, dotted: str) -> Any:
        """The entry at a dotted path such as ``"imaging.coil.turns"``.

        A missing key raises ``KeyError`` naming the keys that do exist at
        that level, so a typing error in a generator is easy to find.
        """
        node: Any = self._data
        walked: list[str] = []
        for part in dotted.split("."):
            if not isinstance(node, Mapping) or part not in node:
                here = ".".join(walked) or "the top level"
                known = (
                    ", ".join(sorted(map(str, node))) if isinstance(node, Mapping) else "no keys"
                )
                raise KeyError(f"{dotted!r}: no key {part!r} at {here} (there: {known})")
            node = node[part]
            walked.append(part)
        return node


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_source(root: Path) -> dict:
    """The provenance record; raises :class:`SpecError` if it is unusable."""
    path = root / SOURCE_PATH
    if not path.is_file():
        raise SpecError(f"{SOURCE_PATH} is missing")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SpecError(f"{SOURCE_PATH} is not valid JSON: {exc}") from exc
    if not isinstance(record, dict) or sorted(record) != sorted(_SOURCE_KEYS):
        raise SpecError(f"{SOURCE_PATH} must hold exactly the keys {', '.join(_SOURCE_KEYS)}")
    commit = record["commit"]
    if commit != UNCOMMITTED and not (isinstance(commit, str) and _COMMIT.match(commit)):
        raise SpecError(f"{SOURCE_PATH}: 'commit' must be a git hash or {UNCOMMITTED!r}")
    if not _is_date(record["date"]):
        raise SpecError(f"{SOURCE_PATH}: 'date' must be YYYY-MM-DD")
    if not (isinstance(record["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", record["sha256"])):
        raise SpecError(f"{SOURCE_PATH}: 'sha256' must be 64 hexadecimal digits")
    if not isinstance(record["source"], str) or not record["source"].strip():
        raise SpecError(f"{SOURCE_PATH}: 'source' must say where the copy came from")
    return record


def verify(root: Path) -> dict:
    """Check the vendored copy against its record; returns the record."""
    record = read_source(root)
    path = root / BASIS_PATH
    if not path.is_file():
        raise SpecError(f"{BASIS_PATH} is missing")
    data = path.read_bytes()
    found = sha256_of(data)
    if found != record["sha256"]:
        hint = "it was changed after it was vendored; vendor it again from the twin"
        if sha256_of(data.replace(b"\r\n", b"\n")) == record["sha256"]:
            hint = "the checked-out file has CRLF line endings; check it out with LF"
        raise SpecError(
            f"{BASIS_PATH} does not match the hash in {SOURCE_PATH} "
            f"(recorded {record['sha256'][:12]}..., found {found[:12]}...): {hint}"
        )
    return record


def _parse(data: bytes, label: str) -> dict:
    try:
        doc = yaml.safe_load(data.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise SpecError(f"{label} is not UTF-8 YAML: {exc}") from exc
    if not isinstance(doc, dict) or not doc:
        raise SpecError(f"{label} must be a non-empty mapping")
    return doc


def load(root: str | Path | None = None, *, check_hash: bool = True) -> DesignBasis:
    """Load the vendored design basis.

    ``root`` defaults to the repository this package belongs to (or the one
    named by ``HWCHECK_ROOT``). With ``check_hash`` (the default) a copy that
    does not match its recorded hash raises :class:`SpecError`.
    """
    base = Path(root).resolve() if root is not None else find_root()
    record = verify(base) if check_hash else read_source(base)
    return DesignBasis(_parse((base / BASIS_PATH).read_bytes(), BASIS_PATH), record)


def vendor(
    source_file: str | Path,
    *,
    commit: str,
    date: str,
    root: str | Path | None = None,
    source: str = DEFAULT_SOURCE,
) -> dict:
    """Copy a design basis into ``spec/`` and write its provenance record.

    Line endings are stored as LF, and the recorded hash is that of the
    stored file, so ``sha256sum spec/design_basis.yaml`` reproduces it on
    any platform.
    """
    base = Path(root).resolve() if root is not None else find_root()
    if commit != UNCOMMITTED and not _COMMIT.match(commit):
        raise SpecError(f"--commit must be a git hash (7 to 40 hex digits) or {UNCOMMITTED!r}")
    if not _is_date(date):
        raise SpecError("--date must be YYYY-MM-DD")
    path = Path(source_file)
    if not path.is_file():
        raise SpecError(f"no such file: {path.name}")
    data = path.read_bytes().replace(b"\r\n", b"\n")
    _parse(data, path.name)
    record = {"commit": commit, "date": date, "sha256": sha256_of(data), "source": source}
    (base / "spec").mkdir(exist_ok=True)
    (base / BASIS_PATH).write_bytes(data)
    (base / SOURCE_PATH).write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return record


# --------------------------------------------------------------------------- #
# cases
# --------------------------------------------------------------------------- #


def check_vendored_copy(ctx: Context) -> CaseResult:
    try:
        record = verify(ctx.root)
    except SpecError as exc:
        raise CheckFailed(str(exc)) from exc
    return CaseResult(
        f"sha256 {record['sha256'][:12]}... matches; twin commit {record['commit']}, "
        f"vendored {record['date']}",
        data=record,
    )


def check_loads(ctx: Context) -> CaseResult:
    try:
        basis = load(ctx.root)
    except SpecError as exc:
        raise CheckFailed(str(exc)) from exc
    names = sorted(map(str, basis))
    shown = ", ".join(names[:_KEYS_SHOWN])
    if len(names) > _KEYS_SHOWN:
        shown += f" and {len(names) - _KEYS_SHOWN} more"
    return CaseResult(f"{len(names)} top-level keys: {shown}")


def check_design_basis(ctx: Context) -> CaseResult:
    try:
        basis = load(ctx.root)
    except SpecError as exc:
        raise CheckFailed(str(exc)) from exc
    if basis.get(PLACEHOLDER_KEY):
        raise CheckFailed(
            f"{BASIS_PATH} is a placeholder without design numbers: the twin's "
            "design basis has not been vendored yet"
        )
    return CaseResult(f"design basis from {basis.source['source']}")


def collect(root: Path) -> list[Case]:
    return [
        Case(AREA, "spec::vendored-copy", check_vendored_copy),
        Case(AREA, "spec::loads", check_loads),
        Case(AREA, "spec::design-basis", check_design_basis),
    ]
