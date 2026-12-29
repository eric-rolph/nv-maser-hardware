"""pcb: generators reproduce their files; KiCad files pass ERC and DRC and are complete.

For every ``pcb/**/generate_*.py``:

``content``
    Run into a scratch folder, the generator writes the same content as the
    committed files beside it. A schematic or a board that it writes must be
    committed.
``spec-source``
    The generator imports ``hwcheck.spec`` instead of typing values in.

For every ``pcb/**/generate_schematic.py``, in addition:

``netlist``
    Run into a scratch folder, the generator finishes without an exception
    and writes a netlist that has components and connected nets.
``footprints``
    Every component of that netlist names a footprint.

For every root ``pcb/**/*.kicad_sch``: ``erc`` (``kicad-cli sch erc``).
For every root ``pcb/**/*.kicad_pcb``: ``drc`` (``kicad-cli pcb drc``).
For both: ``library``: every symbol and footprint comes from a library that
lies in the repository and that the project's own table names; none comes
from a library package of the machine.
For every root board: ``fab``, its fabrication set (:mod:`hwcheck.fab`).
For every declared testbench: ``sim`` (:mod:`hwcheck.sim`).
The violations come back as data; by default errors fail the check and
warnings are reported. A violation that the designer excluded in KiCad does
not fail either, as in KiCad itself: it is counted apart and shown with the
reason given for it. ``fail_on`` in ``hwcheck.yaml`` changes what fails.
"""

from __future__ import annotations

import dataclasses
import functools
import json
import re
import shutil
from pathlib import Path

from . import fab, folderconfig, gen, netlist, sim
from .core import Case, CaseResult, CheckFailed, Context, child_env, iter_files, rel, run_process

AREA = "pcb"
GENERATOR_GLOB = "pcb/**/generate_schematic.py"
ANY_GENERATOR_GLOB = "pcb/**/generate_*.py"
# Files of a KiCad project: when a generator writes one, it must be committed.
PROJECT_SUFFIXES = (".kicad_sch", ".kicad_pcb", ".kicad_pro", ".kicad_sym", ".kicad_mod")
KICAD_TIMEOUT_S = 600.0
_COPY_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*-backups", "*.kicad_prl", "gerbers")


def generators(root: Path) -> list[Path]:
    """The generators that write a netlist (the name says so)."""
    return iter_files(root, GENERATOR_GLOB)


def all_generators(root: Path) -> list[Path]:
    return iter_files(root, ANY_GENERATOR_GLOB)


def _roots(root: Path, suffix: str) -> list[Path]:
    """Top-level KiCad files: the one named like the project, or all if no project."""
    found = []
    for path in iter_files(root, f"pcb/**/*{suffix}"):
        projects = {p.stem for p in path.parent.glob("*.kicad_pro")}
        if not projects or path.stem in projects:
            found.append(path)
    return found


def schematics(root: Path) -> list[Path]:
    return _roots(root, ".kicad_sch")


def boards(root: Path) -> list[Path]:
    return _roots(root, ".kicad_pcb")


# --------------------------------------------------------------------------- #
# generators
# --------------------------------------------------------------------------- #


def netlists(ctx: Context, script: Path) -> dict[str, netlist.Netlist]:
    """The netlists a generator writes, by file name (once per context)."""

    def build() -> dict[str, netlist.Netlist]:
        run = gen.run_generator(ctx, script)
        run.require_success(ctx)
        written = run.outputs((".net",))
        if not written:
            raise CheckFailed("the generator finished without writing a .net netlist")
        parsed = {}
        for item in written:
            try:
                parsed[item.relpath] = netlist.parse(item.data.decode("utf-8", errors="replace"))
            except netlist.NetlistError as exc:
                raise CheckFailed(f"{item.relpath}: {exc}") from exc
        return parsed

    return ctx.memo(("netlists", script), build)


