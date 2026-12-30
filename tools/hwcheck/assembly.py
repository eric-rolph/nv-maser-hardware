"""assembly: placed parts do not run into each other, and stacks close.

An assembly is a folder ``cad/assemblies/<name>/`` with ``assembly.yaml``. It
draws nothing: it places parts that are drawn elsewhere, by reference to
their models, and declares what must hold between them.

``<assembly>::interference``
    The volume that two placed parts share is zero, for every declared pair
    (by default every pair). Two parts may touch.
``<assembly>::clearance:<id>``
    The smallest distance between two placed parts is at least the declared
    value.

A stack is a sum of thicknesses along one line: ``cad/**/*.stack.yaml``.

``<stack file>::stack:<id>``
    Every layer is thicker than zero, and the layers add up to the declared
    total within its tolerance. A thickness is read from the design basis by
    its key (times a ``factor``, for half a wire), or is a number that the
    parameter library of the unit wrote, with where it comes from.

The solids are those of the mesh checks: the render of a ``.scad`` model, the
generated mesh of a part of the kernel route. Volumes and distances are
computed by the Manifold library on those meshes; the tests of the harness
hold both against closed forms (overlapping boxes, two spheres).

Not proved: anything about a part that is not placed, about a pair that is
not declared, or about a layer whose number is wrong at its source. A curved
face is a faceted one here, so two round parts drawn line to line can share a
sliver of volume: draw the clearance that the fit really has.
"""

from __future__ import annotations

import dataclasses
import functools
import itertools
import math
import re
from pathlib import Path

import numpy as np
import yaml

from . import spec
from .core import Case, CaseResult, CheckFailed, Context, iter_files, rel

