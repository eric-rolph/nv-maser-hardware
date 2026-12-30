# AGENTS.md — NV Maser Hardware Build

> [!WARNING]
> **Note of 2026-12-29: this page describes a concept that has been retired. Read this first.**
>
> - **This is a research design, not a medical device.** Nothing has been built or measured. No part of it may touch a person before the gate of the design basis has been met and recorded.
> - **The maser is not in the head and gives no imaging benefit.** The design is now three units: a head that images with a conventional receiver, a base unit, and a maser research module in its own chassis that stands apart from the head and is not in the imaging path. The maser that this page puts into the probe could not have worked at its operating point.
> - **The numbers below are superseded by the vendored design basis**, [`spec/design_basis.yaml`](spec/design_basis.yaml): operating point, magnets, laser, targets, masses and every hazard figure. Do not order, build or judge a risk from this page. The hazards themselves remain: strong magnets, radio-frequency power, and two Class 4 laser sources in the maser module.
> - **The drawings, boards, firmware and parts lists of the retired concept have been removed.** New ones return in later packages, unit by unit; each folder names the package that owns it. Until then the repository holds the verification gate ([docs/VERIFICATION.md](docs/VERIFICATION.md)), the design basis, the interfaces between the units and the rules for parts lists.
> - **For an agent working here:** design numbers are read from the design basis through `hwcheck.spec`, never from this page. Change only the folders of your own package (each `README.md` names its owner), and run `python -m pytest` before you finish.
> - **How a design is written:** a made part by a generator that writes its model and its dimensioned drawing with `cadlib` (`cad/_lib`), a machined part with its STEP file as well; a board by a generator with `pcblib` (`pcb/_lib`), with its fabrication set; a circuit that must meet a number with a testbench. [docs/VERIFICATION.md](docs/VERIFICATION.md) has a worked example of each to copy. After any change run `python -m hwcheck regen --all` and commit what it changed. What you find wrong outside your folders, or in the design basis, goes into `spec/change-requests/`; never bend a check to pass.
>
> Everything below this note is kept as history until the page is rewritten for the three-unit design. Links below may point to files that were removed.

<!-- hwcheck: history from here -->

