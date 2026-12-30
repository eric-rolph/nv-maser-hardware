"""cadlib: what every CAD generator of this repository shares.

``cadlib.drawing``
    the sheet of a dimensioned drawing: views, dimensions with tolerance,
    datum and inspection method, sections, the title block, the inspection
    table, and a flat outline as DXF. Pure Python; used by the generators of
    OpenSCAD parts and of parts of the solid kernel alike.
``cadlib.brep``
    the route of machined parts through the solid kernel (build123d): the
    STEP file with its mesh, projected views and sections for the drawing.
    Needs the optional group ``cad``.

The package is ``cad/_lib`` of the repository, installed under the name
``cadlib`` by ``pyproject.toml``. See ``cad/_lib/README.md``.
"""
