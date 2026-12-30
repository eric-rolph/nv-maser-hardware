"""cad: generators reproduce their committed files; models render to solids.

For every ``cad/**/generate_*.py``:

``content``
    Run into a scratch folder, the generator writes the same content as the
    committed files (line-ending style aside). Every file it writes that is
    committed beside it is compared; a ``.scad`` or ``.csv`` file it writes
    must be committed.
``byte-identical``
    The regenerated files are byte-identical to the committed ones on
    Windows and on POSIX alike: LF line endings, written with an explicit
    ``newline`` and ``encoding``.
``spec-source``
    The generator imports ``hwcheck.spec`` instead of typing numbers in.

Once: ``cad::generated-files``: every ``.scad`` and ``.csv`` file under
``cad/`` is written by one of the generators in this run, or the
``hwcheck.yaml`` of its folder declares it hand-written, with the reason. A
drawing that a changed or removed generator left behind is found this way.

For every ``cad/**/*.scad``:

``expectations``
    A valid ``<model>.expect.yaml`` lies beside the model: it names the
    process and the general tolerance, and its smallest wall, smallest
    feature and wall lines are within the rules of that process.
``render``
    OpenSCAD renders the model to STL within the time limit, without
    warnings.
one case per expectation
    The rendered solid has the declared number of bodies and sealed voids,
    size, volume and mass, and the declared paths and walls. A wall line
    that passes through several walls is judged at each of them: every
    stretch of material along it has the thickness asked for.
``outputs``
    Only for a model that declares outputs or whose process needs one to be
    finished (a drawing or an exchange file for a machined part): the files
    lie beside the model and are of their kind (a STEP file begins as one, a
    PDF is a PDF). What the file shows is the business of the two cases below.
``drawing``
    Every made part: its dimensioned drawing is written by its generator and
    shows the title block, the critical dimensions and the inspection table
    of the expectation file (:mod:`hwcheck.drawing`).
``step``
    Every machined part: its STEP file is one solid, the one that the
    generator makes now (:mod:`hwcheck.brep`).

A machined part has no ``.scad`` file. It is modelled with the solid kernel
and found by its expectation file; its cases are named after its STEP file,
and its mesh is the one its generator writes.

For every ``cad/assemblies/<name>/assembly.yaml``: ``interference`` and one
``clearance:<id>`` per declared clearance; for every ``cad/**/*.stack.yaml``:
one ``stack:<id>`` per declared stack (:mod:`hwcheck.assembly`).

The models are rendered once per run, several at a time (at most four).

Not measured: ``min_wall_mm`` and ``min_feature_mm`` are what the designer
declares. They are held to the rule of the process, and the render is
measured only where a wall line is drawn; a thin wall that no line crosses is
not found.
"""

from __future__ import annotations

import concurrent.futures
import dataclasses
import difflib
import functools
import os
import shlex
from pathlib import Path

import numpy as np

from . import assembly, brep, drawing, folderconfig, gen, mesh, rules
from . import expect as expectations
from .core import (
    Case,
    CaseResult,
    CheckFailed,
    Context,
    ToolMissing,
    child_env,
    iter_files,
    rel,
    run_process,
)

AREA = "cad"
GENERATOR_GLOB = "cad/**/generate_*.py"
MODEL_GLOB = "cad/**/*.scad"
EXPECTATION_GLOB = "cad/**/*" + expectations.SUFFIX
OUTPUT_SUFFIXES = (".scad", ".csv")
# Outputs of the solid kernel. Their bytes carry a time stamp and may differ
# in the last digit between two systems, so ::content does not compare them:
# ::step compares the solid of the committed STEP file with the model as it
# is generated now, and the mesh is not committed at all.
SOLID_SUFFIXES = (*brep.STEP_SUFFIXES, brep.MESH_SUFFIX)


def generators(root: Path) -> list[Path]:
    return iter_files(root, GENERATOR_GLOB)


def scad_models(root: Path) -> list[Path]:
    return iter_files(root, MODEL_GLOB)


