"""bom: parts lists are well formed, totalled and tied to drawings and netlists.

For every ``bom/**/*.csv``:

``lint``
    The seven columns are present, every line has a part name, a numeric
    quantity and price, and every bought line names a manufacturer part
    number and a vendor.

Once: ``bom::totals``: ``bom/SUMMARY.md`` holds the totals that the files
give today (regenerate it with ``python -m hwcheck bom --write-summary``).

For every model with an expectation file: ``<model>::bom``: the parts-list
lines that the expectation file names exist, buy enough and name what the
drawing shows; or the model is waived with a reason.

For every board folder whose ``hwcheck.yaml`` has a ``bom`` section:
``<generator>::bom``: every netlist component is bought, in sufficient
number, and every parts-list line is placed or declared off the board.

A repository whose ``bom/RULES.yaml`` exists is checked against those rules
as well. This repository has one and declares it required in
``pyproject.toml`` (``[tool.hwcheck] required_files``), so that the case
``bom::rules`` fails if the file is lost:

``bom::rules``
    The rules file is well formed, and what it takes from the design basis
    (the words of a requirement, a limit) is still there.
``lint``, in addition
    The header is the one of the rules; the file lies in the folder of a
    unit; every line has a currency, the date of its price and a status from
    the closed list, so that a bought line is orderable: part number, vendor,
    dated price, status. A bought line has a price above zero unless it is
    unverified, no price is dated later than today. A line whose status is
    verified-page gives the address of that page and the lead time in its
    notes; a line whose status is quotation names its request for quotation,
    a file under ``docs/sourcing/`` made from the template, with what is
    asked for, how many, how it is accepted and when it is delivered. No line
    names a part that the design basis keeps out of its unit.
``bom/<unit>::summary``, in place of ``bom::totals``
    ``bom/<unit>/SUMMARY.md`` holds the totals per currency, the dates of
    the oldest and the newest price and, at its head, the count and the list
    of the unverified lines that the files give today. There is no total over
    the units until the release package writes one.

Nothing here reaches the network: part numbers are compared as text and are
not looked up.
"""

from __future__ import annotations

import collections
import csv
import dataclasses
import datetime
import functools
import io
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

from . import cad, folderconfig, pcb, spec
from . import expect as expectations
from .core import Case, CaseResult, CheckFailed, Context, iter_files, rel, required_files

AREA = "bom"
BOM_GLOB = "bom/**/*.csv"
SUMMARY_PATH = "bom/SUMMARY.md"
REQUIRED_COLUMNS = ("Part", "Manufacturer", "MPN", "Qty", "Source", "Unit Price", "Notes")
# A line whose manufacturer starts with this is made to a drawing, not bought.
MADE_PREFIX = "custom"

# Rules of a repository that has bom/RULES.yaml. The file states them for the
# reader and holds what is data (units, currencies, forbidden parts); the
# column names and the statuses are fixed here because the checks depend on
# what they mean.
RULES_PATH = "bom/RULES.yaml"
RULE_COLUMNS = (
    "Part",
    "Manufacturer",
    "MPN",
    "Qty",
    "Source",
    "Unit Price",
    "Currency",
    "Price Date",
    "Status",
    "Notes",
)
VERIFIED, QUOTATION, UNVERIFIED = "verified-page", "quotation", "unverified"
STATUSES = (VERIFIED, QUOTATION, UNVERIFIED)
# The columns in which a part that must not be on a list is looked for.
_NAMING_COLUMNS = ("Part", "Manufacturer", "MPN", "Notes")
_VOLUME = re.compile(r"(?i)magnetic volume\s*[:=]?\s*(\d+(?:\.\d+)?)\s*mm3")
# The address of the vendor's page, which a line with the status verified-page gives.
_ADDRESS = re.compile(r"https?://[^\s,;]+\.[^\s,;]+")
# The lead time that the page showed, which a line with the status verified-page gives.
_LEAD_TIME = re.compile(
    r"(?i)\blead time\s*[:=]?\s*(in stock|\d+(?:\.\d+)?\s*(?:working\s+)?(?:days?|weeks?|months?))"
)
# The request for quotation that a line with the status quotation names.
SOURCING_DIR = "docs/sourcing"
REQUEST_TEMPLATE = "TEMPLATE_request_for_quotation.md"
_REQUEST = re.compile(r"\bdocs/sourcing/[A-Za-z0-9._/-]+\.md\b")
# What a request states, each under a heading of its own.
REQUEST_SECTIONS = ("Specification", "Quantity", "Acceptance test", "Delivery")
_PLACEHOLDER = re.compile(r"<[^<>\n]*>")


