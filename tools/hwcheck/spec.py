"""spec: one machine-readable source of numbers, vendored from the twin.

``spec/design_basis.yaml`` is a copy of the design basis that the digital
twin exports. Other files of this repository that state a design number tie
it to that copy: :func:`quantity_problem` and :func:`designation_problem`
say whether a written number or name is the one of the basis.
``spec/SOURCE.json`` records where the copy came from: the twin commit (or
``uncommitted``), the date and the SHA-256 of the file. The copy is never
edited here; it is replaced as a whole with::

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
from typing import Any, NamedTuple

import yaml

from .core import Case, CaseResult, CheckFailed, Context, find_root, required_files

AREA = "spec"
BASIS_PATH = "spec/design_basis.yaml"
SOURCE_PATH = "spec/SOURCE.json"
DEFAULT_SOURCE = "nv-maser-twin: docs/design-basis/design_basis.yaml"
UNCOMMITTED = "uncommitted"
# A stand-in file marks itself with this top-level key set to true.
PLACEHOLDER_KEY = "placeholder"
COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
# The packages of the rebuild plan (revision 2) that work in this repository.
# A folder page names one of them as its owner, and so does a change request.
PACKAGES = (
    "hw-foundation",
    "hw-gate",
    "hw-head-mech",
    "hw-maser-module",
    "hw-maser-magnet",
    "hw-head-electronics",
    "hw-base-unit",
    "hw-base-safety",
    "hw-maser-driver",
    "hw-maser-detect",
    "hw-maser-firmware",
    "hw-software",
    "hw-procedures-head",
    "hw-procedures-maser",
    "hw-head-close",
    "hw-maser-close",
    "hw-release",
)
CHANGE_REQUESTS_DIR = "spec/change-requests"
CHANGE_REQUEST_KINDS = ("basis", "design", "plan")
CHANGE_REQUEST_STATUSES = ("open", "accepted", "declined", "applied")
_CHANGE_REQUEST_NAME = re.compile(r"^CR-(hw-[a-z-]+)-(\d{2})\.yaml$")
_CHANGE_REQUEST_KEYS = (
    "id",
    "package",
    "date",
    "kind",
    "target",
    "title",
    "finding",
    "evidence",
    "proposal",
    "touches",
    "status",
)
# How many key names the report of spec::loads spells out.
_KEYS_SHOWN = 8
_SOURCE_KEYS = ("commit", "date", "sha256", "source")


def is_date(value: object) -> bool:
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
    if commit != UNCOMMITTED and not (isinstance(commit, str) and COMMIT.match(commit)):
        raise SpecError(f"{SOURCE_PATH}: 'commit' must be a git hash or {UNCOMMITTED!r}")
    if not is_date(record["date"]):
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
    if commit != UNCOMMITTED and not COMMIT.match(commit):
        raise SpecError(f"--commit must be a git hash (7 to 40 hex digits) or {UNCOMMITTED!r}")
    if not is_date(date):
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


class Unit(NamedTuple):
    """A unit a file may write a number in.

    SI value = written value x ``factor`` + ``offset``. ``si`` is the SI unit
    as the keys of the design basis spell it at the end of their names
    (``kg_per_m``); it is empty for a pure number.
    """

    factor: float
    offset: float
    si: str


UNITS: dict[str, Unit] = {
    "1": Unit(1.0, 0.0, ""),
    "%": Unit(1e-2, 0.0, ""),
    "count": Unit(1.0, 0.0, "count"),
    "dB": Unit(1.0, 0.0, "dB"),
    "m": Unit(1.0, 0.0, "m"),
    "mm": Unit(1e-3, 0.0, "m"),
    "um": Unit(1e-6, 0.0, "m"),
    "mm2": Unit(1e-6, 0.0, "m2"),
    "mm3": Unit(1e-9, 0.0, "m3"),
    "kg": Unit(1.0, 0.0, "kg"),
    "g": Unit(1e-3, 0.0, "kg"),
    "kg/m": Unit(1.0, 0.0, "kg_per_m"),
    "s": Unit(1.0, 0.0, "s"),
    "ms": Unit(1e-3, 0.0, "s"),
    "us": Unit(1e-6, 0.0, "s"),
    "min": Unit(60.0, 0.0, "s"),
    "A": Unit(1.0, 0.0, "A"),
    "mA": Unit(1e-3, 0.0, "A"),
    "uA": Unit(1e-6, 0.0, "A"),
    "V": Unit(1.0, 0.0, "V"),
    "kV": Unit(1e3, 0.0, "V"),
    "W": Unit(1.0, 0.0, "W"),
    "mW": Unit(1e-3, 0.0, "W"),
    "Hz": Unit(1.0, 0.0, "Hz"),
    "kHz": Unit(1e3, 0.0, "Hz"),
    "MHz": Unit(1e6, 0.0, "Hz"),
    "GHz": Unit(1e9, 0.0, "Hz"),
    "T": Unit(1.0, 0.0, "T"),
    "mT": Unit(1e-3, 0.0, "T"),
    "uT": Unit(1e-6, 0.0, "T"),
    "T/m": Unit(1.0, 0.0, "T_per_m"),
    "K": Unit(1.0, 0.0, "K"),
    "degC": Unit(1.0, 273.15, "K"),
    "K/W": Unit(1.0, 0.0, "K_per_W"),
    "ohm": Unit(1.0, 0.0, "ohm"),
    "F": Unit(1.0, 0.0, "F"),
    "nF": Unit(1e-9, 0.0, "F"),
    "pF": Unit(1e-12, 0.0, "F"),
    "H": Unit(1.0, 0.0, "H"),
    "uH": Unit(1e-6, 0.0, "H"),
    "N": Unit(1.0, 0.0, "N"),
    "rad": Unit(1.0, 0.0, "rad"),
    "deg": Unit(math.pi / 180.0, 0.0, "rad"),
    "m3/h": Unit(1.0 / 3600.0, 0.0, "m3_per_s"),
}
# Units of a pure number: what a text states without a unit is one of these.
_PURE = ("1", "count")
# The tokens that end the name of a key and give its SI unit. The header of
# the design basis fixes the convention: the last tokens of a key name are the
# unit, always coherent SI; a key that ends in _fraction, _ratio or in no unit
# token is a pure number.
_SI_TOKENS = frozenset("m m2 m3 kg s A K T Hz W V ohm F H N J rad rad2 rtHz dB dBm count".split())
# A written number agrees with its key when it is the value of the key, or
# that value rounded to the digits written: at least three significant digits,
# and no further from it than this fraction (2.19 MHz for 2,186,000 Hz passes;
# 27 mm for 26.9 mm and 3 m for 3.2 m do not). The value of a key that is a
# limit (_max, _min) is not rounded at all: which way is the safe one depends
# on what the limit is for, and the name does not say.
_RELATIVE = 5e-3
_EXACT = 1e-7
_SIGNIFICANT = 3
_NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?"
_DIGITS = re.compile(rf"(?<![A-Za-z0-9.,]){_NUMBER}(?![A-Za-z0-9]|[.,]\d)")
_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
NUMBER_WORD = re.compile(rf"(?i)\b(?:{'|'.join(_WORDS)})\b")
_TOKEN = re.compile(NUMBER_WORD.pattern + "|" + _DIGITS.pattern)
# What may stand before a minus sign that belongs to a number.
_BEFORE_SIGN = " \t\n(/=:;,"
# The word directly after a number: its unit, if it is one.
_FOLLOWER = re.compile(r"\s*([A-Za-z%][A-Za-z0-9/%]*)")
# The fields of a requirement that a number or a name may be tied to.
REQUIREMENT_FIELDS = ("value", "tolerance")


def unit_of_key(key: str) -> str:
    """The SI unit that the name of a key gives, as it is spelt there.

    ``sys_tether_mass_per_length_max_kg_per_m`` gives ``kg_per_m`` and
    ``shim_coil_channels_count`` gives ``count``. A key that ends in
    ``_fraction``, ``_ratio`` or in no unit token gives the empty text: it
    holds a pure number.
    """
    tokens = key.split("_")
    unit: list[str] = []
    while tokens and (tokens[-1] in _SI_TOKENS or (tokens[-1] == "per" and unit)):
        unit.insert(0, tokens.pop())
    return "_".join(unit)


def is_limit(key: str) -> bool:
    """True for a key whose name marks it as a largest or smallest value."""
    return bool({"max", "min"} & set(key.split("_")))


def number_spans(text: str) -> list[tuple[Decimal, int, int]]:
    """``(number, start, end)`` for every number a text states, in the order written."""
    found = []
    for match in _TOKEN.finditer(text):
        token, start = match.group(0), match.start()
        if not token[0].isdigit():
            found.append((Decimal(_WORDS.index(token.lower())), start, match.end()))
            continue
        number = Decimal(token.replace(",", ""))
        if (
            start >= 1
            and text[start - 1] == "-"
            and (start == 1 or text[start - 2] in _BEFORE_SIGN)
        ):
            number, start = -number, start - 1
        found.append((number, start, match.end()))
    return found


def numbers_in(text: str) -> list[Decimal]:
    """The numbers a text of the design basis states, in the order written.

    Digits that belong to a name (RG400, mm3, Sm2Co17) are not numbers. A
    thousands separator is read (23,000) and so is an exponent (1e-4). A
    minus sign that stands alone before the number is read (-133); the sign
    of a symmetric limit is not (+-5 V gives 5). The words zero to twelve
    count as numbers.
    """
    return [number for number, _, _ in number_spans(text)]


def whole_occurrences(text: str, words: str) -> list[int]:
    """Where ``words`` stand in ``text`` as written and as a whole.

    A place inside a longer number or name does not count: ``6 A`` does not
    stand in ``+-0.6 A``, ``0 x AWG`` not in ``10 x AWG``, ``RG4`` not in
    ``RG400``, and ``0.6 A`` not in ``+-0.6 A``, whose sign belongs to it.
    """
    found = []
    start = text.find(words) if words else -1
    while start != -1:
        if _whole(text, start, start + len(words)):
            found.append(start)
        start = text.find(words, start + 1)
    return found


def _whole(text: str, start: int, end: int) -> bool:
    first, last = text[start], text[end - 1]
    before, before2 = text[start - 1 : start], text[max(start - 2, 0) : max(start - 1, 0)]
    after, after2 = text[end : end + 1], text[end + 1 : end + 2]
    if first.isalnum():
        if before.isalnum() or (before == "-" and before2.isalnum()):
            return False
        if first.isdigit() and (
            before in ("-", "+") or (before in (".", ",") and before2.isdigit())
        ):
            return False
    if last.isalnum():
        if after.isalnum() or (after == "-" and after2.isalnum()):
            return False
        if last.isdigit() and after in (".", ",") and after2.isdigit():
            return False
    return True


def _plain_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _decimals(value: int | float) -> int:
    """How many digits after the point a number is written with."""
    if isinstance(value, int):
        return 0
    return max(0, -Decimal(repr(value)).as_tuple().exponent)


def _significant(value: int | float) -> int:
    """How many significant digits a number is written with."""
    return len(str(int("".join(map(str, Decimal(repr(value)).as_tuple().digits)))))


def _agrees(written: int | float, actual: float, *, exact: bool) -> bool:
    difference = abs(written - actual)
    if difference <= _EXACT * abs(actual) + 1e-15:
        return True
    if exact or _significant(written) < _SIGNIFICANT:
        return False
    if difference > 0.5 * 10.0 ** (-_decimals(written)) + _EXACT * abs(actual):
        return False
    return difference <= _RELATIVE * abs(actual)


def requirement_text(basis: Mapping, ident: object, field: str = "value") -> str | None:
    """The words of one requirement: its parameter and value, or its tolerance."""
    table = basis.get("requirements")
    entry = table.get(ident) if isinstance(table, Mapping) else None
    if not isinstance(entry, Mapping):
        return None
    if field == "tolerance":
        return str(entry.get("tolerance", ""))
    return " | ".join(str(entry.get(name, "")) for name in ("parameter", "value"))


def _shown(value: object) -> str:
    if isinstance(value, list):
        return "[" + ", ".join(f"{v:g}" for v in value) + "]"
    return f"{value:g}"


def _key_problem(basis: Mapping, value: object, unit: str, tie: Mapping) -> str | None:
    values = value if isinstance(value, list) else [value]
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
    factor, offset, si = UNITS[unit]
    wanted = unit_of_key(key)
    if si != wanted:
        fitting = [written for written, known in UNITS.items() if known.si == wanted]
        return (
            f"{_shown(value)} {unit}: the unit does not fit {name}, which holds "
            + (f"a quantity in {wanted}" if wanted else "a pure number")
            + (f" (write it in {', '.join(fitting)})" if fitting else "")
        )
    converted = [(float(a) - offset) / factor for a in actuals]
    there = _shown(converted if isinstance(actual, list) else converted[0])
    exact = is_limit(key)
    if (
        isinstance(value, list) != isinstance(actual, list)
        or len(values) != len(converted)
        or not all(_agrees(w, c, exact=exact) for w, c in zip(values, converted, strict=True))
    ):
        return f"{_shown(value)} {unit} differs from {name} = {there} {unit}" + (
            "; a limit is written in full, not rounded" if exact else ""
        )
    return None


def _unit_of_words(entry: Mapping, text: str, end: int, unit: str, ident: object) -> str | None:
    """Why ``unit`` is not the unit of the number that ends at ``end`` of ``text``."""
    follower = _FOLLOWER.match(text, end)
    stated = follower.group(1) if follower and follower.group(1) in UNITS else None
    if stated is None:
        field = str(entry.get("unit", "-")).strip()
        if field not in ("", "-"):
            if field not in UNITS:
                return (
                    f"{ident} gives its numbers in {field!r}, a unit this check does not "
                    "know: tie the number to a key"
                )
            stated = field
    if stated is None:
        if unit not in _PURE:
            return (
                f"{ident} states no unit after this number: it is a pure number "
                f"({' or '.join(_PURE)}), not a quantity in {unit}"
            )
    elif unit != stated:
        return f"{ident} states this number in {stated}, not in {unit}"
    return None


def _text_problem(basis: Mapping, value: object, unit: str, tie: Mapping) -> str | None:
    values = value if isinstance(value, list) else [value]
    if set(tie) - {"requirement", "text", "field", "product"}:
        return "'basis' of a requirement may hold 'requirement', 'text', 'field' and 'product' only"
    ident, words, field = tie["requirement"], tie["text"], tie.get("field", "value")
    product = tie.get("product", False)
    if field not in REQUIREMENT_FIELDS:
        return f"'field' must be one of {', '.join(REQUIREMENT_FIELDS)}"
    if not isinstance(product, bool):
        return "'product' must be true or false"
    text = requirement_text(basis, ident, field)
    if text is None:
        return f"the design basis has no requirement {ident}"
    where = ident if field == "value" else f"the {field} of {ident}"
    if not isinstance(words, str) or not words.strip() or words not in text:
        return f"{words!r} is not in the text of {where}"
    places = whole_occurrences(text, words)
    if not places:
        return (
            f"{words!r} stands in the text of {where} only inside a longer number or name: "
            "give the whole number with its sign, or the whole name"
        )
    spans = number_spans(words)
    numbers = [number for number, _, _ in spans]
    if product:
        joined = all(
            words[end:start] == " x "
            for (_, _, end), (_, start, _) in zip(spans, spans[1:], strict=False)
        )
        if isinstance(value, list) or len(spans) < 2 or not joined:
            return (
                f"'product' needs one value and words of the form '<number> x <number>', "
                f"not {words!r}"
            )
        if math.prod(numbers) != Decimal(str(value)):
            return (
                f"{_shown(value)} is not the product of the numbers in {words!r} ({ident}), "
                f"which is {math.prod(numbers)}"
            )
    elif numbers != [Decimal(str(v)) for v in values]:
        return f"{_shown(value)} is not the number in {words!r} ({ident})"
    entry = basis["requirements"][ident]
    found = None
    for place in places:
        found = _unit_of_words(entry, text, place + spans[-1][2], unit, ident)
        if found is None:
            return None
    return found


def quantity_problem(basis: Mapping, node: Mapping) -> str | None:
    """Why a written number does not agree with the design basis, or ``None``.

    ``node`` holds ``value`` (a number, or a list of numbers for a range),
    ``unit`` (a key of :data:`UNITS`) and ``basis``. ``basis`` is either
    ``{key: <key of the design basis>}``, with ``index`` for one entry of a
    list, or ``{requirement: REQ-..., text: <words of that requirement>}``,
    with ``field: tolerance`` for words of its tolerance and ``product: true``
    for words of the form ``2 x 107 N``, of which the value is the product.

    Against a key, the unit must be one of the quantity that the name of the
    key gives (volts for ``_V``, a pure number for a key without a unit), and
    the number must be the value of the key in that unit: as it is, or rounded
    to the digits written with at least three significant digits and within
    0.5 %; the value of a limit (``_max``, ``_min``) is not rounded. Against a
    text, the words must stand in the requirement as a whole (not inside a
    longer number or name), state exactly the number written, and be followed
    by the unit written; where no unit follows, the unit is the one of the
    requirement, and where it has none the number is a count or a pure number.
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
    if "key" in tie:
        return _key_problem(basis, value, unit, tie)
    return _text_problem(basis, value, unit, tie)


