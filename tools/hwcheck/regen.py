"""regen: run every generator again and bring the committed outputs up to date.

``python -m hwcheck regen --all`` runs

* every generator (``cad/**/generate_*.py``, ``pcb/**/generate_*.py`` and
  those of the fixtures under ``tests/fixtures``), several at a time, and
  copies what they write over the committed files;
* the export of the fabrication set of every board (``fab/``), with
  ``kicad-cli``;
* the summaries of the parts lists (``bom/<unit>/SUMMARY.md``).

It prints every file that changed. On a tree where everything is up to date
it changes nothing and says ``0 changed files``. With ``--check`` it writes
nothing and exits with 1 if a file would change. After a new design basis
this one command makes every drawing, board and table follow the keys;
commit what it changed.

What is written: every file a generator writes, except a mesh (``.stl``) or
a netlist (``.net``) that is not already committed: those are made for a
check and not kept. A STEP file is kept only when its data are those of the
new one up to digits below a millionth of a millimetre; every other
difference replaces it.

A generator or an export that needs a program which is missing is reported
as blocked, and the exit code is 2: the tree may be out of date.
"""

from __future__ import annotations

import concurrent.futures
import dataclasses
from pathlib import Path

from . import bom, brep, fab, gen, pcb
from .core import CheckFailed, Context, ToolMissing, iter_files

GENERATOR_GLOBS = (
    "cad/**/generate_*.py",
    "pcb/**/generate_*.py",
    "tests/fixtures/**/generate_*.py",
)
FIXTURE_BOARDS = "tests/fixtures/boards/**/*.kicad_pcb"
# Written for a check of the gate, and kept only where a copy is committed already.
NOT_KEPT = (".stl", ".net")


@dataclasses.dataclass
class Report:
    generators: int = 0
    boards: int = 0
    changed: list[str] = dataclasses.field(default_factory=list)
    blocked: list[str] = dataclasses.field(default_factory=list)
    failed: list[str] = dataclasses.field(default_factory=list)

    def exit_code(self, check: bool) -> int:
        if self.failed or self.blocked:
            return 2
        return 1 if check and self.changed else 0

    def as_dict(self) -> dict:
        return dataclasses.asdict(self)


def generators(root: Path) -> list[Path]:
    found = [path for glob in GENERATOR_GLOBS for path in iter_files(root, glob)]
    return sorted(set(found), key=lambda p: p.relative_to(root).as_posix())


def boards(root: Path) -> list[Path]:
    """The boards that have a fabrication set: those of ``pcb/`` and the fixture boards."""
    fixtures = [
        path
        for path in iter_files(root, FIXTURE_BOARDS)
        if {p.stem for p in path.parent.glob("*.kicad_pro")} in (set(), {path.stem})
        or path.with_suffix(".kicad_pro").is_file()
    ]
    return sorted({*pcb.boards(root), *fixtures}, key=lambda p: p.relative_to(root).as_posix())


class SelectionError(ValueError):
    """An argument names nothing that can be regenerated."""


def selection(root: Path, only: list[str]) -> list[Path]:
    """The folders (or files) that the arguments name, below ``root``; raises :class:`SelectionError`.

    Every argument must exist and hold a generator or a board: a mistyped
    folder must not read as "nothing changed".
    """
    root = root.resolve()
    known = [path.resolve() for path in (*generators(root), *boards(root))]
    found = []
    for given in only:
        target = (root / given.replace("\\", "/")).resolve()
        if target != root and root not in target.parents:
            raise SelectionError(f"{given}: lies outside the repository")
        if not target.exists():
            raise SelectionError(f"{given}: no such folder in the repository")
        if not any(target == path or target in path.parents for path in known):
            raise SelectionError(f"{given}: holds no generator and no board, nothing to regenerate")
        found.append(target)
    return found


def _selected(paths: list[Path], targets: list[Path] | None) -> list[Path]:
    if targets is None:
        return paths
    return [p for p in paths if any(t == p.resolve() or t in p.resolve().parents for t in targets)]


