"""Process rules: what each way of making a part can hold.

An expectation file names the ``process`` of its part. For every process this
module gives the smallest wall, the smallest feature and the tightest general
tolerance that may be asked of it, and which outputs a part made that way
needs beside its model before it is finished.

These are lower bounds for a first check, not a quotation. A drawing that
meets them can still be refused by a shop; a drawing that does not meet them
is not sent to one. They are not design numbers of the device and so do not
come from the design basis: each one names its source.

Evidence of a value: ``L`` is a page that was opened, with its address and
the day it was read; ``E`` is an engineering estimate, with its reasoning.
No value here was measured on a part of this project.
"""

from __future__ import annotations

import dataclasses

# Outputs a part can declare, and the file names that satisfy each one
# (``<model>`` is the name of the .scad file without its suffix).
OUTPUTS: dict[str, tuple[str, ...]] = {
    # a dimensioned drawing: views, dimensions, tolerances
    "drawing": (".drawing.pdf", ".drawing.svg"),
    # a solid model that a CAM program reads
    "step": (".step", ".stp"),
    # a flat outline for cutting
    "dxf": (".dxf",),
    # a committed mesh, where the print service wants a file and not a render
    "stl": (".stl",),
}

_NETWORK = "Protolabs Network (Hubs) knowledge base"
_READ = "read 2026-12-29"


@dataclasses.dataclass(frozen=True)
class Limit:
    """One lower bound, in millimetres, with where it comes from."""

    value_mm: float
    evidence: str  # "L" or "E"
    source: str


@dataclasses.dataclass(frozen=True)
class ProcessRule:
    key: str
    title: str
    made: bool  # False: bought as it is, no rule applies
    min_wall: Limit | None
    min_feature: Limit | None
    tolerance: Limit | None  # the tightest general tolerance (+-) that may be asked
    # A part is finished only when one of these outputs lies beside its model.
    finished_needs: tuple[str, ...] = ()


