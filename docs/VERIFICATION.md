# Verification

One command checks everything in this repository that can be checked without building the device:

```bash
python -m pytest
```

It checks the vendored design basis, the interfaces between the units, the rules of the parts lists, the layout by unit and the text files. Once drawings, boards and firmware exist again, it also regenerates and renders the drawings, runs KiCad's rule checks, builds the firmware and lints the parts lists. The cases run one area at a time from the command line as well (`python -m hwcheck spec`), and all of it runs in [CI](#ci).

> [!IMPORTANT]
> **A green gate does not mean the design works.** It means the files are consistent with themselves, with what they declare and with the design basis. Nothing in this repository has been built or measured.
>
> **The repository holds no drawing, board, firmware or parts list today.** The designs of the retired concept were removed on 2026-12-29, because they described a device that the design basis no longer builds. New designs arrive unit by unit in later packages; each folder names the package that owns it ([Layout and owners](#layout-and-owners)). Until then most areas of the gate have nothing to check and say so.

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

Host unit tests of a firmware project need two more programs, `gcc` and `g++`, on `PATH`: see [A firmware project](#a-firmware-project).

The gate was developed with OpenSCAD 2021.01, KiCad 10.0.9 and PlatformIO Core 6.2.0. The mesh checks were also compared with an OpenSCAD nightly (2026.12.27) on both of its backends, CGAL and Manifold: bodies, voids, volumes and sizes were the same on all three.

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
| Check the interfaces alone and list them | `python -m hwcheck spec interfaces` |
| Run the design rules alone | `python -m pytest tests/design_rules` |
| Run the cases of one file | `python -m hwcheck cad -k housing` |
| See the measured values of passing cases too | `python -m hwcheck cad -v` |
| Get the results as data | `python -m hwcheck pcb --json` |

Every check is a **case** with a fixed name, such as `cad/head/housing.scad::bodies`. pytest and `python -m hwcheck` run the same cases. The cases are found from the files: add a model and its cases appear. Files are found by their names as this guide writes them, in lower case, on Windows as on Linux: `PART.SCAD` is not a model, and `cad::generated-files` tells you to rename it.

The gate has three layers:

| Layer | Where | Looks at |
|---|---|---|
| Cases | `tests/test_<area>.py`, `python -m hwcheck <area>` | each design file against what it declares, and against the design basis |
| [Design rules](#design-rules) | `tests/design_rules/` | the repository against decisions of the design basis: what is retired, what must not be in the head, who owns which folder |
| Tests of the harness | `tests/harness/` | the gate itself, on small made-up repositories |

A run sorts every case into one of these:

| Result | Meaning |
|---|---|
| passed | The artefact meets the check |
| xfailed | It fails exactly as a known defect says. There is none today: see [Known defects](#known-defects) |
| skipped | The program the check needs is not installed. The summary line says which |
| failed | Everything else: a failure, a missing program under `--require-tools`, or a known defect that fails differently or passes |

The checks write nothing into the repository: generators, renders, KiCad and firmware builds all work in a scratch folder that is removed afterwards. Outside the repository the programs keep what they always keep in the user's own folders: PlatformIO its packages and caches, KiCad its settings.

Most tests in `tests/harness/` use stand-ins for the three programs and run anywhere. A few run the real OpenSCAD and kicad-cli on tiny fixtures; they are skipped, or fail under `--require-tools`, when the program is missing.

## Layout and owners

The design basis has three units, and the repository is laid out by unit. Every folder below holds a `README.md` that names its owner package, the requirements it will meet and when its content is finished. Only the owner package writes in a folder; where a folder is shared, its page names the owner of each file.

| Unit | Drawings | Boards | Firmware and software | Parts lists |
|---|---|---|---|---|
| Head | `cad/head`, `cad/head-magnet` | `pcb/head-frontend`, `pcb/tank-card`, `pcb/gradient-board`, `pcb/e-screen` | – | `bom/head` |
| Base unit | – | `pcb/base-safety`, `pcb/base-gain` | `software/console` | `bom/base-unit` |
| Maser research module | `cad/maser-magnet`, `cad/maser-resonator`, `cad/maser-optics`, `cad/maser-enclosure` | `pcb/maser-driver`, `pcb/maser-interlock` | `firmware/maser-controller` | `bom/maser-module` |
| All units | `cad/test-fixtures` | `pcb/_lib` | – | `bom/test-equipment` |

Beside these: `docs/wiring` (the interfaces and the wiring pages), `docs/sourcing`, `assembly` (guides) and `verification` (bench procedures and the gate before human contact).

The work has to end in something a builder can order or make. So a folder is not finished by a file that passes: **a board without a layout is not finished, and neither is a machined part without a drawing or an exchange file, or a bought module without a wiring page.** The pages of the folders say what each kind needs; the gate checks the part of it that it can ([A model](#a-model), [A board](#a-board)).

## What each check proves

### cad

| Case | Proves | Does not prove |
|---|---|---|
| `<generator>::content` | Run now, the generator writes the same content as the committed files. Every file it writes that is committed beside it is compared, and a `.scad` or `.csv` file it writes must be committed. Nobody edited an output by hand or forgot to regenerate | That the numbers in the generator are right |
| `<generator>::byte-identical` | The files come out byte for byte the same on Windows and on Linux or macOS: LF line endings, written with an explicit `newline` and `encoding`. The check notes how the generator opens its files, so it gives the same verdict on either system | – |
| `<generator>::spec-source` | The generator imports `hwcheck.spec`, so it is wired to the design basis | That every number comes from there. A generator can import the loader and still type numbers in |
| `cad::generated-files` | Every `.scad` and `.csv` file under `cad/` is written by one of the generators in this run, or is declared hand-written with a reason. A drawing that a changed or removed generator left behind is caught | That a hand-written file is right. Nothing regenerates it |
| `<model>::expectations` | A valid expectation file lies beside the model. It names the process and the general tolerance; the tolerance, the declared smallest wall and feature and every wall line are within the [rules of that process](#process-rules) | That a shop will make the part. The rules are lower bounds for a first check, not a quotation |
| `<model>::render` | OpenSCAD renders the model within the time limit, with no warning | – |
| `<model>::watertight` | The surface is closed and consistently oriented | – |
| `<model>::bodies` | The model is the declared number of separate solids. Two parts that are meant to be one but do not touch are caught | That one body is strong enough where it joins |
| `<model>::enclosed_voids` | No cavity is sealed inside the solid, so every pocket and channel can be reached | That the opening is large enough for what must go in. Declare a clear path for that |
| `<model>::bounding_box_mm`, `::volume_cm3`, `::mass_g` | Size, volume and mass (volume times the declared density) are as declared | The mass of anything that is not drawn: magnets, windings, fasteners |
| `<model>::fits_within_mm` | The part is no larger than the space it is declared to go into | That it fits in the assembly. Only the three overall dimensions are compared |
| `<model>::clear_path:<id>` | A straight line (or a bundle of nine lines around it, with `radius_mm`) from one point to another meets no material. Use it for an insertion path, a bore or a beam | Clearance for a shape other than a round bundle, or along a curved path |
| `<model>::wall:<id>` | A straight probe line passes through at least the declared thickness of material, which is never below the smallest wall of the process | Wall thickness anywhere else |
| `<model>::outputs` | Only for a model that declares outputs, or whose process needs one to be finished: the drawing or exchange file lies beside the model and is not empty | That the drawing shows the model as it is now. Nothing regenerates a drawing unless a generator writes it |

The gate runs every generator, here and under pcb, in Python's UTF-8 mode (`PYTHONUTF8=1`), whatever the shell that started it has set. What a generator reads and writes as text is then the same on every system, so `::content` gives the same verdict everywhere. A generator that names no `encoding` still fails `::byte-identical`: run by hand on a Windows machine it would write that machine's code page.

The mesh checks look at the rendered solid alone. They cannot see whether a part fits its neighbours or carries its loads.

### pcb

| Case | Proves | Does not prove |
|---|---|---|
| `<generator>::netlist` | The schematic generator runs without an exception and writes a netlist with components and at least one net that joins two pins | That the circuit is right |
| `<generator>::footprints` | Every component in the netlist names a footprint, so the netlist can go to layout | That the footprint is the right one |
| `<generator>::spec-source` | As for cad | As for cad |
| `<schematic>::erc` | KiCad's electrical rules check reports no error. All violations are returned as data | Anything KiCad's rules do not cover |
| `<board>::drc` | KiCad's design rules check reports no error, including the comparison with the schematic when one lies beside the board | Manufacturability beyond the rules set in the board file |

A violation that the designer **excluded in KiCad** does not fail either case, as it does not in KiCad itself. It is not counted as an error or a warning. The summary line counts the exclusions apart, `python -m hwcheck pcb -v` lists each one with the reason typed in KiCad (or says that none was given), and the returned data marks it with `excluded` and `comment`. So the gate does not prove that an exclusion is justified: read the reasons. A board that should have none sets `fail_on: [error, exclusion]`.

Netlists are not compared byte for byte: a netlist writer may put a date and random tags into them.

The gate does not yet export Gerber, drill and position files from a layout and compare them with committed ones. That case belongs to the package that draws the first board.

### firmware

| Case | Proves | Does not prove |
|---|---|---|
| `<project>::limits` | The project declares a flash and a RAM limit for every environment that targets a device | – |
| `<project>::build:<env>` | `pio run` builds the environment from a clean workspace | That the firmware works |
| `<project>::size:<env>` | Flash and RAM use, as PlatformIO reports them, are within the limits | Stack and heap use at run time |
| `<project>::native-tests` | The project has host unit tests and they pass with `pio test -e native` | What the tests do not cover |

PlatformIO resolves and downloads platforms and libraries by itself. That is the only place where a check reaches the network.

### bom

This repository has parts-list rules, in [bom/RULES.yaml](../bom/RULES.yaml); [bom/README.md](../bom/README.md) explains them for the person who writes a list.

| Case | Proves | Does not prove |
|---|---|---|
| `bom::rules` | The rules file is well formed. Every prohibition in it still stands in the words of its requirement in the design basis, and the volume limit is the number that requirement states. No total over the units lies in `bom/` | That the word patterns of the rules catch every forbidden part: see below |
| `<parts list>::lint` | The header is the one of the rules and the file lies in the folder of a unit. Every line has a part name, a positive quantity, a price that is a number, a currency, the date of the price and a status from the closed list. Every bought line also has a manufacturer part number and a vendor, so it is **orderable**. No line names a part that the design basis keeps out of its unit | That a part number exists, is in stock or is the right part. Nothing is looked up |
| `bom/<unit>::summary` | `bom/<unit>/SUMMARY.md` holds what the files give today: lines, totals per currency, lines per status, and every `unverified` line by name | That the prices are current. A total is as good as the statuses of its lines |
| `<model>::bom` | The parts-list lines that the model's expectation file names exist, buy enough, and contain the words given for them (a material, say) | That the line describes the part correctly in every other respect |
| `<generator>::bom` | Every component of the board's netlist maps to a parts-list line that buys enough of it, and every line is placed on the board or declared off it | That the mapped part suits the circuit |

The rules look for forbidden parts by **words** in the part name, the manufacturer, the part number and the notes. A laser that is called a laser is found. A connector with a steel shell and a neutral name is not: reading the data sheet stays the designer's work, and the bench test of the head (T-V7 of the design basis) is what finally shows it.

A repository without `bom/RULES.yaml` gets the base lint of seven columns and one `bom::totals` case instead. This one must have the file: a [design rule](#design-rules) fails without it.

### spec

| Case | Proves | Does not prove |
|---|---|---|
| `spec::vendored-copy` | `spec/design_basis.yaml` has the SHA-256 recorded in `spec/SOURCE.json`: it is the copy that was vendored, unedited | That it is the twin's current version. Compare the recorded commit with the twin |
| `spec::loads` | The copy is a YAML mapping that `hwcheck.spec.load()` returns | That its numbers are right |
| `spec::design-basis` | The copy is a design basis, not the stand-in that marks itself `placeholder: true` | That it is complete |
| `spec::interfaces` | `docs/wiring/interfaces.yaml` holds the twelve interfaces of the design basis. Every number in it is tied to a key of the basis or to the words of a requirement, and agrees; no number stands in free text | That the choice of a connector or a conductor is a good one. The design basis names no connector |
| `spec::exports` | Only once a bundle has been vendored: every file under `spec/twin_exports/` has the SHA-256 recorded in `spec/EXPORTS.json`, none is missing and none is unrecorded | That the bundle is the twin's current one, or that the simulations behind it are right |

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

## Design rules

`tests/design_rules/` holds what must not come back. These tests are part of `python -m pytest`; they are not `hwcheck` cases, because they judge the repository as a whole and not one file.

| Test file | Rule | From |
|---|---|---|
| `test_layout.py` | No file lies under the twelve removed design folders. The known-defect list is empty. `bom/RULES.yaml` and `docs/wiring/interfaces.yaml` exist. Each of the 26 unit folders has a page that names its owner package, which is a package of the rebuild plan, and requirements that the design basis has | the rebuild plan |
| `test_retired_designs.py` | No signal-chain board, no PCB coil board and no Hall controller exists. No design file under `cad/`, `pcb/`, `firmware/` or `software/` uses a Hall sensor, and none in the imaging path converts frequency. Every item that REQ-SYS-004 keeps out of the head has exactly one rule in `bom/RULES.yaml`, and no parts list holds a forbidden part | REQ-ELE-004, REQ-SHM-007, REQ-ELE-001, REQ-SYS-004 |
| `test_superseded_numbers.py` | No text file names one of four numbers of the retired concept outside a paragraph marked as history | the design basis, section "What changed" |
| `test_banners.py` | The pages that still describe the retired concept carry a dated note at their head: research design, not a medical device, the maser is not in the head and gives no imaging benefit, the numbers are superseded | the system memo of the design basis |
| `test_interfaces_file.py` | The tether, the tank rating, the gradient limit and the shim and lock channels of the interface file are those of the design basis, read from it; changing any one number of the file is found | REQ-SYS-005, REQ-SYS-009 |

Prose may say that a thing is retired: the scan of design files leaves `.md` files out. A design file may not use it.

### Marking a paragraph as history

A text may name a number of the retired concept where it tells the history. It then says so itself:

- `hwcheck: history` anywhere in a paragraph, in a comment of the file's own syntax (`<!-- hwcheck: history -->` in Markdown, `# hwcheck: history` in YAML or Python), marks that paragraph. A paragraph is a run of lines without an empty one.
- `hwcheck: history from here` marks everything after it, to the end of the file or to a line with `hwcheck: history ends`.

Do not mark a paragraph to get a number through. A new page states the numbers of the design basis, and reads them from it.

## Known defects

[tests/known_defects.yaml](../tests/known_defects.yaml) is **empty**. It held 39 cases in 8 groups, each a failure of a design of the retired concept that the audit of 2026-12-28 had recorded (`docs/audit/2026-12-28/` in the twin repository). Those designs were removed, and their entries with them.

**Never add an entry.** A new design that fails a check is fixed, or its case stays failing until it is. The mechanism stays in the gate so that this rule can be checked:

- **An entry would name one case and a pattern.** The failure message must match the pattern; a failure for any other reason is a plain failure.
- **Strict.** When the case passes, the gate fails until the entry is deleted.
- **No stale entries.** When the artefact is removed, `tests/test_known_defects.py` fails until the entry is deleted.
- **No cover for a missing program.** Under `--require-tools` a missing program fails the case, listed or not.

A design rule (`test_layout.py`) fails as soon as the list holds a case.

## Add or change something

### A CAD generator

Name it `cad/<part>/generate_<something>.py`. It is found by that name. The gate runs it and compares what it writes with the committed files, so:

- Accept `--out-dir <folder>` and write there; default to the generator's own folder. A generator whose source mentions `--out-dir` is run in place and told to write into a scratch folder, which is also its current directory. Any other generator is copied to a scratch folder with its neighbours and run there.
- Find files that the generator reads through `Path(__file__)`, not through the current directory.
- Write text with `encoding="utf-8", newline="\n"`. For CSV, open the file with `newline=""` and pass `lineterminator="\n"` to `csv.writer`.
- Take dimensions from the design basis: `from hwcheck import spec`, then `spec.load().value("plate_cube_edge_m")`. The design basis is in SI units, so a length is in metres; drawings and expectation files here are in millimetres. Take tables that a simulation produced (block lists, winding paths) from the vendored exports: `from hwcheck import exports`.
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
material: glass-filled polyamide  # free text, shown in the report
density_g_cm3: 1.22             # mass = rendered volume x this
process: sls                    # required: how the part is made, from the closed list below
tolerance_mm: 0.3               # required: the general tolerance (+-) the drawing asks of that process
min_wall_mm: 2.6                # required for a made part: its smallest wall as designed
min_feature_mm: 1.5             # required for a made part: its smallest slot, hole, rib or pin
outputs: [drawing]              # optional: files that must lie beside the model (see below)
render_tolerance_mm: 0.01       # optional (default 0.01): how closely the render must match the sizes below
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
      min_mm: 3.0               # not below min_wall_mm, and not below the rule of the process
      why: the floor must be at least 3 mm under the magnet
bom:                            # the parts-list lines that buy or make this part
  - file: bom/head/mechanics.csv
    mpn: HOUSING-REV1
    min_qty: 1                  # optional (default 1)
    names: [polyamide]          # optional: words the line must contain
```

The numbers of this example are made up. A real file takes its sizes from the design basis, through its generator.

A model that is not bought or made says why instead: `bom: {waived: "<reason>"}`. A model with no `bom` entry fails its `::bom` case.

Put the end points of a path or a wall line clear of any surface. A point exactly on a face has no defined side.

State what the part **must** be, not what the render happens to give. If a drawing has two bodies where one part is meant, the expectation is `bodies: 1` and the case fails until the drawing is fixed.

`tolerance_mm` is the manufacturing tolerance. `render_tolerance_mm` is something else: how closely the rendered solid must match `bounding_box_mm` and `fits_within_mm`. It stays tight whatever the process, so that a loose manufacturing tolerance cannot hide a drawing that is the wrong size. (Before 2026-12-29 the key `tolerance_mm` had this second meaning and was optional.)

#### Process rules

`process` is one of ten. For each, [tools/hwcheck/rules.py](../tools/hwcheck/rules.py) gives the smallest wall, the smallest feature and the tightest general tolerance that may be asked, each with its source: a page that was read on 2026-12-29, or an engineering estimate marked as such. The values are in that file and nowhere else; the table names the kind of source.

| `process` | Meaning | Source of its limits | Needs to be finished |
|---|---|---|---|
| `fdm` | fused filament printing | a design guide (wall, tolerance); an estimate (feature) | – |
| `sls` | laser-sintered polyamide | a design guide | – |
| `cnc-plastic` | milled plastic or laminate | a design guide | `drawing` or `step` |
| `cnc-metal` | milled metal | a design guide | `drawing` or `step` |
| `turned` | turned on a lathe | two design guides | `drawing` or `step` |
| `wire-edm` | cut by wire erosion | estimates; no page with numbers could be opened | `drawing` or `step` |
| `laser-cut` | cut from sheet by laser | a design guide (feature, tolerance); an estimate (web) | `dxf` or `drawing` |
| `sheet-metal` | cut and bent sheet metal | a design guide | `dxf` or `drawing` |
| `cast` | cast resin in a mould | estimates, to be confirmed by a trial casting | – |
| `bought` | bought as it is | no rule: `tolerance_mm` is the tolerance of the part as sold | – |

A value below the rule fails `::expectations`, and the message names the source. The rules are lower bounds for a first check. They are not design numbers of the device, so they do not come from the design basis, and they were not measured on a part of this project. If a shop quotes a tighter value in writing, change the rule in `rules.py` with that source; do not work around it in one expectation file.

#### Outputs

`outputs` lists the files that must lie beside the model, named after it:

| Output | File beside `<model>.scad` | For |
|---|---|---|
| `drawing` | `<model>.drawing.pdf` or `<model>.drawing.svg` | a dimensioned drawing: views, dimensions, tolerances |
| `step` | `<model>.step` or `<model>.stp` | a solid model that a machining program reads |
| `dxf` | `<model>.dxf` | a flat outline for cutting |
| `stl` | `<model>.stl` | a committed mesh, where a print service wants a file |

A machined, turned or wire-cut part needs `drawing` or `step`, and a laser-cut or bent part needs `dxf` or `drawing`: without it the part cannot be ordered, and `::outputs` fails with "not finished". OpenSCAD exports STL and DXF but no STEP, so the usual way is a generator that writes the dimensioned drawing itself; the gate then compares the committed drawing with what the generator writes (`::content`).

### A board

- **Netlist generator:** `pcb/<board>/generate_schematic.py`. Run with the output folder as the current directory (or with `--out-dir`), it writes `<name>.net` there. Give every component a footprint. A `MPN` field on a component ties it to the parts list.
- **KiCad files:** `pcb/<board>/<board>.kicad_sch` and `<board>.kicad_pcb`, named like the `.kicad_pro`. ERC and DRC run on those top-level files. Sub-sheets are checked through their parent.
- **Declarations:** `pcb/<board>/hwcheck.yaml`, all optional:

```yaml
bom:
  file: bom/head/electronics.csv
  mpn_field: MPN                 # netlist field with the part number (default MPN)
  parts:                         # for components without that field: value -> part number
    "100n": GRM188R71C104KA01D
    "SHIELD": null               # null: not a bought part, e.g. copper of the board itself
  off_board: [FRONTEND-REV1]     # parts-list lines that are not netlist components
erc:
  fail_on: [error]               # add "warning" to fail on warnings too,
                                 # "exclusion" to fail on what was excluded in KiCad
drc:
  fail_on: [error]
```

Without a `bom` section the board has no `::bom` case.

A board is finished when its folder holds schematic, layout and the fabrication outputs that `kicad-cli` exports from the layout. **A board without a layout is not finished.**

### A firmware project

`firmware/<project>/platformio.ini` makes the folder a project. Every `[env:NAME]` that targets a device is built. Add `firmware/<project>/hwcheck.yaml`:

```yaml
limits:
  NAME:
    flash_bytes: 1048576
    ram_bytes: 262144
```

Put host unit tests in `firmware/<project>/test/` and add an `[env:native]` section with `platform = native`. They run with `pio test -e native`. A project with no logic worth testing can say so: `native_tests: {waived: "<reason>"}`.

`pio test -e native` compiles for the machine it runs on, and PlatformIO starts `gcc` and `g++` for that and nothing else. Both must be on `PATH`. On Ubuntu they come with the `build-essential` package, and the GitHub runner has them. **On Windows, install MinGW-w64 and put its `bin` folder on `PATH`**: another compiler, such as clang or Visual C++, is not used.

**What the gate reports on a machine without `gcc` and `g++`:** `<project>::native-tests` is a SKIP whose reason names the missing compiler, and a failure under `--require-tools`. The build and size cases are not affected: they use the cross-compiler that PlatformIO downloads. The machine this gate was developed on has no `gcc`; there the host tests of a firmware project cannot pass and are not counted as passed. CI has both compilers and is where they must pass. Today no firmware project exists, so the area reports one case, `firmware::inventory`, with 0 projects.

### A parts list

`bom/<unit>/<name>.csv` with the header `Part,Manufacturer,MPN,Qty,Source,Unit Price,Currency,Price Date,Status,Notes`; the unit is one of `head`, `base-unit`, `maser-module`, `test-equipment`. [bom/README.md](../bom/README.md) explains every column. In short:

- A part made to a drawing has `Custom` (or a name starting with it) as its manufacturer and needs no part number or vendor.
- A bought line needs a manufacturer part number, a vendor, a price with its currency and the day it was read (`YYYY-MM-DD`), and a status.
- `Status` is `verified-page` (the vendor's page was opened on that day and showed this price), `quotation` (a written quotation, named in the notes) or `unverified` (nobody checked). Never enter a part number or a price that you did not read somewhere: mark the line `unverified`. Such a line is counted and listed in the summary; it is never hidden.
- A small steel or ferrite body in the head states its volume in the notes: `magnetic volume 4.2 mm3`.

After any change, write the summaries and commit them:

```bash
python -m hwcheck bom --write-summary
```

This writes `bom/<unit>/SUMMARY.md` for every unit that has a parts list. A summary is generated and never merged by hand: after a merge of two packages that changed lists of one unit, run the command again. There is no total over the units until the release package writes one: two packages must not write one file.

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

After a new basis, `spec::interfaces` and `bom::rules` fail wherever a number or a wording of this repository no longer agrees with it. That is what they are for: correct the file here, never the copy.

### The exports of the twin

The twin writes what the hardware needs from its simulations into its folder `exports/hardware`: predictions per validation item, geometry tables, reference circuits, sequences and firmware vectors. Vendor the folder as a whole:

```bash
python -m hwcheck spec vendor-exports --from <twin>/exports/hardware \
    --commit <twin commit, or "uncommitted"> [--date <YYYY-MM-DD>]
```

This replaces `spec/twin_exports/` by the files of that folder, keeping its sub-folders, and writes [spec/EXPORTS.json](../spec/EXPORTS.json) with the commit, the date and one SHA-256 per file. Files that the twin no longer exports are removed. Text is stored with LF line endings; a type that `.gitattributes` marks as binary is stored byte for byte. Hidden files and tool folders of the twin are left out.

Never edit a vendored file. Read the bundle through the loader, which refuses a file that does not match its hash:

```python
from hwcheck import exports

blocks = exports.read_csv("geometry/plate_blocks.csv")    # one mapping per row
predicted = exports.load_yaml("predictions/S04.yaml")
```

No bundle has been vendored yet: the twin had no `exports/hardware` folder when this was written, so the paths above are examples and `spec::exports` does not appear in a run.

### The interfaces

[docs/wiring/interfaces.yaml](wiring/interfaces.yaml) describes the interfaces IF-01 to IF-12 of the design basis: the two sides, what the interface carries, its connector, its conductors and its limits. Wiring pages, boards and cables are drawn against this file. Three rules keep it from drifting:

- **A number is written as `{value, unit, basis}` and nowhere else.** `basis` is `{key: <key of the design basis>}`, with `index` for one entry of a list, or `{requirement: REQ-..., text: <the words of that requirement which state the number>}`. Against a key, the number must be the value of the key in the written unit, rounded to the digits written and within 0.5 % of it. Against a text, the words must stand in the requirement as given and state exactly that number.
- **A name that carries digits** (a cable type, a part) is written as `{designation, basis}` and must stand in the text it names.
- **Other text holds no digits**, except in the names of interfaces, requirements, validation items, ports and the fields B0 and B1.

```yaml
limits:
  - id: length
    what: length of the tether
    value: 2.0
    unit: m
    basis: {key: sys_tether_length_m}
```

`python -m hwcheck spec interfaces` checks the file and lists the interfaces with the count of numbers in each. The design basis names no connector type, so each `connector` says which package chooses it and within which limits. Two numbers of the basis's interface table have no key in its machine-readable file; they are listed under `open` and not repeated, because a number that cannot be checked does not belong in this file.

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

## What this gate covers of the design basis

The design basis names this gate as its validation item S24 and assigns twelve requirements to it. The gate can hold a requirement only as far as a file exists to hold it against. Today:

| Requirement | What the gate does today | What is still to come |
|---|---|---|
| REQ-ELE-004, retired electronics | **Checked in full**: the retired boards and firmware are gone and a design rule keeps them out | – |
| REQ-SYS-009, single source of numbers | The basis is vendored with its hash; the interface file and the parts-list rules are tied to it number by number | every generator reads the basis (`::spec-source`): no generator exists yet |
| REQ-SYS-004, not in the head | A rule per item on every parts list of the head; no steel fastener in IF-02 | no parts list of the head exists yet; what words cannot find is for T-V7 |
| REQ-SHM-007, Hall sensors | No Hall sensor in a design file or on a parts list of a unit | – until designs exist |
| REQ-ELE-001, shim and lock controller | The channels and currents of IF-10 are those of the basis; no Hall array | driver board, and firmware that builds in CI for the board named |
| REQ-RCV-005, REQ-ELE-002, front end in the head | No switching converter on a parts list of the head | the board itself |
| REQ-RCV-009, console | The console of IF-05 is the one the basis names | the parts list and wiring of the base unit |
| REQ-SAF-008, supply and data link | IF-05 states the isolation the basis asks for | the supply and link chosen, and the bench test T-V13 |
| REQ-LAS-002, interlocks | The switch count of IF-10 is that of the basis | the interlock board |
| REQ-ELE-005, microwave chain | The port and the circulator band of IF-11 are those of the basis | the bought modules, with verified lines |
| REQ-ELE-006, independent trips | – | the two boards that act without a processor |

The gate **cannot** see whether the physics and the design are right. That needs the simulations of the twin, whose results arrive here as vendored exports, a data sheet, or a judgement; and in the end a measurement, which nobody has made.

### The audit of 2026-12-28

The audit found the old designs wrong in ways the gate could show (39 cases: generators that typed numbers in and wrote platform-dependent line endings, a jig that could not be assembled, a housing in two unconnected bodies, sealed voids, parts lists that contradicted the drawings, schematic generators that stopped before writing a netlist, firmware that did not build) and in ways it could not (the operating point of the maser, the resonator sizing, the sensors and the control loop, the noise budget). The design basis answers both kinds by replacing the concept, and this repository follows it: the old designs are removed, not repaired.
