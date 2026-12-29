"""interfaces: the interfaces between the units, as data tied to the design basis.

``docs/wiring/interfaces.yaml`` describes the interfaces IF-01 to IF-12 of the
design basis: what lies on either side, what the interface carries, its
connector, its conductors and its limits. The file is what the wiring pages,
the boards and the cables are checked against, so it must not drift from the
basis. Three rules keep it there:

* A number is written as ``{value, unit, basis}`` and nowhere else. ``basis``
  names the key of the design basis, or the requirement and the words of it
  that state the number (:func:`hwcheck.spec.quantity_problem`).
* A name that carries digits (a cable type, a part) is written as
  ``{designation, basis}`` and must stand in the text it names.
* Any other text holds no digits, except in the names of interfaces,
  requirements, validation items, ports and the fields B0 and B1.

``python -m hwcheck spec interfaces`` runs the check and lists the interfaces.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from . import spec
from .core import CaseResult, CheckFailed, Context

PATH = "docs/wiring/interfaces.yaml"
CASE_ID = "spec::interfaces"
# The interface table of the design basis (DESIGN_BASIS.md, section 7) has
# twelve rows. The machine-readable copy does not carry the table, so the
# identifiers are listed here.
EXPECTED = tuple(f"IF-{number:02d}" for number in range(1, 13))
_REQUIRED = ("title", "between", "packages", "requirements", "carries", "connector")
_LISTS = ("conductors", "limits")
_OPTIONAL = ("open", "note")
_QUANTITY_KEYS = {"id", "what", "value", "unit", "basis", "note"}
_DESIGNATION_KEYS = {"designation", "basis"}
# Names that carry digits and are no numbers.
_NAMES = re.compile(
    r"\bIF-\d{2}\b|\bREQ-[A-Z]{3}-\d{3}\b|\bT-[VM]\d{1,2}\b|\bS\d{2}\b"
    r"|\b(?:P|RX|TX)[12]\b|\bB[01]\b"
)


@dataclasses.dataclass
class Report:
    problems: list[str] = dataclasses.field(default_factory=list)
    present: int = 0
    expected: int = len(EXPECTED)
    numbers: int = 0
    designations: int = 0
    differ: int = 0
    # {interface: (title, numbers, designations)}
    interfaces: dict[str, tuple[str, int, int]] = dataclasses.field(default_factory=dict)

    def headline(self) -> str:
        return (
            f"{self.present} of {self.expected} interfaces present; "
            f"{_count(self.numbers, 'number')} and {_count(self.designations, 'designation')} "
            f"checked against the design basis, {self.differ} differ"
        )


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" + ("" if number == 1 else "s")


class _Walk:
    """Visits every node of one interface and applies the three rules."""

    def __init__(self, basis: Mapping, report: Report) -> None:
        self.basis = basis
        self.report = report
        self.numbers = 0
        self.designations = 0

    def problem(self, where: str, message: str) -> None:
        self.report.problems.append(f"{where}: {message}")

    def visit(self, node: Any, where: str) -> None:
        if isinstance(node, Mapping):
            if "value" in node:
                self.quantity(node, where)
            elif "designation" in node:
                self.designation(node, where)
            else:
                for key, child in node.items():
                    self.visit(child, f"{where}.{key}")
        elif isinstance(node, list):
            for index, child in enumerate(node):
                self.visit(child, f"{where}[{index}]")
        elif isinstance(node, str):
            self.text(node, where)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            self.problem(where, f"{node!r} is a bare number: write it as {{value, unit, basis}}")

    def text(self, text: str, where: str) -> None:
        if re.search(r"\d", _NAMES.sub("", text)):
            self.problem(
                where,
                f"{text!r} holds a number that is not tied to the design basis: write it as "
                "{value, unit, basis}, or a name as {designation, basis}",
            )

    def quantity(self, node: Mapping, where: str) -> None:
        self.numbers += 1
        if isinstance(node.get("id"), str):
            where = f"{where} ({node['id']})"
        unknown = set(node) - _QUANTITY_KEYS
        found = (
            f"unknown keys {sorted(unknown)}"
            if unknown
            else spec.quantity_problem(self.basis, node)
        )
        if found:
            self.report.differ += 1
            self.problem(where, found)
        for key in ("what", "note"):
            if isinstance(node.get(key), str):
                self.text(node[key], f"{where}.{key}")

    def designation(self, node: Mapping, where: str) -> None:
        self.designations += 1
        unknown = set(node) - _DESIGNATION_KEYS
        found = (
            f"unknown keys {sorted(unknown)}"
            if unknown
            else spec.designation_problem(self.basis, node)
        )
        if found:
            self.report.differ += 1
            self.problem(where, found)


def _strings(value: Any, at_least: int) -> bool:
    return (
        isinstance(value, list)
        and len(value) >= at_least
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def _interface(ident: str, entry: Any, basis: Mapping, report: Report) -> None:
    if not isinstance(entry, Mapping):
        report.problems.append(f"{ident}: must be a mapping")
        return
    unknown = set(entry) - set(_REQUIRED) - set(_LISTS) - set(_OPTIONAL)
    if unknown:
        report.problems.append(f"{ident}: unknown keys {sorted(map(str, unknown))}")
    for key in (*_REQUIRED, *_LISTS):
        if key not in entry:
            report.problems.append(f"{ident}: '{key}' is missing")
    if "title" in entry and not (isinstance(entry["title"], str) and entry["title"].strip()):
        report.problems.append(f"{ident}: 'title' must say what the interface joins")
    if "between" in entry and not (_strings(entry["between"], 2) and len(entry["between"]) == 2):
        report.problems.append(f"{ident}: 'between' must name the two sides")
    if "packages" in entry and not _strings(entry["packages"], 1):
        report.problems.append(f"{ident}: 'packages' must name at least one package")
    if "carries" in entry and not _strings(entry["carries"], 1):
        report.problems.append(f"{ident}: 'carries' must list what crosses the interface")
    for key in _LISTS:
        if key in entry and not isinstance(entry[key], list):
            report.problems.append(f"{ident}: '{key}' must be a list (it may be empty)")
    known = basis.get("requirements")
    known = known if isinstance(known, Mapping) else {}
    cited = entry.get("requirements")
    if "requirements" in entry and not _strings(cited, 1):
        report.problems.append(f"{ident}: 'requirements' must name at least one requirement")
    elif isinstance(cited, list):
        for requirement in cited:
            if requirement not in known:
                report.problems.append(
                    f"{ident}: the design basis has no requirement {requirement}"
                )
    walk = _Walk(basis, report)
    for key, child in entry.items():
        if key not in ("requirements", "packages"):
            walk.visit(child, f"{ident}.{key}")
    title = entry.get("title") if isinstance(entry.get("title"), str) else ""
    report.interfaces[ident] = (title, walk.numbers, walk.designations)
    report.numbers += walk.numbers
    report.designations += walk.designations


def check(root: Path) -> Report:
    """Compare the interface file of ``root`` with its vendored design basis."""
    report = Report()
    path = root / PATH
    if not path.is_file():
        report.problems.append(f"{PATH} is missing")
        return report
    try:
        doc = yaml.safe_load(path.read_bytes().decode("utf-8"))
    except UnicodeDecodeError as exc:
        report.problems.append(f"{PATH} is not UTF-8 text (byte {exc.start})")
        return report
    except yaml.YAMLError as exc:
        report.problems.append(f"{PATH} is not valid YAML: {exc}")
        return report
    if (
        not isinstance(doc, Mapping)
        or doc.get("schema_version") != 1
        or not isinstance(doc.get("interfaces"), Mapping)
        or set(doc) - {"schema_version", "interfaces", "source"}
    ):
        report.problems.append(
            f"{PATH} must be a mapping with 'schema_version: 1' and 'interfaces' "
            "(and, if wanted, 'source')"
        )
        return report
    try:
        basis = spec.load(root)
    except spec.SpecError as exc:
        report.problems.append(f"the design basis cannot be read: {exc}")
        return report
    entries = doc["interfaces"]
    for ident in EXPECTED:
        if ident not in entries:
            report.problems.append(f"{ident} is missing")
            continue
        report.present += 1
        _interface(ident, entries[ident], basis, report)
    for ident in entries:
        if ident not in EXPECTED:
            report.problems.append(
                f"{ident} is not an interface of the design basis "
                f"({EXPECTED[0]} to {EXPECTED[-1]})"
            )
    return report


def listing(report: Report) -> list[str]:
    """One line per interface, for the command line."""
    return [
        f"{ident}  {title}: {_count(numbers, 'number')}, {_count(names, 'designation')}"
        for ident, (title, numbers, names) in report.interfaces.items()
    ]


def check_case(ctx: Context) -> CaseResult:
    report = check(ctx.root)
    if report.problems:
        shown = [f"    {line}" for line in report.problems[:40]]
        if len(report.problems) > 40:
            shown.append(f"    ... and {len(report.problems) - 40} more")
        raise CheckFailed(
            "\n".join([report.headline(), *shown]), data={"problems": report.problems}
        )
    return CaseResult(
        report.headline(),
        data={
            "interfaces": {
                ident: {"title": title, "numbers": numbers, "designations": names}
                for ident, (title, numbers, names) in report.interfaces.items()
            }
        },
    )