def request_problems(root: Path, name: str) -> list[str]:
    """What keeps a file from being a request for quotation made from the template."""
    path = root / name
    if Path(name).name in (REQUEST_TEMPLATE, "README.md"):
        return [f"{name} is not a request: copy the template and fill it in"]
    if not path.is_file():
        return [f"the request for quotation {name} does not exist"]
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return [f"{name} is not UTF-8 text"]
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    found = []
    for title in REQUEST_SECTIONS:
        if title not in sections:
            found.append(f"{name} has no section '## {title}'")
            continue
        body = " ".join(
            line.strip() for line in sections[title] if not line.lstrip().startswith("<!--")
        )
        if not _PLACEHOLDER.sub("", body).strip():
            found.append(
                f"{name}: the section '## {title}' is empty or still holds the words of the template"
            )
        elif _PLACEHOLDER.search(body):
            found.append(
                f"{name}: the section '## {title}' still holds a placeholder of the template"
            )
    return found


def today() -> datetime.date:
    """The day against which a price date is judged (a function, so a test can set it)."""
    return datetime.date.today()


@dataclasses.dataclass(frozen=True)
class BomLine:
    number: int  # line number in the file, the header being line 1
    cells: dict[str, str]

    @property
    def bought(self) -> bool:
        return not self.cells.get("Manufacturer", "").strip().lower().startswith(MADE_PREFIX)

    def quantity(self) -> Decimal:
        return Decimal(self.cells["Qty"].strip())

    def unit_price(self) -> Decimal:
        return Decimal(self.cells["Unit Price"].strip())


@dataclasses.dataclass(frozen=True)
class Bom:
    header: tuple[str, ...]
    lines: tuple[BomLine, ...]
    ragged: tuple[int, ...]  # line numbers whose field count differs from the header

    def with_mpn(self, mpn: str) -> list[BomLine]:
        return [line for line in self.lines if line.cells.get("MPN", "").strip() == mpn]


@dataclasses.dataclass(frozen=True)
class Forbidden:
    """A kind of part that the design basis keeps out of some units."""

    id: str
    units: tuple[str, ...]
    requirement: str
    what: str
    pattern: re.Pattern
    max_volume_mm3: Decimal | None  # a body up to this volume is allowed, if declared


@dataclasses.dataclass(frozen=True)
class Rules:
    units: dict[str, str]  # {folder under bom/: name of the unit}
    currencies: tuple[str, ...]
    forbidden: tuple[Forbidden, ...]
    numbers: int  # numbers and designations that are tied to the design basis
    designations: int


def files(root: Path) -> list[Path]:
    return iter_files(root, BOM_GLOB)


def has_rules(root: Path) -> bool:
    return (root / RULES_PATH).is_file()


def under_rules(root: Path) -> bool:
    """True when the parts lists of ``root`` are held to rules.

    That is so where the rules file exists, and where the repository declares
    it required: a repository that lost the file is not checked as if it had
    never had rules.
    """
    return has_rules(root) or RULES_PATH in required_files(root)


