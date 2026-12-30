"""fab: a board has a complete fabrication set, exported from it as it is now.

The set of a board lies in ``fab/`` beside the board file: one Gerber file
per layer, the drill files, the position file and the parts list, all
exported by ``kicad-cli``, and ``MANIFEST.json``, which records the SHA-256
of the board file, of the schematic and of every exported file. The set is
written by ``python -m hwcheck regen`` and never by hand.

The case ``<board>::fab`` fails when

* there is no set, or a file of it is missing or was changed after the export;
* a layer of the board has no Gerber file: every copper layer, both solder
  masks and the outline are required;
* there is no drill file, no position file or no parts list;
* the outline of the board is not closed;
* a footprint of the board has no line in the parts list; and, where the
  ``hwcheck.yaml`` of the board names the parts list of its unit (``bom:
  file:``), a part number of the board is not on that list, or not often
  enough, or a part of the board has no part number;
* the set is older than the board: the board file, the schematic or the
  project file (which holds the net classes that the filled zones keep to) is
  no longer the one the set was exported from.

The case reads files only and needs no program. The exports carry no date
and no program version, so that the same board gives the same set again.

Not proved: that a manufacturer accepts the set, and that the parts list
names parts that can be bought (that is the business of the parts lists
under ``bom/``).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import shutil
from pathlib import Path

from . import folderconfig, netlist
from .core import CaseResult, CheckFailed, Context, child_env, run_process

FOLDER = "fab"
MANIFEST = "MANIFEST.json"
EXPORT_TIMEOUT_S = 600.0
# Layers that are exported when the board has them; the first three kinds are required.
_OPTIONAL = ("F.Paste", "B.Paste", "F.SilkS", "B.SilkS")
_REQUIRED = ("F.Mask", "B.Mask", "Edge.Cuts")
# How kicad-cli spells a layer in the name of its Gerber file.
_FILE_WORD = {"F.SilkS": "F_Silkscreen", "B.SilkS": "B_Silkscreen"}
# Lines that differ from run to run or from one KiCad version to the next.
_VOLATILE = re.compile(
    r"^(%TF\.CreationDate|%TF\.GenerationSoftware|G04 Created by KiCad|; DRILL file KiCad"
    r"|; #@! TF\.CreationDate|; #@! TF\.GenerationSoftware)"
)
_COPY_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*-backups", "*.kicad_prl", FOLDER)


def sha256_text(data: bytes) -> str:
    """The SHA-256 of a text file, whatever line endings its checkout has."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _children(node: list, name: str) -> list[list]:
    return [child for child in node if isinstance(child, list) and child and child[0] == name]


def read_board(path: Path) -> list:
    try:
        return netlist.parse_sexpr(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, netlist.NetlistError) as exc:
        raise CheckFailed(f"{path.name} cannot be read as a KiCad board: {exc}") from exc


def copper_layers(board: list) -> list[str]:
    """The copper layers that the board file declares, front to back."""
    layers = _children(board, "layers")
    return [entry[1] for entry in (layers[0][1:] if layers else []) if entry[1].endswith(".Cu")]


def declared_layers(board: list) -> list[str]:
    layers = _children(board, "layers")
    return [entry[1] for entry in (layers[0][1:] if layers else [])]


def footprint_refs(board: list) -> list[str]:
    """The references of the footprints that are parts: not marked as off the parts list."""
    refs = []
    for footprint in _children(board, "footprint"):
        attributes = [word for attr in _children(footprint, "attr") for word in attr[1:]]
        if "exclude_from_bom" in attributes or "board_only" in attributes:
            continue
        for prop in _children(footprint, "property"):
            if prop[1] == "Reference" and not prop[2].startswith("#"):
                refs.append(prop[2])
    return sorted(refs)


def outline_problems(board: list) -> list[str]:
    """Why the outline on Edge.Cuts is not a set of closed loops (empty: it is)."""

    def on_edge(item: list) -> bool:
        return any(layer[1] == "Edge.Cuts" for layer in _children(item, "layer"))

    def point(item: list, name: str) -> tuple[int, int]:
        x, y = _children(item, name)[0][1:3]
        return (round(float(x) * 1e4), round(float(y) * 1e4))

    ends: dict[tuple[int, int], int] = {}
    closed = 0
    for footprint in _children(board, "footprint"):
        if any(on_edge(item) for item in footprint if isinstance(item, list)):
            return [
                "a footprint draws on Edge.Cuts: the outline is read from the board alone, draw it there"
            ]
    for item in board:
        if not isinstance(item, list) or not on_edge(item):
            continue
        if item[0] in ("gr_circle", "gr_poly"):
            closed += 1
        elif item[0] == "gr_rect":
            closed += 1
        elif item[0] in ("gr_line", "gr_arc"):
            for name in ("start", "end"):
                ends[point(item, name)] = ends.get(point(item, name), 0) + 1
    if not ends and not closed:
        return ["the board has no outline on Edge.Cuts"]
    loose = sorted(place for place, count in ends.items() if count % 2)
    if loose:
        shown = ", ".join(f"({x / 1e4:g}, {y / 1e4:g})" for x, y in loose[:6])
        return [
            f"the outline is open: {len(loose)} end(s) of a line on Edge.Cuts meet no other line, at {shown}"
        ]
    return []


