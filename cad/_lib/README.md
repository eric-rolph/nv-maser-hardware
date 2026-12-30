# cad/_lib: what every CAD generator shares

Owner package: `hw-gate`

| | |
|---|---|
| Unit | all units |
| State | the drawing sheet and the route through the solid kernel are written and tested on fixtures; no part of the device uses them yet |
| Requirements to meet | REQ-SYS-009 |

Only the owner package writes in this folder; a later owner of the shared files may extend it. It is installed as the Python package `cadlib` (see `pyproject.toml`), so a generator imports it by that name. It holds no design number: a generator passes in what it reads from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

| Module | For | Names a generator uses |
|---|---|---|
| `cadlib.drawing` | the dimensioned drawing of any made part, as an SVG sheet in the form the gate reads; a flat outline as DXF | `Sheet`, `Sheet.view`, `View.rect`, `View.circle`, `View.polyline`, `View.line`, `View.edges`, `View.hatch`, `View.datum`, `View.dimension`, `View.diameter` (a tolerance of its own), `View.size`, `View.size_diameter` (the general tolerance holds), `Sheet.note`, `Sheet.write`, `write_dxf` |
| `cadlib.brep` | the route of machined parts through the solid kernel (build123d, optional group `cad`): STEP file and mesh, projected views, sections | `export`, `view_edges`, `section_loops` |

These names are stable: a design package may rely on them. A helper that two packages would otherwise both write belongs here; a helper for one part belongs in the folder of that part.

Complete examples to copy: [tests/fixtures/cad](../../tests/fixtures/cad/README.md) (`block/` for a printed part, `plate/` for a machined part, `shim/` for a part cut from sheet).

## When it is finished

The library is finished for a part when the generator of that part writes its drawing (and, if it is machined, its STEP file) through it and the cases `::drawing` and `::step` of the part pass.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