def _strings(value: object) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def read_rules(root: Path) -> tuple[Rules | None, list[str]]:
    """The rules of ``root`` and what is wrong with the file (``None`` if unusable)."""
    if not has_rules(root):
        return None, [
            "the file is missing, and pyproject.toml declares it required "
            "([tool.hwcheck] required_files)"
        ]
    try:
        doc = spec.load_yaml_unique((root / RULES_PATH).read_bytes().decode("utf-8"))
    except UnicodeDecodeError as exc:
        return None, [f"not UTF-8 text (byte {exc.start})"]
    except yaml.YAMLError as exc:
        return None, [f"not valid YAML: {exc}"]
    if not isinstance(doc, dict):
        return None, ["the file must be a mapping"]
    problems: list[str] = []
    known = {"schema_version", "columns", "currencies", "statuses", "units", "forbidden"}
    if set(doc) - known:
        problems.append(f"unknown keys {sorted(map(str, set(doc) - known))}")
    if doc.get("schema_version") != 1:
        problems.append("'schema_version' must be 1")
    if doc.get("columns") != list(RULE_COLUMNS):
        problems.append(f"'columns' must be exactly: {', '.join(RULE_COLUMNS)}")
    statuses = doc.get("statuses")
    if (
        not isinstance(statuses, dict)
        or list(statuses) != list(STATUSES)
        or not all(isinstance(text, str) and text.strip() for text in statuses.values())
    ):
        problems.append(f"'statuses' must explain exactly: {', '.join(STATUSES)}")
    currencies = doc.get("currencies")
    if not _strings(currencies) or not all(re.fullmatch(r"[A-Z]{3}", c) for c in currencies):
        problems.append("'currencies' must list three-letter currency codes, such as USD")
        currencies = []
    units = doc.get("units")
    if (
        not isinstance(units, dict)
        or not units
        or not all(
            isinstance(key, str)
            and re.fullmatch(r"[a-z][a-z0-9-]*", key)
            and isinstance(name, str)
            and name.strip()
            for key, name in units.items()
        )
    ):
        problems.append("'units' must map a folder name to the name of the unit")
        units = {}
    try:
        basis = spec.load(root)
    except spec.SpecError as exc:
        problems.append(f"the design basis cannot be read: {exc}")
        basis = None
    forbidden, numbers, designations = [], 0, 0
    entries = doc.get("forbidden", [])
    if not isinstance(entries, list):
        problems.append("'forbidden' must be a list")
        entries = []
    for index, entry in enumerate(entries):
        ident = entry.get("id") if isinstance(entry, dict) else None
        where = f"forbidden[{index}]" + (f" ({ident})" if isinstance(ident, str) else "")
        if not isinstance(entry, dict) or not isinstance(ident, str) or not ident.strip():
            problems.append(f"{where}: must be a mapping with an 'id'")
            continue
        before = len(problems)
        unknown = set(entry) - {"id", "units", "what", "pattern", "states", "max_volume"}
        if unknown:
            problems.append(f"{where}: unknown keys {sorted(map(str, unknown))}")
        if not _strings(entry.get("units")):
            problems.append(f"{where}: 'units' must list the units the rule applies to")
        else:
            for unit in entry["units"]:
                if unit not in units:
                    problems.append(f"{where}: unknown unit {unit!r}")
        if not isinstance(entry.get("what"), str) or not entry["what"].strip():
            problems.append(f"{where}: 'what' must name the kind of part")
        pattern = None
        try:
            pattern = re.compile(entry.get("pattern"), flags=re.IGNORECASE)
        except (re.error, TypeError):
            problems.append(f"{where}: 'pattern' is not a regular expression")
        states = entry.get("states")
        requirement = ""
        if (
            not isinstance(states, dict)
            or not isinstance(states.get("basis"), dict)
            or "requirement" not in states["basis"]
        ):
            problems.append(
                f"{where}: 'states' must give the words of the requirement that forbid it: "
                "{designation: <words>, basis: {requirement: REQ-...}}"
            )
        else:
            designations += 1
            requirement = str(states["basis"]["requirement"])
            found = spec.designation_problem(basis, states) if basis is not None else None
            if found:
                problems.append(f"{where}.states: {found}")
        limit = None
        if "max_volume" in entry:
            numbers += 1
            node = entry["max_volume"]
            if not isinstance(node, dict) or node.get("unit") != "mm3":
                problems.append(f"{where}.max_volume: must be {{value, unit: mm3, basis}}")
            else:
                found = spec.quantity_problem(basis, node) if basis is not None else None
                if found:
                    problems.append(f"{where}.max_volume: {found}")
                elif not isinstance(node.get("value"), list):
                    limit = Decimal(str(node["value"]))
        if len(problems) == before and pattern is not None:
            forbidden.append(
                Forbidden(
                    id=ident,
                    units=tuple(entry["units"]),
                    requirement=requirement,
                    what=entry["what"].strip(),
                    pattern=pattern,
                    max_volume_mm3=limit,
                )
            )
    if problems:
        return None, problems
    return (
        Rules(
            units={key: name.strip() for key, name in units.items()},
            currencies=tuple(currencies),
            forbidden=tuple(forbidden),
            numbers=numbers,
            designations=designations,
        ),
        [],
    )


def load_rules(root: Path) -> Rules | None:
    """The rules of ``root``; ``None`` if it has no rules file.

    Raises :class:`CheckFailed` when the file is there and not valid, so that
    no parts list is passed under rules that could not be read.
    """
    if not under_rules(root):
        return None
    rules, problems = read_rules(root)
    if rules is None:
        raise CheckFailed(
            f"{RULES_PATH} is not valid (see the case bom::rules), so no parts list can be "
            f"checked against it: {'; '.join(problems)}"
        )
    return rules


def unit_of(root: Path, path: Path, rules: Rules) -> str | None:
    """The unit whose folder holds the parts list, or ``None``."""
    parts = path.relative_to(root / "bom").parts
    return parts[0] if len(parts) >= 2 and parts[0] in rules.units else None


def read(path: Path) -> Bom:
    """Read a parts list. Raises :class:`CheckFailed` if it is not UTF-8 CSV."""
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CheckFailed(f"{path.name}: not UTF-8 text: {exc}") from exc
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        raise CheckFailed(f"{path.name}: the file is empty")
    header = tuple(cell.strip() for cell in rows[0])
    lines, ragged = [], []
    for number, row in enumerate(rows[1:], start=2):
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != len(header):
            ragged.append(number)
            continue
        lines.append(BomLine(number=number, cells=dict(zip(header, row, strict=True))))
    return Bom(header=header, lines=tuple(lines), ragged=tuple(ragged))


