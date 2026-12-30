"""sim: a circuit passes its testbench in the circuit simulator.

A testbench is a schematic of its own: the circuit with its sources and
loads. ``hwcheck.yaml`` in its folder declares, per testbench, the analyses
to run and the values to measure, each with the requirement it serves and a
lower or an upper limit (or both) that is tied to the design basis::

    sim:
      lowpass_tb.kicad_sch:
        board: ../rc_lowpass.kicad_sch
        analyses: ["ac dec 200 10 1Meg"]
        measures:
          - id: corner
            meas: "ac corner when vdb(out)=-3.0103"
            requirement: REQ-...
            min: {value: 1576, unit: Hz, basis: {key: <key of the design basis>}}
            max: {value: 1607, unit: Hz, basis: {key: <key of the design basis>}}

The case ``<schematic>::sim`` exports the simulator netlist of the schematic
with ``kicad-cli``, runs the analyses in ngspice and compares every measured
value with its limits. ``meas`` is the measurement as ngspice's ``meas``
command takes it; its second word names the result for the reader. In the
deck the gate gives every measure a result name of its own (``hw_m0``,
``hw_m1``), so that no measure reads the value of another one, of a net or of
a constant of ngspice. A limit is written like every number of this
repository that comes from the design basis: value, unit and the key or the
words of the requirement it is tied to.

``board`` names the schematic that the testbench stands for, relative to its
folder. A part that stands in both, by its reference, must have the same
value and the same part number, and at least one must; the parts that stand
in only one of them are listed. A testbench of no board says why:
``board: {waived: "<reason>"}``.

ngspice is the shared library that KiCad installs beside ``kicad-cli``, or
the program ``ngspice`` on ``PATH`` (``hwcheck.tools``). Without a simulator
the case is *blocked*: a skip with the reason, a failure under
``--require-tools``, never a pass.

Device cards (``.model``, ``.subckt``) live in ``pcb/_lib/models``, each
file with the lines that say where it comes from; ``pcb::models`` holds them
to that.

Not proved: that the models are those of the real parts, that the testbench
joins its parts as the board does (only values and part numbers are
compared: write both circuits with one function), and anything the testbench
does not measure.
"""

from __future__ import annotations

import ctypes
import functools
import os
import re
import shutil
import sys
from pathlib import Path

from . import folderconfig, netlist, spec
from .core import Case, CaseResult, CheckFailed, Context, child_env, python_exe, rel, run_process
from .tools import is_library

MODELS_DIR = "pcb/_lib/models"
MODEL_SUFFIXES = (".lib", ".mod", ".sub", ".cir")
# What the head of a device card must say.
PROVENANCE = ("source", "evidence", "read")
EVIDENCE = ("maker's model", "data sheet", "estimate")
SIM_TIMEOUT_S = 300.0
_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_COPY_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*-backups", "*.kicad_prl", "fab")


# --------------------------------------------------------------------------- #
# what a folder declares
# --------------------------------------------------------------------------- #


def declared(folder: Path) -> dict:
    """The ``sim`` section of a folder: ``{schematic file name: declaration}``."""
    section = folderconfig.load(folder).get("sim", {})
    if not isinstance(section, dict):
        raise CheckFailed(
            f"{folderconfig.FILENAME}: 'sim' must map a testbench schematic to its declaration"
        )
    return section


def testbenches(root: Path) -> list[Path]:
    """Every schematic under ``pcb/`` that a ``hwcheck.yaml`` declares as a testbench."""
    found = []
    for config in (
        sorted((root / "pcb").rglob(folderconfig.FILENAME)) if (root / "pcb").is_dir() else []
    ):
        try:
            names = declared(config.parent)
        except CheckFailed:
            continue  # reported by pcb::sim-declarations
        found += [config.parent / str(name) for name in names]
    return sorted(found, key=lambda p: p.relative_to(root).as_posix())