def required_layers(board: list) -> list[str]:
    return [*copper_layers(board), *_REQUIRED]


def exported_layers(board: list) -> list[str]:
    declared = declared_layers(board)
    return [
        *copper_layers(board),
        *(layer for layer in (*_OPTIONAL, *_REQUIRED) if layer in declared),
    ]


def gerber_name(board: Path, layer: str, present: list[str]) -> str | None:
    """The file that kicad-cli wrote for a layer, among ``present``."""
    stem = f"{board.stem}-{_FILE_WORD.get(layer, layer.replace('.', '_'))}."
    found = [name for name in present if name.startswith(stem) and not name.endswith(".gbrjob")]
    return found[0] if len(found) == 1 else None


def normalised(data: bytes) -> bytes:
    """An export without the lines that hold a date or a program version, with LF endings."""
    lines = data.replace(b"\r\n", b"\n").decode("utf-8", errors="replace").split("\n")
    return "\n".join(line for line in lines if not _VOLATILE.match(line)).encode("utf-8")


def _project_hash(board: Path) -> str:
    project = board.with_suffix(".kicad_pro")
    return sha256_text(project.read_bytes()) if project.is_file() else ""


def export(ctx: Context, board: Path) -> dict[str, bytes]:
    """Export the fabrication set of a board with kicad-cli: ``{file name: bytes}``, manifest included."""
    command = ctx.tools.command("kicad-cli")
    schematic = board.with_suffix(".kicad_sch")
    if not schematic.is_file():
        raise CheckFailed(
            f"no schematic {schematic.name} beside the board: the parts list of the fabrication "
            "set is exported from it"
        )
    tree = read_board(board)
    work = ctx.scratch("fab", ctx.rel(board.parent).replace("/", "__"))
    shutil.rmtree(work)
    shutil.copytree(board.parent, work, ignore=_COPY_IGNORE)
    out = work / FOLDER
    out.mkdir()
    layers = exported_layers(tree)
    runs = [
        [
            "pcb",
            "export",
            "gerbers",
            "--check-zones",
            "--layers",
            ",".join(layers),
            "-o",
            str(out) + "/",
            board.name,
        ],
        ["pcb", "export", "drill", "--excellon-separate-th", "-o", str(out) + "/", board.name],
        [
            "pcb",
            "export",
            "pos",
            "--format",
            "csv",
            "--units",
            "mm",
            "-o",
            str(out / f"{board.stem}-pos.csv"),
            board.name,
        ],
        [
            "sch",
            "export",
            "bom",
            "--fields",
            "Reference,Value,Footprint,MPN,${QUANTITY}",
            "--labels",
            "Refs,Value,Footprint,MPN,Qty",
            "--group-by",
            "Value,Footprint,MPN",
            "--ref-range-delimiter",
            "",
            "-o",
            str(out / f"{board.stem}-bom.csv"),
            schematic.name,
        ],
    ]
    for arguments in runs:
        proc = run_process(
            [*command, *arguments], cwd=work, env=child_env(), timeout=EXPORT_TIMEOUT_S
        )
        if proc.timed_out or proc.returncode != 0:
            raise CheckFailed(
                f"kicad-cli {' '.join(arguments[:3])} failed (exit code {proc.returncode}):\n"
                + ctx.clean(proc.tail())
            )
    present = sorted(
        path.name for path in out.iterdir() if path.is_file() and path.suffix != ".gbrjob"
    )
    files = {name: normalised((out / name).read_bytes()) for name in present}
    by_layer = {layer: gerber_name(board, layer, present) for layer in layers}
    manifest = {
        "board": board.name,
        "board_sha256": sha256_text(board.read_bytes()),
        "schematic": schematic.name,
        "schematic_sha256": sha256_text(schematic.read_bytes()),
        "project_sha256": _project_hash(board),
        "layers": {layer: name for layer, name in by_layer.items() if name},
        "drill": [name for name in present if name.endswith(".drl")],
        "position": f"{board.stem}-pos.csv",
        "parts_list": f"{board.stem}-bom.csv",
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    }
    files[MANIFEST] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    return files


def write(ctx: Context, board: Path) -> list[str]:
    """Export the set into ``fab/`` beside the board; returns the names that changed."""
    files = export(ctx, board)
    folder = board.parent / FOLDER
    folder.mkdir(exist_ok=True)
    changed = []
    for name in sorted({*files, *(p.name for p in folder.iterdir() if p.is_file())}):
        path = folder / name
        if name not in files:
            path.unlink()
            changed.append(name)
        elif not path.is_file() or path.read_bytes().replace(b"\r\n", b"\n") != files[name]:
            path.write_bytes(files[name])
            changed.append(name)
    return changed


def parts_list_refs(data: bytes) -> set[str]:
    rows = csv.DictReader(io.StringIO(data.decode("utf-8", errors="replace")))
    return {
        ref.strip() for row in rows for ref in (row.get("Refs") or "").split(",") if ref.strip()
    }