def _number(text: str) -> Decimal | None:
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def lint(
    path: Path, rules: Rules | None = None, unit: str | None = None, root: Path | None = None
) -> list[dict]:
    """The lint findings of one parts list, as data (empty when clean).

    With ``rules`` the list is also held to the rules of its repository;
    ``unit`` is then the unit whose folder holds it (``None``: none does) and
    ``root`` the repository, in which a request for quotation is looked for.
    """
    bom = read(path)
    found: list[dict] = []

    def add(line: int, column: str, message: str) -> None:
        found.append({"line": line, "column": column, "message": message})

    if rules is not None:
        if unit is None:
            add(
                1,
                "",
                "not in the folder of a unit: a parts list lies in bom/<unit>/, the unit "
                f"being one of {', '.join(rules.units)}",
            )
            return found
        if bom.header != RULE_COLUMNS:
            add(1, "", f"the header must be exactly: {','.join(RULE_COLUMNS)}")
            return found

    for column in REQUIRED_COLUMNS:
        if column not in bom.header:
            add(1, column, f"required column {column!r} is missing")
    duplicates = [c for c, n in collections.Counter(bom.header).items() if n > 1]
    for column in duplicates:
        add(1, column, f"column {column!r} appears more than once")
    for number in bom.ragged:
        add(number, "", f"expected {len(bom.header)} fields as in the header")
    if not bom.lines and not bom.ragged:
        add(1, "", "the parts list has no lines")
    if any(column not in bom.header for column in REQUIRED_COLUMNS):
        return found

    for line in bom.lines:
        cells = {key: value.strip() for key, value in line.cells.items()}
        if not cells["Part"]:
            add(line.number, "Part", "the part has no name")
        if not cells["Manufacturer"]:
            add(line.number, "Manufacturer", "no manufacturer (write 'Custom' for a made part)")
        quantity = _number(cells["Qty"])
        if quantity is None or quantity <= 0:
            add(line.number, "Qty", f"quantity {cells['Qty']!r} is not a positive number")
        price = _number(cells["Unit Price"])
        if price is None:
            add(line.number, "Unit Price", f"price {cells['Unit Price']!r} is not a number")
        elif price < 0:
            add(line.number, "Unit Price", f"price {cells['Unit Price']!r} is negative")
        if line.bought:
            if not cells["MPN"]:
                add(line.number, "MPN", "bought line without a manufacturer part number")
            if not cells["Source"]:
                add(line.number, "Source", "bought line without a vendor")
        if rules is not None:
            _lint_rules(line, cells, rules, unit, add, root)
    return found


def _lint_rules(
    line: BomLine, cells: dict[str, str], rules: Rules, unit: str, add, root: Path | None = None
) -> None:
    """The findings of one line under the rules of the repository."""
    one_of = f"one of {', '.join(rules.currencies)}"
    if not cells["Currency"]:
        add(line.number, "Currency", f"no currency ({one_of})")
    elif cells["Currency"] not in rules.currencies:
        add(
            line.number,
            "Currency",
            f"{cells['Currency']!r} is not a currency of {RULES_PATH} ({one_of})",
        )
    if not cells["Price Date"]:
        add(line.number, "Price Date", "the price has no date (YYYY-MM-DD, the day it was read)")
    elif not spec.is_date(cells["Price Date"]):
        add(line.number, "Price Date", f"{cells['Price Date']!r} is not a date written YYYY-MM-DD")
    elif datetime.date.fromisoformat(cells["Price Date"]) > today():
        add(
            line.number,
            "Price Date",
            f"{cells['Price Date']} lies in the future: the date is the day the price was read",
        )
    one_of = f"one of {', '.join(STATUSES)}"
    status = cells["Status"]
    if not status:
        add(line.number, "Status", f"no status ({one_of})")
    elif status not in STATUSES:
        add(line.number, "Status", f"{status!r} is not a status ({one_of})")
    elif status == QUOTATION and not cells["Notes"]:
        add(line.number, "Notes", "status quotation: the notes must name the quotation")
    elif status == VERIFIED and not line.bought:
        add(
            line.number,
            "Status",
            "a part made to a drawing has no vendor page: use quotation or unverified",
        )
    elif status == VERIFIED and not _ADDRESS.search(cells["Notes"]):
        add(
            line.number,
            "Notes",
            "status verified-page: the notes must give the address of the page that was read "
            "(https://...), so that the price can be read again",
        )
    if status == VERIFIED and line.bought and not _LEAD_TIME.search(cells["Notes"]):
        add(
            line.number,
            "Notes",
            "status verified-page: the notes must give the lead time that the page showed on "
            "the price date, as 'lead time in stock' or 'lead time 3 weeks'",
        )
    if status == QUOTATION and cells["Notes"]:
        request = _REQUEST.search(cells["Notes"])
        if request is None:
            add(
                line.number,
                "Notes",
                "status quotation: the notes must name the request for quotation, a file "
                f"{SOURCING_DIR}/<name>.md made from {REQUEST_TEMPLATE}",
            )
        elif root is not None:
            for problem in request_problems(root, request.group(0)):
                add(line.number, "Notes", f"status quotation: {problem}")
    price = _number(cells["Unit Price"])
    if line.bought and price is not None and price == 0 and status != UNVERIFIED:
        add(
            line.number,
            "Unit Price",
            f"a bought line with the price 0 and the status {status or 'none'} is not "
            "orderable: give the price that was read, or the status unverified",
        )
    for rule in rules.forbidden:
        if unit not in rule.units:
            continue
        hit = next(
            (
                (column, match.group(0))
                for column in _NAMING_COLUMNS
                if (match := rule.pattern.search(cells[column]))
            ),
            None,
        )
        if hit is None:
            continue
        column, word = hit
        said = f"{rule.requirement}: {rule.what} must not be on a parts list of {unit}"
        if rule.max_volume_mm3 is None:
            add(line.number, column, f"{said} ({word!r})")
            continue
        declared = _VOLUME.search(cells["Notes"])
        if declared is None:
            add(
                line.number,
                column,
                f"{said} ({word!r}); a smaller body states 'magnetic volume <x> mm3' in its "
                f"notes, at most {rule.max_volume_mm3} mm3",
            )
        elif Decimal(declared.group(1)) > rule.max_volume_mm3:
            add(
                line.number,
                "Notes",
                f"{said}: magnetic volume {declared.group(1)} mm3 is above "
                f"{rule.max_volume_mm3} mm3",
            )


