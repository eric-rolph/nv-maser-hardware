"""interfaces: the interfaces between the units, as data tied to the design basis.

``docs/wiring/interfaces.yaml`` describes the interfaces IF-01 to IF-12 of the
design basis: what lies on either side, what the interface carries, its
connector, its conductors and its limits. The file is what the wiring pages,
the boards and the cables are checked against, so it must not drift from the
basis. Three rules keep it there:

* A number is written as ``{value, unit, basis}`` and nowhere else. ``basis``
  names the key of the design basis, or the requirement and the words of it
  that state the number (:func:`hwcheck.spec.quantity_problem`). The value
  and the unit are both held to it: 600 A is not the 600 V of a key in volts.
* A name that carries digits (a cable type, a part) is written as
  ``{designation, basis}`` and must stand, as a whole name, in the text it
  names.
* Any other text holds no digits, except in the names of interfaces,
  requirements, validation items, ports and the fields B0 and B1, and none of
  the number words zero to twelve.

The file is also held to its form: the twelve interfaces, each with its
required entries; a conductor with ``id``, ``kind`` and ``signals``; a limit
with ``id`` and ``what``; no identifier twice within an interface, and no key
twice within a mapping. What the check cannot see is said in
docs/VERIFICATION.md: a number spelt in other words (a pair, a single, both),
and a number of the design basis that the file leaves out.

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
_CONDUCTOR_TEXT = ("id", "kind", "signals")
# Identifiers of conductors and limits: words, so that no digit stands in them.
_ID = re.compile(r"^[a-z][a-z-]*$")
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
        elif word := spec.NUMBER_WORD.search(text):
            self.problem(
                where,
                f"{text!r} holds the number word {word.group(0)!r}, which is not tied to the "
                "design basis: write the number as {value, unit, basis}, or say it without one",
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


def _identifier(item: Mapping, where: str, seen: set[str], report: Report) -> None:
    ident = item.get("id")
    if not isinstance(ident, str) or not _ID.match(ident):
        report.problems.append(f"{where}: 'id' must be lower-case letters and hyphens")
    elif ident in seen:
        report.problems.append(f"{where}: the id {ident!r} is used twice in this interface")
    else:
        seen.add(ident)


def _limits(raw: Any, where: str, seen: set[str], report: Report) -> None:
    """The form of a list of limits: each one a number with ``id`` and ``what``."""
    if not isinstance(raw, list):
        return  # reported by the caller
    for index, item in enumerate(raw):
        at = f"{where}[{index}]"
        if not isinstance(item, Mapping) or "value" not in item:
            report.problems.append(
                f"{at}: a limit is a number, written as {{id, what, value, unit, basis}}"
            )
            continue
        _identifier(item, at, seen, report)
        if not (isinstance(item.get("what"), str) and item["what"].strip()):
            report.problems.append(f"{at}: 'what' must say what the number limits")


def _conductors(raw: Any, where: str, limit_ids: set[str], report: Report) -> None:
    """The form of the conductors: ``id``, ``kind``, ``signals``, then numbers and names."""
    if not isinstance(raw, list):
        return  # reported by the caller
    seen: set[str] = set()
    for index, item in enumerate(raw):
        at = f"{where}[{index}]"
        if not isinstance(item, Mapping):
            report.problems.append(
                f"{at}: a conductor is a mapping with 'id', 'kind' and 'signals'"
            )
            continue
        _identifier(item, at, seen, report)
        if not (isinstance(item.get("kind"), str) and item["kind"].strip()):
            report.problems.append(f"{at}: 'kind' must say what kind of conductor it is")
        if not _strings(item.get("signals"), 1):
            report.problems.append(f"{at}: 'signals' must list what the conductor carries")
        for key, child in item.items():
            if key in _CONDUCTOR_TEXT:
                continue
            if key == "limits":
                if not isinstance(child, list):
                    report.problems.append(f"{at}: 'limits' must be a list")
                _limits(child, f"{at}.limits", limit_ids, report)
            elif isinstance(child, (str, list)) or (
                isinstance(child, Mapping) and not {"value", "designation"} & set(child)
            ):
                report.problems.append(
                    f"{at}.{key}: must be a number {{value, unit, basis}} or a name "
                    "{designation, basis}"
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
    if "between" in entry and not (
        _strings(entry["between"], 2) and len(set(entry["between"])) == len(entry["between"]) == 2
    ):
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
    limit_ids: set[str] = set()
    _conductors(entry.get("conductors"), f"{ident}.conductors", limit_ids, report)
    _limits(entry.get("limits"), f"{ident}.limits", limit_ids, report)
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
        doc = spec.load_yaml_unique(path.read_bytes().decode("utf-8"))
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
                f"{ident} is not an interface of the design basis ({EXPECTED[0]} to {EXPECTED[-1]})"
            )
    return report


def listing(data: Any) -> list[str]:
    """One line per interface, for the command line, from the data of the case."""
    found = data.get("interfaces", {}) if isinstance(data, Mapping) else {}
    return [
        f"{ident}  {entry['title']}: {_count(entry['numbers'], 'number')}, "
        f"{_count(entry['designations'], 'designation')}"
        for ident, entry in found.items()
    ]


def check_case(ctx: Context) -> CaseResult:
    report = check(ctx.root)
    data: dict[str, Any] = {
        "interfaces": {
            ident: {"title": title, "numbers": numbers, "designations": names}
            for ident, (title, numbers, names) in report.interfaces.items()
        }
    }
    if report.problems:
        shown = [f"    {line}" for line in report.problems[:40]]
        if len(report.problems) > 40:
            shown.append(f"    ... and {len(report.problems) - 40} more")
        raise CheckFailed(
            "\n".join([report.headline(), *shown]), data={**data, "problems": report.problems}
        )
    return CaseResult(report.headline(), data=data)