def designation_problem(basis: Mapping, node: Mapping) -> str | None:
    """Why a written designation (a cable type, a part name) is not that of the basis.

    ``node`` holds ``designation`` and ``basis``: ``{requirement: REQ-...}`` or
    ``{key: <key whose value is a text>}``. The designation must stand in that
    text as written and as a whole: ``RG4`` is not the cable of ``RG400``.
    """
    name, tie = node.get("designation"), node.get("basis")
    if not isinstance(name, str) or not name.strip():
        return "'designation' must be the name as the design basis writes it"
    if not isinstance(tie, Mapping) or len(tie) != 1 or not set(tie) <= {"key", "requirement"}:
        return "a designation needs 'basis': one of {requirement: REQ-...} and {key: ...}"
    if "requirement" in tie:
        text, where = requirement_text(basis, tie["requirement"]), tie["requirement"]
        if text is None:
            return f"the design basis has no requirement {tie['requirement']}"
    else:
        key = tie["key"]
        if not isinstance(key, str) or not isinstance(basis.get(key), str):
            return f"the design basis has no text under the key {key!r}"
        text, where = basis[key], key
    if name not in text:
        return f"{name!r} is not in the text of {where}"
    if not whole_occurrences(text, name):
        return f"{name!r} stands in the text of {where} only as part of a longer name"
    return None