def total(path: Path) -> Decimal:
    """Sum of quantity times unit price over the lines of one parts list."""
    return sum((line.quantity() * line.unit_price() for line in read(path).lines), Decimal(0))


def summary_text(root: Path) -> str:
    """The text of ``bom/SUMMARY.md`` for the parts lists as they are now."""
    rows, grand, count = [], Decimal(0), 0
    for path in files(root):
        problems = lint(path)
        if problems:
            raise CheckFailed(
                f"{rel(root, path)} does not pass lint, so it cannot be totalled "
                f"({len(problems)} finding(s))"
            )
        bom = read(path)
        amount = total(path)
        grand += amount
        count += len(bom.lines)
        name = path.relative_to(root / "bom").as_posix()
        rows.append(f"| `{name}` | {len(bom.lines)} | {amount:.2f} |")
    lines = [
        "# Parts list totals",
        "",
        "Generated by `python -m hwcheck bom --write-summary` from the CSV files in",
        "this folder. Do not edit it by hand: the check `bom::totals` fails when it no",
        "longer matches them.",
        "",
        "Each total is the sum of quantity times unit price over the lines of one",
        "file, in the currency of its `Unit Price` column (the files do not name",
        "one). A subsystem that has no parts list is not counted.",
        "",
        "| File | Lines | Extended total |",
        "|---|---:|---:|",
        *rows,
        f"| **All files** | {count} | **{grand:.2f}** |",
        "",
    ]
    return "\n".join(lines)


def write_summary(root: Path) -> Path:
    path = root / SUMMARY_PATH
    path.write_text(summary_text(root), encoding="utf-8", newline="\n")
    return path


# --------------------------------------------------------------------------- #
# summaries per unit, under the rules
# --------------------------------------------------------------------------- #


def unit_summary_path(unit: str) -> str:
    return f"bom/{unit}/SUMMARY.md"


def unit_files(root: Path, unit: str, rules: Rules) -> list[Path]:
    return [path for path in files(root) if unit_of(root, path, rules) == unit]


def _money(totals: dict[str, Decimal], currencies: list[str]) -> str:
    return ", ".join(f"{totals.get(c, Decimal(0)):.2f} {c}" for c in currencies) or "no priced line"


@dataclasses.dataclass
class UnitSummary:
    text: str
    lines: int
    unverified: int
    totals: str


def unit_summary(root: Path, unit: str, rules: Rules) -> UnitSummary:
    """The summary of one unit for the parts lists as they are now."""
    per_file, unverified, dated = [], [], []
    by_status: collections.Counter[str] = collections.Counter()
    grand: dict[str, Decimal] = {}
    for path in unit_files(root, unit, rules):
        problems = lint(path, rules, unit, root)
        if problems:
            raise CheckFailed(
                f"{rel(root, path)} does not pass lint, so it cannot be totalled "
                f"({len(problems)} finding(s))"
            )
        name = path.relative_to(root / "bom" / unit).as_posix()
        totals: dict[str, Decimal] = {}
        bought = made = unchecked = 0
        for line in read(path).lines:
            cells = {key: value.strip() for key, value in line.cells.items()}
            amount = line.quantity() * line.unit_price()
            totals[cells["Currency"]] = totals.get(cells["Currency"], Decimal(0)) + amount
            bought += line.bought
            made += not line.bought
            by_status[cells["Status"]] += 1
            dated.append((cells["Price Date"], name, line.number))
            if cells["Status"] == UNVERIFIED:
                unchecked += 1
                unverified.append(
                    f"| `{name}` | {line.number} | {cells['Part']} | {cells['Manufacturer']} | "
                    f"{cells['MPN'] or '-'} | {cells['Qty']} | {line.unit_price():.2f} "
                    f"{cells['Currency']} | {cells['Price Date']} |"
                )
        for currency, amount in totals.items():
            grand[currency] = grand.get(currency, Decimal(0)) + amount
        per_file.append((name, bought, made, unchecked, totals))
    currencies = [c for c in rules.currencies if c in grand]
    count = sum(bought + made for _, bought, made, _, _ in per_file)
    rows = [
        f"| `{name}` | {bought + made} | {bought} | {made} | {unchecked} | "
        + " | ".join(f"{totals.get(c, Decimal(0)):.2f}" for c in currencies)
        + " |"
        for name, bought, made, unchecked, totals in per_file
    ]
    lines = [
        f"# Parts lists of {rules.units[unit]}: summary",
        "",
        "Generated by `python -m hwcheck bom --write-summary` from the CSV files in",
        f"this folder and `{RULES_PATH}`. Do not edit it by hand: the check",
        f"`bom/{unit}::summary` fails when it no longer matches them.",
        "",
        "Nothing on these lists has been ordered or received. A total is the sum of",
        "quantity times unit price per currency; currencies are not converted. A",
        "price is as good as the status of its line: `verified-page` was read on the",
        "vendor's page on the price date, `quotation` comes from a written quotation",
        "that the notes name, and `unverified` was not checked by anybody.",
        "",
        f"## Unverified lines ({len(unverified)})",
        "",
    ]
    if unverified:
        lines += [
            f"**{len(unverified)} of the {count} lines of this unit are unverified.** Nobody has",
            "checked the part number or the price of these lines. Each one has to be verified",
            "before it is ordered, and the totals below include it as it stands.",
            "",
            "| File | Line | Part | Manufacturer | MPN | Qty | Unit price | Price date |",
            "|---|---:|---|---|---|---:|---:|---|",
            *unverified,
        ]
    else:
        lines.append("No line of this unit is unverified.")
    lines += [
        "",
        "## Totals",
        "",
        "| File | Lines | Bought | Made | Unverified | "
        + " | ".join(f"Total {c}" for c in currencies)
        + " |",
        "|---|---:|---:|---:|---:|" + "---:|" * len(currencies),
        *rows,
        f"| **All files of this unit** | {count} | "
        f"{sum(b for _, b, _, _, _ in per_file)} | {sum(m for _, _, m, _, _ in per_file)} | "
        f"{len(unverified)} | " + " | ".join(f"**{grand[c]:.2f}**" for c in currencies) + " |",
        "",
        "## Lines by status",
        "",
        "| Status | Lines |",
        "|---|---:|",
        *(f"| {status} | {by_status[status]} |" for status in STATUSES),
        "",
        "## Dates of the prices",
        "",
        *_price_dates(dated),
        "",
    ]
    return UnitSummary(
        text="\n".join(lines),
        lines=count,
        unverified=len(unverified),
        totals=_money(grand, currencies),
    )