def models(root: Path) -> list[Path]:
    """Every model: the ``.scad`` files, and the parts of the kernel route.

    A part of the kernel route has an expectation file and no ``.scad`` file
    beside it; it is named after its STEP file, whether or not that exists.
    """
    found = scad_models(root)
    for path in iter_files(root, EXPECTATION_GLOB):
        stem = path.name[: -len(expectations.SUFFIX)]
        if not (path.parent / (stem + ".scad")).is_file():
            found.append(path.parent / (stem + brep.STEP_SUFFIXES[0]))
    return sorted(found, key=lambda p: p.relative_to(root).as_posix())


def drawings(root: Path) -> list[Path]:
    """Every ``.scad`` and ``.csv`` file under ``cad/``, whatever the case of its suffix."""
    return [p for p in iter_files(root, "cad/**/*") if p.suffix.lower() in OUTPUT_SUFFIXES]


# --------------------------------------------------------------------------- #
# generators
# --------------------------------------------------------------------------- #


def _lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _short_diff(committed: bytes, regenerated: bytes, limit: int = 12) -> str:
    old = committed.decode("utf-8", errors="replace").splitlines()
    new = regenerated.decode("utf-8", errors="replace").splitlines()
    diff = list(difflib.unified_diff(old, new, "committed", "regenerated", n=0, lineterm=""))
    shown = diff[:limit]
    if len(diff) > limit:
        shown.append(f"... ({len(diff) - limit} more diff lines)")
    return "\n".join("    " + line for line in shown)


def _regenerated(ctx: Context, script: Path) -> tuple[gen.GeneratorRun, list[gen.WrittenFile]]:
    """Run the generator; return the files it wrote that have to be compared."""
    brep.require_kernel(ctx, script)
    run = gen.run_generator(ctx, script)
    run.require_success(ctx)
    outputs = [
        written
        for name, written in sorted(run.files.items())
        if ((script.parent / name).is_file() or name.lower().endswith(OUTPUT_SUFFIXES))
        and not name.lower().endswith(SOLID_SUFFIXES)
    ]
    if not outputs:
        raise CheckFailed("the generator wrote no .scad or .csv file and no file that is committed")
    return run, outputs


def _same_content(written: gen.WrittenFile, committed: bytes) -> bool:
    """Equal content: exact for a binary file, line-ending style aside for text."""
    if written.text_mode is False:
        return written.data == committed
    return _lf(written.posix_bytes()) == _lf(committed)


def check_content(ctx: Context, script: Path) -> CaseResult:
    run, outputs = _regenerated(ctx, script)
    problems = []
    for written in outputs:
        committed = script.parent / written.relpath
        if not committed.is_file():
            problems.append(f"{written.relpath}: generated, but no such file is committed")
            continue
        data = committed.read_bytes()
        if not _same_content(written, data):
            detail = (
                ""
                if written.text_mode is False
                else "\n" + _short_diff(_lf(data), _lf(written.posix_bytes()))
            )
            problems.append(f"{written.relpath}: content differs from the committed file{detail}")
    if problems:
        raise CheckFailed("\n".join(problems))
    names = ", ".join(w.relpath for w in outputs)
    return CaseResult(f"{len(outputs)} file(s) reproduced ({run.mode} run): {names}")


def check_byte_identical(ctx: Context, script: Path) -> CaseResult:
    _, outputs = _regenerated(ctx, script)
    crlf = b"\r\n"
    problems = []
    for written in outputs:
        committed = script.parent / written.relpath
        if not committed.is_file():
            problems.append(f"{written.relpath}: generated, but no such file is committed")
            continue
        data = committed.read_bytes()
        posix, windows = written.posix_bytes(), written.windows_bytes()
        if not _same_content(written, data):
            problems.append(f"{written.relpath}: content differs from the committed file")
            continue
        if written.text_mode is False:
            continue  # a binary file with the same content is the same bytes
        if written.platform_encoding:
            problems.append(
                f"{written.relpath}: opened in text mode without encoding=, "
                "so its bytes follow the locale of the machine"
            )
        if written.platform_newlines:
            problems.append(
                f"{written.relpath}: platform-dependent line endings: opened in text "
                "mode without newline=, so it is written with CRLF on Windows and LF "
                "elsewhere; the committed file must be LF on both"
            )
        elif b"\r" in posix:
            problems.append(
                f"{written.relpath}: regenerated with CRLF line endings on every "
                f"platform ({posix.count(crlf)} lines); the committed file is LF"
            )
        elif b"\r" in data:
            problems.append(
                f"{written.relpath}: the checked-out file has CRLF line endings; "
                "the generator writes LF"
            )
        elif posix != data or windows != data:
            problems.append(f"{written.relpath}: bytes differ from the committed file")
    if problems:
        raise CheckFailed("\n".join(problems))
    return CaseResult(f"{len(outputs)} file(s) byte-identical on Windows and POSIX")