def check_netlist(ctx: Context, script: Path) -> CaseResult:
    parsed = netlists(ctx, script)
    problems, summary = [], []
    for name, content in parsed.items():
        connected = content.connected_nets()
        if not content.components:
            problems.append(f"{name}: empty netlist (no components)")
        elif not connected:
            problems.append(f"{name}: empty netlist (no net joins two pins)")
        summary.append(
            f"{name}: {len(content.components)} components, {len(connected)} connected nets"
        )
    if problems:
        raise CheckFailed("\n".join(problems))
    return CaseResult("; ".join(summary))


def check_footprints(ctx: Context, script: Path) -> CaseResult:
    parsed = netlists(ctx, script)
    problems, total = [], 0
    for name, content in parsed.items():
        total += len(content.components)
        missing = sorted(c.ref for c in content.components if not c.footprint.strip())
        if missing:
            problems.append(f"{name}: components without a footprint: {', '.join(missing)}")
    if problems:
        raise CheckFailed("\n".join(problems))
    return CaseResult(f"{total} components, all with a footprint")


def check_spec_source(ctx: Context, script: Path) -> CaseResult:
    return CaseResult(gen.spec_source(script))


def check_content(ctx: Context, script: Path) -> CaseResult:
    """What the generator writes now is what is committed beside it."""
    run = gen.run_generator(ctx, script)
    run.require_success(ctx)
    found, compared = [], 0
    for name, written in sorted(run.files.items()):
        committed = script.parent / name
        if not committed.is_file():
            if name.lower().endswith(PROJECT_SUFFIXES):
                found.append(f"{name}: generated, but no such file is committed")
            continue
        compared += 1
        if written.posix_bytes().replace(b"\r\n", b"\n") != committed.read_bytes().replace(
            b"\r\n", b"\n"
        ):
            found.append(
                f"{name}: content differs from the committed file: regenerate it "
                "(python -m hwcheck regen --all) and commit it"
            )
    if found:
        raise CheckFailed("\n".join(found))
    if not compared:
        return CaseResult("no output of this generator is committed (a netlist is not)")
    return CaseResult(f"{compared} file(s) reproduced")


# --------------------------------------------------------------------------- #
# libraries
# --------------------------------------------------------------------------- #

_LIB_USE = {
    ".kicad_sch": (re.compile(r'\(lib_id\s+"([^":]+):'), "sym-lib-table", "symbol"),
    ".kicad_pcb": (re.compile(r'\(footprint\s+"([^":]+):'), "fp-lib-table", "footprint"),
}
_LIB_ENTRY = re.compile(r'\(lib\s*\(name\s+"([^"]+)"\).*?\(uri\s+"([^"]*)"\)', re.DOTALL)
PROJECT_VARIABLE = "${KIPRJMOD}"


def check_library(ctx: Context, design: Path) -> CaseResult:
    """Every library that the file uses lies in the repository, named by the project's own table."""
    pattern, table_name, kind = _LIB_USE[design.suffix]
    used = sorted(set(pattern.findall(design.read_bytes().decode("utf-8", errors="replace"))))
    table = design.parent / table_name
    entries = (
        dict(_LIB_ENTRY.findall(table.read_bytes().decode("utf-8", errors="replace")))
        if table.is_file()
        else {}
    )
    found = []
    for nickname in used:
        uri = entries.get(nickname)
        if uri is None:
            found.append(
                f"{kind} library {nickname!r} is not in {table_name} of the project: KiCad would "
                "look for it among the libraries of the machine"
            )
        elif not uri.startswith(PROJECT_VARIABLE + "/"):
            found.append(f"{kind} library {nickname!r} points outside the project: {uri}")
        else:
            target = (design.parent / uri[len(PROJECT_VARIABLE) + 1 :]).resolve()
            if ctx.root.resolve() not in target.parents:
                found.append(f"{kind} library {nickname!r} points outside the repository: {uri}")
            elif not target.exists():
                found.append(f"{kind} library {nickname!r}: {uri} does not exist")
    if found:
        raise CheckFailed("\n".join(found), data=found)
    return CaseResult(
        f"{len(used)} {kind} librar{'y' if len(used) == 1 else 'ies'} used"
        + (f" ({', '.join(used)})" if used else "")
        + ", 0 outside the repository"
    )


