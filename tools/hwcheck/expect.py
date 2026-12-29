"""Expectation files: what a rendered model must be.

Every ``<model>.scad`` has a ``<model>.expect.yaml`` beside it. The file
states the material, how the part is made and to what tolerance, and what the
rendered solid has to satisfy; the format is described in
docs/VERIFICATION.md. Lengths are millimetres.

``process`` is one of a closed list and ``tolerance_mm`` is the general
tolerance the drawing asks of that process. Both are required, and the rules
of the process (:mod:`hwcheck.rules`) are applied to them, to the declared
smallest wall and feature and to every wall line.

``critical`` lists the dimensions that the drawing of the part must show with
a tolerance of their own, a datum and the way they are inspected
(:mod:`hwcheck.drawing`). No tolerance band may be narrower than the process
holds.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import Any

import yaml

from . import rules

SUFFIX = ".expect.yaml"
# How closely the rendered solid must match the declared sizes.
DEFAULT_RENDER_TOLERANCE_MM = 0.01
DEFAULT_RENDER_TIMEOUT_S = 300.0

_TOP_KEYS = {
    "material",
    "density_g_cm3",
    "process",
    "tolerance_mm",
    "min_wall_mm",
    "min_feature_mm",
    "outputs",
    "render_tolerance_mm",
    "render_timeout_s",
    "critical",
    "expect",
    "bom",
    "notes",
}
_REQUIRED_EXPECT = ("watertight", "bodies", "enclosed_voids", "bounding_box_mm", "mass_g")
_OPTIONAL_EXPECT = ("volume_cm3", "fits_within_mm", "clear_paths", "walls")
_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class ExpectationError(ValueError):
    """The expectation file is missing or does not follow the format."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclasses.dataclass(frozen=True)
class ClearPath:
    id: str
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    radius_mm: float
    why: str


@dataclasses.dataclass(frozen=True)
class Wall:
    id: str
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    min_mm: float
    why: str


@dataclasses.dataclass(frozen=True)
class FitsWithin:
    size: tuple[float, float, float]
    of: str


@dataclasses.dataclass(frozen=True)
class Critical:
    """A dimension that the drawing shows with its own tolerance.

    The limits are deviations from the nominal size: ``lower_mm`` is zero or
    negative for a symmetric or a minus tolerance, and both are positive for
    a fit that lies wholly above the nominal size.
    """

    id: str
    what: str
    nominal_mm: float
    lower_mm: float
    upper_mm: float
    datum: str
    method: str


@dataclasses.dataclass(frozen=True)
class BomLink:
    file: str
    mpn: str
    min_qty: float
    names: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class Expectation:
    material: str
    density_g_cm3: float
    process: str
    # The general tolerance (+-) that the drawing asks of its process.
    tolerance_mm: float
    # Smallest wall and feature of the part as designed (None for a bought part).
    min_wall_mm: float | None
    min_feature_mm: float | None
    # The outputs that must lie beside the model (keys of rules.OUTPUTS).
    outputs: tuple[str, ...]
    # How closely the rendered solid must match the declared sizes.
    render_tolerance_mm: float
    render_timeout_s: float
    watertight: bool
    bodies: int
    enclosed_voids: int
    bounding_box_mm: tuple[float, float, float]
    mass_g: tuple[float, float]
    volume_cm3: tuple[float, float] | None
    fits_within_mm: FitsWithin | None
    clear_paths: tuple[ClearPath, ...]
    walls: tuple[Wall, ...]
    # None: no 'bom' key at all. A string: the reason the model is waived.
    bom: tuple[BomLink, ...] | str | None
    # The dimensions the drawing must show with a tolerance of their own.
    critical: tuple[Critical, ...] = ()

    def declared_checks(self) -> list[str]:
        """The names of the mesh checks this file asks for, in a fixed order."""
        names = list(_REQUIRED_EXPECT)
        if self.volume_cm3 is not None:
            names.append("volume_cm3")
        if self.fits_within_mm is not None:
            names.append("fits_within_mm")
        names.extend(f"clear_path:{p.id}" for p in self.clear_paths)
        names.extend(f"wall:{w.id}" for w in self.walls)
        return names


