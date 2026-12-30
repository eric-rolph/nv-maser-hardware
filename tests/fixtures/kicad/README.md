# KiCad fixtures for the hwcheck self-tests

Hand-written in the KiCad 8 file format, which later KiCad versions read.

| File | What `kicad-cli` reports |
|---|---|
| `clean.kicad_sch` | ERC: nothing |
| `dangling_label.kicad_sch` | ERC: one error, `label_dangling` |
| `excluded_label.kicad_sch` with `excluded_label.kicad_pro` | ERC: the same error, excluded in the project file with a reason (in the form KiCad 10 writes). `kicad-cli` reports it only when asked for exclusions, marked `excluded` |
| `two_tracks.kicad_pcb` | DRC: two warnings, `track_dangling`; no error |
| `clearance.kicad_pcb` | DRC: one error, `clearance` (0.05 mm between two nets), and the two warnings |