def _limit(node: object, basis, where: str, problems: list[str]) -> float | None:
    """A limit in SI units, once it is shown to be the number of the design basis."""
    if not isinstance(node, dict) or node.get("unit") not in spec.UNITS:
        problems.append(f"{where} must be {{value, unit, basis}} with a unit this repository knows")
        return None
    found = spec.quantity_problem(basis, node)
    if found:
        problems.append(f"{where}: {found}")
        return None
    unit = spec.UNITS[node["unit"]]
    return float(node["value"]) * unit.factor + unit.offset


def _board(node: object) -> str | None:
    """What is wrong with the key ``board`` of a testbench, or ``None``."""
    if isinstance(node, str) and node.endswith(".kicad_sch"):
        return None
    if isinstance(node, dict) and set(node) == {"waived"}:
        if isinstance(node["waived"], str) and node["waived"].strip():
            return None
    return (
        "'board' must name the schematic of the board that the testbench stands for, such as "
        "'../<board>.kicad_sch', or say why there is none: {waived: \"<reason>\"}"
    )


def parse(entry: object, basis) -> tuple[list[str], list[dict]]:
    """Validate the declaration of one testbench: ``(analyses, measures)``; raises :class:`CheckFailed`."""
    problems: list[str] = []
    if not isinstance(entry, dict) or set(entry) - {"board", "analyses", "measures"}:
        raise CheckFailed("the declaration of a testbench holds 'board', 'analyses' and 'measures'")
    wrong = _board(entry.get("board"))
    if wrong:
        problems.append(wrong)
    analyses = entry.get("analyses")
    if (
        not isinstance(analyses, list)
        or not analyses
        or not all(isinstance(a, str) and a.strip() for a in analyses)
    ):
        problems.append(
            "'analyses' must list the analysis commands of ngspice, such as 'ac dec 200 10 1Meg'"
        )
    measures, seen, names = [], set(), set()
    raw = entry.get("measures")
    if not isinstance(raw, list) or not raw:
        problems.append("'measures' must list at least one measured value")
        raw = []
    for index, item in enumerate(raw):
        where = f"measures[{index}]"
        if not isinstance(item, dict) or set(item) - {"id", "meas", "requirement", "min", "max"}:
            problems.append(f"{where} may hold 'id', 'meas', 'requirement', 'min' and 'max'")
            continue
        ident = item.get("id")
        if not isinstance(ident, str) or not _ID.match(ident) or ident in seen:
            problems.append(
                f"{where}.id must be lower-case letters, digits and hyphens, and stand once"
            )
            continue
        seen.add(ident)
        where = f"{where} ({ident})"
        words = item.get("meas").split() if isinstance(item.get("meas"), str) else []
        if len(words) < 3 or not _NAME.match(words[1]):
            problems.append(
                f"{where}.meas must be a measurement of ngspice: '<analysis> <name> <what>'"
            )
            continue
        if words[1].lower() in names:
            problems.append(
                f"{where}.meas: the result name {words[1]!r} is used twice (upper and lower case "
                "are the same to ngspice)"
            )
            continue
        names.add(words[1].lower())
        requirement = item.get("requirement")
        if not isinstance(requirement, str) or requirement not in (basis.get("requirements") or {}):
            problems.append(
                f"{where}.requirement must be a requirement of the design basis, found {requirement!r}"
            )
            continue
        if "min" not in item and "max" not in item:
            problems.append(
                f"{where} needs 'min' or 'max': a measured value without a limit proves nothing"
            )
            continue
        limits = {
            side: _limit(item[side], basis, f"{where}.{side}", problems)
            for side in ("min", "max")
            if side in item
        }
        if None in limits.values():
            continue
        measures.append(
            {
                "id": ident,
                "meas": " ".join(words),
                "requirement": requirement,
                **limits,
            }
        )
    if problems:
        raise CheckFailed("\n".join(problems))
    return [a.strip() for a in analyses], measures


# --------------------------------------------------------------------------- #
# running ngspice
# --------------------------------------------------------------------------- #


def result_name(index: int) -> str:
    """The name under which the deck stores the value of a measure: used for nothing else."""
    return f"hw_m{index}"