def check_spec_source(ctx: Context, script: Path) -> CaseResult:
    return CaseResult(gen.spec_source(script))


def hand_written(ctx: Context, folder: Path) -> dict[str, str]:
    """``{file name: reason}``: the drawings that ``hwcheck.yaml`` declares hand-written."""
    declared = folderconfig.load(folder).get("hand_written", {})
    if not isinstance(declared, dict) or not all(
        isinstance(name, str) and isinstance(reason, str) and reason.strip()
        for name, reason in declared.items()
    ):
        raise CheckFailed(
            f"{ctx.rel(folder)}/{folderconfig.FILENAME}: 'hand_written' must map a file "
            "name to the reason why no generator writes the file"
        )
    return {name: reason.strip() for name, reason in declared.items()}


def check_generated_files(ctx: Context) -> CaseResult:
    """Every drawing under ``cad/`` comes from a generator or is declared hand-written."""
    written: dict[Path, Path] = {}
    problems = []
    for script in generators(ctx.root):
        brep.require_kernel(ctx, script)
        run = gen.run_generator(ctx, script)
        if run.proc.timed_out or run.proc.returncode != 0:
            problems.append(
                f"{ctx.rel(script)} did not run to its end, so the files it writes are not known"
            )
            continue
        for name in run.files:
            written[(script.parent / name).resolve()] = script
    found = drawings(ctx.root)
    orphans, by_hand = [], 0
    # Every folder that holds a drawing or a declaration, in the same order on every system.
    declaring = iter_files(ctx.root, f"cad/**/{folderconfig.FILENAME}")
    for folder in sorted({path.parent for path in [*found, *declaring]}, key=ctx.rel):
        declared = hand_written(ctx, folder)
        here = {path.name: path for path in found if path.parent == folder}
        for name in sorted(set(declared) - set(here)):
            problems.append(
                f"{ctx.rel(folder)}/{folderconfig.FILENAME}: declares {name} hand-written, "
                "but there is no such drawing"
            )
        for name, path in sorted(here.items()):
            if path.suffix != path.suffix.lower() and path.suffix.lower() == ".scad":
                problems.append(
                    f"{ctx.rel(path)}: rename it to end in .scad: a model is found by that "
                    "suffix, in lower case, on every system"
                )
            script = written.get(path.resolve())
            if script is not None and name in declared:
                problems.append(
                    f"{ctx.rel(path)}: declared hand-written, but {ctx.rel(script)} writes it"
                )
            elif script is None and name not in declared:
                orphans.append(ctx.rel(path))
            elif script is None:
                by_hand += 1
    for name in orphans:
        folder = name.rsplit("/", 1)[0]
        problems.append(
            f"{name}: committed, but no generator writes it: delete it, or declare it "
            f"under 'hand_written' in {folder}/{folderconfig.FILENAME} with the reason"
        )
    if problems:
        raise CheckFailed("\n".join(problems), data=orphans)
    if not found:
        return CaseResult("0 drawings under cad/")
    return CaseResult(
        f"{len(found)} drawings under cad/: {len(found) - by_hand} written by a generator, "
        f"{by_hand} declared hand-written"
    )


# --------------------------------------------------------------------------- #
# models
# --------------------------------------------------------------------------- #


@dataclasses.dataclass
class RenderResult:
    stl: Path
    seconds: float
    messages: list[str]