def _price_dates(dated: list[tuple[str, str, int]]) -> list[str]:
    """What a summary says about the age of its prices: the dates, not a number of days.

    The text must be the same on every day, or the summary would go stale by
    itself; how old a price is today is for the reader to see from its date.
    """
    if not dated:
        return ["No line of this unit has a price."]
    oldest, newest = min(dated), max(dated)
    return [
        f"The oldest price was read on {oldest[0]} (`{oldest[1]}`, line {oldest[2]}), the",
        f"newest on {newest[0]}. A price is as old as its date: read it again before",
        "ordering.",
    ]


def write_summaries(root: Path) -> list[Path]:
    """Write ``bom/<unit>/SUMMARY.md`` for every unit that has a parts list."""
    rules = load_rules(root)
    if rules is None:
        raise CheckFailed(f"{RULES_PATH} does not exist: there are no units to summarise")
    texts = {
        unit: unit_summary(root, unit, rules).text
        for unit in sorted(rules.units)
        if unit_files(root, unit, rules)
    }
    written = []
    for unit, text in texts.items():
        path = root / unit_summary_path(unit)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written


# --------------------------------------------------------------------------- #
# cases
# --------------------------------------------------------------------------- #


def _rules(ctx: Context) -> Rules | None:
    return ctx.memo("bom-rules", lambda: load_rules(ctx.root))


def check_rules(ctx: Context) -> CaseResult:
    rules, problems = read_rules(ctx.root)
    if (ctx.root / SUMMARY_PATH).is_file():
        problems.append(
            f"{SUMMARY_PATH}: delete it. The parts lists are summarised per unit "
            "(bom/<unit>/SUMMARY.md); a total over the units is written by the release "
            "package and by nobody before"
        )
    if problems:
        raise CheckFailed(
            f"{RULES_PATH}: {len(problems)} problem(s):\n"
            + "\n".join(f"    {p}" for p in problems),
            data=problems,
        )

    def count(number: int, one: str, many: str) -> str:
        return f"{number} {one if number == 1 else many}"

    return CaseResult(
        f"{count(len(rules.units), 'unit', 'units')}, {len(STATUSES)} statuses, "
        f"{count(len(rules.currencies), 'currency', 'currencies')}, "
        f"{count(len(rules.forbidden), 'rule', 'rules')} for what must not be on a parts list; "
        f"{count(rules.numbers, 'number', 'numbers')} and "
        f"{count(rules.designations, 'designation', 'designations')} "
        "tied to the design basis, 0 differ"
    )


def check_unit_summary(ctx: Context, unit: str) -> CaseResult:
    rules = _rules(ctx)
    name = unit_summary_path(unit)
    path = ctx.root / name
    if not unit_files(ctx.root, unit, rules):
        raise CheckFailed(
            f"{name}: the unit has no parts list, so there is nothing to summarise: delete it"
        )
    wanted = unit_summary(ctx.root, unit, rules)
    if not path.is_file():
        raise CheckFailed(
            f"{name} does not exist: the totals and the unverified lines of the unit are "
            "recorded nowhere (write it with: python -m hwcheck bom --write-summary)"
        )
    if path.read_bytes() != wanted.text.encode("utf-8"):
        raise CheckFailed(
            f"{name} does not match the parts lists as they are now "
            "(regenerate it with: python -m hwcheck bom --write-summary)"
        )
    return CaseResult(
        f"{name} matches: {wanted.lines} lines, {wanted.unverified} unverified, {wanted.totals}"
    )