PROCESSES: dict[str, ProcessRule] = {
    rule.key: rule
    for rule in (
        ProcessRule(
            key="fdm",
            title="fused filament printing",
            made=True,
            min_wall=Limit(
                0.8,
                "L",
                f"{_NETWORK}, introduction to FDM printing: smallest wall 0.8 to 1 mm on a desktop "
                "machine, 1 mm on an industrial one "
                f"(https://www.hubs.com/knowledge-base/introduction-fdm-3d-printing/, {_READ})",
            ),
            min_feature=Limit(
                0.8,
                "E",
                "two tracks of a 0.4 mm nozzle; the same page gives the nozzle as 'commonly 0.4 "
                "to 0.5 mm' and sets no feature size, so this is an estimate",
            ),
            tolerance=Limit(
                0.5,
                "L",
                f"{_NETWORK}, same page: +-0.5 % with a lower limit of +-0.5 mm on a desktop "
                "machine (its second table says +-1.0 mm; industrial machines +-0.2 mm) "
                f"(https://www.hubs.com/knowledge-base/introduction-fdm-3d-printing/, {_READ})",
            ),
        ),
        ProcessRule(
            key="sls",
            title="laser-sintered polyamide",
            made=True,
            min_wall=Limit(
                0.8,
                "L",
                f"{_NETWORK}, page on designing parts for SLS printing: smallest wall 0.8 mm in "
                "PA12, 2.0 mm in carbon-filled polyamide "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-sls-3d-printing/, {_READ})",
            ),
            min_feature=Limit(
                0.8,
                "L",
                f"{_NETWORK}, same page: pins and protrusions 0.8 mm or more; holes larger than "
                "1.5 mm "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-sls-3d-printing/, {_READ})",
            ),
            tolerance=Limit(
                0.3,
                "L",
                f"{_NETWORK}, same page: +-0.3 % with a lower limit of +-0.3 mm "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-sls-3d-printing/, {_READ})",
            ),
        ),
        ProcessRule(
            key="cnc-plastic",
            title="milled plastic or laminate",
            made=True,
            min_wall=Limit(
                1.0,
                "L",
                f"{_NETWORK}, page on designing parts for CNC machining: wall in plastics 1.5 mm "
                "recommended, 1.0 mm feasible "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/, {_READ})",
            ),
            min_feature=Limit(
                1.0,
                "L",
                f"{_NETWORK}, same page: holes of any diameter above 1 mm are feasible; tools "
                "below 2.5 mm count as micro-machining "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/, {_READ})",
            ),
            tolerance=Limit(
                0.02,
                "L",
                f"{_NETWORK}, same page: +-0.1 mm typical, +-0.02 mm feasible; the page does not "
                "separate plastics, which move with temperature and moisture: ask the shop "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/, {_READ})",
            ),
            finished_needs=("drawing", "step"),
        ),
        ProcessRule(
            key="cnc-metal",
            title="milled metal",
            made=True,
            min_wall=Limit(
                0.5,
                "L",
                f"{_NETWORK}, page on designing parts for CNC machining: wall in metals 0.8 mm "
                "recommended, 0.5 mm feasible "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/, {_READ})",
            ),
            min_feature=Limit(
                1.0,
                "L",
                f"{_NETWORK}, same page: holes of any diameter above 1 mm are feasible; tools "
                "below 2.5 mm count as micro-machining "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/, {_READ})",
            ),
            tolerance=Limit(
                0.02,
                "L",
                f"{_NETWORK}, same page: +-0.1 mm typical, +-0.02 mm feasible "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/, {_READ})",
            ),
            finished_needs=("drawing", "step"),
        ),
        ProcessRule(
            key="turned",
            title="turned on a lathe",
            made=True,
            min_wall=Limit(
                0.5,
                "L",
                "Protolabs, design guidelines for CNC turning: walls thinner than 0.51 mm "
                "typically do not survive machining (https://www.protolabs.com/services/"
                f"cnc-machining/cnc-turning/design-guidelines/, {_READ})",
            ),
            min_feature=Limit(
                0.5,
                "L",
                "Protolabs, same page: smallest outside groove 0.5 mm in aluminium and brass "
                "(1.2 mm in other metals); smallest hole on the axis 1 mm "
                "(https://www.protolabs.com/services/cnc-machining/cnc-turning/"
                f"design-guidelines/, {_READ})",
            ),
            tolerance=Limit(
                0.02,
                "L",
                f"{_NETWORK}, page on designing parts for CNC machining: +-0.02 mm feasible; "
                "Protolabs gives +-0.13 mm as its typical turning tolerance, so a value "
                "below that is a special request "
                f"(https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/, {_READ})",
            ),
            finished_needs=("drawing", "step"),
        ),
        ProcessRule(
            key="wire-edm",
            title="cut by wire erosion",
            made=True,
            min_wall=Limit(
                0.25,
                "E",
                "one diameter of the common 0.25 mm wire; a design guide that gives 0.25 mm over "
                "a span of 127 mm was named by a search but its page could not be opened "
                "(UNVERIFIED)",
            ),
            min_feature=Limit(
                0.3,
                "E",
                "a slot cut by a 0.25 mm wire with its spark gap; the opened rule is only "
                "that the wire diameter must be below twice the smallest inside corner radius "
                "(https://en.wikipedia.org/wiki/Rule-based_DFM_analysis_for_electric_"
                f"discharge_machining, {_READ})",
            ),
            tolerance=Limit(
                0.01,
                "E",
                "the +-0.01 to 0.02 mm that the design-basis memo on manufacturability takes "
                "for a wire-cut jig (system memo, section 4.11.1, itself an estimate); no shop "
                "page was opened for it",
            ),
            finished_needs=("drawing", "step"),
        ),
        ProcessRule(
            key="laser-cut",
            title="cut from sheet by laser",
            made=True,
            min_wall=Limit(
                1.0,
                "E",
                "a web between two cuts as wide as the thinnest common sheet; the opened pages "
                "give the web only per material",
            ),
            min_feature=Limit(
                0.6,
                "L",
                "Protolabs, design guidelines for sheet metal fabrication: a hole or slot at "
                "least as wide as the sheet is thick, and the thinnest sheet is 0.61 mm "
                "(https://protolabs.com/services/sheet-metal-fabrication/design-guidelines, "
                f"{_READ}); SendCutSend accepts half the thickness "
                f"(https://sendcutsend.com/guidelines/laser-cutting/, {_READ})",
            ),
            tolerance=Limit(
                0.13,
                "L",
                "Protolabs, same page: +-0.13 mm between cut features of one surface in sheet "
                "below 3.3 mm, +-0.38 mm above "
                "(https://protolabs.com/services/sheet-metal-fabrication/design-guidelines, "
                f"{_READ})",
            ),
            finished_needs=("dxf", "drawing"),
        ),
        ProcessRule(
            key="sheet-metal",
            title="cut and bent sheet metal",
            made=True,
            min_wall=Limit(
                0.6,
                "L",
                "Protolabs, design guidelines for sheet metal fabrication: sheet from 0.61 mm "
                "to 6.35 mm "
                "(https://protolabs.com/services/sheet-metal-fabrication/design-guidelines, "
                f"{_READ})",
            ),
            min_feature=Limit(
                1.0,
                "L",
                "Protolabs, same page: a notch at least as wide as the sheet is thick and never "
                "below 1.02 mm; a hole at least as wide as the sheet is thick "
                "(https://protolabs.com/services/sheet-metal-fabrication/design-guidelines, "
                f"{_READ})",
            ),
            tolerance=Limit(
                0.25,
                "L",
                "Protolabs, same page: +-0.25 mm from a bend to an edge in sheet below 3.3 mm "
                "(+-0.13 mm between cut features, +-0.76 mm across three bends) "
                "(https://protolabs.com/services/sheet-metal-fabrication/design-guidelines, "
                f"{_READ})",
            ),
            finished_needs=("dxf", "drawing"),
        ),
        ProcessRule(
            key="cast",
            title="cast resin (filled epoxy in a mould)",
            made=True,
            min_wall=Limit(
                1.0,
                "E",
                "a filled epoxy has to flow around the part without voids; no page was opened "
                "for it, and the value is to be confirmed by a trial casting",
            ),
            min_feature=Limit(
                0.5,
                "E",
                "half the smallest wall, for a rib or groove that the filled resin still wets; "
                "no page was opened for it",
            ),
            tolerance=Limit(
                0.1,
                "E",
                "the +-0.1 mm that the design-basis memo on manufacturability takes for a cast "
                "coil former (system memo, section 4.11.1, itself an estimate)",
            ),
        ),
        ProcessRule(
            key="bought",
            title="bought as it is",
            made=False,
            min_wall=None,
            min_feature=None,
            tolerance=None,
        ),
    )
}