def _timeout_for(model: Path) -> float:
    try:
        return expectations.load(model).render_timeout_s
    except expectations.ExpectationError:
        return expectations.DEFAULT_RENDER_TIMEOUT_S


def render(ctx: Context, model: Path) -> RenderResult:
    """The mesh of ``model`` as a binary STL (once per context).

    A ``.scad`` model is rendered by OpenSCAD. A model of the kernel route
    has its mesh from its generator. The first call renders every ``.scad``
    model of the repository, several at a time.
    """
    if brep.is_model(model):
        return ctx.memo(("render", model), lambda: _generated(ctx, model))
    if getattr(ctx, "render_ahead", True) and not getattr(ctx, "_rendered_ahead", False):
        ctx._rendered_ahead = True
        render_all(ctx, [m for m in scad_models(ctx.root) if m != model], also=model)
    return ctx.memo(("render", model), lambda: _render(ctx, model))


def render_all(ctx: Context, wanted: list[Path], also: Path | None = None) -> float:
    """Render the models with up to ``ctx.jobs`` OpenSCAD processes at a time.

    The results are remembered in the context, failures included, so the
    cases that follow find them there. Returns the seconds it took.
    """
    import time

    todo = [*wanted, *([also] if also is not None else [])]
    start = time.monotonic()
    if not ctx.tools.available("openscad") or len(todo) < 2:
        return 0.0

    def one(model: Path) -> None:
        try:
            ctx.memo(("render", model), lambda: _render(ctx, model))
        except (CheckFailed, ToolMissing):
            pass  # remembered: the case of the model reports it

    _ = ctx.workdir  # created here, not by two threads at once
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(4, ctx.jobs))) as pool:
        list(pool.map(one, todo))
    return time.monotonic() - start


def _generated(ctx: Context, model: Path) -> RenderResult:
    """The mesh that the generator of a part of the kernel route writes."""
    stl, seconds = brep.generated_mesh(ctx, model)
    return RenderResult(stl=stl, seconds=seconds, messages=[])


def _render(ctx: Context, model: Path) -> RenderResult:
    command = ctx.tools.command("openscad")
    timeout = _timeout_for(model)
    out = ctx.scratch("render", ctx.rel(model).replace("/", "__")) / (model.stem + ".stl")
    extra = shlex.split(os.environ.get("OPENSCAD_ARGS", ""))
    proc = run_process(
        [*command, *extra, "-o", str(out), "--export-format", "binstl", str(model)],
        cwd=model.parent,
        env=child_env(),
        timeout=timeout,
    )
    if proc.timed_out:
        raise CheckFailed(f"OpenSCAD did not finish within the time limit of {timeout:.0f} s")
    if proc.returncode != 0:
        raise CheckFailed(
            f"OpenSCAD exited with code {proc.returncode}:\n" + ctx.clean(proc.tail())
        )
    if not out.is_file() or out.stat().st_size == 0:
        raise CheckFailed("OpenSCAD wrote no STL file:\n" + ctx.clean(proc.tail()))
    messages = [
        ctx.clean(line.strip())
        for line in proc.output.splitlines()
        if line.strip().startswith(("WARNING:", "ERROR:", "DEPRECATED:"))
    ]
    return RenderResult(stl=out, seconds=proc.seconds, messages=messages)


def analysis(ctx: Context, model: Path):
    """``(mesh, report)`` of the rendered model (once per context)."""

    def build():
        result = render(ctx, model)
        try:
            return mesh.load_and_analyse(result.stl)
        except mesh.MeshError as exc:
            raise CheckFailed(f"the render is not a usable mesh: {exc}") from exc

    return ctx.memo(("mesh", model), build)


def check_expectations(ctx: Context, model: Path) -> CaseResult:
    try:
        declared = expectations.load(model)
    except expectations.ExpectationError as exc:
        raise CheckFailed("\n".join(exc.problems)) from exc
    return CaseResult(
        f"{len(declared.declared_checks())} checks declared, material {declared.material}, "
        f"process {declared.process}, general tolerance {declared.tolerance_mm:g} mm"
    )