def path_for(model: Path) -> Path:
    return model.with_name(model.stem + SUFFIX)


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _triple(value: Any) -> tuple[float, float, float] | None:
    if isinstance(value, list) and len(value) == 3 and all(_number(v) for v in value):
        return (float(value[0]), float(value[1]), float(value[2]))
    return None


def _range(value: Any) -> tuple[float, float] | None:
    if isinstance(value, list) and len(value) == 2 and all(_number(v) for v in value):
        low, high = float(value[0]), float(value[1])
        if low <= high:
            return (low, high)
    return None


def _segments(kind: str, raw: Any, extra_key: str, problems: list[str]) -> list[dict]:
    """Validate a list of probe lines (clear paths or walls)."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        problems.append(f"expect.{kind} must be a list")
        return []
    items, seen = [], set()
    for index, entry in enumerate(raw):
        where = f"expect.{kind}[{index}]"
        if not isinstance(entry, dict):
            problems.append(f"{where} must be a mapping")
            continue
        ident = entry.get("id")
        if not isinstance(ident, str) or not _ID_PATTERN.match(ident):
            problems.append(f"{where}.id must be lower-case letters, digits and hyphens")
            continue
        if ident in seen:
            problems.append(f"{where}.id {ident!r} is used twice")
            continue
        seen.add(ident)
        start, end = _triple(entry.get("from")), _triple(entry.get("to"))
        if start is None or end is None or start == end:
            problems.append(f"{where}: 'from' and 'to' must be two different [x, y, z] points")
            continue
        why = entry.get("why")
        if not isinstance(why, str) or not why.strip():
            problems.append(f"{where}.why must say what the line stands for")
            continue
        extra = entry.get(extra_key, 0.0 if extra_key == "radius_mm" else None)
        if not _number(extra) or extra < 0:
            problems.append(f"{where}.{extra_key} must be a number of millimetres")
            continue
        unknown = set(entry) - {"id", "from", "to", "why", extra_key}
        if unknown:
            problems.append(f"{where}: unknown keys {sorted(unknown)}")
            continue
        items.append(
            {"id": ident, "start": start, "end": end, "why": why.strip(), extra_key: float(extra)}
        )
    return items


def _critical(raw: Any, process: str | None, problems: list[str]) -> list[Critical]:
    """Validate the list of critical dimensions."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        problems.append("'critical' must be a list of dimensions")
        return []
    rule = rules.PROCESSES[process] if process is not None else None
    items: list[Critical] = []
    seen: set[str] = set()
    for index, entry in enumerate(raw):
        where = f"critical[{index}]"
        if not isinstance(entry, dict):
            problems.append(f"{where} must be a mapping")
            continue
        ident = entry.get("id")
        if not isinstance(ident, str) or not _ID_PATTERN.match(ident):
            problems.append(f"{where}.id must be lower-case letters, digits and hyphens")
            continue
        where = f"{where} ({ident})"
        if ident in seen:
            problems.append(f"{where}: the id is used twice")
            continue
        seen.add(ident)
        unknown = set(entry) - {"id", "what", "nominal_mm", "tolerance_mm", "datum", "method"}
        if unknown:
            problems.append(f"{where}: unknown keys {sorted(unknown)}")
            continue
        texts = {key: entry.get(key) for key in ("what", "datum", "method")}
        if not all(isinstance(value, str) and value.strip() for value in texts.values()):
            problems.append(
                f"{where} needs 'what' (what is measured), 'datum' (the face or axis it is "
                "measured from) and 'method' (how it is inspected)"
            )
            continue
        nominal = entry.get("nominal_mm")
        if not _number(nominal) or nominal <= 0:
            problems.append(f"{where}.nominal_mm must be a positive number of millimetres")
            continue
        tolerance = entry.get("tolerance_mm")
        if _number(tolerance) and tolerance > 0:
            lower, upper = -float(tolerance), float(tolerance)
        elif (
            isinstance(tolerance, list)
            and len(tolerance) == 2
            and all(_number(value) for value in tolerance)
            and tolerance[0] < tolerance[1]
        ):
            lower, upper = float(tolerance[0]), float(tolerance[1])
        else:
            problems.append(
                f"{where}.tolerance_mm must be a positive number (plus and minus) or "
                "[lower, upper] deviations with lower < upper"
            )
            continue
        if (
            rule is not None
            and rule.made
            and (upper - lower) / 2.0 < rule.tolerance.value_mm - 1e-12
        ):
            problems.append(
                f"{where}: a tolerance band of {upper - lower:g} mm is narrower than {process} "
                f"holds (+-{rule.tolerance.value_mm:g} mm): {rule.tolerance.source}"
            )
            continue
        items.append(
            Critical(
                id=ident,
                what=texts["what"].strip(),
                nominal_mm=float(nominal),
                lower_mm=lower,
                upper_mm=upper,
                datum=texts["datum"].strip(),
                method=texts["method"].strip(),
            )
        )
    return items