> Companion hardware repo for the [`nv-maser-twin`](https://github.com/eric-rolph/nv-maser-twin) digital twin.

---

## 📚 Essential References

| Document | Purpose | When to Consult |
|----------|---------|-----------------|
| **`README.md`** | Full spec table & subsystem breakdown | Start here |
| **`docs/VERIFICATION.md`** | The checks, what they prove, how to add a part | Before changing or adding any design file |
| **nv-maser-twin `README.md`** | Digital twin, physics models, ML controller | Understanding simulation-derived specs |
| **`spec/design_basis.yaml`** | Design numbers in SI units, vendored from the twin's design basis (`spec/SOURCE.json` names the twin commit) | Matching hardware to sim |
| **`docs/research/`** | Literature notes, supplier comparisons | Component selection |
| **`docs/plans/`** | Build phase plans | Before starting any fabrication |

---

## Project Context

This repo covers the **physical construction** of a room-temperature NV diamond maser with active magnetic shimming. The digital twin (separate repo) provides:
- Target B₀ field uniformity and Halbach design
- Microwave cavity specs (Q, mode, coupling)
- Trained shimming controller weights (ONNX)
- Thermal budget and optical pump parameters

**Our job here**: Turn those specs into PCBs, machined parts, firmware, and a working device.

---

## Repository Structure

| Directory | Contents | Toolchain |
|-----------|----------|-----------|
| `pcb/` | KiCad schematics & layouts | KiCad 8 |
| `cad/` | Mechanical designs (Halbach jigs, cavity, mounts) | Python generators → OpenSCAD; FreeCAD / Fusion 360 |
| `firmware/` | MCU source code (shimming controller) | PlatformIO (C/C++) |
| `bom/` | Bills of materials per subsystem | CSV / spreadsheet |
| `assembly/` | Build instructions, wiring diagrams, photos | Markdown / images |
| `calibration/` | Measured field maps, Q measurements | `.npz`, `.csv` |
| `docs/research/` | Literature summaries, vendor comparisons | Markdown |
| `docs/plans/` | Build phase plans, decision logs | Markdown |
| `spec/` | Design basis vendored from the twin, with its hash | YAML, `python -m hwcheck spec` |
| `tools/hwcheck/` | Verification tooling | Python |
| `tests/` | The gate and the list of known defects | pytest |

---

## Workflow

### ACE Workflow (same as twin repo)

1. **Research** (`/research`): Gather datasheets, literature, supplier quotes. Output to `docs/research/`.
2. **Plan** (`/plan`): Create detailed build plan. Output to `docs/plans/`.
3. **Build** (`/build`): Execute one step at a time, updating the plan as we go.
4. **Compact** (`/compact`): Summarize progress, clear context if needed.

### Hardware-Specific Phases

| Phase | Goal | Key Outputs |
|-------|------|-------------|
| **Phase 0** | Component research & selection | `docs/research/`, `bom/` |
| **Phase 1** | Halbach magnet array | `cad/halbach/`, assembly photos |
| **Phase 2** | Shimming electronics | `pcb/`, `firmware/`, bench test data |
| **Phase 3** | Microwave cavity | `cad/cavity/`, measured Q |
| **Phase 4** | Optical pump setup | `bom/optical/`, safety docs |
| **Phase 5** | Diamond integration | ODMR data in `calibration/` |
| **Phase 6** | First masing attempt | Signal chain data |
| **Phase 7** | Active shimming | Controller deployment |
| **Phase 8** | Calibration loop | Data → digital twin retraining |

---

## Verification

Run the gate before every commit. Details: `docs/VERIFICATION.md`.

| Command | What it does |
|---------|--------------|
| `python -m pytest` | Runs every check. A missing external tool is a skip |
| `python -m pytest --require-tools` | The same, as CI runs it: a missing tool is a failure |
| `python -m hwcheck <area>` | One area: `cad`, `pcb`, `firmware`, `bom`, `spec`, `hygiene` or `all` |

Rules:
- **Known defects** are listed in `tests/known_defects.yaml` and show as `xfailed`, each with its audit finding. Delete the entry in the commit that fixes or removes the design. Never add one to get a new design through.
- **Numbers** come from `spec/design_basis.yaml` through `hwcheck.spec.load()`. Never edit that file; replace it with `python -m hwcheck spec vendor`.
- **Generated files** (`.scad`, `.csv`, `bom/SUMMARY.md`) are committed together with the change that alters them. A `.scad` or `.csv` under `cad/` that no generator writes is declared in its folder's `hwcheck.yaml` (`hand_written`), with the reason.
- **Text files** are UTF-8 with LF line endings. Generators write with `encoding="utf-8", newline="\n"`.
- **No personal data**: no user-profile paths and no e-mail addresses in any file.

---

## File Conventions

### PCB (KiCad)
- One KiCad project per board: `pcb/<board-name>/<board-name>.kicad_pro`
- Include schematic (`.kicad_sch`) and layout (`.kicad_pcb`)
- Written by `pcb/<board-name>/generate_board.py` with `pcblib`, which also writes the symbols and footprints that the board uses beside it
- Fabrication set in `pcb/<board-name>/fab/`, exported by `python -m hwcheck regen` and committed
- Parts-list mapping and ERC/DRC settings in `pcb/<board-name>/hwcheck.yaml`

### CAD
- Prefer STEP (`.step`) for interchange, native format for working files
- A dimensioned drawing `<model>.drawing.svg` beside every made part, written by its generator with `cadlib`
- Generators are named `cad/<part>/generate_*.py`; every `<model>.scad` has a `<model>.expect.yaml` beside it (material, bodies, voids, size, mass, parts-list line)

### Firmware
- PlatformIO project structure: `firmware/<project>/platformio.ini`
- Target: ESP32-S3 or STM32H7 (TBD in Phase 0)
- ONNX Runtime Micro for ML inference
- Flash and RAM limits per environment in `firmware/<project>/hwcheck.yaml`; host unit tests in `firmware/<project>/test/` with an `[env:native]`

### BOM
- CSV format: `Part, Manufacturer, MPN, Qty, Source, Unit Price, Notes`
- One BOM file per subsystem: `bom/optical/bom.csv`, `bom/electronics/bom.csv`, etc.
- Made parts have `Custom` as manufacturer; totals are in the generated `bom/SUMMARY.md`

### Calibration Data
- NumPy `.npz` for field maps (compatible with digital twin's data loaders)
- CSV for single measurements (Q, T₂*, linewidth)
- Always include measurement date and conditions in header/filename

---

## Key Design Constraints

| Constraint | Value | Why |
|-----------|-------|-----|
| B₀ = 50 mT | NV ground state ν₋ ≈ 1.47 GHz | Matches cavity design frequency |
| Diamond T_max < 400 K | T₂* degrades above ~400 K | Thermal budget for optical pump |
| Cavity optical access | ≥ 2 mm port | 532 nm pump beam must reach diamond |
| Shim coil current | < 500 mA per coil | Power dissipation & electronics limits |
| Controller latency | < 1 ms inference | Real-time shimming loop |
| Q₀ ≥ 10,000 | Sufficient cooperativity for masing | Cavity QED requirement |

---

## Safety

- **Laser**: Class 4 (532 nm, 2–4 W). Requires interlock, goggles, posted signage.
- **Magnets**: NdFeB N52 — strong enough to pinch fingers, attract tools. Keep away from electronics, credit cards, pacemakers.
- **Microwave**: Low power (~mW level inside cavity), but proper shielding needed.
- **Electrical**: Low voltage (5–24 V), but double-check coil current capacity.

---

## See Also

| Repo | Purpose |
|------|---------|
| [`nv-maser-twin`](https://github.com/eric-rolph/nv-maser-twin) | Digital twin: physics simulation, ML controller, validation |
| This repo | Physical hardware build |