def needs_outputs(declared: expectations.Expectation) -> bool:
    """True when the model has an ``::outputs`` case: it declares outputs or its process needs one."""
    return bool(declared.outputs or rules.PROCESSES[declared.process].finished_needs)


def _is_dxf(head: bytes) -> bool:
    """ASCII DXF: group code 0 with SECTION (comments may come first); or binary DXF."""
    if head.startswith(b"AutoCAD Binary DXF"):
        return True
    lines = [line.strip() for line in head.decode("latin-1").splitlines()]
    while len(lines) >= 2 and lines[0] == "999":
        lines = lines[2:]
    return lines[:2] == ["0", "SECTION"]


def _is_stl(data: bytes) -> bool:
    if data.lstrip()[:5] == b"solid":
        return True
    return len(data) >= 84 and 84 + 50 * int.from_bytes(data[80:84], "little") == len(data)


# Output file suffix -> what the file must be, and how its beginning shows it.
_KINDS = {
    ".step": "a STEP file (it does not begin with ISO-10303-21;)",
    ".stp": "a STEP file (it does not begin with ISO-10303-21;)",
    ".pdf": "a PDF (it does not begin with %PDF-)",
    ".svg": "an SVG drawing (it has no <svg element at its start)",
    ".dxf": "a DXF file (it does not begin with a SECTION)",
    ".stl": "an STL file (neither 'solid' nor a triangle count that fits its size)",
}


def not_of_its_kind(name: str, data: bytes) -> str | None:
    """Why the bytes are not what the suffix of ``name`` says, or ``None``.

    Only the beginning is looked at: this tells a drawing from a stand-in or
    from a file with the wrong name, and says nothing about what it shows.
    """
    suffix = Path(name).suffix.lower()
    head = data[:4096].removeprefix(b"\xef\xbb\xbf").lstrip()
    fits = {
        ".step": head.startswith(b"ISO-10303-21;"),
        ".stp": head.startswith(b"ISO-10303-21;"),
        ".pdf": head.startswith(b"%PDF-"),
        ".svg": b"<svg" in head,
        ".dxf": _is_dxf(head),
        ".stl": _is_stl(data),
    }
    if fits.get(suffix, True):
        return None
    return f"{name} is not {_KINDS[suffix]}"


def check_outputs(ctx: Context, model: Path) -> CaseResult:
    """The outputs a part needs to be finished lie beside its model."""
    declared = expectations.load(model)
    needs = rules.PROCESSES[declared.process].finished_needs
    if needs and not set(needs) & set(declared.outputs):
        raise CheckFailed(
            f"not finished: a part made by {declared.process} needs one of {', '.join(needs)} "
            "beside its model; declare it under 'outputs' and commit the file"
        )
    present = set(os.listdir(model.parent))
    problems, found = [], []
    for name in declared.outputs:
        candidates = [model.stem + suffix for suffix in rules.OUTPUTS[name]]
        there = [candidate for candidate in candidates if candidate in present]
        if not there:
            problems.append(f"{name}: none of {', '.join(candidates)} lies beside the model")
        elif (model.parent / there[0]).stat().st_size == 0:
            problems.append(f"{name}: {there[0]} is empty")
        elif wrong := not_of_its_kind(there[0], (model.parent / there[0]).read_bytes()):
            problems.append(f"{name}: {wrong}")
        else:
            found.append(f"{name}: {there[0]}")
    if problems:
        raise CheckFailed("\n".join(problems))
    return CaseResult("; ".join(found))


def check_render(ctx: Context, model: Path) -> CaseResult:
    result = render(ctx, model)
    if result.messages:
        raise CheckFailed("OpenSCAD reported:\n" + "\n".join("    " + m for m in result.messages))
    _, report = analysis(ctx, model)
    by = (
        f"written by its generator in {result.seconds:.1f} s with {ctx.tools.version(brep.KERNEL)}"
        if brep.is_model(model)
        else f"rendered in {result.seconds:.1f} s by {ctx.tools.version('openscad')}"
    )
    return CaseResult(f"{by}: {report.faces} faces", data=report.summary())


def _mm(values) -> str:
    return " x ".join(f"{v:.2f}" for v in values)