def check_lint(ctx: Context, path: Path) -> CaseResult:
    rules = _rules(ctx)
    if rules is not None:
        return _check_lint_rules(ctx, path, rules)
    found = lint(path)
    if found:
        _raise_findings(found)
    bom = read(path)
    return CaseResult(f"{len(bom.lines)} lines, extended total {total(path):.2f}")


def _raise_findings(found: list[dict]) -> None:
    shown = [
        f"    line {f['line']}" + (f", {f['column']}" if f["column"] else "") + f": {f['message']}"
        for f in found[:25]
    ]
    if len(found) > 25:
        shown.append(f"    ... and {len(found) - 25} more")
    raise CheckFailed(f"{len(found)} lint finding(s):\n" + "\n".join(shown), data=found)


def _check_lint_rules(ctx: Context, path: Path, rules: Rules) -> CaseResult:
    found = lint(path, rules, unit_of(ctx.root, path, rules), ctx.root)
    if found:
        _raise_findings(found)
    lines = read(path).lines
    totals: dict[str, Decimal] = {}
    statuses: collections.Counter[str] = collections.Counter()
    for line in lines:
        currency = line.cells["Currency"].strip()
        totals[currency] = totals.get(currency, Decimal(0)) + line.quantity() * line.unit_price()
        statuses[line.cells["Status"].strip()] += 1
    bought = sum(line.bought for line in lines)
    dates = sorted(line.cells["Price Date"].strip() for line in lines)
    return CaseResult(
        f"{len(lines)} lines ({bought} bought, {len(lines) - bought} made): "
        + ", ".join(f"{statuses[s]} {s}" for s in STATUSES)
        + "; extended total "
        + _money(totals, [c for c in rules.currencies if c in totals])
        + f"; prices read from {dates[0]} to {dates[-1]}"
    )


def check_totals(ctx: Context) -> CaseResult:
    wanted = summary_text(ctx.root)
    path = ctx.root / SUMMARY_PATH
    if not path.is_file():
        raise CheckFailed(
            f"{SUMMARY_PATH} does not exist: the totals of the parts lists are "
            "recorded nowhere (write it with: python -m hwcheck bom --write-summary)"
        )
    if path.read_bytes() != wanted.encode("utf-8"):
        raise CheckFailed(
            f"{SUMMARY_PATH} does not match the parts lists as they are now "
            "(regenerate it with: python -m hwcheck bom --write-summary)"
        )
    grand = wanted.splitlines()[-1]
    return CaseResult(f"{SUMMARY_PATH} matches: {grand.replace('*', '').strip('| ')}")


def check_model_bom(ctx: Context, model: Path) -> CaseResult:
    try:
        declared = expectations.load(model)
    except expectations.ExpectationError as exc:
        raise CheckFailed("\n".join(exc.problems)) from exc
    if declared.bom is None:
        raise CheckFailed(
            "no parts-list line is declared for this model: add 'bom:' to its "
            "expectation file, naming the line that buys or makes the part, or "
            "waive it with a reason"
        )
    if isinstance(declared.bom, str):
        return CaseResult(f"waived: {declared.bom}")
    problems = []
    for link in declared.bom:
        path = ctx.root / link.file
        if not path.is_file():
            problems.append(f"{link.file}: no such parts list")
            continue
        lines = read(path).with_mpn(link.mpn)
        if not lines:
            problems.append(f"{link.file}: no line with the part number {link.mpn}")
            continue
        bought = sum(
            (_number(line.cells.get("Qty", "")) or Decimal(0) for line in lines), Decimal(0)
        )
        if bought < Decimal(str(link.min_qty)):
            problems.append(
                f"{link.file}: {link.mpn} is bought {bought} time(s), at least {link.min_qty:g} needed"
            )
        text = " ".join(
            line.cells.get("Part", "") + " " + line.cells.get("Notes", "") for line in lines
        ).lower()
        absent = [name for name in link.names if name.lower() not in text]
        if absent:
            problems.append(
                f"{link.file}: the line for {link.mpn} does not name {', '.join(absent)}, "
                f"which the drawing shows (the line reads: {lines[0].cells.get('Part', '')!r})"
            )
    if problems:
        raise CheckFailed("\n".join(problems))
    return CaseResult(", ".join(f"{link.mpn} in {link.file}" for link in declared.bom))