def _same(committed: Path, written: gen.WrittenFile) -> bool:
    """True when the committed file already holds what the generator wrote."""
    data = committed.read_bytes()
    if committed.suffix.lower() in brep.STEP_SUFFIXES:
        return data == written.data or brep.same_step_text(data, written.data)
    if written.text_mode is False:
        return data == written.data
    return data.replace(b"\r\n", b"\n") == written.posix_bytes().replace(b"\r\n", b"\n")


def _regenerate(ctx: Context, script: Path, check: bool) -> list[str]:
    """Run one generator and copy its outputs; returns the repository paths that changed."""
    brep.require_kernel(ctx, script)
    run = gen.run_generator(ctx, script)
    run.require_success(ctx)
    changed = []
    for name, written in sorted(run.files.items()):
        target = script.parent / name
        if name.lower().endswith(NOT_KEPT) and not target.is_file():
            continue
        if target.is_file() and _same(target, written):
            continue
        changed.append(ctx.rel(script.parent) + "/" + name)
        if not check:
            target.parent.mkdir(parents=True, exist_ok=True)
            data = written.data if written.text_mode is False else written.posix_bytes()
            target.write_bytes(data)
    return changed


def run(ctx: Context, *, check: bool = False, only: list[str] | None = None) -> Report:
    """Regenerate everything (or what lies under the paths of ``only``)."""
    root, report = ctx.root, Report()
    targets = selection(root, only) if only else None
    scripts = _selected(generators(root), targets)
    report.generators = len(scripts)

    def one(script: Path):
        try:
            return _regenerate(ctx, script, check)
        except ToolMissing as exc:
            return exc
        except CheckFailed as exc:
            return exc

    _ = ctx.workdir  # created here, not by two threads at once
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(4, ctx.jobs))) as pool:
        results = list(pool.map(one, scripts))
    for script, result in zip(scripts, results, strict=True):
        if isinstance(result, ToolMissing):
            report.blocked.append(f"{ctx.rel(script)}: {result}")
        elif isinstance(result, CheckFailed):
            report.failed.append(f"{ctx.rel(script)}: {result}")
        else:
            report.changed += result
    for board in _selected(boards(root), targets):
        report.boards += 1
        try:
            if check:
                files = fab.export(ctx, board)
                folder = board.parent / fab.FOLDER
                names = {
                    *files,
                    *((p.name for p in folder.iterdir() if p.is_file()) if folder.is_dir() else ()),
                }
                differing = [
                    name
                    for name in sorted(names)
                    if name not in files
                    or not (folder / name).is_file()
                    or (folder / name).read_bytes().replace(b"\r\n", b"\n") != files[name]
                ]
            else:
                differing = fab.write(ctx, board)
        except ToolMissing as exc:
            report.blocked.append(f"{ctx.rel(board)}: {exc}")
        except CheckFailed as exc:
            report.failed.append(f"{ctx.rel(board)}: {exc}")
        else:
            report.changed += [f"{ctx.rel(board.parent)}/{fab.FOLDER}/{name}" for name in differing]
    if not only and bom.under_rules(root):
        try:
            rules = bom.load_rules(root)
            for unit in sorted(rules.units):
                if not bom.unit_files(root, unit, rules):
                    continue
                path = root / bom.unit_summary_path(unit)
                text = bom.unit_summary(root, unit, rules).text.encode("utf-8")
                if not path.is_file() or path.read_bytes() != text:
                    report.changed.append(bom.unit_summary_path(unit))
                    if not check:
                        path.write_bytes(text)
        except CheckFailed as exc:
            report.failed.append(f"bom: {exc}")
    report.changed.sort()
    return report


def format_report(report: Report, *, check: bool) -> str:
    lines = [f"BLOCKED  {line}" for line in report.blocked] + [
        f"FAILED   {line}" for line in report.failed
    ]
    verb = "would change" if check else "changed"
    lines += [f"{verb}: {name}" for name in report.changed]
    lines.append(
        f"{report.generators} generators, {report.boards} fabrication sets: "
        f"{len(report.changed)} changed files"
        + (f", {len(report.blocked)} blocked" if report.blocked else "")
        + (f", {len(report.failed)} failed" if report.failed else "")
    )
    return "\n".join(lines)