def unit_list_problems(root: Path, board: Path, exported: bytes) -> list[str]:
    """Part numbers of the exported parts list that the parts list of the unit does not buy."""
    from . import bom  # local import: bom imports pcb, which imports this module

    section = folderconfig.load(board.parent).get("bom")
    if not isinstance(section, dict) or not isinstance(section.get("file"), str):
        return []
    path = root / section["file"]
    if not path.is_file():
        return [f"{section['file']}: no such parts list ({folderconfig.FILENAME}: bom.file)"]
    unit_list = bom.read(path)
    needed: dict[str, int] = {}
    found = []
    for row in csv.DictReader(io.StringIO(exported.decode("utf-8", errors="replace"))):
        refs = [ref.strip() for ref in (row.get("Refs") or "").split(",") if ref.strip()]
        number = (row.get("MPN") or "").strip()
        if not number:
            found.append(
                f"no part number (field MPN) for {', '.join(refs)}: the part cannot be tied to {section['file']}"
            )
            continue
        needed[number] = needed.get(number, 0) + len(refs)
    for number, count in sorted(needed.items()):
        lines = unit_list.with_mpn(number)
        bought = sum(float(line.cells.get("Qty", "0").strip() or 0) for line in lines)
        if not lines:
            found.append(f"the board places {count} x {number}, which is not on {section['file']}")
        elif bought < count:
            found.append(f"the board places {count} x {number}, {section['file']} buys {bought:g}")
    return found


def problems(board: Path, root: Path | None = None) -> tuple[list[str], dict]:
    """What is wrong with the committed fabrication set of ``board``, and its manifest."""
    folder = board.parent / FOLDER
    path = folder / MANIFEST
    if not path.is_file():
        return [
            f"no fabrication set: {FOLDER}/{MANIFEST} is missing. Export the set with "
            "python -m hwcheck regen --all and commit it"
        ], {}
    try:
        manifest = json.loads(path.read_bytes().decode("utf-8"))
        layers, drill, recorded = manifest["layers"], manifest["drill"], manifest["files"]
        position, parts_list = manifest["position"], manifest["parts_list"]
        board_hash, schematic_hash = manifest["board_sha256"], manifest["schematic_sha256"]
        project_hash = manifest["project_sha256"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return [
            f"{FOLDER}/{MANIFEST} cannot be read ({type(exc).__name__}: {exc}): export the set again"
        ], {}
    tree = read_board(board)
    found = []
    for layer in required_layers(tree):
        if not layers.get(layer):
            found.append(f"missing layer: {layer} of the board has no Gerber file in the set")
    if not drill:
        found.append("no drill file in the set")
    for role, name in (("position file", position), ("parts list", parts_list)):
        if not name:
            found.append(f"no {role} in the set")
    listed = [*layers.values(), *drill, position, parts_list]
    for name in sorted({name for name in listed if name}):
        if not (folder / name).is_file():
            found.append(f"{FOLDER}/{name} is missing")
        elif name not in recorded:
            found.append(f"{FOLDER}/{name} is not recorded in the manifest")
        elif (
            hashlib.sha256((folder / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            != recorded[name]
        ):
            found.append(f"{FOLDER}/{name} was changed after the export")
    stray = sorted(
        p.name
        for p in folder.iterdir()
        if p.is_file() and p.name != MANIFEST and p.name not in recorded
    )
    if stray:
        found.append(f"not part of the exported set: {', '.join(stray)}")
    found += outline_problems(tree)
    if sha256_text(board.read_bytes()) != board_hash:
        found.append(
            f"the set is older than the board: {board.name} has changed since the export. "
            "Export it again (python -m hwcheck regen --all)"
        )
    schematic = board.with_suffix(".kicad_sch")
    if not schematic.is_file():
        found.append(f"no schematic {schematic.name} beside the board")
    elif sha256_text(schematic.read_bytes()) != schematic_hash:
        found.append(
            f"the set is older than the schematic: {schematic.name} has changed since the export"
        )
    if _project_hash(board) != project_hash:
        found.append(
            f"the set is older than the project file: {board.stem}.kicad_pro has changed since "
            "the export, and with it perhaps the filled zones"
        )
    if parts_list and (folder / parts_list).is_file():
        bought = parts_list_refs((folder / parts_list).read_bytes())
        without = [ref for ref in footprint_refs(tree) if ref not in bought]
        if without:
            found.append(
                f"footprints without a line in the parts list {parts_list}: {', '.join(without)}"
            )
        if root is not None:
            found += unit_list_problems(root, board, (folder / parts_list).read_bytes())
    return found, manifest


def check(ctx: Context, board: Path) -> CaseResult:
    found, manifest = problems(board, ctx.root)
    if found:
        raise CheckFailed("\n".join(found), data=found)
    return CaseResult(
        f"{len(manifest['layers'])} Gerber layers ({', '.join(manifest['layers'])}), "
        f"{len(manifest['drill'])} drill files, position file, parts list for "
        f"{len(footprint_refs(read_board(board)))} footprints; exported from the board as it is now",
        data=manifest,
    )