def _netlist_mapping(folder: Path) -> dict | None:
    """The validated ``bom`` section of a board folder, or None if it has none."""
    section = folderconfig.load(folder).get("bom")
    if section is None:
        return None
    where = f"{folderconfig.FILENAME}: bom"
    if not isinstance(section, dict) or not isinstance(section.get("file"), str):
        raise CheckFailed(f"{where} needs 'file', the parts list of this board")
    unknown = set(section) - {"file", "mpn_field", "parts", "off_board"}
    if unknown:
        raise CheckFailed(f"{where}: unknown keys {sorted(unknown)}")
    parts = section.get("parts", {})
    if not isinstance(parts, dict) or not all(
        isinstance(k, str) and (v is None or isinstance(v, str)) for k, v in parts.items()
    ):
        raise CheckFailed(f"{where}.parts must map a netlist value to a part number or to null")
    off_board = section.get("off_board", [])
    if not isinstance(off_board, list) or not all(isinstance(v, str) for v in off_board):
        raise CheckFailed(f"{where}.off_board must be a list of part numbers")
    mpn_field = section.get("mpn_field", "MPN")
    if not isinstance(mpn_field, str) or not mpn_field:
        raise CheckFailed(f"{where}.mpn_field must name a netlist field")
    return {"file": section["file"], "mpn_field": mpn_field, "parts": parts, "off_board": off_board}


def has_netlist_mapping(folder: Path) -> bool:
    try:
        return _netlist_mapping(folder) is not None
    except CheckFailed:
        return True  # malformed: the case exists and reports it


def check_netlist_bom(ctx: Context, script: Path) -> CaseResult:
    mapping = _netlist_mapping(script.parent)
    path = ctx.root / mapping["file"]
    if not path.is_file():
        raise CheckFailed(f"{mapping['file']}: no such parts list")
    bom = read(path)
    placed: collections.Counter[str] = collections.Counter()
    unmapped, components = [], 0
    for content in pcb.netlists(ctx, script).values():
        for component in content.components:
            components += 1
            from_field = component.fields.get(mapping["mpn_field"], "").strip()
            if from_field:
                placed[from_field] += 1
            elif component.value in mapping["parts"]:
                mpn = mapping["parts"][component.value]
                if mpn is not None:  # null: not a bought part, e.g. printed on the board
                    placed[mpn] += 1
            else:
                unmapped.append(f"{component.ref} ({component.value})")
    problems = []
    if unmapped:
        problems.append(
            "netlist components with no parts-list line: " + ", ".join(sorted(unmapped))
        )
    for mpn, needed in sorted(placed.items()):
        lines = bom.with_mpn(mpn)
        if not lines:
            problems.append(f"the netlist places {needed} x {mpn}, which is not on the parts list")
            continue
        bought = sum(
            (_number(line.cells.get("Qty", "")) or Decimal(0) for line in lines), Decimal(0)
        )
        if bought < needed:
            problems.append(f"the netlist places {needed} x {mpn}, the parts list buys {bought}")
    for line in bom.lines:
        mpn = line.cells.get("MPN", "").strip()
        if mpn and mpn not in placed and mpn not in mapping["off_board"]:
            problems.append(
                f"parts-list line {line.number} ({mpn}, {line.cells.get('Part', '').strip()}) "
                "is not placed by the netlist and not declared off the board"
            )
    if problems:
        raise CheckFailed("\n".join(problems))
    return CaseResult(f"{components} components match {mapping['file']}")


def check_inventory(ctx: Context) -> CaseResult:
    found = [ctx.rel(p) for p in files(ctx.root)]
    return CaseResult(f"{len(found)} parts lists", data={"files": found})


def _summary_units(root: Path) -> list[str]:
    """The folders under ``bom/`` that hold a parts list or a summary."""
    folder = root / "bom"
    found = {path.relative_to(folder).parts[0] for path in files(root) if path.parent != folder}
    found |= {path.parent.name for path in iter_files(root, "bom/*/SUMMARY.md")}
    return sorted(found)


def collect(root: Path) -> list[Case]:
    cases = [Case(AREA, "bom::inventory", check_inventory)]
    ruled = under_rules(root)
    if ruled:
        cases.append(Case(AREA, "bom::rules", check_rules))
    for path in files(root):
        cases.append(
            Case(AREA, f"{rel(root, path)}::lint", functools.partial(check_lint, path=path))
        )
    if ruled:
        # One summary per unit; no total over the units (see check_rules). With
        # rules that cannot be read, every folder gets its case, which says so.
        rules, _ = read_rules(root)
        for unit in _summary_units(root):
            if rules is None or unit in rules.units:
                cases.append(
                    Case(
                        AREA,
                        f"bom/{unit}::summary",
                        functools.partial(check_unit_summary, unit=unit),
                    )
                )
    else:
        cases.append(Case(AREA, "bom::totals", check_totals))
    for model in cad.models(root):
        try:
            expectations.load(model)
        except expectations.ExpectationError:
            continue  # reported by the model's ::expectations case
        cases.append(
            Case(AREA, f"{rel(root, model)}::bom", functools.partial(check_model_bom, model=model))
        )
    for script in pcb.generators(root):
        if has_netlist_mapping(script.parent):
            cases.append(
                Case(
                    AREA,
                    f"{rel(root, script)}::bom",
                    functools.partial(check_netlist_bom, script=script),
                )
            )
    return cases
