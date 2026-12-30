"""Command line: ``python -m hwcheck <sub-command>``.

Sub-commands ``cad``, ``pcb``, ``firmware``, ``bom``, ``spec`` and
``hygiene`` run the checks of one area; ``all`` runs every area. The exit
code is 0 when nothing failed. A check whose external program is missing is
reported as SKIP, or as FAIL with ``--require-tools``.

Maintenance: ``spec vendor`` and ``spec vendor-exports`` replace the vendored
design basis and the vendored export bundle of the twin, ``spec interfaces``
checks the interface file alone and lists the interfaces,
``bom --write-summary`` writes the summaries of the parts lists, and
``regen --all`` runs every generator again, exports the fabrication sets and
reports the files that changed (``--check``: write nothing, exit 1 if any would).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import bom, exports, interfaces, known, regen, runner, spec
from .core import AREAS, Case, CheckFailed, Context, find_root


def _add_common(parser: argparse.ArgumentParser, *, after_action: bool = False) -> None:
    """The arguments every sub-command takes.

    ``after_action`` is for the parser of an action such as ``spec
    interfaces``: the same arguments are accepted behind the action too, and
    one that is not given there leaves alone what was given before it.
    """

    def default(value):
        return argparse.SUPPRESS if after_action else value

    parser.add_argument(
        "--root",
        type=Path,
        default=default(None),
        help="repository root (default: found from here)",
    )
    parser.add_argument(
        "--require-tools",
        action="store_true",
        default=default(False),
        help="fail, instead of skipping, when OpenSCAD, kicad-cli or PlatformIO is missing",
    )
    parser.add_argument(
        "--json", action="store_true", default=default(False), help="print the outcomes as JSON"
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=default(False),
        help="show the detail of passing cases too",
    )
    parser.add_argument(
        "-k",
        dest="keyword",
        default=default(None),
        help="run only cases whose id contains this text",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hwcheck",
        description="Check the hardware design files of one area, or of all. "
        "See docs/VERIFICATION.md.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for area in (*AREAS, "all"):
        what = "every area" if area == "all" else f"the {area} checks"
        area_parser = sub.add_parser(area, help=f"run {what}")
        _add_common(area_parser)
        if area == "bom":
            area_parser.add_argument(
                "--write-summary",
                action="store_true",
                help="write the summaries of the parts lists and exit: one per unit "
                f"(bom/<unit>/SUMMARY.md) where {bom.RULES_PATH} exists, "
                f"{bom.SUMMARY_PATH} otherwise",
            )
        if area == "spec":
            actions = area_parser.add_subparsers(dest="action")
            vendor = actions.add_parser("vendor", help="replace the vendored design basis")
            vendor.add_argument(
                "--from",
                dest="source_file",
                type=Path,
                required=True,
                help="the twin's design_basis.yaml",
            )
            vendor.add_argument(
                "--commit", required=True, help=f"twin commit hash, or {spec.UNCOMMITTED!r}"
            )
            vendor.add_argument("--date", required=True, help="date of the copy, YYYY-MM-DD")
            vendor.add_argument(
                "--source", default=spec.DEFAULT_SOURCE, help="where the file lives in the twin"
            )
            bundle = actions.add_parser(
                "vendor-exports", help="replace the vendored export bundle of the twin"
            )
            bundle.add_argument(
                "--from",
                dest="source_dir",
                type=Path,
                required=True,
                help="the twin's folder exports/hardware",
            )
            bundle.add_argument(
                "--commit", required=True, help=f"twin commit hash, or {spec.UNCOMMITTED!r}"
            )
            bundle.add_argument(
                "--date", default=None, help="date of the copy, YYYY-MM-DD (default: today)"
            )
            bundle.add_argument(
                "--source",
                default=exports.DEFAULT_SOURCE,
                help="where the folder lives in the twin",
            )
            listing = actions.add_parser(
                "interfaces", help=f"check {interfaces.PATH} against the design basis and list it"
            )
            for action in (vendor, bundle, listing):
                _add_common(action, after_action=True)
    again = sub.add_parser(
        "regen",
        help="run the generators again, export the fabrication sets, report changed files",
    )
    again.add_argument(
        "paths", nargs="*", help="only what lies under these folders, such as cad/head"
    )
    again.add_argument(
        "--all", action="store_true", help="everything (required when no folder is given)"
    )
    again.add_argument(
        "--check", action="store_true", help="write nothing; exit 1 if a file would change"
    )
    again.add_argument(
        "--root", type=Path, default=None, help="repository root (default: found from here)"
    )
    again.add_argument("--json", action="store_true", help="print the report as JSON")
    return parser


def _run_regen(args: argparse.Namespace, root: Path) -> int:
    if bool(args.paths) == bool(args.all):
        print("error: give --all, or one or more folders", file=sys.stderr)
        return 2
    with Context(root) as ctx:
        try:
            report = regen.run(ctx, check=args.check, only=args.paths or None)
        except regen.SelectionError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps({**report.as_dict(), "exit_code": report.exit_code(args.check)}, indent=2))
    else:
        print(regen.format_report(report, check=args.check))
    return report.exit_code(args.check)


def _run_checks(args: argparse.Namespace, root: Path) -> int:
    areas = AREAS if args.command == "all" else (args.command,)
    registry = known.load(root)
    cases = runner.collect(root, areas)
    stale = runner.stale_entries(runner.collect(root), registry) if args.command == "all" else []
    if args.keyword:
        cases = [case for case in cases if args.keyword in case.id]
    with Context(root, require_tools=args.require_tools) as ctx:
        # With a selection, a model is rendered when its case asks for it, not all ahead.
        ctx.render_ahead = not args.keyword
        outcomes = runner.run(cases, ctx, registry)
        tools = ctx.tools.describe()
    ok = runner.succeeded(outcomes) and not stale
    if args.json:
        payload = {
            "ok": ok,
            "tools": tools,
            "counts": runner.counts(outcomes),
            "stale_known_defects": stale,
            "outcomes": [outcome.as_dict() for outcome in outcomes],
        }
        print(json.dumps(payload, indent=2, default=str))
    else:
        print(runner.format_report(outcomes, verbose=args.verbose))
        print("tools: " + ", ".join(f"{name}: {version}" for name, version in tools.items()))
        for case_id in stale:
            print(
                f"STALE  {known.REGISTRY_PATH} lists {case_id}, which is no longer a case: delete the entry"
            )
    return 0 if ok else 1


def _run_interfaces(args: argparse.Namespace, root: Path) -> int:
    """The interface check alone, with one line per interface."""
    case = Case(spec.AREA, interfaces.CASE_ID, interfaces.check_case)
    with Context(root, require_tools=args.require_tools) as ctx:
        outcomes = runner.run([case], ctx, known.load(root))
    ok = runner.succeeded(outcomes)
    if args.json:
        payload = {
            "ok": ok,
            "counts": runner.counts(outcomes),
            "outcomes": [outcome.as_dict() for outcome in outcomes],
        }
        print(json.dumps(payload, indent=2, default=str))
    else:
        print(runner.format_report(outcomes, verbose=True))
        for line in interfaces.listing(outcomes[0].data):
            print(line)
    return 0 if ok else 1


def _print_anything(*streams: object) -> None:
    """Let the streams print any character.

    The output of a tool can hold any byte, and a Windows console or pipe in a
    legacy code page cannot encode every character. One that it cannot encode
    is then written as an escape, where it would otherwise stop the report
    with a traceback.
    """
    for stream in streams:
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")


def main(argv: list[str] | None = None) -> int:
    _print_anything(sys.stdout, sys.stderr)
    args = build_parser().parse_args(argv)
    root = (args.root or find_root()).resolve()
    if args.command == "regen":
        return _run_regen(args, root)
    if args.command == "spec" and getattr(args, "action", None) == "vendor":
        try:
            record = spec.vendor(
                args.source_file, commit=args.commit, date=args.date, root=root, source=args.source
            )
        except spec.SpecError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"vendored {spec.BASIS_PATH} (sha256 {record['sha256']})")
        return 0
    if args.command == "spec" and getattr(args, "action", None) == "vendor-exports":
        try:
            record = exports.vendor(
                args.source_dir, commit=args.commit, date=args.date, root=root, source=args.source
            )
        except spec.SpecError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(
            f"vendored {len(record['files'])} files into {exports.EXPORTS_DIR} "
            f"({exports.RECORD_PATH})"
        )
        return 0
    if args.command == "spec" and getattr(args, "action", None) == "interfaces":
        return _run_interfaces(args, root)
    if args.command == "bom" and args.write_summary:
        try:
            # One summary per unit where the repository has parts-list rules,
            # the single total of a repository without them otherwise.
            written = (
                bom.write_summaries(root) if bom.under_rules(root) else [bom.write_summary(root)]
            )
        except CheckFailed as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        for path in written:
            print(f"wrote {path.relative_to(root).as_posix()}")
        if not written:
            print("no parts list in any unit folder: nothing to write")
        return 0
    return _run_checks(args, root)


if __name__ == "__main__":
    raise SystemExit(main())