def material_runs(solid, start, end) -> list[float]:
    """The stretches of material, in millimetres, that the line ``start``-``end`` crosses.

    One entry per wall that the line passes through, in the order met. Put
    both end points clear of any surface.
    """
    triangles = np.asarray(solid.triangles, dtype=np.float64)
    a = np.asarray(start, dtype=np.float64)
    b = np.asarray(end, dtype=np.float64)
    length = float(np.linalg.norm(b - a))
    inside = mesh.point_inside(solid, a)
    runs, previous = [], 0.0
    for position in mesh.segment_hits(triangles, a, b).tolist():
        if inside:
            runs.append((position - previous) * length)
        inside = not inside
        previous = position
    if inside:
        runs.append((1.0 - previous) * length)
    # A crossing that numerical noise split in two leaves a stretch of no length.
    return [run for run in runs if run > 1e-6]


def _cm3(values) -> str:
    return ", ".join(f"{v:.3f}" for v in values) or "none"


def check_mesh(ctx: Context, model: Path, name: str) -> CaseResult:
    declared = expectations.load(model)
    solid, report = analysis(ctx, model)
    tol = declared.render_tolerance_mm

    if name == "watertight":
        closed = report.watertight and report.winding_consistent and report.degenerate_shells == 0
        if closed != declared.watertight:
            raise CheckFailed(
                f"expected watertight={declared.watertight}, found watertight={report.watertight}, "
                f"consistent winding={report.winding_consistent}, "
                f"degenerate shells={report.degenerate_shells}"
            )
        return CaseResult(f"closed surface, {report.faces} faces")

    if name == "bodies":
        found = report.bodies
        if found != declared.bodies:
            raise CheckFailed(
                f"expected {declared.bodies} separate bod{'y' if declared.bodies == 1 else 'ies'}, "
                f"found {found} (volumes in cm3: {_cm3(report.body_volumes_cm3())})"
            )
        return CaseResult(f"{found} bod{'y' if found == 1 else 'ies'}")

    if name == "enclosed_voids":
        found = report.enclosed_voids
        if found != declared.enclosed_voids:
            raise CheckFailed(
                f"expected {declared.enclosed_voids} enclosed voids, found {found} "
                f"(volumes in cm3: {_cm3(report.void_volumes_cm3())}); a sealed cavity "
                "cannot be reached to print, clear, wind or load it"
            )
        return CaseResult(f"{found} enclosed voids")

    if name == "bounding_box_mm":
        size = report.size_mm
        if any(
            abs(got - want) > tol for got, want in zip(size, declared.bounding_box_mm, strict=True)
        ):
            raise CheckFailed(
                f"expected a bounding box of {_mm(declared.bounding_box_mm)} mm "
                f"(tolerance {tol:g} mm), found {_mm(size)} mm"
            )
        return CaseResult(f"{_mm(size)} mm")

    if name == "fits_within_mm":
        size, limit = report.size_mm, declared.fits_within_mm
        if any(got > want + tol for got, want in zip(size, limit.size, strict=True)):
            raise CheckFailed(
                f"{_mm(size)} mm does not fit within {_mm(limit.size)} mm ({limit.of})"
            )
        return CaseResult(f"{_mm(size)} mm fits within {_mm(limit.size)} mm ({limit.of})")

    if name == "volume_cm3":
        low, high = declared.volume_cm3
        if not low <= report.volume_cm3 <= high:
            raise CheckFailed(
                f"volume {report.volume_cm3:.3f} cm3 is outside {low:g}..{high:g} cm3"
            )
        return CaseResult(f"{report.volume_cm3:.3f} cm3")

    if name == "mass_g":
        low, high = declared.mass_g
        mass = report.mass_g(declared.density_g_cm3)
        text = (
            f"{mass:.1f} g ({report.volume_cm3:.3f} cm3 of {declared.material} "
            f"at {declared.density_g_cm3:g} g/cm3)"
        )
        if not low <= mass <= high:
            raise CheckFailed(f"mass {text} is outside {low:g}..{high:g} g")
        return CaseResult(text, data={"mass_g": round(mass, 2)})

    kind, _, ident = name.partition(":")
    if kind == "clear_path":
        path = next(p for p in declared.clear_paths if p.id == ident)
        problems = mesh.path_obstructions(solid, path.start, path.end, path.radius_mm)
        if problems:
            raise CheckFailed(
                f"path not clear ({path.why}):\n" + "\n".join("    " + p for p in problems)
            )
        return CaseResult(f"clear ({path.why})")
    if kind == "wall":
        wall = next(w for w in declared.walls if w.id == ident)
        # Each wall on the line is judged by itself: two thin walls do not add up to a thick one.
        runs = material_runs(solid, wall.start, wall.end)
        thickness, thinnest = sum(runs), min(runs, default=0.0)
        if thinnest + 1e-9 < wall.min_mm:
            if len(runs) > 1:
                raise CheckFailed(
                    f"wall too thin ({wall.why}): {thickness:.2f} mm of material along the "
                    f"line in {len(runs)} walls, the thinnest {thinnest:.2f} mm; at least "
                    f"{wall.min_mm:g} mm required in each"
                )
            raise CheckFailed(
                f"wall too thin ({wall.why}): {thickness:.2f} mm of material along the "
                f"line, at least {wall.min_mm:g} mm required"
            )
        if len(runs) > 1:
            return CaseResult(
                f"{len(runs)} walls on the line, the thinnest {thinnest:.2f} mm ({wall.why})"
            )
        return CaseResult(f"{thickness:.2f} mm of material ({wall.why})")
    raise ValueError(f"unknown mesh check {name!r}")