# --------------------------------------------------------------------------- #
# ERC and DRC
# --------------------------------------------------------------------------- #


@dataclasses.dataclass
class KicadReport:
    kind: str  # "erc" or "drc"
    kicad_version: str
    violations: list[dict]

    def by_severity(self, severity: str) -> list[dict]:
        """The violations of one severity that the designer did not exclude."""
        return [v for v in self.violations if v["severity"] == severity and not v["excluded"]]

    def excluded(self) -> list[dict]:
        """The violations that the designer excluded in KiCad."""
        return [v for v in self.violations if v["excluded"]]


def _flatten(kind: str, doc: dict) -> list[dict]:
    """KiCad's JSON report as one flat list of violations."""
    groups: list[tuple[str, list]] = []
    if kind == "erc":
        for sheet in doc.get("sheets", []):
            groups.append((sheet.get("path", "/"), sheet.get("violations", [])))
    else:
        for key in ("violations", "unconnected_items", "schematic_parity"):
            groups.append((key, doc.get(key, [])))
    flat = []
    for where, entries in groups:
        for entry in entries:
            flat.append(
                {
                    "where": where,
                    "type": entry.get("type", ""),
                    "severity": entry.get("severity", ""),
                    # KiCad keeps the severity of a violation that was excluded
                    # in the project and marks it, with the reason typed in.
                    "excluded": bool(entry.get("excluded", False)),
                    "comment": str(entry.get("comment", "") or ""),
                    "description": entry.get("description", ""),
                    "items": [
                        {"description": item.get("description", ""), "pos": item.get("pos")}
                        for item in entry.get("items", [])
                    ],
                }
            )
    return flat


def run_kicad(ctx: Context, design: Path, kind: str) -> KicadReport:
    """Run ERC on a schematic or DRC on a board and return the violations."""
    return ctx.memo((kind, design), lambda: _run_kicad(ctx, design, kind))


def _run_kicad(ctx: Context, design: Path, kind: str) -> KicadReport:
    command = ctx.tools.command("kicad-cli")
    # kicad-cli writes project-local files beside its input: work on a copy.
    work = ctx.workdir / kind / ctx.rel(design.parent).replace("/", "__")
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(design.parent, work, ignore=_COPY_IGNORE)
    report = work / f"{design.stem}.{kind}.json"
    if kind == "erc":
        args = ["sch", "erc"]
    else:
        # Zones are stored as outlines; KiCad fills them before it checks.
        args = ["pcb", "drc", "--all-track-errors", "--refill-zones"]
        if design.with_suffix(".kicad_sch").is_file():
            args.append("--schematic-parity")
    proc = run_process(
        [
            *command,
            *args,
            "--format",
            "json",
            "--severity-all",  # errors, warnings and the excluded violations
            "--output",
            str(report),
            str(work / design.name),
        ],
        cwd=work,
        env=child_env(),
        timeout=KICAD_TIMEOUT_S,
    )
    if proc.timed_out:
        raise CheckFailed(f"kicad-cli did not finish within {KICAD_TIMEOUT_S:.0f} s")
    if proc.returncode != 0 or not report.is_file():
        raise CheckFailed(
            f"kicad-cli could not run {kind.upper()} (exit code {proc.returncode}):\n"
            + ctx.clean(proc.tail())
        )
    doc = json.loads(report.read_text(encoding="utf-8"))
    return KicadReport(
        kind=kind, kicad_version=str(doc.get("kicad_version", "")), violations=_flatten(kind, doc)
    )


