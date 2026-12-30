"""Collecting the cases of every area and turning them into outcomes."""

from __future__ import annotations

import dataclasses
import importlib
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .core import AREAS, Case, CheckFailed, Context, ToolMissing
from .known import REGISTRY_PATH, KnownDefect

PASS, FAIL, SKIP, XFAIL, XPASS, ERROR = "pass", "fail", "skip", "xfail", "xpass", "error"
# Outcomes that make a run fail.
BAD = (FAIL, XPASS, ERROR)


@dataclasses.dataclass
class Outcome:
    area: str
    case_id: str
    status: str
    detail: str = ""
    data: Any = None
    audit: str | None = None
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def collect(root: Path, areas: Iterable[str] | None = None) -> list[Case]:
    """Every case of the named areas (default: all), in a stable order."""
    wanted = tuple(areas) if areas is not None else AREAS
    cases: list[Case] = []
    for area in wanted:
        if area not in AREAS:
            raise ValueError(f"unknown area {area!r}; expected one of {', '.join(AREAS)}")
        module = importlib.import_module(f"hwcheck.{area}")
        cases.extend(module.collect(root))
    seen: set[str] = set()
    for case in cases:
        if case.id in seen:
            raise ValueError(f"two cases share the id {case.id!r}")
        seen.add(case.id)
    return cases


def evaluate(
    case: Case, ctx: Context, known: dict[str, KnownDefect], *, catch_faults: bool = True
) -> Outcome:
    """Run one case and classify the result against the known-defect list.

    This is the one place where the rules for known defects and for missing
    tools are applied; the command line and the pytest gate both come here.
    An exception that is neither a failed check nor a missing tool is a fault
    in the harness: it becomes an ERROR outcome, or is passed on as it is
    with ``catch_faults=False`` (the pytest gate shows it with its traceback).
    """
    entry = known.get(case.id)
    audit = entry.audit if entry else None
    start = time.monotonic()
    try:
        result = case.execute(ctx)
    except ToolMissing as exc:
        if ctx.require_tools:
            detail = f"a required tool is missing: {exc}"
            outcome = Outcome(case.area, case.id, FAIL, detail, audit=audit)
        else:
            outcome = Outcome(case.area, case.id, SKIP, str(exc), audit=audit)
    except CheckFailed as exc:
        message = str(exc)
        if entry is None:
            outcome = Outcome(case.area, case.id, FAIL, message, exc.data)
        elif entry.explains(message):
            outcome = Outcome(case.area, case.id, XFAIL, message, exc.data, audit)
        else:
            outcome = Outcome(
                case.area,
                case.id,
                FAIL,
                "fails for a different reason than its known defect "
                f"(expected a message matching {entry.match!r}): {message}",
                exc.data,
                audit,
            )
    except Exception as exc:  # noqa: BLE001 - a harness fault must not hide as a result
        if not catch_faults:
            raise
        outcome = Outcome(case.area, case.id, ERROR, f"{type(exc).__name__}: {exc}", audit=audit)
    else:
        if entry is None:
            outcome = Outcome(case.area, case.id, PASS, result.detail, result.data)
        else:
            outcome = Outcome(
                case.area,
                case.id,
                XPASS,
                f"passes now: delete its entry from {REGISTRY_PATH}",
                result.data,
                audit,
            )
    outcome.seconds = time.monotonic() - start
    return outcome


def stale_entries(cases: Iterable[Case], known: dict[str, KnownDefect]) -> list[str]:
    """Known-defect entries whose case no longer exists (artefact removed)."""
    ids = {case.id for case in cases}
    return sorted(case_id for case_id in known if case_id not in ids)


def run(cases: Iterable[Case], ctx: Context, known: dict[str, KnownDefect]) -> list[Outcome]:
    return [evaluate(case, ctx, known) for case in cases]


def counts(outcomes: Iterable[Outcome]) -> dict[str, int]:
    tally = {status: 0 for status in (PASS, XFAIL, SKIP, FAIL, XPASS, ERROR)}
    for outcome in outcomes:
        tally[outcome.status] += 1
    return tally


def succeeded(outcomes: Iterable[Outcome]) -> bool:
    return not any(outcome.status in BAD for outcome in outcomes)


def format_report(outcomes: list[Outcome], *, verbose: bool = False) -> str:
    """A plain-text table: one line per case, details for everything not passed."""
    lines = []
    for outcome in outcomes:
        lines.append(f"{outcome.status.upper():5s}  {outcome.case_id}")
        show = verbose or outcome.status != PASS
        if show and outcome.detail:
            for row in outcome.detail.splitlines():
                lines.append(f"       {row}")
        if outcome.status == XFAIL and outcome.audit:
            lines.append(f"       known defect - AUDIT: {outcome.audit}")
    tally = counts(outcomes)
    summary = ", ".join(f"{tally[s]} {s}" for s in (PASS, XFAIL, SKIP, FAIL, XPASS, ERROR))
    lines.append("")
    lines.append(summary)
    return "\n".join(lines)
