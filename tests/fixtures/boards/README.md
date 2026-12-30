# Board fixtures for the hwcheck self-tests

None of this is a board of the device: parts and values are made up. Each folder is a complete, small example of a board that `pcblib.writer` wrote, and the worked examples of [docs/VERIFICATION.md](../../../docs/VERIFICATION.md) point here. The tests copy a folder into a scratch repository under `pcb/` and run the gate on it.

| Folder | Shows | Committed beside the generator |
|---|---|---|
| `rc_lowpass/` | two layers, surface-mount parts, two headers, a via | schematic, board, project file, the library of the board (`rc_lowpass.kicad_sym`, `rc_lowpass.pretty/`), the two library tables, the fabrication set `fab/` |
| `rc_lowpass/sim/` | the testbench of that circuit and its limits (`hwcheck.yaml`); the filter itself is one function in `rc_lowpass/circuit.py`, which the generators of the board and of the testbench both call | the testbench schematic with its library |
| `regulator/` | a through-hole power device, a turned part, vias and a ground plane | as for `rc_lowpass/` |

Both boards pass KiCad's ERC and DRC with nothing reported, the comparison of board and schematic included, and name no library outside their folder.

Regenerate everything after a change of a generator or of `pcb/_lib` (the fabrication sets need `kicad-cli`):

```bash
python -m hwcheck regen tests/fixtures
```

`tests/harness/test_regen.py` fails when a committed file is not what its generator or the export writes.
