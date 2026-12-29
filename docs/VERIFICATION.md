# Verification

One command checks everything in this repository that can be checked without building the device:

```bash
python -m pytest
```

It regenerates the drawings, renders them and measures the solids, runs the schematic generators, builds the firmware, lints the parts lists and checks the vendored design basis and the text files. The same checks run one area at a time from the command line (`python -m hwcheck cad`) and in [CI](#ci).

> [!IMPORTANT]
> **A green gate does not mean the design works.** It means the files are consistent with themselves and with what they declare. Most of the designs here have known defects, found in the audit of 2026-12-28. Those show up in every run as expected failures (`xfailed`), each with the audit finding that explains it. See [Known defects](#known-defects).

## Set up

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv venv .venv
uv pip install -e ".[dev]"
```

Then run everything with the environment's interpreter: `.venv/bin/python` on Linux and macOS, `.venv\Scripts\python.exe` on Windows.

Three external programs do the work that Python cannot. Each is found through an environment variable first, then on `PATH`. Nothing else is searched.

| Program | Used for | Environment variable | Names tried on `PATH` |
|---|---|---|---|
| [OpenSCAD](https://openscad.org/) | Rendering `.scad` models to STL | `OPENSCAD` | `openscad`, `openscad-nightly` |
| [KiCad](https://www.kicad.org/) command line | ERC on schematics, DRC on boards | `KICAD_CLI` | `kicad-cli`, `kicad-cli-nightly` |
| [PlatformIO](https://platformio.org/) Core | Building and testing firmware | `PIO` | `pio`, `platformio` |

**A missing program is a SKIP, with the reason, not a pass.** Add `--require-tools` (or set `HWCHECK_REQUIRE_TOOLS=1`) to turn every such skip into a failure. CI does.

Host unit tests of a firmware project need two more programs, `gcc` and `g++`, on `PATH`: see [A firmware project](#a-firmware-project). Without them `::native-tests` is a SKIP in the same way.

The gate was developed with OpenSCAD 2021.01, KiCad 10.0.9 and PlatformIO Core 6.2.0 (platform `ststm32` 20.1.0). The mesh results were also compared with an OpenSCAD nightly (2026.12.27) on both of its backends, CGAL and Manifold: bodies, voids, volumes and sizes are the same on all three.

The lower bounds in `pyproject.toml` are the oldest Python packages the gate passes with. **SKiDL is the sensitive one.** The known defect of the three schematic generators is recorded with the error that SKiDL 2.2 and later stop with (`Can't make a part without a library & part name or a part definition`). SKiDL 2.0 and 2.1 stop earlier, on a name the generators use, and the nine cases would then fail "for a different reason" than recorded. A future SKiDL that words the error differently will do the same, until the boards are replaced and their entries deleted.

Other settings, all optional:

| Variable | Effect |
|---|---|
| `OPENSCAD_ARGS` | Extra arguments for OpenSCAD, for example `--backend=Manifold` on a nightly build |
| `HWCHECK_JOBS` | Parallel jobs for a firmware build. Default: the number of cores, at most 4 |
| `HWCHECK_ROOT` | The repository to check or to load the design basis from. Default: found from the current folder |

## Run

| To do this | Run |
|---|---|
| Run the whole gate | `python -m pytest` |
| Run it as CI does | `python -m pytest --require-tools` |
| Run one area | `python -m hwcheck cad` (or `pcb`, `firmware`, `bom`, `spec`, `hygiene`, `all`) |
| Run the cases of one file | `python -m hwcheck cad -k probe_housing` |
| See the measured values of passing cases too | `python -m hwcheck cad -v` |
| Get the results as data | `python -m hwcheck pcb --json` |

Every check is a **case** with a fixed name, such as `cad/probe-housing/probe_housing.scad::bodies`. pytest and `python -m hwcheck` run the same cases. The cases are found from the files: add a model and its cases appear. Files are found by their names as this guide writes them, in lower case, on Windows as on Linux: `PART.SCAD` is not a model, and `cad::generated-files` tells you to rename it.

A run sorts every case into one of these:

| Result | Meaning |
|---|---|
| passed | The artefact meets the check |
| xfailed | It fails exactly as a known defect says. The summary line gives the audit finding |
| skipped | The program the check needs is not installed. The summary line says which |
| failed | Everything else: a new failure, a known defect that failed for a different reason, a known defect that now passes, or a missing program under `--require-tools` |

The checks write nothing into the repository: generators, renders, KiCad and firmware builds all work in a scratch folder that is removed afterwards. Outside the repository the programs keep what they always keep in the user's own folders: PlatformIO its packages and caches, KiCad its settings, and SKiDL a folder for its library cache, which it creates on first use.

The tests in `tests/harness/` check the harness itself, on small made-up repositories. Most use stand-ins for the three programs and run anywhere. A few run the real OpenSCAD and kicad-cli on tiny fixtures; they are skipped, or fail under `--require-tools`, when the program is missing.

## What each check proves

### cad

| Case | Proves | Does not prove |
|---|---|---|
| `<generator>::content` | Run now, the generator writes the same content as the committed files. Every file it writes that is committed beside it is compared, and a `.scad` or `.csv` file it writes must be committed. Nobody edited an output by hand or forgot to regenerate | That the numbers in the generator are right |
| `<generator>::byte-identical` | The files come out byte for byte the same on Windows and on Linux or macOS: LF line endings, written with an explicit `newline` and `encoding`. The check notes how the generator opens its files, so it gives the same verdict on either system | – |
| `<generator>::spec-source` | The generator imports `hwcheck.spec`, so it is wired to the design basis | That every number comes from there. A generator can import the loader and still type numbers in |
| `cad::generated-files` | Every `.scad` and `.csv` file under `cad/` is written by one of the generators in this run, or is declared hand-written with a reason. A drawing that a changed or removed generator left behind is caught | That a hand-written file is right. Nothing regenerates it |
| `<model>::expectations` | A valid expectation file lies beside the model | – |
| `<model>::render` | OpenSCAD renders the model within the time limit, with no warning | – |
| `<model>::watertight` | The surface is closed and consistently oriented | – |
| `<model>::bodies` | The model is the declared number of separate solids. Two parts that are meant to be one but do not touch are caught | That one body is strong enough where it joins |
| `<model>::enclosed_voids` | No cavity is sealed inside the solid, so every pocket and channel can be reached | That the opening is large enough for what must go in. Declare a clear path for that |
| `<model>::bounding_box_mm`, `::volume_cm3`, `::mass_g` | Size, volume and mass (volume times the declared density) are as declared | The mass of anything that is not drawn: magnets, windings, fasteners |
| `<model>::fits_within_mm` | The part is no larger than the space it is declared to go into | That it fits in the assembly. Only the three overall dimensions are compared |
| `<model>::clear_path:<id>` | A straight line (or a bundle of nine lines around it, with `radius_mm`) from one point to another meets no material. Use it for an insertion path, a bore or a beam | Clearance for a shape other than a round bundle, or along a curved path |
| `<model>::wall:<id>` | A straight probe line passes through at least the declared thickness of material | Wall thickness anywhere else |

The gate runs every generator, here and under pcb, in Python's UTF-8 mode (`PYTHONUTF8=1`), whatever the shell that started it has set. What a generator reads and writes as text is then the same on every system, so `::content` gives the same verdict everywhere. A generator that names no `encoding` still fails `::byte-identical`: run by hand on a Windows machine it would write that machine's code page.

The mesh checks look at the rendered solid alone. They cannot see whether a part fits its neighbours, carries its loads, or can be made by a given process.

### pcb

| Case | Proves | Does not prove |
|---|---|---|
| `<generator>::netlist` | The schematic generator runs without an exception and writes a netlist with components and at least one net that joins two pins | That the circuit is right |
| `<generator>::footprints` | Every component in the netlist names a footprint, so the netlist can go to layout | That the footprint is the right one |
| `<generator>::spec-source` | As for cad | As for cad |
| `<schematic>::erc` | KiCad's electrical rules check reports no error. All violations are returned as data | Anything KiCad's rules do not cover |
| `<board>::drc` | KiCad's design rules check reports no error, including the comparison with the schematic when one lies beside the board | Manufacturability beyond the rules set in the board file |

A violation that the designer **excluded in KiCad** does not fail either case, as it does not in KiCad itself. It is not counted as an error or a warning. The summary line counts the exclusions apart, `python -m hwcheck pcb -v` lists each one with the reason typed in KiCad (or says that none was given), and the returned data marks it with `excluded` and `comment`. So the gate does not prove that an exclusion is justified: read the reasons. A board that should have none sets `fail_on: [error, exclusion]`.

Netlists are not compared byte for byte: SKiDL writes a date and random tags into them.

### firmware

| Case | Proves | Does not prove |
|---|---|---|
| `<project>::limits` | The project declares a flash and a RAM limit for every environment that targets a device | – |
| `<project>::build:<env>` | `pio run` builds the environment from a clean workspace | That the firmware works |
| `<project>::size:<env>` | Flash and RAM use, as PlatformIO reports them, are within the limits | Stack and heap use at run time |
| `<project>::native-tests` | The project has host unit tests and they pass with `pio test -e native` | What the tests do not cover |

PlatformIO resolves and downloads platforms and libraries by itself. That is the only place where a check reaches the network.

### bom

| Case | Proves | Does not prove |
|---|---|---|
| `<parts list>::lint` | The seven columns are there; every line has a part name, a positive quantity and a price that is a number and not negative; every bought line has a manufacturer part number and a vendor | That a part number exists, is in stock or is the right part. Nothing is looked up |
| `bom::totals` | [bom/SUMMARY.md](../bom/SUMMARY.md) holds the totals that the files give today | That the prices are current, or that every subsystem has a parts list |
| `<model>::bom` | The parts-list lines that the model's expectation file names exist, buy enough, and contain the words given for them (a material, say) | That the line describes the part correctly in every other respect |
| `<generator>::bom` | Every component of the board's netlist maps to a parts-list line that buys enough of it, and every line is placed on the board or declared off it | That the mapped part suits the circuit |

### spec

| Case | Proves | Does not prove |
|---|---|---|
| `spec::vendored-copy` | `spec/design_basis.yaml` has the SHA-256 recorded in `spec/SOURCE.json`: it is the copy that was vendored, unedited | That it is the twin's current version. Compare the recorded commit with the twin |
| `spec::loads` | The copy is a YAML mapping that `hwcheck.spec.load()` returns | That its numbers are right |
| `spec::design-basis` | The copy is a design basis, not the stand-in that marks itself `placeholder: true` | That it is complete |

### hygiene

| Case | Proves |
|---|---|
| `hygiene::gitattributes` | `.gitattributes` pins LF for text and marks the binary types |
| `hygiene::line-endings` | No text file holds a carriage return |
| `hygiene::utf-8` | Every text file is UTF-8 without a byte-order mark |
| `hygiene::user-profile-paths` | No file names a folder inside somebody's user profile |
| `hygiene::e-mail-addresses` | No file holds an e-mail address |

Hygiene looks at the files git tracks and at new files it would add. It does not look for names of people or for secrets.

A file is text unless `.gitattributes` marks its type as binary or it holds NUL bytes. The patterns are compared without regard to case on every system, so `PART.STL` is an `*.stl`. Text in UTF-16 or UTF-32 holds NUL bytes and is text all the same: a file that starts with one of their byte-order marks, or that holds NUL bytes although its name says text (`.md`, `.csv`, `.py` and the like), fails `hygiene::utf-8`, and the other cases read it like any text file. Windows PowerShell 5 writes UTF-16 when output is redirected with `>`.

## Known defects

[tests/known_defects.yaml](../tests/known_defects.yaml) lists the cases that fail today for a reason recorded in the audit of 2026-12-28 (`docs/audit/2026-12-28/` in the twin repository). pytest marks each one

```
xfail(strict=True, reason="AUDIT: <finding title>; replaced by a later package")
```

The list cannot hide anything:

- **An entry names one case and a pattern.** The failure message must match the pattern. A failure for any other reason is a plain failure.
- **Strict.** When the case passes, the gate fails until the entry is deleted.
- **No stale entries.** When the artefact is removed, `tests/test_known_defects.py` fails until the entry is deleted.
- **No cover for a missing program.** Under `--require-tools` a missing program fails the case, listed or not.

When you fix or replace a design, delete its entries in the same commit. Do not add an entry for a new design: fix the design, or leave the case failing.

Which audit findings show up, and which the gate cannot see, is listed under [Audit findings and the gate](#audit-findings-and-the-gate).

## Add or change something

### A CAD generator

Name it `cad/<part>/generate_<something>.py`. It is found by that name. The gate runs it and compares what it writes with the committed files, so:

- Accept `--out-dir <folder>` and write there; default to the generator's own folder. A generator whose source mentions `--out-dir` is run in place and told to write into a scratch folder, which is also its current directory. Any other generator is copied to a scratch folder with its neighbours and run there.
- Find files that the generator reads through `Path(__file__)`, not through the current directory.
- Write text with `encoding="utf-8", newline="\n"`. For CSV, open the file with `newline=""` and pass `lineterminator="\n"` to `csv.writer`.
- Take dimensions from the design basis: `from hwcheck import spec`, then `spec.load().value("plate_cube_edge_m")`. The design basis is in SI units, so a length is in metres; drawings and expectation files here are in millimetres.
- Commit the outputs. After any change, regenerate and commit them together.

A generator that needs no number from the design basis says so in a comment, with the reason: `# hwcheck: no-spec -- <reason>`.

**What counts as generated:** every `.scad` and `.csv` file under `cad/`, at any depth and whatever the case of its suffix. Each one must be written by a generator when the gate runs them all. A file that no generator writes fails `cad::generated-files`. Delete it, or, if it really is drawn or typed by hand, declare it in a `hwcheck.yaml` in its folder, with the reason:

```yaml
hand_written:
  bracket.scad: drawn by hand, it has no parameters
```

A declaration for a file that a generator does write, or for a file that is not there, fails the same case.

### A model

Put `<model>.expect.yaml` beside `<model>.scad`. Lengths are millimetres.

```yaml
material: polycarbonate         # free text, shown in the report
density_g_cm3: 1.20             # mass = rendered volume x this
tolerance_mm: 0.01              # optional, for the size checks (default 0.01)
render_timeout_s: 300           # optional (default 300)
expect:
  watertight: true              # required
  bodies: 1                     # required: separate solids
  enclosed_voids: 0             # required: sealed cavities
  bounding_box_mm: [92.0, 80.0, 132.0]   # required: x, y, z size
  mass_g: [175.0, 195.0]        # required: min, max
  volume_cm3: [150.0, 160.0]    # optional: min, max
  fits_within_mm:               # optional
    size: [100.0, 90.0, 140.0]
    of: the carrying case       # what it has to fit into
  clear_paths:                  # optional
    - id: cable-entry           # lower-case letters, digits, hyphens
      from: [0.0, 0.0, 140.0]
      to: [0.0, 0.0, 100.0]
      radius_mm: 4.0            # optional: checks a bundle of that radius
      why: the cable must pass through the rear cap
  walls:                        # optional
    - id: floor
      from: [0.0, 0.0, -1.0]
      to: [0.0, 0.0, 10.0]
      min_mm: 3.0
      why: the floor must be at least 3 mm under the magnet
bom:                            # the parts-list lines that buy or make this part
  - file: bom/mechanical/housing_bom.csv
    mpn: HOUSING-REV1
    min_qty: 1                  # optional (default 1)
    names: [polycarbonate]      # optional: words the line must contain
```

A model that is not bought or made says why instead: `bom: {waived: "<reason>"}`. A model with no `bom` entry fails its `::bom` case.

Put the end points of a path or a wall line clear of any surface. A point exactly on a face has no defined side.

State what the part **must** be, not what the render happens to give. If a drawing has two bodies where one part is meant, the expectation is `bodies: 1` and the case fails until the drawing is fixed.

### A board

- **Netlist generator:** `pcb/<board>/generate_schematic.py`. Run with the output folder as the current directory (or with `--out-dir`), it writes `<name>.net` there. Give every component a footprint. A `MPN` field on a component ties it to the parts list.
- **KiCad files:** `pcb/<board>/<board>.kicad_sch` and `<board>.kicad_pcb`, named like the `.kicad_pro`. ERC and DRC run on those top-level files. Sub-sheets are checked through their parent.
- **Declarations:** `pcb/<board>/hwcheck.yaml`, all optional:

```yaml
bom:
  file: bom/electronics/coil_board_bom.csv
  mpn_field: MPN                 # netlist field with the part number (default MPN)
  parts:                         # for components without that field: value -> part number
    "100n": GRM188R71C104KA01D
    "SPIRAL_6T": null            # null: not a bought part, e.g. printed on the board
  off_board: [COILBOARD-REV1]    # parts-list lines that are not netlist components
erc:
  fail_on: [error]               # add "warning" to fail on warnings too,
                                 # "exclusion" to fail on what was excluded in KiCad
drc:
  fail_on: [error]
```

Without a `bom` section the board has no `::bom` case.

### A firmware project

`firmware/<project>/platformio.ini` makes the folder a project. Every `[env:NAME]` that targets a device is built. Add `firmware/<project>/hwcheck.yaml`:

```yaml
limits:
  NAME:
    flash_bytes: 1048576
    ram_bytes: 262144
```

Put host unit tests in `firmware/<project>/test/` and add an `[env:native]` section with `platform = native`. They run with `pio test -e native`. A project with no logic worth testing can say so: `native_tests: {waived: "<reason>"}`.

`pio test -e native` compiles for the machine it runs on, and PlatformIO starts `gcc` and `g++` for that and nothing else. Both must be on `PATH`. On Ubuntu they come with the `build-essential` package, and the GitHub runner has them. **On Windows, install MinGW-w64 and put its `bin` folder on `PATH`**: another compiler, such as clang or Visual C++, is not used. Where they are missing the case is a SKIP that says so, or a failure under `--require-tools`.

### A parts list

`bom/<subsystem>/<name>.csv` with the columns `Part, Manufacturer, MPN, Qty, Source, Unit Price, Notes`. Prices are plain numbers. A part made to a drawing has `Custom` (or a name starting with it) as its manufacturer and needs no part number or vendor.

After any change, rewrite the totals and commit them:

```bash
python -m hwcheck bom --write-summary
```

### The design basis

`spec/design_basis.yaml` is a copy of the file the twin exports to `docs/design-basis/design_basis.yaml`. [spec/SOURCE.json](../spec/SOURCE.json) says which twin commit it was copied from, and when. The header of the file explains its conventions: the keys are flat, the last part of a key names the SI unit, and nothing in it has been built or measured.

```python
from hwcheck import spec

cube_edge_mm = spec.load().value("plate_cube_edge_m") * 1000.0  # the basis is in metres
```

Never edit the copy. When the twin changes its file, replace the copy:

```bash
python -m hwcheck spec vendor --from <twin>/docs/design-basis/design_basis.yaml \
    --commit <twin commit, or "uncommitted"> --date <YYYY-MM-DD>
```

This stores the file with LF line endings and writes `spec/SOURCE.json` with the commit, the date and the SHA-256 of the stored file. `sha256sum spec/design_basis.yaml` gives the same value.

## Line endings

`.gitattributes` makes git store and check out all text with LF on every system. A Windows checkout made before that file existed still holds CRLF, and `hygiene::line-endings` says so. To refresh it, first commit your work: the first command below deletes the affected files from the working folder, and the second writes them back from the index. In Git Bash:

```bash
git ls-files --eol | grep 'w/crlf' | cut -f2 | xargs -r -d '\n' rm --
git checkout-index --all
git add --renormalize .
```

`git status` is clean afterwards and the files hold LF. Run again, the three commands change nothing.

## CI

[.github/workflows/ci.yml](../.github/workflows/ci.yml) runs on `ubuntu-latest`: on a push to `main`, on every pull request, and when started by hand for any other branch (*Actions*, *CI*, *Run workflow*). It installs OpenSCAD from Ubuntu's archive, KiCad from the KiCad project's package archive and PlatformIO with pip, creates the environment with uv as above, and runs `python -m pytest -q --require-tools`.

> [!NOTE]
> The workflow has not run on GitHub yet. The steps that create the environment and run the gate are commands that were run on development machines: with all three programs on Windows, and without OpenSCAD and KiCad on Ubuntu 24.04. The `apt` step that installs OpenSCAD and KiCad was run nowhere: its package and archive names were only checked on the vendors' pages. The install steps and the behaviour of the three programs on the runner are unverified until the first run.

## Audit findings and the gate

Findings of the 2026-12-28 audit that are visible as expected failures:

| Audit finding (area) | Cases |
|---|---|
| No tests, CI, requirements or single source of numbers; generators hard-code text and write platform-dependent line endings (hw-mech) | `::byte-identical` and `::spec-source` of all five CAD generators; `::spec-source` of the three schematic generators; `firmware/shimming-controller::native-tests` |
| Halbach jig cannot be assembled and cannot hold standard bars in the Halbach orientation (hw-mech) | Both bar-insertion paths and the pocket-to-bore wall of `halbach_16seg_jig.scad` and `halbach_24seg_jig.scad` |
| Probe housing renders as two unconnected bodies with an uncapped maser bay; the stack-up puts the sweet spot 8 mm under the skin and the drawn parts already weigh 1.68 kg (hw-mech) | `probe_housing.scad::bodies` |
| Imaging-magnet jig: the centre-block pocket is a sealed internal void, and nothing is designed to hold block forces of 267-399 N (hw-mech) | `marble_3block_jig.scad::enclosed_voids` |
| Gradient plate: winding grooves are sealed voids, the Gy and pre-polarisation features are not drawn, and a 0.35 T pre-polarisation coil is not possible in this plate (hw-mech) | `planar_gradients.scad::enclosed_voids`, `::fits_within_mm` |
| BOM lines contradict the drawings and the electrical ranges, and the largest assemblies have no BOM (hw-mech) | `::bom` of `cavity_1470mhz_tio2.scad`, `planar_gradients.scad`, `marble_3block_jig.scad`, `probe_housing.scad` |
| All three SKiDL generators fail before emitting a netlist, and what they describe is a block diagram (hw-electronics) | `::netlist`, `::footprints` and `::bom` of the three schematic generators |
| Firmware does not build as committed and is configured for a different board than the BOM (hw-electronics) | `firmware/shimming-controller::build:stm32h743vit6`, `::size:stm32h743vit6` |

Two findings of that audit are answered here and need no entry:

- **No total of the parts lists was recorded anywhere** (part of the BOM finding above). `bom::totals` and [bom/SUMMARY.md](../bom/SUMMARY.md) record it.
- **Nothing exported the real design to this repository** (cross-repo: "The twin's canonical config is the superseded placeholder device; the real design lives in script-only dataclasses and nothing exports it to the hardware repo"). The twin now writes its design basis, and `spec/` holds a copy with its hash, checked by the three `spec` cases. That no generator reads it yet is the `::spec-source` failure in the first row.

The gate **cannot** see the other findings of the three hardware-related audit areas. They concern whether the physics and the design are right, not whether the files are consistent, and they need a simulation, a datasheet or a judgement:

- **Operating point and physics:** the 50 mT field below the level anti-crossing, the cavity eigen-equation and resonance frequencies, the masing threshold and cooperativity, spin-cavity detuning and tuning tolerances, the yield figures and the shim-study ridge, shield saturation and stray field, the diamond cut and pump path, the direct NV read-out distance, the noise budget and the maser's share of the SNR.
- **Electrical design:** the Hall-sensor range, placement and matching, the control law, the DAC reference, the multiplexer scan, the loop rate, the missing failsafe, the current-sense range, driver power, RF tune and match values, the frequency plan, trace impedance, and the missing path from the twin to the firmware's control matrix.
- **Documents:** superseded numbers in the build plan, the assembly guide, the READMEs and AGENTS.md, and the calibration reference set and its acceptance rule.

Several of these become checkable once the later packages land: host unit tests against device models make firmware behaviour testable through `::native-tests`, and generators that read `spec/design_basis.yaml` remove the hand-copied numbers.