AREA = "cad"
ASSEMBLY_GLOB = "cad/assemblies/*/assembly.yaml"
STACK_GLOB = "cad/**/*stack.yaml"
# A shared volume up to this, in mm3, is the noise of the arithmetic, not material.
NOISE_MM3 = 1e-6
_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class AssemblyError(ValueError):
    """The file does not follow the format."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclasses.dataclass(frozen=True)
class Placed:
    id: str
    model: str  # repository-relative path of the model
    at: tuple[float, float, float]
    turn: tuple[float, float, float]  # degrees about x, then y, then z


@dataclasses.dataclass(frozen=True)
class Clearance:
    id: str
    between: tuple[str, str]
    min_mm: float
    why: str


@dataclasses.dataclass(frozen=True)
class Assembly:
    parts: tuple[Placed, ...]
    pairs: tuple[tuple[str, str], ...]
    clearances: tuple[Clearance, ...]


def assemblies(root: Path) -> list[Path]:
    return iter_files(root, ASSEMBLY_GLOB)


def stack_files(root: Path) -> list[Path]:
    return iter_files(root, STACK_GLOB)


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _triple(
    value: object, default: tuple[float, float, float]
) -> tuple[float, float, float] | None:
    if value is None:
        return default
    if isinstance(value, list) and len(value) == 3 and all(_number(v) for v in value):
        return (float(value[0]), float(value[1]), float(value[2]))
    return None


def _load_yaml(path: Path) -> dict:
    try:
        doc = spec.load_yaml_unique(path.read_bytes().decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise AssemblyError([f"not UTF-8 text (byte {exc.start})"]) from exc
    except yaml.YAMLError as exc:
        raise AssemblyError([f"not valid YAML: {exc}"]) from exc
    if not isinstance(doc, dict):
        raise AssemblyError(["the file must be a mapping"])
    return doc


def parse_assembly(path: Path) -> Assembly:
    """Read and validate ``assembly.yaml``; raises :class:`AssemblyError`."""
    doc = _load_yaml(path)
    problems: list[str] = []
    unknown = set(doc) - {"what", "parts", "interference", "clearances"}
    if unknown:
        problems.append(f"unknown keys {sorted(map(str, unknown))}")
    if not isinstance(doc.get("what"), str) or not doc["what"].strip():
        problems.append("'what' must say what the assembly is")
    parts: list[Placed] = []
    raw_parts = doc.get("parts")
    if not isinstance(raw_parts, list) or len(raw_parts) < 2:
        problems.append("'parts' must list at least two placed parts")
        raw_parts = []
    for index, entry in enumerate(raw_parts):
        where = f"parts[{index}]"
        if not isinstance(entry, dict) or set(entry) - {"id", "model", "at", "turn"}:
            problems.append(f"{where} may hold 'id', 'model', 'at' and 'turn'")
            continue
        ident, model = entry.get("id"), entry.get("model")
        if not isinstance(ident, str) or not _ID.match(ident):
            problems.append(f"{where}.id must be lower-case letters, digits and hyphens")
            continue
        if ident in {part.id for part in parts}:
            problems.append(f"{where}: the id {ident!r} is used twice")
            continue
        if not isinstance(model, str) or not model.startswith("cad/"):
            problems.append(f"{where} ({ident}): 'model' must be the path of a model under cad/")
            continue
        at = _triple(entry.get("at"), (0.0, 0.0, 0.0))
        turn = _triple(entry.get("turn"), (0.0, 0.0, 0.0))
        if at is None or turn is None:
            problems.append(
                f"{where} ({ident}): 'at' is [x, y, z] in mm, 'turn' is [x, y, z] in degrees"
            )
            continue
        parts.append(Placed(ident, model, at, turn))
    ids = [part.id for part in parts]
    pairs: list[tuple[str, str]] = []
    declared = doc.get("interference", "all")
    if declared == "all":
        pairs = list(itertools.combinations(ids, 2))
    elif isinstance(declared, list) and declared:
        for index, pair in enumerate(declared):
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or pair[0] == pair[1]
                or not all(name in ids for name in pair)
            ):
                problems.append(f"interference[{index}] must name two different placed parts")
            else:
                pairs.append((pair[0], pair[1]))
    else:
        problems.append("'interference' must be 'all' or a list of pairs [a, b]")
    clearances: list[Clearance] = []
    raw = doc.get("clearances", [])
    if not isinstance(raw, list):
        problems.append("'clearances' must be a list")
        raw = []
    for index, entry in enumerate(raw):
        where = f"clearances[{index}]"
        if not isinstance(entry, dict) or set(entry) - {"id", "between", "min_mm", "why"}:
            problems.append(f"{where} may hold 'id', 'between', 'min_mm' and 'why'")
            continue
        ident, between = entry.get("id"), entry.get("between")
        if not isinstance(ident, str) or not _ID.match(ident):
            problems.append(f"{where}.id must be lower-case letters, digits and hyphens")
            continue
        if ident in {c.id for c in clearances}:
            problems.append(f"{where}: the id {ident!r} is used twice")
            continue
        if (
            not isinstance(between, list)
            or len(between) != 2
            or between[0] == between[1]
            or not all(name in ids for name in between)
        ):
            problems.append(f"{where} ({ident}): 'between' must name two different placed parts")
            continue
        if not _number(entry.get("min_mm")) or entry["min_mm"] <= 0:
            problems.append(f"{where} ({ident}): 'min_mm' must be a positive number of millimetres")
            continue
        if not isinstance(entry.get("why"), str) or not entry["why"].strip():
            problems.append(f"{where} ({ident}): 'why' must say what the clearance is for")
            continue
        clearances.append(
            Clearance(ident, (between[0], between[1]), float(entry["min_mm"]), entry["why"].strip())
        )
    if problems:
        raise AssemblyError(problems)
    return Assembly(tuple(parts), tuple(pairs), tuple(clearances))


# --------------------------------------------------------------------------- #
# solids
# --------------------------------------------------------------------------- #


def rotation(turn: tuple[float, float, float]) -> np.ndarray:
    """The matrix that turns a part about x, then y, then z (degrees, fixed axes)."""
    rx, ry, rz = (math.radians(angle) for angle in turn)
    about_x = np.array(
        [[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]]
    )
    about_y = np.array(
        [[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]]
    )
    about_z = np.array(
        [[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]]
    )
    return about_z @ about_y @ about_x


def manifold_of(vertices: np.ndarray, faces: np.ndarray, label: str):
    """A Manifold solid from a closed triangle mesh; raises :class:`CheckFailed`."""
    import manifold3d

    # Version 3 reports a mesh that is not closed in the status, version 4 raises.
    try:
        solid = manifold3d.Manifold(
            manifold3d.Mesh64(
                vert_properties=np.ascontiguousarray(vertices, dtype=np.float64),
                tri_verts=np.ascontiguousarray(faces, dtype=np.uint64),
            )
        )
        why = None if solid.status() == manifold3d.Error.NoError else solid.status().name
    except Exception as exc:  # noqa: BLE001 - the library raises a type of its own
        why = str(exc)
    if why is None and solid.is_empty():
        why = "empty"
    if why is not None:
        raise CheckFailed(
            f"{label}: its mesh is not one closed solid ({why}), so it cannot be compared "
            "with its neighbours"
        )
    return solid


def shared_volume(one, other) -> float:
    """The volume, in mm3, that two solids share."""
    return float((one ^ other).volume())


def smallest_distance(one, other, reach: float) -> float:
    """The smallest distance between two solids, looked for up to ``reach`` mm.

    Zero when they touch or overlap; ``reach`` when they are further apart.
    """
    return float(one.min_gap(other, reach))


def _placed_solids(ctx: Context, path: Path) -> tuple[Assembly, dict[str, object]]:
    from . import cad  # local import: cad imports this module

    def build():
        try:
            declared = parse_assembly(path)
        except AssemblyError as exc:
            raise CheckFailed("\n".join(exc.problems)) from exc
        known = {ctx.rel(model): model for model in cad.models(ctx.root)}
        missing = [
            f"{part.id}: no model {part.model}"
            for part in declared.parts
            if part.model not in known
        ]
        if missing:
            raise CheckFailed("\n".join(missing))
        solids = {}
        for part in declared.parts:
            mesh, _ = cad.analysis(ctx, known[part.model])
            vertices = np.asarray(mesh.vertices, dtype=np.float64) @ rotation(part.turn).T
            vertices = vertices + np.asarray(part.at, dtype=np.float64)
            solids[part.id] = manifold_of(
                vertices, np.asarray(mesh.faces), f"{part.id} ({part.model})"
            )
        return declared, solids

    return ctx.memo(("assembly", path), build)


def check_interference(ctx: Context, path: Path) -> CaseResult:
    declared, solids = _placed_solids(ctx, path)
    found, worst = [], 0.0
    for first, second in declared.pairs:
        volume = shared_volume(solids[first], solids[second])
        worst = max(worst, volume)
        if volume > NOISE_MM3:
            found.append(f"{first} and {second} share {volume:.4f} mm3")
    if found:
        raise CheckFailed(
            f"{len(found)} of {len(declared.pairs)} pairs interfere:\n"
            + "\n".join("    " + line for line in found),
            data=found,
        )
    return CaseResult(
        f"{len(declared.parts)} parts, {len(declared.pairs)} pairs, 0 mm3 shared "
        f"(largest {worst:.1e} mm3)"
    )


def check_clearance(ctx: Context, path: Path, ident: str) -> CaseResult:
    declared, solids = _placed_solids(ctx, path)
    wanted = next(c for c in declared.clearances if c.id == ident)
    first, second = wanted.between
    reach = 2.0 * wanted.min_mm + 1.0
    gap = smallest_distance(solids[first], solids[second], reach)
    if gap + 1e-9 < wanted.min_mm:
        raise CheckFailed(
            f"{first} and {second} are {gap:.3f} mm apart at their nearest, at least "
            f"{wanted.min_mm:g} mm required ({wanted.why})"
        )
    shown = f"{gap:.3f} mm" if gap < reach else f"more than {reach:g} mm"
    return CaseResult(
        f"{first} and {second}: {shown} apart, at least {wanted.min_mm:g} mm required ({wanted.why})"
    )


# --------------------------------------------------------------------------- #
# stacks
# --------------------------------------------------------------------------- #


@dataclasses.dataclass(frozen=True)
class Layer:
    id: str
    mm: float
    source: str  # where the number comes from, for the report


@dataclasses.dataclass(frozen=True)
class Stack:
    id: str
    what: str
    total_mm: float
    total_source: str
    tolerance_mm: float
    layers: tuple[Layer, ...]

    @property
    def sum_mm(self) -> float:
        return math.fsum(layer.mm for layer in self.layers)


def _length(node: object, basis, where: str, problems: list[str]) -> tuple[float, str] | None:
    """A length in mm from ``{basis: <key>}``, ``{mm, source}`` or both."""
    if not isinstance(node, dict):
        problems.append(
            f"{where} must be a mapping with 'basis' (a key of the design basis) or 'mm' and 'source'"
        )
        return None
    key, typed, source = node.get("basis"), node.get("mm"), node.get("source")
    factor = node.get("factor", 1.0)
    if not _number(factor) or factor <= 0 or (key is None and "factor" in node):
        problems.append(f"{where}: 'factor' must be a positive number, beside 'basis'")
        return None
    from_basis = None
    if key is not None:
        if not isinstance(key, str) or key not in basis or not _number(basis[key]):
            problems.append(f"{where}: the design basis has no number under the key {key!r}")
            return None
        if spec.unit_of_key(key) != "m":
            problems.append(f"{where}: the key {key} is not a length (its name does not end in _m)")
            return None
        from_basis = float(basis[key]) * 1000.0 * float(factor)
    if typed is not None and not _number(typed):
        problems.append(f"{where}.mm must be a number of millimetres")
        return None
    if from_basis is None and typed is None:
        problems.append(f"{where} needs 'basis' (a key of the design basis) or 'mm' with 'source'")
        return None
    if from_basis is None:
        if not isinstance(source, str) or not source.strip():
            problems.append(
                f"{where}: a typed thickness needs 'source', where the number comes from "
                "(the parameter of the generator that wrote it)"
            )
            return None
        return float(typed), source.strip()
    if typed is not None and abs(float(typed) - from_basis) > 1e-9 * max(1.0, abs(from_basis)):
        problems.append(
            f"{where}: {typed:g} mm is written, the design basis has {from_basis:g} mm under {key}"
        )
        return None
    return from_basis, f"basis {key}" + (f" x {factor:g}" if factor != 1.0 else "")


def parse_stacks(path: Path, basis) -> list[Stack]:
    """Read and validate a stack file; raises :class:`AssemblyError`."""
    doc = _load_yaml(path)
    problems: list[str] = []
    if set(doc) - {"stacks"} or not isinstance(doc.get("stacks"), list) or not doc["stacks"]:
        raise AssemblyError(["the file must hold 'stacks', a list with at least one stack"])
    stacks: list[Stack] = []
    for index, entry in enumerate(doc["stacks"]):
        where = f"stacks[{index}]"
        if not isinstance(entry, dict):
            problems.append(f"{where} must be a mapping")
            continue
        ident = entry.get("id")
        if not isinstance(ident, str) or not _ID.match(ident):
            problems.append(f"{where}.id must be lower-case letters, digits and hyphens")
            continue
        where = f"{where} ({ident})"
        if ident in {stack.id for stack in stacks}:
            problems.append(f"{where}: the id is used twice")
            continue
        before = len(problems)
        unknown = set(entry) - {"id", "what", "total", "tolerance_mm", "layers"}
        if unknown:
            problems.append(f"{where}: unknown keys {sorted(map(str, unknown))}")
        if not isinstance(entry.get("what"), str) or not entry["what"].strip():
            problems.append(f"{where}: 'what' must say from where to where the stack runs")
        if not _number(entry.get("tolerance_mm")) or entry["tolerance_mm"] < 0:
            problems.append(
                f"{where}: 'tolerance_mm' must be a number of millimetres, zero or more"
            )
        total = _length(entry.get("total"), basis, f"{where}.total", problems)
        layers: list[Layer] = []
        raw = entry.get("layers")
        if not isinstance(raw, list) or len(raw) < 2:
            problems.append(f"{where}: 'layers' must list at least two layers")
            raw = []
        for number, layer in enumerate(raw):
            label = f"{where}.layers[{number}]"
            name = layer.get("id") if isinstance(layer, dict) else None
            if not isinstance(name, str) or not _ID.match(name):
                problems.append(f"{label}.id must be lower-case letters, digits and hyphens")
                continue
            if name in {item.id for item in layers}:
                problems.append(f"{label}: the id {name!r} is used twice")
                continue
            if set(layer) - {"id", "basis", "factor", "mm", "source"}:
                problems.append(
                    f"{label} ({name}) may hold 'id', 'basis', 'factor', 'mm' and 'source'"
                )
                continue
            length = _length(layer, basis, f"{label} ({name})", problems)
            if length is not None:
                layers.append(Layer(name, *length))
        if len(problems) == before and total is not None:
            stacks.append(
                Stack(
                    id=ident,
                    what=entry["what"].strip(),
                    total_mm=total[0],
                    total_source=total[1],
                    tolerance_mm=float(entry["tolerance_mm"]),
                    layers=tuple(layers),
                )
            )
    if problems:
        raise AssemblyError(problems)
    return stacks


def stack_problems(stack: Stack) -> list[str]:
    """What keeps a stack from closing."""
    found = [
        f"layer {layer.id} is {layer.mm:g} mm thick ({layer.source}): every layer must be thicker than 0"
        for layer in stack.layers
        if layer.mm <= 0
    ]
    off = stack.sum_mm - stack.total_mm
    if abs(off) > stack.tolerance_mm + 1e-9:
        found.append(
            f"the {len(stack.layers)} layers add up to {stack.sum_mm:.3f} mm, the total is "
            f"{stack.total_mm:.3f} mm ({stack.total_source}): {off:+.3f} mm, allowed "
            f"+-{stack.tolerance_mm:g} mm"
        )
    return found


def _stacks(ctx: Context, path: Path) -> list[Stack]:
    def build():
        try:
            basis = spec.load(ctx.root)
        except spec.SpecError as exc:
            raise CheckFailed(f"the design basis cannot be read: {exc}") from exc
        try:
            return parse_stacks(path, basis)
        except AssemblyError as exc:
            raise CheckFailed("\n".join(exc.problems)) from exc

    return ctx.memo(("stacks", path), build)


def check_stack(ctx: Context, path: Path, ident: str | None) -> CaseResult:
    stacks = _stacks(ctx, path)
    if ident is None:  # the file could not be read when the cases were collected
        return CaseResult(f"{len(stacks)} stacks")
    stack = next(s for s in stacks if s.id == ident)
    found = stack_problems(stack)
    if found:
        rows = "\n".join(
            f"    {layer.id}: {layer.mm:.3f} mm ({layer.source})" for layer in stack.layers
        )
        raise CheckFailed(
            f"{stack.what}:\n" + "\n".join("    " + line for line in found) + "\n" + rows
        )
    return CaseResult(
        f"{stack.what}: {len(stack.layers)} layers add up to {stack.sum_mm:.3f} mm, total "
        f"{stack.total_mm:.3f} mm ({stack.total_source}), allowed +-{stack.tolerance_mm:g} mm"
    )


# --------------------------------------------------------------------------- #
# collection
# --------------------------------------------------------------------------- #


def collect(root: Path) -> list[Case]:
    cases: list[Case] = []
    for path in assemblies(root):
        ident = rel(root, path)
        cases.append(
            Case(AREA, f"{ident}::interference", functools.partial(check_interference, path=path))
        )
        try:
            declared = parse_assembly(path)
        except AssemblyError:
            continue  # reported by the ::interference case
        for clearance in declared.clearances:
            cases.append(
                Case(
                    AREA,
                    f"{ident}::clearance:{clearance.id}",
                    functools.partial(check_clearance, path=path, ident=clearance.id),
                )
            )
    for path in stack_files(root):
        ident = rel(root, path)
        try:
            names = [stack.id for stack in parse_stacks(path, spec.load(root))]
        except (AssemblyError, spec.SpecError):
            # One case that reports why the file cannot be read.
            cases.append(
                Case(AREA, f"{ident}::stack", functools.partial(check_stack, path=path, ident=None))
            )
            continue
        for name in names:
            cases.append(
                Case(
                    AREA,
                    f"{ident}::stack:{name}",
                    functools.partial(check_stack, path=path, ident=name),
                )
            )
    return cases