class _UniqueKeys(yaml.SafeLoader):
    """A YAML loader that refuses a mapping in which a key stands twice."""

    def construct_mapping(self, node, deep=False):
        seen: set = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            try:
                twice = key in seen
            except TypeError:
                break  # not hashable: refused by the loader itself
            if twice:
                raise yaml.constructor.ConstructorError(
                    None,
                    None,
                    f"the key {key!r} stands twice in one mapping; the second would "
                    "silently replace the first",
                    key_node.start_mark,
                )
            seen.add(key)
        return super().construct_mapping(node, deep)


def load_yaml_unique(text: str) -> Any:
    """Parse YAML, refusing a mapping key that is used twice.

    PyYAML keeps the last of two equal keys without a word, which is how a
    block that was merged twice replaces the right one. Rule files of the
    gate are read with this.
    """
    return yaml.load(text, Loader=_UniqueKeys)  # noqa: S506 - a SafeLoader subclass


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


def change_request_problems(name: str, text: str, basis: Mapping) -> list[str]:
    """What keeps a file under ``spec/change-requests`` from being a change request."""
    named = _CHANGE_REQUEST_NAME.match(name)
    if named is None:
        return [f"{name}: a change request is named CR-<package>-<nn>.yaml, with two digits"]
    try:
        doc = load_yaml_unique(text)
    except yaml.YAMLError as exc:
        return [f"{name}: not valid YAML: {exc}"]
    if not isinstance(doc, dict):
        return [f"{name}: the file must be a mapping"]
    found = []
    if sorted(doc) != sorted(_CHANGE_REQUEST_KEYS):
        missing = sorted(set(_CHANGE_REQUEST_KEYS) - set(doc))
        extra = sorted(map(str, set(doc) - set(_CHANGE_REQUEST_KEYS)))
        found.append(
            f"{name}: must hold exactly the keys of the format (missing {missing}, unknown {extra})"
        )
        return found
    if doc["id"] != name[: -len(".yaml")]:
        found.append(f"{name}: 'id' must be the name of the file without its suffix")
    if doc["package"] != named.group(1) or doc["package"] not in PACKAGES:
        found.append(f"{name}: 'package' must be the package of the file name, one of the plan")
    if not is_date(str(doc["date"])):
        found.append(f"{name}: 'date' must be YYYY-MM-DD")
    if doc["kind"] not in CHANGE_REQUEST_KINDS:
        found.append(f"{name}: 'kind' must be one of {', '.join(CHANGE_REQUEST_KINDS)}")
    if doc["status"] not in CHANGE_REQUEST_STATUSES:
        found.append(f"{name}: 'status' must be one of {', '.join(CHANGE_REQUEST_STATUSES)}")
    for key in ("target", "title", "finding", "proposal"):
        if not isinstance(doc[key], str) or not doc[key].strip():
            found.append(f"{name}: '{key}' must be text")
    evidence = doc["evidence"]
    if (
        not isinstance(evidence, list)
        or not evidence
        or not all(
            isinstance(item, dict)
            and set(item) == {"where", "shows"}
            and all(isinstance(value, str) and value.strip() for value in item.values())
            for item in evidence
        )
    ):
        found.append(
            f"{name}: 'evidence' must list at least one {{where, shows}}: the case, record or file, and what it shows"
        )
    requirements = basis.get("requirements") or {}
    touches = doc["touches"]
    if not isinstance(touches, list) or not all(isinstance(item, str) for item in touches):
        found.append(
            f"{name}: 'touches' must list the requirements the change touches (may be empty)"
        )
    else:
        unknown = sorted(item for item in touches if item not in requirements)
        if unknown:
            found.append(
                f"{name}: 'touches' names what is no requirement of the design basis: {', '.join(unknown)}"
            )
    return found