def parse(text: str) -> Expectation:
    """Parse and validate the text of an expectation file."""
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ExpectationError([f"not valid YAML: {exc}"]) from exc
    if not isinstance(doc, dict):
        raise ExpectationError(["the file must be a mapping"])
    problems: list[str] = []
    unknown = set(doc) - _TOP_KEYS
    if unknown:
        problems.append(f"unknown keys {sorted(unknown)}")

    material = doc.get("material")
    if not isinstance(material, str) or not material.strip():
        problems.append("'material' must name the material")
    density = doc.get("density_g_cm3")
    if not _number(density) or density <= 0:
        problems.append("'density_g_cm3' must be a positive number")
    process = doc.get("process")
    if "process" not in doc:
        problems.append(f"'process' is required: one of {rules.names()}")
        process = None
    elif not isinstance(process, str) or process not in rules.PROCESSES:
        problems.append(f"'process' must be one of {rules.names()}")
        process = None
    tolerance = doc.get("tolerance_mm")
    if "tolerance_mm" not in doc:
        problems.append(
            "'tolerance_mm' is required: the general tolerance, in millimetres, that the "
            "drawing asks of its process"
        )
        tolerance = None
    elif not _number(tolerance) or tolerance <= 0:
        problems.append("'tolerance_mm' must be a positive number of millimetres")
        tolerance = None
    smallest: dict[str, float | None] = {}
    made = process is not None and rules.PROCESSES[process].made
    for key in ("min_wall_mm", "min_feature_mm"):
        value = doc.get(key)
        if key not in doc:
            if made:
                problems.append(
                    f"'{key}' is required for a part made by {process}: the smallest "
                    f"{'wall' if key == 'min_wall_mm' else 'feature'} of the part as designed"
                )
            value = None
        elif not _number(value) or value <= 0:
            problems.append(f"'{key}' must be a positive number of millimetres")
            value = None
        smallest[key] = None if value is None else float(value)
    outputs = doc.get("outputs", [])
    if not isinstance(outputs, list) or not all(
        isinstance(name, str) and name in rules.OUTPUTS for name in outputs
    ):
        problems.append(f"'outputs' must be a list of {', '.join(sorted(rules.OUTPUTS))}")
        outputs = []
    render_tolerance = doc.get("render_tolerance_mm", DEFAULT_RENDER_TOLERANCE_MM)
    if not _number(render_tolerance) or render_tolerance < 0:
        problems.append("'render_tolerance_mm' must be a number of millimetres")
    timeout = doc.get("render_timeout_s", DEFAULT_RENDER_TIMEOUT_S)
    if not _number(timeout) or timeout <= 0:
        problems.append("'render_timeout_s' must be a positive number of seconds")

    expect = doc.get("expect")
    if not isinstance(expect, dict):
        problems.append("'expect' must be a mapping")
        expect = {}
    for key in _REQUIRED_EXPECT:
        if key not in expect:
            problems.append(f"expect.{key} is required")
    unknown = set(expect) - set(_REQUIRED_EXPECT) - set(_OPTIONAL_EXPECT)
    if unknown:
        problems.append(f"unknown keys in expect: {sorted(unknown)}")

    watertight = expect.get("watertight")
    if "watertight" in expect and not isinstance(watertight, bool):
        problems.append("expect.watertight must be true or false")
    counts = {}
    for key in ("bodies", "enclosed_voids"):
        value = expect.get(key)
        if key in expect and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
            problems.append(f"expect.{key} must be a whole number")
        counts[key] = value
    bbox = _triple(expect.get("bounding_box_mm"))
    if "bounding_box_mm" in expect and bbox is None:
        problems.append("expect.bounding_box_mm must be [x, y, z]")
    mass = _range(expect.get("mass_g"))
    if "mass_g" in expect and mass is None:
        problems.append("expect.mass_g must be [min, max]")
    volume = None
    if "volume_cm3" in expect:
        volume = _range(expect["volume_cm3"])
        if volume is None:
            problems.append("expect.volume_cm3 must be [min, max]")
    fits = None
    if "fits_within_mm" in expect:
        raw = expect["fits_within_mm"]
        size = _triple(raw.get("size")) if isinstance(raw, dict) else None
        of = raw.get("of") if isinstance(raw, dict) else None
        if size is None or not isinstance(of, str) or not of.strip():
            problems.append(
                "expect.fits_within_mm needs 'size: [x, y, z]' and 'of: <what it must fit>'"
            )
        else:
            fits = FitsWithin(size=size, of=of.strip())
    paths = _segments("clear_paths", expect.get("clear_paths"), "radius_mm", problems)
    walls = _segments("walls", expect.get("walls"), "min_mm", problems)
    if process is not None:
        raw_walls = expect.get("walls") if isinstance(expect.get("walls"), list) else []
        index_of = {
            entry.get("id"): index
            for index, entry in enumerate(raw_walls)
            if isinstance(entry, dict)
        }
        problems.extend(
            rules.problems(
                process,
                None if tolerance is None else float(tolerance),
                smallest["min_wall_mm"],
                smallest["min_feature_mm"],
                [(f"expect.walls[{index_of[w['id']]}] ({w['id']})", w["min_mm"]) for w in walls],
            )
        )

    critical = _critical(doc.get("critical"), process, problems)

    bom: tuple[BomLink, ...] | str | None = None
    if "bom" in doc:
        raw = doc["bom"]
        if (
            isinstance(raw, dict)
            and set(raw) == {"waived"}
            and isinstance(raw["waived"], str)
            and raw["waived"].strip()
        ):
            bom = raw["waived"].strip()
        elif isinstance(raw, list) and raw:
            links = []
            for index, entry in enumerate(raw):
                where = f"bom[{index}]"
                if not isinstance(entry, dict) or set(entry) - {"file", "mpn", "min_qty", "names"}:
                    problems.append(f"{where} may hold 'file', 'mpn', 'min_qty' and 'names'")
                    continue
                file, mpn = entry.get("file"), entry.get("mpn")
                min_qty = entry.get("min_qty", 1)
                names = entry.get("names", [])
                if not isinstance(file, str) or not isinstance(mpn, str) or not file or not mpn:
                    problems.append(f"{where} needs 'file' and 'mpn'")
                    continue
                if not _number(min_qty) or min_qty <= 0:
                    problems.append(f"{where}.min_qty must be a positive number")
                    continue
                if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
                    problems.append(f"{where}.names must be a list of words")
                    continue
                links.append(
                    BomLink(file=file, mpn=mpn, min_qty=float(min_qty), names=tuple(names))
                )
            bom = tuple(links)
        else:
            problems.append("'bom' must be a list of BOM lines or '{waived: <reason>}'")

    if problems:
        raise ExpectationError(problems)
    return Expectation(
        material=material.strip(),
        density_g_cm3=float(density),
        process=process,
        tolerance_mm=float(tolerance),
        min_wall_mm=smallest["min_wall_mm"],
        min_feature_mm=smallest["min_feature_mm"],
        outputs=tuple(outputs),
        render_tolerance_mm=float(render_tolerance),
        render_timeout_s=float(timeout),
        watertight=watertight,
        bodies=counts["bodies"],
        enclosed_voids=counts["enclosed_voids"],
        bounding_box_mm=bbox,
        mass_g=mass,
        volume_cm3=volume,
        fits_within_mm=fits,
        clear_paths=tuple(
            ClearPath(p["id"], p["start"], p["end"], p["radius_mm"], p["why"]) for p in paths
        ),
        walls=tuple(Wall(w["id"], w["start"], w["end"], w["min_mm"], w["why"]) for w in walls),
        bom=bom,
        critical=tuple(critical),
    )


def load(model: Path) -> Expectation:
    """The expectation of a model; raises :class:`ExpectationError`."""
    path = path_for(model)
    if not path.is_file():
        raise ExpectationError([f"no expectation file {path.name} beside the model"])
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ExpectationError([f"{path.name} is not UTF-8 text (byte {exc.start})"]) from exc
    return parse(text)
