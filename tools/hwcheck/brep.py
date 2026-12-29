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
solid is the one the generator makes now: its volume is that of the mesh
within 0.1 %, and its size and its centre of mass are those of the mesh. A
STEP file that was left behind by an older generator is found by that.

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
    if found:
        raise CheckFailed("\n".join(f"{path.name}: {problem}" for problem in found))
    return CaseResult(
        f"{path.name}: 1 solid, {step.faces} faces, {step.volume_mm3 / 1000.0:.4f} cm3 "
        f"({(step.volume_mm3 / report.volume_mm3 - 1.0) * 100.0:+.3f} % against the mesh)",
        data={"volume_cm3": round(step.volume_mm3 / 1000.0, 6), "faces": step.faces},
    )


def same_solid(one: Path, other: Path) -> bool:
    """True when two STEP files hold the same solid, whatever their bytes.

    A STEP file carries a time stamp, and the last digits of a coordinate may
    differ between two systems. Two files are the same when solids, faces,
    volume, size and centre of mass agree to a part in a million.
    """
    a, b = read_step(one), read_step(other)
    if (a.solids, a.faces) != (b.solids, b.faces):
        return False
    scale = max(max(a.size_mm, default=0.0), max(b.size_mm, default=0.0), 1e-9)
    pairs = [(a.volume_mm3, b.volume_mm3, max(a.volume_mm3, b.volume_mm3, 1e-9))]
    for first, second in (
        (a.bbox_min, b.bbox_min),
        (a.bbox_max, b.bbox_max),
        (a.centre_of_mass, b.centre_of_mass),
    ):
        pairs += [(x, y, scale) for x, y in zip(first, second, strict=True)]
    return all(abs(x - y) <= 1e-6 * reference for x, y, reference in pairs)


def made_by_kernel(declared: expectations.Expectation) -> bool:
    return declared.process in PROCESSES and rules.PROCESSES[declared.process].made