def _line(violation: dict) -> str:
    """One violation as a line of a report."""
    items = "; ".join(item["description"] for item in violation["items"])
    text = f"{violation['severity']} {violation['type']}: {violation['description']}"
    if items:
        text += f" [{items}]"
    if not violation["excluded"]:
        return f"    {text}"
    reason = violation["comment"].strip()
    said = f"reason given in KiCad: {reason}" if reason else "no reason given in KiCad"
    return f"    excluded {text} ({said})"


def _lines(violations: list[dict], limit: int = 20) -> list[str]:
    lines = [_line(v) for v in violations[:limit]]
    if len(violations) > limit:
        lines.append(f"    ... and {len(violations) - limit} more")
    return lines


def check_kicad(ctx: Context, design: Path, kind: str) -> CaseResult:
    fail_on = folderconfig.severities(design.parent, kind)
    report = run_kicad(ctx, design, kind)
    excluded = report.excluded()
    failing = [v for s in ("error", "warning") if s in fail_on for v in report.by_severity(s)]
    if "exclusion" in fail_on:
        failing += excluded
    counts = {s: len(report.by_severity(s)) for s in ("error", "warning")}
    summary = (
        f"{kind.upper()} by KiCad {report.kicad_version}: "
        f"{counts['error']} errors, {counts['warning']} warnings"
    )
    if excluded:
        summary += f", {len(excluded)} excluded in KiCad"
    if failing:
        raise CheckFailed("\n".join([summary, *_lines(failing)]), data=report.violations)
    # What the designer excluded stays visible in a passing report.
    return CaseResult("\n".join([summary, *_lines(excluded)]), data=report.violations)


# --------------------------------------------------------------------------- #
# collection
# --------------------------------------------------------------------------- #


def check_inventory(ctx: Context) -> CaseResult:
    found = {
        "generators": [ctx.rel(p) for p in all_generators(ctx.root)],
        "schematics": [ctx.rel(p) for p in schematics(ctx.root)],
        "boards": [ctx.rel(p) for p in boards(ctx.root)],
        "testbenches": [ctx.rel(p) for p in sim.testbenches(ctx.root)],
    }
    return CaseResult(
        f"{len(found['generators'])} generators, {len(found['schematics'])} schematics, "
        f"{len(found['boards'])} boards, {len(found['testbenches'])} testbenches",
        data=found,
    )


def collect(root: Path) -> list[Case]:
    cases = [Case(AREA, "pcb::inventory", check_inventory)]
    netlist_writers = set(generators(root))
    for script in all_generators(root):
        ident = rel(root, script)
        if script in netlist_writers:
            cases.append(
                Case(AREA, f"{ident}::netlist", functools.partial(check_netlist, script=script))
            )
            cases.append(
                Case(
                    AREA, f"{ident}::footprints", functools.partial(check_footprints, script=script)
                )
            )
        cases.append(
            Case(AREA, f"{ident}::content", functools.partial(check_content, script=script))
        )
        cases.append(
            Case(AREA, f"{ident}::spec-source", functools.partial(check_spec_source, script=script))
        )
    for design in schematics(root):
        cases.append(
            Case(
                AREA,
                f"{rel(root, design)}::erc",
                functools.partial(check_kicad, design=design, kind="erc"),
            )
        )
        cases.append(
            Case(
                AREA,
                f"{rel(root, design)}::library",
                functools.partial(check_library, design=design),
            )
        )
    for design in boards(root):
        cases.append(
            Case(
                AREA,
                f"{rel(root, design)}::drc",
                functools.partial(check_kicad, design=design, kind="drc"),
            )
        )
        cases.append(
            Case(
                AREA,
                f"{rel(root, design)}::library",
                functools.partial(check_library, design=design),
            )
        )
        cases.append(
            Case(AREA, f"{rel(root, design)}::fab", functools.partial(fab.check, board=design))
        )
    cases.extend(sim.collect(root))
    return cases