def deck(netlist_text: str, analyses: list[str], measures: list[dict]) -> str:
    """The netlist with the commands that run the analyses and print the measured values."""
    text = netlist_text.replace("\r\n", "\n").rstrip("\n")
    lines = [line for line in text.split("\n") if line.strip().lower() != ".end"]
    control = [".control", "set noaskquit", *analyses]
    for index, measure in enumerate(measures):
        analysis, _, *what = measure["meas"].split()
        name = result_name(index)
        control += [" ".join(["meas", analysis, name, *what]), f"print {name}"]
    return "\n".join([*lines, *control, ".endc", ".end", ""])


def run_library(library: str, deck_path: str) -> int:
    """Run a deck in the ngspice shared library and print what ngspice prints.

    This is what ``python -m hwcheck.sim <library> <deck>`` does, in a process
    of its own: the library keeps its state for the life of the process.
    """
    folder = os.path.dirname(os.path.abspath(library))
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(folder)
    lib = ctypes.CDLL(library)
    printer = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    status = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    leave = ctypes.CFUNCTYPE(
        ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p
    )
    state = {"exit": 0}

    def on_print(text, _ident, _user):
        sys.stdout.write(text.decode("utf-8", errors="replace") + "\n")
        return 0

    def on_exit(code, _immediate, _quit, _ident, _user):
        state["exit"] = code
        return 0

    callbacks = (printer(on_print), status(lambda *_: 0), leave(on_exit))
    lib.ngSpice_Init.argtypes = [
        printer,
        status,
        leave,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    lib.ngSpice_Command.argtypes = [ctypes.c_char_p]
    if lib.ngSpice_Init(*callbacks, None, None, None, None) != 0:
        return 3
    code = lib.ngSpice_Command(("source " + deck_path.replace("\\", "/")).encode("utf-8"))
    sys.stdout.flush()
    return 2 if code != 0 else state["exit"]


def simulate(ctx: Context, deck_path: Path) -> str:
    """Run a deck in the simulator that the run has; returns what it printed."""
    found = ctx.tools.command("ngspice")
    if len(found) == 1 and is_library(found[0]):
        argv = [python_exe(), "-m", "hwcheck.sim", found[0], str(deck_path)]
    else:
        argv = [*found, "-b", str(deck_path)]
    proc = run_process(argv, cwd=deck_path.parent, env=child_env(), timeout=SIM_TIMEOUT_S)
    if proc.timed_out:
        raise CheckFailed(f"ngspice did not finish within {SIM_TIMEOUT_S:.0f} s")
    if proc.returncode != 0:
        raise CheckFailed(
            f"ngspice stopped with exit code {proc.returncode}:\n" + ctx.clean(proc.tail())
        )
    return proc.output


def measured(output: str, name: str) -> float | None:
    """The value that ngspice printed for ``name`` (the last one), or ``None``.

    ``None`` too when ngspice says that the measurement failed, whatever it prints beside.
    """
    if re.search(
        rf"^.*\bmeas(?:ure)?\b.*\b{re.escape(name)}\b.*\bfailed\b",
        output,
        re.MULTILINE | re.IGNORECASE,
    ):
        return None
    pattern = re.compile(
        rf"^\s*(?:stdout\s+)?{re.escape(name)}\s*=\s*([-+0-9.eE]+)\s*$",
        re.MULTILINE | re.IGNORECASE,
    )
    found = pattern.findall(output)
    try:
        return float(found[-1]) if found else None
    except ValueError:
        return None


def export_netlist(ctx: Context, schematic: Path) -> Path:
    """Export the simulator netlist of a schematic into a scratch copy of its folder."""
    command = ctx.tools.command("kicad-cli")
    root = ctx.scratch("sim", ctx.rel(schematic).replace("/", "__"))
    work = root / ctx.rel(schematic.parent)
    shutil.copytree(schematic.parent, work, ignore=_COPY_IGNORE)
    models = ctx.root / MODELS_DIR
    if models.is_dir():  # a card is named relative to the project, so the tree is kept
        shutil.copytree(models, root / MODELS_DIR, dirs_exist_ok=True)
    out = work / (schematic.stem + ".cir")
    proc = run_process(
        [*command, "sch", "export", "netlist", "--format", "spice", "-o", str(out), schematic.name],
        cwd=work,
        env=child_env(),
        timeout=SIM_TIMEOUT_S,
    )
    if proc.timed_out or proc.returncode != 0 or not out.is_file():
        raise CheckFailed(
            f"kicad-cli could not export the simulator netlist (exit code {proc.returncode}):\n"
            + ctx.clean(proc.tail())
        )
    return out


def parts(schematic: Path) -> dict[str, tuple[str, str]]:
    """``{reference: (value, part number)}`` of the parts of a schematic and its sub-sheets."""
    found: dict[str, tuple[str, str]] = {}
    waiting, read = [schematic], set()
    while waiting:
        path = waiting.pop()
        if path in read:
            continue
        read.add(path)
        try:
            tree = netlist.parse_sexpr(path.read_bytes().decode("utf-8"))
        except (OSError, UnicodeDecodeError, netlist.NetlistError) as exc:
            raise CheckFailed(f"{path.name} cannot be read as a schematic: {exc}") from exc
        for item in tree:
            if not isinstance(item, list) or not item or item[0] not in ("symbol", "sheet"):
                continue
            fields = {
                prop[1]: prop[2]
                for prop in item
                if isinstance(prop, list) and prop[0] == "property" and len(prop) > 2
            }
            if item[0] == "sheet":
                waiting.append((path.parent / fields.get("Sheetfile", "")).resolve())
            elif not fields.get("Reference", "#").startswith("#"):
                found[fields["Reference"]] = (fields.get("Value", ""), fields.get("MPN", ""))
    return found


def board_differences(testbench: dict, board: dict) -> tuple[list[str], str]:
    """How the parts of a testbench differ from those of its board, and what was compared."""
    shared = sorted(set(testbench) & set(board))
    found = []
    for ref in shared:
        for what, here, there in zip(
            ("value", "part number"), testbench[ref], board[ref], strict=True
        ):
            # A part number is compared where both state one.
            if here != there and (what == "value" or (here and there)):
                found.append(f"{ref}: {what} {here!r} in the testbench, {there!r} on the board")
    if not shared:
        found.append(
            "no part of the testbench stands on the board under the same reference: it is a "
            "testbench of another circuit"
        )

    def listed(refs: set) -> str:
        return ", ".join(sorted(refs)) or "none"

    return found, (
        f"same value and part number as on the board: {', '.join(shared)}; only in the testbench: "
        f"{listed(set(testbench) - set(board))}; only on the board: "
        f"{listed(set(board) - set(testbench))}"
    )


def check_board(ctx: Context, schematic: Path, named: object) -> str:
    """Hold a testbench against the board that its declaration names; returns the line for the report."""
    if isinstance(named, dict):
        return f"no board: {named['waived'].strip()}"
    path = (schematic.parent / named).resolve()
    if not path.is_file() or ctx.root.resolve() not in path.parents:
        raise CheckFailed(f"'board': there is no schematic {named} in the repository")
    if path == schematic.resolve():
        raise CheckFailed("'board' names the testbench itself")
    found, compared = board_differences(parts(schematic), parts(path))
    if found:
        raise CheckFailed(
            f"the testbench is not the circuit of {path.name}:\n"
            + "\n".join("    " + line for line in found)
        )
    return compared


def check(ctx: Context, schematic: Path) -> CaseResult:
    if not schematic.is_file():
        raise CheckFailed(
            f"{folderconfig.FILENAME} declares the testbench {schematic.name}, which does not exist"
        )
    try:
        basis = spec.load(ctx.root)
    except spec.SpecError as exc:
        raise CheckFailed(f"the design basis cannot be read: {exc}") from exc
    entry = declared(schematic.parent)[schematic.name]
    analyses, measures = parse(entry, basis)
    compared = check_board(ctx, schematic, entry["board"])
    ctx.tools.command("ngspice")  # blocked before any work when there is no simulator
    netlist_path = export_netlist(ctx, schematic)
    deck_path = netlist_path.with_name(schematic.stem + ".deck.cir")
    deck_path.write_text(
        deck(netlist_path.read_text(encoding="utf-8"), analyses, measures),
        encoding="utf-8",
        newline="\n",
    )
    output = simulate(ctx, deck_path)
    found, shown, data = [], [], {}
    for index, measure in enumerate(measures):
        value = measured(output, result_name(index))
        if value is None:
            found.append(
                f"{measure['id']} ({measure['requirement']}): ngspice gave no value for '{measure['meas']}'"
            )
            continue
        data[measure["id"]] = value
        low, high = measure.get("min"), measure.get("max")
        span = " to ".join(f"{limit:g}" for limit in (low, high) if limit is not None)
        bound = (
            f"at least {low:g}" if high is None else f"at most {high:g}" if low is None else span
        )
        if (low is not None and value < low) or (high is not None and value > high):
            found.append(
                f"{measure['id']} ({measure['requirement']}): measured {value:g}, limit {bound} (SI units)"
            )
        else:
            shown.append(f"{measure['id']} {value:g} within {bound} ({measure['requirement']})")
    if found:
        raise CheckFailed("\n".join(found), data=data)
    return CaseResult(
        f"{ctx.tools.version('ngspice')}: " + "; ".join(shown) + f"\n{compared}", data=data
    )


# --------------------------------------------------------------------------- #
# device cards
# --------------------------------------------------------------------------- #


def card_problems(name: str, text: str) -> list[str]:
    """What the head of a device card lacks: where it comes from, what kind of evidence, when it was read."""
    head = [line[1:].strip() for line in text.splitlines()[:20] if line.startswith("*")]
    stated = {
        key: line.split(":", 1)[1].strip()
        for line in head
        for key in PROVENANCE
        if line.lower().startswith(key + ":")
    }
    found = [
        f"{name}: its head does not state '* {key}: ...'"
        for key in PROVENANCE
        if not stated.get(key)
    ]
    if stated.get("evidence") and stated["evidence"] not in EVIDENCE:
        found.append(
            f"{name}: evidence must be one of {', '.join(EVIDENCE)}; found {stated['evidence']!r}"
        )
    if stated.get("read") and not spec.is_date(stated["read"]):
        found.append(f"{name}: 'read' must be the day the source was read, YYYY-MM-DD")
    return found


def check_models(ctx: Context) -> CaseResult:
    folder = ctx.root / MODELS_DIR
    cards = (
        sorted(p for p in folder.iterdir() if p.suffix.lower() in MODEL_SUFFIXES)
        if folder.is_dir()
        else []
    )
    found = []
    for card in cards:
        try:
            found += card_problems(card.name, card.read_bytes().decode("utf-8"))
        except UnicodeDecodeError as exc:
            found.append(f"{card.name}: not UTF-8 text (byte {exc.start})")
    if found:
        raise CheckFailed("\n".join(found), data=found)
    return CaseResult(
        f"{len(cards)} device cards in {MODELS_DIR}, each with source, evidence and date"
    )


def check_declarations(ctx: Context) -> CaseResult:
    """Every ``sim`` section under ``pcb/`` can be read."""
    count = 0
    for config in (
        sorted((ctx.root / "pcb").rglob(folderconfig.FILENAME))
        if (ctx.root / "pcb").is_dir()
        else []
    ):
        try:
            count += len(declared(config.parent))
        except CheckFailed as exc:
            raise CheckFailed(f"{ctx.rel(config)}: {exc}") from exc
    return CaseResult(f"{count} testbenches declared")


def collect(root: Path) -> list[Case]:
    cases = [
        Case("pcb", "pcb::models", check_models),
        Case("pcb", "pcb::sim-declarations", check_declarations),
    ]
    for schematic in testbenches(root):
        cases.append(
            Case(
                "pcb", f"{rel(root, schematic)}::sim", functools.partial(check, schematic=schematic)
            )
        )
    return cases


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m hwcheck.sim <ngspice library> <deck>")
    raise SystemExit(run_library(sys.argv[1], sys.argv[2]))
