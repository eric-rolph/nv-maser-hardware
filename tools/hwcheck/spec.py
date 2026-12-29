"""spec: one machine-readable source of numbers, vendored from the twin.

``spec/design_basis.yaml`` is a copy of the design basis that the digital
twin exports. Other files of this repository that state a design number tie
it to that copy: :func:`quantity_problem` and :func:`designation_problem`
say whether a written number or name is the one of the basis. ``spec/SOURCE.json`` records where the copy came from: the twin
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
import math
import re
from collections.abc import Iterator, Mapping
from decimal import Decimal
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
# numbers of other files, tied to the design basis
# --------------------------------------------------------------------------- #

# Units a file may write a number in: factor and offset to the SI unit that
# the keys of the design basis use (SI value = written value x factor + offset).
UNITS: dict[str, tuple[float, float]] = {
    "1": (1.0, 0.0),
    "count": (1.0, 0.0),
    "dB": (1.0, 0.0),
    "m": (1.0, 0.0),
    "mm": (1e-3, 0.0),
    "um": (1e-6, 0.0),
    "mm2": (1e-6, 0.0),
    "mm3": (1e-9, 0.0),
    "kg": (1.0, 0.0),
    "g": (1e-3, 0.0),
    "kg/m": (1.0, 0.0),
    "s": (1.0, 0.0),
    "ms": (1e-3, 0.0),
    "us": (1e-6, 0.0),
    "A": (1.0, 0.0),
    "mA": (1e-3, 0.0),
    "uA": (1e-6, 0.0),
    "V": (1.0, 0.0),
    "kV": (1e3, 0.0),
    "W": (1.0, 0.0),
    "mW": (1e-3, 0.0),
    "Hz": (1.0, 0.0),
    "kHz": (1e3, 0.0),
    "MHz": (1e6, 0.0),
    "GHz": (1e9, 0.0),
    "T": (1.0, 0.0),
    "mT": (1e-3, 0.0),
    "uT": (1e-6, 0.0),
    "T/m": (1.0, 0.0),
    "K": (1.0, 0.0),
    "degC": (1.0, 273.15),
    "K/W": (1.0, 0.0),
    "ohm": (1.0, 0.0),
    "F": (1.0, 0.0),
    "nF": (1e-9, 0.0),
    "pF": (1e-12, 0.0),
    "H": (1.0, 0.0),
    "uH": (1e-6, 0.0),
    "N": (1.0, 0.0),
    "rad": (1.0, 0.0),
    "deg": (math.pi / 180.0, 0.0),
    "m3/h": (1.0 / 3600.0, 0.0),
}
# A written number agrees with its key when it is the value of the key rounded
# to the digits written, and no further from it than this fraction: rounding
# to three significant digits passes (2.19 MHz for 2,186,000 Hz), rounding
# 3.2 m to 3 m does not.
_RELATIVE = 5e-3
_DIGITS = re.compile(r"(?<![A-Za-z0-9.,])\d+(?:,\d{3})*(?:\.\d+)?(?![A-Za-z0-9]|[.,]\d)")
_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_TOKEN = re.compile(rf"(?i)\b(?:{'|'.join(_WORDS)})\b|" + _DIGITS.pattern)


def numbers_in(text: str) -> list[Decimal]:
    """The numbers a text of the design basis states, in the order written.

    Digits that belong to a name (RG400, mm3, Sm2Co17) are not numbers. A
    thousands separator is read (23,000), a sign is not (+-5 V gives 5), and
    the words zero to twelve count as numbers. A number written with an
    exponent (1e-4) is not read as one: tie such a number to its key.
    """
    found = []
    for match in _TOKEN.finditer(text):
        token = match.group(0)
        if token[0].isdigit():
            found.append(Decimal(token.replace(",", "")))
        else:
            found.append(Decimal(_WORDS.index(token.lower())))
    return found


def _plain_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _decimals(value: int | float) -> int:
    """How many digits after the point a number is written with."""
    if isinstance(value, int):
        return 0
    return max(0, -Decimal(repr(value)).as_tuple().exponent)


def _agrees(written: int | float, actual: float) -> bool:
    if abs(written - actual) > 0.5 * 10.0 ** (-_decimals(written)) + 1e-12 * max(1.0, abs(actual)):
        return False
    return abs(written - actual) <= _RELATIVE * abs(actual) + 1e-12


def _requirement_text(basis: Mapping, ident: object) -> str | None:
    table = basis.get("requirements")
    entry = table.get(ident) if isinstance(table, Mapping) else None
    if not isinstance(entry, Mapping):
        return None
    return " | ".join(str(entry.get(field, "")) for field in ("parameter", "value"))


def quantity_problem(basis: Mapping, node: Mapping) -> str | None:
    """Why a written number does not agree with the design basis, or ``None``.

    ``node`` holds ``value`` (a number, or a list of numbers for a range),
    ``unit`` (a key of :data:`UNITS`) and ``basis``. ``basis`` is either
    ``{key: <key of the design basis>}``, with ``index`` for one entry of a
    list, or ``{requirement: REQ-..., text: <words of that requirement>}``.

    Against a key, the number must be the value of the key in the written
    unit, rounded to the digits written and within 0.5 % of it. Against a text, the words must stand
    in the requirement as given and state exactly the number written.
    """
    value, unit, tie = node.get("value"), node.get("unit"), node.get("basis")
    values = value if isinstance(value, list) else [value]
    if not values or not all(_plain_number(v) for v in values):
        return "'value' must be a number, or a list of numbers for a range"
    if unit not in UNITS:
        return f"unknown unit {unit!r} (known: {', '.join(UNITS)})"
    if not isinstance(tie, Mapping) or not (
        {"key"} <= set(tie) or {"requirement", "text"} <= set(tie)
    ):
        return (
            "a number needs 'basis': the key of the design basis, or the requirement and "
            "the words that state it"
        )
    shown = (
        f"{value:g}"
        if not isinstance(value, list)
        else "[" + ", ".join(f"{v:g}" for v in values) + "]"
    )
    if "key" in tie:
        if set(tie) - {"key", "index"}:
            return f"'basis' of a key may hold 'key' and 'index', not {sorted(set(tie) - {'key', 'index'})}"
        key = tie["key"]
        if not isinstance(key, str) or key not in basis or key in ("requirements", "validation"):
            return f"the design basis has no key {key!r}"
        actual, name = basis[key], key
        if "index" in tie:
            index = tie["index"]
            if (
                not isinstance(actual, list)
                or not isinstance(index, int)
                or not 0 <= index < len(actual)
            ):
                return f"{key} has no entry {index!r}"
            actual, name = actual[index], f"{key}[{index}]"
        actuals = actual if isinstance(actual, list) else [actual]
        if not all(_plain_number(a) for a in actuals):
            return f"{name} is not a number in the design basis"
        factor, offset = UNITS[unit]
        converted = [(float(a) - offset) / factor for a in actuals]
        there = (
            f"{converted[0]:g}"
            if not isinstance(actual, list)
            else "[" + ", ".join(f"{c:g}" for c in converted) + "]"
        )
        if (
            isinstance(value, list) != isinstance(actual, list)
            or len(values) != len(converted)
            or not all(_agrees(w, c) for w, c in zip(values, converted, strict=True))
        ):
            return f"{shown} {unit} differs from {name} = {there} {unit}"
        return None
    if set(tie) - {"requirement", "text"}:
        return "'basis' of a requirement may hold 'requirement' and 'text' only"
    ident, words = tie["requirement"], tie["text"]
    text = _requirement_text(basis, ident)
    if text is None:
        return f"the design basis has no requirement {ident}"
    if not isinstance(words, str) or not words.strip() or words not in text:
        return f"{words!r} is not in the text of {ident}"
    if numbers_in(words) != [Decimal(str(v)) for v in values]:
        return f"{shown} is not the number in {words!r} ({ident})"
    return None


def designation_problem(basis: Mapping, node: Mapping) -> str | None:
    """Why a written designation (a cable type, a part name) is not that of the basis.

    ``node`` holds ``designation`` and ``basis``: ``{requirement: REQ-...}`` or
    ``{key: <key whose value is a text>}``. The designation must stand in that
    text as written.
    """
    name, tie = node.get("designation"), node.get("basis")
    if not isinstance(name, str) or not name.strip():
        return "'designation' must be the name as the design basis writes it"
    if not isinstance(tie, Mapping) or len(tie) != 1 or not set(tie) <= {"key", "requirement"}:
        return "a designation needs 'basis': one of {requirement: REQ-...} and {key: ...}"
    if "requirement" in tie:
        text = _requirement_text(basis, tie["requirement"])
        if text is None:
            return f"the design basis has no requirement {tie['requirement']}"
        if name not in text:
            return f"{name!r} is not in the text of {tie['requirement']}"
        return None
    key = tie["key"]
    if not isinstance(key, str) or not isinstance(basis.get(key), str):
        return f"the design basis has no text under the key {key!r}"
    if name not in basis[key]:
        return f"{name!r} is not in the text of {key}"
    return None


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
    from . import exports, interfaces  # local imports: both modules import this one

    cases = [
        Case(AREA, "spec::vendored-copy", check_vendored_copy),
        Case(AREA, "spec::loads", check_loads),
        Case(AREA, "spec::design-basis", check_design_basis),
    ]
    # A repository that has an interface file or an export bundle gets its case.
    if (root / interfaces.PATH).is_file():
        cases.append(Case(AREA, interfaces.CASE_ID, interfaces.check_case))
    if exports.present(root):
        cases.append(Case(AREA, exports.CASE_ID, exports.check_case))
    return cases
