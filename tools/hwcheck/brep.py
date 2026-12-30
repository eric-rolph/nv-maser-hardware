"""brep: machined parts are solids of a B-rep kernel, with a STEP file.

A part that is milled, turned, wire-cut or bent is modelled with the
solid-modelling kernel (``build123d``, the optional group ``cad`` of
``pyproject.toml``), not with OpenSCAD: a shop reads a STEP file, and
OpenSCAD cannot write one. Its generator writes, through
``cad/_lib/brep.py``,

* ``<model>.step``, which is committed and goes to the shop,
* ``<model>.stl``, the mesh that the mesh checks of the gate read (written
  into the scratch folder of the run; it is not committed), and
* the views of its drawing.

Such a model has no ``.scad`` file. It is found by its expectation file, and
its cases are named after the STEP file: ``cad/<folder>/<model>.step::step``.

The case ``<model>::step`` exists for every model of a machined process and
for every model that declares the output ``step``. It holds that the STEP
file is there, that the kernel reads exactly one solid from it, and that this
solid is the one the generator makes now. That is held in two ways:

* against the mesh of the mesh checks: volume within 0.1 %, size and centre
  of mass. Alone this does not see a change that keeps all three, such as a
  symmetric pair of holes moved apart;
* against the STEP file that the generator writes in this run: every face and
  every edge of one stands in the other, with its kind, its area or length
  and its centre (:func:`feature_differences`). A moved hole is found by that,
  however symmetric the part.

``regen`` keeps a committed STEP file only when the text of its data is that
of the new one, up to digits below a millionth of a millimetre
(:func:`same_step_text`). Any other difference rewrites the file.

Without the kernel the case is *blocked*: a skip with the reason, and a
failure under ``--require-tools``. It is never counted as passed.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

from . import expect as expectations
from . import gen, rules
from .core import CaseResult, CheckFailed, Context

KERNEL = "build123d"
# Processes whose parts go to a shop as a solid: modelled with the kernel.
PROCESSES = ("cnc-metal", "cnc-plastic", "turned", "wire-edm", "sheet-metal")
STEP_SUFFIXES = (".step", ".stp")
MESH_SUFFIX = ".stl"
# The volume of the STEP solid and of the mesh may differ by this fraction.
VOLUME_TOLERANCE = 1e-3
# Two STEP files of one solid may differ by this in a number of their text:
# the last digits of the arithmetic of two systems. Millimetres, or a
# component of a unit vector.
STEP_NOISE = 1e-6
# Two faces or edges are the same when their centres lie within this distance
# (mm) and their areas or lengths agree to this (mm2 or mm, and as a fraction).
FEATURE_TOLERANCE = 1e-4
# A generator uses the kernel when its source imports one of these.
_USES_KERNEL = re.compile(
    r"^\s*(?:from|import)\s+(?:build123d\b|cadlib\.brep\b|cadlib\s+import\s+[^\n]*\bbrep\b)",
    re.MULTILINE,
)


@dataclasses.dataclass(frozen=True)
class Solid:
    """What the kernel reads from a STEP file."""

    solids: int
    volume_mm3: float
    bbox_min: tuple[float, float, float]
    bbox_max: tuple[float, float, float]
    centre_of_mass: tuple[float, float, float]
    faces: int
    # (kind, area in mm2 or length in mm, centre) of every face and every edge.
    features: tuple[tuple[str, float, tuple[float, float, float]], ...] = ()

    @property
    def size_mm(self) -> tuple[float, float, float]:
        return tuple(hi - lo for lo, hi in zip(self.bbox_min, self.bbox_max, strict=True))


def uses_kernel(script: Path) -> bool:
    """True when a generator imports the solid-modelling kernel or its helper."""
    return bool(_USES_KERNEL.search(script.read_text(encoding="utf-8")))


def require_kernel(ctx: Context, script: Path | None = None) -> None:
    """Raise :class:`ToolMissing` when the kernel is needed and not installed.

    With ``script``, only when that generator uses the kernel: a generator
    that would stop at its import is reported as blocked, not as failed.
    """
    if script is None or uses_kernel(script):
        ctx.tools.command(KERNEL)


def is_model(model: Path) -> bool:
    """True for a model of the kernel route: it is named after its STEP file."""
    return model.suffix.lower() in STEP_SUFFIXES


def needed(model: Path, declared: expectations.Expectation) -> bool:
    """True when the model has a ``::step`` case."""
    return is_model(model) or declared.process in PROCESSES or "step" in declared.outputs


def read_step(path: Path) -> Solid:
    """Read a STEP file with the kernel. Raises :class:`CheckFailed` if it cannot be read."""
    import build123d as bd

    try:
        shape = bd.import_step(str(path))
    except Exception as exc:  # noqa: BLE001 - the kernel raises many types
        raise CheckFailed(f"{path.name}: the kernel cannot read it as STEP: {exc}") from exc
    solids = shape.solids()
    if not solids:
        return Solid(0, 0.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0)
    box = shape.bounding_box()
    centre = shape.center(bd.CenterOf.MASS)
    return Solid(
        solids=len(solids),
        volume_mm3=float(sum(solid.volume for solid in solids)),
        bbox_min=(float(box.min.X), float(box.min.Y), float(box.min.Z)),
        bbox_max=(float(box.max.X), float(box.max.Y), float(box.max.Z)),
        centre_of_mass=(float(centre.X), float(centre.Y), float(centre.Z)),
        faces=len(shape.faces()),
        features=tuple(_features(shape)),
    )


def _features(shape) -> list[tuple[str, float, tuple[float, float, float]]]:
    import build123d as bd

    found = []
    for what, items, size in (
        ("face", shape.faces(), lambda item: item.area),
        ("edge", shape.edges(), lambda item: item.length),
    ):
        for item in items:
            centre = item.center(bd.CenterOf.MASS)
            found.append(
                (
                    f"{item.geom_type.name.lower()} {what}",
                    float(size(item)),
                    (float(centre.X), float(centre.Y), float(centre.Z)),
                )
            )
    return found


def feature_differences(committed: Solid, now: Solid) -> list[str]:
    """The faces and edges of one solid that the other does not have (empty: the same solid)."""

    def same(a, b) -> bool:
        return (
            a[0] == b[0]
            and abs(a[1] - b[1]) <= FEATURE_TOLERANCE * max(1.0, a[1])
            and all(abs(x - y) <= FEATURE_TOLERANCE for x, y in zip(a[2], b[2], strict=True))
        )

    missing, left = [], list(committed.features)
    for wanted in now.features:
        match = next((index for index, item in enumerate(left) if same(item, wanted)), None)
        if match is None:
            missing.append(wanted)
        else:
            left.pop(match)

    def line(item, where: str) -> str:
        unit = "mm2" if item[0].endswith("face") else "mm"
        at = ", ".join(f"{round(v, 3) + 0.0:.3f}" for v in item[2])
        return f"    {item[0]} of {item[1]:.3f} {unit} at ({at}): only in {where}"

    lines = [line(item, "the committed file") for item in left]
    lines += [line(item, "the model as generated now") for item in missing]
    return lines


_STEP_NUMBER = re.compile(r"(?<![A-Za-z0-9_#])[-+]?\d+\.\d*(?:[eE][-+]?\d+)?")
_STEP_STRING = re.compile(r"'(?:[^']|'')*'")


def same_step_text(one: bytes, other: bytes) -> bool:
    """True when two STEP files hold the same data, up to the noise of the last digits.

    The header (time stamp, name and version of the writer) is left out. The
    rest must be the same text, with every real number within
    :data:`STEP_NOISE` of its counterpart. So a file that this function calls
    the same describes the same solid to a millionth of a millimetre; two
    files of one solid that list its faces in another order are not the same
    to it, which costs a rewrite and hides nothing.
    """
    texts = []
    for data in (one, other):
        body = "".join(data.decode("latin-1").split("DATA;", 1)[1:])
        if not body:
            return False
        texts.append("".join(body.split()))
    shapes = [
        _STEP_NUMBER.sub("0.", _STEP_STRING.sub(lambda m: m.group(0).replace(".", "!"), text))
        for text in texts
    ]
    if shapes[0] != shapes[1]:
        return False
    numbers = [
        [float(n) for n in _STEP_NUMBER.findall(_STEP_STRING.sub("''", text))] for text in texts
    ]
    return len(numbers[0]) == len(numbers[1]) and all(
        abs(a - b) <= STEP_NOISE for a, b in zip(*numbers, strict=True)
    )


def step_path(model: Path) -> Path | None:
    """The committed STEP file of a model, or ``None``."""
    for suffix in STEP_SUFFIXES:
        candidate = model.with_name(model.stem + suffix)
        if candidate.is_file():
            return candidate
    return None


def generated_mesh(ctx: Context, model: Path) -> tuple[Path, float]:
    """The STL that a generator of the model's folder writes for it, and the run time.

    The mesh checks of a model of the kernel route read this file.
    """
    from . import cad  # local import: cad imports this module

    name = model.stem + MESH_SUFFIX
    scripts = [script for script in cad.generators(ctx.root) if script.parent == model.parent]
    for script in scripts:
        require_kernel(ctx, script)
        run = gen.run_generator(ctx, script)
        run.require_success(ctx)
        if name in run.files:
            out = ctx.scratch("brep", ctx.rel(model).replace("/", "__")) / name
            out.write_bytes(run.files[name].data)
            return out, run.proc.seconds
    if not scripts:
        raise CheckFailed(
            f"no generator in this folder: a part of the kernel route is written by "
            f"generate_<part>.py, which exports {model.stem}.step and {name} "
            "(cad/_lib/brep.py, export)"
        )
    raise CheckFailed(
        f"no generator of this folder writes {name}, the mesh of the part: export the solid "
        "with cadlib.brep.export, which writes the STEP file and the mesh together"
    )


def differences(step: Solid, report, render_tolerance_mm: float) -> list[str]:
    """How the solid of a STEP file differs from the mesh of the model as generated now."""
    found = []
    if step.solids != 1:
        found.append(
            f"holds {step.solids} solids, expected exactly 1: a part goes to the shop as one solid"
        )
        return found
    volume = report.volume_mm3
    if volume <= 0 or abs(step.volume_mm3 - volume) > VOLUME_TOLERANCE * volume:
        off = (step.volume_mm3 / volume - 1.0) * 100.0 if volume > 0 else float("inf")
        found.append(
            f"its volume is {step.volume_mm3 / 1000.0:.4f} cm3, the model as generated now has "
            f"{volume / 1000.0:.4f} cm3 ({off:+.2f} %, allowed {VOLUME_TOLERANCE * 100:g} %): "
            "the STEP file is not the current model"
        )
    size = report.size_mm
    if any(abs(a - b) > render_tolerance_mm for a, b in zip(step.size_mm, size, strict=True)):
        found.append(
            "its size is "
            + " x ".join(f"{v:.3f}" for v in step.size_mm)
            + " mm, the model as generated now is "
            + " x ".join(f"{v:.3f}" for v in size)
            + " mm"
        )
    return found


def _stale(ctx: Context, model: Path, path: Path, step: Solid) -> list[str]:
    """How the committed STEP file differs from the one that a generator writes in this run."""
    from . import drawing  # local import: drawing imports modules that import this one

    found = drawing.written_by(ctx, model.parent, path.name)
    if found is None:
        return [
            "no generator of this folder writes it. A STEP file that is not regenerated cannot "
            "follow the model: export it with cadlib.brep.export from the generator of the part"
        ]
    script, written = found
    if same_step_text(path.read_bytes(), written.data):
        return []
    fresh = ctx.scratch("brep", ctx.rel(model).replace("/", "__") + ".now") / path.name
    fresh.write_bytes(written.data)
    lines = feature_differences(step, read_step(fresh))
    if not lines:
        return []
    shown = lines[:12] + ([f"    ... and {len(lines) - 12} more"] if len(lines) > 12 else [])
    return [
        f"is not the solid that {script.name} writes now: a feature has changed since. "
        "Regenerate it (python -m hwcheck regen --all) and commit it\n" + "\n".join(shown)
    ]


def check(ctx: Context, model: Path) -> CaseResult:
    from . import cad  # local import: cad imports this module

    declared = expectations.load(model)
    path = step_path(model)
    if path is None:
        why = (
            f"a part made by {declared.process} goes to the shop as a solid"
            if declared.process in PROCESSES
            else "the expectation file declares the output 'step'"
        )
        raise CheckFailed(
            f"not finished: no STEP file {model.stem}.step beside the model ({why}). Model the "
            "part with the kernel and export it with cadlib.brep.export"
        )
    wrong = cad.not_of_its_kind(path.name, path.read_bytes())
    if wrong:
        raise CheckFailed(wrong)
    require_kernel(ctx)
    step = ctx.memo(("step", path), lambda: read_step(path))
    _, report = cad.analysis(ctx, model)
    found = differences(step, report, max(declared.render_tolerance_mm, 0.01))
    if not found:
        # The centre of mass moves when a feature moves, even if the volume stays.
        import numpy as np

        solid, _ = cad.analysis(ctx, model)
        centre = np.asarray(solid.center_mass, dtype=float)
        reach = float(np.linalg.norm(np.asarray(report.size_mm)))
        moved = float(np.linalg.norm(centre - np.asarray(step.centre_of_mass)))
        if moved > 1e-3 * reach:
            found.append(
                f"its centre of mass lies {moved:.3f} mm from that of the model as generated "
                "now: a feature has moved since the STEP file was written"
            )
    if not found and rules.PROCESSES[declared.process].made:
        found += _stale(ctx, model, path, step)
    if found:
        raise CheckFailed("\n".join(f"{path.name}: {problem}" for problem in found))
    return CaseResult(
        f"{path.name}: 1 solid, {step.faces} faces, {step.volume_mm3 / 1000.0:.4f} cm3 "
        f"({(step.volume_mm3 / report.volume_mm3 - 1.0) * 100.0:+.3f} % against the mesh)",
        data={"volume_cm3": round(step.volume_mm3 / 1000.0, 6), "faces": step.faces},
    )


def made_by_kernel(declared: expectations.Expectation) -> bool:
    return declared.process in PROCESSES and rules.PROCESSES[declared.process].made
