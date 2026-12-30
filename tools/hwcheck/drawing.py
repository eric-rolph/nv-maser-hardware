"""drawing: a made part has a dimensioned drawing that its generator writes.

The case ``<model>::drawing`` exists for every model whose process makes the
part (everything but ``bought``). It holds:

* ``<model>.drawing.svg`` lies beside the model, and a generator of the same
  folder writes exactly that file in this run. A drawing that nobody
  regenerates cannot follow the model.
* Its title block names the part, the material, the process and the general
  tolerance of the expectation file, and the identifier of the vendored design
  basis.
* Every dimension that the expectation file lists under ``critical`` is drawn,
  with the same nominal size, limits, datum and inspection method, and stands
  in the inspection table of the drawing.
* A part cut from sheet or by wire (``sheet-metal``, ``laser-cut``,
  ``wire-edm``) also has ``<model>.dxf``, written by the same generator.

What the gate reads in the SVG
------------------------------
The drawing is an SVG that people read and that this module reads. Four
kinds of group carry the data, as attributes, and show it, as text:

``<g class="hw-title-block" data-part data-material data-process
data-general-tolerance-mm data-basis-id>``
    the title block;
``<g class="hw-dimension" data-id data-prefix data-nominal-mm data-lower-mm
data-upper-mm data-datum data-method>``
    one dimension with a tolerance of its own, with the text that the view
    shows: prefix, nominal size and tolerance (:func:`label_text`), nothing else;
``<g class="hw-inspection-row" data-id ...>`` (the same attributes)
    one row of the inspection table, seven cells: the identifier, what is
    measured, nominal, smallest and largest size, datum, inspection method;
``<g class="hw-size" data-prefix data-nominal-mm>``
    one plain dimension, for which the general tolerance holds: the text is
    prefix and nominal size. It is not in the inspection table and is not
    listed under ``critical``.

The text inside a group must be what its attributes say, cell by cell: an
attribute that the reader of the drawing cannot see does not count.
``cad/_lib/drawing.py`` writes drawings in this form; :func:`number` is the
one spelling of a length that both sides use.

Not proved: that the dimensions of a drawing define the whole shape (the
reviewer of a part looks for a size and a place of every feature), that a
view shows the shape of the model, and that a nominal size is the size of the
solid. The numbers of a drawing come from the parameters
of its generator; the gate compares them with the expectation file, not with
the mesh.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from xml.etree import ElementTree

from . import expect as expectations
from . import gen, rules, spec
from .core import CaseResult, CheckFailed, Context

SUFFIX = ".drawing.svg"
TITLE_CLASS = "hw-title-block"
DIMENSION_CLASS = "hw-dimension"
SIZE_CLASS = "hw-size"
ROW_CLASS = "hw-inspection-row"
TABLE_CLASS = "hw-inspection-table"
# Processes whose shop cuts from a flat outline and wants it as a DXF file.
DXF_PROCESSES = ("sheet-metal", "laser-cut", "wire-edm")
_EQUAL = 1e-9
# What may stand before a nominal size: how many times, and the sign of a diameter or a radius.
_PREFIX = re.compile(r"^(?:[1-9]\d*x )?[\u2300R]?$")


class DrawingError(ValueError):
    """The file is not a drawing in the form this module reads."""


def number(value: float) -> str:
    """A length in millimetres as a drawing writes it: 20.00, 0.012, -0.05.

    Two decimals at least, three where the value needs them. Lengths that
    differ only below a micrometre are written alike.
    """
    text = f"{value:.3f}"
    if text.endswith("0"):
        text = text[:-1]
    return "0.00" if text in ("-0.00",) else text


def limits_text(lower: float, upper: float) -> str:
    """The tolerance of a dimension as a drawing writes it."""
    if abs(lower + upper) <= _EQUAL:
        return f"\u00b1{number(upper)}"
    return f"{_signed(upper)} / {_signed(lower)}"


def label_text(prefix: str, nominal: float, lower: float, upper: float) -> str:
    """The text of a dimension with a tolerance, as a view shows it."""
    return f"{prefix}{number(nominal)} {limits_text(lower, upper)}"


def _signed(value: float) -> str:
    text = number(value)
    return text if text.startswith("-") else "+" + text


@dataclasses.dataclass(frozen=True)
class Dimension:
    id: str
    nominal_mm: float
    lower_mm: float
    upper_mm: float
    datum: str
    method: str
    prefix: str
    cells: tuple[str, ...]  # the texts that the group shows, one per <text>

    def label(self) -> str:
        return label_text(self.prefix, self.nominal_mm, self.lower_mm, self.upper_mm)

    def row_cells(self) -> tuple[str, ...]:
        """What the cells of its row must show, without the second one (what is measured)."""
        return (
            self.id,
            self.prefix + number(self.nominal_mm),
            number(self.nominal_mm + self.lower_mm),
            number(self.nominal_mm + self.upper_mm),
            self.datum,
            self.method,
        )

    def same_numbers(self, other: expectations.Critical) -> list[str]:
        """How this drawn dimension differs from the declared one."""
        found = []
        if abs(self.nominal_mm - other.nominal_mm) > _EQUAL:
            found.append(
                f"nominal {number(self.nominal_mm)} mm, declared {number(other.nominal_mm)} mm"
            )
        if (
            abs(self.lower_mm - other.lower_mm) > _EQUAL
            or abs(self.upper_mm - other.upper_mm) > _EQUAL
        ):
            found.append(
                f"tolerance {limits_text(self.lower_mm, self.upper_mm)} mm, declared "
                f"{limits_text(other.lower_mm, other.upper_mm)} mm"
            )
        if self.datum != other.datum:
            found.append(f"datum {self.datum!r}, declared {other.datum!r}")
        if self.method != other.method:
            found.append(f"inspection method {self.method!r}, declared {other.method!r}")
        return found


@dataclasses.dataclass(frozen=True)
class Size:
    """A plain dimension: the general tolerance of the title block holds for it."""

    nominal_mm: float
    prefix: str
    cells: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class Drawing:
    title: dict[str, str]  # the attributes of the title block, without "data-"
    title_cells: tuple[str, ...]  # the texts that the title block shows, one per cell
    dimensions: tuple[Dimension, ...]
    rows: tuple[Dimension, ...]
    sizes: tuple[Size, ...] = ()


def _classes(element) -> set[str]:
    return set((element.get("class") or "").split())


def _cells(element) -> tuple[str, ...]:
    """The texts that a group shows, one per <text> element."""
    return tuple(
        " ".join("".join(e.itertext()).split())
        for e in element.iter()
        if e.tag.rsplit("}", 1)[-1] == "text"
    )


def _prefix(element, where: str) -> str:
    prefix = element.get("data-prefix", "")
    if not _PREFIX.match(prefix):
        raise DrawingError(
            f"{where}: data-prefix may be a count and the sign of a diameter or a radius, "
            f"such as '2x \u2300', found {prefix!r}"
        )
    return prefix


def _float(element, name: str, where: str) -> float:
    raw = element.get(name)
    try:
        return float(raw)
    except (TypeError, ValueError):
        raise DrawingError(
            f"{where}: the attribute {name} must be a number, found {raw!r}"
        ) from None


def _dimension(element, kind: str) -> Dimension:
    ident = element.get("data-id")
    if not ident:
        raise DrawingError(f"a {kind} has no data-id")
    where = f"{kind} {ident!r}"
    for name in ("data-datum", "data-method"):
        if element.get(name) is None:
            raise DrawingError(f"{where}: the attribute {name} is missing")
    return Dimension(
        id=ident,
        nominal_mm=_float(element, "data-nominal-mm", where),
        lower_mm=_float(element, "data-lower-mm", where),
        upper_mm=_float(element, "data-upper-mm", where),
        datum=element.get("data-datum"),
        method=element.get("data-method"),
        prefix=_prefix(element, where),
        cells=_cells(element),
    )


def parse(text: str) -> Drawing:
    """Read the title block, the dimensions and the inspection table of an SVG drawing."""
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as exc:
        raise DrawingError(f"not well-formed XML: {exc}") from exc
    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise DrawingError("the root element is not <svg>")
    titles = [e for e in root.iter() if TITLE_CLASS in _classes(e)]
    if len(titles) != 1:
        raise DrawingError(
            f"expected exactly one title block (class {TITLE_CLASS}), found {len(titles)}"
        )
    title = {
        name[len("data-") :]: value
        for name, value in titles[0].attrib.items()
        if name.startswith("data-")
    }
    dimensions = [_dimension(e, "dimension") for e in root.iter() if DIMENSION_CLASS in _classes(e)]
    rows = [
        _dimension(e, "row of the inspection table")
        for e in root.iter()
        if ROW_CLASS in _classes(e)
    ]
    sizes = [
        Size(
            nominal_mm=_float(e, "data-nominal-mm", "a plain dimension"),
            prefix=_prefix(e, "a plain dimension"),
            cells=_cells(e),
        )
        for e in root.iter()
        if SIZE_CLASS in _classes(e)
    ]
    for kind, items in (("dimension", dimensions), ("row of the inspection table", rows)):
        seen: set[str] = set()
        for item in items:
            if item.id in seen:
                raise DrawingError(f"the {kind} {item.id!r} stands twice")
            seen.add(item.id)
    return Drawing(
        title=title,
        title_cells=_cells(titles[0]),
        dimensions=tuple(dimensions),
        rows=tuple(rows),
        sizes=tuple(sizes),
    )


def path_for(model: Path) -> Path:
    return model.with_name(model.stem + SUFFIX)


def needed(declared: expectations.Expectation) -> bool:
    """True for a part that is made: it needs a drawing to be finished."""
    return rules.PROCESSES[declared.process].made


def written_by(ctx: Context, folder: Path, name: str) -> tuple[Path, gen.WrittenFile] | None:
    """The generator of ``folder`` that writes ``name`` in this run, with the file."""
    from . import brep, cad  # local import: cad imports this module

    for script in cad.generators(ctx.root):
        if script.parent != folder:
            continue
        brep.require_kernel(ctx, script)
        run = gen.run_generator(ctx, script)
        run.require_success(ctx)
        if name in run.files:
            return script, run.files[name]
    return None


def _from_generator(ctx: Context, model: Path, name: str, what: str) -> bytes:
    """The committed bytes of ``name``, once it is shown to be what a generator writes."""
    path = model.parent / name
    if not path.is_file():
        raise CheckFailed(
            f"not finished: no {what} {name} beside the model. A made part has one, written "
            "by its generator from the same parameters"
        )
    found = written_by(ctx, model.parent, name)
    if found is None:
        raise CheckFailed(
            f"{name}: no generator of this folder writes it. A {what} that is not "
            "regenerated cannot follow the model: write it from the generator of the part"
        )
    script, written = found
    data = path.read_bytes()
    if written.posix_bytes().replace(b"\r\n", b"\n") != data.replace(b"\r\n", b"\n"):
        raise CheckFailed(
            f"{name}: differs from what {script.name} writes now: regenerate it "
            "(python -m hwcheck regen --all) and commit it"
        )
    return data


def _text_problems(drawing: Drawing) -> list[str]:
    """Where the text that a reader sees is not what the attributes say."""
    found = []

    def compare(where: str, shown: tuple[str, ...], wanted: tuple[str, ...]) -> None:
        if shown != wanted:
            found.append(
                f"{where}: its text is {' | '.join(shown)!r}, expected {' | '.join(wanted)!r}"
            )

    for item in drawing.dimensions:
        compare(f"dimension {item.id!r}", item.cells, (item.label(),))
    for item in drawing.rows:
        # The second cell says in words what is measured; it has no attribute.
        what = item.cells[1:2]
        compare(
            f"row of the inspection table {item.id!r}",
            item.cells,
            (item.row_cells()[0], *(what if what and what[0] else ("<what is measured>",)))
            + item.row_cells()[1:],
        )
    for size in drawing.sizes:
        compare("a plain dimension", size.cells, (size.prefix + number(size.nominal_mm),))
    return found


def problems(
    drawing: Drawing, declared: expectations.Expectation, part: str, basis_id: str
) -> list[str]:
    """What is wrong with a drawing as the drawing of this part."""
    found = []
    wanted = {
        "part": part,
        "material": declared.material,
        "process": declared.process,
        "general-tolerance-mm": number(declared.tolerance_mm),
        "basis-id": basis_id,
    }
    for name, value in wanted.items():
        stated = drawing.title.get(name)
        if stated is None:
            found.append(f"title block: data-{name} is missing")
        elif stated != value:
            found.append(f"title block: {name} is {stated!r}, expected {value!r}")
        elif not any(
            # The tolerance stands in a sentence; a name fills a cell of its own.
            value in cell if name == "general-tolerance-mm" else value == cell
            for cell in drawing.title_cells
        ):
            found.append(f"title block: {name} {value!r} is not shown as text")
    if not declared.critical:
        found.append(
            "the expectation file lists no critical dimension: a made part has at least one, "
            "under 'critical', with nominal size, tolerance, datum and inspection method"
        )
    drawn = {item.id: item for item in drawing.dimensions}
    rows = {item.id: item for item in drawing.rows}
    for critical in declared.critical:
        for kind, items in (("dimension", drawn), ("row of the inspection table", rows)):
            item = items.get(critical.id)
            if item is None:
                found.append(f"critical dimension {critical.id!r} has no {kind} in the drawing")
                continue
            for difference in item.same_numbers(critical):
                found.append(f"{kind} {critical.id!r}: {difference}")
    found += _text_problems(drawing)
    extra = sorted(set(drawn) - {c.id for c in declared.critical})
    if extra:
        found.append(
            f"the drawing dimensions {', '.join(extra)} with a tolerance that the expectation "
            "file does not list under 'critical'"
        )
    return found


def dxf_entities(data: bytes) -> int:
    """How many drawn entities the ENTITIES section of an ASCII DXF file holds."""
    lines = [line.strip() for line in data.decode("latin-1").splitlines()]
    count, inside = 0, False
    for code, value in zip(lines[0::2], lines[1::2], strict=False):
        if code == "2" and value == "ENTITIES":
            inside = True
        elif code == "0" and value == "ENDSEC":
            inside = False
        elif (
            inside
            and code == "0"
            and value in ("LINE", "CIRCLE", "ARC", "POLYLINE", "LWPOLYLINE", "SPLINE", "ELLIPSE")
        ):
            count += 1
    return count


def check(ctx: Context, model: Path) -> CaseResult:
    from . import cad  # local import: cad imports this module

    declared = expectations.load(model)
    name = model.stem + SUFFIX
    data = _from_generator(ctx, model, name, "dimensioned drawing")
    try:
        drawing = parse(data.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise CheckFailed(f"{name}: not UTF-8 text (byte {exc.start})") from exc
    except DrawingError as exc:
        raise CheckFailed(f"{name}: {exc}") from exc
    try:
        basis_id = str(spec.load(ctx.root)["basis_id"])
    except (spec.SpecError, KeyError) as exc:
        raise CheckFailed(f"the identifier of the design basis cannot be read: {exc}") from exc
    found = [f"{name}: {problem}" for problem in problems(drawing, declared, model.stem, basis_id)]
    detail = (
        f"{name}: {len(declared.critical)} critical dimensions drawn and in the inspection "
        f"table, {len(drawing.sizes)} plain dimensions; title block {declared.material}, {declared.process}, {basis_id}"
    )
    if declared.process in DXF_PROCESSES:
        flat = model.stem + ".dxf"
        try:
            outline = _from_generator(ctx, model, flat, "flat outline (DXF)")
        except CheckFailed as exc:
            found.append(str(exc))
        else:
            wrong = cad.not_of_its_kind(flat, outline)
            if wrong:
                found.append(wrong)
            elif dxf_entities(outline) == 0:
                found.append(f"{flat}: its ENTITIES section holds no outline")
            else:
                detail += f"; {flat} with {dxf_entities(outline)} entities"
    if found:
        raise CheckFailed("\n".join(found))
    return CaseResult(detail)
