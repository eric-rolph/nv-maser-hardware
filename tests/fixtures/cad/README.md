# CAD fixtures for the hwcheck self-tests

None of this is a part of the device: the sizes are made up. Each folder is a complete, small example of one route, and the worked examples of [docs/VERIFICATION.md](../../../docs/VERIFICATION.md) point here. The tests copy a folder into a scratch repository under `cad/` and run the gate on it.

| Folder | Route | Committed beside the generator |
|---|---|---|
| `block/` | printed part, OpenSCAD | `block.scad`, `block.drawing.svg`, `block.expect.yaml` |
| `plate/` | machined part, solid kernel (build123d) | `plate.step`, `plate.drawing.svg`, `plate.expect.yaml`; the mesh `plate.stl` is written in every run and not committed |
| `shim/` | part cut from sheet, OpenSCAD | `shim.scad`, `shim.drawing.svg`, `shim.dxf`, `shim.expect.yaml` |
| `assemblies/pair/` | assembly: the plate placed over the block | `assembly.yaml` |
| `stack/` | stack whose thicknesses are keys of the design basis | `head.stack.yaml` |

Regenerate the committed outputs after a change of a generator or of `cad/_lib`:

```bash
python tests/fixtures/cad/block/generate_block.py
python tests/fixtures/cad/plate/generate_plate.py
python tests/fixtures/cad/shim/generate_shim.py
```

`tests/harness/test_fixtures_cad.py` fails when a committed output is not what its generator writes.