# --------------------------------------------------------------------------- #
# collection
# --------------------------------------------------------------------------- #


def check_inventory(ctx: Context) -> CaseResult:
    found_generators, found_models = generators(ctx.root), models(ctx.root)
    found_assemblies, found_stacks = assembly.assemblies(ctx.root), assembly.stack_files(ctx.root)
    return CaseResult(
        f"{len(found_generators)} generators, {len(found_models)} models, "
        f"{len(found_assemblies)} assemblies, {len(found_stacks)} stack files",
        data={
            "generators": [ctx.rel(p) for p in found_generators],
            "models": [ctx.rel(p) for p in found_models],
            "assemblies": [ctx.rel(p) for p in found_assemblies],
            "stacks": [ctx.rel(p) for p in found_stacks],
        },
    )


def collect(root: Path) -> list[Case]:
    cases = [
        Case(AREA, "cad::inventory", check_inventory),
        Case(AREA, "cad::generated-files", check_generated_files),
    ]
    for script in generators(root):
        ident = rel(root, script)
        cases.append(
            Case(AREA, f"{ident}::content", functools.partial(check_content, script=script))
        )
        cases.append(
            Case(
                AREA,
                f"{ident}::byte-identical",
                functools.partial(check_byte_identical, script=script),
            )
        )
        cases.append(
            Case(AREA, f"{ident}::spec-source", functools.partial(check_spec_source, script=script))
        )
    for model in models(root):
        ident = rel(root, model)
        cases.append(
            Case(AREA, f"{ident}::expectations", functools.partial(check_expectations, model=model))
        )
        cases.append(
            Case(
                AREA,
                f"{ident}::render",
                functools.partial(check_render, model=model),
            )
        )
        try:
            declared = expectations.load(model)
        except expectations.ExpectationError:
            continue  # reported by the ::expectations case
        for name in declared.declared_checks():
            cases.append(
                Case(
                    AREA,
                    f"{ident}::{name}",
                    functools.partial(check_mesh, model=model, name=name),
                )
            )
        if needs_outputs(declared):
            cases.append(
                Case(AREA, f"{ident}::outputs", functools.partial(check_outputs, model=model))
            )
        if drawing.needed(declared):
            cases.append(
                Case(AREA, f"{ident}::drawing", functools.partial(drawing.check, model=model))
            )
        if brep.needed(model, declared):
            cases.append(Case(AREA, f"{ident}::step", functools.partial(brep.check, model=model)))
    cases.extend(assembly.collect(root))
    return cases
