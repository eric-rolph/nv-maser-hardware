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

Nothing here reaches the network: part numbers are compared as text and are
not looked up.
"""

from __future__ import annotations

import collections
import csv
import dataclasses
import functools
import io
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import cad, folderconfig, pcb
from . import expect as expectations
from .core import Case, CaseResult, CheckFailed, Context, iter_files, rel

AREA = "bom"
BOM_GLOB = "bom/**/*.csv"
SUMMARY_PATH = "bom/SUMMARY.md"
REQUIRED_COLUMNS = ("Part", "Manufacturer", "MPN", "Qty", "Source", "Unit Price", "Notes")
# A line whose manufacturer starts with this is made to a drawing, not bought.
MADE_PREFIX = "custom"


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


def files(root: Path) -> list[Path]:
    return iter_files(root, BOM_GLOB)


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


def lint(path: Path) -> list[dict]:
    """The lint findings of one parts list, as data (empty when clean)."""
    bom = read(path)
    found: list[dict] = []

    def add(line: int, column: str, message: str) -> None:
        found.append({"line": line, "column": column, "message": message})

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
    return found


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
# cases
# --------------------------------------------------------------------------- #


def check_lint(ctx: Context, path: Path) -> CaseResult:
    found = lint(path)
    if found:
        shown = [
            f"    line {f['line']}"
            + (f", {f['column']}" if f["column"] else "")
            + f": {f['message']}"
            for f in found[:25]
        ]
        if len(found) > 25:
            shown.append(f"    ... and {len(found) - 25} more")
        raise CheckFailed(f"{len(found)} lint finding(s):\n" + "\n".join(shown), data=found)
    bom = read(path)
    return CaseResult(f"{len(bom.lines)} lines, extended total {total(path):.2f}")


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


def collect(root: Path) -> list[Case]:
    cases = [Case(AREA, "bom::inventory", check_inventory)]
    for path in files(root):
        cases.append(
            Case(AREA, f"{rel(root, path)}::lint", functools.partial(check_lint, path=path))
        )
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