def names() -> str:
    return ", ".join(PROCESSES)


def _mm(value: float) -> str:
    return f"{value:g}"


def problems(
    process: str,
    tolerance_mm: float | None,
    min_wall_mm: float | None,
    min_feature_mm: float | None,
    walls: list[tuple[str, float]],
) -> list[str]:
    """What the rule of ``process`` finds wrong with the declared values.

    ``walls`` holds ``(label, min_mm)`` for every wall line of the file.
    Values that are ``None`` were refused before and are not judged here.
    """
    rule = PROCESSES[process]
    found: list[str] = []
    if not rule.made:
        return found
    if tolerance_mm is not None and tolerance_mm < rule.tolerance.value_mm:
        found.append(
            f"'tolerance_mm' {_mm(tolerance_mm)} is tighter than {process} holds "
            f"({_mm(rule.tolerance.value_mm)} mm): {rule.tolerance.source}"
        )
    if min_wall_mm is not None and min_wall_mm < rule.min_wall.value_mm:
        found.append(
            f"'min_wall_mm' {_mm(min_wall_mm)} is below the smallest wall of {process} "
            f"({_mm(rule.min_wall.value_mm)} mm): {rule.min_wall.source}"
        )
    if min_feature_mm is not None and min_feature_mm < rule.min_feature.value_mm:
        found.append(
            f"'min_feature_mm' {_mm(min_feature_mm)} is below the smallest feature of {process} "
            f"({_mm(rule.min_feature.value_mm)} mm): {rule.min_feature.source}"
        )
    for label, min_mm in walls:
        if min_mm < rule.min_wall.value_mm:
            found.append(
                f"{label}: min_mm {_mm(min_mm)} is below the smallest wall of {process} "
                f"({_mm(rule.min_wall.value_mm)} mm): {rule.min_wall.source}"
            )
        elif min_wall_mm is not None and min_mm < min_wall_mm:
            found.append(
                f"{label}: min_mm {_mm(min_mm)} is below 'min_wall_mm' {_mm(min_wall_mm)}, "
                "the smallest wall the file declares"
            )
    return found