def change_requests(root: Path) -> list[Path]:
    folder = root / CHANGE_REQUESTS_DIR
    return (
        sorted(p for p in folder.iterdir() if p.is_file() and p.name != "README.md")
        if folder.is_dir()
        else []
    )


def check_change_requests(ctx: Context) -> CaseResult:
    try:
        basis = load(ctx.root)
    except SpecError as exc:
        raise CheckFailed(f"the design basis cannot be read: {exc}") from exc
    found, by_status = [], {}
    for path in change_requests(ctx.root):
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError as exc:
            found.append(f"{path.name}: not UTF-8 text (byte {exc.start})")
            continue
        problems = change_request_problems(path.name, text, basis)
        found += problems
        if not problems:
            status = load_yaml_unique(text)["status"]
            by_status[status] = by_status.get(status, 0) + 1
    if found:
        raise CheckFailed("\n".join(found), data=found)
    count = sum(by_status.values())
    shown = ", ".join(f"{by_status[s]} {s}" for s in CHANGE_REQUEST_STATUSES if s in by_status)
    return CaseResult(f"{count} change requests" + (f": {shown}" if shown else ""))


def collect(root: Path) -> list[Case]:
    from . import exports, interfaces  # local imports: both modules import this one

    cases = [
        Case(AREA, "spec::vendored-copy", check_vendored_copy),
        Case(AREA, "spec::loads", check_loads),
        Case(AREA, "spec::design-basis", check_design_basis),
    ]
    # A repository that has an interface file or an export bundle gets its
    # case; so does one that declares the interface file required and lost it.
    if (root / interfaces.PATH).is_file() or interfaces.PATH in required_files(root):
        cases.append(Case(AREA, interfaces.CASE_ID, interfaces.check_case))
    if exports.present(root):
        cases.append(Case(AREA, exports.CASE_ID, exports.check_case))
    if (root / CHANGE_REQUESTS_DIR).is_dir():
        cases.append(Case(AREA, "spec::change-requests", check_change_requests))
    return cases
